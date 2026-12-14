"""cockpit_preset.py - keep the AB6's "Star Citizen" preset of MOZA Cockpit in the repo, and check
that Cockpit and the base hold what the repo holds.

WHY THIS EXISTS
  The AB6 base's force-feedback settings live in three places that must agree (cockpit/CLAUDE.md):
    1. the base itself (its own memory, read here through MOZA's SDK, read-only);
    2. Cockpit's device file, `Documents\\MOZA Cockpit 2.0\\DeviceParameter\\AB6\\<base id>.json`
       (14 of the values, for one base; its name is the base's hardware id, never printed here);
    3. Cockpit's preset, `Documents\\MOZA Cockpit 2.0\\PresetLibrary\\<uuid>.preset`, listed in
       `PresetIndex.index` (200 device settings and 143 telemetry settings).
  The repo tracks file 3 byte for byte as `cockpit/MOZA_AB6_Star_Citizen.preset`. Cockpit's sliders
  are the way to change the settings: one touch writes the base and the device file, and Cockpit's
  auto-save writes the preset 4 s later [seen 2026-12-13, T702].

COMMANDS (from the project root; Python 3.8+, standard library only)
  python tools/cockpit_preset.py check [--base]   compare; writes nothing anywhere
  python tools/cockpit_preset.py pull             Cockpit's preset -> the repo's copy
  python tools/cockpit_preset.py install --yes    the repo's copy -> Cockpit's preset (A TRIAL: see
                                                  cockpit/CLAUDE.md; Cockpit must be quit first)
  Every command takes --cockpit <folder> (Cockpit's `MOZA Cockpit 2.0` folder; found by itself on
  Windows from the Documents known folder) and --repo-file <path>.

check: one line per setting that is not the same everywhere, then a count of the rest.
    OK               the same in every source that has it                                     exit 0
    PRESET-DIFF      repo vs Cockpit's preset: a key of device_params or telemetry_params (a key
                     on one side only counts), name, devices, uuid; `date` never counts        exit 1
    DEVICE-FILE-DIFF repo vs a device file's device_params, on keys both hold                 exit 1
    BASE-DIFF        repo vs the base (--base), on device_params keys the SDK lists readable   exit 1
    NOT-ON-BASE      device_params keys the SDK lists no parameter for: one line, a count      exit 0
    NO-REPO-FILE     the repo's copy is missing: run pull                                      exit 1
    NO-PRESET        Cockpit's library has no entry with the repo file's name and AB6          exit 1
    NOT-LOADED       lastLoadPresets.json names another device preset for a base               exit 1
    IDLE-AT-START    user.json preset.loadLastOnStartup is not true: Cockpit loads its idle
                     preset at every start                                                     exit 1
  Values compare as numbers: [75], 75 and 75.0 are the same; a list compares element by element;
  false and true are 0 and 1. One exception, against the base only (the lead's ruling, T704): a
  `Main_VariablePointCurve_*` list reads as [N, x1, y1, ... xN, yN] and then unused padding
  [inferred]; when the repo and the base give the same N and the same N points, only the padding
  differs (the preset pads with 0, the base with 255 [seen 2026-12-13]) and that is a NOTE line; a
  changed point or a different N is a BASE-DIFF. With --base and no base found:
  `BASE: not read (<reason>)`, and the exit code comes from the other sources. NOTE lines (that
  padding, a device file or lastLoadPresets.json that cannot be read, a base parameter listed but
  not readable, a read that failed) are information and change no exit code.

Nothing printed holds a hardware id, an account name or a path under the user's profile: device
files are "device file 1", bases in lastLoadPresets.json "base 1", folders are named generically.
"""

import argparse
import csv
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_FILE = ROOT / "cockpit" / "MOZA_AB6_Star_Citizen.preset"
PRESET_NAME = "Star Citizen"
DEVICE = "AB6"
COCKPIT_DIR = "MOZA Cockpit 2.0"
FOLDERID_DOCUMENTS = "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"
TOP_KEYS = frozenset(("date", "device_params", "device_type", "devices", "games", "name",
                      "product_type", "schemaVersion", "telemetry_params", "uuid", "vehicles",
                      "version"))
PARAM_GROUPS = ("device_params", "telemetry_params")
COCKPIT_PROCESSES = ("moza cockpit.exe", "cockpit-native.exe")
MAX_BYTES = 4 * 1024 * 1024          # no Cockpit file seen is near this (the preset: 19,582 bytes)
READ_TIMEOUT_MS = 300                # one parameter read from the base (T700's readall.py)
REPLACE_TRIES = 20                   # a rename retried for about two seconds while a reader holds the file
HEX_ID = re.compile(r"[0-9A-Fa-f]{12,}")
CURVE_PREFIX = "Main_VariablePointCurve_"
SAFE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,60}$")
# The fence's shape of every top-level field, as the 2026-12-13 preset has it (T705's review):
# nothing in them may carry a name, a path or an id but the preset's own uuid.
TOP_TEXT = {
    "date": re.compile(r"^[0-9]{1,12}$"),                     # Unix seconds, as text
    "device_type": re.compile(r"^[A-Za-z]{1,16}$"),           # "Base"
    "name": re.compile(r"^[A-Za-z0-9 ()._-]{1,40}$"),         # "Star Citizen"
    "product_type": re.compile(r"^[A-Z0-9]{1,12}$"),          # "AS23V2"
    "schemaVersion": re.compile(r"^[0-9]{1,4}(\.[0-9]{1,4}){0,3}$"),
    "version": re.compile(r"^[0-9]{1,4}(\.[0-9]{1,4}){0,3}$"),
    "uuid": re.compile(r"^\{[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}$"),
    "vehicles": re.compile(r"^$"),                            # empty: no aircraft named
}
DEVICE_NAME = re.compile(r"^[A-Z0-9]{1,8}$")                   # an entry of `devices`, "AB6"
MAX_GAMES = 4                                                  # `games` holds empty strings only
SETTING_KEY = {"device_params": re.compile(r"^Main_[A-Za-z0-9_-]{1,96}$"),
               "telemetry_params": re.compile(r"^[a-z][a-z0-9_-]{1,96}$")}
EXIT_STATUSES = ("PRESET-DIFF", "DEVICE-FILE-DIFF", "BASE-DIFF", "NO-REPO-FILE", "NO-PRESET",
                 "NOT-LOADED", "IDLE-AT-START")


class Refusal(Exception):
    """A command refused, with the reason; nothing was written."""


# -- finding things ------------------------------------------------------------------------------

def documents_folder():
    """The user's Documents folder from the Windows known folder, or None off Windows or when it
    cannot be read."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        import uuid

        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                        ("d", ctypes.c_ubyte * 8)]

        u = uuid.UUID(FOLDERID_DOCUMENTS)
        guid = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)):
            return None
        try:
            return Path(out.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(out)
    except (OSError, AttributeError, ValueError):
        return None


def cockpit_folder(given=None):
    """(folder or None, how it is named in the output). The output never prints the real path."""
    if given is not None:
        return (given if given.is_dir() else None), "the folder given with --cockpit"
    docs = documents_folder()
    if docs is None:
        return None, "Documents\\" + COCKPIT_DIR + " (not looked for: Cockpit runs on Windows only)"
    folder = docs / COCKPIT_DIR
    return (folder if folder.is_dir() else None), "Documents\\" + COCKPIT_DIR


def named(path):
    """A path as printed: relative to the repo when inside it, else only its file name."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return "(given) " + path.name


def masked(text):
    """An error text with any long hex run (a hardware id) taken out."""
    return HEX_ID.sub("<id>", str(text))


# -- reading -------------------------------------------------------------------------------------

def _refuse_constant(name):
    raise ValueError("not JSON: " + name)


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not JSON: " + text)
    return value


def read_bytes(path):
    with open(path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("over %d bytes" % MAX_BYTES)
    return data


def _no_duplicates(pairs):
    """An object from its pairs, refusing a key given twice (json would keep the last silently,
    while pull copies the raw bytes, both copies included)."""
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("a key given twice: %s" % safe_name(key))
        out[key] = value
    return out


def parse(data):
    """Strict JSON from bytes: NaN, Infinity, numbers that overflow to infinity and a key given
    twice in one object are refused, and nesting deep enough to exhaust Python's recursion is a
    ValueError, not a RecursionError."""
    try:
        return json.loads(data, parse_constant=_refuse_constant, parse_float=_finite_float,
                          object_pairs_hook=_no_duplicates)
    except RecursionError:
        raise ValueError("nested too deeply") from None


def safe_name(key):
    """A key as printed: itself when it is a plain name with no hex run, else a placeholder (a
    refused key may be a hardware id or a path)."""
    if isinstance(key, str) and SAFE_NAME.match(key) and not HEX_ID.search(key):
        return key
    return "(a name not printed)"


def read_json(path):
    return parse(read_bytes(path))


def norm(value):
    """A value as it is compared: numbers (and booleans) as floats, a one-element list as its
    element, any other list element by element."""
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, (list, tuple)):
        items = tuple(norm(v) for v in value)
        return items[0] if len(items) == 1 else items
    return value


def same(a, b):
    a, b = norm(a), norm(b)
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def show(value):
    if value is ABSENT:
        return "(absent)"
    return json.dumps(value, separators=(",", ":"))


ABSENT = object()


# -- the fence (pull and install) ----------------------------------------------------------------

def fence(data):
    """The preset parsed, or Refusal naming what is wrong (never a refused value, nor a key that
    could be an id or a path). Refused: not strict JSON (`parse`: a key given twice anywhere, NaN,
    nesting too deep), not an object, a top-level key outside TOP_KEYS or missing, a top-level text
    not of the shape the preset of 2026-12-13 has (TOP_TEXT: `vehicles` empty, `uuid` a braced
    uuid, ...), `devices` not short device names or without AB6, `games` naming a game, a setting
    name outside SETTING_KEY or holding a hex run of 12 or more, or a string (or an object)
    anywhere inside device_params or telemetry_params. This keeps names, paths and ids out of the
    tracked file (T705's review)."""
    try:
        preset = parse(data)
    except ValueError as e:
        raise Refusal("not valid JSON (%s)" % masked(e)) from None
    if not isinstance(preset, dict):
        raise Refusal("not a JSON object")
    extra = sorted(set(preset) - TOP_KEYS)
    if extra:
        raise Refusal("a top-level key outside the twelve allowed: %s" % safe_name(extra[0]))
    missing = sorted(TOP_KEYS - set(preset))
    if missing:
        raise Refusal("a top-level key is missing: %s" % missing[0])
    for key, shape in sorted(TOP_TEXT.items()):
        if not isinstance(preset[key], str) or not shape.match(preset[key]):
            raise Refusal("`%s` is not of the shape the preset has (not printed)" % key)
    devices = preset["devices"]
    if (not isinstance(devices, list) or not 1 <= len(devices) <= 8
            or not all(isinstance(d, str) and DEVICE_NAME.match(d) for d in devices)):
        raise Refusal("`devices` is not a short list of device names (not printed)")
    if DEVICE not in devices:
        raise Refusal("%s is not in `devices`" % DEVICE)
    games = preset["games"]
    if not isinstance(games, list) or len(games) > MAX_GAMES or any(g != "" for g in games):
        raise Refusal("`games` names a game or is not a short list of empty names (not printed)")
    for group in PARAM_GROUPS:
        params = preset[group]
        if not isinstance(params, dict):
            raise Refusal("`%s` is not an object" % group)
        for n, (key, value) in enumerate(params.items(), 1):
            if not SETTING_KEY[group].match(key) or HEX_ID.search(key):
                raise Refusal("setting %d of %s has a name outside the pattern (not printed)" % (n, group))
            if not _numbers_only(value):
                raise Refusal("a string or an object inside %s: %s" % (group, key))
    return preset


def _numbers_only(value, depth=0):
    if isinstance(value, (bool, int, float)):
        return True
    if isinstance(value, list) and depth < 8:
        return all(_numbers_only(v, depth + 1) for v in value)
    return False


# -- Cockpit's library ---------------------------------------------------------------------------

def library_entry(cockpit, name=None, uuid=None, by_uuid_only=False):
    """(entry, path of its preset file) from PresetIndex.index, or (None, reason). An entry is
    taken by its uuid when one matches; else, unless by_uuid_only, the one entry with this name
    and AB6 in its devices."""
    index_path = cockpit / "PresetLibrary" / "PresetIndex.index"
    try:
        index = read_json(index_path)
        entries = [e for e in index["presets"] if isinstance(e, dict)]
    except (OSError, ValueError, KeyError, TypeError) as e:
        return None, "PresetIndex.index not read (%s)" % masked(type(e).__name__)
    match = [e for e in entries if uuid and e.get("uuid") == uuid]
    if not match and not by_uuid_only:
        match = [e for e in entries
                 if e.get("name") == name and DEVICE in (e.get("devices") or [])]
        if len(match) > 1:
            return None, "%d presets named %r for the %s, none with the repo file's uuid" % (
                len(match), name, DEVICE)
    if not match:
        if by_uuid_only:
            return None, "no entry with the repo file's uuid %s" % uuid
        return None, "no entry named %r with %s in its devices" % (name, DEVICE)
    entry = match[0]
    file_name = entry.get("file_path")
    if (not isinstance(file_name, str) or not file_name.endswith(".preset")
            or file_name != Path(file_name).name or "/" in file_name or "\\" in file_name
            or file_name.startswith(".")):
        return None, "the entry's file_path is not a plain .preset file name"
    return entry, cockpit / "PresetLibrary" / file_name


# -- check ---------------------------------------------------------------------------------------

def open_base():
    """The real base, read-only: (parameters [(id, name, readable, writable)], read(id) -> value,
    close()). Imports ffb/scffb/moza.py without writing a .pyc. The base is a reader: it takes no
    hold on the base, so it opens beside a running force-feedback service, and it can send nothing
    (ffb plan 13.18 L4)."""
    sys.dont_write_bytecode = True
    ffb = str(ROOT / "ffb")
    if ffb not in sys.path:
        sys.path.insert(0, ffb)
    from scffb import moza                   # noqa: E402 (only the read calls are used)
    mb = moza.MozaBase(reader=True)
    try:
        mb.open()
        rows = mb.sdk.parameters(mb.handle)
    except BaseException:
        mb.close()
        raise
    return rows, (lambda pid: mb.sdk.read(mb.handle, pid, READ_TIMEOUT_MS)), mb.close


def curve_points(value):
    """The points of a variable-point curve, [N, x1, y1, ... xN, yN] (its first 1+2N values), or
    None when the value does not read as one. The shape is inferred from the AB6's two curves
    (2026-12-13, 2:48 PM): the preset pads them to 21 values with 0, the base with 255."""
    if not isinstance(value, list) or not value:
        return None
    n = value[0]
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n != int(n) or n < 0:
        return None
    size = 1 + 2 * int(n)
    return value[:size] if size <= len(value) else None


def curve_points_agree(key, a, b):
    """True when `key` is a `Main_VariablePointCurve_*` parameter, both values read as curves with
    the same N, and their N points are the same: they differ only in the padding after them. Used
    for the base only; two preset files are compared whole."""
    if not key.startswith(CURVE_PREFIX):
        return False
    pa, pb = curve_points(a), curve_points(b)
    return pa is not None and pb is not None and same(pa[0], pb[0]) and same(pa, pb)


def read_base(repo_params, base_opener):
    """{key: value read}, the keys not on the base, listed-but-unreadable keys, failed reads; or
    raises with the reason. Every value is collected before anything is printed: MOZA's SDK
    session points standard output at the null device (ffb/scffb/moza.py, quiet())."""
    rows, read, close = base_opener()
    try:
        by_name = {}
        for pid, name, readable, _writable in rows:
            by_name.setdefault(name, (pid, readable))
        values, missing, unreadable, failed = {}, [], [], []
        for key in repo_params:
            if key not in by_name:
                missing.append(key)
            elif not by_name[key][1]:
                unreadable.append(key)
            else:
                try:
                    values[key] = read(by_name[key][0])
                except Exception:              # one failed read is told, never retried
                    failed.append(key)
        return values, missing, unreadable, failed
    finally:
        close()


def cmd_check(repo_file, cockpit_given, base=False, base_opener=open_base, out=print):
    counts = dict.fromkeys(EXIT_STATUSES + ("NOT-ON-BASE",), 0)
    lines, notes = [], []

    def flag(status, text):
        counts[status] += 1
        lines.append("%-16s %s" % (status, text))

    out("Repo file:        %s" % named(repo_file))
    try:
        repo = parse(read_bytes(repo_file))
        if not isinstance(repo, dict):
            raise ValueError("not a JSON object")
        for group in PARAM_GROUPS:
            if not isinstance(repo.get(group, {}), dict):
                raise ValueError("its %s is not an object" % group)
    except FileNotFoundError:
        out("")
        out("%-16s the repo's copy is missing: run `python tools/cockpit_preset.py pull`" % "NO-REPO-FILE")
        return 1
    except OSError as e:                     # the text only: an OSError's str holds the path
        out("ERROR the repo file cannot be read: %s (%s)" % (type(e).__name__, masked(e.strerror or "")))
        return 1
    except ValueError as e:
        out("ERROR the repo file cannot be read: %s" % masked(e))
        return 1
    folder, label = cockpit_folder(cockpit_given)
    out("Cockpit's folder: %s%s" % (label, "" if folder else " - not found"))

    settings = set()                         # every compared setting, for the count of the rest
    differing = set()
    for group in PARAM_GROUPS:
        settings.update("%s.%s" % (group, k) for k in (repo.get(group) or {}))
    settings.update(("name", "devices", "uuid"))

    # Cockpit's preset.
    if folder is None:
        flag("NO-PRESET", "Cockpit's folder was not found (pass --cockpit <folder>)")
    else:
        entry, where = library_entry(folder, repo.get("name"), repo.get("uuid"))
        cockpit_preset = None
        if entry is None:
            flag("NO-PRESET", "Cockpit's library: %s" % where)
        else:
            try:
                cockpit_preset = read_json(where)
                if not isinstance(cockpit_preset, dict):
                    raise ValueError("not a JSON object")
                if not all(isinstance(cockpit_preset.get(g, {}), dict) for g in PARAM_GROUPS):
                    raise ValueError("a settings group is not an object")
            except (OSError, ValueError) as e:
                cockpit_preset = None            # a file read but refused is not compared
                flag("NO-PRESET", "the library's preset file is not read (%s)" % masked(type(e).__name__))
        if cockpit_preset is not None:
            for key in ("name", "devices", "uuid"):
                a, b = repo.get(key, ABSENT), cockpit_preset.get(key, ABSENT)
                if a is ABSENT or b is ABSENT or not same(a, b):
                    differing.add(key)
                    flag("PRESET-DIFF", "%s  repo %s  Cockpit's preset %s" % (key, show(a), show(b)))
            for group in PARAM_GROUPS:
                mine, theirs = repo.get(group) or {}, cockpit_preset.get(group) or {}
                for key in sorted(set(mine) | set(theirs)):
                    a, b = mine.get(key, ABSENT), theirs.get(key, ABSENT)
                    if a is ABSENT or b is ABSENT or not same(a, b):
                        settings.add("%s.%s" % (group, key))
                        differing.add("%s.%s" % (group, key))
                        flag("PRESET-DIFF", "%s.%s  repo %s  Cockpit's preset %s"
                             % (group, key, show(a), show(b)))

        # Cockpit's device files, "device file 1" and so on, in name order; never the name.
        repo_params = repo.get("device_params") or {}
        device_dir = folder / "DeviceParameter" / DEVICE
        files = sorted(device_dir.glob("*.json")) if device_dir.is_dir() else []
        if not files:
            notes.append("NOTE  no device file for the %s in Cockpit's folder" % DEVICE)
        for n, path in enumerate(files, 1):
            try:
                params = read_json(path)["device_params"]
                if not isinstance(params, dict):
                    raise TypeError("device_params")
            except (OSError, ValueError, KeyError, TypeError) as e:
                notes.append("NOTE  device file %d not read (%s)" % (n, masked(type(e).__name__)))
                continue
            for key in sorted(set(params) & set(repo_params)):
                if not same(repo_params[key], params[key]):
                    differing.add("device_params." + key)
                    flag("DEVICE-FILE-DIFF", "device_params.%s  repo %s  device file %d %s"
                         % (key, show(repo_params[key]), n, show(params[key])))

        # Which preset Cockpit has loaded on each base.
        try:
            loaded = read_json(folder / "PresetLibrary" / "lastLoadPresets.json")
            if not isinstance(loaded, dict):
                raise TypeError("not an object")
            for n, (_base_id, value) in enumerate(sorted(loaded.items()), 1):
                got = value.get("device") if isinstance(value, dict) else None
                if got != repo.get("uuid"):
                    flag("NOT-LOADED", "base %d has another device preset loaded: %s"
                         % (n, show(got if isinstance(got, str) else None)))
        except FileNotFoundError:
            notes.append("NOTE  lastLoadPresets.json not found: which preset is loaded is not known")
        except (OSError, ValueError, TypeError, AttributeError) as e:
            notes.append("NOTE  lastLoadPresets.json not read (%s)" % masked(type(e).__name__))

        # Whether Cockpit loads the last preset at its start.
        try:
            start = read_json(folder / "user.json")["preset"]["loadLastOnStartup"]
            why = "" if start is True else "is %s" % show(start)
        except FileNotFoundError:
            start, why = None, "user.json not found"
        except (OSError, ValueError, KeyError, TypeError) as e:
            start, why = None, "not read (%s)" % masked(type(e).__name__)
        if start is not True:
            flag("IDLE-AT-START", "user.json preset.loadLastOnStartup %s: Cockpit loads its idle "
                 "preset (intensity 70, Spring 50, Damper 30) at every start" % why)

    # The base, read-only.
    if base:
        repo_params = repo.get("device_params") or {}
        try:
            values, missing, unreadable, failed = read_base(repo_params, base_opener)
        except Exception as e:
            out("BASE: not read (%s: %s)" % (type(e).__name__, masked(e) or "no detail"))
        else:
            out("BASE: read %d of the repo file's %d device_params" % (len(values), len(repo_params)))
            padded = []
            for key in sorted(values):
                if not same(repo_params[key], values[key]):
                    if curve_points_agree(key, repo_params[key], values[key]):
                        padded.append(key)
                        continue
                    differing.add("device_params." + key)
                    flag("BASE-DIFF", "device_params.%s  repo %s  base %s"
                         % (key, show(repo_params[key]), show(values[key])))
            if missing:
                counts["NOT-ON-BASE"] = len(missing)
                lines.append("%-16s %d of the repo file's device_params have no parameter on the "
                             "base (told, not counted)" % ("NOT-ON-BASE", len(missing)))
            if padded:
                notes.append("NOTE  %d curves agree on their points and differ only after them, in "
                             "values taken to be unused padding [inferred]: %s"
                             % (len(padded), ", ".join(padded)))
            if unreadable:
                notes.append("NOTE  %d device_params are listed on the base but not readable"
                             % len(unreadable))
            if failed:
                notes.append("NOTE  %d reads from the base failed: %s" % (len(failed), ", ".join(failed)))

    ok = len(settings - differing)
    out("")
    out("OK: %d   " % ok + "   ".join("%s: %d" % (s, counts[s]) for s in
                                       ("PRESET-DIFF", "DEVICE-FILE-DIFF", "BASE-DIFF", "NOT-ON-BASE")))
    for line in lines + notes:
        out(line)
    problems = sum(counts[s] for s in EXIT_STATUSES)
    out("")
    out("Cockpit holds what the repo holds." if not problems else "%d problem(s) - see above." % problems)
    return 1 if problems else 0


# -- writing -------------------------------------------------------------------------------------

def write_through_temp(path, data):
    """Write `data` to `path` through a temporary file in the same folder and a rename, retried
    for about two seconds while a reader holds the old file. The temporary file is removed on
    failure."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".cockpit_preset-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(tmp, str(path))
                break
            except PermissionError:
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(0.1)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    if read_bytes(path) != data:
        raise OSError("the file written does not read back the same")


def cmd_pull(repo_file, cockpit_given, out=print):
    """Cockpit's preset -> the repo file, byte for byte, through the fence."""
    folder, label = cockpit_folder(cockpit_given)
    if folder is None:
        raise Refusal("Cockpit's folder was not found (%s); pass --cockpit <folder>" % label)
    name, uuid = PRESET_NAME, None
    if repo_file.exists():
        try:
            mine = read_json(repo_file)
            name, uuid = mine.get("name", PRESET_NAME), mine.get("uuid")
        except (OSError, ValueError, AttributeError):
            pass                                # an unreadable repo file is replaced
    entry, where = library_entry(folder, name, uuid)
    if entry is None:
        raise Refusal("Cockpit's library: %s" % where)
    try:
        data = read_bytes(where)
    except (OSError, ValueError) as e:
        raise Refusal("the library's preset file is not read (%s)" % masked(type(e).__name__)) from None
    fence(data)
    if repo_file.exists() and read_bytes(repo_file) == data:
        out("%s already holds Cockpit's preset, byte for byte: nothing written." % named(repo_file))
        return 0
    repo_file.parent.mkdir(parents=True, exist_ok=True)
    write_through_temp(repo_file, data)
    out("Pulled Cockpit's preset %r (%d bytes) into %s." % (entry.get("name"), len(data), named(repo_file)))
    out("Next: `python tools/cockpit_preset.py check`, then `git diff` shows what moved.")
    return 0


def running_processes():
    """Lower-case image names of the running processes. Windows: `tasklist`; elsewhere Cockpit
    cannot run, so the list is empty. Raises OSError when the list cannot be read."""
    if sys.platform != "win32":
        return []
    done = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=30)
    if done.returncode != 0:
        raise OSError("tasklist exited %d" % done.returncode)
    text = done.stdout.decode("utf-8", "replace")
    return [row[0].lower() for row in csv.reader(io.StringIO(text)) if row]


def default_backup_root():
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "scbot-cockpit" / "backup" if local else None


def cmd_install(repo_file, cockpit_given, yes=False, processes=running_processes,
                backup_root=None, out=print, now=time.localtime):
    """The repo file -> Cockpit's preset, byte for byte, after a dated backup. A TRIAL routine."""
    try:
        data = read_bytes(repo_file)
    except FileNotFoundError:
        raise Refusal("the repo's copy is missing: %s" % named(repo_file)) from None
    except (OSError, ValueError) as e:
        raise Refusal("the repo's copy is not read (%s)" % masked(type(e).__name__)) from None
    preset = fence(data)
    if not yes:
        raise Refusal("install writes into MOZA Cockpit's preset library: run it again with --yes")
    try:
        running = set(processes())
    except (OSError, subprocess.SubprocessError) as e:
        raise Refusal("cannot tell whether MOZA Cockpit runs (%s)" % masked(type(e).__name__)) from None
    up = sorted(p for p in COCKPIT_PROCESSES if p in running)
    if up:
        raise Refusal("MOZA Cockpit runs (%s): quit it from its tray icon (closing the window "
                      "only hides it), then run install again" % ", ".join(up))
    folder, label = cockpit_folder(cockpit_given)
    if folder is None:
        raise Refusal("Cockpit's folder was not found (%s); pass --cockpit <folder>" % label)
    entry, where = library_entry(folder, uuid=preset["uuid"], by_uuid_only=True)
    if entry is None:
        raise Refusal("Cockpit's library: %s. Use the import of Cockpit's Preset Library, "
                      "then Load" % where)
    if not where.is_file():
        raise Refusal("the library's preset file is missing, so no backup can be made")
    default = backup_root is None
    root = default_backup_root() if default else backup_root
    if root is None:
        raise Refusal("LOCALAPPDATA is not set, so there is no backup folder")
    stamp = time.strftime("%Y%m%d-%H%M%S", now())
    target, n = root / stamp, 1
    while target.exists():
        n += 1
        target = root / ("%s-%d" % (stamp, n))
    target.mkdir(parents=True)
    old = read_bytes(where)
    (target / where.name).write_bytes(old)
    if (target / where.name).read_bytes() != old:
        raise OSError("the backup does not read back the same: nothing installed")
    shown = ("%%LOCALAPPDATA%%\\scbot-cockpit\\backup\\%s" % target.name if default
             else "<backup folder>/%s" % target.name)
    out("Backed up Cockpit's preset to %s." % shown)
    if old == data:
        out("Cockpit's preset already held the repo's copy, byte for byte: nothing else written.")
    else:
        write_through_temp(where, data)
        out("Installed %s over Cockpit's preset %r (%d bytes)." % (named(repo_file), preset["name"], len(data)))
    out("Next (a TRIAL routine, cockpit/CLAUDE.md): start MOZA Cockpit; with Load last preset on "
        "startup on it applies the preset to the base. Then run "
        "`python tools/cockpit_preset.py check --base`. If the base did not follow: Cockpit's Preset "
        "Library, choose the preset, Load Now.")
    return 0


# -- main ----------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("check", "compare the repo's copy, Cockpit's preset and device file, and "
                                 "(with --base) the base; writes nothing"),
                       ("pull", "copy Cockpit's preset into the repo"),
                       ("install", "copy the repo's preset into Cockpit's library (a trial; needs "
                                   "--yes and Cockpit quit)")):
        p = sub.add_parser(name, help=text, description=text)
        p.add_argument("--cockpit", type=Path, help="Cockpit's `MOZA Cockpit 2.0` folder "
                                                    "(default: found in Documents)")
        p.add_argument("--repo-file", type=Path, default=REPO_FILE,
                       help="the repo's copy (default: cockpit/MOZA_AB6_Star_Citizen.preset)")
        if name == "check":
            p.add_argument("--base", action="store_true",
                           help="also read the base's parameters through MOZA's SDK (read-only)")
        if name == "install":
            p.add_argument("--yes", action="store_true", help="really write into Cockpit's library")
    args = ap.parse_args(argv)
    try:
        if args.command == "check":
            return cmd_check(args.repo_file, args.cockpit, base=args.base)
        if args.command == "pull":
            return cmd_pull(args.repo_file, args.cockpit)
        return cmd_install(args.repo_file, args.cockpit, yes=args.yes)
    except Refusal as e:
        print("REFUSED: %s. Nothing was written." % e)
        return 1
    except OSError as e:                     # the text only: an OSError's file name may be a profile path
        print("ERROR: %s (%s)" % (type(e).__name__, masked(e.strerror or (e.args[0] if e.args else ""))))
        return 1


if __name__ == "__main__":
    sys.exit(main())
