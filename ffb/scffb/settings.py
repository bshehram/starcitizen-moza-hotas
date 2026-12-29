"""ffb/data/settings.json: defaults, validation, clamping, and a whole-file write (plan T693 section
5.6, R31).

    {"schema": 1, "enabled": true, "master": 100, "stream_port": null,
     "effects": {"boost": {"on": true, "strength": 100}, ...},
     "buttons": {"guns1": "base:3", ...}}                        (only when a role is named)

- A missing file is the defaults (status "default"), and a missing key its default. `enabled`
  defaults to true: the user's answer of Dec 13, about 2:08 PM (plan 4.3, G7), so effects start as
  soon as the service runs with the game. With no rig switch (`limits.SWITCH` None) this file is
  the switch.
- `master` and every `strength` are 0 to 100: a number outside is clamped; a value of another type
  (a bool, a string, NaN or an infinity included) is the default. A file with no `master`, or with one
  that is not a number (`null`, as `set` writes it), names none (`names_master`), and so does no file:
  then the master in force is the base's own start (`BASE_START`: 50 on an AB9, whose peak torque is
  twice the AB6's by MOZA's figures [ref]; else the default, 100; plan T1220 section 5.9, the user's answer D1 of Dec 29,
  2026). The start is in memory only (`in_force`, asked by the service and the flight reader): no file is
  written for it. A master a file names, 100 too, is obeyed on every base. `enabled` and each effect's `on`
  are JSON booleans: one that is there and is anything else (1, "true", null) is false, never the
  default. `stream_port` is null or a port number from 1 to 65535, else the default (null).
  `stream_source` chose between the dashboard's own stream reader and CIG's until stage S7 of plan
  T1009 (Dec 19, 2026): a file that still has it, with any value, loads as if it were not there (it
  is not counted as unknown), and it is not written back. An unknown key, at the top, in `effects` or inside an effect, is ignored and
  counted (`Settings.unknown`), and is not written back.
- `buttons` names a role's button in place of the game's bindings (plan T1220 section 5.11): each key one of
  BUTTON_ROLES, each value what `parse_buttons` takes, one pair at most for a role of ONE_PAIR_ROLES. An entry
  that is anything else, and a `buttons` that is no object, is ignored and counted like an unknown key: the file
  stays valid. It is written only when a role is named, so a file with none keeps its bytes.
- A file that is not JSON, not an object, not a regular file (a folder, a link), larger than
  MAX_BYTES, of another `schema` than 1, or not readable is "invalid": `load` then gives back the
  `previous` settings it was handed (the last good ones, or the defaults at the start) with
  `enabled` false, so a broken file means off (G7).
- No setting can raise a magnitude: an effect's magnitude is its own maximum x strength x master,
  and the governor caps the result at HARD_CAP_PCT whatever this file says.
- The effects are `NAMES`: plan section 13.4's fourteen in its table's order, then section
  13.10.4's six mining and salvage effects in its table's order (`laser`, `module`, `tool_mode`,
  `jettison`, `beam`, `tractor`), then the radar ping (`ping`, the user's yes of Dec 13, about
  6:52 PM), then section 13.16.4's wider set in its table's order without the ping, which is
  already here and is not listed twice (`tunnel`, `proximity`, `ground_rush`, `autopilot`,
  `shields`, `master_mode`, `power`, `air_edge`, `liftoff`, `boost_ready`, `switch`, `fuel`):
  thirty-three. Every one is on at 100 by default but `tractor` (`DEFAULT_OFF`: its binding is an
  untried trial, decision N5), which is off at 100 (`buffet` is on since section 13.6; the boost
  kick follows `boost`). A file written with the seven of before, the fourteen of section 13.4 or
  the twenty-one of section 13.10, reads as it did, the new keys at their defaults (`schema`
  stays 1). `effects.EFFECTS` names the same effects in the same order (a test checks it).

`save` writes the whole file through a temporary file in the same folder, then replaces it.
"""
import json
import math
import os
import re
import stat
import tempfile
from collections import namedtuple
from pathlib import Path

SCHEMA = 1
MAX_BYTES = 64 * 1024
# The file's keys, and status.json's, in this order: plan section 13.4's fourteen effects in its
# table's order, section 13.10.4's six (mining and salvage, R69) in its table's order, the radar
# ping, and section 13.16.4's wider set in its table's order (RW8; its `ping` is the one before).
NAMES = ("thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch", "missile_warning",
         "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness", "engines",
         "laser", "module", "tool_mode", "jettison", "beam", "tractor",
         "ping",
         "tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode", "power",
         "air_edge", "liftoff", "boost_ready", "switch", "fuel")
# Effects off by default: `tractor` (section 13.10.3, N5: off until the user reports that the
# throw on js1 2 works in the Golem OX). `buffet` was too until section 13.6 (M3 gave its numbers).
DEFAULT_OFF = ("tractor",)
TOP_KEYS = ("schema", "enabled", "master", "stream_port", "effects", "buttons",
            "stream_source")                 # an old file's, not read (module text)
EFFECT_KEYS = ("on", "strength")
# The roles a button can be named for (`bindings.ROLES`, in its order), and those that take one button
# (`effects.ONE_BUTTON`). This module imports neither: a test holds these equal to them.
BUTTON_ROLES = ("guns1", "guns2", "missile", "mode_toggle", "laser", "laser_type", "module", "jettison", "focused",
                "left", "right", "disintegrate", "fracture", "structural", "salvage_modifier", "tractor", "ping")
ONE_PAIR_ROLES = ("laser", "focused", "left", "right", "disintegrate", "fracture", "jettison", "ping")
MAX_PAIRS, MAX_BUTTON, MAX_JOYSTICK = 8, 128, 64
_PAIR = re.compile(r"(base|mtq|js([1-9][0-9]?)):([1-9][0-9]{0,2})")

EffectSetting = namedtuple("EffectSetting", "on strength")
OFF = EffectSetting(False, 0.0)


class Settings(namedtuple("Settings", "enabled master stream_port effects unknown buttons", defaults=((),))):
    """`effects` is a tuple of (name, EffectSetting) in NAMES order; `unknown` the count of
    unknown keys the file had; `buttons` a tuple of (role, `parse_buttons`'s pairs), the roles the
    file names alone, in BUTTON_ROLES order."""
    __slots__ = ()

    def effect(self, name):
        for n, value in self.effects:
            if n == name:
                return value
        return OFF


DEFAULTS = Settings(True, 100.0, None,
                    tuple((n, EffectSetting(n not in DEFAULT_OFF, 100.0)) for n in NAMES), 0)
# A base's start: the master while none is named (module text). A base not here starts at DEFAULTS.master.
BASE_START = {"AB9": 50.0}


def _pct(value, default):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:                                 # an int too large for a float raises here
            if math.isfinite(value):
                return float(min(100.0, max(0.0, value)))
        except OverflowError:
            pass
    return default


def parse_buttons(text):
    """The buttons a value names: a tuple of (device word, button), `()` for "none"; None for anything else.
    One to MAX_PAIRS pairs joined by commas, a pair `base:N`, `mtq:N` or `js<K>:N` (K the game's joystick).
    Case and spaces do not count, and nor does a pair named again; a space inside a number is refused, so
    that "base:1 2" is not button 12."""
    if not isinstance(text, str) or re.search(r"[0-9]\s+[0-9]", text):
        return None
    text = "".join(text.split()).lower()
    if text == "none":
        return ()
    pairs = []
    for part in text.split(","):
        found = _PAIR.fullmatch(part)
        if not found or int(found[2] or 1) > MAX_JOYSTICK or int(found[3]) > MAX_BUTTON:
            return None
        pair = (found[1], int(found[3]))
        if pair not in pairs:
            pairs.append(pair)
        if len(pairs) > MAX_PAIRS:
            return None
    return tuple(pairs)


def button_text(pairs):
    """The text `parse_buttons` reads as `pairs`: what the file holds."""
    return ",".join("%s:%d" % pair for pair in pairs) or "none"


def _buttons(given):
    """(`Settings.buttons` of a file's `buttons`, how many of its entries were left out)."""
    if not isinstance(given, dict):
        return (), 1
    taken = []
    for role in BUTTON_ROLES:
        pairs = parse_buttons(given.get(role))
        if pairs is not None and (len(pairs) <= 1 or role not in ONE_PAIR_ROLES):
            taken.append((role, pairs))
    return tuple(taken), len(given) - len(taken)


def from_obj(obj):
    """Settings from a parsed JSON object (a dict); every field checked as the module says."""
    if not isinstance(obj, dict):
        raise ValueError("not an object")
    unknown = sum(1 for k in obj if k not in TOP_KEYS)
    enabled = obj.get("enabled", DEFAULTS.enabled)
    enabled = enabled if isinstance(enabled, bool) else False         # not a bool: off (G7)
    master = _pct(obj.get("master", DEFAULTS.master), DEFAULTS.master)
    port = obj.get("stream_port")
    if not (isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535):
        port = None
    given = obj.get("effects")
    given = given if isinstance(given, dict) else {}
    unknown += sum(1 for k in given if k not in NAMES)
    effects = []
    for name, default in DEFAULTS.effects:
        entry = given.get(name)
        entry = entry if isinstance(entry, dict) else {}
        unknown += sum(1 for k in entry if k not in EFFECT_KEYS)
        on = entry.get("on", default.on)
        effects.append((name, EffectSetting(on if isinstance(on, bool) else False,
                                            _pct(entry.get("strength", default.strength),
                                                 default.strength))))
    buttons, left_out = _buttons(obj.get("buttons", {}))
    return Settings(enabled, master, port, tuple(effects), unknown + left_out, buttons)


def names_master(obj):
    """True when a settings file's object names a master strength: a number `_pct` takes."""
    return isinstance(obj, dict) and _pct(obj.get("master"), None) is not None


def start_base(held, last_held, ab9_seen):
    """The base whose start counts, a key of BASE_START or another model word, or None. An AB9 wherever one
    can be the base the SDK plays on: held, last held in this run, or ever listed by Windows (`ab9_seen`),
    beside an AB6 too, because our reader may refuse it, lose it, or call the AB6 the base while the SDK
    opened the AB9 (T1236). Else the one held, else the one last held."""
    if ab9_seen or "AB9" in (held, last_held):
        return "AB9"
    return held or last_held


def in_force(settings, named, base):
    """The settings in force with `base`: `settings` itself when a master is `named`, else with the base's
    own start as the master."""
    start = settings.master if named else BASE_START.get(base, DEFAULTS.master)
    return settings if settings.master == start else settings._replace(master=start)


def _plain(number):
    return int(number) if float(number).is_integer() else number


def to_obj(settings, master_named=True):
    """The JSON object of `settings`, in the file's shape; its `master` null when none is named, and its
    `buttons` there only when a role is."""
    obj = {"schema": SCHEMA, "enabled": settings.enabled,
           "master": _plain(settings.master) if master_named else None,
           "stream_port": settings.stream_port,
           "effects": {n: {"on": e.on, "strength": _plain(e.strength)}
                       for n, e in settings.effects}}
    if settings.buttons:
        obj["buttons"] = {role: button_text(pairs) for role, pairs in settings.buttons}
    return obj


def stamp(path):
    """(size, modification time in ns) of the file, or None: what the service compares every 2 s
    to see a change."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns)


def load(path, previous=None):
    """(settings, "ok" | "invalid" | "default"). An invalid file gives `previous` (or the
    defaults) with `enabled` false (G7)."""
    return load_named(path, previous)[:2]


def load_named(path, previous=None):
    """`load`'s two values, and whether the file names a master: False for no file, and True for an invalid
    one, which is off as it is, so nothing starts for it."""
    fallback = (previous if isinstance(previous, Settings) else DEFAULTS)._replace(enabled=False)
    p = Path(path)
    try:
        if p.is_symlink():
            return fallback, "invalid", True
        st = p.stat()
    except FileNotFoundError:
        return DEFAULTS, "default", False
    except OSError:
        return fallback, "invalid", True
    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
        return fallback, "invalid", True
    try:
        with open(p, "rb") as fh:
            data = fh.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return fallback, "invalid", True
        obj = json.loads(data.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return fallback, "invalid", True
    if not isinstance(obj, dict):
        return fallback, "invalid", True
    schema = obj.get("schema", SCHEMA)
    if isinstance(schema, bool) or schema != SCHEMA:
        return fallback, "invalid", True
    return from_obj(obj), "ok", names_master(obj)


def save(path, settings, master_named=True):
    """Write the whole file through a temporary file in its folder, then replace it."""
    p = Path(path)
    text = json.dumps(to_obj(settings, master_named), indent=1) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
