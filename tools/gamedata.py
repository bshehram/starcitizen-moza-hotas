#!/usr/bin/env python3
"""gamedata.py - read Star Citizen's own control definitions straight out of Data.p4k.

The game ships its authoritative list of bindable actions as
    Data\\Libs\\Config\\defaultProfile.xml      (every action, its actionmap, its default bindings)
    Data\\Localization\\english\\global.ini     (the in-game labels / descriptions)
packed inside the ~160 GB Data.p4k. This tool reads just those two entries (read-only, about a
second: the archive is opened with full sharing, its directory read in pieces) and does three jobs:

  catalog   Regenerate reference/SC_KEYBINDS_DATABASE_v<major.minor>.md - every bindable action
              grouped by its TRUE actionmap, with label, description and default bindings.
              Older SC_/STARBINDER_ snapshots in reference/ are removed.

  check       Pre-flight MOZA.xml against the installed build, no game launch needed:
                UNKNOWN    action name does not exist in this build        (binding is dead)
                WRONG-MAP  action exists, but not in that actionmap        (game drops it)
                MULTI-BIND action has more than one <rebind>. The game keeps ONE joystick
                           binding per action and the last listed wins, so the others are lost.
                GHOST      a game-default joystick binding the profile does not override.
                           Defaults land on joystick 1 (js1), so a ghost on a button the
                           profile also uses fires BOTH actions.
                STRAY-PROFILE  another control-profile .xml somewhere under the mappings
                           folder. The game lists every one it finds, in subfolders too, so a
                           copy of the profile shows up in its menu as a second "MOZA (1)".
                           Printed only when one is found.
              Exit code is non-zero if any UNKNOWN / WRONG-MAP / MULTI-BIND / STRAY-PROFILE
              is found.

  actions     Write dashboard/data/rig/actions.json: every action of the game, grouped as the
              game's Keybindings menu groups them, each marked bound (and to which control of
              the rig), not bound, cleared, or with the game's joystick default still live, and
              for ship groups the controls with room for one more. The dashboard's service is to
              run it at start-up when its inputs changed (the actions list's stage B); the schema
              is in dashboard/RIG.md.
              --check builds in memory and writes nothing (exit 10 when the file would change).
              Exit codes from 10 up, listed in dashboard/RIG.md.

Usage (from the project root):
    python tools/gamedata.py check
    python tools/gamedata.py catalog
    python tools/gamedata.py actions [--check] [--rig <rig.json>] [--out <file>] [--saved <actionmaps.xml>]
                                     [--time-limit <s>]
    python tools/gamedata.py check --p4k "D:\\...\\LIVE\\Data.p4k" --mapping MOZA.xml

Data.p4k: --p4k, else in the LIVE folder the SCDASH_LIVE variable names, else in the game this repo
sits in (the one rule of these tools: "where the game is", below).

Requires Python 3 and a zstd decoder: Python 3.14+ has one built in; on older Pythons run
    python -m pip install zstandard
"""
import argparse
import ast
import datetime
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # ...\controls\mappings


# --------------------------------------------------------------------------- where the game is
# The one rule of every tool in this folder (T1158, Dec 25, 2026), here and not in a module of its own because
# this file has to run alone (the dashboard's tests copy it so). In this order:
#   1. the tool's own flag (--p4k; --saved here, --profile in validate_actionmaps.py), which the tool reads itself;
#   2. the SCDASH_LIVE environment variable, the game's LIVE folder: the dashboard and the force feedback service
#      read the same one, so a copy of the repo kept anywhere is told once;
#   3. the repo's own place, when it is the game's mappings folder: <LIVE>/user/client/0/controls/mappings.
# The variable is taken as it is given, also when no such folder exists: not_found() then says whose path it was.
# The place is told by the names of the folders above the repo, so a clone or a worktree anywhere else finds
# nothing, where until then a Data.p4k five folders up was named. The dashboard's own rule (`live_folder` in
# dashboard/scdash/config.py) reads `live` in its config.json first, then the same two.
LIVE_ENV = 'SCDASH_LIVE'
PLACE = ('controls', '0', 'client', 'user')            # the folders above the repo in the game, nearest first
SAVED_FILE = Path('Profiles', 'default', 'actionmaps.xml')      # the game's saved profile, under user/client/0
P4K_FLAG = '--p4k <path to Data.p4k>'


def repo_live(root=None):
    """The game's LIVE folder by the repo's own place, or None when the repo is not in a game."""
    up = list((ROOT if root is None else Path(root)).parents)
    return up[4] if len(up) > 4 and tuple(p.name.lower() for p in up[:4]) == PLACE else None


def live_folder():
    """The game's LIVE folder: SCDASH_LIVE, else the repo's place, else None."""
    named = os.environ.get(LIVE_ENV)
    return Path(named) if named else repo_live()


def data_p4k():
    """The installed game's Data.p4k (it may not exist), or None when no LIVE folder is known."""
    live = live_folder()
    return live / 'Data.p4k' if live else None


def saved_profile():
    """The game's saved profile, <LIVE>/user/client/0/Profiles/default/actionmaps.xml (it may not
    exist), or None when no LIVE folder is known."""
    named = os.environ.get(LIVE_ENV)
    if named:
        return Path(named) / 'user' / 'client' / '0' / SAVED_FILE
    return ROOT.parents[1] / SAVED_FILE if repo_live() else None


def not_found(path, flag, what='Data.p4k'):
    """What to print when a file of the game is not there: what was looked for and where from, then
    both ways to name it. `path`: where the tool looked, None when nothing named a LIVE folder;
    `flag`: the tool's own flag with its value, as P4K_FLAG."""
    named = os.environ.get(LIVE_ENV)
    if path is None:
        why = ('%s not found: this copy of the repo is not in the game\'s mappings folder, and nothing says where '
               'the game is.' % what)
    elif named and Path(named) in Path(path).parents:
        why = '%s not found: %s (%s names that LIVE folder).' % (what, path, LIVE_ENV)
    else:
        why = '%s not found: %s.' % (what, path)
    return ('%s Pass %s, or set %s to the game\'s LIVE folder once for every tool (in PowerShell: '
            'setx %s "<your LIVE folder>", then open a new window).' % (why, flag, LIVE_ENV, LIVE_ENV))


LIVE = live_folder()                                   # None in a clone elsewhere with the variable not set
SAVED = saved_profile()
PROFILE_ENTRY = 'Data\\Libs\\Config\\defaultProfile.xml'
LABELS_ENTRY = 'Data\\Localization\\english\\global.ini'
ZSTD_MAGIC = b'\x28\xb5\x2f\xfd'
DEVICES = ('keyboard', 'mouse', 'joystick', 'gamepad')

# Bounds on what is read from the archive (the loader check, catalog and actions use). Nothing the
# archive says about itself is trusted for a size.
CD_CHUNK = 8 * 1024 * 1024          # the directory is read in pieces of at most this
CD_OVERLAP = 256 * 1024             # each piece is joined to this much of the one before: a directory
                                    # record (46 bytes, a name and an extra field of at most 64 KB each)
                                    # is then whole in one buffer wherever a piece ends
CD_MAX = 2 * 1024 ** 3              # a directory larger than this is an error (453.5 MiB in 4.10): a wrong end
                                    # record could otherwise send the walk through the whole 150 GB file
ENTRY_MAX = 64 * 1024 * 1024        # an entry packed or unpacked over this is an error (global.ini is 10.7 MB)
EOCD_TAIL = 70000                   # the end of the file searched for the end-of-directory records
MANIFEST_MAX = 1024 * 1024          # build_manifest.id is read up to this

# The actions command's exit codes. Python itself exits 1 (sys.exit("text"), an uncaught exception)
# and 2 (a missing script, an argparse error), so the builder's own start at 10.
EXIT_DIFFERS = 10                   # --check: the file would change
EXIT_NO_GAME = 11                   # Data.p4k missing or not readable, and no list to keep the game part of
EXIT_NO_ZSTD = 12                   # no zstd decoder
EXIT_NO_RIG = 13                    # rig.json missing or not schema 2
EXIT_NO_PROFILE = 14                # the profile could not be read
EXIT_CHANGED = 15                   # Data.p4k or build_manifest.id changed while it was read
EXIT_FAILED = 16                    # any other failure the builder caught (a damaged archive, an entry over a limit)
EXIT_TIME = 17                      # its own time limit was reached


class GameDataError(SystemExit):
    """A failure the loader or the builder reports in words, with the actions command's exit code.

    It is a SystemExit on purpose: raised and not caught, it ends the program exactly as the
    `sys.exit("text")` it replaced (the text on stderr, exit 1), so a tool that imports the loader
    (dashboard/reference/build_reference.py) sees no change."""

    def __init__(self, message, exit_code=EXIT_FAILED):
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code


# --------------------------------------------------------------------------- p4k reading
if sys.platform == 'win32':
    import ctypes
    import msvcrt
    from ctypes import wintypes

    # A private kernel32 instance, so setting argtypes here cannot disturb other ctypes users. The
    # method is dashboard/scdash/winutil.py open_shared(), copied: tools/ does not import the dashboard.
    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _CreateFileW = _kernel32.CreateFileW
    _CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _CreateFileW.restype = wintypes.HANDLE
    _CloseHandle = _kernel32.CloseHandle
    _CloseHandle.argtypes = [wintypes.HANDLE]
    _CloseHandle.restype = wintypes.BOOL
    _GENERIC_READ = 0x80000000
    _FILE_SHARE_ALL = 0x1 | 0x2 | 0x4          # read, write, delete
    _OPEN_EXISTING = 3
    _FILE_ATTRIBUTE_NORMAL = 0x80
    _INVALID_HANDLE = wintypes.HANDLE(-1).value
    _NOT_FOUND = (2, 3)                         # ERROR_FILE_NOT_FOUND, ERROR_PATH_NOT_FOUND


def open_shared(path):
    """Open `path` read-only in binary mode, sharing read, write and delete with other programs.

    A plain open() on Windows shares read and write but not delete, so while it is held the game's
    launcher could not delete, rename or swap the archive. Off Windows this is plain open(). Returns
    an unbuffered file object; close it as soon as the read is done. Raises FileNotFoundError when
    the file is missing, OSError otherwise."""
    if sys.platform != 'win32':
        return open(path, 'rb', buffering=0)
    handle = _CreateFileW(str(path), _GENERIC_READ, _FILE_SHARE_ALL, None, _OPEN_EXISTING,
                          _FILE_ATTRIBUTE_NORMAL, None)
    if handle == _INVALID_HANDLE or handle is None:
        err = ctypes.get_last_error()
        if err in _NOT_FOUND:
            raise FileNotFoundError(2, 'No such file', str(path))
        raise ctypes.WinError(err)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        _CloseHandle(handle)
        raise
    return os.fdopen(fd, 'rb', buffering=0)    # the descriptor owns the handle from here


def open_archive(p4k):
    """Data.p4k, opened so that it is in nobody's way (open_shared)."""
    return open_shared(p4k)


def _read(f, n):
    """Exactly n bytes from f's position, or fewer at the end of the file (an unbuffered file may
    return a short read)."""
    parts, left = [], n
    while left > 0:
        piece = f.read(left)
        if not piece:
            break
        parts.append(piece)
        left -= len(piece)
    return b''.join(parts)


def zstd_decompress(data, limit=None):
    """Unpack one zstd frame. With `limit` (only the bounded loader passes one) an output over it is
    an error and the frame is never unpacked further than that; without it, as it always was."""
    try:
        from compression import zstd                    # Python 3.14+
    except ImportError:
        zstd = None
    if zstd is not None:
        if limit is None:
            return zstd.ZstdDecompressor().decompress(data)
        try:
            out = zstd.ZstdDecompressor().decompress(data, max_length=limit + 1)
        except zstd.ZstdError as e:
            raise GameDataError('A zstd frame in Data.p4k does not decode: %s' % e)
        if len(out) > limit:
            raise GameDataError('A zstd frame in Data.p4k unpacks to more than %d bytes.' % limit)
        return out
    try:
        import zstandard
    except ImportError:
        raise GameDataError('No zstd decoder found. Run:  python -m pip install zstandard', EXIT_NO_ZSTD)
    if limit is None:
        return zstandard.ZstdDecompressor().decompressobj().decompress(data)
    parts, total = [], 0
    try:
        reader = zstandard.ZstdDecompressor().stream_reader(data)
        while True:
            piece = reader.read(1 << 20)
            if not piece:
                break
            total += len(piece)
            if total > limit:
                raise GameDataError('A zstd frame in Data.p4k unpacks to more than %d bytes.' % limit)
            parts.append(piece)
    except zstandard.ZstdError as e:
        raise GameDataError('A zstd frame in Data.p4k does not decode: %s' % e)
    return b''.join(parts)


def read_central_directory(f):
    """Data.p4k is a ZIP64 archive; return its central directory as one bytes blob (all of it: about
    454 MiB in 4.10). dashboard/reference/build_reference.py needs the whole directory; this tool's
    own loader walks it in pieces instead (find_entries)."""
    f.seek(0, os.SEEK_END)
    size = f.tell()
    tail_len = min(size, 70000)
    f.seek(size - tail_len)
    tail = f.read(tail_len)
    eocd = tail.rfind(b'PK\x05\x06')
    loc = tail.rfind(b'PK\x06\x07', 0, eocd) if eocd >= 0 else -1
    if loc < 0:
        raise GameDataError('Not a ZIP64 archive (no end-of-central-directory locator found).')
    f.seek(struct.unpack_from('<Q', tail, loc + 8)[0])
    rec = f.read(56)
    if rec[:4] != b'PK\x06\x06':
        raise GameDataError('ZIP64 end-of-central-directory record not found.')
    cd_size, cd_off = struct.unpack_from('<QQ', rec, 40)
    f.seek(cd_off)
    return f.read(cd_size)


def directory_bounds(f):
    """(offset, size) of the archive's central directory, checked to lie inside the file. Reads only
    the file's last EOCD_TAIL bytes and the 56-byte ZIP64 record."""
    f.seek(0, os.SEEK_END)
    size = f.tell()
    tail_len = min(size, EOCD_TAIL)
    f.seek(size - tail_len)
    tail = _read(f, tail_len)
    eocd = tail.rfind(b'PK\x05\x06')
    loc = tail.rfind(b'PK\x06\x07', 0, eocd) if eocd >= 0 else -1
    if loc < 0 or loc + 16 > len(tail):
        raise GameDataError('Not a ZIP64 archive (no end-of-central-directory locator found).')
    rec_off = struct.unpack_from('<Q', tail, loc + 8)[0]
    if rec_off + 56 > size:
        raise GameDataError('ZIP64 end-of-central-directory record not found.')
    f.seek(rec_off)
    rec = _read(f, 56)
    if len(rec) < 56 or rec[:4] != b'PK\x06\x06':
        raise GameDataError('ZIP64 end-of-central-directory record not found.')
    cd_size, cd_off = struct.unpack_from('<QQ', rec, 40)
    if cd_size > CD_MAX:
        raise GameDataError('The central directory of Data.p4k says it is %d bytes; the limit is %d.' % (cd_size, CD_MAX))
    if cd_size == 0 or cd_off + cd_size > rec_off:
        raise GameDataError('The central directory of Data.p4k (offset %d, %d bytes) lies outside the file.'
                            % (cd_off, cd_size))
    return cd_off, cd_size


def _record_in(buf, raw):
    """The whole directory record of the entry named `raw` in `buf` (header, name, extra field), or
    None when it is not whole in this buffer."""
    p = buf.find(raw)
    while p >= 0:
        hdr = p - 46
        if hdr >= 0 and buf[hdr:hdr + 4] == b'PK\x01\x02' and struct.unpack_from('<H', buf, hdr + 28)[0] == len(raw):
            end = p + len(raw) + struct.unpack_from('<H', buf, hdr + 30)[0]
            if end <= len(buf):
                return buf[hdr:end]
        p = buf.find(raw, p + 1)
    return None


def find_entries(f, names, chunk=None, overlap=None):
    """{name: its directory record} for each of `names`, walking the central directory in pieces of
    at most `chunk` bytes (CD_CHUNK), each joined to the last `overlap` bytes (CD_OVERLAP) of the
    piece before, and stopping when every name is found. The record is what read_entry() takes as
    its `cd`. A name not found is an error."""
    chunk = CD_CHUNK if chunk is None else chunk
    overlap = CD_OVERLAP if overlap is None else overlap
    cd_off, cd_size = directory_bounds(f)
    wanted = [(name, name.encode('utf-8')) for name in names]
    found = {}
    buf, pos, end = b'', cd_off, cd_off + cd_size
    while pos < end and len(found) < len(wanted):
        n = min(chunk, end - pos)
        f.seek(pos)
        piece = _read(f, n)
        if len(piece) != n:
            raise GameDataError('Data.p4k ends inside its central directory.')
        keep = buf[len(buf) - overlap:] if overlap > 0 else b''
        buf = keep + piece
        pos += n
        for name, raw in wanted:
            if name not in found:
                rec = _record_in(buf, raw)
                if rec is not None:
                    found[name] = rec
    for name in names:
        if name not in found:
            raise GameDataError('Entry not found in Data.p4k: %s' % name)
    return found


def read_entry(f, cd, name, limit=None):
    """Extract one named entry. Entries we need are zstd (method 100) or stored (method 0). `cd` is
    the central directory, or any part of it that holds the entry's whole record. With `limit` (only
    this tool's bounded loader passes one) an entry packed or unpacked over it, or one that ends
    past the file, is an error and is not read."""
    raw = name.encode('utf-8')
    pos = -1
    while True:
        pos = cd.find(raw, pos + 1)
        if pos < 0:
            raise GameDataError('Entry not found in Data.p4k: %s' % name)
        hdr = pos - 46
        if hdr >= 0 and cd[hdr:hdr + 4] == b'PK\x01\x02' and struct.unpack_from('<H', cd, hdr + 28)[0] == len(raw):
            break
    method = struct.unpack_from('<H', cd, hdr + 10)[0]
    csize, usize = struct.unpack_from('<II', cd, hdr + 20)
    elen = struct.unpack_from('<H', cd, hdr + 30)[0]
    lho = struct.unpack_from('<I', cd, hdr + 42)[0]
    extra = cd[pos + len(raw):pos + len(raw) + elen]
    p = 0
    while p + 4 <= len(extra):                          # ZIP64 extra field holds the real sizes/offset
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
    if limit is None:
        f.seek(lho)
        local = f.read(30)
        nlen, xlen = struct.unpack_from('<HH', local, 26)
        f.seek(lho + 30 + nlen + xlen)
        data = f.read(csize)
    else:
        if csize > limit or usize > limit:
            raise GameDataError('%s declares %d bytes packed and %d unpacked; the limit is %d.'
                                % (name, csize, usize, limit))
        f.seek(0, os.SEEK_END)
        size = f.tell()
        if lho + 30 > size:
            raise GameDataError('%s: its local header lies outside Data.p4k.' % name)
        f.seek(lho)
        local = _read(f, 30)
        if len(local) < 30:
            raise GameDataError('%s: Data.p4k ended inside its local header.' % name)
        nlen, xlen = struct.unpack_from('<HH', local, 26)
        start = lho + 30 + nlen + xlen
        if start + csize > size:
            raise GameDataError('%s: its data runs past the end of Data.p4k.' % name)
        f.seek(start)
        data = _read(f, csize)
        if len(data) != csize:
            raise GameDataError('%s: Data.p4k ended inside its data.' % name)
    if method == 0:
        out = data[:usize]
    elif method == 100:
        if data[:4] != ZSTD_MAGIC:
            raise GameDataError('%s is not plain zstd in this build (encrypted?) - this tool cannot read it.' % name)
        out = zstd_decompress(data) if limit is None else zstd_decompress(data, limit=limit)
    else:
        raise GameDataError('%s uses unsupported compression method %d.' % (name, method))
    # A zstd frame cut short unpacks without an error to what it holds (the decoder does not know the
    # frame was cut, and these frames carry no checksum): only the directory's size tells.
    if limit is not None and len(out) != usize:
        raise GameDataError('%s unpacks to %d bytes; the directory says %d.' % (name, len(out), usize))
    return out


def cryxml_to_tree(buf):
    """CryXmlB (CIG's binary XML) -> ElementTree root. Plain-text XML is passed through."""
    if buf[:7] != b'CryXmlB':
        return ET.fromstring(buf)
    (_flen, node_off, node_cnt, attr_off, attr_cnt, child_off, child_cnt,
     str_off, str_size) = struct.unpack_from('<9I', buf, 8)
    strtab = buf[str_off:str_off + str_size]

    def s(off):
        return strtab[off:strtab.find(b'\x00', off)].decode('utf-8', 'replace')

    attrs = [struct.unpack_from('<II', buf, attr_off + i * 8) for i in range(attr_cnt)]
    children = struct.unpack_from('<%di' % child_cnt, buf, child_off) if child_cnt else ()
    elems, kids = [], []
    for i in range(node_cnt):
        name_o, content_o, acnt, ccnt, _parent, first_attr, first_child, _res = struct.unpack_from(
            '<IIHHiiii', buf, node_off + i * 28)
        e = ET.Element(s(name_o), {s(attrs[k][0]): s(attrs[k][1]) for k in range(first_attr, first_attr + acnt)})
        e.text = s(content_o) or None
        elems.append(e)
        kids.append(children[first_child:first_child + ccnt])
    for e, ks in zip(elems, kids):
        for k in ks:
            e.append(elems[k])
    return elems[0]


def parse_labels(labels_raw):
    """global.ini's `key=value` lines as {key in lower case: value}."""
    labels = {}
    for line in labels_raw.decode('utf-8-sig', 'replace').splitlines():
        key, sep, val = line.partition('=')
        if sep:
            labels[key.split(',')[0].strip().lower()] = val.strip()
    return labels


def resolve_label(labels, key):
    """An action's or actionmap's UILabel / UIDescription as text, from parse_labels()'s dict. An
    `@key` is looked up in global.ini ('' when global.ini has no such line). A bare string that is a
    key of global.ini is looked up too: build 4.10.201.48085 writes three descriptions with no `@`,
    e.g. Docking (Initiate)'s `ui_CIToggleLandingSystem_DockDesc` = "Activate Docking Mode" [game].
    Any other string is returned as it is. Whether the game's own menu resolves a bare key is not
    known [verify]."""
    if not key:
        return ''
    if key.startswith('@'):
        return labels.get(key[1:].lower(), '')
    return labels.get(key.lower(), key)


def read_game_entries(f):
    """The two entries' bytes (defaultProfile.xml, global.ini), read with every bound."""
    found = find_entries(f, (PROFILE_ENTRY, LABELS_ENTRY))
    return (read_entry(f, found[PROFILE_ENTRY], PROFILE_ENTRY, limit=ENTRY_MAX),
            read_entry(f, found[LABELS_ENTRY], LABELS_ENTRY, limit=ENTRY_MAX))


def load_game_data(p4k):
    if p4k is None:
        raise GameDataError(not_found(None, P4K_FLAG), EXIT_NO_GAME)
    if not p4k.exists():
        raise GameDataError(not_found(p4k, P4K_FLAG), EXIT_NO_GAME)
    try:
        f = open_archive(p4k)
    except OSError as e:
        raise GameDataError('Data.p4k cannot be opened: %s' % e, EXIT_NO_GAME)
    with f:                                              # opened once, read, closed
        profile_raw, labels_raw = read_game_entries(f)
    return cryxml_to_tree(profile_raw), parse_labels(labels_raw)


def build_info(p4k):
    manifest = p4k.parent / 'build_manifest.id'
    try:
        d = json.loads(manifest.read_text(encoding='utf-8'))['Data']
    except (OSError, ValueError, KeyError):
        return {'short': 'unknown', 'long': 'unknown build (no build_manifest.id next to Data.p4k)'}
    m = re.search(r'(\d+\.\d+)', d.get('Branch', '')) or re.search(r'(\d+\.\d+)', d.get('Version', ''))
    return {
        'short': m.group(1) if m else 'unknown',
        'long': 'build %s, branch %s, change %s, built %s' % (
            d.get('Version', '?'), d.get('Branch', '?'), d.get('RequestedP4ChangeNum', '?'), d.get('BuildDateStamp', '?')),
    }


# --------------------------------------------------------------------------- model
def default_binds(action, dev):
    """Default inputs for one device: the attribute plus any <device> child elements."""
    out = []
    v = action.get(dev)
    if v and v.strip():
        out.append(v.strip())
    for ch in action.findall(dev):
        for node in [ch] + ch.findall('inputdata'):
            i = node.get('input')
            if i and i.strip():
                out.append(i.strip())
    return out


def stock_binds(action):
    """The game's stock keyboard, mouse and gamepad inputs of an action, each with the slot it was
    written in and its own activation mode: [[slot, input, mode or None], ...], slot 'keyboard',
    'mouse' or 'gamepad', in default_binds()' order (the attribute, then the child elements). A
    device child element can carry its own `activationMode` (19 gamepad and 2 keyboard elements in
    build 4.10.201.48085: v_ads_toggle is `tap` but `hold` on the gamepad); an <inputdata> of its
    own mode wins over its element's. A child's trigger flags without a mode (`onHold="1"`, 9
    gamepad elements in 4.10) are not read: they name no mode of the game's table."""
    out = []
    for slot in ('keyboard', 'mouse', 'gamepad'):
        v = action.get(slot)
        if v and v.strip():
            out.append([slot, v.strip(), None])
        for ch in action.findall(slot):
            own = (attr_any_case(ch, 'activationMode') or '').strip() or None
            for node in [ch] + ch.findall('inputdata'):
                i = node.get('input')
                if i and i.strip():
                    mode = own
                    if node is not ch:
                        mode = (attr_any_case(node, 'activationMode') or '').strip() or own
                    out.append([slot, i.strip(), mode])
    return out


def attr_any_case(action, name):
    """An attribute of an element, its name matched in any letter case: the game's file writes the
    activation mode as `activationMode` on most actions, `ActivationMode` on 21 and `activationmode`
    on one (build 4.10.201.48085). The exact spelling wins when an element has more than one."""
    value = action.get(name)
    if value is not None:
        return value
    low = name.lower()
    for key, value in action.attrib.items():
        if key.lower() == low:
            return value
    return None


def activation(action):
    """The game's stock activation mode of an action, as its file gives it: the mode's name, or,
    with no mode, its trigger flags joined ('press+release'), or '' for neither."""
    mode = attr_any_case(action, 'activationMode')
    if mode and mode.strip():
        return mode.strip()
    flags = [n[2:].lower() for n in ('onPress', 'onHold', 'onRelease') if (attr_any_case(action, n) or '').strip() == '1']
    return '+'.join(flags)


def has_trigger(action):
    """True when the game's file gives the action an activation mode or a trigger flag (`press` in
    the actions list). Only what the file says: an action without one is not shown to be one a
    button cannot fire."""
    return activation(action) != ''


# Stock inputs that are an axis, by the input's own name (a modifier before a '+' set aside). The
# joystick's and gamepad's names are axes only in their own attribute: on the keyboard 'x' is a key.
JS_AXES = re.compile(r'(x|y|z|rotx|roty|rotz|slider\d+)')
PAD_AXES = re.compile(r'thumb[lr][xy]')          # the sticks' axes; thumbl_left and the like are directions
MOUSE_AXES = re.compile(r'maxis_\w+')             # the game writes mouse inputs in `keyboard` too


def is_analog(action):
    """True when the action takes an analog value: it has an `optionGroup` (the game's own mark of an
    axis option), or one of its stock defaults is an axis. An action can also have a trigger
    (v_strafe_forward has both)."""
    if (attr_any_case(action, 'optionGroup') or '').strip():
        return True
    for dev, axes in (('joystick', JS_AXES), ('gamepad', PAD_AXES), ('keyboard', None), ('mouse', None)):
        for inp in default_binds(action, dev):
            name = inp.split('+')[-1].strip().lower()
            if MOUSE_AXES.fullmatch(name) or (axes is not None and axes.fullmatch(name)):
                return True
    return False


def game_maps(profile):
    """[(mapname, map_element, [action_element, ...]), ...] in game order."""
    return [(am.get('name'), am, am.findall('action')) for am in profile.findall('actionmap')]


JS_INPUT = re.compile(r'js\d+_')
CLEAR = re.compile(r'js\d+_\s*')
DEVICE_PREFIX = re.compile(r'(js|gp|kb|mo)\d+_')
PAD_CLEAR = re.compile(r'gp\d+_\s*')


def device_of(inp):
    """The device type a profile's input names by its prefix: 'js' (js<N>_), 'gp' (gp<N>_), 'kb'
    (kb<N>_) or 'mo' (mo<N>_), in lower case, <N> one or more digits, the input stripped first; None
    for anything else (empty, no prefix, an upper-case one). An action has one slot per device type
    (root CLAUDE.md §2.5), and a rebind fills the slot its prefix names (plan T790 §5.2)."""
    m = DEVICE_PREFIX.match((inp or '').strip())
    return m.group(1) if m else None


def pad_slot(rebinds):
    """What a profile puts in an action's gamepad slot: None when it has no gamepad rebind; else, for
    the last one, {'input': 'gp1_y', 'mode': 'press' or None} or {'cleared': True} when nothing but
    spaces follows the prefix. rebinds: the profile's [(input, mode), ...] for the action, or None."""
    pad = [(inp.strip(), mode) for inp, mode in rebinds or [] if device_of(inp) == 'gp']
    if not pad:
        return None
    inp, mode = pad[-1]
    if PAD_CLEAR.fullmatch(inp):
        return {'cleared': True}
    return {'input': inp, 'mode': (mode or '').strip() or None}


def profile_bindings(root):
    """A profile's bindings as written: {(actionmap, action): [(input, activationMode or None), ...]}
    in the file's order. An action named twice in one actionmap gets the rebinds of both; an
    <action> with no <rebind> gets an empty list."""
    out = {}
    for am in root.iter('actionmap'):
        for a in am.findall('action'):
            out.setdefault((am.get('name'), a.get('name')), []).extend(
                (r.get('input') or '', attr_any_case(r, 'activationMode')) for r in a.findall('rebind'))
    return out


def slot_state(js_defaults, rebinds):
    """The one place that decides what an action's joystick slot holds under a profile (`check`'s
    GHOST lines and the actions list both use it).

    js_defaults: the game's joystick defaults for the action (default_binds(action, 'joystick')).
    rebinds: the profile's [(input, mode), ...] for it, or None when the profile does not name it.

    The game keeps one joystick input per action: the last joystick <rebind> wins. A rebind to
    another device (kb1_, mo1_, gp1_) leaves the joystick slot as it was (one slot per device type,
    device_of(); the gamepad's is pad_slot()). A clear is a joystick
    prefix with nothing after it but spaces ("js1_ "). An <action> with no <rebind> leaves the
    action as the game has it. A game joystick default lands on joystick 1; with more than one, or
    one with a modifier, the first plain one is taken.

    Returns {'state': 'bound' | 'cleared' | 'stock' | 'unbound', and 'input' + 'mode' (bound),
    'live' (stock: the default as it lands on js1), 'cleared' (the removed default), 'slot_cleared'
    (unbound: the profile clears a slot the game gives no default), 'kinds': problems found
    ('multi-bind': two or more rebinds of one device type, two with no known prefix counting as one
    type; 'other-device': a rebind whose device is neither the joystick nor the gamepad, since
    MOZA.xml carries a gamepad block on purpose (plan T790 D5); 'extra-default')}."""
    rebinds = rebinds or []
    kinds = []
    devices = [device_of(inp) for inp, _mode in rebinds]
    if len(set(devices)) < len(devices):
        kinds.append('multi-bind')
    js = [(inp.strip(), mode) for inp, mode in rebinds if JS_INPUT.match(inp.strip())]
    if any(d not in ('js', 'gp') for d in devices):
        kinds.append('other-device')
    default = None
    if js_defaults:
        plain = [d for d in js_defaults if '+' not in d]
        default = 'js1_' + (plain[0] if plain else js_defaults[0].split('+')[-1])
        if len(js_defaults) > 1 or len(plain) < len(js_defaults):
            kinds.append('extra-default')
    out = {'kinds': kinds}
    if js:
        inp, mode = js[-1]
        if CLEAR.fullmatch(inp):
            if default:
                out.update(state='cleared', cleared=default)
            else:
                out.update(state='unbound', slot_cleared=True)
        else:
            out.update(state='bound', input=inp, mode=mode)
    elif default:
        out.update(state='stock', live=default)
    else:
        out.update(state='unbound')
    return out


def bound_inputs(bindings):
    """{input: ['map/action', ...]}: what the profile binds to each joystick input, in its order, as
    slot_state() decides it (a lost rebind of a multi-bind and a rebind to another device bind
    nothing on the stick)."""
    used = {}
    for key, rebinds in bindings.items():
        s = slot_state([], rebinds)
        if s['state'] == 'bound':
            used.setdefault(s['input'], []).append('%s/%s' % key)
    return used


# --------------------------------------------------------------------------- catalog
def cmd_catalog(args):
    profile, labels = load_game_data(args.p4k)
    info = build_info(args.p4k)

    def loc(key):
        return resolve_label(labels, key)

    def cell(text):
        return re.sub(r'\s+', ' ', (text or '').replace('\\n', ' ')).replace('|', '\\|').strip()

    def slug(text):
        return re.sub(r'-{2,}', '-', re.sub(r'[^a-z0-9 _-]', '', text.lower()).replace(' ', '-')).strip('-')

    maps = game_maps(profile)
    total = sum(len(a) for _, _, a in maps)
    out = [
        '# Star Citizen - Master Keybinding Reference (all bindable actions)',
        '',
        '> Every action the installed game build defines, grouped by its **actionmap** - the name that goes in',
        '> `<actionmap name="...">` in a profile XML. An action placed in any other actionmap is silently dropped.',
        '> **Source:** the game\'s own `Data\\Libs\\Config\\defaultProfile.xml` + English `global.ini`, read from `Data.p4k`.',
        '> **Game build:** Star Citizen Alpha **%s** (%s).' % (info['short'], info['long']),
        '> **Actions:** %d entries across %d actionmaps.' % (total, len(maps)),
        '>',
        '> `Action` is the internal name for `<action name="...">`. The default columns are what the game binds',
        '> out of the box; **joystick defaults apply to joystick 1 (`js1`)** and stay live under a custom profile',
        '> unless that profile rebinds or clears the action. Actions with no label are hidden from the in-game',
        '> Keybindings menu. Regenerate with `python tools/gamedata.py catalog`.',
        '',
        '## Contents',
        '',
    ]
    for name, am, actions in maps:
        title = cell(loc(am.get('UILabel')))
        out.append('- [`%s`](#%s)%s (%d)' % (name, slug(name), ' - ' + title if title else '', len(actions)))
    out.append('')
    for name, am, actions in maps:
        title = cell(loc(am.get('UILabel')))
        out += ['## %s' % name, '']
        if title:
            out += ['*In-game group: %s*' % title, '']
        out += ['| Action | In-Game Label | Description | Keyboard / Mouse | Joystick | Gamepad | Activation |',
                '| --- | --- | --- | --- | --- | --- | --- |']
        for a in actions:
            kbm = default_binds(a, 'keyboard') + default_binds(a, 'mouse')
            out.append('| `%s` | %s | %s | %s | %s | %s | %s |' % (
                a.get('name'),
                cell(loc(a.get('UILabel'))) or '-',
                cell(loc(a.get('UIDescription'))),
                cell(', '.join(kbm)), cell(', '.join(default_binds(a, 'joystick'))),
                cell(', '.join(default_binds(a, 'gamepad'))), activation(a)))
        out.append('')

    ref = ROOT / 'reference'
    target = ref / ('SC_KEYBINDS_DATABASE_v%s.md' % info['short'])
    target.write_text('\n'.join(out), encoding='utf-8', newline='\n')
    for old in list(ref.glob('SC_KEYBINDS_DATABASE_v*.md')) + list(ref.glob('STARBINDER_KEYBINDS_DATABASE_v*.md')):
        if old != target:
            print('Removing old snapshot: %s' % old.name)
            old.unlink()
    print('Wrote %s  (%d actions, %d actionmaps, %s)' % (target, total, len(maps), info['long']))
    return 0


# --------------------------------------------------------------------------- check
def stray_profiles(mapping):
    """Other control-profile files under the mappings folder (ROOT), as paths relative to it.

    The game's Control Profiles menu lists profile files from subfolders as well as from the
    mappings folder itself, and numbers a repeated name: on 2026-11-28 a before-copy of MOZA.xml
    five folders down appeared as "MOZA (1)" and went away when the copy lost its .xml name.
    Folders whose names start with a dot are skipped here because copies under one did not
    appear in the menu the same day; that the game skips them is an inference from that, not
    something read from the game.
    """
    try:
        own = mapping.resolve()
    except OSError:
        own = mapping
    found = []
    for folder, subfolders, files in os.walk(ROOT):
        subfolders[:] = sorted(d for d in subfolders if not d.startswith('.'))
        for name in sorted(files):
            if not name.lower().endswith('.xml'):
                continue
            path = Path(folder) / name
            try:
                if path.resolve() == own:
                    continue
                with open(path, 'rb') as f:
                    head = f.read(65536)
            except OSError:
                continue
            if b'<ActionMaps' in head:
                found.append(path.relative_to(ROOT).as_posix())
    return found


def cmd_check(args):
    profile, _labels = load_game_data(args.p4k)
    info = build_info(args.p4k)
    maps = game_maps(profile)
    where = {}                                           # action -> [maps it is defined in]
    in_map = {}                                          # (map, action) -> element
    for name, _am, actions in maps:
        for a in actions:
            where.setdefault(a.get('name'), []).append(name)
            in_map[(name, a.get('name'))] = a

    mroot = ET.parse(args.mapping).getroot()
    bindings = profile_bindings(mroot)                   # (map, action) -> [(input as written, mode), ...]
    used = bound_inputs(bindings)                        # js input -> ['map/action', ...]
    unknown, wrong, ok = [], [], 0
    for am in mroot.iter('actionmap'):
        for a in am.findall('action'):
            key = (am.get('name'), a.get('name'))
            if key[1] not in where:
                unknown.append(key)
            elif key not in in_map:
                wrong.append((key, where[key[1]]))
            else:
                ok += 1

    print('Game:    Star Citizen Alpha %s (%s)' % (info['short'], info['long']))
    print('Mapping: %s' % args.mapping)
    print('')
    # One slot per device type (root CLAUDE.md §2.5): a MULTI-BIND is two or more rebinds of one device
    # type, one line per such group, by the rule slot_state() uses (plan T790 §5.2).
    multi = []
    for key, rebinds in bindings.items():
        groups = {}
        for i, _mode in rebinds:
            groups.setdefault(device_of(i), []).append(i)
        multi += [(key, dev, inputs) for dev, inputs in groups.items() if len(inputs) > 1]
    # A rebind whose input has no known device prefix (device_of() is None: an upper-case or mistyped
    # prefix, an empty input, or no input attribute at all) fills no slot these tools read, so a typing
    # mistake there would pass silently (review T802 C1): an error line of its own, the input as written.
    bad_prefix = [((am.get('name'), a.get('name')), r.get('input'))
                  for am in mroot.iter('actionmap') for a in am.findall('action') for r in a.findall('rebind')
                  if device_of(r.get('input')) is None]
    pad = [(key, i, mode) for key, rebinds in bindings.items() for i, mode in rebinds if device_of(i) == 'gp']
    pad_parts = set()                                    # every token of every stock gamepad binding of the build
    for name, _am, actions in maps:
        for a in actions:
            for b in default_binds(a, 'gamepad'):
                pad_parts.update(b.split('+'))
    pad_bad = [(key, i, part) for key, i, _mode in pad if not PAD_CLEAR.fullmatch(i.strip())
               for part in i.strip()[len(DEVICE_PREFIX.match(i.strip()).group(0)):].split('+') if part not in pad_parts]
    print('OK: %d   UNKNOWN: %d   WRONG-MAP: %d   MULTI-BIND: %d' % (ok, len(unknown), len(wrong), len(multi)))
    for m, a in unknown:
        print('  UNKNOWN    %s / %s  - no such action in this build' % (m, a))
    for (m, a), i in bad_prefix:
        print('  BAD-PREFIX %s / %s  - %s: no known device prefix (js<N>_, gp<N>_, kb<N>_ or mo<N>_, in lower case)'
              % (m, a, 'no input attribute' if i is None else repr(i)))
    for (m, a), i, part in pad_bad:
        print('  PAD-INPUT %s / %s  - %r: no stock gamepad binding of this build uses %r' % (m, a, i, part))
    for (m, a), maps_ in wrong:
        print('  WRONG-MAP  %s / %s  - the game defines it in: %s' % (m, a, ', '.join(maps_)))
    for (m, a), dev, inputs in multi:
        print('  MULTI-BIND %s / %s  - %d %s rebinds (%s); the game keeps only the last'
              % (m, a, len(inputs), DEVICE_WORDS[dev], ', '.join(repr(i) for i in inputs)))
    strays = stray_profiles(args.mapping)
    for path in strays:
        print('  STRAY-PROFILE %s  - a second control profile under the mappings folder; the game '
              'lists it in its profile menu. Move it out or give it another extension.' % path)

    colliding, quiet = [], []
    for name, _am, actions in maps:
        for a in actions:
            js = default_binds(a, 'joystick')
            if slot_state(js, bindings.get((name, a.get('name'))))['state'] != 'stock':
                continue                                 # bound, cleared, or no joystick default
            for j in js:
                clash = used.get('js1_' + j.split('+')[-1], [])
                (colliding if clash else quiet).append((name, a.get('name'), j, activation(a), clash))
    print('')
    print('GHOST defaults on an input this profile also binds (both fire where both maps are active): %d' % len(colliding))
    for m, a, j, mode, clash in colliding:
        print('  js1_%-10s %s / %s (%s)  <->  %s' % (j, m, a, mode or '-', '; '.join(clash)))
    print('')
    print('Other un-overridden joystick defaults (input not otherwise used by this profile): %d' % len(quiet))
    for m, a, j, mode, _clash in quiet:
        print('  js1_%-10s %s / %s (%s)' % (j, m, a, mode or '-'))
    if pad:
        print('')
        print('Gamepad rebinds in this profile: %d' % len(pad))
        for line in pad_lines(pad, maps, in_map, bindings):
            print(line)
    return 1 if (unknown or wrong or multi or strays or pad_bad or bad_prefix) else 0


DEVICE_WORDS = {'js': 'joystick', 'gp': 'gamepad', 'kb': 'keyboard', 'mo': 'mouse', None: 'unknown-device'}
# The game's on-foot actionmaps, where a gamepad input of MOZA.xml's controller block may already do
# something (plan T790 §5.2); `check`'s "shares on foot:" lines read them.
ON_FOOT_MAPS = ('player', 'prone', 'tractor_beam', 'mining', 'incapacitated', 'zero_gravity_eva',
                'zero_gravity_traversal', 'player_choice', 'player_input_optical_tracking', 'player_emotes')


def pad_lines(pad, maps, in_map, bindings):
    """`check`'s gamepad section, one line per gamepad rebind in the profile's order: the input as
    written (a clear as `gp1_ (clear)`), the actionmap and action, the mode in force (the rebind's own,
    else the action's stock mode, '-' for none), and the action's own stock gamepad binding it replaces
    ('nothing' when blank; with a note when the action's element has no gamepad attribute and no
    <gamepad> child). Then, when another action of an on-foot actionmap has the same input in force on
    the gamepad (its gamepad rebind in this profile if it has one, else each of its stock gamepad
    inputs; inputs compared whole, after the prefix), a `shares on foot:` line. Information only."""
    in_force = {}                                        # input after the prefix -> ['map / action (mode)', ...]
    for name, _am, actions in maps:
        if name not in ON_FOOT_MAPS:
            continue
        for a in actions:
            mine = pad_slot(bindings.get((name, a.get('name'))))
            if mine is None:
                inputs, mode = default_binds(a, 'gamepad'), activation(a)
            elif mine.get('cleared'):
                continue
            else:
                inputs = [mine['input'][len(DEVICE_PREFIX.match(mine['input']).group(0)):]]
                mode = mine['mode'] or activation(a)
            for i in dict.fromkeys(inputs):
                in_force.setdefault(i, []).append(((name, a.get('name')), '%s / %s (%s)' % (name, a.get('name'), mode or '-')))
    out = []
    for (m, a), inp, mode in pad:
        written = inp.strip()
        el = in_map.get((m, a))
        if PAD_CLEAR.fullmatch(written):
            shown, rest = written + ' (clear)', None
        else:
            shown, rest = written, written[len(DEVICE_PREFIX.match(written).group(0)):]
        if el is None:
            mode_text, stock = (mode or '').strip() or '-', '? (not an action of this actionmap in this build)'
        else:
            mode_text = (mode or '').strip() or activation(el) or '-'
            stock = ', '.join(default_binds(el, 'gamepad')) or 'nothing'
            if el.get('gamepad') is None and not el.findall('gamepad'):
                stock += " (the game's file gives this action no gamepad slot)"
        out.append('  %-24s %s / %s (%s)  replaces stock: %s' % (shown, m, a, mode_text, stock))
        shares = [text for key, text in in_force.get(rest, []) if key != (m, a)] if rest is not None else []
        if shares:
            out.append('      shares on foot: %s' % '; '.join(shares))
    return out


# --------------------------------------------------------------------------- actions list
# The builder of dashboard/data/rig/actions.json (the schema is in
# dashboard/RIG.md). build_actions() is the pure core; cmd_actions() reads and writes.
ACTIONS_SCHEMA = 1
RIG_SCHEMA = 2

# Where each of the game's actionmaps belongs. It decides which part of the page's rail a group is
# in, how its rows are marked, and whether room is looked for; every named action is listed in all
# of them. An actionmap of the game in none of these is `new`: listed, tagged, and warned about.
SCOPE = {
    'ship': ['seat_general', 'spaceship_general', 'vehicle_mfd', 'spaceship_view', 'spaceship_movement',
             'spaceship_quantum', 'spaceship_docking', 'spaceship_targeting', 'spaceship_targeting_advanced',
             'spaceship_target_hailing', 'spaceship_radar', 'spaceship_scanning', 'spaceship_mining',
             'spaceship_salvage', 'spaceship_weapons', 'spaceship_missiles', 'spaceship_defensive',
             'spaceship_auto_weapons', 'spaceship_power', 'spaceship_hud', 'lights_controller',
             'vehicle_mobiglas', 'stopwatch', 'IFCS_controls'],
    'seat': ['turret_movement', 'turret_advanced', 'view_director_mode'],
    'off': ['player', 'prone', 'mapui', 'hacking', 'tractor_beam', 'mining', 'incapacitated', 'zero_gravity_eva',
            'zero_gravity_traversal', 'vehicle_general', 'vehicle_driver', 'debug', 'spectator', 'default',
            'ui_textfield', 'ui_notification', 'player_emotes', 'player_input_optical_tracking', 'player_choice',
            'flycam', 'character_customizer', 'RemoteRigidEntityController', 'server_renderer'],
}
SCOPES = [
    {'id': 'ship', 'name': 'In a ship'},
    {'id': 'seat', 'name': 'Other seats and cameras'},
    {'id': 'new', 'name': 'New in this build, not sorted yet'},
    {'id': 'off', 'name': 'On foot, ground, menus'},
]
STATES = {
    'bound': 'MOZA.xml binds it to an input of the rig.',
    'unbound': 'Nothing on the rig is bound to it: the game gives it no joystick default, and MOZA.xml '
               'does not name it or only keeps its joystick slot empty.',
    'stock': "MOZA.xml does not bind or clear it, and the game's own joystick default for it is still live "
             'on joystick 1 (the stick).',
    'cleared': "MOZA.xml removes the game's joystick default for it and binds nothing.",
}
SOURCES = {
    'game': 'Data.p4k of the installed build, read-only: Data\\Libs\\Config\\defaultProfile.xml (actions, their '
            'actionmaps, stock bindings, activation modes) and Data\\Localization\\english\\global.ini (names, '
            'descriptions).',
    'profile': 'MOZA.xml: what is bound to which input, what is cleared, and an activationMode it sets.',
    'rig': 'dashboard/web/rig/rig.json: which control carries an input, and what each control does in each '
           'operator mode ("unknown" where the docs do not say).',
    'scope': 'A table in the builder (SCOPE in tools/gamedata.py): which actionmaps belong to a ship, to other '
             'seats and cameras, and to on foot, ground vehicles and menus. The rig is used only in ships.',
    'saved': "The game's saved profile (Profiles\\default\\actionmaps.xml beside the controls folder), read-only: only "
             'its keyboard (kb1_), mouse (mo1_) and gamepad (gp1_) rebinds, the bindings the user changed in the '
             "game's Keybindings menu. Its joystick rebinds are not read here: the stick's side is MOZA.xml's.",
    'lists': 'dashboard/reference/keys.hand.json (typed by hand): which actionmaps each activity and context draws its '
             'list from, what comes first, what is left out and why, the words for an action the game gives no menu '
             "name, and the hand-held tools' classes. Everything else in `lists` is worked out from the game's files, "
             'MOZA.xml and the saved profile at each build.',
}
COUNT_KEYS = ('actions', 'named', 'listed', 'bound', 'unbound', 'stock', 'cleared', 'hidden', 'new')
PROBLEM_KINDS = ('unknown', 'wrong-map', 'multi-bind', 'no-row', 'other-device', 'extra-default', 'unchecked',
                 'saved-unread', 'saved-unknown', 'unworded-key', 'list-unknown', 'list-unworded', 'lists-unread',
                 'more')
LIST_KINDS = ('list-unknown', 'list-unworded', 'lists-unread')     # the lists' problems (plan T781 4.9)
HAND = ROOT / 'dashboard' / 'reference' / 'keys.hand.json'
HAND_MAX = 1024 * 1024             # a hand table larger than this is not read (4.10's is about 8 KB)
MOUSE_INPUT = re.compile(r'(mouse\d+|maxis_\w+|mwheel_\w+)')
SLOT_DEV = {'keyboard': 'kb', 'mouse': 'mouse', 'gamepad': 'pad', 'joystick': 'js'}
DEV_ORDER = ('kb', 'mouse', 'pad')
SAVED_MAX = 4 * 1024 * 1024        # a saved profile larger than this is not read (the game's is about 14 KB)
SAVED_TEXT_MAX = 100               # a saved rebind's input longer than this is not applied; a name or input of the
                                   # saved profile is cut to this in a problem (review T792 F2)
PROBLEMS_MAX = 100                 # problems of one kind from the saved profile's part listed at most, then a
                                   # counted {kind: 'more', of, count} (review T792 F2)
# A rebind's input in the saved profile: the device prefix (lower case, as the game writes it) names the slot.
SAVED_INPUT = re.compile(r'(kb|mo|gp|js)\d+_(.*)', re.S)
SAVED_SLOT = {'kb': 'keyboard', 'mo': 'mouse', 'gp': 'gamepad', 'js': 'joystick'}

# The words for a key (plan T781 4.3): the Xbox controller's names on the gamepad. key_parts() reads them.
MODIFIER_WORDS = {'lalt': 'Left Alt', 'ralt': 'Right Alt', 'lctrl': 'Left Ctrl', 'rctrl': 'Right Ctrl',
                  'lshift': 'Left Shift', 'rshift': 'Right Shift'}
KB_WORDS = {
    'space': 'Space', 'tab': 'Tab', 'enter': 'Enter', 'backspace': 'Backspace', 'escape': 'Esc',
    'up': 'Up arrow', 'down': 'Down arrow', 'left': 'Left arrow', 'right': 'Right arrow',
    'pgup': 'Page Up', 'pgdn': 'Page Down', 'home': 'Home', 'end': 'End', 'insert': 'Insert', 'delete': 'Delete',
    'comma': ',', 'period': '.', 'lbracket': '[', 'rbracket': ']', 'minus': '-', 'equals': '=', 'pause': 'Pause',
    'slash': '/',
    ']': ']',            # the game's file writes this key as the character itself too (build 4.10.201.48085)
    'np_add': 'Num +', 'np_subtract': 'Num -', 'np_multiply': 'Num *', 'np_divide': 'Num /', 'np_enter': 'Num Enter',
    'np_period': 'Num .',
}
KB_FUNCTION = re.compile(r'f([1-9]|1[0-2])')
KB_NUMPAD = re.compile(r'np_([0-9])')
KB_PLAIN = re.compile(r'[a-z0-9]')
MOUSE_WORDS = {
    'mouse1': 'Left mouse button', 'mouse2': 'Right mouse button', 'mouse3': 'Middle mouse button',
    'mouse4': 'Mouse button 4', 'mouse5': 'Mouse button 5', 'mouse1_2': 'Left + right mouse buttons',
    'mwheel_up': 'Mouse wheel up', 'mwheel_down': 'Mouse wheel down',
    'maxis_x': 'Mouse left / right', 'maxis_y': 'Mouse up / down', 'maxis_z': 'Mouse wheel',
}
PAD_WORDS = {
    'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'shoulderl': 'LB', 'shoulderr': 'RB',
    'triggerl_btn': 'LT', 'triggerr_btn': 'RT', 'triggerl_r_btn': 'LT + RT',
    'thumbl': 'Left stick press', 'thumbr': 'Right stick press',
    'thumblx': 'Left stick left / right', 'thumbly': 'Left stick up / down',
    'thumbrx': 'Right stick left / right', 'thumbry': 'Right stick up / down',
    'thumbl_up': 'Left stick up', 'thumbl_down': 'Left stick down', 'thumbl_left': 'Left stick left',
    'thumbl_right': 'Left stick right', 'thumbr_up': 'Right stick up', 'thumbr_down': 'Right stick down',
    'thumbr_left': 'Right stick left', 'thumbr_right': 'Right stick right',
    'dpad_up': 'D-pad up', 'dpad_down': 'D-pad down', 'dpad_left': 'D-pad left', 'dpad_right': 'D-pad right',
    'back': 'View', 'start': 'Menu',
}
PAD_MODIFIER = 'shoulderl'         # a modifier on the gamepad when another token follows it
LIST_MAX = 16 * 1024 * 1024        # an existing list larger than this is not read
RIG_MAX = 16 * 1024 * 1024
PART = '.part'                     # the temporary files of a write: '.<name>.<random>.part'
SWEEP_AGE = 60                     # seconds: a temporary file this old is a killed run's (sweep_parts)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def _text(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\\n', ' ')).strip()


def _number(value):
    """A finite number from an attribute, else None."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n == n and n not in (float('inf'), float('-inf')) else None


def keys_of(action):
    """The game's stock bindings, {kb, mouse, pad, js}, a key only when it has any. A mouse input goes
    under `mouse` by its own name: the game's file writes many in its `keyboard` attribute."""
    keys = {}
    for dev in ('keyboard', 'mouse', 'gamepad', 'joystick'):
        for inp in default_binds(action, dev):
            keys.setdefault(dev_of(dev, inp), []).append(inp)
    return {k: keys[k] for k in ('kb', 'mouse', 'pad', 'js') if k in keys}


def dev_of(slot, inp):
    """The device word of an input written in a slot ('keyboard', 'mouse', 'gamepad', 'joystick'):
    'kb', 'mouse', 'pad' or 'js'. A mouse input in the keyboard slot is 'mouse', by its own name
    (its last token): the game's file writes many there (`keyboard="mouse1"`)."""
    if slot == 'keyboard' and MOUSE_INPUT.fullmatch(inp.split('+')[-1].strip().lower()):
        return 'mouse'
    return SLOT_DEV[slot]


def is_hmd(raw):
    """True when one of the input's tokens is head tracking (`HMD_Yaw`): not a key, so in no `inputs`."""
    return any(t.strip().lower().startswith('hmd_') for t in raw.split('+'))


def _word(dev, tok):
    """The word of one lower-case token, or None."""
    if dev == 'kb':
        if KB_PLAIN.fullmatch(tok):
            return tok.upper()
        m = KB_FUNCTION.fullmatch(tok) or KB_NUMPAD.fullmatch(tok)
        if m:
            return ('F%s' if tok.startswith('f') else 'Num %s') % m.group(1)
        return KB_WORDS.get(tok)
    return (MOUSE_WORDS if dev == 'mouse' else PAD_WORDS).get(tok)


def key_parts(dev, raw, missing=None):
    """The words of an input, one per token, modifiers first in the order written (plan T781 4.3):
    key_parts('kb', 'f5+lalt') is ['Left Alt', 'F5']. dev is 'kb', 'mouse' or 'pad'. Tokens are read
    in lower case. A token with no word is the game's own name for it, upper-cased, letters, digits
    and '_' only ('?' when nothing is left), and (dev, token) is appended to `missing` when one is given."""
    toks = [t.strip().lower() for t in raw.split('+')]
    toks = [t for t in toks if t] or [raw.strip().lower()]
    mods, keys = [], []
    for i, tok in enumerate(toks):
        if tok in MODIFIER_WORDS:
            mods.append(MODIFIER_WORDS[tok])
            continue
        if dev == 'pad' and tok == PAD_MODIFIER and i < len(toks) - 1:
            mods.append(PAD_WORDS[tok])
            continue
        word = _word(dev, tok)
        if word is None:
            word = re.sub(r'[^A-Z0-9_]', '', tok.upper()) or '?'
            if missing is not None:
                missing.append((dev, tok))
        keys.append(word)
    return mods + keys


def key_axis(dev, raw):
    """True when the input's last key token (modifiers set aside) is an axis: a mouse axis or a stick's."""
    toks = [t.strip().lower() for t in raw.split('+') if t.strip()]
    keys = [t for t in toks if t not in MODIFIER_WORDS]
    last = keys[-1] if keys else ''
    return bool((dev == 'mouse' and MOUSE_AXES.fullmatch(last)) or (dev == 'pad' and PAD_AXES.fullmatch(last)))


def mode_tag(name, press, rel, taps, pt, rt):
    """The short word a row can carry for an activation mode (plan T781 4.3): 'double tap', 'hold',
    'hold <n> s' (a wait over 0.25 s), 'tap', or '' (press, and the modes nobody here has checked)."""
    if name in ('smart_toggle', 'hold_toggle', 'all', 'press_quicker'):
        return ''
    if taps > 1:
        return 'double tap'
    if (name.startswith('hold') and name != 'hold_toggle') or name.startswith('delayed_hold') \
            or (press and pt and not rel):
        return 'hold' if not pt or pt <= 0.25 else 'hold %g s' % pt
    if rel and not press and rt:
        return 'tap'
    return ''


def activation_table(profile):
    """The game's own activation modes: {name: {press, hold, release, taps, press_after,
    release_within, words}}. `words` is one line for the modes whose behavior is understood, with the
    game's own timings; '' for the rest (nobody here has checked what they do)."""
    out = {}
    for am in profile.findall('ActivationModes'):
        for m in am.findall('ActivationMode'):
            name = (attr_any_case(m, 'name') or '').strip()
            if not name:
                continue
            flag = lambda n: (attr_any_case(m, n) or '').strip() == '1'      # noqa: E731
            press, hold, rel = flag('onPress'), flag('onHold'), flag('onRelease')
            taps = _number(attr_any_case(m, 'multiTap'))
            taps = int(taps) if taps and taps >= 1 else 1
            pt = _number(attr_any_case(m, 'pressTriggerThreshold'))
            rt = _number(attr_any_case(m, 'releaseTriggerThreshold'))
            pt = pt if pt is not None and pt > 0 else None
            rt = rt if rt is not None and rt > 0 else None
            if taps > 1:
                words = '%d quick presses' % taps
            elif press and pt and not rel:
                words = 'held for %g s, then it fires once' % pt
            elif rel and not press and rt:
                words = 'a short press: it fires on a release within %g s' % rt
            elif hold:
                words = 'acts while held' + (' (after %g s)' % pt if pt else '')
            elif press and rel:
                words = 'fires on the press and again on the release'
            elif press:
                words = 'fires at once on the press'
            elif rel:
                words = 'fires on the release'
            else:
                words = ''
            if name.startswith('hold') and name != 'hold_toggle' or name.startswith('delayed_hold'):
                words = 'acts while held' + (' (after %g s)' % pt if pt else '')
            elif name in ('smart_toggle', 'hold_toggle', 'all', 'press_quicker'):
                words = ''
            out[name] = {'press': press, 'hold': hold, 'release': rel, 'taps': taps,
                         'press_after': pt, 'release_within': rt, 'words': words,
                         'tag': mode_tag(name, press, rel, taps, pt, rt)}
    return out


def game_part(profile, labels, manifest):
    """The game's side of the list, from the parsed defaultProfile.xml, global.ini and build manifest:
    {build, activation, groups: [{id, name, actions: [{id, label, desc, act, press, analog, keys, binds}]}]},
    `binds` being stock_binds(): the keyboard, mouse and gamepad inputs with their slot and own mode,
    every action of every actionmap ('' for a missing name). An archive that yields no actionmap or
    no action is an error, never an empty list."""
    def loc(key):
        return _text(resolve_label(labels, key))

    groups = []
    for name, am, actions in game_maps(profile):
        if not name:
            continue
        seen, rows = set(), []
        for a in actions:
            aid = a.get('name')
            if not aid or aid in seen:
                continue
            seen.add(aid)
            rows.append({'id': aid, 'label': loc(a.get('UILabel')), 'desc': loc(a.get('UIDescription')),
                         'act': activation(a), 'press': has_trigger(a), 'analog': is_analog(a), 'keys': keys_of(a),
                         'binds': stock_binds(a)})
        groups.append({'id': name, 'name': loc(am.get('UILabel')), 'actions': rows})
    if not groups or not any(g['actions'] for g in groups):
        raise GameDataError('Data.p4k gave no actionmap or no action: nothing to list.')
    manifest = manifest or {}
    build = {k: (str(manifest[src]) if manifest.get(src) is not None else None)
             for k, src in (('version', 'Version'), ('branch', 'Branch'), ('change', 'RequestedP4ChangeNum'),
                            ('date', 'BuildDateStamp'))}
    names = {k: _text(v) for k, v in labels.items() if k.startswith('item_name')}
    return {'build': build, 'activation': activation_table(profile), 'groups': groups, 'names': names}


def usable_lists(lists):
    """True for a `lists` block as this builder writes it, in the types a kept list is carried with."""
    if not (isinstance(lists, dict) and isinstance(lists.get('activities'), dict)
            and isinstance(lists.get('contexts'), dict) and isinstance(lists.get('tools'), list)):
        return False
    for block in list(lists['activities'].values()) + list(lists['contexts'].values()):
        if not (isinstance(block, dict) and isinstance(block.get('total'), int) and isinstance(block.get('items'), list)
                and all(isinstance(i, dict) and isinstance(i.get('id'), str) and usable_inputs(i.get('inputs', []))
                        for i in block['items'])):
            return False
    return all(isinstance(t, dict) and isinstance(t.get('class'), str) for t in lists['tools'])


def usable_list(doc):
    """True for an existing list this builder can take its game part, new flags and date from: schema 1,
    and every field the builder reads of it of the type it reads. A list that fails is treated as no
    list, so a damaged one is rebuilt (or, without the game, is exit 11) instead of a crash at every run."""
    if not (isinstance(doc, dict) and isinstance(doc.get('_meta'), dict)
            and doc['_meta'].get('schema') == ACTIONS_SCHEMA and isinstance(doc.get('groups'), list)):
        return False
    meta = doc['_meta']
    text_or_none = lambda v: v is None or isinstance(v, str)                       # noqa: E731
    texts = lambda d, keys: all(isinstance(d.get(k, ''), str) for k in keys)       # noqa: E731
    if not (isinstance(meta.get('build'), dict) and all(text_or_none(v) for v in meta['build'].values())
            and isinstance(meta.get('activation'), dict) and isinstance(meta.get('hash'), dict)
            and text_or_none(meta['hash'].get('game')) and text_or_none(meta['hash'].get('saved'))
            and text_or_none(meta['hash'].get('lists')) and isinstance(meta.get('generated', ''), str)
            and (meta.get('previous') is None or isinstance(meta['previous'], dict))
            and isinstance(meta.get('removed', []), list) and all(isinstance(x, dict) for x in meta.get('removed', []))
            and isinstance(meta.get('problems', []), list)):
        return False
    if doc.get('lists') is not None and not usable_lists(doc['lists']):
        return False
    for g in doc['groups']:
        if not (isinstance(g, dict) and isinstance(g.get('id'), str) and texts(g, ('name',))
                and isinstance(g.get('counts', {}), dict) and isinstance(g.get('actions'), list)):
            return False
        if not all(isinstance(g.get('counts', {}).get(k, 0), int) for k in ('actions', 'named')):
            return False
        for a in g['actions']:
            if not (isinstance(a, dict) and isinstance(a.get('id'), str) and texts(a, ('label', 'desc', 'act', 'state'))):
                return False
            keys = a.get('keys', {})
            if not (isinstance(keys, dict) and all(isinstance(v, list) and all(isinstance(i, str) for i in v)
                                                   for v in keys.values())):
                return False
            if not usable_inputs(a.get('inputs', [])):
                return False
    return True


def game_from_list(doc):
    """The game part kept from an existing list, for a run that could not read the game's files. It
    holds the listed actions only (the hidden ones the list does not hold are a count)."""
    groups = []
    for g in doc['groups']:
        counts = g.get('counts') or {}
        rows = []
        for a in g['actions']:
            rows.append({'id': a.get('id'), 'label': '' if a.get('hidden') else a.get('label', ''),
                         'desc': a.get('desc', ''), 'act': a.get('act', ''), 'press': bool(a.get('press')),
                         'analog': bool(a.get('analog')), 'keys': a.get('keys') or {}, 'inputs': a.get('inputs') or []})
        groups.append({'id': g.get('id'), 'name': '' if g.get('unnamed') else g.get('name', ''), 'actions': rows,
                       'total': counts.get('actions', len(rows)), 'named': counts.get('named')})
    meta = doc['_meta']
    return {'build': meta.get('build') or {}, 'activation': meta.get('activation') or {}, 'groups': groups,
            'hash': (meta.get('hash') or {}).get('game'), 'saved_hash': (meta.get('hash') or {}).get('saved'),
            'lists': doc.get('lists'), 'lists_hash': (meta.get('hash') or {}).get('lists'),
            'list_problems': [p for p in meta.get('problems') or [] if isinstance(p, dict) and p.get('kind') in LIST_KINDS],
            'complete': False}


def _texts(value):
    """True for a list of texts."""
    return isinstance(value, list) and all(isinstance(p, str) for p in value)


def usable_input(b):
    """True for one entry of `inputs` of the shape action_inputs() writes (RIG.md, `inputs[]`): `dev`
    kb, mouse or pad; `src` stock or user; a cleared one {dev, src: user, cleared: true, was} and
    nothing else; any other one `raw` a text and `parts` a list of texts, `axis` true when present,
    `mode` a text when present; `was` (user only, and always on a user one) a list of {raw: text,
    parts: [texts]}. The kept list's entries are carried into the new list as they are, so an entry of
    another shape makes the list a damaged one (review T792 F3)."""
    if not (isinstance(b, dict) and isinstance(b.get('dev'), str) and b['dev'] in DEV_ORDER
            and isinstance(b.get('src'), str) and b['src'] in ('stock', 'user')):
        return False
    if b['src'] == 'user':
        was = b.get('was')
        if not (isinstance(was, list) and all(isinstance(w, dict) and isinstance(w.get('raw'), str) and _texts(w.get('parts'))
                                              for w in was)):
            return False
    elif 'was' in b:
        return False
    if 'cleared' in b:
        return b['cleared'] is True and b['src'] == 'user' and set(b) == {'dev', 'src', 'cleared', 'was'}
    return (isinstance(b.get('raw'), str) and _texts(b.get('parts')) and b.get('axis', True) is True
            and isinstance(b.get('mode', ''), str)
            and set(b) <= {'dev', 'raw', 'parts', 'axis', 'mode', 'src', 'was'})


def usable_inputs(inputs):
    """True for an `inputs` list as this builder writes it, every entry of the shape usable_input() reads."""
    return isinstance(inputs, list) and all(usable_input(b) for b in inputs)


def saved_slot(inp):
    """(slot, the text after the prefix) of a saved rebind's input; slot 'keyboard', 'mouse',
    'gamepad' or 'joystick', or (None, None) for a prefix not known (an upper-case one included: the
    game writes its prefixes in lower case, and slot_state() does not take `JS1_` either), and for an
    input over SAVED_TEXT_MAX characters, which the game does not write (review T792 F2: it is not
    applied, so a file of one long rebind cannot fill the list with its words)."""
    if len(inp or '') > SAVED_TEXT_MAX:
        return None, None
    m = SAVED_INPUT.fullmatch(inp or '')
    if not m:
        return None, None
    return SAVED_SLOT[m.group(1)], m.group(2)


def saved_overlay(stock_bindings, rebinds):
    """The one place that decides what an action's keyboard, mouse and gamepad slots hold under the
    game's saved profile. Pure.

    stock_bindings: stock_binds() of the action, [[slot, input, mode], ...]. rebinds: the saved
    profile's [(input, mode), ...] for it (profile_bindings()), or None.

    The slot rule [verify: plan T781 F9; no keyboard, mouse or gamepad rebind has been seen in the
    user's file]: a rebind's prefix names the slot (kb<N>_ keyboard, mo<N>_ mouse, gp<N>_ gamepad), and
    it replaces every stock input the game wrote in that slot's own attribute or child element, and
    nothing else: a stock `keyboard="mouse1"` is in the keyboard slot. Several rebinds of one slot:
    the last wins. Nothing but spaces after the prefix is a clear. js<N>_ rebinds are skipped (the
    stick's side is MOZA.xml's, slot_state()).

    Returns (bindings, unread): bindings in the slot order keyboard, mouse, gamepad, each a dict
    {slot, src: 'stock', raw, mode} or {slot, src: 'user', raw, mode, was} or {slot, src: 'user',
    cleared: True, was}, `was` the stock inputs of the slot it replaced; unread, the inputs of the
    rebinds whose prefix is not known, in order."""
    last, unread = {}, []
    for inp, mode in rebinds or []:
        slot, rest = saved_slot(inp)
        if slot is None:
            unread.append(inp)
        elif slot != 'joystick':
            last[slot] = (rest, mode)
    out = []
    for slot in ('keyboard', 'mouse', 'gamepad'):
        stock = [(raw, mode) for s, raw, mode in stock_bindings if s == slot]
        if slot not in last:
            out += [{'slot': slot, 'src': 'stock', 'raw': raw, 'mode': mode} for raw, mode in stock]
            continue
        rest, mode = last[slot]
        b = {'slot': slot, 'src': 'user'}
        if rest.strip():
            b.update(raw=rest.strip(), mode=(mode or '').strip() or None)
        else:
            b['cleared'] = True
        b['was'] = [raw for raw, _mode in stock]
        out.append(b)
    return out, unread


def action_inputs(act, bindings, missing=None):
    """The `inputs` of one action from saved_overlay()'s bindings: [{dev, raw, parts, axis?, mode?, src,
    was?}, {dev, src, cleared, was}], in the order kb, mouse, pad (each device in the slots' order), each
    input once, head-tracking inputs left out (also from `was`). `mode` only where the binding's own mode
    is not the action's `act`. Unworded tokens go to `missing`."""
    def one(dev, raw):
        e = {'dev': dev, 'raw': raw, 'parts': key_parts(dev, raw, missing)}
        if key_axis(dev, raw):
            e['axis'] = True
        return e

    out, seen = [], set()
    for b in bindings:
        if b.get('cleared'):
            e = {'dev': SLOT_DEV[b['slot']], 'src': 'user', 'cleared': True}
        elif is_hmd(b['raw']):
            continue
        else:
            e = one(dev_of(b['slot'], b['raw']), b['raw'])
            if b['mode'] and b['mode'] != act:
                e['mode'] = b['mode']
            e['src'] = b['src']
        if b['src'] == 'user':
            e['was'] = [{'raw': r, 'parts': key_parts(dev_of(b['slot'], r), r, missing)}
                        for r in b['was'] if not is_hmd(r)]
        key = json.dumps(e, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(e)
    return sorted(out, key=lambda e: DEV_ORDER.index(e['dev']))


def game_inputs(game, saved_bindings):
    """Every action's `inputs` under the saved profile, for every action of the game part (listed or
    not: a list of stage K1b can name an action the list does not hold), with the saved profile's
    problems and counts. game: game_part()'s result (complete). saved_bindings: profile_bindings() of
    the saved profile, {} when it was not read.

    Returns (inputs_of {(map, action): inputs}, problems [saved-unread, saved-unknown, then unworded-key,
    each in first-seen order], counts {rebinds: {kb, mouse, pad}, cleared}: the slots the saved profile
    changes on actions of this build, by the rebind's prefix)."""
    missing, inputs_of = [], {}
    counts = {'rebinds': {'kb': 0, 'mouse': 0, 'pad': 0}, 'cleared': 0}
    for g in game['groups']:
        for a in g['actions']:
            bindings, _unread = saved_overlay(a.get('binds') or [], saved_bindings.get((g['id'], a['id'])))
            for b in bindings:
                if b['src'] == 'user':
                    if b.get('cleared'):
                        counts['cleared'] += 1
                    else:
                        counts['rebinds'][SLOT_DEV[b['slot']]] += 1
            inputs_of[(g['id'], a['id'])] = action_inputs(a['act'], bindings, missing)
    problems = []
    for (m, aid), rebinds in saved_bindings.items():
        unread = [cut(inp) for inp, _mode in rebinds if saved_slot(inp)[0] is None]
        if unread:
            problems.append({'kind': 'saved-unread', 'map': cut(m), 'action': cut(aid), 'inputs': unread})
        known = [cut(inp) for inp, _mode in rebinds if saved_slot(inp)[0] not in (None, 'joystick')]
        if known and (m, aid) not in inputs_of:
            problems.append({'kind': 'saved-unknown', 'map': cut(m), 'action': cut(aid), 'inputs': known})
    for dev, tok in dict.fromkeys(missing):
        problems.append({'kind': 'unworded-key', 'token': tok, 'dev': dev})
    return inputs_of, capped(problems), counts


def cut(text):
    """A text of the saved profile as a problem shows it: at most SAVED_TEXT_MAX characters, a cut one
    ending in an ellipsis (a name or an input is not over it in a file the game wrote)."""
    text = str(text)
    return text if len(text) <= SAVED_TEXT_MAX else text[:SAVED_TEXT_MAX] + '…'


def capped(problems):
    """The first PROBLEMS_MAX problems of each kind, in order, then for each kind with more one
    {'kind': 'more', 'of': kind, 'count': the problems of that kind left out}, in the order the kinds
    first came. With the cut texts, this bounds what a saved profile the game did not write can add to
    the list (review T792 F2: 400,000 unworded tokens made a list of 32 MB)."""
    shown, more, out = {}, {}, []
    for p in problems:
        k = p.get('kind')
        if shown.get(k, 0) < PROBLEMS_MAX:
            shown[k] = shown.get(k, 0) + 1
            out.append(p)
        else:
            more[k] = more.get(k, 0) + 1
    return out + [{'kind': 'more', 'of': k, 'count': n} for k, n in more.items()]


# The lists (plan T781 4.4, stage K1b): the hand table says which actionmaps an activity or a context
# draws from, what comes first, what is left out and the words for an unnamed action; the rules below
# work out everything else from the game's files at each build.
def hand_table(doc):
    """The hand table (keys.hand.json, parsed) in the form the rules read, or None for one of another
    shape. `activities` {name: {maps, first}}, `contexts` {name: {title, maps, also, first, complete}},
    `tools` [{class, family, name_key?, heads?: [{class, family, name_key?}]}], `skip` and `words`
    {"map/action": text}. `first` and `also` may be left out ([]), and so may `complete` (false); any
    other key, `_doc` included, is not read."""
    def strs(v):
        return isinstance(v, list) and all(isinstance(x, str) for x in v)

    def texts(v):
        return isinstance(v, dict) and all(isinstance(k, str) and isinstance(x, str) for k, x in v.items())

    def tool(t, head):
        if not (isinstance(t, dict) and isinstance(t.get('class'), str) and t['class'].strip()
                and isinstance(t.get('family'), str) and t['family'].strip() and isinstance(t.get('name_key', ''), str)):
            return None
        e = {'class': t['class'], 'family': t['family']}
        if t.get('name_key'):
            e['name_key'] = t['name_key']
        if 'heads' in t:
            if head or not isinstance(t['heads'], list):
                return None
            e['heads'] = [tool(h, True) for h in t['heads']]
            if None in e['heads']:
                return None
        return e

    if not (isinstance(doc, dict) and isinstance(doc.get('activities'), dict) and isinstance(doc.get('contexts'), dict)
            and isinstance(doc.get('tools'), list) and texts(doc.get('skip')) and texts(doc.get('words'))):
        return None
    out = {'activities': {}, 'contexts': {}, 'tools': [], 'skip': dict(doc['skip']), 'words': dict(doc['words'])}
    for name, spec in doc['activities'].items():
        if not (isinstance(spec, dict) and strs(spec.get('maps')) and strs(spec.get('first', []))):
            return None
        out['activities'][name] = {'maps': list(spec['maps']), 'first': list(spec.get('first', []))}
    for name, spec in doc['contexts'].items():
        if not (isinstance(spec, dict) and isinstance(spec.get('title'), str) and strs(spec.get('maps'))
                and strs(spec.get('also', [])) and strs(spec.get('first', []))
                and isinstance(spec.get('complete', False), bool)):
            return None
        out['contexts'][name] = {'title': spec['title'], 'maps': list(spec['maps']), 'also': list(spec.get('also', [])),
                                 'first': list(spec.get('first', [])), 'complete': spec.get('complete', False)}
    for t in doc['tools']:
        e = tool(t, False)
        if e is None:
            return None
        out['tools'].append(e)
    return out


def read_hand(path):
    """The hand table: {'read': True, 'why': None, 'table': hand_table()'s} or {'read': False, 'why':
    'missing' | 'unreadable' | 'damaged', 'table': None}. Never raises: a missing file, one that cannot be
    opened or is over HAND_MAX bytes, one that is not UTF-8 JSON, or one of another shape is not read."""
    def unread(why):
        return {'read': False, 'why': why, 'table': None}

    if path is None:
        return unread('missing')
    try:
        with open(path, 'rb') as f:
            raw = f.read(HAND_MAX + 1)
    except FileNotFoundError:
        return unread('missing')
    except (OSError, ValueError):
        return unread('unreadable')
    if len(raw) > HAND_MAX:
        return unread('unreadable')
    try:
        table = hand_table(json.loads(raw.decode('utf-8-sig')))
    except (ValueError, UnicodeError, RecursionError):
        return unread('damaged')
    return {'read': True, 'why': None, 'table': table} if table is not None else unread('damaged')


def hand_key(text):
    """(map, action) of a hand-table entry "map/action", or None for text of another form."""
    m, sep, aid = text.partition('/')
    return (m, aid) if sep and m and aid and '/' not in aid else None


def hand_entries(table, index, maps):
    """(clean, problems): the hand table with every entry the build cannot place dropped, each a
    `list-unknown` problem {kind, map, action, where}: an actionmap the build lacks (`action` ''), an
    action it lacks in that actionmap, or an entry not of the form "map/action" (`map` the whole text).
    index: the build's {(map, action)}; maps: its actionmap ids. A stale entry never fails the run.
    Pure; the table given is not changed."""
    problems = []

    def gone(where, text, m=None):
        problems.append({'kind': 'list-unknown', 'map': text if m is None else m,
                         'action': '' if m is None or m == text else text.partition('/')[2], 'where': where})

    def keys(where, entries):
        out = []
        for text in entries:
            k = hand_key(text)
            if k is None:
                gone(where, text)
            elif k not in index:
                gone(where, text, k[0])
            else:
                out.append(k)
        return out

    def map_ids(where, entries):
        out = []
        for m in entries:
            if m in maps:
                out.append(m)
            else:
                problems.append({'kind': 'list-unknown', 'map': m, 'action': '', 'where': where})
        return out

    clean = {'activities': {}, 'contexts': {}, 'tools': table['tools']}
    for name, spec in table['activities'].items():
        where = 'activities.%s' % name
        clean['activities'][name] = {'maps': map_ids(where + '.maps', spec['maps']),
                                     'first': keys(where + '.first', spec['first'])}
    for name, spec in table['contexts'].items():
        where = 'contexts.%s' % name
        clean['contexts'][name] = {'title': spec['title'], 'maps': map_ids(where + '.maps', spec['maps']),
                                   'also': keys(where + '.also', spec['also']),
                                   'first': keys(where + '.first', spec['first']), 'complete': spec['complete']}
    for part in ('skip', 'words'):
        kept = set(keys(part, list(table[part])))
        clean[part] = {'%s/%s' % k: table[part]['%s/%s' % k] for k in kept}
    return clean, problems


def in_force(inputs):
    """An action's `inputs` less the slots the user cleared: the bindings that fire it."""
    return [b for b in inputs or [] if not b.get('cleared')]


def _list_items(game, maps, also, first, passes, hand, inputs_of, new_keys):
    """The items of one list: the actions of `maps` (the game's order, the maps in the order given), then
    the `also` picks, that `passes` takes; the `first` ones that are among them first, in `first`'s order."""
    acts = {(g['id'], a['id']): a for g in game['groups'] for a in g['actions']}
    pool = [(m, a['id']) for m in maps for g in game['groups'] if g['id'] == m for a in g['actions']]
    pool = [k for k in dict.fromkeys(pool + list(also)) if k in acts and passes(k, acts[k])]
    lead = [k for k in dict.fromkeys(first) if k in set(pool)]
    items = []
    for k in lead + [k for k in pool if k not in set(lead)]:
        a = acts[k]
        e = {'map': k[0], 'id': k[1], 'label': a['label'] or hand['words']['%s/%s' % k]}
        if not a['label']:
            e['worded'] = True
        e['act'] = a['act']
        if k in lead:
            e['first'] = True
        if k in new_keys:
            e['new'] = True
        e['inputs'] = in_force(inputs_of.get(k))
        items.append(e)
    return items


def activity_list(spec, game, states, row_of, inputs_of, hand, new_keys=frozenset()):
    """KY-L rule 1 (plan T781 4.4), an activity's list of keyboard-and-mouse actions the rig does not
    carry. Pure. Every action of the activity's maps (all of the build's, named or not) that (a) has a menu
    name or `words`, (b) holds a keyboard or mouse binding in force, (c) is not the rig's: its joystick
    state (slot_state()) is not `bound`, and not a `stock` default whose live input a rig row carries
    (`unbound`, `cleared`, and a stock default no control of the rig sends, are listed), and (d) is not
    in `skip`. spec: the hand table's {maps, first} with `first` as (map, action) keys (hand_entries());
    states: {(map, action): slot_state()}; row_of: {input: rig row id}; inputs_of: game_inputs()'s; hand:
    {skip, words}; new_keys: the (map, action) new in this build. Returns the items {map, id, label,
    worded?, act, first?, new?, inputs}, `inputs` those in force, every device."""
    def passes(k, a):
        name = '%s/%s' % k
        if name in hand['skip'] or not (a['label'] or name in hand['words']):
            return False
        if not any(b['dev'] in ('kb', 'mouse') for b in in_force(inputs_of.get(k))):
            return False
        s = states[k]
        return not (s['state'] == 'bound' or (s['state'] == 'stock' and s['live'] in row_of))

    return _list_items(game, spec['maps'], (), spec['first'], passes, hand, inputs_of, new_keys)


def context_list(spec, game, inputs_of, hand, new_keys=frozenset()):
    """KY-L rule 2 (plan T781 4.4), a context's list (a ground vehicle, a hand-held tool, on foot: the rig
    is not in hand, so there is no test of it). Pure. Every action of the context's maps, then its `also`
    picks, that has a menu name or `words` and a keyboard, mouse or gamepad binding in force, and is not
    in `skip`. spec: the hand table's {maps, also, first} with (map, action) keys. Returns (items, unworded):
    unworded, the (map, action) of the maps' actions and `also` picks with a binding in force and neither a
    menu name, `words` nor `skip`, left out (a `list-unworded` problem where the context is complete)."""
    unworded = []

    def passes(k, a):
        name = '%s/%s' % k
        if name in hand['skip'] or not in_force(inputs_of.get(k)):
            return False
        if not (a['label'] or name in hand['words']):
            unworded.append(k)
            return False
        return True

    items = _list_items(game, spec['maps'], spec['also'], spec['first'], passes, hand, inputs_of, new_keys)
    return items, unworded


def tool_names(tools, names):
    """(tools, problems): each tool and head of the hand table with the game's own name, `item_Name<class>`
    in global.ini, or its `name_key`, matched without regard to letter case (names: game_part()'s
    {key in lower case: text}). One with no name in the build is left out with a `list-unknown` problem
    {kind, map: '', action: '', where: 'tools', tool, key} (a class left out takes its heads with it)."""
    problems = []

    def one(t):
        key = t.get('name_key') or 'item_Name' + t['class']
        name = names.get(key.lower())
        if not name:
            problems.append({'kind': 'list-unknown', 'map': '', 'action': '', 'where': 'tools', 'tool': t['class'],
                             'key': key})
            return None
        return {'class': t['class'], 'family': t['family'], 'name': name}

    out = []
    for t in tools:
        e = one(t)
        if e is None:
            continue
        if 'heads' in t:
            e['heads'] = [h for h in (one(h) for h in t['heads']) if h is not None]
        out.append(e)
    return out, problems


def build_lists(game, states, row_of, inputs_of, table, new_keys=frozenset()):
    """(lists, problems): the `lists` block from the full game part and the hand table (hand_table()'s),
    and its problems (`list-unknown`, then `list-unworded` for a context the table marks complete). Pure."""
    index = {(g['id'], a['id']) for g in game['groups'] for a in g['actions']}
    clean, problems = hand_entries(table, index, {g['id'] for g in game['groups']})
    out = {'activities': {}, 'contexts': {}, 'tools': []}
    for name, spec in clean['activities'].items():
        items = activity_list(spec, game, states, row_of, inputs_of, clean, new_keys)
        out['activities'][name] = {'total': len(items), 'items': items}
    unworded = []
    for name, spec in clean['contexts'].items():
        items, left = context_list(spec, game, inputs_of, clean, new_keys)
        out['contexts'][name] = {'title': spec['title'], 'total': len(items), 'items': items}
        if spec['complete']:
            unworded += [{'kind': 'list-unworded', 'map': m, 'action': aid, 'where': 'contexts.%s' % name}
                         for m, aid in left]
    out['tools'], tool_problems = tool_names(clean['tools'], game.get('names') or {})
    return out, problems + tool_problems + unworded


def rig_parts(rig):
    """What the builder uses of rig.json: the mode ids, the maps' live / dead / unknown, the rows."""
    modes = [m['id'] for m in rig['modes']]
    maps = {k: {x: list(v.get(x) or []) for x in ('live', 'dead', 'unknown')} for k, v in sorted(rig['maps'].items())}
    rows = [{'id': r['id'], 'inputs': list(r['inputs']), 'buttons': list(r['buttons']),
             'unbound': bool(r.get('unbound')), 'modes': dict(r['modes'])} for r in rig['rows']]
    return modes, maps, rows


def room(modes, rows, gmodes, carried):
    """Which controls could carry one more action of a group. `gmodes` is the
    group's {live, dead, unknown} from rig.json, or None; `carried` is {row id: [the maps of ship and
    seat groups whose live game default sits on that row]} with each map's modes, as (map, modes)."""
    known = bool(gmodes and gmodes['live'])
    live = gmodes['live'] if known else []
    unknown = gmodes['unknown'] if known else []
    out = {'known': known, 'buttons': {'free': [], 'maybe': []}, 'axes': {'free': [], 'maybe': []}}
    rank = {'none': 0, 'unknown': 1, 'variant': 2, 'primary': 2}
    for r in rows:
        side = out['buttons' if r['buttons'] else 'axes']
        cells = {m: r['modes'].get(m, 'unknown') for m in modes}
        for _map, cm in carried.get(r['id'], ()):       # a live game default counts as a job of its own
            for m in modes:
                if cm is None:
                    want = 'unknown'
                elif m in cm['live']:
                    want = 'primary'
                elif m in cm['unknown']:
                    want = 'unknown'
                else:
                    continue
                if rank.get(want, 0) > rank.get(cells[m], 0):
                    cells[m] = want
        if r['unbound'] and not carried.get(r['id']):
            side['free'].append(r['id'])                 # 1. nothing is bound to it in any mode
            continue
        if not known:
            continue                                     # 2. only rule 1 applies
        acts = [m for m in modes if cells[m] in ('primary', 'variant')]
        dark = [m for m in modes if cells[m] == 'unknown']
        if any(m in live for m in acts):
            continue                                     # 3. it has a job where the group is live
        if not acts and dark and all(m in live for m in dark):
            continue                                     # 4. bound, and wherever it may act the group is live
        doubt = [m for m in dark if m in live] + [m for m in acts + dark if m in unknown]
        if doubt:
            side['maybe'].append({'row': r['id'], 'modes': [m for m in modes if m in doubt]})
        else:
            side['free'].append(r['id'])                 # 5. idle in every mode the group is live in
    return out


def _counts():
    return {k: 0 for k in COUNT_KEYS}


def build_actions(game, profile, rig, previous, today=None, code=None, saved=None, hand=None):
    """The actions list as a document. Pure: it opens no file.

    game: game_part()'s result, or None when the game's files could not be read (then the game part
    of `previous` is kept). profile: profile_bindings() of MOZA.xml. rig: rig.json (schema 2) as a
    dict. previous: the existing list as a dict, or None. today: a datetime.date (the default is
    today). code: the builder's code hash (the default is builder_code_hash()). saved: read_saved()'s
    result for the game's saved profile, or None (not given: every keyboard, mouse and gamepad
    binding is the game's stock one). hand: read_hand()'s result for the hand table, or None (not given:
    `lists` is null with no problem; a table not read is null with a `lists-unread` problem). Without the
    game's files the `lists` block of `previous`, its hash and its list problems are kept as they were."""
    today = today or datetime.date.today()
    prev = previous if usable_list(previous) else None
    game_read = game is not None
    if game is None:
        if prev is None:
            raise GameDataError('The game\'s files could not be read and there is no list to keep the game part of.',
                                EXIT_NO_GAME)
        game = game_from_list(prev)
    complete = game.get('complete', True)
    saved = saved or {'read': False, 'why': 'missing', 'bindings': {}}
    if complete:
        inputs_of, saved_problems, saved_counts = game_inputs(game, saved['bindings'] if saved['read'] else {})
        saved_meta = {'read': bool(saved['read']), 'why': saved['why'], **saved_counts}
        saved_hash = digest({'read': bool(saved['read']), 'rebinds': [
            [m, a, [[i, md] for i, md in rb if saved_slot(i)[0] != 'joystick']]
            for (m, a), rb in sorted(saved['bindings'].items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1])))
            if any(saved_slot(i)[0] != 'joystick' for i, _md in rb)] if saved['read'] else []})
    else:
        # The kept list's inputs stay as they were (the saved profile is not applied without the game's
        # files); their words are checked again so an unworded key stays a problem.
        inputs_of, missing = None, []
        for g in game['groups']:
            for a in g['actions']:
                for b in a.get('inputs') or []:
                    raws = ([b['raw']] if 'raw' in b else []) + [w['raw'] for w in b.get('was') or []
                                                                 if isinstance(w, dict) and isinstance(w.get('raw'), str)]
                    for raw in raws:
                        key_parts(b['dev'], raw, missing)
        saved_problems = capped([{'kind': 'unworded-key', 'token': tok, 'dev': dev} for dev, tok in dict.fromkeys(missing)])
        saved_meta = {'read': False, 'why': 'kept', 'rebinds': {'kb': 0, 'mouse': 0, 'pad': 0}, 'cleared': 0}
        saved_hash = game.get('saved_hash')
    mode_ids, maps, rows = rig_parts(rig)
    row_of = {}
    for r in rows:
        for inp in r['inputs']:
            row_of.setdefault(inp, r['id'])
    used = bound_inputs(profile)
    scope_of = {m: s for s, ms in SCOPE.items() for m in ms}
    index = {(g['id'], a['id']) for g in game['groups'] for a in g['actions']}
    where = {}
    for g in game['groups']:
        for a in g['actions']:
            where.setdefault(a['id'], []).append(g['id'])

    # The patch path: what is new in this build, and what the earlier build's list had that it has not.
    cur = game['build'].get('version')
    old = ((prev['_meta'].get('build') or {}).get('version')) if prev else None
    if prev is None:
        previous_build, removed, new_keys = None, [], set()
    elif old != cur:
        previous_build = {'version': old}
        old_listed = {(g.get('id'), a.get('id')) for g in prev['groups'] for a in g['actions']}
        new_keys = {(g['id'], a['id']) for g in game['groups'] for a in g['actions']
                    if a['label'] and (g['id'], a['id']) not in old_listed}
        removed = [{'group': g.get('id'), 'id': a.get('id'), 'label': a.get('label'), 'state': a.get('state')}
                   for g in prev['groups'] for a in g['actions'] if (g.get('id'), a.get('id')) not in index]
    else:
        previous_build = prev['_meta'].get('previous')
        removed = list(prev['_meta'].get('removed') or [])
        new_keys = {(g.get('id'), a.get('id')) for g in prev['groups'] for a in g['actions'] if a.get('new')}

    # Each action's state, and the live defaults that sit on a rig row (for room).
    states, carried, problems_late = {}, {}, []
    for g in game['groups']:
        scope = scope_of.get(g['id'], 'new')
        for a in g['actions']:
            s = slot_state(a['keys'].get('js', []), profile.get((g['id'], a['id'])))
            states[(g['id'], a['id'])] = s
            if 'extra-default' in s['kinds']:
                problems_late.append({'kind': 'extra-default', 'map': g['id'], 'action': a['id'],
                                      'inputs': list(a['keys'].get('js', []))})
            if s['state'] == 'stock' and scope != 'off' and s['live'] in row_of:
                carried.setdefault(row_of[s['live']], []).append((g['id'], maps.get(g['id'])))

    groups, unsorted = [], []
    for g in game['groups']:
        gid = g['id']
        scope = scope_of.get(gid)
        if scope is None:
            scope = 'new'
            unsorted.append(gid)
        counts = _counts()
        counts['actions'] = g.get('total', len(g['actions']))
        counts['named'] = g['named'] if g.get('named') is not None else sum(1 for a in g['actions'] if a['label'])
        listed_unnamed = 0
        out = []
        for a in g['actions']:
            s = states[(gid, a['id'])]
            if not (a['label'] or s['state'] != 'unbound' or s.get('slot_cleared')):
                continue                                 # no menu name and it does not touch the stick
            e = {'id': a['id'], 'label': a['label'] or a['id']}
            if a['desc'] and a['desc'] != a['label']:
                e['desc'] = a['desc']
            e.update(act=a['act'], press=a['press'], analog=a['analog'])
            if a['keys']:
                e['keys'] = a['keys']
            ins = inputs_of.get((gid, a['id'])) if inputs_of is not None else a.get('inputs')
            if ins:
                e['inputs'] = ins
            e['state'] = s['state']
            if s['state'] == 'bound':
                e['input'] = s['input']
                if s['mode']:
                    e['mode'] = s['mode']
                if s['input'] in row_of:
                    e['row'] = row_of[s['input']]
            elif s['state'] == 'stock':
                e['stock'] = {'input': s['live']}
                if s['live'] in row_of:
                    e['stock']['row'] = row_of[s['live']]
                if used.get(s['live']):
                    e['stock']['with'] = list(used[s['live']])
            elif s['state'] == 'cleared':
                e['cleared'] = {'input': s['cleared']}
                if s['cleared'] in row_of:
                    e['cleared']['row'] = row_of[s['cleared']]
            elif s.get('slot_cleared'):
                e['slot_cleared'] = True
            if (gid, a['id']) in new_keys and a['label']:
                e['new'] = True
                counts['new'] += 1
            if not a['label']:
                e['hidden'] = True
                listed_unnamed += 1
            counts[s['state']] += 1
            out.append(e)
        counts['listed'] = len(out)
        counts['hidden'] = counts['actions'] - counts['named'] - listed_unnamed
        head = {'id': gid, 'name': g['name'] or gid}
        if not g['name']:
            head['unnamed'] = True
        head.update(scope=scope, counts=counts)
        if scope != 'off':
            gm = maps.get(gid)
            head['modes'] = {k: list(gm[k]) for k in ('live', 'dead', 'unknown')} if gm else None
            head['room'] = room(mode_ids, rows, gm, carried)
        head['actions'] = out
        groups.append(head)

    # Problems: what check reports, and what else cannot be placed, in the profile's order.
    problems = []
    for (m, aid), rebinds in profile.items():
        inputs = [i for i, _mode in rebinds]
        if (m, aid) not in index:
            if not complete:
                problems.append({'kind': 'unchecked', 'map': m, 'action': aid, 'inputs': inputs})
            elif aid in where:
                problems.append({'kind': 'wrong-map', 'map': m, 'action': aid, 'inputs': inputs,
                                 'defined_in': sorted(where[aid])})
            else:
                problems.append({'kind': 'unknown', 'map': m, 'action': aid, 'inputs': inputs})
        s = slot_state([], rebinds)
        for kind in ('multi-bind', 'other-device'):
            if kind in s['kinds']:
                problems.append({'kind': kind, 'map': m, 'action': aid, 'inputs': inputs})
        if (m, aid) in index and s['state'] == 'bound' and s['input'] not in row_of:
            problems.append({'kind': 'no-row', 'map': m, 'action': aid, 'inputs': [s['input']]})
    problems += problems_late + saved_problems

    # The lists (stage K1b): from the full game part, so a context's unnamed actions are seen too.
    if not complete:
        lists, lists_hash = game.get('lists'), game.get('lists_hash')
        problems += list(game.get('list_problems') or [])
    elif hand is None:
        lists, lists_hash = None, None
    elif not hand['read']:
        lists, lists_hash = None, None
        problems.append({'kind': 'lists-unread', 'why': hand['why']})
    else:
        lists, list_problems = build_lists(game, states, row_of, inputs_of, hand['table'], new_keys)
        problems += list_problems
        lists_hash = digest({'table': hand['table'], 'tools': lists['tools']})

    by_scope = {s['id']: dict(_counts(), groups=0) for s in SCOPES}
    total = dict(_counts(), groups=0)
    for grp in groups:
        for c in (by_scope[grp['scope']], total):
            c['groups'] += 1
            for k in COUNT_KEYS:
                c[k] += grp['counts'][k]
    total = {'groups': total.pop('groups'), **total}
    by_scope = {k: {'groups': v.pop('groups'), **v} for k, v in by_scope.items()}

    game_hash = game.get('hash') if not complete else digest(
        [game['build'], game['activation'], [[g['id'], g['name'], g['actions']] for g in game['groups']]])
    hashes = {
        'game': game_hash,
        'profile': digest([[m, a, [list(r) for r in rb]] for (m, a), rb in sorted(profile.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1])))]),
        'rig': digest([mode_ids, maps, rows]),
        'tables': digest([SCOPE, SCOPES, STATES, SOURCES]),
        'code': code if code is not None else builder_code_hash(),
        'saved': saved_hash,
        'lists': lists_hash,
    }
    generated = today.isoformat()
    if prev and prev['_meta'].get('hash') == hashes and isinstance(prev['_meta'].get('generated'), str):
        generated = prev['_meta']['generated']
    meta = {
        'schema': ACTIONS_SCHEMA,
        'generated': generated,
        'generated_by': 'tools/gamedata.py actions (do not edit by hand)',
        'doc': 'dashboard/RIG.md',
        'build': dict(game['build']),
        'game_read': game_read,
        'saved': saved_meta,
        'previous': previous_build,
        'removed': removed,
        'sources': SOURCES,
        'states': STATES,
        'activation': game['activation'],
        'hash': hashes,
        'counts': {'groups': len(groups), 'total': total, 'scopes': by_scope},
        'unsorted': unsorted,
        'problems': problems,
    }
    return {'_meta': meta, 'scopes': SCOPES, 'groups': groups, 'lists': lists}


def dump(doc):
    """The list as text: UTF-8, LF, one action per line, so a changed binding is a one-line diff."""
    d = lambda o: json.dumps(o, ensure_ascii=False)       # noqa: E731
    out = ['{', ' "_meta": {']
    meta = list(doc['_meta'].items())
    out += ['  %s: %s%s' % (d(k), d(v), ',' if i < len(meta) - 1 else '') for i, (k, v) in enumerate(meta)]
    out += [' },', ' "scopes": [']
    out += ['  %s%s' % (d(x), ',' if i < len(doc['scopes']) - 1 else '') for i, x in enumerate(doc['scopes'])]
    out += [' ],', ' "groups": [']
    for gi, grp in enumerate(doc['groups']):
        head = {k: v for k, v in grp.items() if k != 'actions'}
        out.append('  {%s,' % d(head)[1:-1])
        out.append('   "actions": [')
        out += ['    %s%s' % (d(a), ',' if i < len(grp['actions']) - 1 else '') for i, a in enumerate(grp['actions'])]
        out.append('   ]}%s' % (',' if gi < len(doc['groups']) - 1 else ''))
    lists = doc.get('lists')
    if lists is None:
        out += [' ],', ' "lists": null', '}']
        return '\n'.join(out) + '\n'
    out += [' ],', ' "lists": {']
    for part in ('activities', 'contexts'):
        out.append('  %s: {' % d(part))
        blocks = list(lists[part].items())
        for bi, (name, block) in enumerate(blocks):
            head = {k: v for k, v in block.items() if k != 'items'}
            out.append('   %s: {%s, "items": [' % (d(name), d(head)[1:-1]))
            out += ['    %s%s' % (d(i), ',' if n < len(block['items']) - 1 else '') for n, i in enumerate(block['items'])]
            out.append('   ]}%s' % (',' if bi < len(blocks) - 1 else ''))
        out.append('  },')
    out.append('  "tools": [')
    out += ['   %s%s' % (d(t), ',' if n < len(lists['tools']) - 1 else '') for n, t in enumerate(lists['tools'])]
    out += ['  ]', ' }', '}']
    return '\n'.join(out) + '\n'


def canon(node):
    """A stable text of parsed code, for the code hash (the method of tools/regen_cards.py canon(),
    copied): each node's type and fields, without positions, docstrings or empty fields."""
    if isinstance(node, list):
        return '[' + ', '.join(canon(x) for x in node) + ']'
    if not isinstance(node, ast.AST):
        return repr(node)
    kind = type(node).__name__
    if kind == 'Index':
        return canon(node.value)
    if kind == 'ExtSlice':
        return 'Tuple(elts=%s, ctx=Load())' % canon(node.dims)
    fields = []
    for name, value in ast.iter_fields(node):
        if name == 'body' and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and value \
                and isinstance(value[0], ast.Expr) and isinstance(value[0].value, ast.Constant) \
                and isinstance(value[0].value.value, str):
            value = value[1:]                      # the docstring
        if value is None or value == [] or name in ('kind', 'type_comment') \
                or (name == 'is_lazy' and not value):      # Python 3.15's new field of an import: the same code, the same hash
            continue
        fields.append('%s=%s' % (name, canon(value)))
    return '%s(%s)' % (kind, ', '.join(fields))


_CODE_HASH = []


def builder_code_hash():
    """12 hex digits over the code that decides what the list says, as Python parses it: the model
    section (activation, the state function...) and the actions section of this file. Comments,
    blank lines and docstrings do not count."""
    if not _CODE_HASH:
        try:
            text = Path(__file__).read_text(encoding='utf-8')
            lines = [ln.rstrip() for ln in text.split('\n')]

            def heading(title):
                return re.compile(r'# -{10,} %s' % re.escape(title))

            spans = []
            for start, stop in ((heading('model'), heading('catalog')), (heading('actions list'), re.compile(r'def main\('))):
                a = next(i for i, ln in enumerate(lines) if start.fullmatch(ln)) + 1
                b = next(i for i, ln in enumerate(lines) if i > a and stop.match(ln)) + 1
                spans.append((a, b))
            keep = [n for n in ast.parse(text).body if any(a < n.lineno < b for a, b in spans)]
            _CODE_HASH.append(digest('\n'.join(canon(n) for n in keep)))
        except (OSError, StopIteration, SyntaxError, ValueError):
            _CODE_HASH.append('unknown')
    return _CODE_HASH[0]


def stat_of(path):
    """[size, modification time in ns] of a file, or None when it cannot be looked at."""
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return [st.st_size, st.st_mtime_ns]


def read_manifest(p4k):
    """build_manifest.id's `Data` object, read with full sharing and a size limit; {} without one."""
    try:
        with open_shared(p4k.parent / 'build_manifest.id') as f:
            raw = _read(f, MANIFEST_MAX + 1)
        if len(raw) > MANIFEST_MAX:
            return {}
        data = json.loads(raw.decode('utf-8-sig'))['Data']
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def read_game(p4k):
    """The game part, read from Data.p4k with every bound, or GameDataError: EXIT_NO_GAME when the
    archive is missing or cannot be opened, EXIT_CHANGED when it or the build file changed while it
    was read (the result is thrown away), EXIT_NO_ZSTD, or EXIT_FAILED for a damaged archive."""
    if p4k is None:
        raise GameDataError('Data.p4k location unknown: pass --p4k <path to Data.p4k>.', EXIT_NO_GAME)
    manifest_path = p4k.parent / 'build_manifest.id'
    before = (stat_of(p4k), stat_of(manifest_path))
    if before[0] is None:
        raise GameDataError('Data.p4k not found: %s' % p4k, EXIT_NO_GAME)
    try:
        tree, labels = load_game_data(p4k)
        manifest = read_manifest(p4k)
    except GameDataError:
        raise
    except (OSError, struct.error, ValueError, IndexError, KeyError, UnicodeError, OverflowError,
            ET.ParseError, MemoryError) as e:
        raise GameDataError('Data.p4k could not be read: %s: %s' % (type(e).__name__, e))
    if (stat_of(p4k), stat_of(manifest_path)) != before:
        raise GameDataError('Data.p4k or build_manifest.id changed while it was read: the result is thrown away.',
                            EXIT_CHANGED)
    version = manifest.get('Version')
    if not isinstance(version, str) or not version.strip():
        # A list whose build is not known could never be told from the running game's.
        raise GameDataError('build_manifest.id next to Data.p4k is missing, unreadable, over %d bytes or names no '
                            'Version: the build is not known, so nothing is written.' % MANIFEST_MAX)
    return game_part(tree, labels, manifest)


def read_rig(path):
    """rig.json as a dict, checked to be schema 2 with the parts the builder uses."""
    try:
        with open(path, 'rb') as f:
            raw = f.read(RIG_MAX + 1)
        if len(raw) > RIG_MAX:
            raise ValueError('over %d bytes' % RIG_MAX)
        rig = json.loads(raw.decode('utf-8-sig'))
        if not isinstance(rig, dict) or (rig.get('_meta') or {}).get('schema') != RIG_SCHEMA:
            raise ValueError('not schema %d' % RIG_SCHEMA)
        rig_parts(rig)
        for r in rig['rows']:
            if not (isinstance(r['id'], str) and all(isinstance(i, str) for i in r['inputs'])
                    and isinstance(r['modes'], dict)):
                raise ValueError('a row of another shape')
    except (OSError, ValueError, KeyError, TypeError, AttributeError,
            RecursionError) as e:
        raise GameDataError('rig.json cannot be used (%s): %s: %s' % (path, type(e).__name__, e), EXIT_NO_RIG)
    return rig


def read_profile(path):
    try:
        root = ET.parse(str(path)).getroot()
    except (OSError, ET.ParseError, ValueError) as e:
        raise GameDataError('The profile cannot be read (%s): %s: %s' % (path, type(e).__name__, e), EXIT_NO_PROFILE)
    if root.tag != 'ActionMaps':
        raise GameDataError('The profile %s is not a control profile (its root is <%s>).' % (path, root.tag),
                            EXIT_NO_PROFILE)
    return profile_bindings(root)


def read_saved(path):
    """The game's saved profile's rebinds: {'read': bool, 'why': None | 'missing' | 'unreadable',
    'bindings': profile_bindings() of it, {} when not read}. Never raises: a missing, unreadable, over-large
    (SAVED_MAX), empty, cut or non-XML file, or one whose root is not <ActionMaps>, is not read, and every
    binding is then the game's stock one. Opened with full sharing; nothing of its path is returned."""
    def unread(why):
        return {'read': False, 'why': why, 'bindings': {}}

    if path is None:
        return unread('missing')
    try:
        with open_shared(path) as f:
            raw = _read(f, SAVED_MAX + 1)
    except FileNotFoundError:
        return unread('missing')
    except (OSError, ValueError):
        return unread('unreadable')
    if len(raw) > SAVED_MAX:
        return unread('unreadable')
    try:
        root = ET.fromstring(raw)
        if root.tag != 'ActionMaps':
            return unread('unreadable')
        bindings = profile_bindings(root)
    except (ET.ParseError, ValueError, LookupError, RecursionError, MemoryError, TypeError):
        # LookupError: an XML declaration naming an encoding Python does not know (review T792 F1);
        # UnicodeError is a ValueError
        return unread('unreadable')
    return {'read': True, 'why': None, 'bindings': bindings}


def read_list(path):
    """(the existing list as a dict or None, its bytes or None)."""
    try:
        with open(path, 'rb') as f:
            raw = f.read(LIST_MAX + 1)
    except OSError:
        return None, None
    if len(raw) > LIST_MAX:
        return None, raw
    try:
        doc = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError):
        return None, raw
    return (doc if usable_list(doc) else None), raw


def write_atomic(path, data):
    """Write bytes through a temporary file in the same folder and a rename, so a reader never sees half
    a file. On Windows the rename fails while another handle holds the old file open (the dashboard's
    server reading it): it is retried for about two seconds (tools/regen_cards.py's method)."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name + '.', suffix=PART, dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(40):
            try:
                os.replace(tmp, str(path))
                return
            except PermissionError:
                if attempt == 39 or path.is_dir():
                    raise
                time.sleep(0.05)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def sweep_parts(path, min_age=None):
    """Remove the temporary files a killed run left beside `path`: only those at least SWEEP_AGE seconds
    old. A run's own temporary file lives from its write to its rename (milliseconds), so a run writing
    the same list at the same moment never loses its file to this sweep."""
    path = Path(path)
    min_age = SWEEP_AGE if min_age is None else min_age
    now = time.time()
    for p in path.parent.glob('.' + path.name + '.*' + PART):
        try:
            if now - p.stat().st_mtime >= min_age:
                p.unlink()
        except OSError:
            pass


def peak_memory():
    """This process's peak working set in bytes (GetProcessMemoryInfo on Windows, getrusage
    elsewhere), or None."""
    if sys.platform == 'win32':
        class Counters(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                        ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
        try:
            fn = _kernel32.K32GetProcessMemoryInfo
            fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            fn.restype = wintypes.BOOL
            _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            c = Counters()
            c.cb = ctypes.sizeof(Counters)
            if fn(_kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb):
                return int(c.PeakWorkingSetSize)
        except (OSError, AttributeError):
            pass
        return None
    try:
        import resource
    except ImportError:
        return None
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return r if sys.platform == 'darwin' else r * 1024


def _time_up(seconds):
    sys.stderr.write('gamedata.py actions: the time limit of %g s was reached; nothing was written.\n' % seconds)
    sys.stderr.flush()
    os._exit(EXIT_TIME)                                  # the child ends itself: the service ends no process


def _cost(t0):
    """The command's last line on stdout, on success and on failure alike: its wall time and peak
    working set (the dashboard's service keeps a child's last lines for its log)."""
    peak = peak_memory()
    print('done in %.2f s, peak %s' % (time.perf_counter() - t0, '%d MB' % round(peak / 1e6) if peak else 'not known'))
    sys.stdout.flush()


def cmd_actions(args):
    t0 = time.perf_counter()
    if args.time_limit:
        timer = threading.Timer(args.time_limit, _time_up, (args.time_limit,))
        timer.daemon = True
        timer.start()                                    # before anything is read
    for stream in (sys.stdout, sys.stderr):
        # Piped (as the service runs it), the streams use the system's code page: a path outside it
        # must not turn a written list into a traceback.
        try:
            stream.reconfigure(errors='backslashreplace')
        except (AttributeError, ValueError, OSError):
            pass
    out = Path(args.out)
    try:
        rig = read_rig(args.rig)
        profile = read_profile(args.mapping)
        previous, old_raw = read_list(out)
        if old_raw is not None and previous is None:
            print('The existing list %s is damaged or of another schema: it is not used, and is rebuilt.' % out)
        try:
            game = read_game(args.p4k)
        except GameDataError as e:
            if e.exit_code != EXIT_NO_GAME:
                raise
            if previous is None:
                raise GameDataError('%s  No list to keep the game part of: nothing written.' % e.message, EXIT_NO_GAME)
            print('The game\'s files could not be read (%s): the game part of the existing list is kept, '
                  'and the profile and rig parts are rebuilt.' % e.message)
            game = None
        saved = read_saved(args.saved)
        if saved['why'] == 'unreadable':
            print("The game's saved profile could not be read: every keyboard, mouse and gamepad binding is "
                  "listed as the game's stock one.")
        hand = read_hand(args.lists)
        if not hand['read'] and game is not None:
            print('The hand table could not be read (%s): no lists are written, and the problem is listed.' % hand['why'])
        doc = build_actions(game, profile, rig, previous, saved=saved, hand=hand)
    except GameDataError as e:
        _cost(t0)
        print(e.message, file=sys.stderr)
        return e.exit_code
    meta = doc['_meta']
    for name in meta['unsorted']:
        print('WARNING: actionmap %s is in no scope of SCOPE (new in this build?): listed as "new".' % name)
    data = dump(doc).encode('utf-8')
    c = meta['counts']['total']
    summary = ('%d groups, %d listed: %d bound, %d not bound, %d stock, %d cleared; %d hidden; %d problems'
               % (meta['counts']['groups'], c['listed'], c['bound'], c['unbound'], c['stock'], c['cleared'],
                  c['hidden'], len(meta['problems'])))
    code = 0
    if data == old_raw:
        print('%s is current (%s).' % (out, summary))
    elif args.check:
        old_lines = old_raw.decode('utf-8', 'replace').split('\n') if old_raw else []
        new_lines = data.decode('utf-8').split('\n')
        differ = sum(1 for i in range(max(len(old_lines), len(new_lines)))
                     if i >= len(old_lines) or i >= len(new_lines) or old_lines[i] != new_lines[i])
        print('%s would change: %s (%d of %d lines differ). Nothing written.'
              % (out, summary, differ, len(new_lines)) if old_raw else '%s would be written: %s. Nothing written.' % (out, summary))
        code = EXIT_DIFFERS
    else:
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            sweep_parts(out)
            write_atomic(out, data)
        except OSError as e:
            _cost(t0)
            print('%s could not be written: %s' % (out, e), file=sys.stderr)
            return EXIT_FAILED
        print('Wrote %s (%s, build %s%s).' % (out, summary, meta['build'].get('version'),
                                               '' if meta['game_read'] else ', game part kept'))
    _cost(t0)
    return code


def seconds(text):
    """--time-limit: a finite number of seconds, 0 to 10^6 (0: no limit)."""
    n = _number(text)
    if n is None or not 0 <= n <= 1e6:
        raise argparse.ArgumentTypeError('a number of seconds from 0 to 1000000, not %r' % text)
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('command', choices=('catalog', 'check', 'actions'))
    installed = LIVE / 'Data.p4k' if LIVE else None
    ap.add_argument('--p4k', type=Path, default=installed,
                    help='path to Data.p4k (default: in the LIVE folder SCDASH_LIVE names, else this install)')
    ap.add_argument('--mapping', type=Path, default=ROOT / 'MOZA.xml', help='profile to check (default: MOZA.xml)')
    ap.add_argument('--rig', type=Path, default=ROOT / 'dashboard' / 'web' / 'rig' / 'rig.json',
                    help='actions: the rig data (default: dashboard/web/rig/rig.json)')
    ap.add_argument('--out', type=Path, default=ROOT / 'dashboard' / 'data' / 'rig' / 'actions.json',
                    help='actions: the list to write (default: dashboard/data/rig/actions.json)')
    ap.add_argument('--saved', type=Path, default=SAVED,
                    help="actions: the game's saved profile, for the keyboard, mouse and gamepad bindings the user "
                         'changed (default: Profiles/default/actionmaps.xml of the same install)')
    ap.add_argument('--lists', type=Path, default=HAND,
                    help='actions: the hand table of the keyboard-only, ground and tool lists (default: '
                         'dashboard/reference/keys.hand.json)')
    ap.add_argument('--check', action='store_true', help='actions: build in memory, write nothing; exit 10 if it would change')
    ap.add_argument('--time-limit', type=seconds, default=None, metavar='SECONDS',
                    help='actions: end with exit 17 when this much time has passed (0: no limit)')
    args = ap.parse_args(argv)
    if args.command == 'actions':
        code = cmd_actions(args)
        if code == EXIT_NO_GAME and args.p4k is installed:   # said here: the section above is hashed (builder_code_hash)
            print(not_found(installed, P4K_FLAG), file=sys.stderr)
        return code
    try:
        return cmd_catalog(args) if args.command == 'catalog' else cmd_check(args)
    except GameDataError as e:                           # as the sys.exit("text") it replaced: text, exit 1
        print(e.message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
