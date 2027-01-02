#!/usr/bin/env python3
"""build_reference.py - rebuild the dashboard's reference tables from the installed game's files.

Writes these files next to this script:

  locations.json    every location code the game log can print -> display name, kind, body, system,
                    and a shared `place` id (quantum targets, inventory locations, route start names)
  resources.json    the resource id in a commodity sale or purchase line -> the commodity's name
  ores.json         per ore: scan value per rock and per cluster size, look-alikes, rarity tier,
                    fixed quality values, where it spawns; plus `spots` (what spawns at each place)
  salvage.json      what the same placement presets put out for salvage (hull pieces, scrap fields,
                    derelicts): each one's scan value, and the readings a scan can give at each spot
  refineries.json   refining methods (from the game), the places with a refinery (from the game) and
                    yield bonus by station and ore (player-reported, from refineries.hand.json)
  controls.json     the controls strip per operator mode, worded from tools/regen_cards.py, each part
                    with the actions behind its words, read from dashboard/web/rig/rig.json
  ships.json        every vehicle class as the log prints it -> name, maker, crew, career, role,
                    cargo grid in SCU, the pilot seat's operator modes, the stock `fit` (where the default
                    loadout puts the guns, missile racks and shields: outside turrets, or in `turrets`; never
                    who fires them; absent where it does not walk); plus
                    `fleet` (the player's ships and their job, ships.hand.json)
  ship_weapons.json every ship weapon class (guns, rocket pods, missile and bomb racks, mining lasers, salvage
                    heads, tractor and towing beams, EMPs, quantum interdiction) -> the name the game shows, the
                    size and the kind. No hand file
  contracts.json    every released contract by its internal name -> mission type, kind, view, on foot
                    or in a ship, giver, title (and `filled`, the titles its tokens stand for, where the records
                    hold the words); `offered`: per contract, where it is offered, in words; per
                    generator; titles; the fallback rules
  shops.json        every shop name a purchase or sale line prints -> kind, display name, place(s)
  briefs.json       per contract of contracts.json (the same keys) what the game's records say about it: giver
                    and shape (its `family`), rank band and ladder, CrimeStat band, system, the four difficulty
                    scales, tier word, expected time, deadline, buy-in, reputation on its own ladder, pay (fixed
                    figure or "calculated"; results read where they pay on Completed), blueprint pools (a list),
                    items, marks, do-not-harm flags, waves, escape timer, partial
                    pay, and for a haul its route, grade, boxes and orders; `families` sums them per giver, shape,
                    setting and side of the law (spans and all / some / none flags). `sites`: each site an on-foot
                    contract can pick (its type tags, indoors from an interior type tag or a hand entry, in the open
                    or partly indoors only from a hand entry with its source, its own people and whether their
                    faction is hostile by default), each such contract's list of them and each family's count of
                    them. `encounters`: who a contract brings, written once each and named by key from the rows: ship
                    groups by the records' tags (count, faction, combat class, pilot skill), people (groups, counts,
                    factions), and the ship classes the tags may select, an unverified method kept for a later check.
                    Shapes and localities are words from briefs.hand.json, which also holds the counts this build
                    must give (`expect`): on that build a run that gives other counts writes nothing and fails. A
                    figure the record lacks is null, never 0. `_meta.lookup` says how each part is keyed
  law.json          every crime the game defines, by the name a "Crime Committed" notice prints -> felony,
                    fine multiplier, lifetime as the record gives it, unit not named (records sharing a
                    name kept in `same_name`); every
                    jurisdiction, by its name -> the crimes it enforces, its parent. No hand file
  mining.json       the mining laser mining.hand.json names as fitted (the Golem Teach's Special's Pitman, PG-26;
                    a rule is kept for each head the player can fit, PG-25) and every ship mining
                    module as the records give them, and per ore
                    the modules to fit (one for each of the laser's slots), the sets to change to when a rock reads impossible (each with how
                    much heavier a rock it breaks) and a gadget note, from the rule in mining.hand.json (plan
                    T544); the reach in rock mass is computed and unproven (`mass_proven`)
  daylight.json     per body that turns, what a clock of its day and night needs (plan T1108): the hours of one
                    turn and the direction of the star's light from the game's files, and the angle a turn
                    starts from, which no game file gives, from daylight.hand.json (credited there); and in
                    `places` where the landing zones and outposts on its ground stand, in the body's own
                    frame (plan T1144). Nyx I's own places have theirs in locations.json (`local`). And
                    from the planets' own files the ground of each of those places (plan T1150): `lands` one
                    word ("snow"), `mixed`, `trees`; for Nyx I `trees_fit`, where trees can grow
  guild_jobs.json   the Mercenary Guild's jobs on the ground of Nyx I (plan T1127): per job what to do in a few words
                    (take it or leave it, the names at the board, each step's rule and plan), all from
                    guild_jobs.hand.json; and per hostile site, from the planet's own file, its size, the size of each
                    turret, generators and guard spots, with a rating for each kind of step (`rate_site`). A hand
                    file that names no contract or site of this build, or runs over a bound, stops the run

and one into dashboard/data/reference/ (git-ignored, see PRICES_WHY):

  prices.json       commodity buy and sell prices per terminal, from a UEX snapshot on disk

Its own step, `--fetch-pay`, writes one more file there; a plain run and --check never read or write
it:

  pay.json          SCMDB's pay estimate for each contract whose pay the game's records mark "calculated"
                    (the server works it out; no game file holds it), for the installed build only:
                    fetched from SCMDB's site, the two files saved as received in data/reference/scmdb/,
                    joined to briefs.json by the contract's internal name. Not tracked, because SCMDB's
                    license text contradicts itself: nothing of SCMDB's goes into the public repo
                    (dashboard/DECISIONS.md DP-6), and the user widened that for this one use (DP-11):
                    local, dated, always shown worded "est.". The step reads no archive (see fetch_pay)

Game facts are read from the installed build: `Data\\Game2.dcb` (the game's record database),
`global.ini` (English text) and the object containers (`.socpak`), all inside Data.p4k, read-only.
Nothing goes online unless --fetch (UEX's prices) or --fetch-pay (SCMDB's pay estimates) is given,
and --check never fetches.

Generated and hand-entered data are kept apart by file:
  * `<name>.json` is output only. Every run rebuilds it from the game files plus `<name>.hand.json`.
  * `<name>.hand.json` holds everything entered by hand (community figures, things seen in the log or
    on screen, things the player said). This script only reads it. An entry there with the same key
    as a generated one replaces it (locations, resources, refinery stations) or replaces just the
    fields it gives (ores); a `spots` entry in ores.hand.json adds a place whose rock mix is then
    read from the game.
Two guards stop a run from losing anything typed into an output by mistake:
  * same build and same version of this script as the file on disk (`_meta.change`, `_meta.generator`):
    the output is then fully determined, so an entry that differs from what would be generated, or
    that would disappear, was edited by hand; nothing is written and the keys are listed;
  * otherwise: an entry whose `src` is not "game" and that would disappear is reported the same way.
Keys the hand file supplied (listed in `_meta.hand_keys`, `_meta.hand_patterns`) are exempt, so
deleting an entry from a hand file just deletes it. `--force` overrides both guards. A run that
changes nothing keeps the old `generated` date, so a re-run on the same build is byte-identical.
`_meta.generator` (this script) and `_meta.inputs` (the hand files, the card tables of
tools/regen_cards.py, for controls.json also the rig rows' actions in dashboard/web/rig/rig.json and,
for prices, the UEX snapshot) are hashes of the files' text with CRLF read as LF, so a checkout's
line endings move neither: --check gives the same answer on a CRLF and an LF checkout of one commit.
Of tools/regen_cards.py only what controls.json reads counts: the card rows' CARD_FIELDS, as Python
parses them (`card_bytes`); a comment, other code or another field of a row moves no hash. Of rig.json
likewise only what controls.json reads (`rig_bytes`: each row's id, its actions' part, map and
action, its jobs' press and actions), and in controls.json's hash alone (`table_inputs`): a moved
action makes that table stale and no other; a status, a disc or rig.json's own _meta moves nothing.
daylight.hand.json likewise counts in daylight.json's hash alone, and guild_jobs.hand.json in guild_jobs.json's.
tests/test_reference.py fails when a committed table's `_meta.inputs` is stale, without running this
script.

Usage (from the project root):
    python dashboard/reference/build_reference.py           rebuild the files
    python dashboard/reference/build_reference.py --check   rebuild in memory, report differences, write nothing
    python dashboard/reference/build_reference.py --fetch   first save a new UEX snapshot (online: UEX)
    python dashboard/reference/build_reference.py --fetch-pay   only fetch SCMDB's pay estimates into pay.json
                                                                (online: SCMDB; builds no table)
    python dashboard/reference/build_reference.py --p4k "D:\\...\\LIVE\\Data.p4k"

Needs the game installed and a zstd decoder (Python 3.14+, or `python -m pip install zstandard`).
The dashboard itself only reads the JSON files, with the standard library.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import statistics
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent                  # ...\mappings\dashboard\reference
ROOT = HERE.parent.parent                               # ...\mappings
sys.path.insert(0, str(ROOT / 'tools'))
import gamedata  # noqa: E402  (the repo's Data.p4k reader: central directory, zstd, CryXmlB)
sys.path.insert(0, str(HERE.parent))
from scdash.names import norm  # noqa: E402  (a family key's giver, as the dashboard normalizes names)
from scguide.kb import surface  # noqa: E402  (the places of a planet laid out in one file, as SC Guide reads them)

DCB_ENTRY = 'Data\\Game2.dcb'
SYSTEM_ROOTS = ('Data\\ObjectContainers\\PU\\system\\stanton\\stantonsystem.socpak',
                'Data\\ObjectContainers\\PU\\system\\pyro\\pyrosystem.socpak',
                'Data\\ObjectContainers\\PU\\system\\nyx\\nyxsystem.socpak')
GROUND_TEXTURES = ('_geo_soil_type.dds', '_elev.dds')     # a ground planet's two maps (`find_ground_ores`)
OUTPUTS = ('locations', 'resources', 'ores', 'salvage', 'refineries', 'controls', 'ships', 'contracts', 'shops',
           'briefs', 'law', 'prices', 'stock', 'mining', 'ship_weapons', 'daylight', 'guild_jobs')
MAIN_MAP = {'locations': 'locations', 'resources': 'resources', 'ores': 'ores', 'salvage': 'pieces',
            'refineries': 'stations', 'controls': 'modes', 'ships': 'ships', 'contracts': 'contracts', 'shops': 'shops',
            'briefs': 'contracts', 'law': 'infractions', 'prices': 'commodities', 'stock': 'goods',
            'mining': 'ores', 'ship_weapons': 'weapons', 'daylight': 'bodies', 'guild_jobs': 'sites'}
SOURCES = {
    'game': 'Read from the installed game files for this build: Data\\Game2.dcb records, '
            'Data\\Localization\\english\\global.ini, and the solar-system object containers (.socpak) '
            'in Data.p4k.',
    'ref': 'A community source, named and dated on the entry.',
    'seen': "Seen in the game's own output (Game.log lines or the in-game screen); the entry says what.",
    'user': 'Told to an earlier session by the player.',
}
TODAY = datetime.date.today().isoformat()


# =========================================================================== Data.p4k access
def _zip64(extra, usize, csize, lho):
    p = 0
    while p + 4 <= len(extra):
        hid, hlen = struct.unpack_from('<HH', extra, p)
        if hid == 0x0001:
            q = p + 4
            if usize == 0xFFFFFFFF:
                usize = struct.unpack_from('<Q', extra, q)[0]
                q += 8
            if csize == 0xFFFFFFFF:
                csize = struct.unpack_from('<Q', extra, q)[0]
                q += 8
            if lho == 0xFFFFFFFF:
                lho = struct.unpack_from('<Q', extra, q)[0]
            break
        p += 4 + hlen
    return usize, csize, lho


def index_central_directory(cd, keep):
    """{lower-case name: (name, method, csize, usize, local header offset)} for entries `keep` accepts."""
    out = {}
    pos, n = 0, len(cd)
    while pos < n:
        if cd[pos:pos + 4] != b'PK\x01\x02':
            pos = cd.find(b'PK\x01\x02', pos)
            if pos < 0:
                break
        method = struct.unpack_from('<H', cd, pos + 10)[0]
        csize, usize = struct.unpack_from('<II', cd, pos + 20)
        nlen, xlen, clen = struct.unpack_from('<HHH', cd, pos + 28)
        lho = struct.unpack_from('<I', cd, pos + 42)[0]
        name = cd[pos + 46:pos + 46 + nlen].decode('utf-8', 'replace')
        if keep(name):
            usize, csize, lho = _zip64(cd[pos + 46 + nlen:pos + 46 + nlen + xlen], usize, csize, lho)
            out[name.lower()] = (name, method, csize, usize, lho)
        pos += 46 + nlen + xlen + clen
    return out


def _decompress(method, data):
    if method == 0:
        return data
    if method == 8:
        return zlib.decompress(data, -15)
    if method == 100:
        return gamedata.zstd_decompress(data)
    raise ValueError('unsupported compression method %d' % method)


class Archive:
    """Read-only access to Data.p4k: whole entries, and single files inside a stored .socpak."""

    def __init__(self, path):
        self.f = open(path, 'rb')
        cd = gamedata.read_central_directory(self.f)
        self.idx = index_central_directory(cd, self.keeps)

    @staticmethod
    def keeps(name):
        """Whether the index lets an entry in: what this script reads, of over a million."""
        low = name.lower()
        return low.endswith(('.socpak',) + GROUND_TEXTURES) or name in (DCB_ENTRY, gamedata.LABELS_ENTRY) \
            or low.startswith(('data\\libs\\', 'data\\textures\\planets\\')) and bool(LAND_FILES.fullmatch(low))

    def close(self):
        self.f.close()

    def _data_start(self, base, lho):
        self.f.seek(base + lho)
        nlen, xlen = struct.unpack_from('<HH', self.f.read(30), 26)
        return base + lho + 30 + nlen + xlen

    def read(self, name):
        e = self.idx.get(name.lower().replace('/', '\\'))
        if not e:
            return None
        _n, method, csize, _usize, lho = e
        self.f.seek(self._data_start(0, lho))
        return _decompress(method, self.f.read(csize))

    def socpak_files(self, socpak):
        """{inner name: (method, csize, data offset)} for a stored .socpak, without reading it whole."""
        e = self.idx.get(socpak.lower().replace('/', '\\'))
        if not e or e[1] != 0:
            return None, None
        _n, _m, csize, _u, lho = e
        base = self._data_start(0, lho)
        tail_len = min(csize, 66000)
        self.f.seek(base + csize - tail_len)
        tail = self.f.read(tail_len)
        eocd = tail.rfind(b'PK\x05\x06')
        if eocd < 0:
            return None, None
        cd_size, cd_off = struct.unpack_from('<II', tail, eocd + 12)
        if cd_off == 0xFFFFFFFF or cd_size == 0xFFFFFFFF:
            loc = tail.rfind(b'PK\x06\x07', 0, eocd)
            self.f.seek(base + struct.unpack_from('<Q', tail, loc + 8)[0])
            cd_size, cd_off = struct.unpack_from('<QQ', self.f.read(56), 40)
        self.f.seek(base + cd_off)
        inner = index_central_directory(self.f.read(cd_size), lambda n: True)
        return base, inner

    def socpak_read(self, base, entry):
        _n, method, csize, _u, lho = entry
        self.f.seek(self._data_start(base, lho))
        return _decompress(method, self.f.read(csize))

    def extract_to(self, name, fh):
        """Stream one zstd entry into an open file in 4 MB pieces (keeps a 341 MB entry out of memory)."""
        e = self.idx.get(name.lower().replace('/', '\\'))
        if not e:
            return False
        _n, method, csize, _usize, lho = e
        self.f.seek(self._data_start(0, lho))
        try:
            import zstandard
            dobj = zstandard.ZstdDecompressor().decompressobj()
        except ImportError:
            dobj = None
        if method != 100 or dobj is None:
            fh.write(_decompress(method, self.f.read(csize)))
            return True
        left = csize
        while left > 0:
            chunk = self.f.read(min(left, 4 << 20))
            if not chunk:
                break
            left -= len(chunk)
            fh.write(dobj.decompress(chunk))
        return True


# =========================================================================== DataCore (Game2.dcb, v8)
_SIZES = {0x1: 1, 0x2: 1, 0x3: 2, 0x4: 4, 0x5: 8, 0x6: 1, 0x7: 2, 0x8: 4, 0x9: 8, 0xA: 4, 0xB: 4,
          0xC: 8, 0xD: 4, 0xE: 16, 0xF: 4, 0x110: 8, 0x210: 8, 0x310: 20}
_FMT = {0x1: '<?', 0x2: '<b', 0x3: '<h', 0x4: '<i', 0x5: '<q', 0x6: '<B', 0x7: '<H', 0x8: '<I',
        0x9: '<Q', 0xB: '<f', 0xC: '<d'}


def guid_str(b16):
    """A DataCore GUID as the game prints it in its logs and object containers."""
    a1, a2, a3 = struct.unpack_from('<HHI', b16, 0)
    rest = b16[8:16][::-1].hex()
    return '%08x-%04x-%04x-%s-%s' % (a3, a2, a1, rest[:4], rest[4:])


class DataCore:
    """Minimal reader for DataCore version 8. Records come out as nested dicts; a reference to
    another record comes out as that record's name."""

    def __init__(self, buf):
        B = self.B = buf
        version = struct.unpack_from('<i', B, 4)[0]
        if version != 8:
            sys.exit('Game2.dcb is DataCore version %d; this reader knows version 8. The format '
                     'changed with a patch: update DataCore in build_reference.py.' % version)
        o = 16
        counts = struct.unpack_from('<26i', B, o)
        (n_struct, n_prop, n_enum, n_map, n_rec, c_bool, c_i8, c_i16, c_i32, c_i64, c_u8, c_u16, c_u32,
         c_u64, c_f32, c_f64, c_guid, c_str, c_loc, c_enum, c_strong, c_weak, c_ref, c_enumopt,
         len_text, len_blob) = counts
        o += 26 * 4
        self.structs = [struct.unpack_from('<iiHHI', B, o + i * 16) for i in range(n_struct)]
        o += n_struct * 16
        self.props = [struct.unpack_from('<iHHHH', B, o + i * 12) for i in range(n_prop)]
        o += n_prop * 12
        self._enum0, self._n_enum = o, n_enum            # enum definitions: name, option count, first option
        o += n_enum * 8
        maps = [struct.unpack_from('<II', B, o + i * 8) for i in range(n_map)]
        o += n_map * 8
        recs = [struct.unpack_from('<iiii16sHH', B, o + i * 36) for i in range(n_rec)]
        o += n_rec * 36
        self.arr = {}
        for dt, cnt in ((0x2, c_i8), (0x3, c_i16), (0x4, c_i32), (0x5, c_i64), (0x6, c_u8), (0x7, c_u16),
                        (0x8, c_u32), (0x9, c_u64), (0x1, c_bool), (0xB, c_f32), (0xC, c_f64), (0xE, c_guid),
                        (0xA, c_str), (0xD, c_loc), (0xF, c_enum), (0x110, c_strong), (0x210, c_weak),
                        (0x310, c_ref)):
            self.arr[dt] = o
            o += _SIZES[dt] * cnt
        self._enumopt0 = o                               # every enum's options, as offsets into the blob
        o += 4 * c_enumopt
        self.text0 = o
        o += len_text
        self.blob0 = o
        o += len_blob
        self._pc, self._sc = {}, {}
        self.mstart = {}
        for cnt, si in maps:
            self.mstart.setdefault(si, o)
            o += cnt * self.ssize(si)
        if o != len(B):
            sys.exit('Game2.dcb layout check failed (data ends at %d, file is %d bytes): the format '
                     'changed with a patch.' % (o, len(B)))
        self.records, self.by_raw, self.by_name = [], {}, {}
        for r in recs:
            rec = {'name': self.blob(r[0]), 'file': self.text(r[1]), 'struct': self.struct_name(r[3]),
                   'si': r[3], 'ii': r[5], 'guid': guid_str(r[4])}
            self.records.append(rec)
            self.by_raw[r[4]] = rec
            self.by_name[rec['name']] = rec
        self.by_guid = {r['guid']: r for r in self.records}

    def enum(self, name):
        """The options of the enum named `name`, in the game's order (a bool array indexed by the enum
        follows it), or None when the build has no such enum."""
        for e in range(self._n_enum):
            name_o, cnt, first = struct.unpack_from('<iHH', self.B, self._enum0 + 8 * e)
            if self.blob(name_o) == name:
                return [self.blob(struct.unpack_from('<i', self.B, self._enumopt0 + 4 * (first + k))[0])
                        for k in range(cnt)]
        return None

    def _cstr(self, base, off):
        # find(), not index(): works on bytes and on an mmap alike
        return self.B[base + off:self.B.find(b'\0', base + off)].decode('utf-8', 'replace')

    def blob(self, off):
        return self._cstr(self.blob0, off)

    def text(self, off):
        return self._cstr(self.text0, off)

    def struct_name(self, si):
        return self.blob(self.structs[si][0])

    def all_props(self, si):
        if si not in self._pc:
            _n, parent, cnt, first, _ = self.structs[si]
            self._pc[si] = (self.all_props(parent) if parent != -1 else []) + \
                [self.props[first + k] for k in range(cnt)]
        return self._pc[si]

    def ssize(self, si):
        if si not in self._sc:
            self._sc[si] = sum(8 if conv else (self.ssize(psi) if dt == 0x10 else _SIZES[dt])
                               for (_pn, psi, dt, conv, _) in self.all_props(si))
        return self._sc[si]

    def _scalar(self, dt, off):
        if dt in _FMT:
            v = struct.unpack_from(_FMT[dt], self.B, off)[0]
            return float(round(v, 6)) if dt == 0xB else v
        if dt in (0xA, 0xD, 0xF):
            return self.text(struct.unpack_from('<i', self.B, off)[0])
        if dt == 0xE:
            return guid_str(self.B[off:off + 16])
        raise ValueError(dt)

    def _ref(self, off):
        g = self.B[off + 4:off + 20]
        if g == b'\0' * 16:
            return None
        rec = self.by_raw.get(g)
        return rec['name'] if rec else guid_str(g)

    def _inst(self, si, ii, depth):
        return self._struct(si, self.mstart[si] + ii * self.ssize(si), depth)

    def record(self, rec, depth=8):
        if isinstance(rec, str):
            rec = self.by_name.get(rec)
            if rec is None:
                return None
        return self._inst(rec['si'], rec['ii'], depth)

    def _struct(self, si, off, depth):
        out = {'_type': self.struct_name(si)}
        if depth < 0:
            return out
        B = self.B
        for (pn, psi, dt, conv, _) in self.all_props(si):
            name = self.blob(pn)
            if not conv:
                if dt == 0x10:
                    out[name] = self._struct(psi, off, depth - 1)
                    off += self.ssize(psi)
                    continue
                if dt == 0x110:
                    s, i = struct.unpack_from('<II', B, off)
                    out[name] = None if s == 0xFFFFFFFF else self._inst(s, i, depth - 1)
                elif dt == 0x210:
                    out[name] = None
                elif dt == 0x310:
                    out[name] = self._ref(off)
                else:
                    out[name] = self._scalar(dt, off)
                off += _SIZES[dt]
                continue
            cnt, first = struct.unpack_from('<ii', B, off)
            off += 8
            vals = []
            for idx in range(first, first + cnt):
                if dt == 0x10:
                    vals.append(self._inst(psi, idx, depth - 1))
                elif dt == 0x110:
                    s, i = struct.unpack_from('<II', B, self.arr[0x110] + idx * 8)
                    vals.append(None if s == 0xFFFFFFFF else self._inst(s, i, depth - 1))
                elif dt == 0x210:
                    vals.append(None)
                elif dt == 0x310:
                    vals.append(self._ref(self.arr[0x310] + idx * 20))
                else:
                    vals.append(self._scalar(dt, self.arr[dt] + idx * _SIZES[dt]))
            out[name] = vals
        return out


# =========================================================================== small helpers
def slug(text):
    return re.sub(r'-{2,}', '-', re.sub(r'[^a-z0-9]+', '-', text.lower())).strip('-')


def r3(x):
    """Round a float32-ish value for output (24.299999 -> 24.3); integers stay integers."""
    if x is None:
        return None
    v = round(float(x), 3)
    return int(v) if v == int(v) else v


def short_record(name):
    return name.split('.', 1)[1] if '.' in name else name


def valid_name(s):
    return bool(s) and not s.startswith('<=') and not s.startswith('@')


class Game:
    """Everything read from the installed build, loaded once."""

    def __init__(self, p4k):
        print('Reading %s ...' % p4k)
        self.info = gamedata.build_info(p4k)
        self.build = self._build_id(p4k)
        self.arc = Archive(p4k)
        # Game2.dcb is about 341 MB unpacked. It is streamed to a temporary file and memory-mapped,
        # so the pages are file-backed (the OS can drop and reread them) rather than held in the
        # process: memory is tight on this PC while the game runs.
        import mmap
        import tempfile
        self._tmp = tempfile.NamedTemporaryFile(prefix='scdash-dcb-', suffix='.tmp', delete=False)
        ok = self.arc.extract_to(DCB_ENTRY, self._tmp)
        self._tmp.flush()
        if not ok:
            self.close()
            sys.exit('Data\\Game2.dcb not found in %s' % p4k)
        self._map = mmap.mmap(self._tmp.fileno(), 0, access=mmap.ACCESS_READ)
        self.dc = DataCore(self._map)
        labels_raw = self.arc.read(gamedata.LABELS_ENTRY)
        self.labels = {}
        for line in labels_raw.decode('utf-8-sig', 'replace').splitlines():
            key, sep, val = line.partition('=')
            if sep:
                self.labels[key.split(',')[0].strip().lower()] = val.strip()
        print('  Game2.dcb: %d records; global.ini: %d strings' % (len(self.dc.records), len(self.labels)))

    def close(self):
        import os
        self.dc = None
        if getattr(self, '_map', None) is not None:
            self._map.close()
            self._map = None
        if getattr(self, '_tmp', None) is not None:
            self._tmp.close()
            try:
                os.remove(self._tmp.name)
            except OSError:
                pass
            self._tmp = None
        self.arc.close()

    @staticmethod
    def _build_id(p4k):
        try:
            d = json.loads((p4k.parent / 'build_manifest.id').read_text(encoding='utf-8'))['Data']
            return {'version': d.get('Version', '?'), 'change': d.get('RequestedP4ChangeNum', '?'),
                    'branch': d.get('Branch', '?')}
        except (OSError, ValueError, KeyError):
            return {'version': 'unknown', 'change': 'unknown', 'branch': 'unknown'}

    def label(self, key):
        if not key:
            return ''
        if key.startswith('@'):
            return self.labels.get(key[1:].lower(), '')
        return key


# =========================================================================== object-container hierarchy
def walk_hierarchy(game):
    """Every Child entity under the three system roots, following every external .socpak once.
    Returns a list of dicts: entity, smr (star-map record guid or None), cls, pak, parent (index), in,
    cont (the .socpak whose file lists this Child). A container used in many places is read only
    under its first user, so its own children appear once: `container_places` puts them everywhere."""
    ents = []
    seen_paks = set()
    queue = [(r, None) for r in SYSTEM_ROOTS]
    qi = 0
    while qi < len(queue):
        pak, parent = queue[qi]
        qi += 1
        key = pak.lower().replace('/', '\\')
        if key in seen_paks:
            continue
        seen_paks.add(key)
        stem = key.rsplit('\\', 1)[-1][:-len('.socpak')]
        base, inner = game.arc.socpak_files(key)
        if not inner or (stem + '.xml') not in inner:
            continue
        root = gamedata.cryxml_to_tree(game.arc.socpak_read(base, inner[stem + '.xml']))

        def visit(node, par):
            for coc in node.findall('ChildObjectContainers'):
                for ch in coc.findall('Child'):
                    me = len(ents)
                    # a few names carry a stray trailing space in the game data; the log's
                    # "selected point <CODE> as ..." cannot show it, so keys are stripped
                    ents.append({'entity': (ch.get('entityName') or '').strip(), 'smr': ch.get('starMapRecord'),
                                 'cls': ch.get('class'), 'pak': (ch.get('name') or '').lower().replace('/', '\\'),
                                 'parent': par, 'in': stem, 'cont': key,
                                 'pos': _floats(ch.get('pos'), 3, (0.0, 0.0, 0.0)),
                                 'rot': _floats(ch.get('rot'), 4, (1.0, 0.0, 0.0, 0.0))})
                    if ch.get('external') == '1' and ents[me]['pak'].endswith('.socpak'):
                        queue.append((ents[me]['pak'], me))
                    visit(ch, me)
        visit(root, parent)
    # global positions: a child's pos and rot are relative to its parent container, and a parent is
    # always listed before its children, so one forward pass composes the transforms
    for e in ents:
        p = e['parent']
        if p is None:
            e['gpos'], e['grot'] = e['pos'], e['rot']
        else:
            pe = ents[p]
            r = _qrot(pe['grot'], e['pos'])
            e['gpos'] = (pe['gpos'][0] + r[0], pe['gpos'][1] + r[1], pe['gpos'][2] + r[2])
            e['grot'] = _qmul(pe['grot'], e['rot'])
    print('  object containers: %d read, %d entities' % (len(seen_paks), len(ents)))
    return ents


def _floats(text, n, default):
    try:
        v = tuple(float(x) for x in (text or '').split(','))
        return v if len(v) == n else default
    except ValueError:
        return default


def _qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def _qrot(q, v):
    """Rotate vector v by unit quaternion q (w, x, y, z)."""
    w, x, y, z = q
    vx, vy, vz = v
    # t = 2 * cross(q.xyz, v); v' = v + w * t + cross(q.xyz, t)
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


GUID_RE = re.compile(rb'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


def find_provider_presets(game, preset_guids):
    """{socpak (lower, backslashes): sorted preset names} for every system container that binds a
    HarvestableProviderPreset (planet pivots, asteroid clouds)."""
    found = {}
    for key, entry in sorted(game.arc.idx.items()):
        if not key.startswith('data\\objectcontainers\\pu\\system\\') or not key.endswith('.socpak'):
            continue
        base, inner = game.arc.socpak_files(key)
        if not inner:
            continue
        hits = set()
        for _iname, ie in sorted(inner.items()):
            body = game.arc.socpak_read(base, ie)
            if b'HarvestableProvider' not in body and b'AsteroidGasCloud' not in body:
                continue
            for m in GUID_RE.finditer(body):
                g = m.group(0).decode()
                if g in preset_guids:
                    hits.add(preset_guids[g])
        if hits:
            found[key] = sorted(hits)
    return found


def find_slot_presets(game, paks, slot_guids):
    """{container (lower, backslashes): sorted slot preset names} for every container in `paks` one of whose entities
    names a slot preset (`slot_guids`: GUID -> name) by its HarvestableComponent's `multiConfigRef`. The entity data
    sits in the container's `entdata/*.entxml` files (CryXmlB, the GUID as text after `SubHarvestableMultiConfigRef`;
    T655 scanned every container in Data.p4k and found every binding there)."""
    found = {}
    for key in sorted(paks):
        base, inner = game.arc.socpak_files(key)
        if not inner:
            continue
        hits = set()
        for iname, ie in sorted(inner.items()):
            if not iname.endswith('.entxml'):
                continue
            body = game.arc.socpak_read(base, ie)
            if b'SubHarvestableMultiConfigRef' not in body:
                continue
            for m in GUID_RE.finditer(body):
                g = m.group(0).decode()
                if g in slot_guids:
                    hits.add(slot_guids[g])
        if hits:
            found[key] = sorted(hits)
    return found


# ------------------------------------------------------------------ ground planets (T1067, Star Citizen 5.0)
# A planet of the new kind (the game calls it "V5"; Nyx I is the first) has no HarvestableProviderPreset. Its own
# planet file, <planet>.ale in its container, lists the ores in `resourceDistributions`: per ore the rock class,
# how many rocks a square kilometer (`fDensity`) and the ground they stand on, a geology, a soil or a tag of what
# covers it [game]. What each figure does was read in the game's own shader sources (ShaderCache_D3D11.pak:
# Planet_SpawnPointPopulator, Planet_ResourceUtils, PlanetTerrainProperties_V5) [game]:
# - a place on the map gets a rock with the chance density / attempts per km2, never under the ocean, and each rock
#   is placed on its own: there is no cluster preset;
# - the geology and the soil come from <planet>_geo_soil_type: red // 64 is the geology's number and green // 64
#   + 1 the soil's, each an index into the planet file's lists of sets, the rest of the byte a sub number;
# - `fSubDistributionPortion` is the part of those sub numbers the ore takes (0.75 on every ship ore but Beryl).
# The map is laid out by longitude and latitude: proved on Nyx I against the heights of its 1,615 placed sites
# (<planet>_elev, correlation 0.998) [T1067].
GROUND_KEY = b'"resourceDistributions"'
GROUND_SETUP = 'MineableRockHarvestableSetup'       # stands as the rocks' `cluster`: one rock at a time
GROUND_TYPES = {'eGeology': 'geology', 'eSubstate': 'soil', 'eTagSet': 'tag'}
GROUND_NEAR_KM, GROUND_WIDE_KM, GROUND_TOWNS = 15.0, 50.0, 6
TOWN_RE = re.compile(r'^cluster_.*\(([^()]+)\)$')    # a town's container: "cluster_ht_a_..._farming (Rocky Hold)"
REGION_RE = re.compile(r'^sector_.*\(([^()]+)\)$')   # the region it stands in: "sector_ht_a_desert_001 (Planters Claim)"


def ground_value(body, key):
    """The JSON value after `key` in a planet file: a CryEngine chunk file whose text is JSON. Only that value is
    parsed, because the whole text is over 150 MB of map numbers. None when the key is not there."""
    at = body.find(key)
    if at < 0:
        return None
    start = body.index(b':', at) + 1
    text = body[start:start + (1 << 20)].decode('utf-8', 'replace').lstrip()
    return json.JSONDecoder().raw_decode(text)[0]


def ground_word(name, names):
    """A ground's name in words: "arid_01" -> "arid", "granite_02" -> "granite 2" beside a "granite_01",
    "LooseRock" -> "loose rock"."""
    m = re.match(r'^(.*?)_0*(\d+)$', name)
    stem, n = (m.group(1), m.group(2)) if m else (name, None)
    words = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', stem).replace('_', ' ').lower().replace('semi arid', 'semi-arid')
    twins = [x for x in names if re.match(r'^%s_0*\d+$' % re.escape(stem), x)]
    return '%s %s' % (words, n) if n and len(twins) > 1 else words


def find_ground_ores(game, ents):
    """{container: planet} for every planet container whose planet file lists ores (`resourceDistributions`)."""
    out = {}
    for pak in sorted({e['pak'] for e in ents if e['pak'].startswith('data\\objectcontainers\\pu\\system\\')
                       or e['pak'].startswith('objectcontainers\\pu\\system\\')}):
        base, inner = game.arc.socpak_files(pak)
        ale = (inner or {}).get(pak.rsplit('\\', 1)[-1][:-len('.socpak')] + '.ale')
        if not ale:
            continue
        body = game.arc.socpak_read(base, ale)
        rows = ground_value(body, GROUND_KEY)
        if not rows:
            continue                    # the planets of the old kind have the list too, empty
        out[pak] = {'rows': rows, 'geology': ground_value(body, b'"uniqueGeologySetGUIDs"'),
                    'soil': ground_value(body, b'"uniqueSoilSetGUIDs"'),
                    'texture': ground_value(body, b'"sMaterialTerrainPlanet"'),
                    'radius': ground_value(body, b'"fPlanetTerrainRadius"'),
                    'sea': ground_value(body, b'"fNegativeOffsetWorld"')}
    return out


class GroundMap:
    """A ground planet's map: per point the geology and the soil number, and whether it is under the sea."""

    def __init__(self, geo, elev, radius, sea):
        def head(b, bits):
            h, w = struct.unpack_from('<II', b, 12)
            if b[:4] != b'DDS ' or struct.unpack_from('<I', b, 88)[0] != bits or len(b) < 128 + w * h * bits // 8:
                raise ValueError('a planet map is not the plain %d-bit texture this reader knows' % bits)
            return w, h
        self.w, self.h = head(geo, 32)
        ew, eh = head(elev, 16)
        self.radius = radius
        self.step = math.pi * radius / self.h / 1000.0             # kilometers from one row to the next
        self.geo, self.soil, self.dry = [], [], []
        line = sea * 65535.0                                       # the height value of sea level
        for y in range(self.h):
            row = geo[128 + y * self.w * 4:128 + (y + 1) * self.w * 4]
            self.geo.append(bytes(v >> 6 for v in row[2::4]))
            self.soil.append(bytes((v >> 6) + 1 for v in row[1::4]))
            at = 128 + (y * eh // self.h) * ew * 2
            high = memoryview(elev[at:at + ew * 2]).cast('H')[::ew // self.w]
            self.dry.append(bytes(v >= line for v in high))
        self.weight = [math.cos(math.pi * ((y + 0.5) / self.h - 0.5)) for y in range(self.h)]

    def land(self):
        """({('geology', n) or ('soil', n): share of the land}, the share of the planet under the sea)."""
        n, dry, whole = defaultdict(float), 0.0, 0.0
        for y in range(self.h):
            w = self.weight[y]
            whole += w * self.w
            for (g, s, d), c in Counter(zip(self.geo[y], self.soil[y], self.dry[y])).items():
                if d:
                    dry += w * c
                    n['geology', g] += w * c
                    n['soil', s] += w * c
        return {k: v / dry for k, v in n.items()}, 1.0 - dry / whole

    def around(self, pos, km):
        """{('geology', n) or ('soil', n): share} of the dry ground within `km` of a position (planet-centered)."""
        r = math.sqrt(sum(v * v for v in pos))
        lat, lon = math.asin(pos[2] / r), math.atan2(pos[1], pos[0])
        fx, fy = lon / (2 * math.pi) * self.w, (0.5 - lat / math.pi) * self.h
        n, whole = defaultdict(float), 0.0
        rows = int(km / self.step) + 1
        for y in range(max(0, int(fy) - rows), min(self.h, int(fy) + rows + 1)):
            dy = (y + 0.5 - fy) * self.step
            px = self.step * max(self.weight[y], 1e-3)             # a column's width there
            cols = min(int(km / px) + 1, self.w // 2)
            for x in range(int(math.floor(fx)) - cols, int(math.floor(fx)) + cols + 1):
                if math.hypot(dy, (x + 0.5 - fx) * px) > km or not self.dry[y][x % self.w]:
                    continue
                w = self.weight[y]
                whole += w
                n['geology', self.geo[y][x % self.w]] += w
                n['soil', self.soil[y][x % self.w]] += w
        return {k: v / whole for k, v in n.items()} if whole else {}


def in_frame(ents, i, at):
    """Where the entity `i` stands in the own frame of the entity `at` (a planet or moon it is on), in meters from its
    center: the way from `at` to it in the system's frame, turned back by `at`'s own turn."""
    w, x, y, z = ents[at]['grot']
    return _qrot((w, -x, -y, -z), tuple(a - b for a, b in zip(ents[i]['gpos'], ents[at]['gpos'])))


def ground_towns(ents, at):
    """[(town, region, position from the planet's center)] of the named towns under the entity `at` (the planet)."""
    out = []
    for i, e in enumerate(ents):
        m = TOWN_RE.match(e['entity'])
        if not m or e['parent'] is None:
            continue
        p, region = e['parent'], None
        while p is not None and p != at:
            region = region or REGION_RE.match(ents[p]['entity'])
            p = ents[p]['parent']
        if p == at:
            out.append((m.group(1), region.group(1) if region else None, in_frame(ents, i, at)))
    return sorted(out)


def ground_mix(rows, land, rock_of):
    """The rocks of a ground planet by mode, each with its share of that mode's rocks. `land` gives each
    ('geology' or 'soil', set guid) its share of the land; `rock_of(guid)` the rock's (class, ore, mode) or None.
    The share is density x land x sub portion over the mode's sum. A tag's land is not in the files read, so a tag
    counts as all of the land: `share_is` says what that makes of the figure, "at most" beside ores whose land is
    known, "by density only" among ores on different tags, and "worked out" where every ore of the mode has the
    same tags (the land cancels)."""
    modes = defaultdict(list)
    for row in rows:
        got = {}
        for d in row.get('distributions') or []:
            rock = rock_of(d.get('entityClass'))
            kind = GROUND_TYPES.get(d.get('eDistType'))
            if not rock or not kind or not d.get('fDensity') or d['fDensity'] <= 0:
                continue                # a plant has no rock class; a density of 0 never places one
            code, ore, mode = rock
            it = got.setdefault((mode, code), {'ore': ore, 'rock': code, 'per_km2': 0.0, 'grounds': [], 'w': 0.0,
                                               'tag': False})
            part = land.get((kind, d.get('distGUID')), 0.0) if kind != 'tag' else 1.0
            it['tag'] = it['tag'] or kind == 'tag'
            it['per_km2'] = max(it['per_km2'], float('%.3g' % d['fDensity']))
            it['grounds'] = sorted(set(it['grounds']) | {d['name']})
            w = d['fDensity'] * (d.get('fSubDistributionPortion') or 1.0) * part
            # an ore on two tags counts its land once: the two together are still at most all of it
            it['w'] = max(it['w'], w) if kind == 'tag' else it['w'] + w
        for (mode, _code), it in got.items():
            modes[mode].append(it)
    out = {}
    for mode, items in modes.items():
        tags = [it['tag'] for it in items]
        one_tag = all(tags) and len({tuple(it['grounds']) for it in items}) == 1
        whole = sum(it['w'] for it in items) or 1.0
        out[mode] = sorted(({
            'ore': it['ore'], 'rock': it['rock'], 'share': r3(it['w'] / whole), 'cluster': GROUND_SETUP,
            'per_km2': it['per_km2'], 'grounds': it['grounds'],
            'share_is': 'worked out' if not it['tag'] or one_tag else 'by density only' if all(tags) else 'at most'}
            for it in items), key=lambda x: (-x['share'], x['ore'], x['rock']))
    return out


def build_ground(game, locs, ents, rocks):
    """({place code: {'mix': name, 'rocks': by mode, 'ground': the spot's own words}}) of the ground planets."""
    def rock_of(guid):
        rec = game.dc.by_guid.get(guid or '')
        code = short_record(rec['name']) if rec else None
        return (code, rocks[code]['ore'], rocks[code]['mode']) if code in rocks else None

    out = {}
    for pak, p in find_ground_ores(game, ents).items():
        at = next(i for i, e in enumerate(ents) if e['pak'] == pak)
        rec = locs.by_guid.get(ents[at]['smr']) if ents[at]['smr'] else None
        maps = [game.arc.read('Data\\' + p['texture'].replace('/', '\\') + t) for t in GROUND_TEXTURES]
        if not rec or rec['code'] not in locs.places or None in maps:
            print('  %s lists ores, but has no %s: left out' % (pak, 'map' if None in maps else 'place'))
            continue
        gm = GroundMap(maps[0], maps[1], p['radius'], p['sea'])
        by_n, sea = gm.land()
        guid_of = {(k, n): g for k in ('geology', 'soil') for n, g in enumerate(p[k])}
        land = {(k, guid_of[k, n]): v for (k, n), v in by_n.items() if (k, n) in guid_of}
        mix = ground_mix(p['rows'], land, rock_of)
        used = {}                       # ground name -> its kind and guid, for the grounds an ore names
        for row in p['rows']:
            for d in row.get('distributions') or []:
                if rock_of(d.get('entityClass')) and d.get('eDistType') in GROUND_TYPES:
                    used[d['name']] = (GROUND_TYPES[d['eDistType']], d['distGUID'])
        num = {g: k for k, g in guid_of.items()}
        towns = [(t, r, gm.around(pos, GROUND_NEAR_KM), gm.around(pos, GROUND_WIDE_KM))
                 for t, r, pos in ground_towns(ents, at)]
        grounds = {}
        for name, (kind, guid) in sorted(used.items()):
            g = {'kind': kind, 'name': ground_word(name, used)}
            if kind != 'tag':
                k = num[guid]
                g['land'] = r3(land.get((kind, guid), 0.0))
                on = [(t, r, near.get(k, 0.0), wide.get(k, 0.0)) for t, r, near, wide in towns]
                g['towns'] = [{'name': t, 'region': r, 'near': round(a, 2), 'wide': round(b, 2)}
                              for t, r, a, b in sorted(on, key=lambda x: (-round(x[3], 2), -round(x[2], 2), x[0]))
                              if a >= 0.9]                  # ranked by map name and cut in `put_map_names`
                count = defaultdict(lambda: [0, 0])
                for _t, r, a, _b in on:
                    if r:
                        count[r][0] += a >= 0.5
                        count[r][1] += 1
                g['regions'] = [{'name': r, 'towns': a, 'of': b} for r, (a, b) in
                                sorted(count.items(), key=lambda x: (-x[1][0] / x[1][1], x[0])) if a]
            grounds[name] = g
        # every named town with the share of each ground an ore stands on within GROUND_NEAR_KM of it (task T1074)
        by_town = {t: {'region': r, 'ground': {n: round(near.get(num[g], 0.0), 2) for n, (k, g) in sorted(used.items())
                                               if k != 'tag' and near.get(num[g], 0.0) >= 0.005}}
                   for t, r, near, _wide in towns}
        out[rec['code']] = {'mix': '%s resourceDistributions' % (p['texture'].rsplit('/', 1)[-1] + '.ale'),
                            'rocks': mix, 'ground': {'grounds': grounds, 'sea': r3(sea), 'towns': by_town}}
    return out


# =========================================================================== day and night (plans T1108, T1144)
# Whether a place has the sun needs four figures of its body. Three are the game's [game]: the hours one turn takes
# (`fRotationSpeed`, in the `General` part of the body's own file, <body>.ale: a chunk file of JSON), where the body
# stands in its system, and where the star's light stands (the SunLight entity of the star's container). A body
# turns about its own z axis, so only the direction from the body to the light counts, in the system's frame. The
# fourth, the angle a turn starts from, is in no game file we know of: daylight.hand.json gives it by the body's place
# id, with its source. Not by the hours: bodies with the same hours need not turn together (Crusader and Pyro V stand
# 17.85 degrees apart) [ref, VerseTime's angles; T1144].
# The angle joins two frames, and neither figure beside it is to be "corrected": the direction to the light is in the
# system's frame, a place's longitude in the body's own (`in_frame`), whatever the turn of the body's container is
# (microTech's half a turn, -85.23 degrees for all of Pyro's).
DAYLIGHT_SYSTEMS = ('nyxsystem', 'stantonsystem', 'pyrosystem')      # the systems read, by their root's name
DAY_KINDS = ('landing zone', 'outpost')         # the star map's places that are taken to stand on a body's ground
DAY_GROUND_M = 5000.0                           # one further from its body's middle height than this hangs in space
SUN_CLASS = 'SunLight'


def own_ale(game, pak):
    """The file a container keeps for itself, <container>.ale, unpacked (a planet's or a star's); None without one."""
    base, inner = game.arc.socpak_files(pak)
    ale = (inner or {}).get(pak.rsplit('\\', 1)[-1][:-len('.socpak')] + '.ale')
    return game.arc.socpak_read(base, ale) if ale else None


def sun_place(blob):
    """Where the star's light stands in its own container, in meters: the `Pos` of the SunLight entity in a star's
    .ale, a chunk file that holds its entities as CryXmlB. An entity with no `Pos` stands at the center. None when
    the file has no such entity."""
    at = (blob or b'').find(b'CryXmlB')
    if at < 0:
        return None
    for e in gamedata.cryxml_to_tree(blob[at:]).iter('Entity'):
        if e.get('EntityClass') == SUN_CLASS:
            return _floats(e.get('Pos'), 3, (0.0, 0.0, 0.0))
    return None


def sun_of(game, ents, i):
    """Where the light entity `i` turns under stands, in the system's frame: that of the nearest container above it
    that has one, turned and moved as that container is. None when none has."""
    p = ents[i]['parent']
    while p is not None:
        e = ents[p]
        at = sun_place(own_ale(game, e['pak']))
        if at is not None:
            r = _qrot(e['grot'], at)
            return tuple(a + b for a, b in zip(e['gpos'], r))
        p = e['parent']
    return None


def day_places(locs, bodies):
    """{entity number of a body: {place id: [x, y, z]}}: the places of DAY_KINDS on the ground of the `bodies` (their
    numbers in `locs.ents`), in whole meters in each body's own frame. A place is on the nearest body above its container.
    On the ground: within DAY_GROUND_M of the median distance of the body's own places from its center, a place with
    several containers counted by its lowest and given by the first of them on the ground."""
    on = defaultdict(dict)
    for code, p in locs.places.items():
        for i in locs.ents_of.get(code, ()) if p['kind'] in DAY_KINDS else ():
            at = locs.ents[i]['parent']
            while at is not None and at not in bodies:
                at = locs.ents[at]['parent']
            if at is not None:
                pos = in_frame(locs.ents, i, at)
                on[at].setdefault(p['place'], []).append((math.hypot(*pos), pos))
    out = {}
    for at, spots in on.items():
        level = statistics.median(min(spot)[0] for spot in spots.values())
        ground = {pid: next((pos for r, pos in spot if abs(r - level) <= DAY_GROUND_M), None) for pid, spot in spots.items()}
        out[at] = {pid: [int(round(c)) for c in pos] for pid, pos in ground.items() if pos}
    return out


def build_daylight(game, locs, place_of, starts, own, pieces=None):
    """({place id: its row}, {place id: {place id on its ground: [x, y, z]}}, {name: why it has no row}) of the bodies of
    DAYLIGHT_SYSTEMS, from `locs` (its entities are walk_hierarchy's) and `starts` (daylight.hand.json: the start angle by
    the body's place id). `place_of(entity)` gives a body's locations.json entry; `own` names the bodies whose places have
    their position there (`local`), so none here. A body with no start angle gets no row: an angle is never guessed. `pieces`,
    a dict, is filled for `build_grounds`: {place id of a body with a row: its planet_pieces, or in words why it has none}."""
    ents, turns, seen, parts = locs.ents, {}, set(), {}
    for i, e in enumerate(ents):
        top = e
        while top['parent'] is not None:
            top = ents[top['parent']]
        if top['in'] not in DAYLIGHT_SYSTEMS or '\\pu\\system\\' not in e['pak'] or e['pak'] in seen:
            continue
        seen.add(e['pak'])
        blob = own_ale(game, e['pak']) or b''
        hours = ground_value(blob, b'"fRotationSpeed"')
        if hours is None:
            continue                    # no planet file: not a body
        turns[i] = round(hours, 4)      # the file writes a 32-bit float: 2.48000002
        if pieces is not None and turns[i]:
            try:
                parts[i] = planet_pieces(blob)
            except NOT_READ as err:
                parts[i] = why_not(err)
    ground = day_places(locs, turns)    # by every body, the ones with no row too: a place there is on no other
    bodies, places, left_out = {}, {}, {}
    for i, hours in turns.items():
        e = ents[i]
        place = place_of(e) or {}
        name = place.get('name') or e['pak'].rsplit('\\', 1)[-1][:-len('.socpak')]
        start, sun = starts.get(place.get('place')), sun_of(game, ents, i)
        why = ('it does not turn' if not hours
               else 'no place on its ground' if name not in own and not ground.get(i)
               else 'no place in locations.json' if not place.get('place')
               else 'daylight.hand.json has no start angle for it' if not start
               else "no star's light found above it" if sun is None else None)
        if why:
            left_out[name] = why
            continue
        x, y, z = (a - b for a, b in zip(sun, e['gpos']))
        bodies[place['place']] = {
            'name': name, 'system': place['system'], 'hours': hours,
            'star_lon': round(math.degrees(math.atan2(y, x)), 4),
            'star_lat': round(math.degrees(math.atan2(z, math.hypot(x, y))), 4) + 0.0,      # + 0.0: never "-0.0"
            'start_deg': start['start_deg'], 'err_min': start['err_min'], 'start_from': start['from'],
            'checked_change': start['checked_change']}
        if pieces is not None:
            pieces[place['place']] = parts[i]
        if name not in own:
            places[place['place']] = sort_map(ground[i])
    return bodies, places, left_out


# =========================================================================== the ground of a place (plans T1148, T1150)
# Every planet file of the old kind (`bV5Planet` "eV4": all but Nyx I's) names its own grounds, `brushes`, and says
# which lies where: `brushIDLUT`, 128 x 128 numbers, the first index the temperature, the second the humidity [game].
# Which cell a point falls in is the arithmetic of the game's own shader (PlanetTerrainShading) [game, T1067, T1148]:
# u = longitude / 360 and v = 0.5 - latitude / 180; humidity and temperature are the red and the green of the body's own
# map there, half a cell of `splatMap` on, plus (local - 0.5) x influence. `local` is the climate map of the ground's
# ecosystem: `splatMap`'s third byte // 16 is its number in each cell. That map is laid in tiles, w / fFractalScale of them
# from pole to pole, shifted by each cell's `randomOffset`, blended over the four cells around and, toward the poles, with
# the same map laid on from above.
# Two things are not in the files read. What the influence (0 to 255) is divided by: 255 stands, and a place whose word
# changes at 127.5 is marked as mixed. And where Nyx I's trees stand: its file has no named grounds, but its plants with
# the rain, the warmth and the height each lives in, so its places say "trees can grow here", never "trees stand here".
LAND_POINTS, LAND_RING_M = 120, (60.0, 1000.0)      # the points a place's word is worked out from, spread evenly
LAND_FULL = (255.0, 127.5)                          # the influence is divided by the first, or by the second [verify]
LAND_SHARE = 0.6                                    # a word on fewer of the points than this: mixed ground
LAND_SNOW, LAND_ROCK = 45, 50                       # percent of a ground's surface: snow or ice, rock
LAND_SURFACES = frozenset(('sand', 'rock_dense', 'mat_default', 'soil', 'gravel', 'snow', 'ice_dense', 'metal_dense', 'mud',
                           'vegetation', 'grass', 'plastic_dense'))         # every one in build 5.0.205.51942 [game]
LAND_FOREST = re.compile(r'forest_|lush_forest')
LAND_NAMES = tuple((re.compile(a), b) for a, b in (                     # what a ground's own name says; the first that fits
    (r'snow|^ice|blue ice|icy_', 'snow'), (r'^trash', 'scrapyard'), (r'downtown|suburbs|industrial|panel_', 'city'),
    (r'acidic', 'acid'), (r'volcanic|lava|geyser|tarfield', 'volcanic'), (r'^mining', 'rock'), (r'road_painting', None),
    (r'desert.*(rock|hoodoo|spikes|eggs|cliff)', 'rock'), (r'desert|^salt|_sand_\d', 'desert'), (r'savanna', 'savanna'),
    (r'grassland|mossland', 'grass'), (r'^tundra', 'tundra'), (r'pole_area|rock|crystal|obsidian', 'rock')))
LAND_WORDS = frozenset(w for _, w in LAND_NAMES if w) | {'forest', 'barren'}
TREES_FOREST, TREES_SOME = 10.0, 0.5                # standing trees a point: a forest whatever the ground; some
TREE_MODEL = re.compile(r'objects/[^"]*flora/tree/[^"]*\.cg[fa]')
TREE_LIES = re.compile(r'debris|stump|fallen|_log|branch|root|bush|twig|leaf|sapling')      # a model that is no standing tree
TREE_TALL_M = 15.0                                  # a plant of Nyx I shorter than this stops no shot
# How much colder it is a meter above the sea. No figure of it is in a file read [inferred]: without one, trees would
# stand at every place of the arctic region and none at Stomper's Mine, where the user fought among them (Dec 23, 2026);
# any from 2 to 3.5 degrees a kilometer gives the same answer at 625 or more of its 635 outposts [game, T1152].
WARMTH_FALLS = 0.003
NO_GUID = '00000000-0000-0000-0000-000000000000'
GUID_KEY = re.compile(rb'"GUID"\s*:\s*"([0-9a-f-]{36})"')
GAS_GIANT = 'a gas giant: its places stand on platforms'
# what `build_grounds` reads beside the planets' own files, for Archive's index
LAND_FILES = re.compile(r'data\\(?:libs\\(?:ecosystems\\.*\.eco|objectpresets\\.*\.opr|planets\\climate_assets\\.*\.climasset)'
                        r'|textures\\planets\\(?:global|terrain)\\.*_(?:clim|hum_temp)\.dds(?:\.\d+)?)')


class NoGround(ValueError):
    """Why a body's ground is not worked out (`_meta.left_out_land`)."""


NOT_READ = (ValueError, LookupError, TypeError, AttributeError, ArithmeticError, struct.error)     # a file of another make


def why_not(e):
    return str(e) if isinstance(e, NoGround) else "its files are not as this reader knows them (%s: %s)" % (type(e).__name__, e)


def bc4(b):
    """The 16 values, 0 to 1, of one BC4 block: its two ends, then for each texel 3 bits into the palette between them (six
    steps when the first end is the higher, else four steps, 0 and 1)."""
    a, z = b[0], b[1]
    p = [a, z] + ([((7 - k) * a + k * z) / 7 for k in range(1, 7)] if a > z
                  else [((5 - k) * a + k * z) / 5 for k in range(1, 5)] + [0, 255])
    bits = int.from_bytes(b[2:8], 'little')
    return [p[bits >> 3 * i & 7] / 255 for i in range(16)]


class Bc5:
    """One level of a two-channel map (BC5). Only the blocks of 4 x 4 texels that are asked for are decoded, each once."""

    def __init__(self, raw, w, h):
        if len(raw) != w * h or w % 4 or h % 4 or not raw:
            raise NoGround('%d bytes are no BC5 level of %d x %d' % (len(raw), w, h))
        self.raw, self.w, self.h, self.blocks = raw, w, h, {}

    def texel(self, x, y):
        n = (y >> 2) * (self.w >> 2) + (x >> 2)
        block = self.blocks.get(n)
        if block is None:
            b = self.raw[16 * n:16 * n + 16]
            block = self.blocks[n] = tuple(zip(bc4(b[:8]), bc4(b[8:])))
        return block[(y & 3) * 4 + (x & 3)]

    def at(self, u, v, tiled=False):
        """The two channels at (u, v), between the four nearest texels, whose centers stand at .5: the map goes round in u,
        and in v when it is `tiled`, else it ends there."""
        x, y = u * self.w - .5, v * self.h - .5
        x0, y0 = math.floor(x), math.floor(y)
        fx, fy, x1, y1 = x - x0, y - y0, (x0 + 1) % self.w, y0 + 1
        y0, y1 = (y0 % self.h, y1 % self.h) if tiled else (min(max(y0, 0), self.h - 1), min(max(y1, 0), self.h - 1))
        (a, e), (b, f), (c, g), (d, h) = (self.texel(i, j) for i, j in ((x0 % self.w, y0), (x1, y0), (x0 % self.w, y1), (x1, y1)))
        wa, wb, wc, wd = (1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy
        return a * wa + b * wb + c * wc + d * wd, e * wa + f * wb + g * wc + h * wd


def bc5_map(arc, name, level=None):
    """A numbered level of a texture the archive keeps in parts (<name>.dds, its head and its smallest levels; then
    <name>.dds.1 and on, each twice as wide as the one before), the widest one if no `level` is given."""
    head = arc.read(name)
    if head is None:
        raise NoGround('no %s in the archive' % name.rsplit('\\', 1)[-1])
    if head[:4] != b'DDS ' or head[84:88] != b'DX10' or struct.unpack_from('<I', head, 128)[0] != 83:
        raise NoGround('%s is not a BC5 texture' % name.rsplit('\\', 1)[-1])
    h, w = struct.unpack_from('<II', head, 12)
    top = max((n for n in range(1, 16) if (name + '.%d' % n).lower() in arc.idx), default=0)
    level = level or top
    if not 0 < level <= top:
        raise NoGround('no level %d of %s' % (level, name.rsplit('\\', 1)[-1]))
    return Bc5(arc.read(name + '.%d' % level), w >> (top - level), h >> (top - level))


def planet_pieces(blob):
    """What `build_grounds` needs of a body's own file (`own_ale`'s: 154 MB for Nyx I), so that the file can go."""
    g = ground_value(blob, b'"General"') or {}
    sphere, kind = g.get('tSphere') or {}, g.get('bV5Planet')
    out = {'kind': kind, 'texture': sphere.get('sMaterialTerrainPlanet'), 'radius': sphere.get('fPlanetTerrainRadius')}
    if kind == 'eV5':
        return dict(out, rain=g['vAnnualRainfallRange'], warmth=g['vTemperatureRange'], plants=g['uniqueClimateAssetsGUIDs'])
    if kind != 'eV4':
        raise NoGround('a planet file of a kind this reader does not know: %s' % kind)
    if sphere.get('bGasGiant'):
        raise NoGround(GAS_GIANT)
    for key in ('brushIDLUT', 'objectPresetLUT'):
        t = out[key] = ground_value(blob, b'"%s"' % key.encode())
        if not isinstance(t, list) or [len(r) for r in t] != [128] * 128:
            raise NoGround('%s is not a table of 128 x 128' % key)
    w, h = ground_value(blob, b'"globalSplatXY"')

    def numbers(key, most=-1):
        """The text of the plain list of numbers after `key`, one piece a number: `most` of them, and what is left."""
        i = blob.index(b'[', blob.index(b'"%s"' % key))
        return blob[i + 1:blob.index(b']', i)].split(b',', most)
    cells = numbers(b'splatMap')
    if len(cells) != 4 * w * h:
        raise NoGround('splatMap has %d numbers, not 4 for each of %d x %d cells' % (len(cells), w, h))
    turned = [w, h] == ground_value(blob, b'"randomOffsetXY"')              # else the body has none: a table of 4 x 4
    layers = g['textureLayers']
    return dict(out, w=w, h=h, ecos=bytes(n >> 4 for n in map(int, cells[2::4])),
                shifts=bytes(map(int, numbers(b'randomOffset', w * h)[:w * h])) if turned else bytes(w * h),
                two=sphere['bRandomOffsetsIn2D'], repeat=w / sphere['fFractalScale'],
                influence=(layers['localHumidityInfluence'], layers['localTemperatureInfluence']),
                brushes=[land_word(b, layers['groundLayers']) for b in g['brushes']],
                ecosystems=g['uniqueEcoSystemsGUIDs'], presets=g['uniqueObjectPresetsGUIDs'])


def land_word(brush, layers):
    """The plain word for one of a planet's named grounds (`brushes`), or None: paint on a road. `layers` are the planet's
    `groundLayers`, by whose numbers the brush says what its surface is made of."""
    of = Counter()
    for l in brush['surfaceBrush']['weightedLayerTextures']:
        surface = layers[l['layerIndex']]['surfaceTypeName']
        if surface not in LAND_SURFACES:
            raise NoGround('a surface this reader does not know: %s' % surface)
        of[surface] += l['probability']
    whole, name = sum(of.values()) or 1, brush['name'].lower()
    if LAND_FOREST.search(name):
        return 'forest'
    if 100 * (of['snow'] + of['ice_dense']) >= LAND_SNOW * whole:
        return 'snow'
    return next((word for rx, word in LAND_NAMES if rx.search(name)),       # else the name is only a color
                'rock' if 100 * of['rock_dense'] >= LAND_ROCK * whole else 'barren')


def standing_trees(preset):
    """How many standing trees an object preset lays at one of its points, on the average."""
    n = 0.0
    for g in preset['ObjectPresetGroups']:
        models = (TREE_MODEL.fullmatch((o.get('sPath') or '').lower()) for o in g.get('BrushProperties') or ())
        n += g['probability'] / 100 * sum(1 for m in models if m and not TREE_LIES.search(m[0].rsplit('/', 1)[-1]))
    return n


class Climate:
    """Which cell of its 128 x 128 tables a point of an old-kind planet falls in. `p`: its `planet_pieces`; `whole`: the body's
    own map; `tiles`: {number of an ecosystem in `splatMap`: its climate map}, one it has no map for moving nothing."""

    def __init__(self, p, whole, tiles):
        self.p, self.whole, self.tiles = p, whole, tiles

    def local(self, x, y, z, u, v):
        """(humidity, temperature), 0 to 1, of the ecosystems' own maps under the direction (x, y, z), at (u, v)."""
        w, h, repeat = self.p['w'], self.p['h'], self.p['repeat']
        px, py = u * w, v * h
        cx, cy = int(px), int(py)
        fx, fy = (t * t * t * (t * (t * 6 - 15) + 10) for t in (px - cx, py - cy))
        up = min(max(z * z * 10 - 1.5, 0.0), 1.0)                           # how much of the map laid on from above counts
        two = self.p['two']
        flat, k = (.5 / (1 + abs(z))), repeat * (1.11 if two else 1.0)
        maps = [m for m in ((u * 2 * repeat, v * repeat, 1 - up), ((x * flat + .5) * k, (y * flat + .5) * k, up)) if m[2]]
        hum = temp = 0.0
        for i, j, part in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
            n = min(cy + j, h - 1) * w + (cx + i) % w
            tile, o = self.tiles.get(self.p['ecos'][n]), self.p['shifts'][n]
            ox, oy = (o % 16 / 16, o // 16 / 16) if two else (o / 256, o / 256)
            for a, b, share in maps:
                q = tile.at((a + ox) % 1.0, (b + oy) % 1.0, True) if tile else (.5, .5)
                hum, temp = hum + q[0] * part * share, temp + q[1] * part * share
        return hum, temp

    def cells(self, d):
        """[(row, column)] under the unit vector `d` from the planet's center, by each reading of LAND_FULL."""
        x, y, z = d
        u, v = math.atan2(y, x) / math.tau % 1.0, 0.5 - math.asin(min(max(z, -1.0), 1.0)) / math.pi
        at, local = self.whole.at(u + .5 / self.p['w'], v + .5 / self.p['h']), self.local(x, y, z, u, v)
        out = []
        for full in LAND_FULL:
            hum, temp = (min(max(int((g + (l - .5) * i / full) * 128), 0), 127)
                         for g, l, i in zip(at, local, self.p['influence']))
            out.append((temp, hum))
        return out


def land_points(pos):
    """LAND_POINTS unit vectors from a body's center, spread evenly over the ring LAND_RING_M around the place at `pos`."""
    r = math.hypot(*pos)
    up = [c / r for c in pos]
    side = (0.0, 0.0, 1.0) if abs(up[2]) < .9 else (1.0, 0.0, 0.0)
    a = [up[1] * side[2] - up[2] * side[1], up[2] * side[0] - up[0] * side[2], up[0] * side[1] - up[1] * side[0]]
    a = [c / math.hypot(*a) for c in a]
    b = [up[1] * a[2] - up[2] * a[1], up[2] * a[0] - up[0] * a[2], up[0] * a[1] - up[1] * a[0]]
    low, high = (m * m for m in LAND_RING_M)
    out = []
    for i in range(LAND_POINTS):
        q, t = math.sqrt(low + (high - low) * (i + .5) / LAND_POINTS), (i + .5) * 2.399963229728653     # the golden angle
        d = [p + q * (math.cos(t) * m + math.sin(t) * n) for p, m, n in zip(pos, a, b)]
        n = math.hypot(*d)
        out.append(tuple(c / n for c in d))
    return out


def ground_of_place(climate, pos, trees):
    """(the word for the ground around `pos` or None, whether it is mixed, the standing trees a point). `trees`: by object
    preset's number."""
    p, got = climate.p, []
    under = [climate.cells(d) for d in land_points(pos)]
    for cells in zip(*under):                       # by each reading of the local maps' weight
        words = Counter(w for w in (p['brushes'][n] if n < len(p['brushes']) else None
                                    for n in (p['brushIDLUT'][r][c] for r, c in cells)) if w)
        stand = sum(trees[p['objectPresetLUT'][r][c]] for r, c in cells) / len(cells)
        word, n = words.most_common(1)[0] if words else (None, 0)
        got.append(('forest' if word and stand >= TREES_FOREST else word, n / (sum(words.values()) or 1), stand))
    (word, share, stand), (other, _, _) = got
    return word, bool(word) and (other != word or share < LAND_SHARE), stand


def guid_files(arc, ending, wanted):
    """{guid: (file name, the file)} of the archive's JSON files with that ending whose own GUID is in `wanted`: a file is
    parsed only then. Some are not clean UTF-8. One that cannot be parsed is as if it were not there."""
    out = {}
    for name in sorted(n for n in arc.idx if n.endswith(ending)):
        raw = arc.read(name)
        m = GUID_KEY.search(raw)
        if m and m[1].decode() in wanted:
            try:
                out[m[1].decode()] = name.rsplit('\\', 1)[-1], json.loads(raw.decode('utf-8', 'replace'))
            except ValueError:
                continue
    return out


def tall_trees(plants):
    """The living trees of TREE_TALL_M or more among `guid_files`' plants."""
    return [a for name, a in plants if 'dead' not in name and max(
        (s['assetSizeY'] * s['vRandomScale'][1] for s in a['subAssets'] if '/flora/tree/' in s['geomPath'].lower()), default=0) >= TREE_TALL_M]


def trees_fit(p, hum_temp, plants, pos):
    """Whether one of `plants` can live at `pos` on a planet of the new kind, by its rain, its warmth and its height above
    the sea; not whether one stands there."""
    r = math.hypot(*pos)
    high = r - p['radius']
    at = hum_temp.at(math.atan2(pos[1], pos[0]) / math.tau % 1.0, 0.5 - math.asin(pos[2] / r) / math.pi)
    rain, warmth = (a + c * (b - a) for c, (a, b) in zip(at, (p['rain'], p['warmth'])))
    warmth -= max(high, 0.0) * WARMTH_FALLS
    return any(a['minAnnualRainfall'] <= rain <= a['maxAnnualRainfall'] and a['minTemperature'] <= warmth <= a['maxTemperature']
               and a['minElevation'] <= high <= a['maxElevation'] for a in plants)


def build_grounds(game, bodies, places, pieces, own_places):
    """({'lands', 'mixed', 'trees', 'trees_fit'} of daylight.json, {name: why it has none of them}). `bodies` and `places` are
    `build_daylight`'s, and each body whose places all have one word gets it as its `land`; `pieces` is
    {place id of a body: its planet_pieces, or in words why it has none}; `own_places`: the entries of locations.json that have
    their position there (`local`) and their word (`land`). A body that cannot be read is left out, and the rest is built."""
    arc, out, left_out = game.arc, {k: {} for k in ('lands', 'mixed', 'trees', 'trees_fit')}, {}
    good = {key: p for key, p in pieces.items() if not isinstance(p, str)}
    wanted = lambda k: {g for p in good.values() for g in p.get(k, ())} - {NO_GUID}         # noqa: E731
    ecosystems, plants = guid_files(arc, '.eco', wanted('ecosystems')), guid_files(arc, '.climasset', wanted('plants'))
    presets, stand, maps = guid_files(arc, '.opr', wanted('presets')), {NO_GUID: 0.0}, {NO_GUID: None}

    def file_of(files, guid, what):
        if guid not in files:
            raise NoGround('no readable %s %s in the archive' % (what, guid))
        return files[guid]

    def tile(guid):
        """An ecosystem's climate map, 256 x 256 whatever its widest is; None for no ecosystem."""
        if guid not in maps:
            name = file_of(ecosystems, guid, 'ecosystem')[1]['Textures']['ecoSystemClimateTexture']
            maps[guid] = bc5_map(arc, 'Data\\Textures\\planets\\terrain\\%s.dds' % name.rsplit('.', 1)[0].replace('/', '\\'), 4)
        return maps[guid]

    def trees_of(guid):
        if guid not in stand:
            stand[guid] = standing_trees(file_of(presets, guid, 'object preset')[1])
        return stand[guid]

    def named(key, p):
        folder = 'Data\\' + p['texture'].rsplit('/', 1)[0].replace('/', '\\') + '\\'
        stem = folder.split('\\')[-2]                                       # not the texture's: pyro2_planet.mtl
        name = next((n for n in (folder + stem + a for a in ('_clim.dds', '_global_clim.dds')) if n.lower() in arc.idx), None)
        if name is None:
            raise NoGround('no climate map of %s in the archive' % stem)
        climate = Climate(p, bc5_map(arc, name), {n: tile(p['ecosystems'][n]) for n in sorted(set(p['ecos']))})
        trees = {n: trees_of(p['presets'][n]) for n in {n for row in p['objectPresetLUT'] for n in row}}
        spots = places.get(key) or {}
        got = {pid: ground_of_place(climate, pos, trees) for pid, pos in spots.items()}
        words = {pid: word for pid, (word, _, _) in got.items() if word}
        some = [pid for pid, (word, _, n) in got.items() if word and word != 'forest' and n >= TREES_SOME]
        if len(words) == len(spots) and len(set(words.values())) == 1:
            bodies[key]['land'] = next(iter(words.values()))
        return {'lands': sort_map(words), 'mixed': sorted(pid for pid, x in got.items() if x[1]), 'trees': sorted(some)}

    def new_kind(key, p):
        rows = [e for e in own_places if (e['body'], e['system']) == (bodies[key]['name'], bodies[key]['system'])
                and e['kind'] == 'outpost' and e.get('land') != 'forest']
        if not rows:
            raise NoGround('a planet of the new kind: its grounds have no names')
        tall = tall_trees([file_of(plants, g, 'plant') for g in p['plants'] if g != NO_GUID])
        hum_temp = bc5_map(arc, 'Data\\%s_hum_temp.dds' % p['texture'].replace('/', '\\'))
        return {'trees_fit': sorted(e['place'] for e in rows if trees_fit(p, hum_temp, tall, e['local']))}

    for key, p in pieces.items():
        try:
            if isinstance(p, str):
                raise NoGround(p)
            got = (new_kind if p['kind'] == 'eV5' else named)(key, p)
        except NOT_READ as e:
            left_out[bodies[key]['name']] = why_not(e)
            continue
        for table, rows in got.items():
            if rows:
                out[table][key] = rows
    return {k: sort_map(v) for k, v in out.items()}, left_out


# =========================================================================== a planet's own places (task T1074)
SURFACE_FILE = ROOT / 'tools' / 'scguide' / 'kb' / 'surface.py'
SURFACE_KINDS = {'region': 'region', 'town': 'settlement', 'site': 'outpost'}
# the fields of a surface place beside the table's own, as `surface.read_planet` names them
SURFACE_FIELDS = ('use', 'land', 'run_by', 'stance', 'armistice', 'radius', 'pads', 'freight', 'med_beds', 'turrets')
# ground with no name of its own, by the start of its entity name (the names the planet's file repeats) [game]
SURFACE_PATTERNS = (
    ('cluster_ht_a_meteorite_probe_', 'Meteorite field', 'point of interest'),
    ('location_org_a_meteorite_', 'Meteorite field', 'point of interest'),
    ('location_ht_a_probe_', 'Probe', 'point of interest'), ('location_ht_a_campsite_', 'Campsite', 'point of interest'),
    ('location_ht_a_game_logic_', 'Unoccupied Territory', 'point of interest'),
    ('location_ht_a_communications_xs_001 (Survey Site)', 'Survey Site', 'point of interest'),
    ('location_ht_a_cave_', 'Cave', 'point of interest'), ('location_org_a_cave_', 'Cave', 'point of interest'),
    ('ht_a_terraformer_med_a', 'Terraformer', 'terraformer'), ('shipgraveyard_0', 'Ship graveyard', 'point of interest'))


def crc32c(data):
    """CRC-32C (Castagnoli) of some bytes."""
    c = 0xFFFFFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0x82F63B78 if c & 1 else c >> 1
    return c ^ 0xFFFFFFFF


def location_id(guid):
    """The number Game.log prints for a place in `<Update Inventory Location> ... Location [a] -> [b]`: CRC-32C of
    its star-map record's guid, each 8-byte half byte-reversed. Worked out from the logs and right on all 39 places
    whose number and code both stand in them [seen, Dec 19, 2026]. The places a planet's own file holds have no
    star-map record, and their numbers were not found in any game file."""
    b = bytes.fromhex(guid.replace('-', ''))
    return crc32c(b[7::-1] + b[:7:-1])


def log_numbers(guids):
    """{star-map code: the number Game.log prints for it} of `guids`, {code: its record's guid} for every star-map
    record of the build (T1080). Two records on one number would name each other's place, so neither gets one."""
    by = defaultdict(list)
    for code, guid in guids.items():
        by[location_id(guid)].append(code)
    return {codes[0]: n for n, codes in by.items() if len(codes) == 1}


def put_log_numbers(entries, numbers):
    """Sets `log_id` on each entry of locations.json whose key is a star-map record's code, in the record's case or
    in the one a terrain line prints ('Nyx1', 'nyx1'). A quantum target's entity name (`LOC_RR_S3_L1`) gets none: it
    is the same place by its `place`."""
    low = {code.lower(): n for code, n in numbers.items()}
    for key, e in entries.items():
        n = low.get(key.lower())
        if n is not None and 'local' not in e:
            e['log_id'] = n


def surface_entries(planet, rows):
    """{entity name as Game.log prints it: entry of locations.json} of one planet's records (`surface.read_planet`).
    `local` is meters from the planet's center, the figures the log's grid lines print; the planet turns, so there
    is no fixed `pos`.
    `map_name`: the name a town stands under on the star map, its main site's (`map_guess`: its largest site's, for a
    town with no guild hall; `surface.map_site`)."""
    out = {}
    for pid, v in rows.items():
        e = {'name': v['name'], 'short': v['name'], 'kind': SURFACE_KINDS[v['kind']], 'body': planet['name'],
             'system': planet['system'], 'place': pid, 'src': 'game', 'local': v['pos'],
             'region': rows[v['region']]['name'] if v.get('region') else None,
             'town': rows[v['town']]['name'] if v.get('town') else None,
             'guild_hall': bool(v.get('guild_halls')) or None, 'map_name': v.get('map_name'), 'map_guess': v.get('map_guess')}
        e.update((k, v.get(k)) for k in SURFACE_FIELDS)
        out[v['code']] = {k: x for k, x in e.items() if x is not None}
    return out


def put_map_names(grounds, entries):
    """Puts each town's `map_name` and `map_guess` (task T1081) on the ground spots' towns, `grounds` = {spot: its
    `ground` of `build_ground`}, and cuts each ground's own towns to GROUND_TOWNS: the towns a user can find first (a
    guild hall's site), then those whose map name is a guess, then those with none, each in the order it had."""
    by = {(e['name'], e.get('region')): e for e in entries.values() if e['kind'] == 'settlement'}

    def put(name, t):
        e = by.get((name, t['region'])) or {}
        t.update((k, e[k]) for k in ('map_name', 'map_guess') if e.get(k))
    for g in grounds.values():
        for name, t in g['ground']['towns'].items():
            put(name, t)
        for x in g['ground']['grounds'].values():
            if x.get('towns'):
                for t in x['towns']:
                    put(t['name'], t)
                x['towns'] = sorted(x['towns'], key=lambda t: 2 if not t.get('map_name') else 1 if t.get('map_guess') else 0)[:GROUND_TOWNS]


def surface_ground(root, entries):
    """{town's entity name: {'sites': [entity names]}}: the ground with no name of its own (camps, probes, unoccupied
    plots), by the named town it belongs to. The log names these as they load, which they do only close by [seen]."""
    out = {}
    for reg in surface.children(root):
        for tw in surface.children(reg):
            town = tw.get('entityName') or ''
            sites = sorted(lo.get('entityName') for lo in surface.children(tw)
                           if lo.get('entityName') and lo.get('entityName') not in entries)
            if town in entries and sites:
                out[town] = {'sites': sites}
    return dict(sorted(out.items()))


def build_surface(game):
    """(entries, patterns, ground, records): for locations.json from every planet of `surface.PLANETS` its named
    places, the patterns of the unnamed ground, and the unnamed ground by town; and each named place's whole record as
    `surface.read_planet` gives it, by its entity name, for the tables that need more of it (`build_guild_jobs`)."""
    declared = {r['guid'].lower(): short_record(r['name']) for r in game.dc.records
                if r['struct'] == 'LocationEntityDeclaration' and r['guid']}

    def read(pak):
        base, inner = game.arc.socpak_files(pak)
        return {e[0].replace('\\', '/'): game.arc.socpak_read(base, e) for k, e in (inner or {}).items()
                if k.endswith(('.xml', '.entxml'))}

    def parse(blob):
        return gamedata.cryxml_to_tree(blob) if blob[:7] == b'CryXmlB' else ET.fromstring(blob)

    entries, patterns, ground, records = {}, [], {}, {}
    tiles = surface.Tiles(read, parse, declared)
    for planet in surface.PLANETS:
        files = read(planet['pak'])
        if not files:
            continue
        rows = surface.read_planet(planet, files, parse, tiles)
        records.update((v['code'], v) for v in rows.values())
        here = surface_entries(planet, rows)
        entries.update(here)
        ground.update(surface_ground(parse(surface.own_file(planet, files)), here))
        patterns += [{'prefix': a, 'name': b, 'kind': k, 'body': planet['name'], 'system': planet['system'], 'src': 'game'}
                     for a, b, k in SURFACE_PATTERNS]
    return entries, patterns, ground, records


def slot_inside(pak):
    """What a container that binds a slot preset is, by the folder it sits in: "cave" (`\\cave\\`), "station"
    (`\\station\\`), else "location" [game: the container's path]."""
    return 'cave' if '\\cave\\' in pak else 'station' if '\\station\\' in pak else 'location'


def slot_places(game, ents, locs, slot_info):
    """{place code: {slot preset: set of `slot_inside` words}}: where the hierarchy puts each container that binds a
    slot preset holding a rock (`slot_info`'s keys), by `container_places` (the nearest star-map record above the
    container, at every place the container is used)."""
    slot_guids = {r['guid']: short_record(r['name']) for r in game.dc.records
                  if r['struct'] == SLOT_PRESET_STRUCT and short_record(r['name']) in slot_info}

    def code_of_ent(e):
        a = locs.by_guid.get(e['smr']) if e['smr'] else None
        return a['code'] if a and a['code'] in locs.places else None

    cplaces = container_places(ents, code_of_ent)
    members = defaultdict(lambda: defaultdict(set))
    for pak, names in find_slot_presets(game, cplaces, slot_guids).items():
        for code in cplaces.get(pak, ()):
            for name in names:
                members[code][name].add(slot_inside(pak))
    return {code: dict(v) for code, v in members.items()}


# =========================================================================== locations
STAR_SYSTEM = {'StantonStar': 'Stanton', 'PyroStar': 'Pyro', 'NyxStar': 'Nyx'}
LPOINT_RE = re.compile(r'^((?:Stanton|Pyro)\d+)_L(\d)$')
SUBCLUSTER_RE = re.compile(r'^((?:Stanton|Pyro)\d+)_L(\d)_\d\d$')
# Belts and rings whose star-map record has a blank name (or no record): name from the global.ini
# key given here. The pairing of key to place is by name, not stated in the game files.
REGIONS = {
    'GlaciemRing': ('Nyx_AsteroidBelt1', 'Nyx', 'glaciemring'),
    'KeegerBelt': ('Nyx_AsteroidBelt2', 'Nyx', 'keegerbelt'),
    'OOC_AaronHalo': ('AaronHalo', 'Stanton', 'aaronhalo'),
}


# Records that are never a location the log names: hospital and clinic sub-records inside a station or
# city (a respawn there logs the station or city), and private mining-claim markers.
LEFT_OUT_KINDS = {'clinic', 'mining claim'}
# kinds that get a position (`pos`, meters in the system's own coordinates)
POS_KINDS = {'star', 'planet', 'moon', 'station', 'landing zone', 'gateway', 'field', 'lagrange point'}


class Locations:
    def __init__(self, game, ents, presets_by_pak):
        self.g = game
        self.ents = ents
        dc = game.dc
        self.types = {r['name']: dc.record(r, 0)['name'] for r in dc.records if r['struct'] == 'StarMapObjectType'}
        self.smo = {}                      # code -> info
        self.by_guid = {}
        for r in dc.records:
            if r['struct'] != 'StarMapObject':
                continue
            d = dc.record(r, 1)
            code = short_record(r['name'])
            lp = d.get('locationParams') or {}
            info = {'code': code, 'guid': r['guid'], 'file': r['file'], 'name_key': d.get('name') or '',
                    'name': game.label(d.get('name')), 'nav': d.get('navIcon'), 'type': self.types.get(d.get('type'), ''),
                    'parent': short_record(d['parent']) if d.get('parent') else None,
                    'enter': bool(lp.get('setEntityLocationOnEnter')), 'respawn': d.get('respawnLocationType')}
            self.smo[code] = info
            self.by_guid[r['guid']] = info
        # which entities point at which record
        self.ents_of = defaultdict(list)
        for i, e in enumerate(ents):
            if e['smr'] and e['smr'] in self.by_guid:
                self.ents_of[self.by_guid[e['smr']]['code']].append(i)
        self.presets_by_pak = presets_by_pak
        self.spot_codes = set()            # records that are a mining spot (fills kind 'field')
        self._body, self._system = {}, {}

    # ---------------------------------------------------------------- classification
    def is_template(self, s):
        f = s['file'].lower()
        return ('/mission_item/' in f or '/player_related/' in f or 'template' in s['code'].lower()
                or s['code'] == 'PlaceholderStarMapRecord')

    def kind(self, s):
        code, name, t, nav = s['code'], s['name'], s['type'], s['nav']
        if t == 'SolarSystem':
            return 'system'
        if t == 'Star':
            return 'star'
        if t == 'Planet':
            return 'planet'
        if t == 'Moon':
            return 'moon'
        if t == 'CardinalPoint':
            return 'orbital marker'
        if code in REGIONS:
            return 'belt'
        if t == 'LandingZone' or nav == 'LandingZone':
            return 'landing zone'
        if code.startswith('RR_JP_'):
            return 'gateway'
        if t in ('JumpPoint', 'ManmadeJumpPoint') or (t == 'Anomaly' and 'Jump Point' in name):
            return 'jump point'
        if LPOINT_RE.match(code):
            return 'field' if code in self.spot_codes else 'lagrange point'
        if SUBCLUSTER_RE.match(code):
            return 'asteroid cluster'
        if code.startswith('PrivateMiningPoint'):
            return 'mining claim'
        if code.startswith('AsteroidCluster_MiningBase'):
            return 'asteroid base'
        if t in ('Asteroid', 'Asteroid_ValidQT'):
            return 'field' if (name.startswith('Cluster ') or name.endswith(' Cluster')) else 'asteroid base'
        if s['respawn'] in ('Hospital', 'CriminalHospital') and \
                re.search(r'clinic|hospital|medstation|medical|health', name, re.I):
            return 'clinic'
        if t in ('Outpost', 'Outpost_InvalidQT'):
            return 'outpost'
        if 'Comm Array' in name:
            return 'comm array'
        if code.startswith('TransitPoint'):
            return 'transit point'
        if nav == 'Station' or name.endswith(' Station'):
            return 'station'
        if t in ('PointOfInterest', 'NavPoint', 'Anomaly', 'Manmade', 'Manmade_VisibleOnInteraction'):
            return 'point of interest'
        return 'other'

    def display_name(self, s):
        if s['code'] in REGIONS:
            return self.g.labels.get(REGIONS[s['code']][0].lower(), '')
        return s['name']

    def system(self, code):
        if code in self._system:
            return self._system[code]
        self._system[code] = None
        s = self.smo.get(code)
        out = None
        if s:
            if s['type'] == 'SolarSystem':
                out = s['name'].replace(' System', '') if valid_name(s['name']) else None
            elif code in STAR_SYSTEM:
                out = STAR_SYSTEM[code]
            elif code in REGIONS:
                out = REGIONS[code][1]
            elif s['parent']:
                out = self.system(s['parent'])
            if not out:
                for i in self.ents_of.get(code, []):
                    out = {'stantonsystem': 'Stanton', 'pyrosystem': 'Pyro', 'nyxsystem': 'Nyx'}.get(self.root_of(i))
                    if out:
                        break
        self._system[code] = out
        return out

    def root_of(self, i):
        e = self.ents[i]
        while e['parent'] is not None:
            e = self.ents[e['parent']]
        return e['in']

    def body(self, code):
        """Name of the planet or moon a place is on or at (L-point -> its planet), else a ring/belt."""
        if code in self._body:
            return self._body[code]
        self._body[code] = None
        s = self.smo.get(code)
        out = None
        if s:
            if s['type'] in ('Planet', 'Moon'):
                out = s['name']
            elif code in REGIONS:
                out = self.display_name(s)
            else:
                m = LPOINT_RE.match(code) or SUBCLUSTER_RE.match(code)
                if m and m.group(1) in self.smo:
                    out = self.smo[m.group(1)]['name']
            if not out:
                for i in self.ents_of.get(code, []):
                    p = self.ents[i]['parent']
                    while p is not None and not out:
                        e = self.ents[p]
                        a = self.by_guid.get(e['smr']) if e['smr'] else None
                        if a and a['code'] != code:
                            if a['type'] in ('Planet', 'Moon'):
                                out = a['name']
                            elif LPOINT_RE.match(a['code']):
                                out = self.body(a['code'])
                            if out or a['type'] in ('Star',):
                                break
                        p = e['parent']
                    if out:
                        break
            if not out and s['parent'] and s['parent'] not in STAR_SYSTEM:
                out = self.body(s['parent'])
            if not out:
                for i in self.ents_of.get(code, []):
                    chain = []
                    p = i
                    while p is not None:
                        chain.append(self.ents[p]['in'] + ' ' + self.ents[p]['pak'])
                        p = self.ents[p]['parent']
                    for rcode, (_k, _sys, folder) in REGIONS.items():
                        if rcode in self.smo and any(folder in c for c in chain):
                            out = self.display_name(self.smo[rcode])
                    if out:
                        break
        self._body[code] = out
        return out

    def planet_named(self, name, system):
        """The code of the one Planet record named `name` in `system`, else None (none, or two)."""
        if not name:
            return None
        hits = [c for c, s in self.smo.items() if s['type'] == 'Planet' and s['name'] == name
                and not self.is_template(s) and self.system(c) == system]
        return hits[0] if len(hits) == 1 else None

    def moon_named(self, name, planet_code):
        """The code of the one Moon record named `name` whose record's parent is `planet_code`, else None."""
        if not name or not planet_code:
            return None
        hits = [c for c, s in self.smo.items() if s['type'] == 'Moon' and s['name'] == name
                and not self.is_template(s) and s['parent'] == planet_code]
        return hits[0] if len(hits) == 1 else None

    def planet_code(self, code):
        """The star-map record of the planet a place is or orbits (plan T277 §4.4, stage PG): a Planet's
        own record; a Moon's `parent` when that is a Planet record [game]; for any other place the
        Planet record its `body` names in its system. Else None (a belt, a cluster, a moon whose parent
        is not a planet)."""
        s = self.smo.get(code)
        if not s:
            return None
        if s['type'] == 'Planet':
            return code
        if s['type'] == 'Moon':
            p = self.smo.get(s['parent']) if s['parent'] else None
            return s['parent'] if p and p['type'] == 'Planet' else None
        return self.planet_named(self.body(code), self.system(code))

    def short(self, s, kind, system):
        name = self.display_name(s)
        m = re.match(r'^([A-Z]{3})-(L\d) ', name)
        if kind == 'station' and m:
            return '%s-%s' % m.groups()
        m = re.match(r'^([A-Z]{3}) (L\d)(-[A-Z])?$', name)
        if m:
            base = '%s-%s%s' % (m.group(1), m.group(2), m.group(3) or '')
            return base + (' field' if kind == 'field' else '')
        if kind == 'field' and re.match(r'^PYR\d L\d$', name):
            return name + ' field'
        if kind == 'gateway':
            return '%s (%s)' % (name, system)
        if kind == 'station' and name.startswith("People's Service Station "):
            return name[len("People's "):]      # Nyx's four: a card cut the one word that tells them apart (T1084);
                                                # their key stays the whole name's (`build`)
        return name

    # ---------------------------------------------------------------- build
    def build(self):
        g = self.g
        places = {}                        # code -> entry (without the key)
        for code, s in sorted(self.smo.items()):
            if self.is_template(s) or s['type'] == 'CardinalPoint':
                continue
            if code not in REGIONS and not valid_name(s['name']):
                continue
            if code in REGIONS and not valid_name(self.display_name(s)):
                continue
            if not (self.ents_of.get(code) or s['enter'] or s['type'] in ('SolarSystem', 'Star')
                    or code in REGIONS):
                continue
            system = self.system(code)
            if not system:
                continue
            kind = self.kind(s)
            if kind in LEFT_OUT_KINDS:
                continue
            places[code] = {'name': self.display_name(s), 'short': self.short(s, kind, system), 'kind': kind,
                            'body': self.body(code), 'system': system}
            if kind in POS_KINDS and self.ents_of.get(code):
                gp = self.ents[self.ents_of[code][0]]['gpos']
                places[code]['pos'] = [int(round(c)) for c in gp]
        # Aaron Halo has a container but no star-map record: add it by its entity name
        if 'OOC_AaronHalo' not in places and any(e['entity'] == 'OOC_AaronHalo' for e in self.ents):
            nm = g.labels.get('aaronhalo', '')
            if nm:
                places['OOC_AaronHalo'] = {'name': nm, 'short': nm, 'kind': 'belt', 'body': None, 'system': 'Stanton'}
        # place ids: from the short name; any id two records would share falls back to the record code
        sl = defaultdict(list)
        for code, p in places.items():
            sl[slug(p['name'] if p['short'].startswith('Service Station ') else p['short'])].append(code)
        for sid, codes in sl.items():
            for code in codes:
                places[code]['place'] = sid if len(codes) == 1 else slug(code)
        self.place_of_code = {c: p['place'] for c, p in places.items()}
        self.places = places

        entries = {}
        notes = {}

        def put(key, entry):
            if key and key not in entries:
                entries[key] = entry

        for code, p in places.items():
            put(code, dict(p, src='game'))
        # quantum-target family: entity names in the object containers
        ent_targets = defaultdict(set)
        for e in self.ents:
            if e['smr'] and e['smr'] in self.by_guid:
                c = self.by_guid[e['smr']]['code']
                if c in places:
                    ent_targets[e['entity']].add(c)
        if 'OOC_AaronHalo' in places:
            ent_targets['OOC_AaronHalo'].add('OOC_AaronHalo')
        skipped_ambiguous = []
        for ent, codes in sorted(ent_targets.items()):
            if ent in entries:
                continue
            if len(codes) == 1:
                put(ent, dict(places[next(iter(codes))], src='game'))
            elif len(codes) <= 6:
                put(ent, self._candidates([places[c] for c in sorted(codes)],
                                          'The game uses this code for %d places; the inventory location '
                                          'logged on arrival tells which.' % len(codes)))
            else:
                skipped_ambiguous.append((ent, len(codes)))
        # display names, as printed in "Projected Start Location is <name>" and refinery notices
        TRAVEL = {'system', 'star', 'planet', 'moon', 'landing zone', 'station', 'gateway', 'field',
                  'lagrange point', 'asteroid base', 'outpost', 'jump point', 'comm array', 'transit point',
                  'belt', 'asteroid cluster', 'point of interest', 'clinic'}
        by_name = defaultdict(list)
        for code, p in places.items():
            if p['kind'] in TRAVEL:
                by_name[p['name']].append(code)
        for name, codes in sorted(by_name.items()):
            if name in entries:
                continue
            if len(codes) == 1:
                put(name, dict(places[codes[0]], src='game'))
            elif len(codes) <= 4:
                put(name, self._candidates([places[c] for c in sorted(codes)],
                                           'Several places share this name; the code logged next to it tells which.'))
        # orbital markers OM-1 .. OM-6 (the CardinalPoint record names them Nav_<n>)
        for n in range(1, 7):
            nm = g.labels.get('nav_%d' % n)
            if nm:
                put(nm, {'name': nm, 'short': nm, 'kind': 'orbital marker', 'body': None, 'system': None,
                         'place': None, 'src': 'game',
                         'note': 'Orbital marker %d. Every planet and moon has one; the log line does not say '
                                 'which body it belongs to.' % n})
        # dynamic codes: <record>_<entity id>, from the mission and player marker records
        patterns = []
        for code, s in sorted(self.smo.items()):
            f = s['file'].lower()
            if ('/mission_item/' in f or '/player_related/' in f) and valid_name(s['name']) \
                    and 'template' not in code.lower():
                patterns.append({'prefix': code + '_', 'name': s['name'], 'kind': 'mission marker'
                                 if '/mission_item/' in f else 'player marker', 'src': 'game'})
        self.skipped_ambiguous = skipped_ambiguous
        return entries, patterns, notes

    @staticmethod
    def _candidates(ps, note):
        same = lambda k: ps[0][k] if all(p[k] == ps[0][k] for p in ps) else None  # noqa: E731
        return {'name': same('name') or ' / '.join(p['name'] for p in ps),
                'short': same('short') or ' / '.join(p['short'] for p in ps),
                'kind': same('kind') or 'other', 'body': same('body'), 'system': same('system'), 'place': None,
                'candidates': sorted(p['place'] for p in ps), 'src': 'game', 'note': note}


# =========================================================================== planets (plan T277 §4.4, stage PG)
PLANET_CODE_RE = re.compile(r'^[A-Za-z]+(\d+)$')      # Stanton1 .. Stanton4, Pyro1 .. Pyro6: the game's numbering


class PlanetOrderError(ValueError):
    """The game's planet numbering cannot be read, or disagrees with the planets' positions."""


def planet_order(rows):
    """A system's planets in orbit order, the nearest to its star first: `rows` are {'name', 'code' (the
    star-map record), 'around_star' (its record's parent is the star), 'dist' (meters from the star, or
    None)}; returns the names. The order is the number in the record's code, the game's own numbering
    [game], and it must agree with the order of the distances of the planets around the star, else
    PlanetOrderError (as for a code with no number, or two sharing one). A planet whose record's parent
    is another planet has no orbit of its own around the star and is not compared: in 4.10.3 Pyro4
    (Pyro IV) has parent Pyro5 (Pyro V) and sits 43.23 million km from the star to Pyro V's 42.94
    (375,900 km from it) [game], so by distance alone it would stand after Pyro V (lead's ruling, Dec 5)."""
    nums = {}
    for r in rows:
        m = PLANET_CODE_RE.match(r['code'])
        if not m:
            raise PlanetOrderError('planet record %s carries no number' % r['code'])
        nums[r['code']] = int(m.group(1))
    if len(set(nums.values())) != len(nums):
        raise PlanetOrderError('two planet records share a number: %s' % ', '.join(sorted(nums)))
    by_number = sorted(rows, key=lambda r: nums[r['code']])
    around = [r for r in by_number if r['around_star']]
    for r in around:
        if r['dist'] is None:
            raise PlanetOrderError('planet record %s has no position' % r['code'])
    by_dist = sorted(around, key=lambda r: r['dist'])
    if [r['code'] for r in by_dist] != [r['code'] for r in around]:
        raise PlanetOrderError('the numbering (%s) disagrees with the distances from the star (%s)' % (
            ', '.join(r['code'] for r in around), ', '.join(r['code'] for r in by_dist)))
    return [r['name'] for r in by_number]


MOON_CODE_RE = re.compile(r'^[A-Za-z]+\d+([a-z])$')    # Pyro5a .. Pyro5f, Stanton1a .. Stanton1d


def moon_order(rows):
    """A planet's moons in orbit order, the nearest to the planet first: `rows` are {'name', 'code' (the
    star-map record), 'dist' (meters from the planet, or None)}; returns the names. The order is the
    letter in the record's code (Pyro5a .. Pyro5f: Ignis, Vatra, Adir, Fairo, Fuego, Vuur) [game], the
    lead's ruling of Dec 5, and it must agree with the order of the distances, else PlanetOrderError (as
    for a code with no letter, two sharing one, or a moon or planet with no position)."""
    letters = {}
    for r in rows:
        m = MOON_CODE_RE.match(r['code'])
        if not m:
            raise PlanetOrderError('moon record %s carries no letter' % r['code'])
        letters[r['code']] = m.group(1)
    if len(set(letters.values())) != len(letters):
        raise PlanetOrderError('two moon records share a letter: %s' % ', '.join(sorted(letters)))
    by_letter = sorted(rows, key=lambda r: letters[r['code']])
    for r in by_letter:
        if r['dist'] is None:
            raise PlanetOrderError('moon record %s or its planet has no position' % r['code'])
    if [r['code'] for r in sorted(by_letter, key=lambda r: r['dist'])] != [r['code'] for r in by_letter]:
        raise PlanetOrderError('the moons\' letters (%s) disagree with their distances from the planet' % (
            ', '.join(r['code'] for r in by_letter)))
    return [r['name'] for r in by_letter]


def build_systems(locs, spots):
    """ores.json's `systems`: {system: {'planets': [...], 'moons': {planet: [...]}}} for every system a
    spot is in: the planets some spot names as its `planet`, in orbit order (`planet_order`), and for
    each of them that has moon spots, those moons in orbit order (`moon_order`). Raises
    PlanetOrderError when a planet or moon is not one star-map record of its system or planet, or an
    order cannot be read."""
    stars = {sysname: code for code, sysname in STAR_SYSTEM.items()}
    named, moons = {}, {}
    for s in spots.values():
        if not s.get('system'):
            continue
        named.setdefault(s['system'], set()).update([s['planet']] if s.get('planet') else [])
        if s.get('kind') == 'moon' and s.get('planet'):
            moons.setdefault((s['system'], s['planet']), set()).add(s['name'])
    out = {}
    for system, planets in named.items():
        star = locs.places.get(stars.get(system), {}).get('pos')
        rows, moon_lists = [], {}
        for name in sorted(planets):
            code = locs.planet_named(name, system)
            if not code:
                raise PlanetOrderError('planet %r is not one star-map record of %s' % (name, system))
            pos = locs.places.get(code, {}).get('pos')
            dist = math.dist(pos, star) if pos and star else None
            rows.append({'name': name, 'code': code, 'around_star': locs.smo[code]['parent'] == stars.get(system),
                         'dist': dist})
            mrows = []
            for moon in sorted(moons.get((system, name), ())):
                mcode = locs.moon_named(moon, code)
                if not mcode:
                    raise PlanetOrderError('moon %r is not one star-map record of %s' % (moon, name))
                mpos = locs.places.get(mcode, {}).get('pos')
                mrows.append({'name': moon, 'code': mcode, 'dist': math.dist(mpos, pos) if mpos and pos else None})
            if mrows:
                moon_lists[name] = moon_order(mrows)
        order = planet_order(rows)
        out[system] = {'planets': order, 'moons': {p: moon_lists[p] for p in order if p in moon_lists}}
    return sort_map(out)


def systems_or_exit(locs, spots):
    """`build_systems`, or the run ends here, writing nothing, when an orbit order cannot be read or
    disagrees with the positions."""
    try:
        return build_systems(locs, spots)
    except PlanetOrderError as e:
        sys.exit("ores.json: the planets' orbit order: %s" % e)


# =========================================================================== resources
def build_resources(game):
    dc = game.dc
    out = {}
    for r in dc.records:
        if r['struct'] != 'ResourceType':
            continue
        d = dc.record(r, 1)
        name = game.label(d.get('displayName'))
        e = {'name': name if valid_name(name) else short_record(r['name']), 'record': short_record(r['name'])}
        if d.get('refinedVersion'):
            rd = dc.record(d['refinedVersion'], 0)
            rn = game.label(rd.get('displayName')) if rd else ''
            e['refined'] = rn if valid_name(rn) else short_record(d['refinedVersion'])
        if not valid_name(name):
            e['note'] = 'No English name in global.ini; the record name is shown instead.'
        e['src'] = 'game'
        out[r['guid']] = e
    return out


# =========================================================================== ores
TIERS = ('Legendary', 'Uncommon', 'Common', 'Epic', 'Rare')     # Uncommon before Common for matching
LOOKALIKE_FRACTION = 0.01


def ore_name(game, res_record):
    """'ResourceType.Ore_Tungsten' -> 'Tungsten': the ore's English name without '(Ore)' / '(Raw)'."""
    d = game.dc.record(res_record, 1)
    if not d:
        return short_record(res_record)
    nm = game.label(d.get('displayName'))
    nm = re.sub(r'^Raw ', '', re.sub(r' \((Ore|Raw|R)\)$', '', nm)) if valid_name(nm) else ''
    return nm or re.sub(r'^(Ore_|Raw_)', '', short_record(res_record)).replace('_', ' ')


def refined_name(game, res_record):
    d = game.dc.record(res_record, 1)
    if d and d.get('refinedVersion'):
        rd = game.dc.record(d['refinedVersion'], 0)
        nm = game.label(rd.get('displayName')) if rd else ''
        return nm if valid_name(nm) else None
    return None


def build_ores(game, locs, ents, presets_by_pak, ground_of=None):
    """The rocks, the provider presets' mixes and the places they are bound to. `ground_of(rocks)`, when given,
    returns the ground planets (`build_ground`), whose mixes join them."""
    dc = game.dc
    # ---- elements
    elements = {}
    for r in dc.records:
        if r['struct'] != 'MineableElement' or re.search(r'template|test', r['name'], re.I):
            continue
        d = dc.record(r, 1)
        if not d.get('resourceType'):
            continue
        elements[r['name']] = {
            'ore': ore_name(game, d['resourceType']), 'resource': d['resourceType'],
            'resistance': r3(d.get('elementResistance')), 'instability': r3(d.get('elementInstability')),
            'window_midpoint': r3(d.get('elementOptimalWindowMidpoint')),
            'window_randomness': r3(d.get('elementOptimalWindowMidpointRandomness')),
            'window_thinness': r3(d.get('elementOptimalWindowThinness')),
            'explosion_multiplier': r3(d.get('elementExplosionMultiplier')),
            'cluster_factor': r3(d.get('elementClusterFactor'))}
    # ---- rocks (mineable entity classes)
    rocks = {}
    for r in dc.records:
        nm = r['name']
        if not nm.startswith('EntityClassDefinition.MineableRock_') or re.search(r'template|_test|blocker', nm, re.I):
            continue
        d = dc.record(r, 7)
        comp, sig = None, None
        for c in d.get('Components') or []:
            if not c:
                continue
            if c['_type'] == 'MineableParams':
                comp = c.get('composition')
            elif c['_type'] == 'SSCSignatureSystemParams':
                try:
                    sig = c['radarProperties']['baseSignatureParams']['signatures'][4]
                except (KeyError, IndexError, TypeError):
                    sig = None
        if not comp:
            continue
        cd = dc.record(comp, 3)
        parts = []
        for p in cd.get('compositionArray') or []:
            el = elements.get(p.get('mineableElement'))
            if not el:
                continue
            parts.append({'ore': el['ore'], 'min': r3(p['minPercentage']), 'max': r3(p['maxPercentage']),
                          'quality_scale': r3(p['qualityScale']), 'chance': r3(p['probability'])})
        if not parts:
            continue
        totals = defaultdict(float)
        for p in parts:
            totals[p['ore']] += p['max']
        primary = max(sorted(totals), key=lambda o: totals[o])
        code = short_record(nm)
        mode = 'vehicle' if '_GroundVehicle_' in code else 'hand' if '_FPS_' in code else 'ship'
        setting = 'surface' if '_Surface' in code else 'asteroid' if '_Asteroid' in code else None
        tier = next((t for t in TIERS if re.search(r'(Surface|Asteroid)%s_' % t, code)), None)
        primary_el = next((el for el in elements.values() if el['ore'] == primary), None)
        rocks[code] = {'ore': primary, 'mode': mode, 'setting': setting, 'tier': tier,
                       'signature': int(sig) if sig else None, 'composition': parts,
                       'element': {k: v for k, v in (primary_el or {}).items() if k not in ('ore', 'resource')},
                       'resource': (primary_el or {}).get('resource'), 'clusters': {}}
    # ---- provider presets: what spawns where, and the cluster sizes used
    preset_info = {}
    harvest_to_rock = {}
    harvest_to_class = {}               # HarvestablePreset -> the entity class's full record name
    for r in dc.records:
        if r['struct'] == 'HarvestablePreset':
            d = dc.record(r, 0)
            if d.get('entityClass'):
                harvest_to_rock[r['name']] = short_record(d['entityClass'])
                harvest_to_class[r['name']] = d['entityClass']
    cluster_cache = {}
    cluster_defs = {}
    clustering = {}                     # cluster preset -> probabilityOfClustering, as the record gives it

    def cluster_preset(name):
        if name not in cluster_cache:
            d = dc.record(name, 2) or {}
            ps = d.get('clusterParamsArray') or []
            tot = sum(p['relativeProbability'] for p in ps) or 1.0
            cluster_cache[name] = [{'min': p['minSize'], 'max': p['maxSize'],
                                    'chance': r3(p['relativeProbability'] / tot)}
                                   for p in sorted(ps, key=lambda p: (p['minSize'], p['maxSize']))]
            clustering[short_record(name)] = d.get('probabilityOfClustering')
        return cluster_cache[name]

    # Salvage, placed by the same presets in groups of its own: per preset the
    # (group, entity class, cluster preset or None) of every harvestable with a weight above zero.
    salvage = defaultdict(list)
    salvage_clusters = {}

    def salvage_cluster(name):
        sn = short_record(name)
        if sn not in salvage_clusters:
            d = dc.record(name, 2) or {}
            salvage_clusters[sn] = {'sizes': sorted([p['minSize'], p['maxSize']]
                                                    for p in d.get('clusterParamsArray') or []),
                                    'clustering': d.get('probabilityOfClustering')}
        return sn

    GROUPS = {'SpaceShip_Mineables': 'ship', 'GroundVehicle_Mineables': 'vehicle', 'FPS_Mineables': 'hand'}
    for r in dc.records:
        if r['struct'] != 'HarvestableProviderPreset':
            continue
        d = dc.record(r, 4)
        mix = {}
        for grp in d.get('harvestableGroups') or []:
            gname = grp.get('groupName') or ''
            if gname.startswith('Salvage_'):
                for h in grp.get('harvestables') or []:
                    cls = harvest_to_class.get(h.get('harvestable')) or h.get('harvestableEntityClass')
                    if not cls or not h.get('relativeProbability') or h['relativeProbability'] <= 0:
                        continue
                    cl = h.get('clustering')
                    salvage[short_record(r['name'])].append((gname, cls, salvage_cluster(cl) if cl else None))
                continue
            mode = GROUPS.get(gname)
            if not mode:
                continue
            items = []
            for h in grp.get('harvestables') or []:
                rock = harvest_to_rock.get(h.get('harvestable')) or (
                    short_record(h['harvestableEntityClass']) if h.get('harvestableEntityClass') else None)
                if rock not in rocks or not h['relativeProbability'] or h['relativeProbability'] <= 0:
                    continue            # a weight of 0 means it never spawns there
                items.append((rock, h['relativeProbability'], h.get('clustering')))
            tot = sum(i[1] for i in items) or 1.0
            out = []
            for rock, rp, cl in items:
                it = {'ore': rocks[rock]['ore'], 'rock': rock, 'share': r3(rp / tot)}
                if cl:
                    it['cluster'] = short_record(cl)
                    cluster_defs[short_record(cl)] = cluster_preset(cl)
                out.append(it)
            if out:
                mix[mode] = sorted(out, key=lambda x: (-x['share'], x['ore'], x['rock']))
        preset_info[short_record(r['name'])] = mix
    # ---- spots: the named place each preset-binding container belongs to
    SPOT_KINDS = {'planet', 'moon', 'field', 'lagrange point', 'asteroid base', 'belt', 'station'}
    users = defaultdict(list)
    for i, e in enumerate(ents):
        if e['pak']:
            users[e['pak']].append(i)
    spot_members = defaultdict(set)    # place code -> presets
    unplaced = []
    for pak, presets in sorted(presets_by_pak.items()):
        if not users.get(pak):
            unplaced.append((pak, presets))
            continue
        for i in users[pak]:
            code = None
            p = i
            chain_text = []
            while p is not None:
                e = ents[p]
                chain_text.append(e['in'] + ' ' + e['pak'] + ' ' + e['entity'])
                a = locs.by_guid.get(e['smr']) if e['smr'] else None
                if a and a['code'] in locs.places and locs.places[a['code']]['kind'] in SPOT_KINDS:
                    code = a['code']
                    break
                if e['entity'] == 'OOC_AaronHalo':
                    code = 'OOC_AaronHalo'
                    break
                p = e['parent']
            if code is None:
                for rcode, (_k, _s, folder) in REGIONS.items():
                    if rcode in locs.places and any(folder in c for c in chain_text):
                        code = rcode
            if code:
                spot_members[code].update(presets)
            else:
                unplaced.append((pak, presets))
    extra = {'clustering': clustering, 'salvage': dict(salvage), 'salvage_clusters': salvage_clusters,
             'slot_info': slot_preset_mixes(dc, rocks, harvest_to_rock)}
    ground = extra['ground'] = ground_of(rocks) if ground_of else {}
    for code, g in ground.items():
        preset_info[g['mix']] = g['rocks']
        spot_members[code].add(g['mix'])
    if ground:
        cluster_defs[GROUND_SETUP] = [{'min': 1, 'max': 1, 'chance': 1.0}]      # each rock placed on its own
        clustering[GROUND_SETUP] = None
    return elements, rocks, preset_info, cluster_defs, spot_members, unplaced, extra


# Slot presets (T655): rocks a location places in its own harvestable slots, inside a station, a cave or a
# facility, rather than through a HarvestableProviderPreset. A SubHarvestableMultiConfigRecord picks a config per
# slot by the slot's tags; a config is written in the record (SubHarvestableConfigSingleManual) or names a
# SubHarvestableConfigRecord (SubHarvestableConfigSingleRef) [game]. Which tag each slot of a place carries, and so
# how many slots hold a rock, is in the place's entity data, which is not read: a rock's share is of the slots of
# its own config.
SLOT_PRESET_STRUCT = 'SubHarvestableMultiConfigRecord'
SLOT_PRESET_SKIP = re.compile(r'test', re.I)


def slot_config_items(cfg, rocks, harvest_to_rock):
    """[(rock, share)] of one SubHarvestableConfig: each mineable rock (a key of `rocks`) its slots can hold, with
    its weight over the config's total (every harvestable with a weight above zero counts, rock or not)."""
    rows = []
    for h in (cfg or {}).get('subHarvestables') or []:
        if not h or isinstance(h.get('relativeProbability'), bool):
            continue
        rp = h.get('relativeProbability')
        if not isinstance(rp, (int, float)) or rp <= 0:
            continue                    # a weight of 0 means it never spawns there
        rock = harvest_to_rock.get(h.get('harvestable')) or (
            short_record(h['harvestableEntityClass']) if h.get('harvestableEntityClass') else None)
        rows.append((rock, rp))
    tot = sum(rp for _r, rp in rows) or 1.0
    return [(rock, rp / tot) for rock, rp in rows if rock in rocks]


def slot_preset_mixes(dc, rocks, harvest_to_rock):
    """{slot preset: {mode: [{'ore', 'rock', 'share', 'slots'}]}} for every SubHarvestableMultiConfigRecord (test
    records left out) one of whose configs can put a mineable rock in a slot. `share` is the rock's share of the
    slots of its config (the largest where several configs hold it); `slots` names those configs, as the record
    names them ("Sadaryx minable"). The mode is the rock's (hand, vehicle or ship)."""
    refs = {}

    def ref_config(name):
        if name not in refs:
            refs[name] = (dc.record(name, 5) or {}).get('subConfig')
        return refs[name]

    out = {}
    for r in dc.records:
        if r['struct'] != SLOT_PRESET_STRUCT or SLOT_PRESET_SKIP.search(r['name']):
            continue
        mc = (dc.record(r, 7) or {}).get('multiConfig') or {}
        configs = [('default', mc.get('defaultConfig'))] + [
            (tc.get('name') or '', tc.get('subConfig')) for tc in mc.get('taggedConfigs') or [] if tc]
        best = {}
        for name, sc in configs:
            if not sc:
                continue
            if sc.get('_type') == 'SubHarvestableConfigSingleManual':
                cfg = sc.get('subConfigManual')
            elif sc.get('_type') == 'SubHarvestableConfigSingleRef' and sc.get('subConfigRef'):
                cfg = ref_config(sc['subConfigRef'])
            else:
                continue
            for rock, share in slot_config_items(cfg, rocks, harvest_to_rock):
                b = best.setdefault(rock, {'share': share, 'slots': set()})
                b['share'] = max(b['share'], share)
                b['slots'].add(name)
        if not best:
            continue
        mix = {}
        for rock, b in best.items():
            mix.setdefault(rocks[rock]['mode'], []).append(
                {'ore': rocks[rock]['ore'], 'rock': rock, 'share': r3(b['share']), 'slots': sorted(b['slots'])})
        out[short_record(r['name'])] = {m: sorted(v, key=lambda x: (-x['share'], x['ore'], x['rock']))
                                        for m, v in sorted(mix.items())}
    return out


def not_always(value):
    """A cluster preset's probabilityOfClustering under 100: the rock does not always come in a
    cluster, so it can stand alone. The one test made of the value: its scale is not known for every
    preset (25 and 40 on the Legendary and Epic presets, 0.1 to 0.8 on the hull pieces' [verify]),
    so it is never read as a chance."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value < 100


def only_unplaced(slot_info, preset_info):
    """`slot_info` with only the rocks of ores that no provider preset's mix holds, and only the slot presets left
    with a rock (T655). A slot's share counts the slots of one config, not the spawns of a place, so it is not set
    beside a spawn share: an ore the spawn tables place keeps only those places (Aphorite, Hadanite, Janalite and
    Dolivine are in many cave, facility and station slot presets too, which are left out [game, T655])."""
    placed = {it['ore'] for mix in preset_info.values() for items in mix.values() for it in items}
    out = {}
    for name, mix in slot_info.items():
        kept = {m: [it for it in items if it['ore'] not in placed] for m, items in mix.items()}
        kept = {m: items for m, items in kept.items() if items}
        if kept:
            out[name] = kept
    return out


def on_starmap(dc, code):
    """Whether a place's star-map record is shown on the star map and in the world (neither hideInStarmap nor
    hideInWorld) [game]; True when the record cannot be read."""
    d = dc.record('StarMapObject.' + code, 0) or {}
    return not (d.get('hideInStarmap') or d.get('hideInWorld'))


def add_slot_spots(spots, places, slot_members, shown):
    """The spots of the places whose slot presets hold a rock (T655), added to `spots` in place. A place on the star
    map (`shown(code)`) is a spot of its own, keyed by its place id: a provider spot already there takes the slot
    presets into its `mixes`. The places off the star map are grouped by system and slot presets into one spot,
    "<name>s in <system>, off the star map (<n>)". Each new spot has `placed` "slots" and `on_starmap`; every spot
    with a slot preset has `slot_inside` (slot preset -> the `slot_inside` words of its containers there).
    `slot_members`: place code -> {slot preset: words}."""
    def take_inside(s, presets):
        si = s.setdefault('slot_inside', {})
        for name, words in presets.items():
            si[name] = sorted(set(si.get(name, [])) | set(words))

    hidden = defaultdict(list)
    for code, presets in sorted(slot_members.items()):
        p = places[code]
        if not shown(code):
            hidden[(tuple(sorted(presets)), p['system'])].append(code)
            continue
        sid = p['place']
        if sid in spots:
            spots[sid]['mixes'] = sorted(set(spots[sid]['mixes']) | set(presets))
            spots[sid]['on_starmap'] = True
            take_inside(spots[sid], presets)
            continue
        spots[sid] = {'name': p['name'], 'kind': p['kind'], 'body': p['body'], 'planet': None, 'system': p['system'],
                      'places': [sid], 'mixes': sorted(presets), 'src': 'game', 'placed': 'slots', 'on_starmap': True}
        take_inside(spots[sid], presets)
    for (presets, system), codes in sorted(hidden.items()):
        names = sorted(set(places[c]['name'] for c in codes))
        words = names[0].split()
        for n in names[1:]:                 # the words every name starts with ("QV Breaker Station")
            w = n.split()
            k = 0
            while k < min(len(words), len(w)) and words[k] == w[k]:
                k += 1
            words = words[:k]
        label = (' '.join(words) + 's') if words else 'Places'
        name = '%s in %s, off the star map (%d)' % (label, system, len(codes))
        sid = base = slug(name)
        n = 2
        while sid in spots:
            sid = '%s-%d' % (base, n)
            n += 1
        spots[sid] = {'name': name, 'kind': places[codes[0]]['kind'] if len({places[c]['kind'] for c in codes}) == 1
                      else 'places', 'body': places[codes[0]]['body'] if len({places[c]['body'] for c in codes}) == 1
                      else None, 'planet': None, 'system': system, 'places': sorted(places[c]['place'] for c in codes),
                      'mixes': list(presets), 'src': 'game', 'placed': 'slots', 'on_starmap': False}
        for c in codes:
            take_inside(spots[sid], slot_members[c])


def assemble_ores(game, locs, rocks, preset_info, cluster_defs, spot_members, hand_spots, clustering=None,
                  slot_members=None, slot_info=None, ground=None):
    """Spots (grouping asteroid bases), found-lists, look-alikes and quality per ore. `clustering`
    maps a cluster preset to its probabilityOfClustering as the record gives it. `slot_members` (place code -> slot
    presets) and `slot_info` (slot preset -> rock mix) add the places whose own slots hold a rock (T655): their found
    entries carry `slots`, the slot configs that hold the rock, and `on_starmap`. `ground` (place code ->
    `build_ground`'s) adds a ground planet's own words to its spot and its found entries."""
    dc = game.dc
    clustering = clustering or {}
    places = locs.places
    spots = {}
    groups = defaultdict(list)
    for code, presets in sorted(spot_members.items()):
        p = places[code]
        if p['kind'] == 'asteroid base' or (p['kind'] == 'station' and code.startswith('Nyx_TSG')):
            groups[(tuple(sorted(presets)), p['system'])].append(code)
            continue
        pc = locs.planet_code(code)
        spots[p['place']] = {'name': p['name'], 'kind': p['kind'], 'body': p['body'],
                             'planet': locs.smo[pc]['name'] if pc else None, 'system': p['system'],
                             'places': [p['place']], 'mixes': sorted(presets), 'src': 'game'}
    for (presets, system), codes in sorted(groups.items()):
        names = sorted(set(places[c]['name'] for c in codes))
        label = (names[0] + 's') if len(names) == 1 else 'Asteroid mining bases'
        sid = slug('%s %s' % (system, label))
        spots[sid] = {'name': '%s in %s (%d)' % (label, system, len(codes)), 'kind': 'asteroid bases',
                      'body': None, 'planet': None, 'system': system,
                      'places': sorted(places[c]['place'] for c in codes), 'mixes': list(presets), 'src': 'game'}
    for sid, s in sorted(hand_spots.items()):
        spots[sid] = dict(s)
        if 'planet' not in s:          # a hand spot's planet: its body, when that is a planet of its system
            pc = locs.planet_named(s.get('body'), s.get('system'))
            spots[sid]['planet'] = locs.smo[pc]['name'] if pc else None
    for code, g in (ground or {}).items():
        spots[places[code]['place']].update({'placed': 'ground'}, **g['ground'])
    # a ground planet's table is no spawn table: an ore it holds keeps the places whose slots hold it (Sadaryx)
    by_ground = {g['mix'] for g in (ground or {}).values()}
    slot_info = only_unplaced(slot_info or {}, {k: v for k, v in preset_info.items() if k not in by_ground})
    add_slot_spots(spots, places, {c: {p: w for p, w in ps.items() if p in slot_info}
                                   for c, ps in (slot_members or {}).items() if any(p in slot_info for p in ps)},
                   lambda code: on_starmap(dc, code))
    mixes_info = dict(preset_info)
    mixes_info.update(slot_info)
    for s in spots.values():
        s['rocks'] = {}
        in_slots = set()                # (mode, rock) already listed from a slot preset of this spot
        for mix in s['mixes']:
            for mode, items in sorted(mixes_info.get(mix, {}).items()):
                for it in items:
                    if it.get('slots'):
                        # two slot presets of one place holding the same rock are one place for it, not two
                        if (mode, it['rock']) in in_slots:
                            continue
                        in_slots.add((mode, it['rock']))
                        it = dict(it, inside=s.get('slot_inside', {}).get(mix, []))
                    s['rocks'].setdefault(mode, []).append(dict(it, mix=mix))
    # found-lists per ore, and which spots carry each rock
    rock_spots = defaultdict(set)
    found = defaultdict(list)
    for sid, s in sorted(spots.items()):
        for mode, items in sorted(s['rocks'].items()):
            for it in items:
                rock_spots[it['rock']].add(sid)
                if it.get('cluster'):
                    rocks[it['rock']]['clusters'][it['cluster']] = cluster_defs[it['cluster']]
                f = {'spot': sid, 'name': s['name'], 'mode': mode, 'setting': rocks[it['rock']]['setting'],
                     'share': it['share'], 'rock': it['rock'], 'src': s['src']}
                if it.get('slots'):
                    f['slots'] = it['slots']
                    f['inside'] = it.get('inside', [])
                    f['on_starmap'] = s.get('on_starmap', True)
                f.update({k: it[k] for k in ('per_km2', 'grounds', 'share_is') if k in it})
                found[it['ore']].append(f)
    # Scan readings and look-alikes, for ship rocks only: "reading = signature x rocks in the cluster"
    # is attested for a ship's scanner [ref]; for ROC and hand rocks it is not, so none is computed.
    # A rock whose cluster preset does not always cluster also reads alone: its bare signature, at 1.
    readings = []
    for code, rk in sorted(rocks.items()):
        if not rk['signature'] or rk['mode'] != 'ship':
            continue
        for cp, sizes in sorted(rk['clusters'].items()):
            for sz in sizes:
                if sz['min'] == sz['max']:
                    readings.append((rk['mode'], rk['ore'], sz['min'], rk['signature'] * sz['min'], code))
            if not_always(clustering.get(cp)):
                readings.append((rk['mode'], rk['ore'], 1, rk['signature'], code))
    readings = sorted(set(readings))

    def lookalikes(code, rk, ore, scan):
        dedup = {}
        for (m2, o2, n2, s2, code2) in readings:
            if m2 == rk['mode'] and o2 != ore and abs(s2 - scan) <= LOOKALIKE_FRACTION * scan:
                # a shared spot counts only for the same setting (a moon's surface and
                # the belt around it are both one spot, but not one scan)
                shared = (rock_spots.get(code, set()) & rock_spots.get(code2, set())
                          if rocks[code2]['setting'] == rk['setting'] else set())
                k = (o2, n2, s2)
                if k in dedup:
                    dedup[k]['same_spots'] = sorted(set(dedup[k]['same_spots']) | shared)
                else:
                    dedup[k] = {'ore': o2, 'rocks': n2, 'scan': s2, 'diff': s2 - scan,
                                'same_spots': sorted(shared)}
        return sorted(dedup.values(), key=lambda x: (abs(x['diff']), x['ore'], x['rocks']))
    ores = {}
    by_ore = defaultdict(list)
    for code, rk in sorted(rocks.items()):
        by_ore[rk['ore']].append(code)
    for ore, codes in sorted(by_ore.items()):
        rk_out = {}
        for code in codes:
            rk = rocks[code]
            clusters = []
            for cp, sizes in sorted(rk['clusters'].items()):
                out_sizes = []
                for sz in sizes:
                    if sz['min'] != sz['max']:
                        out_sizes.append({'rocks_min': sz['min'], 'rocks_max': sz['max'], 'chance': sz['chance']})
                        continue
                    n = sz['min']
                    c = {'rocks': n, 'chance': sz['chance']}
                    if rk['signature'] and rk['mode'] == 'ship':
                        scan = rk['signature'] * n
                        c['scan'] = scan
                        c['lookalikes'] = lookalikes(code, rk, ore, scan)
                    out_sizes.append(c)
                entry = {'preset': cp, 'sizes': out_sizes, 'clustering': clustering.get(cp)}
                # The lone rock is not a size: an entry in sizes[] would reach the hero with a share
                # nobody knows, so it has a key of its own.
                if rk['signature'] and rk['mode'] == 'ship' and not_always(clustering.get(cp)):
                    entry['alone'] = {'scan': rk['signature'],
                                      'lookalikes': lookalikes(code, rk, ore, rk['signature'])}
                clusters.append(entry)
            rk_out[code] = {'mode': rk['mode'], 'setting': rk['setting'], 'tier': rk['tier'],
                            'signature': rk['signature'], 'clusters': clusters, 'composition': rk['composition']}
        traces = []
        for code2, rk2 in sorted(rocks.items()):
            if rk2['ore'] == ore:
                continue
            for p in rk2['composition']:
                if p['ore'] == ore:
                    traces.append({'rock': code2, 'rock_ore': rk2['ore'], 'min': p['min'], 'max': p['max'],
                                   'quality_scale': p['quality_scale']})
        f = sorted(found.get(ore, []), key=lambda x: (x['mode'], -x['share'], x['name'], x['rock']))
        el = next((rocks[c]['element'] for c in codes if rocks[c]['element']), {})
        ores[ore] = {'rocks': rk_out, 'found': f, 'traces': traces, 'element': el, 'src': 'game'}
        res = next((rocks[c]['resource'] for c in codes if rocks[c].get('resource')), None)
        if res:
            ores[ore]['resource'] = short_record(res)
            rn = refined_name(game, res)
            if rn:
                ores[ore]['refined'] = rn
    # quality: distribution, Pyro / Nyx overrides, and the fixed values quality snaps to
    for r in dc.records:
        if r['struct'] != 'ResourceType':
            continue
        d = dc.record(r, 5)
        crafting = next((p for p in d.get('properties') or [] if p and p['_type'] == 'ResourceTypeCraftingData'), None)
        if not crafting:
            continue
        nm = ore_name(game, r['name'])
        if nm not in ores:
            continue
        q = {}
        dist = (crafting.get('qualityDistribution') or {}).get('qualityDistributionRecord')
        if dist:
            dd = dc.record(dist, 3)['qualityDistribution']
            q['distribution'] = {'min': dd.get('min'), 'max': dd.get('max'), 'mean': r3(dd.get('mean')),
                                 'sd': r3(dd.get('stddev')), 'record': short_record(dist)}
            m = re.match(r'(Common|Uncommon|Rare|Epic|Legendary)ShipMineable', short_record(dist))
            if m:
                q['tier'] = m.group(1)
        ovr = (crafting.get('qualityLocationOverride') or {}).get('locationOverrideRecord')
        if ovr:
            od = dc.record(ovr, 4)['locationOverride']['locationOverrideList'] or []
            merged = {}
            for o in od:
                loc = short_record(o['location'] or '')
                s = locs.smo.get(loc)
                where = (s['name'] if s and valid_name(s['name']) else loc)
                qd = o['qualityDistribution'] or {}
                key = (where, qd.get('min'), qd.get('max'), r3(qd.get('mean')), r3(qd.get('stddev')))
                merged[key] = merged.get(key, 0) + 1
            q['overrides'] = [{'where': k[0], 'count': v, 'min': k[1], 'max': k[2], 'mean': k[3], 'sd': k[4]}
                              for k, v in sorted(merged.items())]
            q['overrides_record'] = short_record(ovr)
        qz = (crafting.get('qualityQuantization') or {}).get('qualityQuantizationRecord')
        if qz:
            bands = dc.record(qz, 3)['qualityQuantization']['bands'] or []
            q['bands'] = [{'from': b['start'], 'to': b['end'], 'value': b['mappedValue']} for b in bands]
            q['values'] = [b['mappedValue'] for b in bands]
        if q:
            q['resource'] = short_record(r['name'])
            q['src'] = 'game'
            prev = ores[nm].get('quality')
            # keep the raw (Ore_/Raw_) record's data when both raw and refined carry it
            if not prev or not re.match(r'^(Ore_|Raw_)', prev['resource']):
                ores[nm]['quality'] = q
    for ore, o in ores.items():
        tiers = sorted(set(rk['tier'] for rk in o['rocks'].values() if rk['tier']))
        if 'quality' in o and o['quality'].get('tier'):
            o['tier'] = o['quality']['tier']
        elif tiers:
            o['tier'] = tiers[0]
        modes = sorted(set(rk['mode'] for rk in o['rocks'].values()))
        o['modes'] = modes
    for s in spots.values():
        for mode in s['rocks']:
            s['rocks'][mode].sort(key=lambda x: (-x['share'], x['ore'], x['rock'], x['mix']))
    return ores, spots


# =========================================================================== salvage
SALVAGE_KINDS = {'Salvage_FreshDerelicts': None,         # a derelict alone, scrap when it clusters
                 'Salvage_BrokenShips_Poor': 'hull piece', 'Salvage_BrokenShips_Normal': 'hull piece',
                 'Salvage_BrokenShips_Elite': 'hull piece'}
CARGO_FOLDER = 'libs/foundry/records/entities/scitem/carryables/tractorbeamonly/'


def slot4(dc, name, depth=3):
    """Slot 4 of an entity class's radar signatures (the scan value), or None."""
    d = dc.record(name, depth) or {}
    for c in d.get('Components') or []:
        if c and c.get('_type') == 'SSCSignatureSystemParams':
            try:
                v = c['radarProperties']['baseSignatureParams']['signatures'][4]
            except (KeyError, IndexError, TypeError):
                return None
            return v if isinstance(v, (int, float)) and v > 0 else None
    return None


def derelict_name(cls):
    """'SalvageableDebris_AresInferno' -> 'Ares Inferno': the class name after its first '_', split
    at each lower-to-upper step. No ship table is consulted."""
    tail = cls.split('_', 1)[1] if '_' in cls else cls
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', tail).replace('_', ' ')


def build_salvage(game, salvage, clusters, ore_spots):
    """reference/salvage.json: what the mining presets' salvage groups place,
    the readings a ship's scanner can get from them at each ore spot and anywhere, and the cargo
    containers' one value. `salvage` maps a preset to its (group, entity class, cluster preset)
    rows; `clusters` a cluster preset to its size pairs and probabilityOfClustering."""
    dc = game.dc
    pieces, unknown, no_sig = {}, set(), set()
    rows = {}                                     # preset -> [(kind, class short name, cluster)]
    for preset, items in sorted(salvage.items()):
        for gname, cls, cl in items:
            kind = SALVAGE_KINDS.get(gname, 'unknown')
            if kind == 'unknown':
                unknown.add(gname)
                continue
            if kind is None:
                kind = 'scrap' if cl else 'derelict'
            short = short_record(cls)
            if short not in pieces and short not in no_sig:
                sig = slot4(dc, cls)
                if sig is None:
                    no_sig.add(short)
                    continue
                pieces[short] = {'kind': kind, 'name': derelict_name(short) if kind == 'derelict' else None,
                                 'signature': int(sig), 'src': 'game'}
            if short in no_sig:
                continue
            if pieces[short]['kind'] != kind:            # not on this build: kept as placed, and said
                print('  salvage: %s is a %s in %s and a %s elsewhere' % (short, kind, preset, pieces[short]['kind']))
            rows.setdefault(preset, []).append((kind, short, cl))
    for g in sorted(unknown):
        print('  salvage: group %r is none of %s: left out of the readings' % (g, ', '.join(SALVAGE_KINDS)))

    def readings(presets):
        derelicts, hull, scrap = {}, set(), {}
        for p in presets:
            for kind, short, cl in rows.get(p, ()):
                sig = pieces[short]['signature']
                c = clusters.get(cl) if cl else None
                sizes = (c or {}).get('sizes') or []
                lone = c is None or not sizes or not_always(c.get('clustering'))
                if kind == 'derelict':
                    derelicts[short] = sig
                elif kind == 'hull piece':
                    for a, b in sizes:
                        hull.add((sig, a, b))
                    if lone:
                        hull.add((sig, 1, 1))
                else:
                    lo = 1 if lone else min(a for a, _ in sizes)
                    hi = max([b for _, b in sizes] or [1])
                    old = scrap.get(short)
                    scrap[short] = (sig, min(lo, old[1]) if old else lo, max(hi, old[2]) if old else hi)
        out = [{'kind': 'derelict', 'piece': k, 'name': derelict_name(k), 'signature': s, 'min': 1, 'max': 1,
                'scan_min': s, 'scan_max': s} for k, s in derelicts.items()]
        out += [{'kind': 'hull piece', 'signature': s, 'min': a, 'max': b, 'scan_min': s * a, 'scan_max': s * b}
                for s, a, b in hull]
        out += [{'kind': 'scrap', 'signature': s, 'min': a, 'max': b, 'scan_min': s * a, 'scan_max': s * b}
                for s, a, b in scrap.values()]
        return sorted(out, key=lambda x: (x['scan_min'], x['scan_max'], x['kind'], x.get('name') or ''))

    spots = {}
    for sid, s in sorted(ore_spots.items()):
        r = readings(s.get('mixes') or [])
        if r:
            spots[sid] = {'name': s.get('name'), 'mixes': list(s.get('mixes') or []), 'src': s.get('src', 'game'),
                          'readings': r}
    used = {cl for items in rows.values() for _k, _s, cl in items if cl}
    others = {}
    vals = defaultdict(int)
    for r in dc.records:
        if r['struct'] == 'EntityClassDefinition' and CARGO_FOLDER in (r['file'] or '').replace('\\', '/').lower():
            v = slot4(dc, r['name'])
            if v is not None:
                vals[int(v)] += 1
    if len(vals) == 1:
        (v, n), = vals.items()
        others['cargo_container'] = {'signature': v, 'classes': n, 'src': 'game'}
    out = {'pieces': sort_map(pieces),
           'clusters': {k: {'sizes': clusters[k]['sizes'], 'clustering': clusters[k]['clustering']}
                        for k in sorted(used)},
           'spots': spots, 'any': {'readings': readings(sorted(rows))}, 'others': others}
    counts = {'pieces': len(pieces), 'presets': len(rows), 'spots': len(spots), 'no_signature': len(no_sig)}
    return out, sorted(unknown), counts


# =========================================================================== refining methods
def build_methods(game):
    out = {}
    for r in game.dc.records:
        if r['struct'] != 'RefiningProcess':
            continue
        d = game.dc.record(r, 1)
        nm = game.label(d.get('processName'))
        if not valid_name(nm):
            continue
        key = '%s%s' % (d.get('refiningSpeed'), d.get('refiningQuality'))
        detail = game.label(d.get('processDetail')).replace('\\n', ' ').strip()
        out[key] = {'name': nm, 'speed': d.get('refiningSpeed'),
                    'yield': {'Careful': 'high', 'Normal': 'medium', 'Wasteful': 'low'}.get(d.get('refiningQuality'),
                                                                                         d.get('refiningQuality')),
                    'detail': detail or None, 'src': 'game'}
    return {k: out[k] for k in sorted(out)}


# =========================================================================== ships
SCU_CELL = 1.25            # one SCU is a 1.25 m cube; a cargo grid holds whole cells


def _components(d):
    return [c for c in (d or {}).get('Components') or [] if c]


def _comp(d, t):
    return next((c for c in _components(d) if c['_type'] == t), None)


# The _Teach classes are not marked: they are sold to players at Teach's Ship Shop, Levski [ref], and the user flies one
# (DRAK_Golem_Teach, bought in game Dec 7, 2026) (T883).
SHIP_NPC_RE = re.compile(r'_AI_|_PU_AI|_Template$|_Template_|_Unmanned|_Tutorial|_NoInterior', re.I)
CARGO_HOW = {
    'loadout': "the cargo grids in the ship's default loadout",
    'named grid': 'no grid in the default loadout; the one cargo-grid record named for the ship class '
                  '(<class>_CargoGrid...) [verify: tied by name, not by a reference the client records hold]',
    'several named grids': 'no grid in the default loadout and several cargo-grid records named for the ship '
                           'class; which of them the ship carries is not in the readable records',
    'none': 'no cargo grid found',
}


def grid_cells(dim):
    """Whole 1.25 m cells in a box of interior dimensions (meters): its SCU."""
    cells = 1
    for axis in ('x', 'y', 'z'):
        cells *= int(round(float((dim or {}).get(axis) or 0) / SCU_CELL, 6))
    return cells


# The pilot's seat and its operator modes (task T218; the design is T216's DIAGNOSIS §4.1). The pilot's
# seat is the default loadout's top-level seat item (one with SCItemSeatParams) on a port named for the
# pilot: in 4.10 hardpoint_seat_pilot (894 classes), hardpoint_pilot_seat (66),
# hardpoint_seat_pilot_left (26) and hardpoint_pilot_chair (11) [game]. Nothing in the seat item itself
# says "pilot", and the vehicle definitions that name the seats are encrypted in this build, so the port
# name decides [verify: the game's own rule is in those definitions]. Two such ports that differ: no
# `operator_modes`. No such port (fix round T252, review T235 item 2): the seat item named for the pilot
# (its record name ends in _Pilot, not a co-pilot's: the Ironclad Assault's SeatDashboard_Pilot sits on
# hardpoint_seat_remote_turret_left, the CRUS Starfighter's Seat_Pilot on hardpoint_seat [game]), or with
# none, every seat item not named for a turret when they all carry one record (whichever the pilot takes,
# the record is the same); else none.
PILOT_PORTS = ('hardpoint_seat_pilot', 'hardpoint_pilot_seat', 'hardpoint_seat_pilot_left', 'hardpoint_pilot_chair')
# The dashboard's short names for the game's operator modes (EOperatorMode); the HUD's own short words are
# GUNS, MISL, SCN, MNG, SLVG, QTM, FLT, TUR (global.ini). None, Inactive, Refuel and AirTrafficController
# are left out of the lists (no rig control sets them); a default outside these names is null.
OPERATOR_NAMES = {'Combat': 'GUN', 'Missile': 'MSL', 'Scanning': 'SCN', 'Mining': 'MINE', 'Salvage': 'SALV',
                  'QuantumNavigation': 'QTM', 'Flight': 'FLT', 'Turret': 'TUR'}
MASTER_NAMES = {'SCM': 'SCM', 'Navigation': 'NAV'}     # EMasterMode; Invalid (no master), Stealth, SMP left out
OPERATOR_MODES_MEANS = (
    "`operator_modes` (ships only): the name of the pilot's seat's OperatorModeAvailabilityParams record, a key of "
    "the table's top-level `operator_records`; `pilot_seat` the seat item it was read from (on the loadout's "
    "pilot port, else the item named for the pilot; null when no seat is named for the pilot and every seat not "
    "named for a turret carries that record). Each record in `operator_records`: `SCM` and `NAV` are its "
    "`masterModes` array: per master mode, the operator mode the seat starts in (`default`) and the ones it "
    "allows (`modes`), in the game's order. `by_master` is the record's second array, `operatorModeByMasterMode`, in the same shape: its "
    "NAV list differs (it adds GUN and MSL and lacks FLT on every pilot seat of the fleet). Which of the two the "
    "game uses is not in the files [verify]; the dashboard's operator rule shows '?' where they disagree. Names: "
    "GUN Combat, MSL Missile, SCN Scanning, MINE Mining, SALV Salvage, QTM QuantumNavigation, FLT Flight, TUR "
    "Turret. Missing: no seat found for the pilot in the default loadout, or a ground vehicle.")


def pilot_seats(found):
    """The pilot's seat among the loadout's top-level seats, `found` as (port, seat item, record): a set
    of (seat item, record), one entry when the pilot's seat is settled (the comment above PILOT_PORTS).
    The seat item is None when only the record is settled (every seat not named for a turret carries it)."""
    on_port = {(item, rec) for port, item, rec in found if port in PILOT_PORTS}
    if on_port:
        return on_port
    low = [(item, item.lower(), rec) for port, item, rec in found]
    named = {(item, rec) for item, lo, rec in low
             if lo.endswith('_pilot') and not lo.endswith(('copilot', 'co_pilot'))}
    if named:
        return named
    rest = {rec for item, lo, rec in low if 'turret' not in lo}
    return {(None, rest.pop())} if len(rest) == 1 else set()


def seat_operator_modes(dc, entries, by_short, ops, masters):
    """The pilot's seat's operator modes (OPERATOR_MODES_MEANS), or None. `entries` the default loadout's
    top level; `by_short` lower-case short class name -> record; `ops` and `masters` the EOperatorMode and
    EMasterMode options in order."""
    found = []                                         # (port, seat item, its availability record)
    for e in entries or []:
        if not e:
            continue
        rec = dc.by_name.get(e.get('entityClassReference') or '') or by_short.get((e.get('entityClassName') or '').lower())
        if rec is None:
            continue
        seat = _comp(dc.record(rec, 2), 'SCItemSeatParams')
        if seat and seat.get('availableOperatorModes'):
            found.append(((e.get('itemPortName') or '').lower(), short_record(rec['name']), seat['availableOperatorModes']))
    seats = pilot_seats(found)
    if len(seats) != 1:
        return None
    seat, record = next(iter(seats))
    av = dc.record(record, 3)
    if not av or not ops or not masters:
        return None

    def lists(arr):
        out = {}
        for idx, a in enumerate(arr or []):
            m = MASTER_NAMES.get(masters[idx]) if idx < len(masters) else None
            if m is None or not a:
                continue
            flags = a.get('availableModes') or []
            out[m] = {'default': OPERATOR_NAMES.get(a.get('defaultMode')),
                      'modes': [OPERATOR_NAMES[ops[k]] for k, v in enumerate(flags)
                                if v is True and k < len(ops) and ops[k] in OPERATOR_NAMES]}
        return out if set(out) == set(MASTER_NAMES.values()) else None

    main, second = lists(av.get('masterModes')), lists(av.get('operatorModeByMasterMode'))
    if main is None or second is None:
        return None
    return {'seat': seat, 'record': short_record(record), 'SCM': main['SCM'], 'NAV': main['NAV'],
            'by_master': {'SCM': second['SCM'], 'NAV': second['NAV']}}


# A ship's stock fit (`ship.fit`, stage FW2d; the walk was read by hand on four
# ships first). The vehicle's default loadout (SEntityComponentDefaultLoadoutParams.loadout, an
# SItemPortLoadoutManualParams) lists one item per port as `entries` of {itemPortName, entityClassName,
# entityClassReference, loadout: {entries}}, nested. On the Origin M80 a gimbal mount (Mount_Gimbal_S5_Orig_m80: its
# record's SAttachableComponentParams.AttachDef has Type Turret, SubType GunTurret) holds the gun
# (KLWE_LaserRepeater_S5: WeaponGun, Gun, Size 5); a missile rack (MRCK_S04_BEHR_Dual_S03: MissileLauncher,
# MissileRack, Size 4) holds its missiles; a shield generator (SHLD_BEHR_S02_5MA: Shield, Size 2) has a port of its
# own. On the Anvil Liberator the guns sit on the same gimbal mounts inside turrets, remote
# (ANVL_Liberator_SCItem_Remote_Turret: Turret, TopTurret) and manned (ANVL_Liberator_Turret_Top: TurretBase,
# MannedTurret) [game]. Each item's kind and size is its own record's AttachDef (Type, SubType, Size). SubType
# GunTurret is carried by gimbal mounts and by turrets alike (AEGS_Javelin_SCItem_Turret_Large), so it does not tell
# them apart. What does: a manned turret's record has a seat (SCItemSeatParams), a remote one's an interaction link
# (SInteractionLinkParams, beside its "Activate Remote Camera" interaction), and no mount that holds a gun in any
# vehicle's loadout has either [game: every turret-type class in the default loadouts of the 1,099 vehicle classes,
# build 4.10.201.48085]. The fit says where each gun and rack sits and never who fires it (rulings U56 to U61, stage
# FW2d-b): one outside every turret is in `guns` or `racks`, one inside a turret (at any depth under it) in
# `turrets.guns` or `turrets.racks`, by its own size; a shield counts in `shields` wherever it sits. No rule reads the
# class's crew or kind. Who fires a gun outside a turret is not in the readable records (the vehicle definitions
# are encrypted in this build): it is taken as the pilot's [verify]; who fires a turret's is not read at all. A
# ground vehicle's missile launcher (GroundVehicleMissileLauncher, GroundVehicleMissileRack: the Anvil Ballista's)
# is a rack like a ship's [game]. The walk reads only what the ship's own loadout lists: an item it lists with
# nothing under it, whose record's own default loadout holds a gun, rack or shield that would count, stops the walk
# ('own loadout'), except an item that is a turret or sits inside one whose own default loadout holds guns and
# nothing else counted (a point-defense turret, Turret_PDC_BEHR_A): that one is counted in `turrets.unlisted`, its
# guns in no list. Whether the game fills such a port from the item's own default is not in the records [verify].
# A counted item whose record gives no whole Size from 0 up stops the walk ('no size'): a list must not read
# "none" while the loadout holds the item. Two more kinds sit in some loadouts: a door gun (WeaponMount_Gun_S1_ANVL_
# Asgard_Door_Right: WeaponMount, WeaponControl, with an interaction link) is a turret by the same test, and a
# vehicle carried in the loadout (the Constellation's KRIG_P52_Merlin, the Ironclad's DRAK_Command_Module: Type
# NOITEM_Vehicle) is a ship of its own, so nothing under it counts [game]. Rocket pods (WeaponGun, Rocket) and bomb
# racks (BombLauncher, BombRack) are in no list.
FIT_TURRET_TYPES = ('Turret', 'TurretBase', 'UtilityTurret', 'WeaponMount')
FIT_VEHICLE = 'NOITEM_Vehicle'                    # an item that is a vehicle of its own: it and all under it skipped
FIT_TURRET_SIGNS = ('SCItemSeatParams', 'SInteractionLinkParams')     # a seat (manned) or an interaction link (remote)
FIT_LOADOUT = 'SItemPortLoadoutManualParams'      # the loadout kind the walk reads; an XML one lives outside Game2.dcb
FIT_KINDS = {('WeaponGun', 'Gun'): 'guns', ('MissileLauncher', 'MissileRack'): 'racks',          # in `turrets` when
             ('GroundVehicleMissileLauncher', 'GroundVehicleMissileRack'): 'racks'}            # inside a turret
FIT_SHIELD = 'Shield'                             # counted wherever it sits
FIT_DEPTH = 40                                    # a record read for the walk this deep; an entry cut short stops it
FIT_WHY = {
    'no loadout': 'the class has no default loadout',
    'xml loadout': 'the loadout (or a part of it) is an SItemPortLoadoutXMLParams: its entries are not in Game2.dcb',
    'unresolved item': 'an item the loadout names has no record in Game2.dcb',
    'own loadout': "an item listed with nothing under it whose own default loadout holds a gun, rack or shield (for a "
                   "turret or an item inside one: a rack or a shield)",
    'no size': 'a gun, rack or shield whose record gives no whole Size from 0 up',
    'too deep': 'the loadout nests deeper than the walk reads',
}


def fit_size(v):
    """A record's Size as a fit counts it: a whole number from 0 up (a bool is not one), else None."""
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


class NoFit(Exception):
    """The default loadout does not walk; the message is a key of FIT_WHY."""


def fit_of(entries, item_of):
    """A ship's stock fit from its default loadout's top-level `entries` (the comment above FIT_TURRET_TYPES):
    {'guns', 'racks', 'shields', 'turrets': {'guns', 'racks', 'unlisted'}}, each list of {'size', 'n'}, the largest
    size first, [] for none; `turrets` is always whole. A gun or a rack inside a turret is in `turrets` and in no
    other list; a shield is in `shields` wherever it sits. A size is the record's whole Size from 0 up (the ground
    vehicles' S00 shield generators, SHLD_SECO_S00_PIN_SCItem and SHLD_BASL_S00_Castra_SCItem, have Size 0 [game]);
    a counted item whose record gives none stops the walk ('no size'). `unlisted` counts the items that are a turret
    or sit inside one, listed with nothing under them, whose own default loadout holds guns and nothing else
    counted. Raises NoFit when the loadout does not walk: the first stop in the loadout's order, depth first, an
    entry's own checks before its children.

    item_of(entry) answers None for a port with no item named, False for an item named that has no record, else
    (Type, SubType, Size, is a turret, own) with own the kinds ('guns', 'racks', 'shields') the item's own default
    loadout holds (empty when none: FitReader._holds)."""
    found = {'guns': {}, 'racks': {}, 'shields': {}}
    inside = {'guns': {}, 'racks': {}}
    unlisted = [0]

    def walk(es, in_turret):
        for e in es or []:
            if not e:
                continue
            if 'itemPortName' not in e:
                raise NoFit('too deep')
            sub = e.get('loadout') or {}
            if sub.get('_type') not in (None, FIT_LOADOUT):
                raise NoFit('xml loadout')
            kids = [x for x in sub.get('entries') or [] if x]
            it = item_of(e)
            if it is None:
                if kids:
                    raise NoFit('unresolved item')
                continue
            if it is False:
                raise NoFit('unresolved item')
            typ, subtype, size, turret, own = it
            if typ == FIT_VEHICLE:
                continue
            turret = in_turret or turret
            kind = 'shields' if typ == FIT_SHIELD else FIT_KINDS.get((typ, subtype))
            if kind:
                if fit_size(size) is None:
                    raise NoFit('no size')
                into = found if kind == 'shields' or not turret else inside
                into[kind][size] = into[kind].get(size, 0) + 1
            if not kids and own:
                if not turret or set(own) - {'guns'}:
                    raise NoFit('own loadout')
                unlisted[0] += 1
            walk(kids, turret)

    def rows(c):
        return [{'size': s, 'n': n} for s, n in sorted(c.items(), reverse=True)]

    walk(entries, False)
    out = {k: rows(c) for k, c in found.items()}
    out['turrets'] = {'guns': rows(inside['guns']), 'racks': rows(inside['racks']), 'unlisted': unlisted[0]}
    return out


class FitReader:
    """`fit_of` over Game2.dcb: the items of a loadout by their records, each read once; `why` counts the classes
    whose loadout does not walk, by FIT_WHY's key."""

    def __init__(self, dc, by_short):
        self.dc, self.by_short = dc, by_short
        self.items = {}
        self.why = defaultdict(int)
        self.reason = None                              # the last fit's FIT_WHY key, None when it walked

    def _record(self, e):
        ref, nm = e.get('entityClassReference'), e.get('entityClassName')
        if not ref and not nm:
            return None
        return self.dc.by_name.get(ref or '') or self.by_short.get((nm or '').lower()) or False

    def item(self, e):
        rec = self._record(e)
        if not rec:
            return rec
        name = rec['name']
        if name not in self.items:
            self.items[name] = None                     # in progress: an item that holds itself counts nothing more
            d = self.dc.record(rec, 3)
            ad = (_comp(d, 'SAttachableComponentParams') or {}).get('AttachDef') or {}
            typ = ad.get('Type')
            turret = typ in FIT_TURRET_TYPES and any(_comp(d, s) for s in FIT_TURRET_SIGNS)
            own = frozenset()
            lo = _comp(d, 'SEntityComponentDefaultLoadoutParams')
            if ((lo or {}).get('loadout') or {}).get('entries'):
                deep = _comp(self.dc.record(rec, FIT_DEPTH), 'SEntityComponentDefaultLoadoutParams')
                own = self._holds(((deep or {}).get('loadout') or {}).get('entries'))
            self.items[name] = (typ, ad.get('SubType'), ad.get('Size'), turret, own)
        it = self.items[name]
        return it if it is not None else (None, None, None, False, frozenset())

    def _holds(self, entries):
        """The kinds fit_of counts ('guns', 'racks', 'shields') that sit anywhere in these entries, in a turret or
        not, as a frozenset (empty for none). An item counts by its own kind, and an item whose own default loadout
        holds a counted kind counts for that kind too, whether or not its entry here has children (ruling U60, the
        stricter of two readings); a carried vehicle and all under it are skipped."""
        out = set()
        for e in entries or []:
            if not e:
                continue
            it = self.item(e)
            if it and it[0] == FIT_VEHICLE:
                continue
            if it:
                kind = 'shields' if it[0] == FIT_SHIELD else FIT_KINDS.get((it[0], it[1]))
                if kind:
                    out.add(kind)
                out |= it[4]
            out |= self._holds((e.get('loadout') or {}).get('entries'))
        return frozenset(out)

    def fit(self, lo_component):
        """The fit of a vehicle from its SEntityComponentDefaultLoadoutParams read FIT_DEPTH deep, or None (counted
        in `why`, and kept in `reason` until the next call)."""
        lo = (lo_component or {}).get('loadout') or {}
        self.reason = None
        try:
            if not lo_component or not lo:
                raise NoFit('no loadout')
            if lo.get('_type') != FIT_LOADOUT:
                raise NoFit('xml loadout')
            return fit_of(lo.get('entries'), self.item)
        except NoFit as x:
            self.why[str(x)] += 1
            self.reason = str(x)
            return None


def build_ships(game):
    """Every vehicle entity class: name, maker, cargo grid (SCU), crew, the game's career and role.

    Cargo: the grids in the default loadout. When there are none, the grid may still be attached by
    the ship's own vehicle definition, which this build stores encrypted: then a cargo-grid record
    named for the class is used, and the entry says so (`cargo_how`)."""
    dc = game.dc
    grid_cache = {}

    def grid_scu(cls):
        """SCU of one cargo-grid item class (0 if it is not a cargo grid)."""
        if cls in grid_cache:
            return grid_cache[cls]
        grid_cache[cls] = 0
        d = dc.record(cls, 3)
        att = _comp(d, 'SAttachableComponentParams')
        inv = _comp(d, 'SCItemInventoryContainerComponentParams')
        if not att or not inv or (att.get('AttachDef') or {}).get('Type') != 'CargoGrid':
            return 0
        cont = dc.record(inv.get('containerParams'), 3) if inv.get('containerParams') else None
        cells = grid_cells((cont or {}).get('interiorDimensions'))
        grid_cache[cls] = cells
        return cells

    # cargo-grid records by the class name in front of "_CargoGrid" (lower case)
    named = defaultdict(list)
    for r in dc.records:
        if r['struct'] != 'EntityClassDefinition' or '_cargogrid' not in r['name'].lower():
            continue
        m = re.match(r'^(.+?)_CargoGrid', short_record(r['name']), re.I)
        if m:
            scu = grid_scu(r['name'])
            if scu > 0:
                named[m.group(1).lower()].append((short_record(r['name']), scu))

    def named_grids(code):
        parts = code.lower().split('_')
        for n in range(len(parts), 1, -1):
            hit = named.get('_'.join(parts[:n]))
            if hit:
                return sorted(hit)
        return []

    def loadout_scu(entries):
        total = 0
        for e in entries or []:
            if not e:
                continue
            cls = e.get('entityClassReference')
            if cls:
                total += grid_scu(cls)
            sub = (e.get('loadout') or {}).get('entries')
            if sub:
                total += loadout_scu(sub)
        return total

    makers = {}
    out = {}
    ops, masters = dc.enum('EOperatorMode'), dc.enum('EMasterMode')
    by_short = {}
    for r in dc.records:
        if r['struct'] == 'EntityClassDefinition':
            by_short.setdefault(short_record(r['name']).lower(), r)
    fits = FitReader(dc, by_short)
    no_fit = {}                                    # class -> the FIT_WHY key its walk stopped at
    for r in dc.records:
        if r['struct'] != 'EntityClassDefinition':
            continue
        f = r['file']
        if '/entities/spaceships/' not in f and '/entities/groundvehicles/' not in f:
            continue
        d = dc.record(r, 6)
        v = _comp(d, 'VehicleComponentParams')
        if not v:
            continue
        name = game.label(v.get('vehicleName'))
        if not valid_name(name):
            continue
        code = short_record(r['name'])
        mk = v.get('manufacturer')
        if mk and mk not in makers:
            md = dc.record(mk, 3) or {}
            loc = md.get('Localization') or {}
            makers[mk] = {'code': md.get('Code') or short_record(mk), 'name': game.label(loc.get('Name')) or None}
        lo = _comp(d, 'SEntityComponentDefaultLoadoutParams')
        scu = loadout_scu(((lo or {}).get('loadout') or {}).get('entries'))
        how, grids = 'loadout', None
        if not scu:
            grids = named_grids(code)
            if len(grids) == 1:
                scu, how = grids[0][1], 'named grid'
            elif grids:
                scu, how = None, 'several named grids'
            else:
                how = 'none'
        career, role = game.label(v.get('vehicleCareer')), game.label(v.get('vehicleRole'))
        e = {'name': name, 'maker': (makers.get(mk) or {}).get('name'), 'maker_code': (makers.get(mk) or {}).get('code'),
             'kind': 'ground vehicle' if '/entities/groundvehicles/' in f else 'ship',
             'cargo_scu': scu, 'cargo_how': how, 'crew': v.get('crewSize'),
             'career': career if valid_name(career) else None, 'role': role if valid_name(role) else None}
        if grids:
            e['cargo_grids'] = {g: s for g, s in grids}
        if e['kind'] == 'ship':                            # a ground vehicle has no master mode
            om = seat_operator_modes(dc, ((lo or {}).get('loadout') or {}).get('entries'), by_short, ops, masters)
            if om is not None:
                e['operator_modes'] = om
        if SHIP_NPC_RE.search(code):
            e['variant'] = 'npc or special'
        fit = fits.fit(_comp(dc.record(r, FIT_DEPTH), 'SEntityComponentDefaultLoadoutParams'))
        if fit is not None:
            e['fit'] = fit
        else:
            no_fit[code] = fits.reason
        e['src'] = 'game'
        out[code] = e
    build_ships.no_fit = {k: v for k, v in no_fit.items() if 'fit' not in out[k]}
    return out


def fit_counts(ships, no_fit):
    """ships.json's `_meta.counts` `fit` (the rows with one) and `no_fit` ({reason: rows}, only the reasons that
    occur, the most first): a row without a `fit` counts under the reason its walk stopped at (`no_fit`, class ->
    FIT_WHY key, from build_ships). A row with neither stops the run, so the two counts always cover the table."""
    rows = {k: v for k, v in ships.items() if isinstance(v, dict)}
    why = defaultdict(int)
    for k, v in rows.items():
        if 'fit' in v:
            continue
        if no_fit.get(k) not in FIT_WHY:
            raise SystemExit('ships.json: %s has no fit and no reason the walk stopped' % k)
        why[no_fit[k]] += 1
    return {'fit': sum(1 for v in rows.values() if 'fit' in v),
            'no_fit': dict(sorted(why.items(), key=lambda kv: (-kv[1], kv[0])))}


def operator_records(ships):
    """Each class's `operator_modes` as the name of its record, with the seat item in `pilot_seat`, and
    the records' lists kept once (fix round T252, review T235 item 7: a copy per class took the
    dashboard's ships table from 0.22 to 2.58 MB in memory). Changes `ships` in place; returns the
    table's `operator_records`, by name. A record read two ways stops the run."""
    recs = {}
    for e in ships.values():
        om = e.get('operator_modes') if isinstance(e, dict) else None
        if not isinstance(om, dict):
            continue
        body = {'SCM': om['SCM'], 'NAV': om['NAV'], 'by_master': om['by_master']}
        if recs.setdefault(om['record'], body) != body:
            raise SystemExit('operator record %s read two ways' % om['record'])
        e['operator_modes'], e['pilot_seat'] = om['record'], om['seat']
    return dict(sorted(recs.items()))


def assemble_ships(ships, hand):
    """ships.json: every vehicle class, plus `fleet` (the player's ships and their one job) from
    ships.hand.json. A fleet class the game does not have stops the run."""
    hs = hand.get('ships') or {}
    for k, v in hs.items():
        ships.setdefault(k, {}).update(v)
    fleet = {}
    missing = []
    lower = {k.lower(): k for k in ships}
    for cls, f in sorted((hand.get('fleet') or {}).items()):
        real = lower.get(cls.lower())
        if real is None:
            missing.append(cls)
            continue
        job = f.get('job')
        if job not in FLEET_JOBS:
            sys.exit('ships.hand.json: fleet %s has job %r; use one of %s' % (cls, job, sorted(FLEET_JOBS, key=str)))
        e = {'name': ships[real]['name'], 'job': job, 'src': f.get('src', 'user')}
        if f.get('note'):
            e['note'] = f['note']
        fleet[real] = e
    if missing:
        sys.exit('ships.hand.json names fleet classes this build does not have: %s' % ', '.join(missing))
    return sort_map(ships), fleet


# The ship weapons' names (stage EN of plan T1049, T1053). 5.0's telemetry names a weapon of the ship by its class with
# an entity id behind it (KLWE_LaserRepeater_S1_<digits> [seen 2026-12-19, a capture]), never by the "display name" the
# SDK's types.proto promises; the game's own name for the class (CF-117 Bulldog Repeater) is its record's
# AttachDef.Localization.Name in global.ini [game]. The kind is the record's AttachDef Type (with the SubType for a
# WeaponGun), and the record must also have the component that makes it one: the caps that close the Reliant's and the
# Talon's rack ports are MissileLauncher/MissileRack with no SCItemMissileRackParams, and
# RSI_Constellation_Taurus_Tractor_Beam is a WeaponGun with no weapon component [game, build 5.0.205.33738]. A
# WeaponGun of another SubType is a part of a resource network (a wind turbine, a light), not a ship's, and is not looked
# at. A SalvageHead that cannot salvage (no SWeaponActionFireSalvageRepairParams among its fire actions: the size 3
# tractor beams, so typed to fit a salvage port) is a tractor beam. A tool's arm (ToolArm) is the mount the tool sits
# on: no weapon, and not in the table (7 of the 20 have no name, and three ships' tractor arms are named "Mining Arm").
WEAPON_PARAMS = 'SCItemWeaponComponentParams'
WEAPON_RACK = 'SCItemMissileRackParams'
WEAPON_KINDS = {('WeaponGun', 'Gun'): ('gun', WEAPON_PARAMS), ('WeaponGun', 'Rocket'): ('rocket pod', WEAPON_PARAMS),
                'MissileLauncher': ('missile rack', WEAPON_RACK),
                'GroundVehicleMissileLauncher': ('missile rack', WEAPON_RACK),
                'BombLauncher': ('bomb rack', WEAPON_RACK), 'WeaponMining': ('mining laser', WEAPON_PARAMS),
                'SalvageHead': ('salvage head', WEAPON_PARAMS), 'TractorBeam': ('tractor beam', WEAPON_PARAMS),
                'TowingBeam': ('towing beam', WEAPON_PARAMS), 'EMP': ('EMP', 'SCItemEMPParams'),
                'QuantumInterdictionGenerator': ('quantum interdiction', 'SCItemQuantumInterdictionGeneratorParams')}
WEAPON_SALVAGES = 'SWeaponActionFireSalvageRepairParams'
WEAPON_FOLDER = '/entities/scitem/'                # every weapon record sits under it [game, build 5.0.205.33738]
WEAPON_LEFT_OUT = {
    'no name': 'global.ini has no name for it, or only a placeholder: a reader shows the class instead',
    'not a weapon': 'typed as a weapon but without the component that makes it one, such as a cap on a missile rack port',
}


def _holds_type(v, name):
    """True when a struct of type `name` sits anywhere in a read record's part."""
    if isinstance(v, dict):
        return v.get('_type') == name or any(_holds_type(x, name) for x in v.values())
    return isinstance(v, list) and any(_holds_type(x, name) for x in v)


def build_ship_weapons(game):
    """ship_weapons.json's two maps: every weapon class a ship's port can hold -> {name, size, kind} (the comment above
    WEAPON_KINDS; `size` null where the record gives no whole Size), and the classes left out -> a key of
    WEAPON_LEFT_OUT."""
    dc, out, left = game.dc, {}, {}
    for r in dc.records:
        if r['struct'] != 'EntityClassDefinition' or WEAPON_FOLDER not in r['file']:
            continue
        d = dc.record(r, 2)
        ad = _attach_def(d)
        kind, needs = WEAPON_KINDS.get((ad.get('Type'), ad.get('SubType'))) or WEAPON_KINDS.get(ad.get('Type')) or (None, None)
        if kind is None:
            continue
        cls, name = short_record(r['name']), ' '.join(_menu_name(game, dc.record(r, 3)).split())
        if _comp(d, needs) is None:
            left[cls] = 'not a weapon'
            continue
        if not valid_name(name):
            left[cls] = 'no name'
            continue
        if kind == 'salvage head' and not _holds_type(_comp(dc.record(r, 8), WEAPON_PARAMS), WEAPON_SALVAGES):
            kind = 'tractor beam'
        out[cls] = {'name': name, 'size': fit_size(ad.get('Size')), 'kind': kind, 'src': 'game'}
    if not out:
        raise SystemExit('ship_weapons.json: no weapon record under %s; the records moved' % WEAPON_FOLDER)
    return sort_map(out), sort_map(left)


# The law table (stage FW2d). InfractionDefinition records (43 in 4.10.3, under
# libs/foundry/records/lawsystem/infractiondefinitions/) give a crime's `name` (an @Infractions_Name_nnn text, the
# name a "Crime Committed: %ls" notice prints, hud_law_CrimeCommitted) and its `defaultParameters`: `isFelony` (1,
# 0, or -1 for not set), `escalatedPaymentFineMultiplier` (by that name the multiplier of an escalated fine) and
# `lifetime`, -1 where not set. The table keeps `lifetime` under the record's own word: its unit is named neither by
# the records nor by the game's text (168 on 40 of the 43 records: a week if it is hours [verify]; ruling U58).
# Jurisdiction records (13) give a `name` (the name "Entered %ls Jurisdiction" prints, hud_law_EnteredJurisdiction,
# by inference: no such notice has been seen in a log), their own `infractions` (each a definition with
# parameterOverrides, an InfractionParameters whose fields are -1 or [] where not set), `infractionSets`, a
# `parentJurisdiction` and `respectsParentJurisdictionLaws` [game]. The overrides are not kept, only counted by field
# (`_meta.counts.overrides`: two on 4.10.3, both Klescher's escalatedPaymentFineMultiplier, 1280 and 64 [game]); an
# override of isFelony would make `felony` wrong inside that jurisdiction, so a test holds it out of the count on
# every build. `infractionSets` is empty on all 13 and read by nothing else: it is counted
# (`_meta.counts.infraction_sets`), since a set would be crimes `enforces` does not list. A jurisdiction is read 3
# deep: the record, each Infraction (2) and its parameterOverrides (1), whose fields are all read, and a list's
# length is read at any depth (DataCore._struct). Two crimes can share a name ("Trespassing (Second Degree)" is three
# records in 4.10.3): the entry keeps each record in `same_name`, and a figure the records disagree on is null.
LAW_FELONY = {1: True, 0: False}                  # isFelony; -1 (not set) and anything else: null


def law_figure(v):
    """A fine multiplier or a lifetime as the record gives it: a finite number from 0 up, else None (-1 is
    'not set')."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float('inf'), float('-inf')) \
            or v < 0:
        return None
    return r3(v)


def law_merge(name, rows, figures):
    """One entry from the records sharing an English name: each figure where they agree, else null; `record` the
    one record, or null with every record in `same_name` (sorted by record)."""
    rows = sorted(rows, key=lambda x: x['record'])
    e = {'name': name}
    for k in figures:
        vals = {json.dumps(x[k], sort_keys=True) for x in rows}
        e[k] = rows[0][k] if len(vals) == 1 else None
    e['record'] = rows[0]['record'] if len(rows) == 1 else None
    if len(rows) > 1:
        e['same_name'] = rows
    e['src'] = 'game'
    return e


def law_overrides(params):
    """The (field, value) pairs a jurisdiction's parameterOverrides sets: any field but `_type` whose value is a
    number other than -1 (a bool is not one), or a list that is not empty."""
    out = []
    for k, v in (params or {}).items() if isinstance(params, dict) else ():
        if k == '_type':
            continue
        if (isinstance(v, (int, float)) and not isinstance(v, bool) and v != -1) or (isinstance(v, list) and v):
            out.append((k, v))
    return out


def build_law(game):
    """law.json's two maps and its counts: `infractions` keyed by the crime's English name, `jurisdictions` by the
    jurisdiction's (the comment above LAW_FELONY). A jurisdiction's `enforces` is its record's crimes by name, in the
    record's order with repeats dropped (the first kept), then sorted by str.casefold. The counts add `overrides`
    (each set field of the jurisdictions' parameterOverrides, by name; {} for none) and `infraction_sets` (the
    entries of their infractionSets, over all of them)."""
    dc = game.dc
    by_name, name_of, counts = defaultdict(list), {}, defaultdict(int)
    for r in dc.records:
        if r['struct'] != 'InfractionDefinition':
            continue
        counts['records'] += 1
        d = dc.record(r, 3) or {}
        name = game.label(d.get('name'))
        if not valid_name(name):
            counts['no_name'] += 1
            continue
        p = d.get('defaultParameters') or {}
        fel = p.get('isFelony')
        row = {'record': short_record(r['name']),
               'felony': LAW_FELONY.get(fel) if isinstance(fel, int) and not isinstance(fel, bool) else None,
               'fine_x': law_figure(p.get('escalatedPaymentFineMultiplier')),
               'lifetime': law_figure(p.get('lifetime'))}
        counts['felony_unset'] += row['felony'] is None
        by_name[name].append(row)
        name_of[r['name']] = name
    infractions = sort_map({n: law_merge(n, rows, ('felony', 'fine_x', 'lifetime')) for n, rows in by_name.items()})
    jur_rows, parents, overrides, sets = defaultdict(list), {}, defaultdict(int), 0
    for r in dc.records:
        if r['struct'] != 'Jurisdiction':
            continue
        counts['jurisdiction_records'] += 1
        d = dc.record(r, 3) or {}
        name = game.label(d.get('name'))
        if not valid_name(name):
            counts['jurisdiction_no_name'] += 1
            continue
        sets += len(d.get('infractionSets') or [])
        names = []                                 # the record's order: no set on the path (ruling U62)
        for i in d.get('infractions') or []:
            for k, v in law_overrides((i or {}).get('parameterOverrides')):
                overrides[k] += 1
            n = name_of.get((i or {}).get('definition') or '')
            if n is None:
                counts['enforced_unnamed'] += 1
            else:
                names.append(n)
        parents[r['name']] = name
        jur_rows[name].append({'record': short_record(r['name']),
                               'enforces': sorted(dict.fromkeys(names), key=str.casefold),
                               'parent': d.get('parentJurisdiction') or None,
                               'respects_parent': d.get('respectsParentJurisdictionLaws') is True})
    for rows in jur_rows.values():
        for row in rows:
            row['parent'] = parents.get(row['parent']) if row['parent'] else None
    jurisdictions = sort_map({n: law_merge(n, rows, ('enforces', 'parent', 'respects_parent'))
                              for n, rows in jur_rows.items()})
    counts = {'infractions': len(infractions), 'records': counts['records'], 'no_name': counts['no_name'],
              'same_name': sum(1 for e in infractions.values() if 'same_name' in e),
              'felony_unset': counts['felony_unset'], 'jurisdictions': len(jurisdictions),
              'jurisdiction_records': counts['jurisdiction_records'],
              'jurisdiction_no_name': counts['jurisdiction_no_name'], 'enforced_unnamed': counts['enforced_unnamed'],
              'overrides': dict(sorted(overrides.items())), 'infraction_sets': sets}
    return infractions, jurisdictions, counts


FLEET_JOBS = {'mining', 'salvage', 'cargo', 'combat', None}


# =========================================================================== contract kinds
VIEWS = ('combat', 'cargo', 'salvage', 'mining', 'mission')
SETTINGS = ('foot', 'ship', 'vehicle', None)
CONTRACT_LISTS = ('contracts', 'introContracts', 'serviceBeaconContracts', 'PVPBountyContract', 'legacyContracts')
SPAWN_SHIP = 'MissionPropertyValue_ShipSpawnDescriptions'
SPAWN_NPC = 'MissionPropertyValue_NPCSpawnDescriptions'
TOKEN_RE = re.compile(r'~mission\([^)]*\)')
SUB_RE = re.compile(r'^(.+)_(\d+)$')


def _sparam(po, name):
    for s in (po or {}).get('stringParamOverrides') or []:
        if s and s.get('param') == name and s.get('value'):
            return s['value']
    return None


def _types_in(o, acc):
    """Every `_type` name anywhere inside a record dict."""
    if isinstance(o, dict):
        t = o.get('_type')
        if t:
            acc.add(t)
        for v in o.values():
            _types_in(v, acc)
    elif isinstance(o, list):
        for v in o:
            _types_in(v, acc)
    return acc


def _text(game, key):
    """English text for a key, or None when there is none or it is a placeholder."""
    t = game.label(key) if key else ''
    return t if valid_name(t) and not t.startswith('<=') else None


def spawn_setting(types):
    """'foot' when a mission spawns people and no ships, 'ship' when it spawns ships and no people."""
    ship, npc = SPAWN_SHIP in types, SPAWN_NPC in types
    if npc and not ship:
        return 'foot'
    if ship and not npc:
        return 'ship'
    return None


def classify(rules, mtype, template, types, names):
    """kind, view and setting for one contract, from the game's data and the hand rules:
      kind and view: the mission type (rules `types`); for a type that names no view (the event types),
        the first `templates` rule matching the template name; else 'unknown' / 'mission';
      setting: the type's own (mining), else the template's override (`template_settings`), else for
        combat what the mission spawns (people only: on foot; ships only: in a ship), else the first
        `setting_rules` pattern matching the contract or generator name."""
    t = (rules.get('types') or {}).get(mtype) or {}
    kind, view, setting = t.get('kind'), t.get('view'), t.get('setting')
    if view is None:
        for r in rules.get('templates') or []:
            if template and re.search(r['pattern'], template):
                kind, view = r.get('kind', kind), r['view']
                setting = r.get('setting', setting)
                break
    kind, view = kind or 'unknown', view or 'mission'
    over = rules.get('template_settings') or {}
    if setting is None and template in over:
        return kind, view, over[template]
    if setting is None and view == 'combat':
        setting = spawn_setting(types)
    if setting is None and view in ('combat', 'salvage', 'mining'):
        for r in rules.get('setting_rules') or []:
            if any(n and re.search(r['pattern'], n) for n in names):
                setting = r['setting']
                break
    return kind, view, setting


def match_rules(rules, contract=None, generator=None, title=None):
    """The fallback rules (contracts.hand.json `rules`) in order: the first that matches the contract
    name, the generator name or the title. Mirrors what the service does for a name the table lacks."""
    for r in rules or []:
        for field, value in (('contract', contract), ('generator', generator), ('title', title)):
            if value and field in r.get('on', ('contract', 'generator')) and re.search(r['pattern'], value):
                return r.get('kind', 'unknown'), r['view'], r.get('setting')
    return None


def title_regex(title):
    """A full-match regex for a title whose ~mission(...) tokens stand for any text."""
    parts = TOKEN_RE.split(title)
    return '^' + '.+?'.join(re.escape(p) for p in parts) + '$'


# The words behind a title's tokens (plan T1170, stage C1): what the mobiGlas shows where a record's title is a token.
TITLE_TOKEN = re.compile(r'~mission\(([^)|]*)(?:\|([^)]*))?\)')      # its name, and the variant after the bar
TITLES_MOST = 24         # the most titles one contract's words may give; a contract with more keeps its tokens
TITLE_DEPTH = 3          # how often a word put in may itself hold a token to fill


def title_words(game):
    """{MissionOrganization record: {tag name: [texts]}}: the strings an organization carries per tag, which a title's
    `~mission(Contractor|<tag name>)` stands for."""
    dc = game.dc
    tags = {r['name']: (dc.record(r, 1) or {}).get('tagName') for r in dc.records if r['struct'] == 'Tag'}
    out = {}
    for r in dc.records:
        if r['struct'] != 'MissionOrganization':
            continue
        words = defaultdict(list)
        for v in ((dc.record(r, 6) or {}).get('stringVariants') or {}).get('variants') or []:
            t = game.label(v['string']) if v and v.get('string') else None
            if t and valid_name(t):
                words[tags.get(v.get('tag'))].append(t)
        out[r['name']] = dict(words)
    return out


def token_words(game, prop, variant, orgs):
    """The texts a title's token can stand for, in the record's order: with a `variant` the organizations' strings of
    that tag, the organizations being the ones `prop` (the property the token names) picks; else the options of a
    StringHash. [] when the record holds none: the server fills the token (a target's name, a place, a ship)."""
    value = (prop or {}).get('value') or {}
    found = []
    if variant:
        for m in value.get('matchConditions') or []:
            for o in (m or {}).get('organizations') or []:
                if isinstance(o, str):
                    found += orgs.get(o, {}).get(variant, [])
    elif value.get('_type') == 'MissionPropertyValue_StringHash':
        texts = [game.label(o['textId']) for o in value.get('options') or [] if o and o.get('textId')]
        found = [t for t in texts if t and valid_name(t)]
    return list(dict.fromkeys(found))


def filled_titles(game, title, props, orgs, depth=0):
    """Every title the record's own words make of `title`, A to Z: each token with words filled, a token without any
    left as it is. None when no token has a word, or when there would be more than TITLES_MOST."""
    by = {}
    for name, p in props.items():
        for k in (p.get('extendedTextToken'), p.get('missionVariableName'), name):
            if k:
                by.setdefault(k.lower(), p)
    titles, at = [''], 0
    for m in TITLE_TOKEN.finditer(title):
        words = token_words(game, by.get(m.group(1).lower()), m.group(2), orgs) or [m.group(0)]
        titles = [t + title[at:m.start()] + w for t in titles for w in words]
        at = m.end()
        if len(titles) > TITLES_MOST:
            return None
    out = []
    for t in (x + title[at:] for x in titles):
        more = filled_titles(game, t, props, orgs, depth + 1) if t != title and depth < TITLE_DEPTH else None
        out += more or [t]                  # an organization's string can hold a token of its own
    out = sorted(set(out))
    return None if out == [title] or len(out) > TITLES_MOST else out


def build_contracts(game, hand, sources=None):
    """Every released contract the game's contract generators define, keyed by its internal name
    (the `contract [...]` in the log's mission marker line), with its mission type, the dashboard's
    kind, view and setting (on foot or in a ship), the giver and the title.
    With `sources` (a dict), it is also filled for build_briefs, so that the generators are walked once:
    `entries` gets one record per released top-level contract entry, duplicates of a name included, and
    `rows` the one each kept name was built from: the handler `h`, the contract entry `c`, the broker entry
    `be` (legacy) or None, the template's name and record, the legacy title key, the entry dict."""
    dc = game.dc
    orgs = title_words(game)

    def filled(title, *layers):
        """`filled` for an entry with this title, from its property layers; None when no token of it has a word."""
        return filled_titles(game, title, _props(*layers), orgs) if title and TITLE_TOKEN.search(title) else None
    type_names = {}
    for r in dc.records:
        if r['struct'] == 'MissionType':
            d = dc.record(r, 1)
            nm = d.get('LocalisedTypeName') or ''
            type_names[short_record(r['name'])] = _text(game, nm) if nm.startswith('@') else (
                nm if valid_name(nm) and not nm.startswith('<=') else None)
    tmpl_cache = {}

    def template(name):
        if name not in tmpl_cache:
            d = dc.record(name, 12) if name else None
            info = {'type': None, 'types': set(), 'title': None, 'props': None}
            if d:
                info['props'] = d.get('contractProperties')
                info['type'] = (d.get('contractDisplayInfo') or {}).get('type')
                info['types'] = _types_in(d.get('contractProperties'), set()) | _types_in(d.get('objectiveTokens'), set())
            tmpl_cache[name] = info
        return tmpl_cache[name]

    contracts, skipped = {}, defaultdict(int)
    generators = {}
    for r in dc.records:
        if r['struct'] != 'ContractGenerator':
            continue
        gname = short_record(r['name'])
        d = dc.record(r, 14)         # deep enough for the briefs' results, properties and orders
        for h in d.get('generators') or []:
            if not h:
                continue
            hp = h.get('contractParams') or {}
            hgiver = _sparam(hp, 'Contractor')
            htype = hp.get('missionTypeOverride')
            for key in CONTRACT_LISTS:
                for c in h.get(key) or []:
                    if not c:
                        continue
                    name = (c.get('debugName') or '').strip()
                    if h.get('notForRelease') or c.get('notForRelease'):
                        skipped['not for release'] += 1
                        continue
                    if not name:
                        skipped['no name'] += 1
                        if sources is not None:     # still a released contract: the briefs count every one
                            sources.setdefault('entries', []).append(
                                {'h': h, 'c': c, 'be': None, 'template': short_record(c['template']) if c.get('template')
                                 else None, 'template_record': c.get('template'), 'title_key': None, 'row': {}})
                        continue
                    po = c.get('paramOverrides') or {}
                    be = dc.record(c['missionBrokerEntry'], 10) if c.get('missionBrokerEntry') else None
                    tname = short_record(c['template']) if c.get('template') else None
                    if be is not None:
                        base = be.get('properties')
                        types = _types_in(base, set())
                        mtype = po.get('missionTypeOverride') or htype or be.get('type')
                        title = _sparam(po, 'Title') or be.get('title')
                        giver = _sparam(po, 'Contractor') or hgiver or be.get('missionGiver')
                    else:
                        ti = template(c['template']) if c.get('template') else {'type': None, 'types': set(), 'props': None}
                        base = ti['props']
                        types = ti['types'] | _types_in(po.get('propertyOverrides'), set())
                        mtype = po.get('missionTypeOverride') or htype or ti['type']
                        title = _sparam(po, 'Title') or _sparam(hp, 'Title')
                        giver = _sparam(po, 'Contractor') or hgiver
                    layers = (base, hp.get('propertyOverrides'), po.get('propertyOverrides'))
                    mshort = short_record(mtype) if mtype else None
                    kind, view, setting = classify(hand, mshort, tname, types, (name, gname))
                    e = {'generator': gname, 'type': mshort,
                         'kind': kind, 'view': view, 'setting': setting,
                         'giver': (_text(game, giver) if giver and not TOKEN_RE.search(game.label(giver) or '') else None)
                         or faction_giver(game, h.get('factionReputation')),
                         'title': _text(game, title), 'filled': filled(_text(game, title), *layers),
                         'template': tname,
                         'legacy': True if be is not None else None, 'src': 'game'}
                    subs = [s for s in c.get('subContracts') or [] if s]
                    if subs:
                        e['subs'] = len(subs)
                    e = {k: v for k, v in e.items() if v is not None or k in ('setting', 'giver', 'title', 'type')}
                    prev = contracts.get(name)
                    if sources is not None:
                        rec = {'h': h, 'c': c, 'be': be, 'template': tname, 'template_record': c.get('template'),
                               'title_key': be.get('title') if be is not None else None, 'row': e}
                        sources.setdefault('entries', []).append(rec)
                        if not prev:
                            sources.setdefault('rows', {})[name] = rec
                    if prev and (prev['generator'], prev['view']) != (gname, view):
                        prev.setdefault('also', []).append({'generator': gname, 'view': view, 'kind': kind})
                    elif not prev:
                        contracts[name] = e
                    # sub-contracts that change the type or the title get their own entry: <name>_<index>
                    for i, s in enumerate(subs):
                        stype = s.get('missionTypeOverride')
                        stitle = _sparam(s, 'Title')
                        if not stype and not stitle:
                            continue
                        se = dict(e)
                        se.pop('subs', None)
                        if stype:
                            se['type'] = short_record(stype)
                            se['kind'], se['view'], se['setting'] = classify(hand, se['type'], tname, types,
                                                                             (name, gname))
                        if stitle:
                            se.pop('filled', None)
                            se['title'] = _text(game, stitle)
                            words = filled(se['title'], *layers, s.get('propertyOverrides'))
                            if words:
                                se['filled'] = words
                        se['sub_of'] = name
                        contracts.setdefault('%s_%d' % (name, i), se)
    # per generator: its giver and the views of its contracts
    for name, e in contracts.items():
        g = generators.setdefault(e['generator'], {'views': defaultdict(int), 'givers': defaultdict(int),
                                                     'settings': defaultdict(int), 'kinds': defaultdict(int)})
        g['views'][e['view']] += 1
        g['kinds'][e['kind']] += 1
        g['settings'][str(e['setting'])] += 1
        if e.get('giver'):
            g['givers'][e['giver']] += 1
    gen_out = {}
    for gname, g in sorted(generators.items()):
        views = dict(sorted(g['views'].items()))
        out = {'contracts': sum(views.values()), 'views': views}
        if len(views) == 1:
            out['view'] = next(iter(views))
            if len(g['kinds']) == 1:
                out['kind'] = next(iter(g['kinds']))
            if len(g['settings']) == 1 and next(iter(g['settings'])) != 'None':
                out['setting'] = next(iter(g['settings']))
        if g['givers']:
            out['giver'] = max(sorted(g['givers']), key=lambda k: g['givers'][k])
        out['src'] = 'game'
        gen_out[gname] = out
    # titles: exact text -> kind, view, setting, when every contract with that title agrees
    by_title = defaultdict(set)
    for e in contracts.values():
        if e.get('title'):
            by_title[e['title']].add((e['kind'], e['view'], e['setting']))
    titles, patterns = {}, []
    for t, ks in sorted(by_title.items()):
        if len(ks) != 1:
            continue
        kind, view, setting = next(iter(ks))
        if TOKEN_RE.search(t):
            literal = TOKEN_RE.sub('', t)
            if len(re.sub(r'\W', '', literal)) >= 8:
                patterns.append({'pattern': title_regex(t), 'kind': kind, 'view': view, 'setting': setting,
                                 'src': 'game'})
        else:
            titles[t] = {'kind': kind, 'view': view, 'setting': setting, 'src': 'game'}
    # how well the fallback rules alone agree with the game's own table (a check, printed and kept)
    agree = disagree = unmatched = 0
    examples = []
    for name, e in sorted(contracts.items()):
        got = match_rules(hand.get('rules'), contract=name, generator=e['generator'])
        if got is None:
            unmatched += 1
        elif got[1] == e['view']:
            agree += 1
        else:
            disagree += 1
            if len(examples) < 8:
                examples.append('%s: rules say %s, the game %s' % (name, got[1], e['view']))
    check = {'contracts': len(contracts), 'same_view': agree, 'other_view': disagree, 'no_rule': unmatched,
             'examples': examples}
    used = set(e['type'] for e in contracts.values() if e.get('type'))
    types_out = {t: {'name': type_names.get(t), 'src': 'game'} for t in sorted(used)}
    return sort_map(contracts), gen_out, titles, patterns, types_out, dict(skipped), check


# =========================================================================== boards and guilds
# The contract boards of 5.0 (T1071): which contracts are handed out at a board rather than in the mobiGlas, how far
# from the board the job lies, and what each guild's own standing asks and gives. All from the records; where the boards
# stand comes from briefs.hand.json `boards` (read from Nyx I's own containers).
BOARD_COMP = 'EntityComponentMissionBoardUIProvider'    # a board's entity: the guild and the companies it lists
BOARD_ENTITY_RE = re.compile(r'board_Console_', re.I)
BOARD_NOT_PLACED = 'Careerboard_Console_HighTech'       # an older set with another company list: in no guild hall
BOARD_KINDS = {'Career': 'career', 'Notice': 'notice'}  # defaultAvailability.missionBoardAvailability
BOARD_REACH = {'Cluster': 'town', 'Sector': 'region', 'PlanetaryBody': 'planet', 'SolarSystem': 'system'}
BOARD_PEOPLE = {('LocationCondition_RequiredFactionHostility', 'Hostile'): 'outlaws',
                ('LocationCondition_ExcludedFactionHostility', 'Hostile'): 'not outlaws',
                ('LocationCondition_RequiredFactionHostility', 'Neutral'): 'neutral'}
GUILD_SCOPE = 'SReputationScopeParams.ReputationScope_Guild'
BOARD_WHERE = ('open', 'indoors', 'mixed')


def faction_giver(game, record):
    """A handler's faction reputation by its English name, or None. The giver of a contract whose contractor text is
    filled at run time ("~mission(Contractor|...)", Adagio Holdings' way) or is not given at all (four of FTL Courier's), where the
    handler names the company."""
    d = game.dc.record(record, 2) if record else None
    return _text(game, d.get('displayName')) if d else None


class BoardReader:
    """The career boards (one per guild, each listing its companies), the notice boards, and a contract's part in them."""

    def __init__(self, game, br, hand):
        self.game, self.br, self.hand = game, br, hand.get('boards') or {}
        self.where = [(re.compile(r['match']), r['where']) for r in self.hand.get('where') or []]
        ladder = br.ladders.get(GUILD_SCOPE) or {'ranks': [], 'from': []}
        self.guilds, self.by_company, self.keys = {}, {}, {}
        for r in game.dc.records:
            if r['struct'] != 'EntityClassDefinition' or not BOARD_ENTITY_RE.search(r['name']) \
                    or BOARD_NOT_PLACED.lower() in r['name'].lower():
                continue
            b = (_comp(game.dc.record(r, 4), BOARD_COMP) or {}).get('boardType') or {}
            fac = b.get('guildFactionReputation')
            if not fac:
                continue
            name = faction_giver(game, fac)
            key = self.keys[fac] = slug(name)
            g = self.guilds.setdefault(key, {'name': name, 'companies': set()})
            for f in b.get('factions') or []:
                g['companies'].add(faction_giver(game, f))
                self.by_company[f] = key
        for g in self.guilds.values():
            g.update({'companies': sorted(g['companies']), 'ranks': list(ladder['ranks']), 'from': list(ladder['from']),
                      'on_board': 0, 'in_mobiglas': 0, 'opens': [0] * len(ladder['ranks'])})
        self.no_company = set()

    def guild_key(self, faction):
        """The guild of a faction-reputation record: one of a board's, else by its own name (a guild with no board)."""
        if faction not in self.keys:
            self.keys[faction] = slug(faction_giver(self.game, faction) or short_record(faction))
        return self.keys[faction]

    def read(self, h, c, props, template):
        """(`board`, `guild`) of one contract entry, each None when the records give none. `board`: {kind: career or
        notice, guild: the board's, reach: how far from the board the job lies (town, region, planet, system),
        mobiglas: true when the record does not hide it there, people: whose site the job picks (outlaws, not outlaws,
        neutral: the record's faction filter, required or excluded; a delivery's own drop-off only when it picks no
        other) or null, size: the site sizes it asks for or null, where: open, indoors, mixed (briefs.hand.json) or null}. `guild`: {key,
        rank: the lowest standing of the guild it asks for, as a step of guilds.<key>.ranks, or null for none, rep: the
        guild standing it pays on Completed, or null}."""
        a = h.get('defaultAvailability') or {}
        kind = BOARD_KINDS.get(a.get('missionBoardAvailability'))
        board = None
        if kind:
            fr = h.get('factionReputation')
            if kind == 'career' and fr not in self.by_company:
                self.no_company.add(short_record(fr or '-'))
            # the sites the job picks: where it is done, or with no such site where it is delivered
            spots = [(n, p['value']) for n, p in props.items()
                     if (p.get('value') or {}).get('_type') == 'MissionPropertyValue_ScopedLocation']
            spots = [v for n, v in spots if not n.lower().startswith('dropoff')] or [v for _n, v in spots]
            people = set(BOARD_PEOPLE.get((f.get('_type'), f.get('hostility')))
                         for f in (v.get('factionFilter') or {} for v in spots)) - {None}
            sizes = set(short_record(x) for z in (v.get('locationSizeFilter') or {} for v in spots)
                        if 'Required' in (z.get('_type') or '')
                        for x in (z.get('locationSizes') or [z.get('locationSize')]) if x)
            board = {'kind': kind, 'guild': self.by_company.get(fr) if kind == 'career' else None,
                     'reach': BOARD_REACH.get((h.get('localGeneratorParams') or {}).get('scope')),
                     'mobiglas': not a.get('hideInMobiGlas'), 'people': sorted(people) or None,
                     'size': sorted(sizes) or None,
                     'where': next((w for rx, w in self.where if rx.search(template or '')), None)}
        rank = rep = key = None
        for p in (a.get('prerequisites') or []) + (c.get('additionalPrerequisites') or []):
            if p and p.get('_type') == 'ContractPrerequisite_Reputation' and p.get('scope') == GUILD_SCOPE:
                key = self.guild_key(p.get('factionReputation'))
                step = self.br.rank_step(GUILD_SCOPE, p.get('minStanding'))
                rank = step if rank is None or (step or 0) > rank else rank
        for r, _on in self.br.paid(c, 'ContractResult_LegacyReputation')[0]:
            ra = r.get('contractResultReputationAmounts') or {}
            if ra.get('reputationScope') == GUILD_SCOPE:
                key = self.guild_key(ra.get('factionReputation'))
                rep = (rep or 0) + (self.br.rep_amount(ra.get('reward')) or 0)
        return board, ({'key': key, 'rank': rank, 'rep': rep} if key else None)

    def mark(self, b, src, props):
        """Put `board` and `guild` on a contract's row `b` (only where there is one), and its system: the boards stand
        on one planet only, so a board's contract with no system of its own is in that planet's."""
        board, guild = self.read(src['h'], src['c'], props, src['template']) if src['be'] is None else (None, None)
        if board:
            b['board'] = board
            b['system'] = b['system'] or self.hand.get('system')
        if guild:
            b['guild'] = guild

    def count(self, b):
        """Count a top-level row in its guild's totals (`opens`: per rank, the contracts that rank opens)."""
        g = self.guilds.get((b.get('guild') or {}).get('key') or (b.get('board') or {}).get('guild'))
        if g:
            g['on_board' if b.get('board') else 'in_mobiglas'] += 1
            step = (b.get('guild') or {}).get('rank') or 0
            if step < len(g['opens']):
                g['opens'][step] += 1

    def doc(self, rows):
        """(`boards`, `guilds`) of briefs.json."""
        tops = [b for b in rows.values() if not b.get('sub_of')]
        n = {k: sum(1 for b in tops if (b.get('board') or {}).get('kind') == k) for k in ('career', 'notice')}
        return ({'system': self.hand.get('system'), 'body': self.hand.get('body'), 'contracts': n,
                 'halls': self.hand.get('halls') or []}, sort_map(self.guilds))


def family_board(members):
    """A family's `board` (null with no board contract): {board: how many of its contracts are handed out at a board,
    only_board: how many of those the mobiGlas does not list, of: its contracts, kinds, guilds, reach: the different
    ones in the order town, region, planet, system, where: the different words}; and its `guild` (null with none):
    {key: the guild when all name one, else null, rank: [lowest, highest] asked, a contract that asks for none counted
    as 0, rep: [lowest, highest] paid}."""
    bs = [b['board'] for b in members if b.get('board')]
    gs = [b['guild'] for b in members if b.get('guild')]
    board = {'board': len(bs), 'only_board': sum(1 for x in bs if not x['mobiglas']), 'of': len(members),
             'kinds': sorted(set(x['kind'] for x in bs)),
             'guilds': sorted(set(x['guild'] for x in bs if x['guild'])),
             'reach': [r for r in BOARD_REACH.values() if any(x['reach'] == r for x in bs)],
             'where': [w for w in BOARD_WHERE if any(x['where'] == w for x in bs)]} if bs else None
    keys = set(g['key'] for g in gs)
    guild = {'key': next(iter(keys)) if len(keys) == 1 else None, 'rank': span((g['rank'] or 0) for g in gs),
             'rep': span(g['rep'] for g in gs)} if gs else None
    return board, guild


# =========================================================================== contract briefs
# briefs.json: what the game's own records say about each contract of contracts.json.
# "prop X" is a mission property named X, layered as the game layers it: the contract's override, else
# the handler's, else the template's. A figure the record lacks is null, never 0 or a default word.
BRIEF_TIERS = ('Intro', 'VeryEasy', 'Easy', 'Medium', 'Hard', 'VeryHard', 'Super')
BRIEF_SCALES = (('skill', 'mechanicalSkill', 'EDifficultyRange_MechanicalSkill'),
                ('mental', 'mentalLoad', 'EDifficultyRange_MentalLoad'),
                ('risk', 'riskOfLoss', 'EDifficultyRange_RiskOfLoss'),
                ('knowledge', 'gameKnowledge', 'EDifficultyRange_GameKnowledge'))
BRIEF_ORDERS_KEPT = 8                       # orders kept per haul; `orders_more` counts the rest
BRIEF_OTHER_SHARE = 0.02                    # more top-level contracts than this share in `other` fails the run
BRIEF_SPAN_FIELDS = ('rank', 'crimestat', 'skill', 'mental', 'risk', 'knowledge', 'expected', 'deadline', 'buy_in',
                     'rep', 'pay', 'items', 'waves')
STEP_RE = re.compile(r'_(\d+)$')
# a tier word as a whole part of the name (ruling U32): between underscores or the name's ends, digits allowed
# after it ("Intro01"); "MediumQuantity", "RMCMedium" and "SuperHeavyCombat" are not tiers. The longest word
# found wins, so "VeryHard" is not "Hard"
TIER_RE = re.compile(r'(?:^|_)(%s)\d*(?=_|$)' % '|'.join(BRIEF_TIERS))
SCU_RE = re.compile(r'(\d+(?:\.\d+)?)SCU$', re.I)
# property names compared without case (ruling U33): a handler spells "DropOffLocation_BP" where its template
# spells "DropoffLocation_BP"
DROP_RE = re.compile(r'^(Destination\d*|DropoffLocation\d*(_BP\d*)?)$', re.I)
DROP_ORDER_RE = re.compile(r'^HaulingOrderForDropoff\d+$', re.I)
PICKUP_RE = re.compile(r'^PickupLocation\d*(_BP\d*)?$', re.I)
OUTCOMES_ENUM = 'EMissionResult'            # a result's missionResults: one flag per option, in the enum's order
OUTCOMES_FIRST = ['Completed', 'InProgress']    # the two flags read (ruling U26); the run stops when they move
ORDER_RESOURCE = ('_Resource',)                              # _type endings of a resource order
ORDER_ITEM = ('_EntityClass', '_MissionItem', '_EntityClasses', '_Or')   # and of an item order
UNSET_TEXT = ('', '@LOC_UNINITIALIZED', '@LOC_EMPTY', '@LOC_PLACEHOLDER')
# the sites of on-foot contracts (stage FW2b)
SITE_STRUCT = 'MissionLocationTemplate'     # a mission site: its tags, its name text, its own people
FACTION_STRUCT = 'Faction'                  # a faction: `defaultReaction` to the player (Hostile, Neutral, Friendly)
FACTION_REACTION = 'defaultReaction'
FACTION_HOSTILE = 'Hostile'
HOSTILITY_COMP = 'SEntityComponentHostilityParams'   # an entity class's faction (`factionSC`)
SITE_TYPE_ROOT = 'Missions/LocationType/'   # a site's type tags sit under this tag, minus the two below
SITE_SETTING_ROOT = SITE_TYPE_ROOT + 'LocationSetting/'
SITE_SYSTEM_ROOT = SITE_TYPE_ROOT + 'System/'
SITE_SETTINGS = {'Surface': 'surface', 'Space': 'space'}
SITE_NAME_TAG = 'Missions/Text/Name'        # the string variant that holds a site's name text
SITE_LOCATION_TYPES = ('Location', 'Locations')     # _type endings of a location property (MissionPropertyValue_...)
SITE_LOCATION_FIRST = re.compile(r'missionlocation|^location$')   # a mission-location property's name (U48)
SITE_LIST_BUCKETS = ((1, 1, '1'), (2, 2, '2'), (3, 3, '3'), (4, 9, '4-9'), (10, 49, '10-49'), (50, None, '50+'))
ENCOUNTER_GROUPS_KEPT = 6                   # ship groups kept per encounter, in the records' order; `groups_more` the rest
ENCOUNTER_CLASSES_MAX = 12                  # a group whose options select more ship classes than this: null
ENCOUNTER_CLASSES_SRC = 'tags, unverified'  # stands beside every `classes`: a method kept for check K14
# the tag families that never select a ship class, whoever carries them (ruling U51): they tell the spawner what to
# do with the ship, not which ship: its cargo, its spawn flags, its role in the mission, its pilot's skill, its crew.
# Ignored among an option's positive tags (every other positive tag is a selecting tag) and among its negative ones
ENCOUNTER_NOT_SELECTING = ('AI/CargoManifest/', 'AI/Ship/SpawnFlags/', 'AI/Spawning/Identifier/',
                           'AI/SkillDefinitions/', 'AI/CrewManifest/')
ENCOUNTER_FACTION = 'AI/Faction/'           # a spawn option's faction tag; the rest of the path is the word kept
ENCOUNTER_CLASS = 'AI/Ship/CombatClass/'    # its combat class tag, likewise
# the combat classes in the scale's order (VeryEasy to VeryHard), then the two the options also carry, Super as the
# tiers place it and EndGame last [verify: the records give no order]; a word not here sorts after them by name and
# is counted (`encounter_class_off_scale`)
ENCOUNTER_CLASS_SCALE = ('VeryEasy', 'Easy', 'Medium', 'Hard', 'VeryHard', 'Super', 'EndGame')
ENCOUNTER_SKILL_RE = re.compile(r'^AI/SkillDefinitions/Description/HumanPilot(\d+)$')   # the pilot skill tag
ENCOUNTER_KEY_DIGITS = 10                   # hex digits of SHA-1 in an encounter's key (ruling U36)
VEHICLE_FOLDERS = ('/entities/spaceships/', '/entities/groundvehicles/')   # where build_ships finds its classes


def family_key(giver, shape, setting, lawful):
    """`<giver>/<shape id>/<setting or ->/<lawful, unlawful or ->`: the giver as names.norm() reads each of its
    words, joined by hyphens ("Rough & Ready" -> "rough-ready"), "-" for no giver; the shape's id, never its
    word, so rewording a shape or a giver's punctuation moves no key."""
    words = [w for w in (norm(x) for x in (giver or '').split()) if w]
    side = '-' if lawful is None else ('lawful' if lawful else 'unlawful')
    return '%s/%s/%s/%s' % ('-'.join(words) or '-', shape, setting or '-', side)


def shape_of(name, legacy, shapes):
    """The first row of briefs.hand.json `shapes` whose `match` (template names) or `legacy` (legacy title keys)
    expression matches, as its id; 'other' when none does."""
    for s in shapes:
        pat = s.get('legacy') if legacy else s.get('match')
        if pat and name and re.search(pat, name):
            return s['id']
    return 'other'


def span(values):
    """[lowest, highest] over the values (each a number or a [low, high] pair), nulls passed over; null when none."""
    lo = hi = None
    for v in values:
        if v is None:
            continue
        a, b = (v[0], v[1]) if isinstance(v, list) else (v, v)
        if a is not None:
            lo = a if lo is None else min(lo, a)
        if b is not None:
            hi = b if hi is None else max(hi, b)
    return None if lo is None and hi is None else [lo, hi]


def tier_of(name):
    """The tier word of a contract's debugName (TIER_RE: a whole part of the name), the longest found; None."""
    tiers = TIER_RE.findall((name or '').strip())
    return max(tiers, key=len) if tiers else None


def flag(values):
    """'all', 'some' or 'none' over the contracts that carry the field (True / False); null when none carries it."""
    vs = [v for v in values if v is not None]
    if not vs:
        return None
    n = sum(1 for v in vs if v)
    return 'all' if n == len(vs) else ('some' if n else 'none')


def _whole(v):
    """A record's number as an int when it is whole (the prices' _num is another function)."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _pname(p):
    """A property's name: its missionVariableName, or its extendedTextToken when it has none."""
    return p.get('missionVariableName') or p.get('extendedTextToken') or ''


def _object(d):
    """`d`, or None when every value in it is None (ruling U35: a nested object stands when the record gives at
    least one of its parts)."""
    return d if any(v is not None for v in d.values()) else None


def _props(*layers):
    """Mission properties by name in lower case, later layers replacing earlier ones (template, handler,
    contract): the higher layer's property stands whatever its spelling (ruling U33; that the game compares the
    names so is an inference from 42 handler overrides that spell their template's name differently)."""
    out = {}
    for layer in layers:
        for p in layer or []:
            if p:
                out[_pname(p).lower()] = p
    out.pop('', None)
    return out


def _case_variants(*layers):
    """True when the layers spell one property's name in two ways (counted in `props_case_variants`)."""
    seen = {}
    for layer in layers:
        for p in layer or []:
            n = _pname(p) if p else ''
            if n and seen.setdefault(n.lower(), n) != n:
                return True
    return False


def _prop(props, name):
    """The value of the property `name` in `props` (from _props), the name compared without case; else of the
    property whose extendedTextToken is `name`."""
    key = name.lower()
    p = props.get(key)
    if p is None:
        p = next((q for q in props.values() if (q.get('extendedTextToken') or '').lower() == key), None)
    return p.get('value') if p else None


def _pvalue(v):
    """The value a property holds: a Boolean's flag, an Integer's or a Float's first option, a StringHash's
    first text key that is set; None when it holds none."""
    if not v:
        return None
    t = v.get('_type')
    if t == 'MissionPropertyValue_Boolean':
        return v.get('value')
    if t in ('MissionPropertyValue_Integer', 'MissionPropertyValue_Float'):
        opts = [o for o in v.get('options') or [] if o]
        return _whole(opts[0].get('value')) if opts else None
    if t == 'MissionPropertyValue_StringHash':
        for o in v.get('options') or []:
            if o and o.get('textId') not in UNSET_TEXT:
                return o['textId']
    return None


def _results(c, t):
    return [r for r in ((c.get('contractResults') or {}).get('contractResults') or []) if r and r.get('_type') == t]


def _last_part(key):
    return key.rsplit('_', 1)[-1] if key else None


def _scu(key):
    m = SCU_RE.search(key or '')
    return _whole(float(m.group(1))) if m else None


def tag_has(tags, want):
    """True when one of `tags` (tag paths) is `want` or a tag below it: how a site's tags answer one term of a
    location search (T303's read; that the server compares so is a method, [verify])."""
    return any(t == want or t.startswith(want + '/') for t in tags)


def tag_search_hits(alts, tags):
    """True when the tags answer one of the search's alternatives: every positive term, no negative one. An
    alternative with no positive term answers nothing."""
    return any(pos and all(tag_has(tags, p) for p in pos) and not any(tag_has(tags, n) for n in neg)
               for pos, neg in alts)


SITE_WORDS = ('open', 'indoors', 'mixed')   # a site's `where`: "mixed" is open ground and an enclosed part ("Partly indoors")


def hand_where(hand_sites, key):
    """The first briefs.hand.json `sites` entry whose `match` expression matches the site key: (where, src), or
    None. An entry's `where` is one of three words, "open", "indoors" or "mixed" (open ground and an enclosed part
    of the place's own); an entry without a src or with any other word stops the run."""
    for e in hand_sites or []:
        if not isinstance(e, dict) or e.get('where') not in SITE_WORDS or not str(e.get('src') or '').strip() \
                or not e.get('match'):
            sys.exit('briefs.hand.json sites: every entry needs a `match`, a `where` of "open", "indoors" or "mixed" '
                     'and a non-empty `src`: %r' % (e,))
        if re.search(e['match'], key):
            return e['where'], e['src']
    return None


def site_where(types, interior, hand_sites, key):
    """(where, where_src) of a site, `where` one of three words or None: a hand entry
    that matches the key wins ("open", "indoors" or "mixed"); else
    "indoors" from a type tag of the interior list (`interior`: paths under SITE_TYPE_ROOT, a tag below one
    counting); else (None, None). A surface site, or one with no interior tag, is not thereby open."""
    h = hand_where(hand_sites, key)
    if h:
        return h[0], 'hand'
    if any(tag_has(types, t) for t in interior):
        return 'indoors', 'type tag'
    return None, None


def own_people(reactions_of_groups, factions):
    """A site's `own` from its groups: `reactions_of_groups` one default reaction per group (None where the
    group's faction does not resolve), `factions` {faction: groups}. None with no group; `not_hostile` true when
    any group's faction is not Hostile by default, false when every one is, else null."""
    rs = list(reactions_of_groups)
    if not rs:
        return None
    if any(r is not None and r != FACTION_HOSTILE for r in rs):
        nh = True
    elif all(r == FACTION_HOSTILE for r in rs):
        nh = False
    else:
        nh = None
    return {'groups': len(rs), 'factions': dict(sorted(factions.items())), 'not_hostile': nh}


def site_list_bucket(n):
    for lo, hi, word in SITE_LIST_BUCKETS:
        if n >= lo and (hi is None or n <= hi):
            return word
    return None


# ------------------------------------------------------------------ the encounter
def _tag_paths(tl, paths):
    """The tag paths of a TagList (`paths`: a Tag record's name to its path; a name not in it is kept as it is)."""
    return [paths.get(t, t) for t in (tl or {}).get('tags') or [] if t]


def _amount(v):
    """A count of ships or people as the record gives it: a whole number of at least 0, else None (a negative one,
    such as the maxSpawns of -1 on one option of this build, is no figure)."""
    v = _whole(v)
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _class_order(word):
    return (ENCOUNTER_CLASS_SCALE.index(word) if word in ENCOUNTER_CLASS_SCALE else len(ENCOUNTER_CLASS_SCALE), word)


def ship_group(g, paths):
    """(row, options) of one group of a ShipSpawnDescriptions value: the row in the shape {name, ships,
    faction, class, skill}, and each option's (positive, negative) tag paths; (None, []) for a group with no slot.
    A slot is an entry of the group's `ships` with at least one option (the options are weighted alternatives).
    `ships` is per slot the least and the most concurrentAmount among its options, added over the slots (null when
    an option gives none); `faction` and `class` the words of the AI/Faction and AI/Ship/CombatClass tags among the
    options' positive tags, sorted and in the scale's order, null with none; `skill` the span of the HumanPilot<nn>
    tags, null with none; `name` the group's Name, null when empty. Nothing else is read from the tags."""
    slots = [s for s in ([o for o in (sl.get('options') or []) if o] for sl in g.get('ships') or [] if sl) if s]
    if not slots:
        return None, []
    opts = [(tuple(_tag_paths(o.get('tags'), paths)), tuple(_tag_paths(o.get('negativeTags'), paths)))
            for s in slots for o in s]
    spans = []
    for s in slots:
        amounts = [_amount(o.get('concurrentAmount')) for o in s]
        spans.append(None if None in amounts else (min(amounts), max(amounts)))
    pos = [t for p, _neg in opts for t in p]
    words = lambda root: set(t[len(root):] for t in pos if t.startswith(root) and len(t) > len(root))  # noqa: E731
    skills = [int(m.group(1)) for m in (ENCOUNTER_SKILL_RE.match(t) for t in pos) if m]
    return {'name': g.get('Name') or None,
            'ships': None if None in spans else [sum(a for a, _b in spans), sum(b for _a, b in spans)],
            'faction': sorted(words(ENCOUNTER_FACTION)) or None,
            'class': sorted(words(ENCOUNTER_CLASS), key=_class_order) or None,
            'skill': span(skills)}, opts


def option_people(settings):
    """(most, at_once) of one people option's autoSpawnSettings (ruling U52): its maxSpawns and its
    maxConcurrentSpawns, each only where _amount takes it as a figure, else None. An option whose own figures
    contradict each other gives (None, None): maxConcurrentSpawns above maxSpawns (both figures), or a minGroupSize of
    1 or more above maxConcurrentSpawns or above maxSpawns (each compared only where it is a figure). minGroupSize
    and maxGroupSize say how many arrive together and are in neither figure; maxGroupSize is not read."""
    s = settings or {}
    most, at_once, least = (_amount(s.get(f)) for f in ('maxSpawns', 'maxConcurrentSpawns', 'minGroupSize'))
    if most is not None and at_once is not None and at_once > most:
        return None, None
    if least is not None and least >= 1 and any(v is not None and least > v for v in (most, at_once)):
        return None, None
    return most, at_once


def people_of(npc_values, paths):
    """The `people` of an encounter from the NPCSpawnDescriptions values (ruling U52): {groups: the
    groups with at least one option, most: no more than this many people come from the contract's own groups over its
    whole course, at_once: no more than this many of them are alive at one time, factions: the words of the AI/Faction
    tags among the options' positive character tags, sorted, null with none}. Both count people: per option its
    maxSpawns and its maxConcurrentSpawns (option_people: no figure from an option that contradicts itself); per
    group the largest among its options (they are weighted alternatives, one is picked), none when any option gives
    none; added over the groups, null when any group gives none. The group sizes are not multiplied in. That the
    figures count people is read from the records' own group names ("CQC x 3"), [verify] about the spawner, whose code
    is not in the client's files. None with no group."""
    groups = [s for s in ([o for o in (g.get('options') or []) if o] for v in npc_values
                          for g in v.get('spawnDescriptions') or [] if g) if s]
    if not groups:
        return None

    def total(i):
        per = []
        for g in groups:
            vals = [option_people(o.get('autoSpawnSettings'))[i] for o in g]
            per.append(None if None in vals else max(vals))
        return None if None in per else sum(per)
    factions = set(t[len(ENCOUNTER_FACTION):] for g in groups for o in g
                   for t in _tag_paths((o.get('autoSpawnSettings') or {}).get('positiveCharacterTags'), paths)
                   if t.startswith(ENCOUNTER_FACTION) and len(t) > len(ENCOUNTER_FACTION))
    return {'groups': len(groups), 'most': total(0), 'at_once': total(1), 'factions': sorted(factions) or None}


def option_resolve(pos, neg, vehicles, carried):
    """(classes, why) for one spawn option (ruling U51): `classes` the sorted, non-empty list of the classes (keys of
    `vehicles`: a class to its entity tag paths) whose tags hold every selecting tag of `pos` and none of the tags of
    `neg`, `why` None; or (None, why) when the option does not resolve, `why` naming which of the three ways:
    'no_selecting' (no positive tag outside ENCOUNTER_NOT_SELECTING), 'uncarried' (a selecting tag is in no class's
    tags, `carried`: the option names something the method cannot see, so it is not dropped either) or 'no_class'
    (each selecting tag is carried, but no class fits). The five families are ignored among the negative tags too.
    The spawner's own rule is not in the client's files: this is an assumption kept for check K14, never a fact
    ([verify])."""
    sel = [t for t in pos if not t.startswith(ENCOUNTER_NOT_SELECTING)]
    if not sel:
        return None, 'no_selecting'
    if any(t not in carried for t in sel):
        return None, 'uncarried'
    excl = [t for t in neg if not t.startswith(ENCOUNTER_NOT_SELECTING)]
    fit = sorted(k for k, tags in vehicles.items() if all(t in tags for t in sel) and not any(n in tags for n in excl))
    return (fit, None) if fit else (None, 'no_class')


def option_classes(pos, neg, vehicles, carried):
    """The ship classes one spawn option resolves to, sorted and never empty, or None when it does not resolve
    (option_resolve says which way; ruling U51)."""
    return option_resolve(pos, neg, vehicles, carried)[0]


def encounter_of(ship_values, npc_values, paths, classes_of=None, notes=None, unresolved_of=None):
    """A contract's encounter from its ShipSpawnDescriptions and NPCSpawnDescriptions values, in
    the order its properties are layered: {groups, groups_more, classes, classes_src, people}, each part only where
    the records give it; None with neither kind. `groups` are the first ENCOUNTER_GROUPS_KEPT groups with a slot,
    `groups_more` the number of the rest. `classes_of(options)` gives a group's classes (a sorted, non-empty list of
    at most ENCOUNTER_CLASSES_MAX classes, else None, never an empty list: ruling U51); `classes` is a list beside
    `groups`, one entry per kept group, a null entry kept in its place (group names repeat within a contract and some
    are empty, so a map by name cannot hold them), and stands, with `classes_src`, only when one kept group has a
    list. `notes` (a dict), when given, gets `classes`: every kept group's entry, kept or not, and with
    `unresolved_of(options)` (true when an option of the group does not resolve) `unresolved`: how many kept groups
    have such an option, for the counts."""
    rows, opts = [], []
    for v in ship_values:
        for g in v.get('spawnDescriptions') or []:
            if g:
                row, o = ship_group(g, paths)
                if row is not None:
                    rows.append(row)
                    opts.append(o)
    out = {}
    if rows:
        out['groups'] = rows[:ENCOUNTER_GROUPS_KEPT]
        out['groups_more'] = len(rows) - len(out['groups'])
        if classes_of is not None:
            every = [classes_of(o) for o in opts]          # every group read, so the counts cover every tag set
            kept = every[:ENCOUNTER_GROUPS_KEPT]
            if notes is not None:
                notes['classes'] = kept
                if unresolved_of is not None:
                    notes['unresolved'] = sum(1 for o in opts[:ENCOUNTER_GROUPS_KEPT] if unresolved_of(o))
            if any(c is not None for c in kept):
                out['classes'] = kept
                out['classes_src'] = ENCOUNTER_CLASSES_SRC
    people = people_of(npc_values, paths)
    if people is not None:
        out['people'] = people
    return out or None


def encounter_key(enc):
    """An encounter's key (ruling U36): "e" and the first ENCOUNTER_KEY_DIGITS hex digits of the SHA-1 of the
    object as JSON with sorted keys, the separators "," and ":", ensure_ascii off, in UTF-8."""
    text = json.dumps(enc, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return 'e' + hashlib.sha1(text.encode('utf-8')).hexdigest()[:ENCOUNTER_KEY_DIGITS]


def keep_encounter(encounters, enc):
    """The key of `enc` in `encounters` (a dict, added to); None for no encounter. Two different objects under one
    key stop the run."""
    if enc is None:
        return None
    k = encounter_key(enc)
    if encounters.setdefault(k, enc) != enc:
        sys.exit('briefs: two different encounters share the key %s; lengthen ENCOUNTER_KEY_DIGITS (ruling U36).' % k)
    return k


class EncounterReader:
    """The ship classes a spawn option resolves to (the encounter's `classes`, ruling U51): the entity tags of every
    class build_ships keeps (`ship_codes`, read from the same folders), and the tag paths of the site reader. Each
    different option is resolved once (option_resolve: the five families of ENCOUNTER_NOT_SELECTING select nothing;
    an option resolves to a non-empty list, or does not resolve in one of three ways); `counts()` gives the tag-set
    counts briefs.hand.json `expect` pins, the three ways apart. An assumption kept for check K14, [verify]."""

    def __init__(self, game, paths, ship_codes):
        self.paths = paths
        want = set(ship_codes or ())
        self.vehicles = {}
        for r in game.dc.records:
            if r['struct'] != 'EntityClassDefinition' or not any(f in r['file'] for f in VEHICLE_FOLDERS):
                continue
            code = short_record(r['name'])
            if code in want:
                d = game.dc.record(r, 2) or {}
                self.vehicles[code] = frozenset(paths.get(t, t) for t in d.get('tags') or [] if t)
        self.carried = frozenset(t for tags in self.vehicles.values() for t in tags)
        self._options = {}

    def _resolve(self, pos, neg):
        k = (tuple(sorted(pos)), tuple(sorted(neg)))
        if k not in self._options:
            self._options[k] = option_resolve(pos, neg, self.vehicles, self.carried)
        return self._options[k]

    def option(self, pos, neg):
        """The classes one option resolves to (a sorted, non-empty list), or None when it does not resolve."""
        return self._resolve(pos, neg)[0]

    def unresolved(self, opts):
        """True when an option of a group (`opts`: its (positive, negative) tag paths) does not resolve."""
        return any(self.option(pos, neg) is None for pos, neg in opts)

    def classes(self, opts):
        """A group's entry in `classes`: the sorted union of its options' classes when every option resolves and the
        union has at most ENCOUNTER_CLASSES_MAX classes, else None; never an empty list (ruling U51)."""
        sets = [self.option(pos, neg) for pos, neg in opts]
        if None in sets:
            return None
        names = sorted(set(c for s in sets for c in s))
        return names if len(names) <= ENCOUNTER_CLASSES_MAX else None

    def encounter(self, ship_values, npc_values, notes=None):
        return encounter_of(ship_values, npc_values, self.paths, self.classes, notes, self.unresolved)

    def counts(self):
        """Over every different (positive, negative) tag set of the options read: how many, and of those that do not
        resolve how many have no selecting tag, name a selecting tag no class carries, or fit no class although each
        selecting tag is carried (ruling U51 point 2, a to c); and the classes read."""
        why = [w for _c, w in self._options.values()]
        return {'encounter_tag_sets': len(why),
                'encounter_tag_sets_no_class': why.count('no_class'),
                'encounter_tag_sets_uncarried': why.count('uncarried'),
                'encounter_tag_sets_no_selecting': why.count('no_selecting'),
                'encounter_vehicle_classes': len(self.vehicles)}


class SiteReader:
    """The records behind the sites: every MissionLocationTemplate's tags and own
    spawn groups, the factions' default reactions, and the entity classes a spawn group can pick. Read once.

    A group's faction is its `factionOverride` when it has one; else the one faction (`SEntityComponent
    HostilityParams.factionSC`) shared by every entity class whose tags hold all the group's positive character
    tags and none of its negative ones, compared as a location search compares tags (that the server picks a
    group's people so is a method, [verify]); else it does not resolve. The `AI/Faction/<x>` tag a group carries
    names no Faction record by itself (Outcasts, Pirates, Salamanders have none of that name); the entity classes
    that carry it do."""

    def __init__(self, game, hand):
        dc = self.dc = game.dc
        self.game = game
        self.interior = list(hand.get('interior_tags') or [])
        self.hand_sites = hand.get('sites') or []
        for e in self.hand_sites:                       # an entry without its src stops the run here
            hand_where([e], '')
        names, parent = {}, {}
        for r in dc.records:
            if r['struct'] == 'Tag':
                d = dc.record(r, 1)
                names[r['name']] = d.get('tagName') or r['name']
                for ch in d.get('children') or []:
                    if ch:
                        parent[ch] = r['name']
        self.paths = {}
        for n in names:
            parts, cur = [], n
            while cur and len(parts) < 16:
                parts.append(names.get(cur, cur))
                cur = parent.get(cur)
            self.paths[n] = '/'.join(reversed(parts))
        self.reactions = {}
        for r in dc.records:
            if r['struct'] == FACTION_STRUCT:
                self.reactions[r['name']] = dc.record(r, 0).get(FACTION_REACTION)
        if not self.reactions or any(not isinstance(v, str) for v in self.reactions.values()):
            sys.exit('briefs: no %s records with a %s on this build; the sites\' own people cannot be judged. Update '
                     'the site reader (stage FW2b).' % (FACTION_STRUCT, FACTION_REACTION))
        self.npcs = []
        for r in dc.records:
            if r['struct'] != 'EntityClassDefinition':
                continue
            d = dc.record(r, 2)
            comp = next((c for c in d.get('Components') or [] if c and c.get('_type') == HOSTILITY_COMP), None)
            if comp is not None:
                self.npcs.append((frozenset(self.paths.get(t, t) for t in d.get('tags') or [] if t),
                                  comp.get('factionSC')))
        self._groups = {}
        self.records = {}
        for r in dc.records:
            if r['struct'] == SITE_STRUCT:
                d = dc.record(r, 5) or {}
                ld = d.get('locationData') or {}
                self.records[short_record(r['name'])] = {
                    'tags': frozenset(self.tag_list(ld.get('generalTags'))),
                    'name': next((v.get('string') for v in (ld.get('stringVariants') or {}).get('variants') or []
                                  if v and self.paths.get(v.get('tag')) == SITE_NAME_TAG), None),
                    'groups': [a for a in ld.get('autoSpawnSettings') or [] if a]}

    def tag_list(self, tl):
        return [self.paths.get(t, t) for t in (tl or {}).get('tags') or [] if t]

    def search(self, props):
        """(searches, empty slots) of a contract's properties (from _props): the alternatives [(positive, negative)]
        of every mission-location property (a Location or Locations value whose name holds missionlocation or is
        location, without regard to case) that has a search, and how many such properties have none (ruling U48).
        No other location property counts: the nearby place, the parent, a drop-off or a pick-up is no site."""
        found, empty = [], 0
        for name, p in props.items():
            v = p.get('value') or {}
            if not (v.get('_type') or '').endswith(SITE_LOCATION_TYPES) or not SITE_LOCATION_FIRST.search(name):
                continue
            alts = [(tuple(self.paths.get(t, t) for t in ts.get('positiveTags') or [] if t),
                     tuple(self.paths.get(t, t) for t in ts.get('negativeTags') or [] if t))
                    for m in v.get('matchConditions') or [] if m for ts in m.get('tagSearch') or [] if ts]
            if alts:
                found.append(alts)
            else:
                empty += 1
        return found, empty

    def sites_of(self, alts):
        """The sorted keys of the sites the search picks, or None when it picks none."""
        hits = sorted(k for k, s in self.records.items() if tag_search_hits(alts, s['tags']))
        return hits or None

    def contract_sites(self, props):
        """(list, notes) of a contract (ruling U48): the sorted union of the sites every searched mission-location
        property picks; None when it has no such property, or when one of them picks none (the contract sends the
        player to a place the read cannot name). A property with no search adds nothing and nulls nothing."""
        found, empty = self.search(props)
        lists = [self.sites_of(alts) for alts in found]
        hit = [x for x in lists if x]
        notes = {'no_search': empty > 0, 'no_mission_location': not found,
                 'partial': bool(hit) and len(hit) < len(lists)}
        if not found or len(hit) < len(lists):
            return None, notes
        return sorted(set(k for x in hit for k in x)), notes

    def group_faction(self, a):
        """The Faction record a spawn group's people belong to, or None when it does not resolve."""
        if a.get('factionOverride'):
            return a['factionOverride']
        key = (tuple(sorted(self.tag_list(a.get('positiveCharacterTags')))),
               tuple(sorted(self.tag_list(a.get('negativeCharacterTags')))))
        if key not in self._groups:
            pos, neg = key
            fs = set(f for tags, f in self.npcs if pos and all(tag_has(tags, p) for p in pos)
                     and not any(tag_has(tags, n) for n in neg))
            self._groups[key] = next(iter(fs)) if len(fs) == 1 else None
        return self._groups[key]

    def row(self, key):
        """One row of briefs.json `sites`."""
        s = self.records[key]
        tags = s['tags']
        systems = sorted(set(t[len(SITE_SYSTEM_ROOT):].split('/')[0] for t in tags if t.startswith(SITE_SYSTEM_ROOT)))
        settings = sorted(set(SITE_SETTINGS[t[len(SITE_SETTING_ROOT):]] for t in tags if t.startswith(SITE_SETTING_ROOT)
                              and t[len(SITE_SETTING_ROOT):] in SITE_SETTINGS))
        types = sorted(t[len(SITE_TYPE_ROOT):] for t in tags if t.startswith(SITE_TYPE_ROOT)
                       and not t.startswith((SITE_SETTING_ROOT, SITE_SYSTEM_ROOT)))
        where, src = site_where(types, self.interior, self.hand_sites, key)
        factions, reacts = defaultdict(int), []
        for a in s['groups']:
            f = self.group_faction(a)
            r = self.reactions.get(f) if f else None
            reacts.append(r)
            factions[short_record(f).replace('Faction_', '', 1) if f and r else '?'] += 1
        name = self.game.label(s['name']) if s['name'] else ''
        return {'name': name if valid_name(name) and not name.startswith('<=') else None,
                'system': systems[0] if len(systems) == 1 else None,
                'setting': settings[0] if len(settings) == 1 else None,
                'types': types, 'where': where, 'where_src': src, 'own': own_people(reacts, factions)}

    def counts(self):
        """The faction counts briefs.hand.json `expect` pins (stage FW2b's first step)."""
        return {'factions': len(self.reactions),
                'factions_hostile': sum(1 for v in self.reactions.values() if v == FACTION_HOSTILE)}


class BriefReader:
    """The record reads behind briefs.json, shared by every contract: ladders, reward amounts, blueprint pools,
    deadlines of templates, item names. Each is read once."""

    def __init__(self, game, hand, resources, locations):
        self.game, self.dc = game, game.dc
        self.hand = hand
        self.res_names = {e.get('record'): e.get('name') for e in (resources or {}).values() if e.get('record')}
        self.locations = locations or {}
        self.outcomes = self.dc.enum(OUTCOMES_ENUM)
        if not self.outcomes or self.outcomes[:len(OUTCOMES_FIRST)] != OUTCOMES_FIRST:
            sys.exit('briefs: the enum %s is %s, not %s first; a result\'s outcome flags cannot be read. Update '
                     'the brief reader (ruling U26).' % (OUTCOMES_ENUM, self.outcomes or 'missing',
                                                         ', '.join(OUTCOMES_FIRST)))
        # a standing record is looked up on one ladder only: twelve sit in more than one (ruling U30)
        self.ladders, self.steps = {}, {}
        for r in self.dc.records:
            if r['struct'] == 'SReputationScopeParams':
                self._ladder(r)
        self._cache = {}
        self.left_out = set()
        self.sites = None                      # a SiteReader, set by build_briefs (stage FW2b)
        self.enc = None                        # an EncounterReader, set by build_briefs (stage FW2c)

    def _ladder(self, r):
        d = self.dc.record(r, 3)
        rows = []
        for i, s in enumerate((d.get('standingMap') or {}).get('standings') or []):
            sd = self.dc.record(s, 1) if s else None
            if sd:
                rows.append((sd.get('minReputation') or 0, i, s, _text(self.game, sd.get('displayName'))))
        rows.sort(key=lambda x: (x[0], x[1]))       # rising standing: the records list some ladders top first
        key = re.sub(r'[^a-z0-9]+', '-', (d.get('scopeName') or short_record(r['name'])).lower()).strip('-')
        self.ladders[r['name']] = {'key': key, 'name': _text(self.game, d.get('displayName')),
                                   'scope': d.get('scopeName'), 'ranks': [x[3] for x in rows],
                                   'from': [_whole(x[0]) for x in rows]}
        self.steps[r['name']] = {x[2]: step for step, x in enumerate(rows)}

    def cached(self, kind, key, fn):
        k = (kind, key)
        if k not in self._cache:
            self._cache[k] = fn(key)
        return self._cache[k]

    def template(self, name):
        return self.cached('tpl', name, lambda n: self.dc.record(n, 14) if n else None)

    def rep_amount(self, rec):
        d = self.cached('rep', rec, lambda n: self.dc.record(n, 1) if n else None)
        return _whole(d.get('reputationAmount')) if d else None

    def pool(self, rec):
        def read(n):
            d = self.dc.record(n, 2) or {}
            return sum(1 for b in d.get('blueprintRewards') or [] if b and b.get('blueprintRecord'))
        return self.cached('pool', rec, read)

    def entity_name(self, rec):
        def read(n):
            d = self.dc.record(n, 5)
            a = _comp(d, 'SAttachableComponentParams') or {}
            loc = ((a.get('AttachDef') or {}).get('Localization') or {}).get('Name')
            return _text(self.game, loc)
        return self.cached('ent', rec, read) if rec else None

    def locality(self, rec):
        """(the systems, the words) for a MissionLocality or star-map record, from briefs.hand.json `localities`;
        None for a record the table lacks (counted in `_meta.counts.localities_left_out`)."""
        if not rec:
            return None
        e = (self.hand.get('localities') or {}).get(short_record(rec))
        if e is None:
            self.left_out.add(short_record(rec))
            return None
        word = e['word']
        body = (self.locations.get(e['body']) or {}).get('name') if e.get('body') else None
        return list(e['systems']), ('%s (%s)' % (word, body) if body else word)

    def rank_step(self, ladder, rec):
        """The step of the standing `rec` on `ladder` (a scope record's name), counted from 0; None when the
        standing is not on that ladder."""
        return (self.steps.get(ladder) or {}).get(rec)

    def paid(self, c, t, pool=False):
        """(kept, left out) of the results of type `t` in the contract entry `c`: kept, each as (result, outcome),
        the ones that pay on Completed (with `pool`: on Completed or InProgress, the outcome the first flag
        set); left out, the number of the others. The run stops on a result whose flags do not fit the enum."""
        kept, left = [], 0
        for r in _results(c, t):
            flags = r.get('missionResults')
            if not isinstance(flags, list) or len(flags) != len(self.outcomes):
                sys.exit('briefs: a %s result holds %s outcome flags where the enum %s has %d options; the results '
                         'cannot be read. Update the brief reader (ruling U26).'
                         % (t, len(flags) if isinstance(flags, list) else 'no', OUTCOMES_ENUM, len(self.outcomes)))
            on = [o for o, f in zip(OUTCOMES_FIRST if pool else OUTCOMES_FIRST[:1], flags) if f]
            if on:
                kept.append((r, on[0]))
            else:
                left += 1
        return kept, left


def _stops(props, legacy):
    """(drops, pickups) of a haul from its properties (from _props): the properties named as a destination or a
    pickup, by the name alone, compared without case (ruling U33); a templated haul with no destination property
    counts its HaulingOrderForDropoff<n> properties."""
    names = list(props)
    drops = sum(1 for n in names if DROP_RE.match(n))
    if not drops and not legacy:
        drops = sum(1 for n in names if DROP_ORDER_RE.match(n))
    return drops, sum(1 for n in names if PICKUP_RE.match(n))


def _count(v):
    """An item order's count: the record's whole number, null below 1."""
    v = _whole(v)
    return v if v is not None and v >= 1 else None


def _order(br, o):
    """One hauling order with its own kind's figures (ruling U34): a resource order is {what, min_scu, max_scu,
    max_box_scu}; an item order (a mission item, an entity class, a list, a choice) is {what, min_count,
    max_count}; an order of a type not known here is {what: null} (counted in `orders_unknown`)."""
    t = o.get('_type') or ''
    if t.endswith(ORDER_RESOURCE):
        box = _whole(o.get('maxContainerSize'))
        what = br.res_names.get(short_record(o.get('resource') or '')) or (short_record(o['resource']) if o.get('resource') else None)
        lo, hi = _whole(o.get('minSCU')), _whole(o.get('maxSCU'))
        return {'what': what, 'min_scu': lo, 'max_scu': hi if hi else None,
                'max_box_scu': None if box is None or box < 0 else box}
    if t.endswith(ORDER_ITEM[:2]):
        what = br.entity_name(o.get('entityClass') or o.get('item'))
    elif t.endswith(ORDER_ITEM[2:]):
        n = len([x for x in o.get('options') or [] if x]) if t.endswith('_Or') else None
        what = 'one of %d items' % n if n else 'one of several items'
    else:
        return {'what': None}
    return {'what': what, 'min_count': _count(o.get('minAmount')), 'max_count': _count(o.get('maxAmount'))}


def brief_row(br, row, src):
    """One contract's brief from the records its contracts.json entry was built from (`src`: the handler h,
    the contract entry c, the broker entry be or None, the template's name)."""
    h, c, be, tname = src['h'], src['c'], src['be'], src['template']
    legacy = be is not None
    hp = h.get('contractParams') or {}
    po = c.get('paramOverrides') or {}
    tpl = br.template(src['template_record']) if not legacy and src.get('template_record') else None
    layers = (be.get('properties') if legacy else (tpl or {}).get('contractProperties'),
              hp.get('propertyOverrides'), po.get('propertyOverrides'))
    props = _props(*layers)
    pv = lambda n: _pvalue(_prop(props, n))            # noqa: E731
    out = {'legacy': True} if legacy else {}
    info = {'case_variants': _case_variants(*layers), 'off_ladder': 0, 'props': props}
    # the side of the law: the handler's, else the template flag; both present and disagreeing: null
    fr = h.get('factionReputation') or ''
    side = True if '_Lawful_' in fr else (False if '_Unlawful_' in fr else None)
    flag_ = pv('IsMissionLawful_BP')
    if legacy:
        lawful, disagree = be.get('lawfulMission'), False
    elif side is not None and flag_ is not None and side != flag_:
        lawful, disagree = None, True
    else:
        lawful, disagree = (side if side is not None else flag_), False
    # the rank ladder and band: each standing a step on the contract's own ladder only (ruling U30); a standing
    # not on it gives null for that end and is counted
    ladder = rank = None
    if legacy:
        for ex in ((be.get('reputationRequirements') or {}).get('expression') or []):
            if not ex or not ex.get('standing'):
                continue
            ladder = ex.get('reputationScope')
            step = br.rank_step(ladder, ex['standing'])
            info['off_ladder'] += step is None
            top = len(br.ladders[ladder]['ranks']) - 1 if ladder in br.ladders else None
            cmp_ = ex.get('comparison') or ''
            rank = [step, step] if cmp_ == 'EqualTo' else ([step, top] if cmp_ == 'GreaterThanOrEqualTo'
                                                           else ([0, step] if cmp_ == 'LessThanOrEqualTo' else None))
            if rank is not None and rank[0] is None and rank[1] is None:
                rank = None
            break
    else:
        ladder = h.get('reputationScope')
        ends = []
        for rec in (c.get('minStanding'), c.get('maxStanding')):
            step = br.rank_step(ladder, rec) if rec else None
            info['off_ladder'] += bool(rec) and step is None
            ends.append(step)
        if ends[0] is not None or ends[1] is not None:
            rank = ends
    # prerequisites: CrimeStat band, localities
    prereq = [p for p in ((h.get('defaultAvailability') or {}).get('prerequisites') or []) + (c.get('additionalPrerequisites') or []) if p]
    crimestat, places = None, []
    if legacy:
        wl = (be.get('reputationPrerequisites') or {}).get('wantedLevel')
        if wl:
            crimestat = [_whole(wl.get('minValue')), _whole(wl.get('maxValue'))]
        for rec in (be.get('localityAvailable'), be.get('locationMissionAvailable')):
            if rec:
                places.append(rec)
                break
    else:
        for p in prereq:
            if p['_type'] == 'ContractPrerequisite_CrimeStat' and crimestat is None:
                crimestat = [_whole(p.get('minCrimeStat')), _whole(p.get('maxCrimeStat'))]
            elif p['_type'] == 'ContractPrerequisite_Locality' and p.get('localityAvailable'):
                places.append(p['localityAvailable'])
    worded = [w for w in (br.locality(p) for p in places) if w]
    offered = sorted(set(w[1] for w in worded))
    systems = set(s for w in worded for s in w[0])
    sys_key = pv('System')
    system = _text(br.game, sys_key) if sys_key else None
    if system and system.endswith(' System'):
        system = system[:-len(' System')]
    if not system:
        system = next(iter(systems)) if len(systems) == 1 else None
    out.update({'ladder': br.ladders[ladder]['key'] if ladder in br.ladders else None, 'rank': rank,
                'crimestat': crimestat, 'system': system, 'offered': offered or None, 'lawful': lawful})
    # the four scales, the tier word, the time figures, buy-in
    cr = c.get('contractResults') or {}
    diff = cr.get('difficulty') or {}
    for key, field, _enum in BRIEF_SCALES:
        m = STEP_RE.search(diff.get(field) or '') if not legacy else None
        out[key] = int(m.group(1)) if m else None
    out['tier'] = None if legacy else tier_of(c.get('debugName'))
    ttc = _whole(cr.get('timeToComplete'))
    out['expected'] = ttc if not legacy and ttc and ttc > 0 else None
    dl = be.get('missionDeadline') if legacy else \
        (((tpl or {}).get('contractClass') or {}).get('autoFinishSettings') or {}).get('contractDeadline')
    out['deadline'] = _whole(dl.get('missionCompletionTime')) if dl and dl.get('missionAutoEnd') else None
    buy = be.get('missionBuyInAmount') if legacy else cr.get('contractBuyInAmount')
    out['buy_in'] = buy if buy else None
    # results: reputation, pay, blueprints, items, each read where it pays on Completed (a blueprint pool: on
    # Completed or InProgress); the others are left out and counted (ruling U26)
    if legacy:
        lists = be.get('missionResultReputationRewards') or []
        amounts = (lists[0] or {}).get('reputationAmounts') or [] if lists else []
        out['rep'] = br.rep_amount(amounts[0].get('reward')) if amounts and amounts[0] else None
        reward = (be.get('missionReward') or {}).get('reward')
        out['pay'], out['pay_kind'] = (reward, 'fixed') if reward else (None, None)
        out['blueprints'], out['items'] = None, None
    else:
        # reputation: the amounts paid to the handler's own faction and ladder, added (ruling U28)
        reps, info['rep_other_outcome'] = br.paid(c, 'ContractResult_LegacyReputation')
        own, amounts = (fr or None, ladder), []
        info['rep_other_ladder'] = 0
        for r, _on in reps:
            ra = r.get('contractResultReputationAmounts') or {}
            if ladder and (ra.get('factionReputation'), ra.get('reputationScope')) == own:
                amounts.append(br.rep_amount(ra.get('reward')))
            else:
                info['rep_other_ladder'] += 1
        amounts = [a for a in amounts if a is not None]
        out['rep'] = sum(amounts) if amounts else None
        info['rep_added'] = len(amounts) > 1
        fixed, left_f = br.paid(c, 'ContractResult_Reward')
        calc, left_c = br.paid(c, 'ContractResult_CalculatedReward')
        fixed = [r for r, _on in fixed if (r.get('contractReward') or {}).get('reward') is not None]
        if fixed:
            out['pay'], out['pay_kind'] = fixed[0]['contractReward']['reward'], 'fixed'
        elif calc:
            out['pay'], out['pay_kind'] = None, 'calculated'
        else:
            out['pay'], out['pay_kind'] = None, None
        info['pay_no_outcome'] = out['pay_kind'] is None and bool(left_f or left_c)
        pools, info['bp_left'] = br.paid(c, 'BlueprintRewards', pool=True)
        pools = [(r, on) for r, on in pools if r.get('blueprintPool')]
        out['blueprints'] = [{'pool': short_record(r['blueprintPool']), 'size': br.pool(r['blueprintPool']),
                              'chance': _whole(r.get('chance'))} for r, _on in pools] or None
        info['bp_outcomes'] = [on for _r, on in pools]
        info['bp_chances'] = [r.get('chance') for r, _on in pools]
        items, info['items_left'] = br.paid(c, 'ContractResult_Item')
        out['items'] = len(items)
        info['rep_calculated'] = len(_results(c, 'ContractResult_CalculatedReputation'))   # no amount in the record
    # the template's flags; an object none of whose parts the record gives is null (ruling U35)
    pct = pv('PercentageRemainingToMark_BP')
    out['marks'] = _object({'from_start': pv('MarkTargets_BP'), 'at_percent_left': pct})
    allies, civs = pv('BP_DontHarmAllies'), pv('BP_DontHarmCivs')
    out['do_not_harm'] = _object({'allies': None if allies is None else bool(allies),
                                  'civilians': None if civs is None else bool(civs)})
    waves, escape = pv('NumberOfWaves_BP'), pv('TimeBeforeTargetEscape_BP')
    out['waves'] = waves if waves and waves > 0 else None
    out['escape'] = escape if escape and escape > 0 else None
    ppr = (be if legacy else (tpl or {})).get('partialRewardPayout') or {}
    pp = [[_whole(t.get('minPercentage')), _whole(t.get('maxPercentage')), _whole(t.get('currencyRewardMultiplier'))]
          for t in ppr.get('percentageThresholds') or [] if t and t.get('currencyRewardMultiplier')]
    out['partial_pay'] = pp or None
    # the haul
    orders = []
    if legacy:
        toks = be.get('objectiveTokens') or []
        oh = ((toks[0] or {}).get('objectiveHandler') or {}) if toks else {}
        orders = [o for o in oh.get('haulingOrders') or [] if o]
    else:
        for name, p in props.items():
            v = p.get('value') or {}
            if v.get('_type') == 'MissionPropertyValue_HaulingOrders':
                orders += [o for o in v.get('haulingOrderContent') or [] if o]
    route_key = pv('CargoRouteToken')
    route = _last_part(route_key)
    if not route and (row.get('type') or '').startswith('Hauling_'):
        route = row['type'][len('Hauling_'):]
    box = _scu(pv('MissionMaxSCUSize'))
    if orders or route_key:
        drops, pickups = _stops(props, legacy)
        out['haul'] = {'route': route, 'grade': _last_part(pv('CargoGradeToken')),
                       'max_box_scu': box, 'drops': drops or None, 'pickups': pickups or None,
                       'orders': [_order(br, o) for o in orders[:BRIEF_ORDERS_KEPT]],
                       'orders_more': max(0, len(orders) - BRIEF_ORDERS_KEPT)}
    else:
        out['haul'] = None                     # a box size alone is no haul (ruling U31): counted in max_box_no_haul
    # the encounter (stage FW2c): the object here, its key in the table's `encounters` once build_briefs keeps it
    # (ruling U36); every spawn-description property in the layers' order, read through _props (ruling U33)
    vals = [p.get('value') or {} for p in props.values()]
    out['encounter'] = br.enc.encounter([v for v in vals if v.get('_type') == SPAWN_SHIP],
                                        [v for v in vals if v.get('_type') == SPAWN_NPC], info) if br.enc else None
    # the sites (stage FW2b): for a contract that spawns people and no ships, the sites its search picks
    spawns = set((p.get('value') or {}).get('_type') for p in props.values()
                 if (p.get('value') or {}).get('spawnDescriptions'))
    info['foot'] = SPAWN_NPC in spawns and SPAWN_SHIP not in spawns
    out['sites'], info['site_notes'] = br.sites.contract_sites(props) if info['foot'] and br.sites else (None, {})
    info.update({'disagree': disagree, 'orders': len(orders), 'flag': flag_ is not None, 'system_prop': bool(sys_key),
                 'max_box_no_haul': not legacy and box is not None and out['haul'] is None,
                 'orders_unknown': sum(1 for o in orders if not (o.get('_type') or '').endswith(ORDER_RESOURCE + ORDER_ITEM))})
    return out, info


ROW_ONLY = ('ladder', 'offered', 'lawful')     # read per contract, kept on the family (`offered` in a list of its own too)


def brief_counts(entries):
    """The counts briefs.hand.json `expect` pins, over every released top-level entry (`entries`: each a
    pair of its brief and the reading's notes)."""
    n = defaultdict(int)
    tiers, shapes = defaultdict(int), defaultdict(int)
    more = defaultdict(lambda: defaultdict(int))
    pool_names = set()
    for b, info in entries:
        leg = bool(b.get('legacy'))
        shapes[b['shape']] += 1
        tiers[b['tier'] or 'none'] += 1
        if not leg and info['side'] is not None:
            n['lawful' if info['side'] else 'unlawful'] += 1
        n['lawful_disagree'] += info['disagree']
        if b['rank'] is not None:
            n['rank_legacy' if leg else 'rank'] += 1
        if b['crimestat'] is not None:
            n['crimestat_legacy' if leg else 'crimestat'] += 1
        n['scales'] += b['skill'] is not None
        n['expected'] += b['expected'] is not None
        n['deadline'] += b['deadline'] is not None
        if b['pay_kind']:
            n['pay_' + b['pay_kind']] += 1
        n['blueprints'] += b['blueprints'] is not None
        marks, dnh = b['marks'] or {}, b['do_not_harm'] or {}
        n['marks_from_start'] += marks.get('from_start') is not None
        n['marks_at_percent_left'] += marks.get('at_percent_left') is not None
        n['do_not_harm_allies'] += dnh.get('allies') is not None
        n['do_not_harm_civilians'] += dnh.get('civilians') is not None
        # the results by outcome (U26), the pools (U27), the reputation on the contract's own ladder (U28)
        n['pay_no_outcome'] += info.get('pay_no_outcome', False)
        for p, on, ch in zip(b['blueprints'] or [], info.get('bp_outcomes') or [], info.get('bp_chances') or []):
            n['blueprint_pools'] += 1
            pool_names.add(p['pool'])
            more['blueprint_outcome'][on] += 1
            more['blueprint_chance'][str(float(ch)) if ch is not None else 'none'] += 1
        if b['blueprints']:
            more['blueprint_pools_per_contract'][str(len(b['blueprints']))] += 1
        n['blueprint_other_outcome'] += info.get('bp_left', 0)
        if b['rep'] is not None:
            n['rep_legacy' if leg else 'rep'] += 1
        n['rep_added'] += info.get('rep_added', False)
        n['rep_other_ladder'] += info.get('rep_other_ladder', 0)
        n['rep_other_outcome'] += info.get('rep_other_outcome', 0)
        n['rep_other_calculated'] += info.get('rep_calculated', 0)
        n['item_results'] += b['items'] or 0
        n['item_contracts'] += bool(b['items'])
        n['item_other_outcome'] += info.get('items_left', 0)
        if b['ladder'] is not None:
            n['ladder_legacy' if leg else 'ladder'] += 1
        n['rank_off_ladder'] += info['off_ladder']
        n['orders_unknown'] += info['orders_unknown']
        n['max_box_no_haul'] += info['max_box_no_haul']
        n['props_case_variants'] += info['case_variants']
        if info.get('foot'):                   # the site search (stage FW2b): over the same entries
            n['site_contracts'] += 1
            notes = info.get('site_notes') or {}
            n['site_slots_no_search'] += notes.get('no_search', False)
            n['site_search_partial'] += notes.get('partial', False)
            n['site_no_mission_location'] += notes.get('no_mission_location', False)
            if b['sites'] is None:
                n['no_site_list'] += 1
            else:
                more['site_lists'][site_list_bucket(len(b['sites']))] += 1
        enc = b['encounter'] or {}             # the encounter (stage FW2c): the object, before it is keyed
        if enc.get('groups'):
            n['encounter_ships'] += 1
            n['encounter_groups'] += len(enc['groups'])
            n['encounter_groups_more'] += enc['groups_more'] > 0
            cl = info.get('classes') or []     # every kept group's entry, `classes` kept or not
            n['encounter_no_classes'] += 'classes' not in enc
            n['encounter_groups_null_classes'] += sum(1 for c in cl if c is None)
            n['encounter_groups_unresolved'] += info.get('unresolved', 0)   # of those, with an option not resolved
            n['encounter_class_off_scale'] += sum(1 for g in enc['groups'] for w in g['class'] or []
                                                  if w not in ENCOUNTER_CLASS_SCALE)
        if enc.get('people'):
            n['encounter_people'] += 1
            n['encounter_both'] += bool(enc.get('groups'))
            n['encounter_people_no_most'] += enc['people']['most'] is None          # ruling U52
            n['encounter_people_no_at_once'] += enc['people']['at_once'] is None
        n['orders'] += info['orders']
        n['order_contracts'] += info['orders'] > 0
        # the brief's other reads, each from the row as written, so a field lost on the way shows
        lg = 'legacy ' if leg else ''
        n['system_prop'] += info['system_prop']
        n['system'] += b['system'] is not None
        n['offered_legacy' if leg else 'offered'] += b['offered'] is not None
        n['buy_in'] += b['buy_in'] is not None
        n['items'] += b['items'] is not None
        n['do_not_harm_allies_true'] += dnh.get('allies') is True
        n['do_not_harm_civilians_true'] += dnh.get('civilians') is True
        if b['deadline'] is not None:
            more['deadlines'][lg + str(b['deadline'])] += 1
        if leg and b['rank'] is not None:
            more['rank_legacy_bands']['%s-%s' % tuple(b['rank'])] += 1
        if b['partial_pay']:
            more['partial_pay'][lg + '%d ranges' % len(b['partial_pay'])] += 1
        hl = b['haul']
        if hl:
            for k in ('route', 'grade', 'max_box_scu', 'drops'):
                if hl[k] is not None:
                    more['haul_' + k][lg + 'valued'] += 1
            if hl['drops'] is not None:
                more['haul_drops'][lg + '%d drops' % hl['drops']] += 1
            n['orders_named'] += sum(1 for o in hl['orders'] if o['what'] is not None)
    n['blueprint_pool_names'] = len(pool_names)
    out = dict(sorted(n.items()))
    out['tiers'] = dict(sorted(tiers.items()))
    out['shapes'] = dict(sorted(shapes.items()))
    for k in sorted(more):
        out[k] = dict(sorted(more[k].items()))
    return out


def check_brief_counts(counts, expect, build, top_level):
    """(failures, notes): every count of `expect.counts` that differs from `counts`, and the share of
    top-level contracts no shape fits. On the build `expect` is for, a difference is a failure; on another
    build it is a note for the after-patch routine. More than BRIEF_OTHER_SHARE in `other` fails on any build."""
    diffs = []
    for k, want in sorted(((expect or {}).get('counts') or {}).items()):
        got = counts.get(k)
        if isinstance(want, dict):
            got = got or {}
            for kk in sorted(set(want) | set(got)):
                if want.get(kk, 0) != got.get(kk, 0):
                    diffs.append('%s.%s: expected %s, built %s' % (k, kk, want.get(kk, 0), got.get(kk, 0)))
        elif got != want:
            diffs.append('%s: expected %s, built %s' % (k, want, got))
    same = (expect or {}).get('build') == build
    failures, notes = (diffs, []) if same else ([], diffs)
    other = (counts.get('shapes') or {}).get('other', 0)
    if top_level and other > BRIEF_OTHER_SHARE * top_level:
        failures.append('shapes.other: %d of %d top-level contracts fit no shape (more than %d %%): add rows to '
                        'briefs.hand.json shapes' % (other, top_level, round(BRIEF_OTHER_SHARE * 100)))
    return failures, notes


def site_counts(reader, sites):
    """The counts of the sites table and the factions that briefs.hand.json `expect` pins."""
    out = reader.counts()
    nh = defaultdict(int)
    for k, s in sites.items():
        tagged = any(tag_has(s['types'], t) for t in reader.interior)
        own = s['own']
        cell = 'sites_no_own' if own is None else ('sites_interior_own' if tagged else 'sites_own_no_interior')
        out[cell] = out.get(cell, 0) + 1
        nh['no own' if own is None else str(own['not_hostile']).lower().replace('none', 'null')] += 1
    out.update({'sites': len(sites), 'sites_indoors': sum(1 for s in sites.values() if s['where'] == 'indoors'),
                'sites_mixed': sum(1 for s in sites.values() if s['where'] == 'mixed'),
                'sites_open': sum(1 for s in sites.values() if s['where'] == 'open'),
                'sites_hand': sum(1 for s in sites.values() if s['where_src'] == 'hand'),
                'site_not_hostile': dict(sorted(nh.items())),
                'sites_by_interior_tag': {t: sum(1 for s in sites.values() if tag_has(s['types'], t))
                                          for t in reader.interior}})
    return out


def family_site(members, sites):
    """A family's `site`, None when none of its `members` (rows, sub rows included) is
    on foot (`_foot`: spawns people and no ships): over the different sites its on-foot rows' lists name, how many
    read each of the three words of `where` ("indoors", "mixed", "open"; a site with a null `where` is counted in
    `sites` only) and how many have own people not hostile by default; `no_list` counts every row of the family
    with a null list."""
    foot = [m for m in members if m['_foot']]
    if not foot:
        return None
    keys = sorted(set(k for m in foot for k in m['sites'] or []))
    return {'sites': len(keys), 'indoors': sum(1 for k in keys if sites[k]['where'] == 'indoors'),
            'mixed': sum(1 for k in keys if sites[k]['where'] == 'mixed'),
            'open': sum(1 for k in keys if sites[k]['where'] == 'open'),
            'own_not_hostile': sum(1 for k in keys if (sites[k]['own'] or {}).get('not_hostile') is True),
            'no_list': sum(1 for m in members if m['sites'] is None)}   # every row of the family


def build_briefs(game, hand, contracts, sources, resources, locations, ship_codes=()):
    """briefs.json without its `_meta`: per contract of contracts.json (same keys) what the records say about
    it, per family the same summed up, and the shared lists (scales, tiers, shapes, ladders), the sites and the
    encounters. Returns (doc, counts, localities left out, where each contract is offered). `sources` is what build_contracts filled; `ship_codes`
    the classes of ships.json, the ones an encounter's `classes` may name."""
    br = BriefReader(game, hand, resources, locations)
    br.sites = SiteReader(game, hand)
    br.enc = EncounterReader(game, br.sites.paths, ship_codes)
    boards = BoardReader(game, br, hand)
    shapes = hand.get('shapes') or []

    def one(src):
        b, info = brief_row(br, src['row'], src)
        legacy = src['be'] is not None
        b['shape'] = shape_of(src['title_key'] if legacy else src['template'], legacy, shapes)
        fr = src['h'].get('factionReputation') or ''
        info['side'] = True if '_Lawful_' in fr else (False if '_Unlawful_' in fr else None)
        b['_foot'] = info['foot']              # dropped below: a family's `site` reads it
        boards.mark(b, src, info.pop('props'))
        return b, info

    entries = [one(src) for src in sources.get('entries') or []]
    counts = brief_counts(entries)
    rows, fams, encounters = {}, {}, {}
    for name, e in contracts.items():
        if e.get('sub_of'):
            continue
        b, _info = one(sources['rows'][name])
        b['encounter'] = keep_encounter(encounters, b['encounter'])   # a key of `encounters` (ruling U36)
        key = family_key(e.get('giver'), b['shape'], e.get('setting'), b['lawful'])
        f = fams.setdefault(key, {'giver': e.get('giver'), 'shape': b['shape'], 'kind': e.get('kind'),
                                  'view': e.get('view'), 'setting': e.get('setting'), 'lawful': b['lawful'],
                                  'members': []})
        f['members'].append(b)
        b['family'] = key
        boards.count(b)
        rows[name] = b
    for name, e in contracts.items():
        if e.get('sub_of'):
            b = dict(rows[e['sub_of']])
            b['sub_of'] = e['sub_of']
            fams[b['family']]['members'].append(b)
            rows[name] = b
    # the sites table: every site a row's list names
    sites = {k: br.sites.row(k) for k in sorted(set(k for b in rows.values() for k in b['sites'] or []))}
    families = {}
    for key in sorted(fams):
        f = fams[key]
        ms = f.pop('members')
        ladders = sorted(set(m['ladder'] for m in ms if m['ladder']))
        tiers = defaultdict(int)
        for m in ms:
            if m['tier']:
                tiers[m['tier']] += 1
        kinds = sorted(set(m['pay_kind'] for m in ms if m['pay_kind']))
        bps = [p for m in ms for p in m['blueprints'] or []]
        f.update({'ladder': ladders[0] if len(ladders) == 1 else None, 'contracts': len(ms),
                  'tiers': {t: tiers[t] for t in BRIEF_TIERS if tiers[t]},
                  'systems': sorted(set(m['system'] for m in ms if m['system'])),
                  'offered': sorted(set(w for m in ms for w in m['offered'] or []))})
        for fld in BRIEF_SPAN_FIELDS:
            f[fld] = span(m[fld] for m in ms)
        f['pay_kind'] = kinds or None              # the sorted kinds its contracts carry (ruling U29)
        # the different pools over its contracts' lists, the chance's span over every entry (ruling U27)
        f['blueprints'] = {'pools': len(set(b['pool'] for b in bps)), 'chance': span(b['chance'] for b in bps)} \
            if bps else None
        f['marks'] = _object({'from_start': flag((m['marks'] or {}).get('from_start') for m in ms),
                              'at_percent_left': span((m['marks'] or {}).get('at_percent_left') for m in ms)})
        f['do_not_harm'] = _object({k: flag((m['do_not_harm'] or {}).get(k) for m in ms) for k in ('allies', 'civilians')})
        f['escape'] = flag(m['escape'] is not None for m in ms)
        f['partial_pay'] = flag(m['partial_pay'] is not None for m in ms)
        f['has_deadline'] = flag(m['deadline'] is not None for m in ms)
        f['site'] = family_site(ms, sites)
        f['board'], f['guild'] = family_board(ms)
        families[key] = f
    # where each contract is offered, for contracts.json: not in the rows, because the dashboard's state takes a row
    # whole, and not in briefs.json, which has a ceiling for its size
    offered = {name: b['offered'] for name, b in rows.items() if b['offered']}
    for b in rows.values():
        for k in ROW_ONLY + ('_foot',):
            b.pop(k, None)
    counts.update(site_counts(br.sites, sites))
    counts.update(br.enc.counts())
    counts['encounters'] = len(encounters)
    used = set(f['ladder'] for f in families.values() if f['ladder'])
    ladders = {v['key']: {'name': v['name'], 'scope': v['scope'], 'ranks': v['ranks'], 'from': v['from']}
               for v in br.ladders.values() if v['key'] in used}
    scales = {}
    for key, _field, enum in BRIEF_SCALES:
        opts = game.dc.enum(enum) or []
        scales[key] = [STEP_RE.sub('', o).replace('_', ' ') for o in opts]
    doc = {'scales': scales, 'tiers': list(BRIEF_TIERS),
           'shapes': {s['id']: s['word'] for s in shapes}, 'ladders': sort_map(ladders),
           'families': families, 'contracts': rows, 'sites': sites,
           'encounters': dict(sorted(encounters.items()))}
    doc['boards'], doc['guilds'] = boards.doc(rows)
    if boards.no_company:
        print('  briefs: career contracts of a company no board lists: %s' % ', '.join(sorted(boards.no_company)))
    doc['shapes'].setdefault('other', 'Other')
    return doc, counts, sorted(br.left_out), offered


# =========================================================================== shops
SHOP_SOC_RE = re.compile(rb'\x00(SCShop_[A-Za-z0-9_\-]+)\x00')
SHOP_XML_RE = re.compile(rb'label="(SCShop_[A-Za-z0-9_\-]+)"')
SHOP_INV_RE = re.compile(rb'\x00(COMMODITY|ITEM|INVALID)\x00')
SHOP_JSON_RE = re.compile(rb'ShopInventories[/\\]([A-Za-z0-9_.\-]+)\.json\x00', re.I)
SHOP_SUFFIX_RE = re.compile(r'-\d+$')


def container_places(ents, place_of_ent):
    """{container (.socpak path, lower case): set of place ids} for every container the hierarchy
    reaches. walk_hierarchy reads a container once, under its first user, so a container's places are
    collected from every Child that names it: the nearest place inside that Child's own container, or
    else that container's places, and so on up."""
    by_pak = defaultdict(list)
    for i, e in enumerate(ents):
        if e['pak']:
            by_pak[e['pak']].append(i)

    def local_place(i):
        cont = ents[i]['cont']
        p = i
        while p is not None and ents[p]['cont'] == cont:
            pl = place_of_ent(ents[p])
            if pl:
                return pl
            p = ents[p]['parent']
        return None

    memo = {}

    def places(pak, stack):
        if pak in memo:
            return memo[pak]
        if pak in stack:
            return set()
        stack.add(pak)
        out = set()
        for i in by_pak.get(pak, []):
            pl = local_place(i)
            if pl:
                out.add(pl)
            else:
                out |= places(ents[i]['cont'], stack)
        stack.discard(pak)
        memo[pak] = out
        return out

    return {pak: places(pak, set()) for pak in by_pak}


def scan_shops(game, paks):
    """{shop name: {'paks': set, 'inventory': set, 'json': set}}: every shop entity (class SCShop) named
    in the given containers. The name, its inventory type and inventory file follow each other in the
    container's entity data (.soc); a main .xml also lists exposed shop entities by label."""
    found = defaultdict(lambda: {'paks': set(), 'inventory': set(), 'json': set()})
    for key in sorted(paks):
        base, inner = game.arc.socpak_files(key)
        if not inner:
            continue
        for iname, ie in sorted(inner.items()):
            is_soc = iname.endswith('.soc')
            if not is_soc and not (iname.endswith('.xml') and not iname.endswith('_editor.xml')):
                continue
            body = game.arc.socpak_read(base, ie)
            if b'SCShop_' not in body:
                continue
            if not is_soc:
                for m in SHOP_XML_RE.finditer(body):
                    found[m.group(1).decode()]['paks'].add(key)
                continue
            ms = [m for m in SHOP_SOC_RE.finditer(body)]
            for j, m in enumerate(ms):
                nm = m.group(1).decode()
                f = found[nm]
                f['paks'].add(key)
                end = ms[j + 1].start() if j + 1 < len(ms) else len(body)
                win = body[m.end():min(end, m.end() + 700)]
                t = SHOP_INV_RE.search(win)
                if t:
                    f['inventory'].add(t.group(1).decode())
                js = SHOP_JSON_RE.search(win)
                if js:
                    f['json'].add(js.group(1).decode())
    return found


def _humanize(name):
    s = SHOP_SUFFIX_RE.sub('', name[len('SCShop_'):] if name.startswith('SCShop_') else name)
    s = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', s.replace('_', ' '))
    return re.sub(r'\s+', ' ', s).strip()


def build_shops(game, ents, locs, hand):
    """shops.json: every shop the hierarchy places, by the name a purchase or sale line prints
    (`shopName[...]`): its kind, a display name, and the place when the game puts that name at exactly
    one place. A name used at several places (a shop template shared across a chain) has `place`
    null and lists `places`; the service then takes the place from the log's last inventory location."""
    dc = game.dc

    def place_of_ent(e):
        a = locs.by_guid.get(e['smr']) if e['smr'] else None
        return locs.place_of_code.get(a['code']) if a else None

    cplaces = container_places(ents, place_of_ent)
    paks = set(cplaces) | set(r.lower() for r in SYSTEM_ROOTS)
    found = scan_shops(game, paks)
    franchises = {}
    for r in dc.records:
        if r['struct'] == 'ShopFranchise':
            nm = (dc.record(r, 1) or {}).get('localizedName') or ''
            tok = short_record(r['name'])
            if tok.lower().startswith('sf_') and valid_name(game.label(nm)):
                franchises[tok[3:].lower()] = game.label(nm)
    kinds, labels = hand.get('kinds') or [], hand.get('labels') or []
    out = {}
    for name, f in sorted(found.items()):
        places = set()
        for pak in f['paks']:
            places |= cplaces.get(pak, set())
        inv = sorted(f['inventory'] - {'INVALID'})
        kind = None
        for k in kinds:
            if 'pattern' in k and not re.search(k['pattern'], name):
                continue
            if 'inventory' in k and k['inventory'] not in inv:
                continue
            kind = k['kind']
            break
        label = next((lb['name'] for lb in labels if re.search(lb['pattern'], name)), None)
        if label is None:
            toks = [t.lower() for t in re.split(r'[_\-]', name)]
            label = next((franchises[t] for t in toks if t in franchises), None) or _humanize(name)
        e = {'name': label, 'kind': kind or 'other', 'place': next(iter(places)) if len(places) == 1 else None,
             'places': sorted(places), 'inventory': inv[0] if len(inv) == 1 else (inv or None)}
        if f['json']:
            e['inventory_file'] = sorted(f['json'])[0]
        if len(places) > 1:
            e['note'] = 'Used at %d places; the log\'s last inventory location says which.' % len(places)
        elif not places:
            e['note'] = 'Not placed anywhere this build\'s object containers reach.'
        e['src'] = 'game'
        out[name] = e
    shop_details(out, hand)
    for k, v in (hand.get('shops') or {}).items():
        out.setdefault(k, {}).update(v)
    return sort_map(out)


def shop_details(out, hand):
    """What the shop records lack, added to `out` in place (T1072).

    1. A container names some shops twice: the entity, which has an inventory type, as `<name>-001`, and
       the label its main .xml exposes, `<name>`, without one. The label takes the numbered entity's
       inventory and kind when all the numbered ones agree.
    2. A label rule of shops.hand.json may also say `sells` (what kind of goods, from UEX's reports),
       `where` ({place id: the part of the place}, from the container the shop's own container is in),
       `uex` (the name UEX gives the terminal, before " - <place>") and `name_src` ("ref" when the name
       is not in the game's text)."""
    numbered = defaultdict(list)
    for name, e in out.items():
        base = SHOP_SUFFIX_RE.sub('', name)
        if base != name:
            numbered[base].append(e)
    for name, e in out.items():
        if e['inventory'] is None and e['kind'] == 'other':
            same = {(s['inventory'], s['kind']) for s in numbered.get(name, []) if isinstance(s['inventory'], str)}
            if len(same) == 1:
                e['inventory'], e['kind'] = same.pop()
        rule = next((lb for lb in hand.get('labels') or [] if re.search(lb['pattern'], name)), {})
        for field in ('sells', 'uex', 'name_src'):
            if rule.get(field):
                e[field] = rule[field]
        where = {p: w for p, w in (rule.get('where') or {}).items() if p in e['places']}
        if where:
            e['where'] = where


STARCH_RE = re.compile(r'^data\\objectcontainers\\pu\\(starchitect|loc\\mod\\outpost\\ht_a)\\.*\.socpak$')


def starchitect_shops(game):
    """(containers read, shop names found): the ground tiles a Genesis planet is built from (Nyx I, 5.0)
    and their interiors. The hierarchy walk does not reach them, so a patch that puts a shop on such a
    planet would otherwise pass unseen."""
    paks = sorted(k for k in game.arc.idx if STARCH_RE.match(k))
    return len(paks), sorted(scan_shops(game, paks))


def build_services(game, locs, shops, hand):
    """shops.json's `services`: per place, the services its star-map record lists (StarMapObject
    amenities), the shops placed there, and the hand-written notes of shops.hand.json."""
    dc = game.dc
    words = {r['name']: (dc.record(r, 0) or {}).get('name') for r in dc.records
             if r['struct'] == 'StarMapAmenityTypeEntry'}
    at = defaultdict(list)
    for name, s in shops.items():
        for p in s.get('places') or []:
            at[p].append(name)
    out = {}

    def entry(pid, code):
        p = locs.places[code]
        return out.setdefault(pid, {'name': p['name'], 'short': p['short'], 'system': p['system'], 'amenities': [],
                                    'shops': sorted(at.get(pid, [])), 'src': 'game'})

    code_of = {}
    for code, p in sorted(locs.places.items()):
        code_of.setdefault(p['place'], code)
    for r in dc.records:
        if r['struct'] != 'StarMapObject':
            continue
        code = short_record(r['name'])
        pid = locs.place_of_code.get(code)
        if not pid:
            continue
        names = [words.get(a) for a in (dc.record(r, 1) or {}).get('amenities') or []]
        names = [n for n in names if n]
        if names:
            e = entry(pid, code)
            e['amenities'] = sorted(set(e['amenities']) | set(names))
    for pid in at:
        if pid in code_of:
            entry(pid, code_of[pid])
    for pid, v in (hand.get('services') or {}).items():
        if pid in code_of:
            entry(pid, code_of[pid]).update(v)
    for e in out.values():
        for field, word in (('hangar', 'Hangar '), ('pad', 'Landing Pad ')):
            sizes = [a[len(word):] for a in e['amenities'] if a.startswith(word)]
            if sizes:
                e[field] = max(sizes, key=lambda s: SIZE_ORDER.get(s, -1))
    return sort_map(out)


SIZE_ORDER = {'XS': 0, 'S': 1, 'M': 2, 'L': 3, 'XL': 4}


def refinery_places(game, locs):
    """{place id: entry} for every place whose star-map record lists the Refinery amenity."""
    dc = game.dc
    ref = next((r['name'] for r in dc.records if r['struct'] == 'StarMapAmenityTypeEntry'
                and (dc.record(r, 0) or {}).get('name') == 'Refinery'), None)
    out = {}
    if not ref:
        return out
    for r in dc.records:
        if r['struct'] != 'StarMapObject':
            continue
        d = dc.record(r, 1)
        if ref not in (d.get('amenities') or []):
            continue
        code = short_record(r['name'])
        pid = locs.place_of_code.get(code)
        if not pid:
            continue
        p = locs.places[code]
        out[pid] = {'name': p['name'], 'short': p['short'], 'system': p['system'], 'code': code, 'src': 'game'}
    return sort_map(out)


# =========================================================================== commodity prices (UEX; online only with --fetch)
UEX = 'https://api.uexcorp.space/2.0/'
UEX_FILES = {'prices': 'commodities_prices_all.json', 'terminals': 'terminals.json'}
USER_AGENT = 'reference-builder'                 # a generic client name: nothing about the user
DATA_REF = HERE.parent / 'data' / 'reference'    # git-ignored: prices.json lives here (see PRICES_WHY)
# Where a normal run looks for UEX's two files, in order: what --fetch saves, then the handoff copy
# fetched by the first build session on 2026-11-27.
UEX_DIRS = (DATA_REF / 'uex', HERE.parent / 'data' / 'handoff' / 'downloads')
PRICES_WHY = ("UEX's API page says \"You're welcome to use the UEX API in any project, open source or closed, "
              "free or paid.\" It does not say the data may be republished, and its terms limit the website to "
              "personal, non-commercial use, so the snapshot stays out of the public repo: prices.json is written "
              "to dashboard/data/reference/ (git-ignored). A missing file means no prices.")
UEX_TERMINAL_KINDS = {'commodity': 'commodity terminal', 'commodity_raw': 'commodity terminal',
                      'refinery': 'refinery'}


def _get_json(url):
    import urllib.request                        # imported here: a normal run never loads it
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode('utf-8'))


def fetch_snapshots(dest=None):
    """The step that reaches UEX, and only with --fetch: UEX's commodity prices, terminals and shop stock, saved
    into dashboard/data/reference/uex/ (git-ignored). (The other online step, fetch_pay, reaches
    SCMDB only, with --fetch-pay.)"""
    dest = Path(dest or UEX_DIRS[0])
    print('Fetching UEX prices and terminals (the step that reaches UEX) ...')
    dest.mkdir(parents=True, exist_ok=True)
    for key, fn in dict(UEX_FILES, **STOCK_FILES).items():
        doc = _get_json(UEX + fn[:-len('.json')])
        (dest / fn).write_text(json.dumps(doc, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
        print('  saved %s' % (dest / fn).name)


def load_uex(dirs=UEX_DIRS, files=None):
    """UEX's two files from the first folder that has both, or None. Untrusted data: only the fields
    used are read, and each is type-checked. `files`: other files of the snapshot to read as well
    (STOCK_FILES)."""
    files = dict(UEX_FILES, **(files or {}))
    for d in dirs:
        d = Path(d)
        if not all((d / fn).is_file() for fn in files.values()):
            continue
        out = {'dir': d}
        for key, fn in files.items():
            try:
                doc = json.loads((d / fn).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return None
            rows = doc.get('data') if isinstance(doc, dict) else None
            if not isinstance(rows, list):
                return None
            out[key] = [r for r in rows if isinstance(r, dict)]
            out['fetched_' + key] = datetime.datetime.fromtimestamp(
                (d / fn).stat().st_mtime, datetime.timezone.utc).date().isoformat()
        return out
    return None


def _day(ts):
    try:
        return datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and 0 < v < 1e9 else None


def _str(v):
    return v.strip() if isinstance(v, str) and v.strip() and len(v) < 200 else None


def uex_terminals(locs_entries, shops, rows):
    """{UEX terminal id: {terminal, type, place, where, system, shop, src}}: UEX's terminals with our place id
    and, where one shop of ours answers to it, our shop name: the shop a rule of shops.hand.json says UEX
    calls by this name, else the only shop of the terminal's kind at that place."""
    by_name = {}
    for v in locs_entries.values():
        if v.get('place'):
            for n in (v['name'], v['short']):
                by_name.setdefault(n.lower(), v['place'])
    shop_at = defaultdict(list)                  # (place, kind) -> shop names
    for sname, s in shops.items():
        for p in s.get('places') or []:
            shop_at[(p, s['kind'])].append(sname)
    shops_at = defaultdict(list)                 # place -> shop names
    shop_calls = {n: {c.lower() for c in s['uex']} for n, s in shops.items() if s.get('uex')}
    for sname, s in shops.items():
        for p in s.get('places') or []:
            shops_at[p].append(sname)
    terms = {}
    for t in rows:
        tid = t.get('id')
        if not isinstance(tid, int):
            continue
        place = None
        for n in (t.get('space_station_name'), t.get('city_name'), t.get('outpost_name'), t.get('displayname'),
                  t.get('nickname')):
            n = _str(n)
            if n and n.lower() in by_name:
                place = by_name[n.lower()]
                break
        kind = UEX_TERMINAL_KINDS.get(t.get('type'))
        cand = sorted(shop_at.get((place, kind), [])) if place and kind else []
        tname = (_str(t.get('name')) or '').lower()
        if len(cand) > 1:                        # several of that kind there: the one whose name UEX uses
            named = [c for c in cand if shops[c]['name'].split()[0].lower() in tname]
            cand = named if len(named) == 1 else cand
        called = tname.split(' - ')[0].strip()   # UEX's own name for the terminal, where a rule gives it
        ours = sorted(n for n in shops_at.get(place, []) if called in shop_calls.get(n, ())) if place else []
        if ours and len({shops[n].get('name') for n in ours}) == 1:
            # one shop under several names (`<name>` and `<name>-001`, or two carts of one seller): the
            # last that has an inventory of its own
            cand = [([n for n in ours if shops[n].get('inventory')] or ours)[-1]]
        terms[tid] = {'terminal': _str(t.get('name')), 'type': _str(t.get('type')), 'place': place,
                      'where': _str(t.get('space_station_name')) or _str(t.get('city_name'))
                      or _str(t.get('outpost_name')) or _str(t.get('displayname')),
                      'system': _str(t.get('star_system_name')),
                      'shop': cand[0] if len(cand) == 1 else None, 'src': 'ref'}
    return terms


def build_prices(locs_entries, resources, shops, snap):
    """prices.json from the UEX snapshot: per commodity (by the game's English name), every terminal's
    buy and sell price in aUEC per SCU, with the terminal's place and, where only one shop of that
    kind is at that place, our shop name. Returns (commodities, terminals, counts)."""
    terms = uex_terminals(locs_entries, shops, snap['terminals'])
    names = {}
    for rid, r in resources.items():
        names.setdefault(r['name'].lower(), (r['name'], rid))
    out, used = {}, set()
    for r in snap['prices']:
        cname, tid = _str(r.get('commodity_name')), r.get('id_terminal')
        buy, sell = _num(r.get('price_buy')), _num(r.get('price_sell'))
        if not cname or tid not in terms or (buy is None and sell is None):
            continue
        used.add(tid)
        game = names.get(cname.lower())
        key = game[0] if game else cname
        e = out.setdefault(key, {'resource': game[1] if game else None, 'rows': [], 'src': 'ref'})
        e['rows'].append({'terminal': tid, 'place': terms[tid]['place'], 'buy': buy, 'sell': sell,
                          'date': _day(r.get('date_modified'))})
    for k, e in out.items():
        e['rows'].sort(key=lambda x: (x['place'] or '~', x['terminal']))
        if e['resource'] is None:
            e['note'] = 'No game commodity has this exact English name; this is the UEX name.'
    tout = {str(t): terms[t] for t in sorted(used)}
    counts = {'commodities': len(out), 'rows': sum(len(e['rows']) for e in out.values()), 'terminals': len(tout),
              'terminals_without_place': sum(1 for t in tout.values() if not t['place']),
              'terminals_with_shop': sum(1 for t in tout.values() if t['shop']),
              'commodities_without_game_name': sum(1 for e in out.values() if e['resource'] is None)}
    return sort_map(out), tout, counts


# =========================================================================== shop stock (UEX; online only with --fetch)
STOCK_FILES = {'items': 'items_prices_all.json', 'ships': 'vehicles_purchases_prices_all.json',
               'rentals': 'vehicles_rentals_prices_all.json', 'categories': 'categories.json'}
STOCK_FIELDS = {'items': ('item_name', 'price_buy', 'price_sell'), 'ships': ('vehicle_name', 'price_buy', None),
                'rentals': ('vehicle_name', 'price_rent', None)}


def build_stock(locs_entries, shops, snap):
    """stock.json from the UEX snapshot: what every item shop, ship dealer and rental desk was reported to
    sell, by good. The game's own inventory files are encrypted, so this is the only source of a shop's
    stock. Returns (terminals, goods, counts)."""
    terms = uex_terminals(locs_entries, shops, snap['terminals'])
    cats = {c.get('id'): c for c in snap['categories']}
    goods, used = {}, set()
    for kind, (name_f, buy_f, sell_f) in STOCK_FIELDS.items():
        for r in snap[kind]:
            name, tid = _str(r.get(name_f)), r.get('id_terminal')
            buy, sell = _num(r.get(buy_f)), _num(r.get(sell_f)) if sell_f else None
            if not name or tid not in terms or (buy is None and sell is None):
                continue
            used.add(tid)
            word = {'items': 'item', 'ships': 'ship', 'rentals': 'rental'}[kind]
            g = goods.setdefault('%s:%s' % (word, name), {'name': name, 'kind': word, 'rows': []})
            c = cats.get(r.get('id_category')) if kind == 'items' else None
            if c and _str(c.get('name')):
                g.setdefault('section', _str(c.get('section')))
                g.setdefault('category', _str(c.get('name')))
            if kind == 'items' and _str(r.get('item_uuid')):
                g.setdefault('uuid', _str(r.get('item_uuid')))
            g['rows'].append([tid, buy, sell, _day(r.get('date_modified'))])
    for g in goods.values():
        g['rows'].sort(key=lambda x: (x[0], x[3] or ''))
    tout = {str(t): terms[t] for t in sorted(used)}
    return tout, sort_map(goods), {
        'goods': len(goods), 'rows': sum(len(g['rows']) for g in goods.values()), 'terminals': len(tout),
        'terminals_without_place': sum(1 for t in tout.values() if not t['place']),
        'terminals_with_shop': sum(1 for t in tout.values() if t['shop'])}


def stock_table(game, loc_entries, shops):
    """stock.json's document, or None (said on the screen) without a snapshot that has UEX's shop files."""
    snap = load_uex(files=STOCK_FILES)
    if snap is None:
        print('  stock: no UEX shop files on disk (--fetch gets them); stock.json not built')
        return None
    terms, goods, counts = build_stock(loc_entries, shops, snap)
    m = meta(game, 'stock', {
        'lookup': 'goods.<kind>:<name>.rows: one per terminal, [terminal id, buy, sell, date]: `buy` is what the shop '
                  'charges in aUEC (for a rental, a day), `sell` what it pays, null when not reported; `date` the day '
                  'UEX last updated the row. `kind`: item, ship or rental; `section` and `category` are UEX\'s. '
                  'terminals.<id>: the terminal\'s name, its place id in locations.json and, where one shop of ours '
                  'answers to it, the shop name in shops.json. Every row is crowd-reported (src ref): show its date.',
        'source': 'UEX Corp API 2.0 (api.uexcorp.space): /items_prices_all, /vehicles_purchases_prices_all, '
                  '/vehicles_rentals_prices_all, /categories and /terminals',
        'fetched': snap['fetched_items'], 'why_not_in_git': PRICES_WHY, 'counts': counts})
    m['inputs'] = inputs_hash([snap['dir'] / fn for fn in dict(UEX_FILES, **STOCK_FILES).values()])
    print('  stock: %d goods, %d rows, %d terminals (%d without a place, %d with a shop) from %s'
          % (counts['goods'], counts['rows'], counts['terminals'], counts['terminals_without_place'],
             counts['terminals_with_shop'], snap['dir']))
    return {'_meta': m, 'terminals': terms, 'goods': goods}


# =========================================================================== pay estimates (SCMDB, --fetch-pay)
# The game's records mark most contracts' pay "calculated": the server works the figure out and no game
# file holds it. SCMDB publishes an estimate per contract. `--fetch-pay` (and nothing else in this
# script) fetches it, for the installed build only, and keeps it on this PC: SCMDB's license text
# contradicts itself, so nothing of its goes into the public repo (dashboard/DECISIONS.md DP-6); the user
# widened that for this one use (DP-11): local, dated, always shown worded "est." with its source.
SCMDB = 'https://scmdb.net/data/'                # the only use of SCMDB's host in this script: fetch_pay
SCMDB_VERSIONS = 'game-versions.json'           # its list of datasets: [{"version": "<x.y.z>-<channel>.<change>", "file"}]
SCMDB_DIR = DATA_REF / 'scmdb'                   # git-ignored: game-versions.json and the dataset, as received
PAY_FILE = DATA_REF / 'pay.json'                 # git-ignored: one figure per calculated-reward contract
SCMDB_MAX = 64 * 1024 * 1024                     # a file over this is refused (4.10.3's dataset: about 13 MB)
SCMDB_FILE_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*\.json')   # a dataset's name, whole (fullmatch): a bare name
SCMDB_RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {'%s%d' % (d, i) for d in ('COM', 'LPT') for i in range(1, 10)}
SCMDB_LISTS = ('contracts', 'legacyContracts')   # the dataset's two lists of contract rows
PAY_MAX = 100000000                              # a figure above this many aUEC is taken as no figure
PAY_FLOOR = 0.95                                 # under this share of `of` joined, nothing is written: the join broke
REPLACE_TRIES, REPLACE_WAIT = 40, 0.05           # a held file's replace is retried for about two seconds


def _get_scmdb(url):
    """One file from SCMDB, as received (bytes). Only fetch_pay calls this."""
    import urllib.request                        # imported here: a normal run never loads it
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read(SCMDB_MAX + 1)
    if len(raw) > SCMDB_MAX:
        raise ValueError('%s is over %d bytes' % (url, SCMDB_MAX))
    return raw


def scmdb_dataset(versions, change):
    """The file name of the dataset whose change number is `change`, from game-versions.json's parsed
    list, or None: with none, or with more than one different file, nothing is taken (never another
    build's). A version's change number is its part after the last dot; a file name must be a bare
    name, and not one Windows keeps for a device (NUL.json, COM1.json): untrusted data."""
    files = set()
    for v in versions if isinstance(versions, list) else ():
        if not isinstance(v, dict) or not isinstance(v.get('version'), str) or not isinstance(v.get('file'), str):
            continue
        name = v['file']
        if v['version'].rsplit('.', 1)[-1] == str(change) and SCMDB_FILE_RE.fullmatch(name) \
                and name.split('.', 1)[0].upper() not in SCMDB_RESERVED:
            files.add(v['file'])
    return files.pop() if len(files) == 1 else None


def _figure(v):
    """A whole aUEC figure from 0 to PAY_MAX, or None (untrusted data: a bool, a fraction, a negative,
    a figure over PAY_MAX, a string or a missing value gives none)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, float) and math.isfinite(v) and v == int(v):
        v = int(v)
    if isinstance(v, int) and 0 <= v <= PAY_MAX:
        return v
    return None


def build_pay(dataset, briefs):
    """SCMDB's estimate for each contract of briefs.json whose `pay_kind` is "calculated", joined by the
    internal name: a row names its contract in `debugName` and, when it stands for several, in
    `debugNames` (contracts.json's keys are the same names). A contract gets a figure only when every
    row naming it gives the same whole `rewardUEC`; one that no row names, or whose rows give
    different values (a null counts as one), gets none. Nothing is matched by title or likeness.
    Returns (pay, counts)."""
    values = defaultdict(set)
    for lst in SCMDB_LISTS:
        rows = dataset.get(lst) if isinstance(dataset, dict) else None
        for r in rows if isinstance(rows, list) else ():
            if not isinstance(r, dict):
                continue
            many = r.get('debugNames') if isinstance(r.get('debugNames'), list) else []
            names = {n for n in [r.get('debugName')] + many if isinstance(n, str) and n}   # anything else: no name
            fig = _figure(r.get('rewardUEC'))
            for n in names:
                values[n].add(fig)
    calc = sorted(k for k, b in (briefs.items() if isinstance(briefs, dict) else ())
                  if isinstance(b, dict) and b.get('pay_kind') == 'calculated')
    pay = {}
    counts = {'of': len(calc), 'not_named': 0, 'rows_disagree': 0, 'no_figure': 0}
    for k in calc:
        vals = values.get(k)
        if not vals:
            counts['not_named'] += 1
        elif len(vals) > 1:
            counts['rows_disagree'] += 1
        elif None in vals:
            counts['no_figure'] += 1
        else:
            pay[k] = next(iter(vals))
    counts['joined'] = len(pay)
    return sort_map(pay), counts


def _stage(path, data):
    """Write bytes to a new temporary file beside `path` ('.<name>.<random>.part'); returns its path."""
    import os
    import tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name + '.', suffix='.part', dir=str(path.parent))
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return Path(tmp)


def _put(tmp, path):
    """Rename a staged file into place. On Windows the rename fails while another program holds the
    old file open (the dashboard's service reading it): it is retried for about two seconds
    (REPLACE_TRIES x REPLACE_WAIT), as tools/regen_cards.py's write_atomic does; then it raises."""
    import os
    import time
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == REPLACE_TRIES - 1 or path.is_dir():    # a folder in its place never goes away
                raise
            time.sleep(REPLACE_WAIT)


def write_pay_files(files):
    """Write [(path, bytes)] in order, pay.json first: every file is staged before any is renamed into
    place, so a failure while staging changes nothing; a held pay.json (the first rename) changes
    nothing either. A later rename that fails leaves pay.json new and that saved copy the earlier one.
    No staged file is left behind. Returns None, or the reason nothing (or not everything) was
    written."""
    staged, done = [], []
    try:
        for path, data in files:
            staged.append((_stage(path, data), path))
        for tmp, path in staged:
            _put(tmp, path)
            done.append(path)
        return None
    except OSError as e:
        if not done:
            return 'nothing written (%s)' % e
        return ('%s written, but %s (%s); the saved copies not written are the earlier ones'
                % (', '.join(p.name for p in done), 'the next file could not be replaced', e))
    finally:
        for tmp, _path in staged:
            try:
                tmp.unlink()
            except OSError:
                pass


def pay_text(doc):
    """pay.json's text: `_meta` indented, then one line per contract, keys sorted."""
    lines = ['{', '  "_meta": %s,' % json.dumps(doc['_meta'], ensure_ascii=False, indent=2).replace('\n', '\n  '),
             '  "pay": {']
    items = list(doc['pay'].items())
    for i, (k, v) in enumerate(items):
        lines.append('    %s: %d%s' % (json.dumps(k, ensure_ascii=False), v, ',' if i < len(items) - 1 else ''))
    lines += ['  }', '}']
    return '\n'.join(lines) + '\n'


def fetch_pay(p4k, tables=HERE, dest=DATA_REF):
    """The pay step, run only with --fetch-pay: reads no archive (ruling U23), only build_manifest.id
    next to `p4k`, and contracts.json and briefs.json in `tables`. It writes nothing and returns 1 when
    they are for another change than the installed build, when SCMDB has no dataset for the installed
    build's change, when a file cannot be read, and when under PAY_FLOOR of the calculated-reward
    contracts join (the join is then taken as broken, and the earlier pay.json stays). Otherwise it
    writes `dest`/pay.json and saves game-versions.json and the dataset as received in `dest`/scmdb/
    (write_pay_files: pay.json first, a held file retried); returns 0, or 1 with the reason when a
    file could not be replaced."""
    dest = Path(dest)
    build = Game._build_id(Path(p4k)) if p4k else {'version': 'unknown', 'change': 'unknown'}
    change = str(build['change'])
    if not re.match(r'^\d+$', change):
        print('--fetch-pay: no build change number in build_manifest.id next to %s; nothing written' % p4k)
        return 1
    docs = {}
    for name in ('contracts', 'briefs'):
        try:
            docs[name] = json.loads((Path(tables) / ('%s.json' % name)).read_text(encoding='utf-8'))
            tchange = str(docs[name]['_meta']['change'])
        except (OSError, ValueError, KeyError, TypeError):
            print('--fetch-pay: %s.json cannot be read; nothing written' % name)
            return 1
        if tchange != change:
            print('--fetch-pay: %s.json is for change %s, the installed build is %s: rebuild the tables first '
                  '(a plain run); nothing written' % (name, tchange, change))
            return 1
    print('Fetching SCMDB\'s pay estimates for change %s (the only step that reaches SCMDB) ...' % change)
    try:
        vraw = _get_scmdb(SCMDB + SCMDB_VERSIONS)
        fn = scmdb_dataset(json.loads(vraw.decode('utf-8')), change)
        if fn is None:
            print('--fetch-pay: SCMDB has no dataset for change %s (or more than one); nothing written. Another '
                  'build\'s estimates are never taken.' % change)
            return 1
        draw = _get_scmdb(SCMDB + fn)
        dataset = json.loads(draw.decode('utf-8'))
    except (OSError, ValueError, RecursionError) as e:    # URLError, HTTPError: OSErrors; nesting too deep
        print('--fetch-pay: %s; nothing written' % (e if not isinstance(e, RecursionError) else
                                                     'a file nests too deep to read'))
        return 1
    own = dataset.get('version') if isinstance(dataset, dict) else None
    if not isinstance(own, str) or own.rsplit('.', 1)[-1] != change:
        print('--fetch-pay: %s does not say it is for change %s; nothing written' % (fn, change))
        return 1
    try:
        pay, counts = build_pay(dataset, docs['briefs'].get('contracts') or {})
    except (TypeError, ValueError, RecursionError) as e:  # a shape no check above foresaw: say so, write nothing
        print('--fetch-pay: %s cannot be read (%s); nothing written' % (fn, type(e).__name__))
        return 1
    print('  %(joined)d of %(of)d calculated-reward contracts joined by internal name; without a figure: '
          '%(not_named)d named by no row, %(rows_disagree)d whose rows disagree, %(no_figure)d whose row gives '
          'none' % counts)
    if counts['joined'] < math.ceil(PAY_FLOOR * counts['of']):
        print('--fetch-pay: under %d%% of the calculated-reward contracts joined, so the join is taken as broken '
              '(SCMDB\'s files may have changed shape); nothing written, the earlier pay.json stays'
              % round(PAY_FLOOR * 100))
        return 1
    doc = {'_meta': {'source': 'SCMDB', 'fetched': TODAY, 'build': build['version'], 'change': change, 'file': fn,
                     'join': 'internal name', 'joined': counts['joined'], 'of': counts['of']},
           'pay': pay}
    why = write_pay_files([(dest / PAY_FILE.name, pay_text(doc).encode('utf-8')),
                           (dest / SCMDB_DIR.name / SCMDB_VERSIONS, vraw), (dest / SCMDB_DIR.name / fn, draw)])
    if why:
        print('--fetch-pay: %s' % why)
        return 1
    print('  wrote pay.json; saved %s/%s and %s/%s' % (SCMDB_DIR.name, SCMDB_VERSIONS, SCMDB_DIR.name, fn))
    return 0


# =========================================================================== controls (from the card tables)
CARD_FILE = ROOT / 'tools' / 'regen_cards.py'
CARD_TABLES = {'js1': ('AB6', 'MHG_L', 'MHG_R'), 'js2': ('MTQ_L', 'MTQ_R')}
VARIANT_TAGS = {'mining': 'Mine:', 'salvage': 'Salv:', 'missile': 'Msl:'}
# What controls.json is made from: these fields of a card row, of each of its variants, and of each
# of its jobs (a key's tap and hold, T221: a hand row with `press` takes its job's own words). A row
# read here has only these, so build_controls cannot use another without its name being added; and
# card_bytes hashes exactly them, so editing any other field (Where, Actions, a color, a row's own
# Screen...) needs no rebuild of the tables. test_reference.py checks that build_controls reads no
# other key.
CARD_FIELDS = ('Label', 'Primary', 'Hint', 'Unbound', 'Variants', 'Jobs')
VARIANT_FIELDS = ('Tag', 'Text')
JOB_FIELDS = ('Press', 'Screen')
# Each part of controls.json also names the actions its words describe (`actions`, plan T781 stage K2),
# read from the rig reference tools/regen_cards.py writes. Of rig.json only these fields are read, and
# rig_bytes hashes exactly them, the way card_bytes does CARD_FIELDS: a row's id, its actions' part,
# map and action, its jobs' press and actions. test_reference.py checks that build_controls and
# part_actions read no other key.
RIG_FILE = ROOT / 'dashboard' / 'web' / 'rig' / 'rig.json'
RIG_ROW_FIELDS = ('id', 'actions', 'jobs')
RIG_ACTION_FIELDS = ('part', 'map', 'action')
RIG_JOB_FIELDS = ('press', 'actions')


def card_row(row):
    """A card row cut down to CARD_FIELDS, its variants to VARIANT_FIELDS and its jobs to JOB_FIELDS
    (a field the row lacks stays absent)."""
    out = {k: row[k] for k in CARD_FIELDS if k in row}
    if isinstance(out.get('Variants'), list):
        out['Variants'] = [{k: v[k] for k in VARIANT_FIELDS if k in v} if isinstance(v, dict) else v
                           for v in out['Variants']]
    if isinstance(out.get('Jobs'), list):
        out['Jobs'] = [{k: j[k] for k in JOB_FIELDS if k in j} if isinstance(j, dict) else j
                       for j in out['Jobs']]
    return out


def read_card_tables(path=CARD_FILE):
    """The card tables of tools/regen_cards.py, read with `ast` (nothing in that file is run).
    Returns {'js1': {label: row}, 'js2': {label: row}}; a row has only the CARD_FIELDS it gives
    (Label, Primary, Hint, Unbound, Variants with Tag and Text, Jobs with Press and Screen)."""
    import ast
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    consts = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Constant):
            consts[node.targets[0].id] = node.value.value

    def ev(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.List):
            return [ev(x) for x in n.elts]
        if isinstance(n, ast.Dict):
            return {ev(k): ev(v) for k, v in zip(n.keys, n.values)}
        if isinstance(n, ast.Name) and n.id in consts:
            return consts[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'V' and len(n.args) == 3:
            tag, text, color = (ev(a) for a in n.args)
            return {'Tag': tag, 'Text': text, 'Color': color}
        raise ValueError('unexpected expression in a card table, line %d' % getattr(n, 'lineno', 0))

    raw = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if any(node.targets[0].id in t for t in CARD_TABLES.values()):
                raw[node.targets[0].id] = ev(node.value)
    out = {}
    for dev, tables in CARD_TABLES.items():
        rows = {}
        for t in tables:
            if t not in raw:
                raise ValueError('card table %s not found in %s' % (t, path))
            for row in raw[t]:
                if 'Label' in row:
                    if row['Label'] in rows:
                        raise ValueError('card label %s %s appears twice' % (dev, row['Label']))
                    rows[row['Label']] = card_row(row)
        out[dev] = rows
    return out


def card_text(row, variant, press=None):
    """The card's wording for a row in a mode, and the part of the row it is (the `part` of the rig
    row's actions it describes): for one press of a key that does two things (`press`, tap or hold, as
    controls.hand.json names it), that job's own words (its `Screen`) and 'primary', since a job is
    one of the primary actions ((None, None) when the row has no such job); else the mode's variant
    and that mode if the row has one, else Primary and 'primary'. (Until T221 a press row took the
    key's joint wording, so the strip listed the AP key twice with the same words.)"""
    if press:
        for j in row.get('Jobs') or []:
            if j.get('Press') == press:
                return j['Screen'], 'primary'
        return None, None
    tag = VARIANT_TAGS.get(variant)
    for v in row.get('Variants') or []:
        if tag and v.get('Tag') == tag:
            return v['Text'], variant
    return row['Primary'], 'primary'


def read_rig_rows(path=RIG_FILE):
    """The rig reference's rows (dashboard/web/rig/rig.json), {id: row}, each cut to RIG_ROW_FIELDS,
    its actions to RIG_ACTION_FIELDS and its jobs to RIG_JOB_FIELDS (`actions` always a list, `jobs`
    only where the row has them). Raises OSError when the file cannot be read, ValueError when it is
    not the rig reference."""
    name = Path(path).name
    doc = json.loads(Path(path).read_text(encoding='utf-8'))
    rows = doc.get('rows') if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        raise ValueError('%s has no list of rows' % name)
    out = {}
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get('id'), str):
            raise ValueError('%s: a row with no id' % name)
        if r['id'] in out:
            raise ValueError('%s: row %s appears twice' % (name, r['id']))
        if not all(isinstance(a, dict) for a in r.get('actions') or []) \
                or not all(isinstance(j, dict) for j in r.get('jobs') or []):
            raise ValueError('%s: row %s has an action or a job that is not an object' % (name, r['id']))
        cut = {k: r[k] for k in RIG_ROW_FIELDS if k in r}
        cut['actions'] = [{k: a[k] for k in RIG_ACTION_FIELDS if k in a} for a in r.get('actions') or []]
        if 'jobs' in r:
            cut['jobs'] = [{k: j[k] for k in RIG_JOB_FIELDS if k in j} for j in r.get('jobs') or []]
        out[r['id']] = cut
    return out


def rig_row_id(ref):
    """The rig row of a control as controls.hand.json names it, `<device> <card label>`: the device, a
    hyphen and the label lower case with each run of other characters as one hyphen ('js1 12' ->
    'js1-12', 'js2 Slider' -> 'js2-slider', 'js1 57-59' -> 'js1-57-59'), the rule of row_id in
    tools/regen_cards.py, which wrote the ids."""
    dev, _, label = ref.partition(' ')
    return dev + '-' + re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')


def part_actions(rig_row, part, press=None):
    """The [actionmap, action] pairs behind one part's words, in the rig row's order: for one press of
    a key that does two things (`press`), that job's actions, each with the map of its primary entry
    (None when the rig row has no such job); else the row's actions whose `part` is the one the
    wording was taken from ('primary', or the variant's mode). The game's default left live on a
    control (rig.json's `stock`, the trigger's Weapon Preset - Fire) is one of them. [] for a control
    with no action."""
    acts = rig_row['actions']
    if press:
        job = next((job for job in rig_row.get('jobs') or [] if job.get('press') == press), None)
        if job is None:
            return None
        names = set(job.get('actions') or [])
        return [[a['map'], a['action']] for a in acts if a.get('part') == 'primary' and a['action'] in names]
    return [[a['map'], a['action']] for a in acts if a.get('part') == part]


def build_controls(hand, rig_path=RIG_FILE):
    """controls.json's modes from the hand choice: each item's parts worded from the card tables, and
    (plan T781 stage K2) each part's `actions` from the rig reference at `rig_path`. Stops the run
    with the reason when a control is on neither, or the two disagree on a tap or hold job."""
    cards = read_card_tables()
    try:
        rig = read_rig_rows(rig_path)
    except (OSError, ValueError) as e:
        sys.exit('controls.json takes each control\'s actions from %s, which cannot be read (%s): '
                 'run python tools/regen_cards.py' % (rig_path, e))
    modes = {}
    problems = []
    rig_problems = []
    for mode, m in sorted((hand.get('modes') or {}).items()):
        items = []
        for it in m.get('items') or []:
            variant = it.get('variant', m.get('variant'))
            parts = []
            for ref in it['controls']:
                dev, _, label = ref.partition(' ')
                row = cards.get(dev, {}).get(label)
                if row is None:
                    problems.append('%s: %r is not on the cards' % (mode, ref))
                    continue
                text, part = card_text(row, variant, it.get('press'))
                if text is None:
                    problems.append('%s: %r has no %s job on the cards' % (mode, ref, it.get('press')))
                    continue
                rrow = rig.get(rig_row_id(ref))
                if rrow is None:
                    rig_problems.append('%s: %r has no row %r in rig.json' % (mode, ref, rig_row_id(ref)))
                    continue
                acts = part_actions(rrow, part, it.get('press'))
                if acts is None:
                    rig_problems.append('%s: %r has no %s job in rig.json' % (mode, ref, it.get('press')))
                    continue
                p = {'control': ref, 'text': text, 'primary': row['Primary']}
                if row.get('Hint'):
                    p['hint'] = row['Hint']
                if row.get('Unbound'):
                    p['unbound'] = True
                p['actions'] = acts
                parts.append(p)
            out = {'where': it['where'], 'controls': list(it['controls']),
                   'text': ' · '.join(p['text'] for p in parts), 'parts': parts}
            for k in ('press', 'status', 'note'):
                if it.get(k):
                    out[k] = it[k]
            out['src'] = 'user'
            items.append(out)
        knob = m.get('knob')
        entry = {'title': m.get('title') or mode, 'variant': m.get('variant')}
        if knob:
            dev, _, label = knob.partition(' ')
            row = cards.get(dev, {}).get(label)
            if row is None:
                problems.append('%s: knob %r is not on the cards' % (mode, knob))
            else:
                entry['knob'] = {'control': knob, 'text': row['Primary'], 'hint': row.get('Hint')}
        entry['items'] = items
        entry['src'] = 'user'
        modes[mode] = entry
    if problems:
        sys.exit('controls.hand.json names controls the cards do not have:\n  ' + '\n  '.join(problems))
    if rig_problems:
        sys.exit('controls.hand.json names controls whose actions %s does not give (run python '
                 'tools/regen_cards.py, which writes it from the same card tables):\n  ' % Path(rig_path).name
                 + '\n  '.join(rig_problems))
    return modes


# =========================================================================== mining modules (plan T544)
# mining.json: the laser mining.hand.json names as fitted (`laser`, by its record: the Golem Teach's Special's
# Pitman, DECISIONS PG-26; the file keeps a rule for each head the player can fit in `rules`, PG-25), every mining module, and for each ore the modules to fit by default (one for each of the laser's slots) and the sets to change to when a rock
# reads impossible. The figures are read from the records [game]; the formulas were
# read in StarCitizen.exe for plan T544 [game: a reading of the code, not seen in play]; the rule's constants are
# typed in mining.hand.json. The rule itself is pure (mining_rock, mining_setup, mining_rule, mining_table), so the
# tests run it without Data.p4k.
MINING_MODULE_RE = re.compile(r'^EntityClassDefinition\.Mining_Modules_(?:Active|Passive)_')   # the 29 ship modules
MINING_GADGET_RE = re.compile(r'^EntityClassDefinition\.Mining_Gadget_')
MINING_PARAMS = 'MiningGlobalParams.MiningGlobalParamsShip'
MINING_PCT = (('resistance', 'resistanceModifier'), ('instability', 'laserInstability'),
              ('window', 'optimalChargeWindowSizeModifier'), ('rate', 'optimalChargeWindowRateModifier'),
              ('overcharge', 'catastrophicChargeWindowRateModifier'), ('shatter', 'shatterdamageModifier'))
MINING_PARAM_FIELDS = (('power_capacity_per_mass', 'powerCapacityPerMass'), ('decay_per_mass', 'decayPerMass'),
                       ('window_size', 'optimalWindowSize'), ('window_factor', 'optimalWindowFactor'),
                       ('resistance_curve', 'resistanceCurveFactor'),
                       ('thinness_curve', 'optimalWindowThinnessCurveFactor'),
                       ('fill_rate', 'controlledBreakingFillRate'), ('default_mass', 'defaultMass'))
# The break pool fills 0.05 a second in the window at x1.0 (20 s), times the optimal-rate modifiers [game: read in
# StarCitizen.exe for plan T544; no record field was found to hold it, so it is a constant here, not a param].
MINING_BREAK_FILL = 0.05
MINING_LOOKUP = (
    'ores.<ore> is keyed like ores.json. An ore with a ship rock placed somewhere (`mode` "ship") gives the figures '
    'of its ship rock with the least bare reach (`rock`), at the middle of each composition part: `resistance` R, `instability`, '
    '`window_pct` (the green window as a percent of the bar, the laser alone) and `bare_reach` (the laser with no '
    'module). `setup` is the default set of the fitted laser\'s rule in mining.hand.json (one module for each of '
    'its slots), or, where `trip` is true, the rule\'s `trip` set (`rule.trip.modules`, fitted for a trip to an '
    'ore where the laser alone keeps under `rule.trip.under` of its power, plan T657, DECISIONS PG-28), or, for '
    'an ore the rule\'s `by_ore` names, that ore\'s own set (`rule.by_ore.<ore>`, the player\'s set for that ore, '
    'DECISIONS PG-38), whatever the trip rule says (`trip` is false there); `harder` '
    'the sets to change to when a rock reads '
    'impossible, in order, each listed only if it reaches further than the fitted set and every set before it, with '
    '`ratio` = its reach (fired, when `fire` names modules to fire) over the fitted set\'s: how much heavier a rock '
    'it breaks; and only if it reaches 1.05 times as far or more as the fitted set (since Dec 13, 2026) and as the '
    'rung listed before it (since Dec 19, 2026): a smaller gain is noise. `gadget` '
    'names the gadget on the ores where the laser keeps under `rule.gadget.under` of its power, '
    'as the last resort: `with` is the last rung of `harder` (fired; the fitted set when none is listed) and '
    '`ratio` its reach with the gadget on the rock over the fitted set\'s. `computed` is the first set of the fitted '
    'one and the hand file\'s rungs that reaches `target_mass`. An ore mined by hand or with a ground vehicle has '
    '`mode` "hand" or "vehicle" (its first `found` row\'s), `modes` (every class of its rocks, ores.json\'s `modes`) '
    'and `setup` null. `tools` names the player\'s tool for each rock class (`ship`, `vehicle`, `hand`: the hand '
    'file\'s `name` and `record`; the ship\'s `laser` and `laser_name` are the fitted laser\'s; the vehicle\'s laser '
    '`power` (its fracture beam), percents and `slots` (module ports a player can use) are its record\'s, and '
    '`low_power.factor` the fracture beam\'s multiplier of the vehicle\'s power-cutting module; the hand tool\'s '
    '`power` is its mining beam) and `hand_first`, which tool comes first for a hand rock on open ground [game: the '
    'records; which tool breaks which small rock is not in them: no small rock has a mass]. `flown` is what the '
    'player reported of mining a ship ore with the fitted laser: `when` and `text`, a report, not a proof of the '
    'reach scale. '
    'The figures [game: the records; the formulas read in StarCitizen.exe for plan T544, not seen in play]: R walks '
    'the parts in order, t = share^resistance_curve x the ore\'s resistance, t > 0 moves R toward 1 by t x (1 - R), '
    't < 0 takes |t| x R off, clamped 0..1; Rmod = R x the laser\'s and every module\'s resistance factor '
    '(1 + percent / 100), clamped 0..1; reach = power x (1 - Rmod) / decay_per_mass, power = the fracture beam x '
    'every module\'s multiplier; window_pct = 100 x window_size x (1 - window_factor x thinness) x the window '
    'factors; seconds in the window = 1 / (0.05 x the rate factors). An active module (`kind` "active", fired for '
    '`seconds`, `charges` times) counts only in `reach_active`. The reach is a rock mass and is UNPROVEN while '
    '`mass_proven` is false (the player met rocks that read impossible below it, plan T544 4.1): show the ratios, '
    'not the masses. Module and laser percents are the records\' values.')


MINING_HAND_KEYS = ('laser', 'default', 'harder', 'trip', 'by_ore', 'gadget', 'gadget_under', 'target_mass',
                    'mass_proven', 'tools', 'flown')   # one laser's
# The hand file itself (DECISIONS PG-25): `laser` picks the fitted head, `rules` holds each owned head's rule; plan
# T657 (PG-28) adds `tools` and `flown`, and the rule's optional `trip`; T1089 (PG-38, Dec 21, 2026) the rule's
# optional `by_ore`, a set of the player's own for an ore.
MINING_FILE_KEYS = ('laser', 'rules', 'gadget', 'gadget_under', 'target_mass', 'mass_proven', 'tools', 'flown')
MINING_RULE_KEYS = ('default', 'harder')
MINING_RULE_OPTIONAL = ('trip', 'by_ore')
MINING_RUNG_MIN = 1.05   # a rung is listed only at this ratio or more over the set before it on the ladder: the
# fitted set (T689, Dec 13, 2026) or the rung listed last (T1073, Dec 19, 2026)
# `tools` (plan T657 5.2): one entry per rock class, each with the keys it must have; `hand_first` beside them.
MINING_TOOL_KEYS = {'ship': ('name', 'record'), 'vehicle': ('name', 'record', 'laser', 'low_power'),
                    'hand': ('name', 'record', 'head')}
MINING_HAND_FIRST = ('hand', 'vehicle')
MINING_TOOL_NAME = 60          # the most characters a tool's printed name may have
MINING_FLOWN_TEXT = 160        # the most characters of a `flown` report
# The hand tool's mining beam: the fire action of the multi-tool named so in its record [game: grin_multitool_01].
MINING_HAND_ACTION = 'Mining beam and scanning'


class MiningError(ValueError):
    """The records or the rock data do not hold what the mining table needs: the build stops."""


class MiningHandError(MiningError):
    """mining.hand.json names something the records do not have, or holds a value the rule cannot use."""


def _pct(block, field):
    """One percent modifier of a MiningLaserModifiers block (or a filter block); 0 when the record leaves it null."""
    v = (block or {}).get(field)
    return r3(v.get('value')) if isinstance(v, dict) and v.get('value') is not None else 0


def mining_percents(block):
    return {key: _pct(block, field) for key, field in MINING_PCT}


def _attach_def(d):
    return (_comp(d, 'SAttachableComponentParams') or {}).get('AttachDef') or {}


def _menu_name(game, d):
    return game.label(str((_attach_def(d).get('Localization') or {}).get('Name') or ''))


def read_mining_params(game):
    d = game.dc.record(MINING_PARAMS, 1)
    if d is None:
        raise MiningError('the record %s is missing' % MINING_PARAMS)
    out = {'record': MINING_PARAMS}
    for key, field in MINING_PARAM_FIELDS:
        if not isinstance(d.get(field), (int, float)):
            raise MiningError('%s has no number %s' % (MINING_PARAMS, field))
        out[key] = r3(d[field])
    return out


def read_mining_laser(game, short, extraction=True):
    """The laser's eleven figures: its record, menu name, the fracture and extraction beams' damage, the throttle's
    minimum, its module slots, and its own modifiers (percents) and inert filter. With `extraction` False (a vehicle's
    laser, plan T657: the ATLS GEO's Lawson gathers with its second fire action, a gathering beam with no damage) the
    second fire action need not be an extraction beam, and `extraction` is null when it is not."""
    d = game.dc.record('EntityClassDefinition.%s' % short, 8) if isinstance(short, str) else None
    lp = _comp(d, 'SEntityComponentMiningLaserParams')
    if lp is None:
        raise MiningHandError('laser %r is no mining laser record (EntityClassDefinition.%s)' % (short, short))
    fas = [fa for fa in (_comp(d, 'SCItemWeaponComponentParams') or {}).get('fireActions') or [] if fa]
    has_extraction = len(fas) >= 2 and fas[1].get('hitType') == 'Extraction'
    if extraction and not has_extraction:
        raise MiningError('%s: the second fire action is not the extraction beam; the reader expects the '
                          'fracture beam first and the extraction beam second' % short)
    if not fas:
        raise MiningError('%s: the laser has no fire action' % short)
    beams = [((fa.get('damagePerSecond') or {}).get('DamageEnergy') or 0) for fa in fas[:2]] + [0]
    if not beams[0] > 0:
        raise MiningError('%s: the fracture beam has no energy damage' % short)
    ports = (_comp(d, 'SItemPortContainerComponentParams') or {}).get('Ports') or []
    slots = sum(1 for p in ports if p and any(t and t.get('Type') == 'MiningModifier' for t in p.get('Types') or []))
    pcts = mining_percents(lp.get('miningLaserModifiers'))
    return {'record': short, 'name': _menu_name(game, d), 'power': r3(beams[0]),
            'extraction': r3(beams[1]) if has_extraction else None,
            'throttle_min': r3(lp.get('throttleMinimum')), 'slots': slots, 'resistance': pcts['resistance'],
            'instability': pcts['instability'], 'window': pcts['window'], 'rate': pcts['rate'],
            'filter': _pct(lp.get('filterParams'), 'filterModifier')}


def mining_module_entry(short, mp):
    """One module's figures from its EntityComponentAttachableModifierParams: kind (active when fired on demand,
    passive while fitted), the seconds and charges of an active one, the fracture (fire action 0) and extraction
    (fire action 1) damage multipliers, its percent modifiers and its inert filter."""
    method = mp.get('activationMethod')
    kinds = {'ActivateOnDemand': 'active', 'ActivateOnAttach': 'passive'}
    if method not in kinds:
        raise MiningError('%s: activationMethod %r is neither ActivateOnDemand nor ActivateOnAttach' % (short, method))
    mods = [m for m in mp.get('modifiers') or [] if m]
    damage = {}
    for m in mods:
        if m.get('_type') == 'ItemWeaponModifiersParams':
            v = (((m.get('weaponModifier') or {}).get('weaponStats')) or {}).get('damageMultiplier')
            damage[m.get('fireActionIndex')] = 1.0 if v is None else v
    laser = next((m.get('MiningLaserModifier') for m in mods if m.get('MiningLaserModifier')), None)
    filt = next((m.get('filterParams') for m in mods if m.get('filterParams')), None)
    life = next((m['modifierLifetime'].get('lifetime') for m in mods if isinstance(m.get('modifierLifetime'), dict)
                 and m['modifierLifetime'].get('lifetime') is not None), None)
    active = kinds[method] == 'active'
    out = {'record': short, 'kind': kinds[method], 'seconds': r3(life) if active else None,
           'charges': mp.get('charges') if active else None,
           'power': r3(damage.get(0, 1.0)), 'extraction': r3(damage.get(1, 1.0))}
    out.update(mining_percents(laser))
    out['filter'] = _pct(filt, 'filterModifier')
    return out


def read_mining_modules(game):
    """{name: entry} for every ship mining module; the name is its menu name without " Module"."""
    out, records = {}, {}
    for r in game.dc.records:
        if r['struct'] != 'EntityClassDefinition' or not MINING_MODULE_RE.match(r['name']):
            continue
        d = game.dc.record(r, 8)
        if _attach_def(d).get('Type') != 'MiningModifier':
            continue
        short = short_record(r['name'])
        name = re.sub(r' Module$', '', _menu_name(game, d)).strip()
        if not valid_name(name):
            raise MiningError('%s has no menu name in global.ini' % short)
        if name in out:
            raise MiningError('two module records share the name %r: %s and %s' % (name, records[name], short))
        mp = _comp(d, 'EntityComponentAttachableModifierParams')
        if mp is None:
            raise MiningError('%s has no modifiers' % short)
        out[name], records[name] = mining_module_entry(short, mp), short
    return out


def read_mining_gadgets(game):
    """{name: {record, name, resistance}} for every mining gadget (attached to the rock)."""
    out = {}
    for r in game.dc.records:
        if r['struct'] != 'EntityClassDefinition' or not MINING_GADGET_RE.match(r['name']):
            continue
        d = game.dc.record(r, 6)
        if _attach_def(d).get('Type') != 'Gadget':
            continue
        name = _menu_name(game, d)
        mods = [m for m in ((_comp(d, 'EntityComponentAttachableModifierParams') or {}).get('modifiers') or []) if m]
        laser = next((m.get('MiningLaserModifier') for m in mods if m.get('MiningLaserModifier')), None)
        if not valid_name(name) or name in out:
            raise MiningError('%s: gadget name %r is missing or not unique' % (short_record(r['name']), name))
        out[name] = {'record': short_record(r['name']), 'name': name, 'resistance': _pct(laser, 'resistanceModifier')}
    return out


def _in_loadout(entries, short, depth=0):
    """True when a default-loadout entry (at any depth) holds the record `short`."""
    for e in entries or []:
        if not e:
            continue
        if e.get('entityClassReference') == 'EntityClassDefinition.%s' % short or e.get('entityClassName') == short:
            return True
        if depth < 8 and _in_loadout(((e.get('loadout') or {}).get('entries')), short, depth + 1):
            return True
    return False


def _fits_port(tool, head):
    """True when a port of `tool` takes the attachment `head`: one of the port's types is the head's AttachDef type
    (with its sub-type, when the port names sub-types), and the head's tags hold every one of the port's
    RequiredPortTags."""
    ad = _attach_def(head)
    tags = set(str(ad.get('Tags') or '').split())
    for p in (_comp(tool, 'SItemPortContainerComponentParams') or {}).get('Ports') or []:
        if not p:
            continue
        need = set(str(p.get('RequiredPortTags') or '').split())
        for t in p.get('Types') or []:
            subs = [s for s in (t or {}).get('SubTypes') or [] if s]
            if (t or {}).get('Type') == ad.get('Type') and (not subs or ad.get('SubType') in subs) and need <= tags:
                return True
    return False


def read_mining_tools(game, hand, laser):
    """The table's `tools` (plan T657 5.3): the hand file's names and records with the figures their records give.
    `laser` is the fitted laser as read_mining_laser gives it (the ship's). Raise MiningHandError naming a record the
    game does not have, a vehicle `laser` that is no mining laser or not in the vehicle's default loadout, a
    `low_power` module with no fracture-beam multiplier, a hand record with no mining beam, or a `head` that fits no
    port of the hand record."""
    tools = hand['tools']

    def rec(cls, key, depth=10):
        name = tools[cls][key]
        d = game.dc.record('EntityClassDefinition.%s' % name, depth)
        if d is None:
            raise MiningHandError('tools.%s.%s %r is no record the game has (EntityClassDefinition.%s)'
                                  % (cls, key, name, name))
        return d

    rec('ship', 'record')
    v = tools['vehicle']
    vehicle = rec('vehicle', 'record', 12)
    entries = ((_comp(vehicle, 'SEntityComponentDefaultLoadoutParams') or {}).get('loadout') or {}).get('entries')
    if not _in_loadout(entries, v['laser']):
        raise MiningHandError('tools.vehicle.laser %r is not in the default loadout of %s' % (v['laser'], v['record']))
    vl = read_mining_laser(game, v['laser'], extraction=False)
    mp = _comp(rec('vehicle', 'low_power'), 'EntityComponentAttachableModifierParams') or {}
    factor = None
    for m in mp.get('modifiers') or []:
        if m and m.get('_type') == 'ItemWeaponModifiersParams' and m.get('fireActionIndex') in (None, 0):
            factor = (((m.get('weaponModifier') or {}).get('weaponStats')) or {}).get('damageMultiplier')
            break
    if isinstance(factor, bool) or not isinstance(factor, (int, float)) or factor <= 0:
        raise MiningHandError('tools.vehicle.low_power %r has no multiplier for the fracture beam (fire action 0)'
                              % (v['low_power'],))
    h = tools['hand']
    tool = rec('hand', 'record')
    beam = None
    for fa in (_comp(tool, 'SCItemWeaponComponentParams') or {}).get('fireActions') or []:
        if fa and fa.get('name') == MINING_HAND_ACTION:
            acts = [a for a in fa.get('weaponActions') or [] if a]
            beam = ((acts[0].get('damagePerSecond') or {}).get('DamageEnergy')) if acts else None
            break
    if isinstance(beam, bool) or not isinstance(beam, (int, float)) or beam <= 0:
        raise MiningHandError('tools.hand.record %r has no mining beam (a fire action %r with energy damage)'
                              % (h['record'], MINING_HAND_ACTION))
    if not _fits_port(tool, rec('hand', 'head')):
        raise MiningHandError('tools.hand.head %r fits no port of %s' % (h['head'], h['record']))
    return {'ship': {'name': tools['ship']['name'], 'record': tools['ship']['record'], 'laser': laser['record'],
                     'laser_name': laser['name']},
            'vehicle': {'name': v['name'], 'record': v['record'], 'laser': v['laser'], 'laser_name': vl['name'],
                        'power': vl['power'], 'resistance': vl['resistance'], 'instability': vl['instability'],
                        'window': vl['window'], 'rate': vl['rate'], 'slots': vl['slots'],
                        'low_power': {'record': v['low_power'], 'factor': r3(factor)}},
            'hand': {'name': h['name'], 'record': h['record'], 'head': h['head'], 'power': r3(beam)},
            'hand_first': tools['hand_first']}


def _mining_date(v):
    """True for a date written YYYY-MM-DD that the calendar has."""
    import datetime
    if not isinstance(v, str) or not re.fullmatch(r'\d{4}-\d\d-\d\d', v):
        return False
    try:
        datetime.date.fromisoformat(v)
    except ValueError:
        return False
    return True


def check_mining_tools(tools, problems):
    """Add to `problems` each fault of the hand file's `tools` (plan T657 5.2): missing, not a map, a class other
    than the three, a class without one of its keys or with another, a name that is not a non-empty string of at most
    MINING_TOOL_NAME characters, a record that is not a non-empty string, `hand_first` not one of its two words."""
    if not isinstance(tools, dict):
        problems.append('tools %s is not a map of the three rock classes'
                        % json.dumps(tools, ensure_ascii=False)[:80])
        return
    extra = sorted(k for k in tools if k not in MINING_TOOL_KEYS and k != 'hand_first')
    if extra:
        problems.append('tools has a class other than ship, vehicle and hand: %s' % ', '.join(extra))
    for cls, keys in MINING_TOOL_KEYS.items():
        t = tools.get(cls)
        if not isinstance(t, dict):
            problems.append('tools.%s is missing or not a map' % cls)
            continue
        missing = [k for k in keys if k not in t]
        if missing:
            problems.append('tools.%s has no %s' % (cls, ', '.join(missing)))
        other = sorted(k for k in t if k not in keys)
        if other:
            problems.append('tools.%s has unknown key(s) %s' % (cls, ', '.join(other)))
        name = t.get('name')
        if 'name' in t and (not isinstance(name, str) or not name.strip() or len(name) > MINING_TOOL_NAME):
            problems.append('tools.%s.name %s is not a name of 1 to %d characters'
                            % (cls, json.dumps(name, ensure_ascii=False)[:80], MINING_TOOL_NAME))
        for k in keys[1:]:
            if k in t and (not isinstance(t[k], str) or not re.fullmatch(r'[A-Za-z0-9_]+', t[k])):
                problems.append('tools.%s.%s %s is not a record name' % (cls, k, json.dumps(t[k], ensure_ascii=False)))
    if tools.get('hand_first') not in MINING_HAND_FIRST:
        problems.append('tools.hand_first %s is not "hand" or "vehicle"'
                        % json.dumps(tools.get('hand_first'), ensure_ascii=False))


def check_mining_flown(flown, ores, problems):
    """Add to `problems` each fault of the hand file's `flown` (plan T657 5.2): not a map, an ore that is not a ship
    ore of ores.json (when `ores` is given), an entry other than {when, text}, a `when` that is not a date, a `text`
    that is empty or over MINING_FLOWN_TEXT characters."""
    if not isinstance(flown, dict):
        problems.append('flown %s is not a map of ores to reports' % json.dumps(flown, ensure_ascii=False)[:80])
        return
    for ore, e in sorted(flown.items()):
        if ores is not None and 'ship' not in (((ores.get(ore) or {}).get('modes')) or []):
            problems.append('flown names %r, which is no ship ore of ores.json' % (ore,))
        if not isinstance(e, dict) or sorted(e) != ['text', 'when']:
            problems.append('flown[%s] is not {"when": ..., "text": ...}' % ore)
            continue
        if not _mining_date(e['when']):
            problems.append('flown[%s].when %s is not a date (YYYY-MM-DD)' % (ore, json.dumps(e['when'])))
        if not isinstance(e['text'], str) or not e['text'].strip() or len(e['text']) > MINING_FLOWN_TEXT:
            problems.append('flown[%s].text is empty or over %d characters' % (ore, MINING_FLOWN_TEXT))


def mining_ship_ore(o):
    """True when an entry of ores.json's `ores` is an ore a ship mines somewhere, the ores mining_table works a
    setup out for: it has a ship rock and a ship row in `found` (5.0's Carinite (Pure) has a ship rock no spawn row
    places, so it is none)."""
    o = o if isinstance(o, dict) else {}
    found = o.get('found') or []
    return (any((r or {}).get('mode') == 'ship' for r in (o.get('rocks') or {}).values())
            and any((f or {}).get('mode') == 'ship' for f in found))


def check_mining_hand(hand, modules, gadgets, slots, ores=None):
    """Raise MiningHandError naming each thing in mining.hand.json the rule cannot use: an unknown or missing key,
    an empty `default`, a pair that is not `slots` module names, a name that is no module, an unknown gadget, a bad
    `trip`, a bad `by_ore` (not a map, or a set that is not `slots` module names; and, when `ores` is given, an ore
    that is not in it or that no ship mines, mining_ship_ore), a figure of the wrong kind, a bad `tools` or `flown`
    (check_mining_tools, check_mining_flown; a `flown` ore is checked against `ores`, ores.json's `ores`, when
    given)."""
    problems = []
    extra = sorted(k for k in hand if k not in MINING_HAND_KEYS and not k.startswith('_'))
    if extra:
        problems.append('unknown key(s) %s' % ', '.join(extra))
    missing = [k for k in MINING_HAND_KEYS if k not in hand]
    if missing:
        problems.append('missing key(s) %s' % ', '.join(missing))

    def pair(label, p):
        if not isinstance(p, list) or len(p) != slots or not all(isinstance(n, str) for n in p):
            problems.append('%s %s is not %d module names (the laser has %d slots)'
                            % (label, json.dumps(p, ensure_ascii=False), slots, slots))
            return
        for n in p:
            if n not in modules:
                problems.append('%s names %r, which is no mining module (a module is named by its menu name '
                                'without " Module", as in "Rieger-C3")' % (label, n))

    if 'default' in hand:
        if not hand['default']:
            problems.append('default is empty')
        else:
            pair('default', hand['default'])
    if 'harder' in hand:
        if not isinstance(hand['harder'], list):
            problems.append('harder is not a list of pairs')
        else:
            for i, p in enumerate(hand['harder']):
                pair('harder[%d]' % i, p)
    g = hand.get('gadget')
    if g is not None and g not in gadgets:
        problems.append('gadget %r is no mining gadget (known: %s)' % (g, ', '.join(sorted(gadgets))))
    for key, low, high in (('gadget_under', 0, 1), ('target_mass', 0, None)):
        v = hand.get(key)
        if key in hand and (isinstance(v, bool) or not isinstance(v, (int, float)) or v < low
                            or (high is not None and v > high) or (key == 'target_mass' and v <= 0)):
            problems.append('%s %r is not a number in range' % (key, v))
    if 'mass_proven' in hand and not isinstance(hand['mass_proven'], bool):
        problems.append('mass_proven %r is not true or false' % (hand['mass_proven'],))
    trip = hand.get('trip')
    if trip is not None:
        under = trip.get('under') if isinstance(trip, dict) else None
        if not isinstance(trip, dict) or sorted(trip) != ['modules', 'under']:
            problems.append('trip %s is not {"modules": [...], "under": a share}'
                            % json.dumps(trip, ensure_ascii=False)[:80])
        else:
            pair('trip.modules', trip['modules'])
            if isinstance(under, bool) or not isinstance(under, (int, float)) or not 0 < under <= 1:
                problems.append('trip.under %r is not a number in range' % (under,))
    by_ore = hand.get('by_ore')
    if by_ore is not None:
        if not isinstance(by_ore, dict):
            problems.append('by_ore %s is not a map of ores to module sets'
                            % json.dumps(by_ore, ensure_ascii=False)[:80])
        else:
            for ore, p in sorted(by_ore.items()):
                if ores is not None and ore not in ores:
                    problems.append('by_ore names %r, which is no ore of ores.json' % (ore,))
                elif ores is not None and not mining_ship_ore(ores[ore]):
                    problems.append('by_ore names %r, which no ship mines (ores.json places no ship rock of it)'
                                    % (ore,))
                pair('by_ore[%s]' % ore, p)
    if 'tools' in hand:
        check_mining_tools(hand['tools'], problems)
    if 'flown' in hand:
        check_mining_flown(hand['flown'], ores, problems)
    if problems:
        raise MiningHandError('; '.join(problems))


def mining_rock(composition, elements, params):
    """(R, instability, thinness) of one rock at the middle of each composition part (share = (min + max) / 200).
    The parts are walked in the record's order [game: the code, plan T544 3.2]: t = share^resistance_curve x the
    ore's resistance; t above 0 moves R toward 1 by min(t, 1) x (1 - R), t below 0 takes max(t, -1) x R off, so a
    negative part that comes first does nothing. R and thinness are clamped to 0..1 at the end, instability to 0
    and up."""
    R = inst = thin = 0.0
    for p in composition:
        el = elements.get(p.get('ore')) or {}
        vals = [el.get(k) for k in ('resistance', 'instability', 'window_thinness')]
        if any(not isinstance(v, (int, float)) for v in vals) or not isinstance(p.get('min'), (int, float)) \
                or not isinstance(p.get('max'), (int, float)):
            raise MiningError('a composition part of %r has no element figures or no range' % (p.get('ore'),))
        res, ins, thn = vals
        s = (p['min'] + p['max']) / 200.0
        inst += s * ins
        t = (s ** params['resistance_curve']) * res
        R += (min(t, 1.0) * (1 - R)) if t > 0 else (max(t, -1.0) * R)
        thin += (s ** params['thinness_curve']) * thn
    return min(max(R, 0.0), 1.0), max(inst, 0.0), min(max(thin, 0.0), 1.0)


def mining_reach(R, power, resistance_factor, params):
    """The largest rock mass a beam of `power` can charge: power x (1 - Rmod) / decay_per_mass, Rmod = R x every
    resistance factor, clamped to 0..1 [game: the code; unproven in mass, plan T544 4.1]."""
    return int(round(power * (1 - min(1.0, max(0.0, R * resistance_factor))) / params['decay_per_mass']))


def mining_setup(R, thin, names, laser, modules, params, gadget=1.0):
    """The figures of one module set on a rock. A passive module counts always; an active one counts only in
    `reach_active` (fired), and its window and rate percents would not move `seconds` or `window_pct` either.
    `gadget` is a resistance factor on the rock (1.0: none)."""
    lres = (1 + laser['resistance'] / 100.0) * gadget
    power = fired_power = laser['power']
    res = fired_res = lres
    window = rate = 1.0
    fire = []
    for n in names:
        m = modules[n]
        fired_power *= m['power']
        fired_res *= 1 + m['resistance'] / 100.0
        if m['kind'] == 'active':
            fire.append(n)
            continue
        power *= m['power']
        res *= 1 + m['resistance'] / 100.0
        window *= 1 + m['window'] / 100.0
        rate *= 1 + m['rate'] / 100.0
    lrate = (1 + laser['rate'] / 100.0) * rate
    return {'modules': list(names), 'reach': mining_reach(R, power, res, params),
            'reach_active': mining_reach(R, fired_power, fired_res, params) if fire else None,
            'seconds': int(round(1 / (MINING_BREAK_FILL * lrate))) if lrate > 0 else None,
            'window_pct': round(100 * params['window_size'] * (1 - params['window_factor'] * thin)
                                * (1 + laser['window'] / 100.0) * window, 1),
            'fire': fire or None}


def _best(c):
    return max(c['reach'], c['reach_active'] or 0)


def mining_rule(R, thin, laser, modules, params, hand, gadget_resistance=None, ore=None):
    """(setup, harder, gadget, computed, trip) for one rock, from the hand file alone (plan T544 6.3, plan T657).

    The fitted set is the default pair, or the rule's `trip` set (`trip` True) when the laser alone keeps under
    `trip.under` of its power (1 - min(1, R x the laser's resistance factor); the player fits it for a trip to the
    hardest ores, DECISIONS PG-28), or, for an ore (`ore`, the rock's) the rule's `by_ore` names, that ore's own set,
    whatever the trip rule says (`trip` False there): the player's word for one ore is the most particular rule
    (T1089, DECISIONS PG-38: two Rieger-C3 on Taranite, two Focus III on Hephaestanite, Dec 21, 2026). `setup` is the
    fitted set's figures. `harder` lists, in the hand file's order,
    each rung whose best reach (fired, if it has an active module) is over the fitted set's always-on reach and over
    every rung listed before it, with `ratio` = that reach / the fitted set's (null when the fitted set's is 0); a
    rung equal to the fitted set never reaches further, so it is not listed. A rung is also listed only when its
    reach over that of the set before it on the ladder (the fitted set, or the rung listed last), rounded as the
    table rounds a ratio, is at least `MINING_RUNG_MIN` (1.05): a gain under 5 % is noise in a reach not proven in
    play, and the dashboard prints a ratio to one decimal. Over the fitted set since Dec 13, 2026 (T689, DECISIONS
    PG-28's amendment), over the rung before it too since Dec 19 (T1073, PG-36): with two Rieger-C3 the first rung,
    Laranite's Overrun + Deluge (x1.0025 of theirs) would stand after them at the same x1.32. A rung left out for it
    moves neither the reach the next rung must beat nor the gadget's `with`. After a set whose reach is 0 the first
    test alone holds. `gadget` is the last resort
    {name, ratio, with} when the laser keeps under `gadget_under`, else null: `with` names the last listed rung (the
    fitted set when none is listed) and `ratio` is its best reach with the gadget's resistance factor on the rock,
    over the fitted set's. `computed` walks the fitted set and then every rung of `harder` at `target_mass`: the
    first whose always-on reach is the target or more, else the first whose fired reach is, else the one with the
    most reach."""
    kept = 1 - min(1.0, R * (1 + laser['resistance'] / 100.0))
    own = (hand.get('by_ore') or {}).get(ore) if ore is not None else None
    trip = hand.get('trip')
    on_trip = own is None and bool(trip) and kept < trip['under']
    fitted = own if own is not None else trip['modules'] if on_trip else hand['default']
    base = mining_setup(R, thin, fitted, laser, modules, params)
    ladder = [base] + [mining_setup(R, thin, p, laser, modules, params) for p in hand['harder']]
    harder, top, last = [], base['reach'], base
    for c in ladder[1:]:
        step = round(_best(c) / top, 2) if top else None       # over the set before it on the ladder
        if _best(c) > top and (step is None or step >= MINING_RUNG_MIN):
            top, last = _best(c), c
            harder.append({'modules': c['modules'],
                           'ratio': round(_best(c) / base['reach'], 2) if base['reach'] else None,
                           'fire': c['fire']})
    gadget = None
    if hand['gadget'] is not None and gadget_resistance is not None and kept < hand['gadget_under']:
        g = mining_setup(R, thin, last['modules'], laser, modules, params, 1 + gadget_resistance / 100.0)
        gadget = {'name': hand['gadget'], 'ratio': round(_best(g) / base['reach'], 2) if base['reach'] else None,
                  'with': list(last['modules'])}
    T = hand['target_mass']
    pick = (next((c for c in ladder if c['reach'] >= T), None)
            or next((c for c in ladder if (c['reach_active'] or 0) >= T), None)
            or max(ladder, key=_best))
    return base, harder, gadget, {'target_mass': T, 'modules': pick['modules']}, on_trip


def mining_table(ores, laser, modules, gadgets, params, hand, tools=None):
    """The body of mining.json (everything but _meta) from ores.json's `ores`, the records' figures and the hand
    file. Every ore with a spawn row (`found`) is listed. An ore a ship mines somewhere (a ship row in `found`)
    takes the figures of its ship rock with the least bare reach (the first in name order on a tie); any other is
    "hand" or "vehicle" with no setup, and `modes`, every class of its rocks: a ship rock placed nowhere makes no
    ship ore (5.0 gives Carinite (Pure), a cave gem, a ship rock no spawn row places [game]; mining_ship_ore). A ship
    ore the rule's `by_ore` names starts from that set (mining_rule). `tools` is read_mining_tools' block (null when
    not read: the tests' pure runs); `flown` is the hand file's."""
    check_mining_hand(hand, modules, gadgets, laser['slots'], ores)
    elements = {n: (o or {}).get('element') or {} for n, o in ores.items()}
    g = gadgets[hand['gadget']] if hand['gadget'] is not None else None
    out = {}
    for name, o in ores.items():
        if not (o or {}).get('found'):
            continue
        ship = {k: r for k, r in (o.get('rocks') or {}).items() if (r or {}).get('mode') == 'ship'}
        if not mining_ship_ore(o):
            mode = sorted({str(f.get('mode')) for f in o['found']})[0]
            modes = sorted({str(m) for m in o.get('modes') or []} | {str((r or {}).get('mode'))
                                                                     for r in (o.get('rocks') or {}).values()
                                                                     if (r or {}).get('mode')} | {mode})
            out[name] = {'mode': mode, 'modes': modes, 'setup': None, 'gadget': None}
            continue
        worst = None
        for rk in sorted(ship):
            try:
                R, inst, thin = mining_rock(ship[rk].get('composition') or [], elements, params)
            except MiningError as e:
                raise MiningError('%s, rock %s: %s' % (name, rk, e))
            bare = mining_setup(R, thin, [], laser, modules, params)
            if worst is None or bare['reach'] < worst[1]['reach']:
                worst = (rk, bare, R, inst, thin)
        rk, bare, R, inst, thin = worst
        setup, harder, gadget, computed, trip = mining_rule(R, thin, laser, modules, params, hand,
                                                            g['resistance'] if g else None, name)
        out[name] = {'mode': 'ship', 'rock': rk, 'resistance': round(R, 3), 'instability': int(round(inst)),
                     'window_pct': bare['window_pct'], 'bare_reach': bare['reach'], 'setup': setup, 'trip': trip,
                     'harder': harder, 'gadget': gadget, 'computed': computed}
    return {'params': params, 'laser': laser, 'modules': sort_map(modules),
            'rule': {'default': hand['default'], 'harder': hand['harder'], 'trip': hand.get('trip'),
                     'by_ore': sort_map(hand.get('by_ore') or {}),
                     'gadget': dict(g, under=hand['gadget_under']) if g else None},
            'tools': tools, 'flown': sort_map(hand['flown']),
            'target_mass': hand['target_mass'], 'mass_proven': hand['mass_proven'], 'ores': sort_map(out)}


def fitted_mining_hand(hand, laser=None):
    """One laser's rule from the hand file, as check_mining_hand and mining_table take it: the file's `gadget`,
    `gadget_under`, `target_mass` and `mass_proven` with the `default`, `harder`, `trip` (null when the rule has none)
    and `by_ore` ({} when it has none) that `rules` keeps for the laser (by default the fitted one, the file's
    `laser`). The file keeps a rule for each head the player can fit, so a
    switch between them changes `laser` alone (DECISIONS PG-25). Raise MiningHandError naming an unknown or missing
    key, a `rules` that is not a map of laser records to {default, harder}, or a laser with no rule."""
    if not isinstance(hand, dict) or not hand:
        raise MiningHandError('the file is missing or empty')
    problems = []
    extra = sorted(k for k in hand if k not in MINING_FILE_KEYS and not k.startswith('_'))
    if extra:
        problems.append('unknown key(s) %s' % ', '.join(extra))
    missing = [k for k in MINING_FILE_KEYS if k not in hand]
    if missing:
        problems.append('missing key(s) %s' % ', '.join(missing))
    rules = hand.get('rules')
    if 'rules' in hand and (not isinstance(rules, dict) or not rules):
        problems.append('rules %s is not a map of laser records to their rules'
                        % json.dumps(rules, ensure_ascii=False))
    rules = rules if isinstance(rules, dict) else {}
    for name, rule in sorted(rules.items()):
        keys = sorted(k for k in rule if k not in MINING_RULE_OPTIONAL) if isinstance(rule, dict) else None
        if keys != sorted(MINING_RULE_KEYS):
            problems.append('rules[%s] is not {"default": [...], "harder": [...]} with an optional "trip" and '
                            '"by_ore"' % name)
    which = hand.get('laser') if laser is None else laser
    if (laser is not None or 'laser' in hand) and rules and (not isinstance(which, str) or which not in rules):
        problems.append('laser %s has no rule in rules (rules has %s)'
                        % (json.dumps(which, ensure_ascii=False), ', '.join(sorted(rules))))
    if problems:
        raise MiningHandError('; '.join(problems))
    flat = {k: hand[k] for k in MINING_FILE_KEYS if k != 'rules'}
    flat.update(rules[which], laser=which)
    flat.setdefault('trip', None)
    flat.setdefault('by_ore', {})
    return flat


def build_mining(game, ores, hand):
    """Read the fitted laser, the modules, the gadgets and the ship mining params, then make the table for the
    fitted laser's rule. The rule the hand file keeps for every other head is checked against that head's own
    record as well (its slots, and its `by_ore` against ores.json), so a switch of `laser` is always to a rule a build
    has taken (DECISIONS PG-25)."""
    fitted = fitted_mining_hand(hand)
    laser = read_mining_laser(game, fitted['laser'])
    modules, gadgets = read_mining_modules(game), read_mining_gadgets(game)
    for other in sorted(hand['rules']):
        if other == fitted['laser']:
            continue
        try:
            check_mining_hand(fitted_mining_hand(hand, other), modules, gadgets, read_mining_laser(game, other)['slots'],
                              ores)
        except MiningHandError as e:
            raise MiningHandError('rules[%s]: %s' % (other, e))
    check_mining_hand(fitted, modules, gadgets, laser['slots'], ores)      # the shape first, then the tools' records
    tools = read_mining_tools(game, fitted, laser)
    return mining_table(ores, laser, modules, gadgets, read_mining_params(game), fitted, tools)


def mining_or_exit(game, ores, hand):
    """build_mining, or stop the run (nothing written) with what is wrong."""
    try:
        return build_mining(game, ores, hand)
    except MiningHandError as e:
        game.close()
        sys.exit('mining.hand.json: %s. Nothing written.' % e)
    except MiningError as e:
        game.close()
        sys.exit('mining.json cannot be built: %s. Nothing written.' % e)


# =========================================================================== the guild jobs' strategy (plan T1127)
GUILD_BODY = 'Nyx I'
GUILD_CONTRACT = 'CB_MG_'                                   # how the record of every Mercenary Guild job starts
GUILD_TAKES = ('yes', 'ok', 'leave')                        # worth taking; for standing; leave it
GUILD_KINDS = ('terminal', 'target', 'generators', 'indoors')       # what a step is, and what a site is rated for
GUILD_SIZES = ('XS', 'S', 'M', 'L', 'XL')
GUILD_VERDICTS = {'go': 'green', 'harder': 'yellow', 'ground': 'red'}   # a board's groups, by what each name in one is rated
GUILD_KEYS = ('fire_s', 'late_s', 'fire_from', 'halls', 'way_in', 'opening', 'tip', 'drop', 'standing', 'jobs', 'sites')
GUILD_JOB_KEYS = ('id', 'name', 'match', 'take', 'prize', 'what', 'runs', 'how', 'board', 'at', 'words', 'on_foot', 'regional', 'steps', 'why')
# the most characters of each text, so that a glance is enough and the page's lines hold it
GUILD_BOUNDS = {'title': 48, 'word': 14, 'line': 90, 'do': 18, 'reach': 18, 'tip': 90, 'standing': 72, 'name': 40, 'prize': 40,
                'runs': 28, 'what': 90, 'why': 90, 'how': 60, 'board': 60, 'say': 60, 'rule': 92, 'plan': 72, 'note': 90}
# the most opening lines, lines on how a job goes, plan lines a step, and names in one list at the board
GUILD_LINES, GUILD_HOW, GUILD_PLAN, GUILD_NAMES = 4, 2, 2, 9
GUILD_WOODS = ('forest', 'swamp')
GUILD_CLEAR = ('desert', 'grass')                           # open ground: a size 6 can be done from the ship, a machine seen from the stand
GUILD_FEW, GUILD_MOST = 3, 10                               # the most guard spots outdoors at an easy terminal; at a size 6 done from the ship
GUILD_LOOKUP = (
    "sites.<place> is keyed by the place id of locations.json: every hostile site of Nyx I with a name. `size`, `turrets` "
    "(the size of each turret, the smallest first), `generators`, `open` and `indoors` (spots its people come out of) are "
    "the game's; the game shows a turret as FOS-M<size>. `rate` is ours, by what a job's step is there: green and yellow are by air (the turrets "
    "from the ship, then land and go in on foot), red is better gone in for on the ground. terminal: green XS or S with no turret, or with one size 1, at "
    "most 3 `open` and no forest or swamp (`land`), yellow XS or S with nothing over size 3, red the rest; "
    "target: green nothing over size 3, yellow that in a forest or a swamp with a size 3, or a size 6 in desert "
    "or grass with at most 10 `open`, red any other size 6 and a size 8; generators (with a size 3 or more on foot, the machine shot from outside with a rifle): green nothing "
    "over size 1, or one generator and no size 8 in desert or grass, yellow one generator and no size 8 elsewhere, red the rest: give the job back; indoors (on foot): green nothing over size 1 and at most 3 `open`, yellow no size 8 and at "
    "most 10, red the rest; null: the size is not known. `notes.<kind>`: a word on the site for that step. All other "
    "words are guild_jobs.hand.json's: `jobs` in the order to look at them, `match` the contract names of contracts.json, "
    "`take` yes, ok (for standing) or leave (`why`), `how` the whole job in two lines, `board` how the first site "
    "is gone in for, by the names on offer: `go` (by air), `harder` (by air too) and `ground` are a phrase or the names of sites, rated green, yellow "
    "and red for the first step, `why` the reason of each, and `words` what those three are called at a job with words of its own; `on_foot`: that job is gone in for on foot, so the page draws no clock of the turrets; `steps` in their order, each for the `sizes` it goes to, `red` said in place of the `rule` at a site rated red. "
    "`standing`: the jobs that pay standing. "
    "`halls`: the guild halls to fly to, the best first, each with what to `say` of it; a job's `board` is for the first, `at` "
    "holds another hall's own, and `regional` says that its sites lie in the region of the hall it is taken at. "
    "`fire_s`, `late_s`: seconds from \"Entering Private Property\" to the first hit, the earliest and the latest seen "
    "(`_meta.fire_from`). `way_in`: the way in by ship, bike and on foot; `opening`: how a site with turrets is opened from the air, `opening.turrets` per size what to `do` with it and its `reach`; `tip`: on a bad "
    "draw at the board; `drop`: said in place of the plan at a held job's site rated red. `_meta.left_out`: notes left out because the site has changed.")


class GuildHandError(ValueError):
    """guild_jobs.hand.json names something this build does not have, or a text runs over its bound."""


def rate_site(kind, site):
    """How hard one step is at a site: green, yellow, red, or None where the site's size is needed and not known. The
    rules of plan T1127 (3.2) as task T1142 left them (Dec 24, 2026: the turrets from the ship, then land and go in on foot), over
    the turrets' sizes, the site's size and the guard spots in the open. Green and yellow are by air, red is for the ground, where
    turrets hold their fire (told). A size 6 is yellow only over open land with few guards, as done that day at Diablo's Quarters:
    among trees it shoots through them and the user's shots stop at them (told; a shield gone in 30 s that day). At a terminal
    the men count, because the user lands there.
    Generators have a rule of their own since Jan 1, 2027 (T1255, T1256): with a size 3 or more about, the user walks in, where no
    turret counts [game], and shoots the machine with a rifle from outside. So one machine is what it takes, and open ground is the
    better for the line to it; several machines, or a size 8, and the job is given back: red."""
    turrets, top = site['turrets'], max(site['turrets'], default=0)
    if kind == 'terminal':
        if site['size'] is None:
            return None
        if top > 3 or site['size'] not in ('XS', 'S'):
            return 'red'
        return 'green' if not turrets or turrets == [1] and site['open'] <= GUILD_FEW and site.get('land') not in GUILD_WOODS else 'yellow'
    if kind == 'generators':
        if top <= 1:
            return 'green'
        if top > 6 or site['generators'] != 1:
            return 'red'
        return 'green' if site.get('land') in GUILD_CLEAR else 'yellow'
    if kind == 'target':
        if top > 3:
            return 'yellow' if top <= 6 and site.get('land') in GUILD_CLEAR and site['open'] <= GUILD_MOST else 'red'
        return 'yellow' if top > 1 and site.get('land') in GUILD_WOODS else 'green'
    if kind == 'indoors':
        return 'red' if top > 6 or site['open'] > 10 else 'yellow' if top > 1 or site['open'] > 3 else 'green'
    raise ValueError('no such kind of step: %r' % (kind,))


def guild_sites(records):
    """{place: site} of every hostile named site of Nyx I, from the records `build_surface` hands on."""
    out = {}
    for v in records.values():
        if v['kind'] != 'site' or v.get('stance') != 'hostile' or v['body'] != GUILD_BODY:
            continue
        spots = v.get('guard_spots') or {}
        site = {'name': v['name'], 'size': v.get('size'), 'land': v.get('land'), 'turrets': list(v.get('turret_sizes') or []),
                'generators': v.get('generators') or 0, 'open': spots.get('open') or 0, 'indoors': spots.get('indoors') or 0}
        site['rate'] = {k: rate_site(k, site) for k in GUILD_KINDS}
        out[v['place']] = site
    return out


def guild_is(site):
    """A site's size and turrets as a note's `is` writes them: "L 3+6", "XS -" for none."""
    return '%s %s' % (site['size'] or '?', '+'.join(str(n) for n in site['turrets']) or '-')


def check_guild_hand(hand, contracts, by_name, halls):
    """Raise GuildHandError naming each thing in guild_jobs.hand.json that cannot stand: `contracts` are the names of
    contracts.json, `by_name` = {name: site} of the hostile sites (a name two sites share is not in it), `halls` the names of
    the guild halls."""
    problems = []

    def bad(where, words, *args):
        problems.append('%s: %s' % (where, words % args if args else words))

    def keys(where, d, known, need=()):
        if not isinstance(d, dict):
            bad(where, 'not a map')
            return False
        for k in d:
            if k not in known and not k.startswith('_'):
                bad(where, 'unknown key %r', k)
        missing = [k for k in need if not d.get(k)]
        for k in missing:
            bad(where, 'no %r', k)
        return not missing

    def text(where, v, bound):
        if not isinstance(v, str) or not v or v != v.strip():
            bad(where, 'not a text: %r', v)
        elif len(v) > GUILD_BOUNDS[bound]:
            bad(where, '%d characters, at most %d: %r', len(v), GUILD_BOUNDS[bound], v)

    def listed(where, v, most=None):
        if not isinstance(v, list):
            bad(where, 'not a list')
            return []
        if most is not None and len(v) > most:
            bad(where, '%d entries, at most %d', len(v), most)
        return v

    def site(where, name):
        got = by_name.get(name) if isinstance(name, str) else None
        if got is None:
            bad(where, '%r is not the name of one hostile site of %s', name, GUILD_BODY)
        return got

    if not keys('guild_jobs.hand.json', hand, GUILD_KEYS, GUILD_KEYS):
        raise GuildHandError('; '.join(problems))
    fire = [hand[k] for k in ('fire_s', 'late_s')]
    if not all(type(n) is int for n in fire) or not 0 < fire[0] < fire[1]:
        bad('fire_s, late_s', 'not two whole numbers of seconds, the first the smaller')
    flown = []
    for i, v in enumerate(listed('halls', hand['halls'], 2)):
        if keys('halls[%d]' % i, v, ('name', 'say'), ('name', 'say')):
            text('halls[%d].say' % i, v['say'], 'say')
            flown.append(v['name'])
            if v['name'] not in halls:
                bad('halls[%d]' % i, '%r is not the name of a guild hall of %s', v['name'], GUILD_BODY)
    for block, parts in (('way_in', ('title', 'lines')), ('opening', ('title', 'lines', 'turrets'))):
        if not keys(block, hand[block], parts, parts):
            continue
        text(block + '.title', hand[block]['title'], 'title')
        for i, v in enumerate(listed(block + '.lines', hand[block]['lines'], GUILD_LINES)):
            text('%s.lines[%d]' % (block, i), v, 'line')
        for k, v in hand[block].get('turrets', {}).items():
            if keys('opening.turrets[%s]' % k, v, ('do', 'reach'), ('do', 'reach')):
                for part in ('do', 'reach'):
                    text('opening.turrets[%s].%s' % (k, part), v[part], part)
            if not k.isdigit():
                bad('opening.turrets', '%r is not the size of a turret', k)
    text('tip', hand['tip'], 'tip')
    text('drop', hand['drop'], 'plan')
    text('standing', hand['standing'], 'standing')

    ids, matched = set(), {}
    for n, job in enumerate(listed('jobs', hand['jobs'])):
        at = 'jobs[%s]' % (job.get('id') or n if isinstance(job, dict) else n)
        if not keys(at, job, GUILD_JOB_KEYS, ('id', 'name', 'match', 'take')):
            continue
        if job['id'] in ids:
            bad(at, 'the id is used twice')
        ids.add(job['id'])
        for k in ('name', 'prize', 'what', 'runs', 'why'):
            if k in job:
                text('%s.%s' % (at, k), job[k], k)
        for m in listed(at + '.match', job['match']):
            if not str(m).startswith(GUILD_CONTRACT) or m not in contracts:
                bad(at + '.match', '%r is no guild contract of contracts.json', m)
            elif m in matched:
                bad(at + '.match', '%r is already the match of %s', m, matched[m])
            else:
                matched[m] = at
        if job['take'] not in GUILD_TAKES:
            bad(at + '.take', '%r is none of %s', job['take'], ', '.join(GUILD_TAKES))
        for k in {'yes': ('prize', 'what', 'how', 'board', 'steps'), 'leave': ('why',)}.get(job['take'], ()):
            if not job.get(k):
                bad(at, 'take %r and no %r', job['take'], k)
        for i, v in enumerate(listed(at + '.how', job.get('how', []), GUILD_HOW)):
            text('%s.how[%d]' % (at, i), v, 'how')
        first = None
        for i, step in enumerate(listed(at + '.steps', job.get('steps', []))):
            here = '%s.steps[%d]' % (at, i)
            if not keys(here, step, ('kind', 'sizes', 'rule', 'plan', 'red'), ('kind', 'sizes', 'rule', 'plan')):
                continue
            if step['kind'] not in GUILD_KINDS:
                bad(here + '.kind', '%r is none of %s', step['kind'], ', '.join(GUILD_KINDS))
            elif i == 0:
                first = step['kind']
            for z in listed(here + '.sizes', step['sizes']):
                if z not in GUILD_SIZES:
                    bad(here + '.sizes', '%r is none of %s', z, ', '.join(GUILD_SIZES))
            for k in ('rule', 'red'):
                if k in step:
                    text('%s.%s' % (here, k), step[k], 'rule')
            for j, v in enumerate(listed(here + '.plan', step['plan'], GUILD_PLAN)):
                text('%s.plan[%d]' % (here, j), v, 'plan')
        for k in ('regional', 'on_foot'):
            if job.get(k) not in (None, True):
                bad('%s.%s' % (at, k), '%r is not true', job[k])
        if 'words' in job and keys(at + '.words', job['words'], tuple(GUILD_VERDICTS), tuple(GUILD_VERDICTS)):
            for k in GUILD_VERDICTS:
                text('%s.words.%s' % (at, k), job['words'][k], 'word')
        boards = [('board', job['board'])] if 'board' in job else []
        if 'at' in job and keys(at + '.at', job['at'], tuple(flown[1:])):
            boards += [('at[%s]' % k, v) for k, v in job['at'].items()]
        for part, board in boards:
            if not keys('%s.%s' % (at, part), board, tuple(GUILD_VERDICTS) + ('why',)) or not (board.get('go') or board.get('harder') or bad('%s.%s' % (at, part), 'no %r', 'go')):
                continue
            for verdict, v in board.items():
                here = '%s.%s.%s' % (at, part, verdict)
                if verdict == 'why':
                    if keys(here, v, tuple(k for k in GUILD_VERDICTS if k in board)):
                        for k, words in v.items():
                            text('%s.%s' % (here, k), words, 'board')
                    continue
                if isinstance(v, str):
                    text(here, v, 'board')
                    continue
                for name in listed(here, v, GUILD_NAMES):
                    got = site(here, name)
                    rate = got['rate'][first] if got and first else None
                    if got and rate != GUILD_VERDICTS[verdict]:
                        bad(here, '%r is %s for the first step, not %s', name, rate or 'not rated', GUILD_VERDICTS[verdict])
    if keys('sites', hand['sites'], tuple(hand['sites'])):
        for name, v in hand['sites'].items():
            here = 'sites[%s]' % name
            site(here, name)
            if keys(here, v, ('is', 'notes'), ('is', 'notes')) and keys(here + '.notes', v['notes'], GUILD_KINDS):
                for k, words in v['notes'].items():
                    text('%s.notes.%s' % (here, k), words, 'note')
    if problems:
        raise GuildHandError('; '.join(problems))


def build_guild_jobs(records, hand, contracts):
    """(the parts of guild_jobs.json, {site: why its notes are left out}) from the surface records of `build_surface`,
    guild_jobs.hand.json and the names of contracts.json. A site's notes were written for the size and the turrets its
    `is` gives; where the site has others now, a patch has moved something, and the notes are left out."""
    sites = guild_sites(records)
    names = Counter(v['name'] for v in sites.values())
    by_name = {v['name']: v for v in sites.values() if names[v['name']] == 1}
    check_guild_hand(hand, contracts, by_name, {n for v in records.values() if v.get('guild_halls') and v['body'] == GUILD_BODY
                                                for n in (v['name'], v.get('map_name'))})
    left = {}
    for name, v in hand['sites'].items():
        now = guild_is(by_name[name])
        if v['is'] == now:
            by_name[name]['notes'] = v['notes']
        else:
            left[name] = 'written for %s, now %s' % (v['is'], now)
    doc = {k: hand[k] for k in ('fire_s', 'late_s', 'halls', 'way_in', 'opening', 'tip', 'drop', 'standing', 'jobs')}
    doc['sites'] = sort_map(sites)
    return doc, left


def guild_or_exit(game, records, hand, contracts):
    """build_guild_jobs, or stop the run (nothing written) with what is wrong. Prints each site whose notes are left out."""
    try:
        doc, left = build_guild_jobs(records, hand, contracts)
        for name, why in left.items():
            print('  guild_jobs.hand.json: NOTES LEFT OUT, a patch has changed the site: %s, %s' % (name, why))
        return doc, left
    except GuildHandError as e:
        game.close()
        sys.exit('guild_jobs.hand.json: %s. Nothing written.' % e)


# =========================================================================== writing
ENTRY_ORDER = ('prefix', 'name', 'short', 'kind', 'body', 'planet', 'system', 'place', 'pos', 'candidates', 'record',
               'refined', 'src', 'source', 'date', 'note')


def order_entry(e):
    if not isinstance(e, dict):
        return e
    keys = [k for k in ENTRY_ORDER if k in e] + sorted(k for k in e if k not in ENTRY_ORDER)
    return {k: e[k] for k in keys}


def dump(doc, main):
    """Deterministic JSON: _meta indented, then one line per entry of the main map."""
    out = ['{']
    keys = list(doc.keys())
    for i, k in enumerate(keys):
        comma = ',' if i < len(keys) - 1 else ''
        v = doc[k]
        if k == main and isinstance(v, dict):
            out.append('  %s: {' % json.dumps(k))
            items = list(v.items())
            for j, (kk, vv) in enumerate(items):
                out.append('    %s: %s%s' % (json.dumps(kk, ensure_ascii=False),
                                             json.dumps(order_entry(vv), ensure_ascii=False, separators=(', ', ': ')),
                                             ',' if j < len(items) - 1 else ''))
            out.append('  }' + comma)
        elif isinstance(v, (dict, list)) and k != '_meta':
            if isinstance(v, dict):
                out.append('  %s: {' % json.dumps(k))
                items = list(v.items())
                for j, (kk, vv) in enumerate(items):
                    out.append('    %s: %s%s' % (json.dumps(kk, ensure_ascii=False),
                                                 json.dumps(order_entry(vv), ensure_ascii=False, separators=(', ', ': ')),
                                                 ',' if j < len(items) - 1 else ''))
                out.append('  }' + comma)
            else:
                out.append('  %s: [' % json.dumps(k))
                for j, vv in enumerate(v):
                    out.append('    %s%s' % (json.dumps(order_entry(vv), ensure_ascii=False, separators=(', ', ': ')),
                                             ',' if j < len(v) - 1 else ''))
                out.append('  ]' + comma)
        else:
            body = json.dumps(v, ensure_ascii=False, indent=2)
            out.append('  %s: %s%s' % (json.dumps(k), body.replace('\n', '\n  '), comma))
    out.append('}')
    return '\n'.join(out) + '\n'


def load_hand(name):
    p = HERE / ('%s.hand.json' % name)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except ValueError as e:
        sys.exit('%s is not valid JSON: %s' % (p.name, e))


def text_bytes(path):
    """A text input's bytes with CRLF read as LF, the way git stores the file: a checkout with
    core.autocrlf (CRLF) and one without (LF) of the same commit then hash the same."""
    return Path(path).read_bytes().replace(b'\r\n', b'\n')


GENERATOR_HASH = hashlib.sha256(text_bytes(__file__)).hexdigest()[:12]


def card_bytes(path=CARD_FILE):
    """What the outputs take from tools/regen_cards.py, as bytes to hash: the card tables exactly as
    read_card_tables() returns them (the only thing build_controls gets from that file: each row's
    CARD_FIELDS, its variants' VARIANT_FIELDS and its jobs' JOB_FIELDS), as canonical JSON. A
    comment, a blank line, a change of quotes, any code outside the tables and any other field of a
    row (its own Screen, Where, Actions, a variant's color) leave these bytes alone; a changed label,
    primary text, hint, unbound mark, variant tag or text, or a job's press or words does not. Raises OSError when the file cannot be read,
    ValueError or SyntaxError when its tables cannot."""
    return json.dumps(read_card_tables(path), sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


def rig_bytes(path=RIG_FILE):
    """What controls.json takes from dashboard/web/rig/rig.json, as bytes to hash: the rows exactly as
    read_rig_rows() returns them (each row's id, its actions' part, map and action, its jobs' press
    and actions), as canonical JSON. A status, a wording, a disc, an action's label or activation, or
    the file's own _meta leaves these bytes alone; an action moved, added, dropped or given to another
    part does not. Raises OSError when the file cannot be read, ValueError when it is not the rig
    reference."""
    return json.dumps(read_rig_rows(path), sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


DAYLIGHT_HAND = HERE / 'daylight.hand.json'
GUILD_HAND = HERE / 'guild_jobs.hand.json'
# Hand files that do not count for every table: keys.hand.json is tools/gamedata.py's input (plan T781 stage K1b), not
# this generator's; daylight.hand.json shapes daylight.json alone (table_inputs), and may change after each patch;
# guild_jobs.hand.json likewise shapes guild_jobs.json alone, and its words change oftener than any table.
APART_HANDS = ('keys.hand.json', DAYLIGHT_HAND.name, GUILD_HAND.name)


def inputs_hash(extra_files=(), card_file=CARD_FILE, rig_file=None):
    """A hash of everything besides the game files that shapes the outputs: the hand files, the card
    tables (card_bytes(), not the whole of tools/regen_cards.py), with `rig_file` the rig rows' actions
    (rig_bytes(), for controls.json: see table_inputs) and any extra input (the UEX snapshot
    for prices). The hand files and extra inputs count as text_bytes() reads them. With the build and
    this script it decides whether a difference in an output can only be a hand edit (see `guard`);
    test_reference.py fails when a committed table's `_meta.inputs` is not this hash any more."""
    h = hashlib.sha256()
    parts = [(p, text_bytes) for p in sorted(HERE.glob('*.hand.json'))
             if p.name not in APART_HANDS] + [(Path(card_file), card_bytes)] \
        + ([(Path(rig_file), rig_bytes)] if rig_file else []) \
        + [(Path(f), text_bytes) for f in extra_files]
    for p, read in parts:
        try:
            h.update(p.name.encode() + b'\0' + read(p) + b'\0')
        except OSError:
            h.update(p.name.encode() + b'\0missing\0')
    return h.hexdigest()[:12]


def table_inputs(name, rig_file=RIG_FILE):
    """A table's `_meta.inputs`: inputs_hash(), and for controls.json, the one table that reads
    rig.json (its parts' `actions`, plan T781 stage K2), also the rig rows' actions, so a moved action
    makes controls.json stale and no other table; for locations.json also tools/scguide/kb/surface.py, which reads
    a planet's own places for it (task T1074); for daylight.json also daylight.hand.json, its own alone (T1108);
    for guild_jobs.json both that reader and guild_jobs.hand.json, likewise its own (T1127).
    (prices.json adds its snapshot in main.)"""
    extra = {'locations': (SURFACE_FILE,), 'daylight': (DAYLIGHT_HAND,),
             'guild_jobs': (SURFACE_FILE, GUILD_HAND)}.get(name, ())
    return inputs_hash(extra, rig_file=rig_file if name == 'controls' else None)


LOCAL_TABLES = ('prices', 'stock')               # community data, git-ignored (PRICES_WHY)


def out_path(name):
    return (DATA_REF if name in LOCAL_TABLES else HERE) / ('%s.json' % name)


def meta(game, name, extra):
    m = {'build': game.build['version'], 'change': game.build['change'], 'generated': TODAY,
         'generator': GENERATOR_HASH, 'inputs': table_inputs(name),
         'generated_by': 'dashboard/reference/build_reference.py (do not edit by hand; put hand-entered data '
                         'in %s.hand.json)' % name,
         'sources': dict(SOURCES)}
    m.update(extra)
    return m


def sort_map(d):
    return {k: d[k] for k in sorted(d, key=lambda s: (s.lower(), s))}


def guard(name, old, new, hand_keys, force):
    """Refuse to overwrite an output whose entries were edited or added by hand outside the hand file.
    Returns a list of problems (empty = safe)."""
    main = MAIN_MAP[name]
    om, nm = old.get(main) or {}, new.get(main) or {}
    problems = []
    om_meta = old.get('_meta') or {}
    # Strict check only when both the build and this script are unchanged: then the output is fully
    # determined by the game files and the hand files, so any other difference is a hand edit.
    same_build = (om_meta.get('change') == new['_meta']['change']
                  and om_meta.get('generator') == new['_meta']['generator']
                  and om_meta.get('inputs') == new['_meta'].get('inputs'))
    # keys the hand file supplied last time: removing them from the hand file is deliberate
    old_hand = set(om_meta.get('hand_keys') or [])
    for k, v in om.items():
        if k in old_hand or k in hand_keys:
            continue
        if k not in nm:
            src = v.get('src') if isinstance(v, dict) else None
            if same_build or src not in ('game', None):
                problems.append('%s: entry %r would be dropped (src %s). Move it into %s.hand.json.'
                                % (name, k, src, name))
        elif same_build and nm[k] != v:
            problems.append('%s: entry %r differs from what this build generates; it was edited in the output. '
                            'Put the change in %s.hand.json.' % (name, k, name))
    if name == 'locations':
        old_hand_p = set(om_meta.get('hand_patterns') or [])
        op = {p['prefix']: p for p in old.get('patterns') or []}
        np_ = {p['prefix']: p for p in new.get('patterns') or []}
        for k, v in op.items():
            if k in old_hand_p:
                continue
            if k not in np_ and (same_build or v.get('src') != 'game'):
                problems.append('locations: pattern %r would be dropped. Move it into locations.hand.json.' % k)
            elif k in np_ and same_build and np_[k] != v and k not in set(new['_meta'].get('hand_patterns') or []):
                problems.append('locations: pattern %r was edited in the output. Put the change in '
                                'locations.hand.json.' % k)
    if force:
        return []
    return problems


def write_outputs(game, docs, hand_keys, check, force):
    changed, problems = [], []
    texts = {}
    for name, doc in docs.items():
        path = out_path(name)
        old = None
        if path.exists():
            try:
                old = json.loads(path.read_text(encoding='utf-8'))
            except ValueError:
                old = None
        if old is not None:
            problems += guard(name, old, doc, hand_keys.get(name, set()), force)
            # keep the old date when nothing else changed, so a re-run is byte-identical
            od = (old.get('_meta') or {}).get('generated')
            if od:
                trial = json.loads(json.dumps(doc))
                trial['_meta']['generated'] = od
                if dump(trial, MAIN_MAP[name]) == path.read_text(encoding='utf-8'):
                    doc = trial
        text = dump(doc, MAIN_MAP[name])
        texts[name] = text
        if not path.exists() or path.read_text(encoding='utf-8') != text:
            changed.append(name)
    if problems:
        print('\nNOT WRITTEN - hand edits would be lost:')
        for p in problems:
            print('  ' + p)
        print('Run again with --force only if those edits are meant to go.')
        return 2
    if check:
        print('\n--check: %s' % ('these files would change: ' + ', '.join(changed) if changed
                                 else 'all %d files are up to date' % len(docs)))
        return 1 if changed else 0
    for name in changed:
        path = out_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(texts[name], encoding='utf-8', newline='\n')
    for name in docs:
        print('  %-16s %s (%d bytes)' % (name + '.json', 'written' if name in changed else 'unchanged', len(texts[name].encode('utf-8'))))
    return 0


# =========================================================================== main
def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--p4k', type=Path, default=gamedata.LIVE / 'Data.p4k' if gamedata.LIVE else None)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='build in memory and report; write nothing, fetch nothing')
    mode.add_argument('--fetch', action='store_true',
                      help='first download a new UEX price snapshot into dashboard/data/reference/uex/ '
                           '(the only step that reaches UEX)')
    mode.add_argument('--fetch-pay', action='store_true',
                      help="only fetch SCMDB's pay estimates for the installed build into dashboard/data/reference/"
                           'pay.json (the only step that reaches SCMDB; reads no archive, builds no table)')
    ap.add_argument('--force', action='store_true', help='overwrite even if hand edits in an output would be lost')
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.fetch_pay:
        return fetch_pay(args.p4k)
    if args.p4k is None or not args.p4k.exists():
        sys.exit('Data.p4k not found (%s). Pass --p4k.' % args.p4k)
    if args.fetch:
        fetch_snapshots()

    game = Game(args.p4k)
    ents = walk_hierarchy(game)
    preset_guids = {r['guid']: r['name'] for r in game.dc.records if r['struct'] == 'HarvestableProviderPreset'}
    presets_by_pak = find_provider_presets(game, preset_guids)
    presets_by_pak = {k: [short_record(p) for p in v] for k, v in presets_by_pak.items()}
    print('  containers binding a mining preset: %d' % len(presets_by_pak))

    locs = Locations(game, ents, presets_by_pak)
    # first pass decides which L-points are mining fields (kind 'field'), then build for real
    locs.build()
    spot_members = build_ores(game, locs, ents, presets_by_pak)[4]
    locs.spot_codes = set(spot_members)
    loc_entries, patterns, _notes = locs.build()
    _elements, rocks, preset_info, cluster_defs, spot_members, unplaced, ore_extra = build_ores(
        game, locs, ents, presets_by_pak, lambda rocks: build_ground(game, locs, ents, rocks))
    for code, g in sorted((ore_extra.get('ground') or {}).items()):
        print('  %s lists its ores by the ground: %s' % (code, ', '.join(
            '%d %s' % (len(v), k) for k, v in sorted(g['rocks'].items()))))

    hand = {n: load_hand(n) for n in OUTPUTS}
    hand_keys = {}

    # ---- locations
    on_ground, ground_patterns, unnamed, ground_records = build_surface(game)
    put_map_names(ore_extra.get('ground') or {}, on_ground)
    for k, v in on_ground.items():
        if k in loc_entries:
            sys.exit('a place of a planet\'s own file has the entity name of another place: %s' % k)
        loc_entries[k] = v
    put_log_numbers(loc_entries, log_numbers({c: s['guid'] for c, s in locs.smo.items()}))
    patterns += ground_patterns
    hl = hand['locations']
    for k, v in (hl.get('locations') or {}).items():
        if k in loc_entries:
            print('  locations.hand.json overrides generated entry %r' % k)
        loc_entries[k] = v
    hand_keys['locations'] = set((hl.get('locations') or {}).keys())
    pat = {p['prefix']: p for p in patterns}
    for p in hl.get('patterns') or []:
        pat[p['prefix']] = p
    patterns = sorted(pat.values(), key=lambda p: (-len(p['prefix']), p['prefix']))
    loc_doc = {
        '_meta': meta(game, 'locations', {
            'lookup': 'Keys are codes exactly as Game.log prints them: quantum targets ("selected point <CODE>"), '
                      'inventory locations ("Location[<CODE>]"), route start names ("Projected Start Location is '
                      '<name>"), refinery-notice station names, and planet names from terrain lines. `place` is '
                      'shared by every code that means the same place; it is null when a code cannot be pinned to '
                      'one place, and then `candidates` lists the possibilities when they are known. `log_id` is the '
                      'number an "Update Inventory Location" line prints for the place. Codes built at '
                      'runtime ("<record>_<entity id>") are not keys: match them against `patterns`, longest '
                      'prefix first.',
            'counts': {}})}
    loc_doc['locations'] = sort_map(loc_entries)
    loc_doc['patterns'] = patterns
    loc_doc['unnamed'] = unnamed
    loc_doc['_meta']['counts'] = {'entries': len(loc_entries), 'places': len(set(
        v['place'] for v in loc_entries.values() if v.get('place'))), 'patterns': len(patterns)}

    # ---- resources
    res = build_resources(game)
    hr = hand['resources'].get('resources') or {}
    res.update(hr)
    hand_keys['resources'] = set(hr)
    res_doc = {'_meta': meta(game, 'resources', {
        'lookup': 'Keys are the resourceGUID values in SendCommoditySellRequest / SendCommodityBuyRequest lines '
                  '(lower case). `name` is the in-game English name; `record` is the game\'s ResourceType record; '
                  '`refined` names what an ore refines into.', 'counts': {'entries': len(res)}}),
        'resources': sort_map(res)}

    # ---- ores
    ho = hand['ores']
    hand_spots = ho.get('spots') or {}
    slot_info = ore_extra.get('slot_info') or {}
    slot_members = slot_places(game, ents, locs, slot_info) if slot_info else {}
    print('  places with a slot preset that holds a rock: %d' % len(slot_members))
    ores, spots = assemble_ores(game, locs, rocks, preset_info, cluster_defs, spot_members, hand_spots,
                                ore_extra['clustering'], slot_members, slot_info, ore_extra.get('ground'))
    for k, v in (ho.get('ores') or {}).items():
        ores.setdefault(k, {}).update(v)          # field-level: hand fields replace generated ones
    hand_keys['ores'] = set((ho.get('ores') or {}).keys())
    systems = systems_or_exit(locs, spots)
    ore_doc = {'_meta': meta(game, 'ores', {
        'lookup': 'Keyed by the ore\'s English name without "(Ore)" / "(Raw)" (`refined` is what it refines '
                  'into). rocks.<class>.signature is the scan value of one rock [game]. For ship rocks each '
                  'clusters[].sizes[] entry gives the reading for that many rocks, `scan` = signature x rocks: '
                  'that rule is community knowledge [ref], matched by a published example (Iron 4,270 x 4 = '
                  '17,080), and it is not applied to ROC or hand-mined rocks. `lookalikes` are other ores whose '
                  'ship readings fall within %d%% of it, with the spots where both spawn (`same_spots`). '
                  '`quality.values` are the fixed figures a lot\'s quality snaps to (`bands` gives the ranges); the '
                  'draw is a normal distribution clipped at `min`..`max`, applied to the composition parts with '
                  'quality_scale 1.0 and scaled down for the others. `found` lists the spots where the ore has its '
                  'own rock, with that rock\'s share of the spawns there; `traces` lists other ores\' rocks that '
                  'contain it. A `found` entry with `slots` is a place whose own harvestable slots hold the rock '
                  '(a slot preset bound in a container there, listed only for an ore no spawn table places): '
                  '`slots` names the slot configs that hold it, `share` is its share of those configs\' slots '
                  '(how many slots a place has is not read), `inside` says what the container is ("cave", '
                  '"station" or "location", by its folder) and `on_starmap` whether the place\'s star-map record '
                  'is shown (false: hidden on the map and in the world) [game]; such a spot has `slot_inside`, and '
                  'one made for its slots `placed` "slots" and `on_starmap`. '
                  'A spot with `placed` "ground" is a planet of the new kind, which lists its ores by the ground '
                  'they stand on and not by a spawn table (Nyx I) [game]: its rocks and their `found` entries '
                  'have `grounds` (the planet file\'s names), `per_km2`, the rocks a square kilometer of that '
                  'ground holds, and `share`, worked out here as density x the ground\'s land x the part of the '
                  'ground the ore takes, over the mode\'s sum. `share_is` says how good that figure is: "worked '
                  'out"; "at most" (its ground is a tag whose land is not in the files read, taken as all of it); '
                  '"by density only" (every ore of the mode is on such a tag). Such a rock stands alone (its '
                  '`cluster` has the one size 1), and its signature is its own class\'s, not the other places\' '
                  '(half of it for a ship rock on Nyx I). `grounds.<name>` gives the ground\'s `kind`, its name in '
                  'words, its share of the dry `land`, the `towns` that stand on it (`near` and `wide`: its share '
                  'of the dry ground within %d and %d km; the towns with a `map_name`, the name the star map shows '
                  'them under, first, then those whose name is a `map_guess`, then the widest) and the `regions` with the number of '
                  'their towns on it; `sea` is the share of the planet under the sea. '
                  '`spots` (below) gives the full rock mix of each place. Each clusters[] entry '
                  'also has `clustering`, the cluster preset\'s probabilityOfClustering as the record gives it '
                  '(its scale is not stated); a ship rock whose value is under 100 does not always come in a '
                  'cluster, and then `alone` gives the reading of the rock on its own (`scan` = signature) '
                  'with its `lookalikes`, in the shape of the sizes\' [game; not yet seen in a ship]. A lone '
                  'rock is not in `sizes`, which hold only the cluster sizes and their chances. Each spot\'s '
                  '`planet` is the planet it is or orbits: a planet\'s own name, a moon\'s planet (the parent of '
                  'its star-map record) [game], for any other spot its `body` when that is a planet of its '
                  'system, else null (belts, clusters, asteroid base groups, a station in a belt). '
                  '`systems.<system>.planets` lists the planets some spot names as its `planet`, in orbit '
                  'order, the nearest to its star first: by the number in the planet\'s star-map record '
                  '(Stanton1 .. Stanton4, Pyro1 .. Pyro6) [game], checked against the distances from the star '
                  'of the planets whose record\'s parent is the star. `systems.<system>.moons.<planet>` lists '
                  'that planet\'s moons that are spots, in orbit order, the nearest first: by the letter in the '
                  'moon\'s star-map record (Pyro5a .. Pyro5f) [game], checked against their distances from the '
                  'planet.'
                  % (int(LOOKALIKE_FRACTION * 100), GROUND_NEAR_KM, GROUND_WIDE_KM),
        'counts': {'ores': len(ores), 'spots': len(spots)}}),
        'ores': sort_map(ores), 'spots': sort_map(spots), 'systems': systems}

    # ---- mining modules per ore (plan T544): read and checked before anything is written
    mining_doc = {'_meta': meta(game, 'mining', {'lookup': MINING_LOOKUP, 'counts': {}})}
    mining_doc.update(mining_or_exit(game, ore_doc['ores'], hand['mining']))
    mining_doc['_meta']['counts'] = {'modules': len(mining_doc['modules']), 'ores': len(mining_doc['ores']),
                                     'ship_ores': sum(1 for v in mining_doc['ores'].values() if v['mode'] == 'ship')}
    hand_keys['mining'] = set()

    # ---- salvage: what the same presets place for salvage, and its readings per spot
    salvage, unknown_groups, salvage_counts = build_salvage(game, ore_extra['salvage'], ore_extra['salvage_clusters'],
                                                            ore_doc['spots'])
    salvage_doc = {'_meta': meta(game, 'salvage', {
        'lookup': 'pieces.<entity class> is one thing the mining placement presets put out for salvage, with '
                  'its scan value (`signature`, slot 4 of the class\'s radar signatures) [game]. `kind` comes '
                  'from the game\'s group names: Salvage_BrokenShips_* is a hull piece; Salvage_FreshDerelicts '
                  'is a scrap field when it clusters, else a derelict (`name` is its class name in words). '
                  'spots.<ores.json spot key>.readings lists what a ship\'s scanner can read there, ascending: '
                  'one row per derelict class, per hull-piece cluster size and per scrap class, with '
                  '`scan_min`..`scan_max` = signature x `min`..`max` pieces. That a group reads the sum of its '
                  'pieces is community knowledge [ref], not seen by this project. A hull piece or scrap whose '
                  'cluster preset\'s `clustering` (probabilityOfClustering as the record gives it, in '
                  '`clusters`; its scale is not stated) is under 100 also has a row at 1, the piece alone. '
                  'A spot with no salvage is not listed. `any` is the readings of every preset, for a place '
                  'with none. others.cargo_container: the one scan value every cargo container class carries '
                  '(entities under %s) and how many classes carry it.' % CARGO_FOLDER,
        'generated_by': 'dashboard/reference/build_reference.py (do not edit by hand; this table is all the '
                        'game\'s and has no hand file)',
        'unknown_groups': unknown_groups, 'counts': salvage_counts}),
        'pieces': salvage['pieces'], 'clusters': salvage['clusters'], 'spots': salvage['spots'],
        'any': salvage['any'], 'others': salvage['others']}

    # ---- refineries
    hf = hand['refineries']
    stations = hf.get('stations') or {}
    hand_keys['refineries'] = set(stations)
    ref_meta_extra = {'lookup': 'stations.<place>.yields.<ore> is a list of reports, newest first; `bonus` is '
                                'the yield modifier in percent shown on the refinery terminal. Every report '
                                'carries its date and source. `methods` comes from the game files.',
                      'counts': {'stations': len(stations)}}
    if hf.get('_sources'):
        ref_meta_extra['report_sources'] = hf['_sources']

    # ---- shops (needed by the refinery places and the prices)
    hs = hand['shops']
    shops = build_shops(game, ents, locs, hs)
    hand_keys['shops'] = set(hs.get('shops') or {})
    services = build_services(game, locs, shops, hs)
    n_tiles, tile_shops = starchitect_shops(game)
    if tile_shops:
        print('  shops: %d on Genesis ground tiles, which no table places yet: %s'
              % (len(tile_shops), ', '.join(tile_shops[:8])))
    n_unique = sum(1 for s in shops.values() if s.get('place'))
    n_shared = sum(1 for s in shops.values() if len(s.get('places') or []) > 1)
    shop_doc = {'_meta': meta(game, 'shops', {
        'lookup': 'Keys are shop names exactly as purchase and sale lines print them (shopName[<name>]); a name '
                  'with a "-<digits>" ending can also be looked up without it. `place` is set only when the game '
                  'puts that name at exactly one place; a name shared by several places (one shop template used '
                  'across a chain) has `place` null and lists them in `places`: take the place from the last '
                  'inventory location the log printed before the line. `kind`: commodity terminal, item shop, '
                  'refinery, rental, ship dealer, landing services or other, from the inventory type the game gives the shop '
                  '(`inventory`: COMMODITY or ITEM) and the rules in shops.hand.json. `name` is a display name: '
                  'a rule in shops.hand.json, else a shop franchise name from the game, else the name in words '
                  '(`name_src` ref: the name is UEX\'s, not in the game\'s text). `sells` is the kind of goods '
                  'players reported to UEX (read 2026-12-19, src ref; from its name alone where it has no `uex`), `where` the part of the place by place id, '
                  '`uex` what UEX calls the terminal. `services.<place id>`: what the star map lists there '
                  '(`amenities`, in the game\'s words), the largest `hangar` and `pad` in them, the `shops` placed '
                  'there, and hand-written `notes`, each with its source. The stock and its prices are in '
                  'stock.json (git-ignored).',
        'ground_tiles': {'containers': n_tiles, 'shops': tile_shops},
        'counts': {'services': len(services), 'shops': len(shops), 'one_place': n_unique, 'shared': n_shared,
                   'unplaced': len(shops) - n_unique - n_shared}}), 'shops': shops, 'services': services}

    # ---- refinery places: the Refinery amenity on the star map, and where a refinery shop is placed
    amen = refinery_places(game, locs)
    code_of_place = {}
    for code, p in sorted(locs.places.items()):
        code_of_place.setdefault(p['place'], code)
    with_shop = set(pl for k, s in shops.items() if s['kind'] == 'refinery' for pl in s['places'])
    rplaces = {}
    for pid in sorted(set(amen) | with_shop):
        code = code_of_place.get(pid)
        p = locs.places.get(code) if code else None
        if not p:
            continue
        rplaces[pid] = {'name': p['name'], 'short': p['short'], 'system': p['system'],
                        'amenity': pid in amen, 'refinery_shop': pid in with_shop, 'src': 'game'}
    ref_meta_extra['lookup'] += (' `places` lists every place with a refinery: `amenity` when its star-map record '
                                 'lists the Refinery amenity, `refinery_shop` when a refinery shop (shops.json, '
                                 'kind refinery) is placed there. `methods` carries only what the game holds: a '
                                 'speed and a yield grade and the descriptive text; the game files have no '
                                 'figure for the cost or the time of a method.')
    ref_meta_extra['counts']['places'] = len(rplaces)
    ref_doc = {'_meta': meta(game, 'refineries', ref_meta_extra), 'methods': build_methods(game),
               'places': rplaces, 'stations': sort_map(stations)}

    # ---- ships, and the player's fleet with one job each
    hsh = hand['ships']
    ships, fleet = assemble_ships(build_ships(game), hsh)
    op_records = operator_records(ships)
    ship_fits = fit_counts(ships, getattr(build_ships, 'no_fit', {}))
    hand_keys['ships'] = set(hsh.get('ships') or {})
    ship_doc = {'_meta': meta(game, 'ships', {
        'lookup': 'Keys are vehicle classes as the log prints them: the <CLASS> in \'<CLASS>_<id>\' (match without '
                  'regard to case if the exact key is missing). `cargo_scu` counts the cargo grid in 1.25 m '
                  'cells; `cargo_how` says where it came from (see `cargo_how_means`); null when the records do '
                  'not settle it. `variant` marks NPC, template and tutorial classes. `fleet` (from '
                  'ships.hand.json, src user) is the player\'s fleet: `job` is the one activity view a ship '
                  'stands for (mining, salvage, cargo, combat) or null for a ship with no single job. `fit` is where '
                  'the class\'s default loadout in the game\'s records puts its stock weapons and shields (not what '
                  'is fitted on a ship now, which is not known): lists of {size, n}, the largest size first, [] for '
                  'none. `guns` and `racks` are the guns (WeaponGun items of SubType Gun) and the missile racks '
                  '(MissileLauncher/MissileRack, and a ground vehicle\'s GroundVehicleMissileLauncher/'
                  'GroundVehicleMissileRack, by the rack\'s own size) on mounts outside every turret; a gun outside a '
                  'turret is taken as the pilot\'s [verify]. `turrets` holds what sits inside a turret, manned (its '
                  'record has a seat) or remote (it has an interaction link): `guns` and `racks` as above, and '
                  '`unlisted`, the number of items that are a turret or sit inside one, listed with nothing under '
                  'them, whose own default loadout holds guns (point-defense turrets, door guns): their guns are in '
                  'no list. Who fires a turret\'s weapons is not in the readable records. `shields` is every shield '
                  'generator, in a turret or not (a ground vehicle\'s has size 0). Rocket pods, bomb racks, mining '
                  'and salvage tools and everything under a carried vehicle are in none of them. A row without '
                  '`fit` has no default loadout, or a loadout the walk cannot read: an XML loadout, an item with no '
                  'record, a gun, rack or shield with no size, an item listed with nothing under it whose own '
                  'default loadout holds a gun, rack or shield (for a turret or an item inside one: a rack or '
                  'shield), or a loadout that nests deeper than the walk reads. `_meta.counts` has the rows with a '
                  '`fit` and, by reason, those without.',
        'cargo_how_means': CARGO_HOW,
        'operator_modes_means': OPERATOR_MODES_MEANS,
        'counts': {'ships': len(ships), 'fleet': len(fleet),
                   'operator_modes': sum(1 for v in ships.values() if isinstance(v, dict) and 'operator_modes' in v),
                   'operator_records': len(op_records), **ship_fits}}),
        'fleet': fleet, 'ships': ships, 'operator_records': op_records}
    print('  ships: %d with a stock fit, %d without (%s)'
          % (ship_fits['fit'], sum(ship_fits['no_fit'].values()),
             ', '.join('%s %d' % kv for kv in ship_fits['no_fit'].items()) or 'none'))

    # ---- the ship weapons' names (stage EN of plan T1049); no hand file
    weapons, weapons_left = build_ship_weapons(game)
    hand_keys['ship_weapons'] = set()
    weapon_kinds = defaultdict(int)
    for v in weapons.values():
        weapon_kinds[v['kind']] += 1
    weapon_doc = {'_meta': meta(game, 'ship_weapons', {
        'lookup': 'weapons.<class> is keyed by the weapon\'s entity class. The telemetry stream\'s weapons list names a '
                  'weapon by its class with an entity id behind it (<class>_<digits>): look the name up as it is, then '
                  'without that id, and take no other guess from it. `name` is the name the game shows, `size` the '
                  'record\'s size, `kind` what its type makes it: gun, rocket pod, missile rack, bomb rack, mining '
                  'laser, salvage head, tractor beam, towing beam, EMP or quantum interdiction. Classes that share a '
                  'name are each their own entry, among them ones no player can fit (a turret\'s own gun, a Vanduul '
                  'ship\'s). `_meta.left_out` has the classes typed as a weapon with no entry, each with its reason '
                  '(`left_out_means`). The arm a tool sits on is no weapon and in neither.',
        'generated_by': 'dashboard/reference/build_reference.py (do not edit by hand; this table is all the '
                        'game\'s and has no hand file)',
        'left_out_means': WEAPON_LEFT_OUT, 'left_out': weapons_left,
        'counts': {'weapons': len(weapons), 'kinds': dict(sorted(weapon_kinds.items(), key=lambda kv: (-kv[1], kv[0]))),
                   'left_out': len(weapons_left)}}), 'weapons': weapons}
    print('  ship weapons: %d (%s), %d left out' % (len(weapons), ', '.join(
        '%s %d' % kv for kv in weapon_doc['_meta']['counts']['kinds'].items()), len(weapons_left)))

    # ---- day and night (plans T1108, T1144): the start angles are the hand file's; the ground of each place (plan T1150)
    def body_place(e):
        rec = locs.by_guid.get(e['smr']) if e['smr'] else None
        return loc_entries.get(rec['code']) if rec else None

    pieces = {}
    daylight, day_spots, no_day = build_daylight(game, locs, body_place, hand['daylight'].get('starts') or {},
                                                 {v['body'] for v in on_ground.values()}, pieces)
    grounds, no_land = build_grounds(game, daylight, day_spots, pieces, on_ground.values())
    del pieces                          # about 20 MB
    n_spots = sum(len(v) for v in day_spots.values())
    hand_keys['daylight'] = set()
    day_doc = {'_meta': meta(game, 'daylight', {
        'lookup': 'bodies.<place> is keyed by the body\'s place id of locations.json. `hours`: one turn. `star_lon`, '
                  '`star_lat`: the direction from the body to the star\'s light in the system\'s frame, in degrees; '
                  'these three are the game\'s. `start_deg`: the angle of the body\'s longitude 0 at '
                  '2020-01-01T00:00:00Z, in degrees; `err_min`: how far off it may be, in minutes; `start_from`: its '
                  'source; `checked_change`: the build it was last checked on by us, null where it never was; these four '
                  'are daylight.hand.json\'s. '
                  'At t seconds after that moment the sun\'s hour angle at longitude lon is star_lon - start_deg - '
                  '360 * t / (3600 * hours) - lon: 0 at noon, falling with time. `places.<body>.<place>`, by the place '
                  'ids of locations.json: where each landing zone and outpost on the body\'s ground stands, [x, y, z] in '
                  'whole meters from its center in its own frame (so lon is atan2(y, x)); on the ground: within %d km of '
                  'the median distance of the body\'s own places from its center. A body whose places have `local` in '
                  'locations.json (Nyx I) has no entry there. `_meta.left_out` has the bodies with no row, each with '
                  'its reason. The next four, by the same ids, are the ground within %d m of a place, worked out from the '
                  'planet\'s own files (a place with none is in none of them). `lands.<body>.<place>`: one plain word for it: '
                  '%s; `bodies.<body>.land`: that word where every one of the body\'s places has the same. `mixed.<body>`: '
                  'the places where that word is on under %d %% of the ground, or where the one figure not in the files read '
                  'could change it. `trees.<body>`: the places that are no forest and have trees standing scattered on them, '
                  'a petrified trunk too. `trees_fit.<body>`, Nyx I\'s outposts that are no forest: trees can grow there, by '
                  'the rain, the warmth and the height its tall trees live in; whether trees stand there is not known. '
                  '`_meta.left_out_land` has the bodies with a row and none of these four, each with its reason.'
                  % (DAY_GROUND_M / 1000, LAND_RING_M[1], ', '.join(sorted(LAND_WORDS)), 100 * LAND_SHARE),
        'left_out': sort_map(no_day), 'left_out_land': sort_map(no_land),
        'counts': {'bodies': len(daylight), 'places': n_spots}}),
        'bodies': sort_map(daylight), 'places': sort_map(day_spots), **grounds}
    print('  daylight: %d bodies, %d places%s' % (len(daylight), n_spots, '; left out: ' + ', '.join(
        '%s (%s)' % kv for kv in sorted(no_day.items())) if no_day else ''))
    print('  grounds: %d places with a word, %d mixed, trees at %d, trees can grow at %d%s' % (
        *(sum(map(len, grounds[k].values())) for k in ('lands', 'mixed', 'trees', 'trees_fit')),
        '; left out: ' + ', '.join('%s (%s)' % kv for kv in sorted(no_land.items())) if no_land else ''))

    # ---- the law table (stage FW2d): every crime and jurisdiction the game defines; no hand file
    infractions, jurisdictions, law_counts = build_law(game)
    hand_keys['law'] = set()
    law_doc = {'_meta': meta(game, 'law', {
        'lookup': 'infractions.<crime> is keyed by the crime\'s English name as the game\'s text has it, the name a '
                  '"Crime Committed: <name>" notice prints: `felony` from the record\'s isFelony (null where it is not '
                  'set), `fine_x` its escalatedPaymentFineMultiplier, by that name the multiplier of an escalated '
                  'fine, `lifetime` its lifetime as the record gives it, in a unit neither the records nor the '
                  'game\'s text name (168 on 40 of the 43 records: a week if it is hours [verify]), each null where '
                  'the record has none, and `record` the InfractionDefinition. Records that share an English name '
                  'are one entry with `record` null, each of them in `same_name` ({record, felony, fine_x, '
                  'lifetime}), and a figure they disagree on null. jurisdictions.<name> is keyed by the name an '
                  '"Entered <name> Jurisdiction" notice prints (inferred: not seen in a log): `enforces` the crimes '
                  'its own record lists (sorted), `parent` its parentJurisdiction by name and `respects_parent` its '
                  'respectsParentJurisdictionLaws, so the crimes of a parent it respects apply too ([verify]); '
                  'per-jurisdiction parameter overrides are not kept, only counted by field in '
                  '`_meta.counts.overrides`. Every value is the game\'s; no figure is entered by hand.',
        'generated_by': 'dashboard/reference/build_reference.py (do not edit by hand; this table is all the '
                        'game\'s and has no hand file)',
        'counts': law_counts}), 'infractions': infractions, 'jurisdictions': jurisdictions}
    print('  law: %(infractions)d crimes from %(records)d records (%(same_name)d names shared), '
          '%(jurisdictions)d jurisdictions' % law_counts)

    # ---- contract kinds
    hct = hand['contracts']
    brief_src = {}
    contracts, gens, titles, title_pats, mtypes, skipped, check = build_contracts(game, hct, brief_src)
    hand_keys['contracts'] = set()
    con_doc = {'_meta': meta(game, 'contracts', {
        'lookup': 'From a mission marker line (generator name [<G>], contract [<C>]) and the notice title, the '
                  'first of these that answers gives kind, view and setting: (1) contracts[C]; if C is missing '
                  'and ends in "_<n>", contracts[<C without it>] when that entry has subs > n (sub-contracts are '
                  'logged as <name>_<index>, from 0); if the entry has `also` and G is one of those generators, '
                  'that one; (2) generators[G] when it has a `view` (all its contracts agree); (3) titles[title], '
                  'then the first title_patterns regex that matches; (4) the first of `rules` whose pattern '
                  'matches C or G (in that order per rule); (5) kind "unknown", view "mission". Anything that '
                  'lands on (5) goes to data/unmapped.json. `setting`: foot, ship, vehicle or null (not settled); '
                  'for combat it comes from what the mission spawns (people only: foot; ships only: ship). '
                  '`types` names the game\'s mission types. `rules_check` is how the fallback rules alone do on '
                  'this build\'s contracts. contracts.<C>.filled: the titles the mobiGlas can show for this contract, A '
                  'to Z, where the record\'s own words fill at least one token of `title` (which stays as the record '
                  'has it): ~mission(Contractor|<tag>) is the string of that tag of the organization the contract\'s '
                  'Contractor property picks, ~mission(<name>) the texts of its StringHash property of that name. A '
                  'token the server fills (TargetName, Location, Destination, Ship, Objects, ClaimNumber) stays in it; '
                  'no `filled`: the title has no token with a word in the records. A sub-contract with a title of its '
                  'own is filled from that one. `offered`.<C>: where the contract is offered, a list of places: its record\'s '
                  'localities in the words of briefs.hand.json `localities` (a sub-contract\'s are its parent\'s); a contract '
                  'without one is not in it, '
                  'and a family\'s `offered` in briefs.json is the sorted union of its contracts\'.',
        'views': list(VIEWS), 'skipped': skipped, 'rules_check': check,
        'counts': {'contracts': len(contracts), 'generators': len(gens), 'titles': len(titles),
                   'title_patterns': len(title_pats), 'filled': sum('filled' in e for e in contracts.values())}}),
        'types': mtypes, 'generators': gens, 'titles': titles, 'title_patterns': title_pats,
        'rules': hct.get('rules') or [], 'contracts': contracts}
    print('  contracts: %d (%d generators); the fallback rules agree on %d, differ on %d, no rule %d'
          % (len(contracts), len(gens), check['same_view'], check['other_view'], check['no_rule']))

    # ---- the guild jobs on Nyx I (plan T1127): the words are the hand file's, the sites and their ratings the game's
    guild, stale_notes = guild_or_exit(game, ground_records, hand['guild_jobs'], contracts)
    hand_keys['guild_jobs'] = set()
    guild_doc = {'_meta': meta(game, 'guild_jobs', {
        'lookup': GUILD_LOOKUP, 'fire_from': hand['guild_jobs']['fire_from'], 'left_out': stale_notes,
        'counts': {'jobs': len(guild['jobs']), 'sites': len(guild['sites']),
                   'notes': sum('notes' in v for v in guild['sites'].values())}})}
    guild_doc.update(guild)
    print('  guild jobs: %(jobs)d jobs, %(sites)d hostile sites, notes at %(notes)d' % guild_doc['_meta']['counts'])

    # ---- briefs: what the records say about each contract
    hb = hand['briefs']
    hand_keys['briefs'] = set()
    bdoc, bcounts, left_out, con_doc['offered'] = build_briefs(game, hb, contracts, brief_src, res, loc_entries, set(ships))
    top_level = len(brief_src.get('entries') or [])
    bfails, bnotes = check_brief_counts(bcounts, hb.get('expect'), game.build['version'], top_level)
    brief_doc = {'_meta': meta(game, 'briefs', {
        'lookup': 'contracts.<C> has exactly the keys of contracts.json contracts. Its `family` is a key of `families`: '
                  '"<giver>/<shape id>/<setting or ->/<lawful, unlawful or ->", the giver through names.norm() word by '
                  'word joined by hyphens, "-" for no giver or no side of the law (null where the handler and the '
                  'template flag disagree). `shape` is a key of `shapes` (briefs.hand.json; "other" when none fits). '
                  '`rank` is [lowest, highest] step on the contract\'s own ladder (the handler\'s reputation scope; '
                  'a legacy haul\'s, the scope its requirement names), the family\'s `ladder` when its rows share '
                  'one (ladders.<key>.ranks, counted from 0, in rising standing as the records\' minReputation orders '
                  'them); skill, mental, risk and knowledge '
                  'are steps of scales.<name>, read as scales.<name>[step - 1]; `tier` is one of `tiers`. `expected` '
                  '(contractResults.timeToComplete) and `deadline` (MissionDeadline) are in a unit no record states: '
                  '_meta.units says it once known. A result (reputation, pay, items) counts where it pays on '
                  'Completed, a blueprint pool where it pays on Completed or InProgress (its missionResults flags, '
                  'one per option of the enum EMissionResult). `pay_kind` "calculated" means the server computes the '
                  'pay and `pay` is null; a family\'s `pay_kind` is the sorted list of its rows\' kinds. `rep` is the '
                  'amount paid on the contract\'s own ladder (the handler\'s faction and reputation scope), added '
                  'where the record holds two such results; amounts on other ladders are left out. A row has `board` '
                  'only when the contract is handed out at a contract board (5.0, all on Nyx I: `boards`), null or '
                  'absent otherwise: {kind: career (a guild\'s board) or notice, guild: a key of `guilds` or null, '
                  'reach: how far from the board the job lies (town, region, planet, system), mobiglas: true when the '
                  'record does not hide it in the mobiGlas, so a false one can only be taken at the board, people: '
                  'whose site the job picks (outlaws, not outlaws, neutral) or null, size: the site sizes it asks for '
                  'or null, where: open, indoors, mixed (briefs.hand.json `boards.where`) or null}; and `guild` only '
                  'when it asks for or pays a guild\'s own standing: {key, rank: the lowest step of '
                  'guilds.<key>.ranks it asks for, null for none, rep: the guild standing it pays on Completed}. A '
                  'board\'s contract with no system of its own is in `boards.system`. A family\'s `board` and `guild` '
                  'sum these up (null with none). ladders.<key>.from and guilds.<key>.from are the standing each rank '
                  'starts at; guilds.<key>.opens counts, per rank, the contracts that rank opens. `blueprints` is a '
                  'list of {pool, size, chance} in the records\' order, null with none; a family\'s is {pools: the '
                  'different pools over its rows, chance: [lowest, highest] over every entry}. `marks` and '
                  '`do_not_harm` are null when the record gives none of their parts. A sub-contract row (`sub_of`) is '
                  'its parent\'s row whole; `legacy` marks a Covalex haul read from its mission broker entry. A '
                  'family\'s figures are [lowest, highest] over its rows, null when none has the figure; its flags are '
                  '"all", "some" or "none" over the rows that carry the field, null when none does. In every row and '
                  'family a null means the record does not say. A row\'s `encounter` is a key of `encounters` (each '
                  'different encounter written once there, under \"e\" and the first 10 hex digits of the SHA-1 of its JSON '
                  'with sorted keys, so a key stays from build to build), null when the contract spawns neither ships nor '
                  'people; a sub row carries its parent\'s. An encounter is read from the contract\'s ShipSpawnDescriptions '
                  'and NPCSpawnDescriptions properties, layered as every property is: `groups` the first 6 ship groups with '
                  'a slot, each {name, ships: [least, most] (per slot the least and the most concurrentAmount among its '
                  'options, added over the slots), faction and class: the words of the AI/Faction and AI/Ship/CombatClass '
                  'tags (class in the scale\'s order), skill: [lowest, highest] HumanPilot<nn>}, null where the records give '
                  'none; `groups_more` the rest; `people` {groups, most: no more than this many people come from the '
                  'contract\'s own groups over its whole course (per group the largest maxSpawns among its options, '
                  'added), at_once: no more than this many of them alive at one time (the same with '
                  'maxConcurrentSpawns), factions: the AI/Faction words of their character tags}; both count people, '
                  'the group sizes (how many arrive together) are in neither, and a figure is a whole number from 0 up; '
                  'an option whose own figures contradict each other (maxConcurrentSpawns above maxSpawns, or a '
                  'minGroupSize of 1 or more above either) gives none, and a total with an option that gives none is '
                  'null, so where both stand at_once is never above most ([verify]: read from the records\' own group '
                  'names, not from the spawner). `classes` (only beside `classes_src` \"tags, unverified\", and only when '
                  'one kept group has a list) is a list beside `groups`, one entry per kept group: the sorted union of '
                  'the ship classes (ships.json keys) its options resolve to, at most 12, else null, never an empty '
                  'list. An option resolves to the classes whose entity tags hold every selecting tag (a positive tag '
                  'outside the five families AI/CargoManifest, AI/Ship/SpawnFlags, AI/Spawning/Identifier, '
                  'AI/SkillDefinitions and AI/CrewManifest, which select nothing) and none of its negative tags (the '
                  'same five ignored); it does not resolve when it has no selecting tag, when a selecting tag is carried '
                  'by no class, or when no class fits, and a group with such an option is null (`_meta.read` counts '
                  'each). An assumption kept for check K14, not a fact ([verify]); the '
                  'spawner\'s rule is not in the client\'s files, and no view reads it. A row\'s `sites` is the sorted union of the `sites` '
                  'its mission-location searches pick (ruling U48) (a MissionLocationTemplate by its short record name), for a contract that '
                  'spawns people and no ships; null for every other contract and where the search picks none '
                  '(`_meta.counts.no_site_list` counts those among the top-level contracts). A site\'s `where` is '
                  '"indoors" from a type tag of briefs.hand.json `interior_tags` (`where_src` "type tag") or "open", '
                  '"indoors" or "mixed" (open ground and an enclosed part of the place\'s own: shown "Partly indoors") '
                  'from a hand entry (`where_src` "hand"), else null: "surface" is not "in the open". Its `own` '
                  'is null with no spawn groups of its own, else {groups, factions: {the Faction record\'s short name, '
                  'or "?" where a group\'s faction does not resolve: groups}, not_hostile: true when any group\'s '
                  'faction is not Hostile by default, false when every one is, else null}; a group\'s faction is its '
                  'factionOverride, else the one faction of every entity class its character tags pick. No site marks '
                  'its people as allies. A family\'s `site` (null with no such contract): {sites, indoors, mixed, '
                  'open, own_not_hostile, no_list} over the different sites of its contracts\' lists, no_list its rows '
                  '(sub rows included) with a null list. `_meta.read` holds the counts over every released top-level contract (an unnamed '
                  'one and a name under two generators included) that briefs.hand.json `expect` is checked against, '
                  'among them what was left out: rep_other_ladder, rep_other_outcome and rep_other_calculated '
                  '(reputation on another ladder, on another outcome or none, and calculated reputation, which holds '
                  'no amount), item_other_outcome, blueprint_other_outcome, pay_no_outcome (a pay result on no '
                  'counted outcome and no other pay), max_box_no_haul (a box size with no order and no route), '
                  'rank_off_ladder and orders_unknown.',
        'units': hb.get('units') or {'expected': None, 'deadline': None},
        'counts': {'rows': len(bdoc['contracts']), 'top_level': top_level,
                   'legacy': sum(1 for e in brief_src.get('entries') or [] if e['be'] is not None),
                   'sub_rows': sum(1 for e in contracts.values() if e.get('sub_of')),
                   'also': sum(1 for e in contracts.values() if e.get('also')), 'families': len(bdoc['families']),
                   'lawful_disagree': bcounts.get('lawful_disagree', 0),
                   'other_shapes': (bcounts.get('shapes') or {}).get('other', 0),
                   'localities_left_out': len(left_out), 'no_site_list': bcounts.get('no_site_list', 0)},
        'read': bcounts})}
    brief_doc.update(bdoc)
    print('  briefs: %d rows, %d families, %d top-level contracts%s'
          % (len(bdoc['contracts']), len(bdoc['families']), top_level,
             ('; localities left out: ' + ', '.join(left_out)) if left_out else ''))
    for n in bnotes:
        print('  briefs (another build than briefs.hand.json expect): ' + n)
    if bfails:
        print('\nNOT WRITTEN - briefs.json does not give the counts briefs.hand.json expects on this build:')
        for f in bfails:
            print('  ' + f)
        game.close()
        return 3

    # ---- prices (UEX snapshot on disk, never fetched here; the output is git-ignored)
    snap = load_uex()
    price_doc = None
    if snap is None:
        print('  prices: no UEX snapshot in %s; prices.json not built' % ' or '.join(str(d) for d in UEX_DIRS))
    else:
        commodities, pterms, pcounts = build_prices(loc_entries, res, shops, snap)
        pm = meta(game, 'prices', {
            'lookup': 'commodities.<game English name>.rows: one per terminal that buys or sells it: `buy` is what '
                      'the terminal charges, `sell` what it pays, both aUEC per SCU, null when it does not trade that '
                      'way; `date` is the day UEX last updated the row; `place` is a place id from locations.json '
                      '(null when the terminal could not be matched). terminals.<id> gives the terminal\'s name, '
                      'place and, when exactly one shop of the same kind is at that place, the shop name in '
                      'shops.json. Every figure is crowd-reported (src ref): show its date.',
            'source': 'UEX Corp API 2.0 (api.uexcorp.space): /commodities_prices_all and /terminals',
            'fetched': snap['fetched_prices'], 'why_not_in_git': PRICES_WHY, 'counts': pcounts})
        pm['inputs'] = inputs_hash([snap['dir'] / fn for fn in UEX_FILES.values()])
        price_doc = {'_meta': pm, 'terminals': pterms, 'commodities': commodities}
        print('  prices: %d commodities, %d rows, %d terminals (%d without a place) from %s'
              % (pcounts['commodities'], pcounts['rows'], pcounts['terminals'], pcounts['terminals_without_place'],
                 snap['dir']))

    stock_doc = stock_table(game, loc_entries, shops)

    # ---- controls per operator mode, worded from the card tables in tools/regen_cards.py
    hc = hand['controls']
    ctl_modes = build_controls(hc)
    hand_keys['controls'] = set(ctl_modes)
    ctl_doc = {'_meta': meta(game, 'controls', {
        'lookup': 'modes.<mode>.items is the strip of controls a view shows, in order. `where` is the physical '
                  'control, `text` the card wording (joined with " · " when one item is several controls), '
                  '`parts` the card row behind each control. Each part\'s `actions` lists the [actionmap, action] '
                  'pairs its `text` describes, in the rig row\'s order, from dashboard/web/rig/rig.json: the row\'s '
                  'actions of the part the wording was taken from (the mode\'s card variant where the row has one, '
                  'else the primary job, a game default left live on the control included; for a `press` item, '
                  'that tap or hold job\'s); [] for an unbound control. `status`: flown (confirmed in a ship), '
                  'unverified (bound, not yet confirmed in a ship), trial (the docs call it a trial); no status '
                  'means the docs raise no doubt. Source: the card tables in tools/regen_cards.py, the rig '
                  'reference and AGENTS.md sections 4 to 6; the selection is in controls.hand.json.',
        'cards': 'tools/regen_cards.py', 'rig': 'dashboard/web/rig/rig.json',
        'counts': {'modes': len(ctl_modes)}}), 'modes': ctl_modes}

    docs = {'locations': loc_doc, 'resources': res_doc, 'ores': ore_doc, 'salvage': salvage_doc, 'refineries': ref_doc,
            'controls': ctl_doc, 'ships': ship_doc, 'contracts': con_doc, 'shops': shop_doc, 'briefs': brief_doc,
            'law': law_doc, 'mining': mining_doc, 'ship_weapons': weapon_doc, 'daylight': day_doc,
            'guild_jobs': guild_doc}
    if price_doc is not None:
        docs['prices'] = price_doc
    if stock_doc is not None:
        docs['stock'] = stock_doc
    for name, doc in docs.items():
        doc['_meta']['hand_keys'] = sorted(hand_keys.get(name, set()))
    loc_doc['_meta']['hand_patterns'] = sorted(p['prefix'] for p in hl.get('patterns') or [])
    print('  locations: %d entries (%d ambiguous entity names left out), %d patterns'
          % (len(loc_entries), len(locs.skipped_ambiguous), len(patterns)))
    print('  resources: %d   ores: %d   spots: %d   refinery stations: %d'
          % (len(res), len(ores), len(spots), len(stations)))
    print('  salvage: %(pieces)d pieces from %(presets)d presets, readings at %(spots)d spots, '
          '%(no_signature)d without a scan value' % salvage_counts)
    if unplaced:
        print('  preset containers not placed in this build\'s hierarchy: %s'
              % ', '.join('%s (%s)' % (p.rsplit('\\', 1)[-1], '/'.join(v)) for p, v in unplaced))
    rc = write_outputs(game, docs, hand_keys, args.check, args.force)
    game.close()
    return rc


if __name__ == '__main__':
    sys.exit(main())
