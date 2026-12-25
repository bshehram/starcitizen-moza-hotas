"""Force feedback in the dashboard (plan T693 stage B3b-1): the force feedback service's two files read
into the message's `service.ffb` block, and its one writer run for a change from the page.

The service (`ffb/scffb/service.py`) keeps three files in its data folder, `ffb/data/`:

- `lock`, made at its first run and left there: "installed" means it exists. It is looked at with one
  `stat`, never opened (`installed`).
- `status.json`, written whole (a temporary file, then a replace) at every state change and at least
  every 2 s, and removed when the service ends. `read_status` / `status_look` read it strictly: a file
  that is missing, over 64 KB, not a regular file, not a JSON object, of another `schema` than the
  integer 1, whose `state` is not one of the seven words, or whose `written` is not
  `YYYY-MM-DDTHH:MM:SSZ`, more than 10 s older than the wall clock or more than 5 s ahead of it, is not
  known. One failed open (the service replaces the file every 2 s) is tried once more after 50 ms, and
  the last good parse is given back over one unlucky read while its own `written` is within 10 s, so
  the word never blinks "?". An unlucky read is one whose open or read failed twice, or whose bytes are
  not JSON (a torn read); nothing else is covered that way. Not a missing file (the service removed
  it), and not a whole file that breaks one of the rules above (not a regular file, over 64 KB, JSON
  that is not an object, another `schema`, an eighth `state`, a malformed `written`): not known at once.
- `settings.json`, the switch, the master strength and each effect's `on` and `strength`. `read_settings`
  judges it invalid by exactly `scffb.settings.load`'s rules (a test holds the two together) and keeps
  only what the file names, so a value the file does not hold comes from the status, which says what
  the service runs with.

`block` builds `service.ffb` from the two readings, pure: the word, kind and text from the status alone
(`ROWS`, never the raw words), `enabled` from the settings file alone, the effects in the status's own
order (whatever names it lists: no list here decides which effects exist), each value the file's where
it names it, else the status's. dashboard/STATE.md, "Force feedback", has the shapes.

`Writer.set` runs `python ffb/scffb.py set --data <folder> <key> <value>`: the rules on disk are the one
writer of the settings file, so an effect added after the dashboard started is never dropped from it.
`parse_change` turns a request's key and value into its arguments, built from fixed words and checked
values only. Nothing under `ffb/` is imported here."""
import json
import math
import os
import re
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config, winutil

STATUS_NAME = "status.json"
SETTINGS_NAME = "settings.json"
LOCK_NAME = "lock"
TEST_ENV = "SCDASH_TEST_FFB"           # under the tests' fence, the folder a test instance reads (else none)
MAX_BYTES = 64 * 1024                  # either file larger than this is not read (scffb.settings.MAX_BYTES)
FRESH_SECONDS = 10.0                   # a status older than this by `written` is not known (plan T693 §5.7)
AHEAD_SECONDS = 5.0                    # nor one written this far ahead of the dashboard's clock
RETRY_SECONDS = 0.05                   # one failed open of the status is tried again after this
MAX_EFFECTS = 64                       # at most this many effect rows in the block (33 planned, Dec 13)
SET_TIMEOUT_SECONDS = 3.0              # the writer's run (about 65 ms [seen Dec 13])
LOOK_SECONDS = 2.0                     # the service's look at the files while installed (it writes every 2 s)

# Used only where neither the settings file nor a fresh status says; a test holds them to
# scffb.settings.DEFAULTS.
DEFAULT_ENABLED = True
DEFAULT_MASTER = 100

STATES = ("idle", "waiting", "off", "muted", "ready", "active", "fault")    # plan T693 §5.2's seven words
NAME_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")
WRITTEN_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
WORDS_RE = re.compile(r"[A-Za-z0-9 ,.'()/%-]*")
WHY_RE = re.compile(r"[a-z ]{0,32}")   # a `why` shown in `status.ffb` (the service's are at most 17 letters)
SUFFIXES = ("on", "strength")

# The answers of POST /api/ffb that are not 200 (dashboard/STATE.md, "Force feedback").
REPLAY_ERROR = "a replay has no force feedback"
NOT_INSTALLED_ERROR = "the force feedback service has never run here: nothing was changed"
INVALID_ERROR = "the force feedback settings file is not valid: nothing was changed; fix it or delete it"
REFUSED_ERROR = "the force feedback service does not take that setting"
FAILED_ERROR = "the force feedback settings could not be written: nothing was changed"

NOT_KNOWN = ("?", "unknown", "The service's status is not known.")
LIVE = ("Live", "live", "Effects play now.")
DRY = ("Dry run", "dry", "Effects are worked out and none is sent to the base.")
OFF = ("Off", "rest", "Off by this switch.")
BAD_SETTINGS = ("Bad settings", "rest", "Off: the settings file could not be read.")
# (state, why) -> (word, kind, text). `active` and `off` are worked out in `state_words`.
ROWS = {
    ("ready", "not seated"): ("Not seated", "rest", "Plays once you sit in a ship's pilot or crew seat."),
    ("ready", "not pilot"): ("Not pilot", "rest", "Plays only from a pilot or crew seat."),
    ("ready", "not a spaceship"): ("Not a ship", "rest", "Plays only in a spaceship."),
    ("ready", "game not in front"): ("Not in front", "rest", "Plays while the game's window is in front."),
    ("ready", "no fresh data"): ("Stale data", "rest", "The game's readings have stopped."),
    ("ready", "internal error"): ("Code error", "rest",
                                  "The service's own code failed. Nothing plays while that lasts."),
    ("waiting", "stream"): ("No stream", "rest", "Waiting for the game's telemetry stream."),
    ("waiting", "rig"): ("No rig", "rest", "Windows' game controllers could not be read."),
    ("waiting", "sdk file"): ("No SDK", "rest", "MOZA's SDK file is missing."),
    ("waiting", "cockpit"): ("No Cockpit", "rest", "Waiting for MOZA Cockpit's device service."),
    ("waiting", "base"): ("No base", "rest", "Waiting for the AB6 base."),
    ("waiting", "base mode"): ("Base mode", "rest",
                               "The base's force feedback mode takes no effects from the service."),
    ("fault", "sdk file changed"): ("SDK changed", "fault", "Stopped: MOZA's SDK file is not the pinned one."),
    ("fault", "base faults"): ("Base faults", "fault",
                               "Stopped after repeated faults of the base. Off, then On, starts it again."),
    ("idle", ""): ("No game", "rest", "The game is not running."),
}
# `waiting` / `stream` by the status's `sources.stream_why` (plan T981 stage A5): the service's reader
# says why it has no stream when the game refused the passphrase, its telemetry service is off, there is
# no bridge, or (T1155) the game's LIVE folder was not found: the way to set it is in the sentence. Any
# other value, a `sources` that is not an object, or no such key (a service from before the stage) keeps
# ROWS' sentence. The word and the kind stay ROWS'.
STREAM_WHY_TEXTS = {
    "refused": "The game refused the telemetry passphrase.",
    "off in game": "Game Telemetry is off in the game's options.",
    "no bridge": "The telemetry bridge is not built, failed its check, or keeps exiting.",
    "no game folder": "The game's folder was not found. Set live in dashboard/data/config.json.",
}

# The effects this module has words for. It decides nothing about which effects exist: a status entry
# may carry its own `label` and `text`, and a name with neither gets its own name as a label.
EFFECT_WORDS = {
    "thrust": ("Thrust", "A fine buzz that grows as you pull G"),
    "boost": ("Boost", "A rumble while you boost"),
    "gunfire": ("Gunfire", "A beat while you hold the trigger"),
    "hit": ("Hit", "A knock as the ship is hit"),
    "countermeasure": ("Countermeasures", "A kick at each launch"),
    "missile_launch": ("Missile launch", "A kick as a missile leaves"),
    "missile_warning": ("Missile warning", "A beat until the missile is gone"),
    "gear": ("Gear", "A thunk as the gear moves"),
    "vtol": ("VTOL", "A thunk as the VTOL turns"),
    "touchdown": ("Touchdown", "A bump as the ship sets down"),
    "buffet": ("Buffet", "A shake in thick air"),
    "quantum": ("Quantum", "A spool as a jump starts, a thump as it ends"),
    "stiffness": ("Stiffness", "The stick stiffens under G"),
    "engines": ("Engines", "A shudder as they come on, a thunk as they go off"),
    "laser": ("Laser", "A hum while the mining laser fires"),
    "module": ("Module", "A zap as a mining module fires"),
    "tool_mode": ("Tool mode", "A click as the mining or salvage tool changes"),
    "jettison": ("Jettison", "A double thump as the cargo goes"),
    "beam": ("Beam", "A hum while a salvage beam runs"),
    "tractor": ("Tractor", "A thump as the tractor beam throws"),
    "ping": ("Ping", "One slow pulse as the radar ping goes out"),
    "tunnel": ("Tunnel", "A slam into a jump point, then its turbulence"),
    "proximity": ("Proximity", "A tick as something comes close"),
    "ground_rush": ("Ground rush", "A hard shake as the ground comes up too fast"),
    "autopilot": ("Autopilot", "A slow swell as Autoland or docking takes over"),
    "shields": ("Shields", "A fizz as they are full, a triple knock as they drop"),
    "master_mode": ("Master mode", "A whirr into NAV, a snap into SCM"),
    "power": ("Power", "A deep swell as the power plant comes on"),
    "air_edge": ("Air edge", "A soft bump at the edge of a hangar's air"),
    "liftoff": ("Liftoff", "A light release as the ship leaves the ground"),
    "boost_ready": ("Boost ready", "A double tick as the boost is full again"),
    "switch": ("Switch", "A tick as the headlights or night vision switch"),
    "fuel": ("Fuel", "A slow lurch at a quarter tank, and at a tenth"),
}


# ---------------------------------------------------------------------------------------- reading

def installed(folder):
    """True when the service has run in `folder` (its `lock` exists): one stat, the file never opened."""
    if folder is None:
        return False
    try:
        return os.path.exists(os.path.join(str(folder), LOCK_NAME))
    except (OSError, ValueError):
        return False


def _read_upto(fh, limit):
    """Up to `limit` bytes of an unbuffered file, read to its end (a raw read may stop short)."""
    parts, got = [], 0
    while got < limit:
        chunk = fh.read(limit - got)
        if not chunk:
            break
        parts.append(chunk)
        got += len(chunk)
    return b"".join(parts)


def _written_at(text):
    """The wall time of a `written` value, or None when it is not `YYYY-MM-DDTHH:MM:SSZ`."""
    if not isinstance(text, str) or not WRITTEN_RE.fullmatch(text):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def is_fresh(obj, wall):
    """True when `obj`'s `written` is at most FRESH_SECONDS older than `wall` and at most AHEAD_SECONDS
    ahead of it."""
    at = _written_at(obj.get("written")) if isinstance(obj, dict) else None
    if at is None or not isinstance(wall, (int, float)) or not math.isfinite(wall):
        return False
    return -AHEAD_SECONDS <= wall - at <= FRESH_SECONDS


_NOT_JSON = object()        # `_json_of`'s answer for bytes that are not JSON


def _json_of(data):
    """The JSON value of the status file's bytes; _NOT_JSON when they are not UTF-8 JSON (a torn read, a
    file caught half written: the only bytes `status_look` covers with the last good parse); None when
    they nest deeper than the parser goes, which no torn read makes (a rule, not covered)."""
    try:
        return json.loads(data.decode("utf-8"))
    except ValueError:
        return _NOT_JSON
    except RecursionError:
        return None


def _status_rules(obj):
    """`obj` when it is a status this module takes, else None: a JSON object whose `schema` is the integer
    1, whose `state` is one of the seven words and whose `written` is `YYYY-MM-DDTHH:MM:SSZ`."""
    if not isinstance(obj, dict):
        return None
    schema = obj.get("schema")
    if type(schema) is not int or schema != 1:
        return None
    if not isinstance(obj.get("state"), str) or obj["state"] not in STATES:
        return None
    if _written_at(obj.get("written")) is None:
        return None
    return obj


def status_look(folder, wall, last=None, sleep=time.sleep):
    """(status or None, word): `word` is "fresh" (a status within the 10 s is in use, `last` kept over
    one unlucky read included), "stale" (read, but older than 10 s or ahead by more than 5 s),
    "missing" or "unreadable". `last` is the previous good parse, given back while its own `written` is
    still fresh only when the read itself failed: the open or the read raised twice, or the bytes are not
    JSON (`_json_of`). A missing file, and a whole file that breaks a rule (not a regular file, over
    64 KB, not a status object by `_status_rules`), read "missing" or "unreadable" at once."""
    path = Path(folder) / STATUS_NAME
    data = None
    for attempt in (0, 1):
        try:
            st = os.lstat(str(path))
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
                return None, "unreadable"              # a rule, not an unlucky read: never covered
            with winutil.open_shared(path) as fh:
                data = _read_upto(fh, MAX_BYTES + 1)
            break
        except FileNotFoundError:
            return None, "missing"
        except OSError:
            if attempt == 0:
                sleep(RETRY_SECONDS)
    if data is not None and len(data) > MAX_BYTES:
        return None, "unreadable"                      # grew past 64 KB after the stat: a rule too
    obj = _json_of(data) if data is not None else _NOT_JSON
    if obj is _NOT_JSON:                               # the read failed twice, or a torn read
        if isinstance(last, dict) and is_fresh(last, wall):
            return last, "fresh"
        return None, "unreadable"
    obj = _status_rules(obj)
    if obj is None:                                    # whole, and not a status: not known at once
        return None, "unreadable"
    if not is_fresh(obj, wall):
        return None, "stale"
    return obj, "fresh"


def read_status(folder, wall, last=None, sleep=time.sleep):
    """The status as a dict, or None when it is not known (`status_look`)."""
    return status_look(folder, wall, last, sleep)[0]


def _pct(value):
    """A finite number clamped to 0..100 (an integral one as an int), or None for any other value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        if not math.isfinite(value):
            return None
        value = float(min(100.0, max(0.0, value)))
    except (OverflowError, ValueError):
        return None
    return int(value) if value.is_integer() else value


def _pct_in_range(value):
    """A status's own number: finite and 0..100 (an integral one as an int), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        if not math.isfinite(value) or not 0 <= value <= 100:
            return None
        value = float(value)
    except (OverflowError, ValueError):
        return None
    return int(value) if value.is_integer() else value


def _named(obj):
    """What a valid settings object names, by `scffb.settings.from_obj`'s rules for each value: `enabled`
    that is not a bool is False; `master` and each `strength` a finite number clamped to 0..100, another
    type left out (the service then runs its default, which a fresh status says); each effect's `on`
    as `enabled`. Effects keep the file's order; a name outside the name rule is left out."""
    out = {"effects": {}}
    if "enabled" in obj:
        out["enabled"] = obj["enabled"] if isinstance(obj["enabled"], bool) else False
    if "master" in obj:
        master = _pct(obj["master"])
        if master is not None:
            out["master"] = master
    given = obj.get("effects")
    if isinstance(given, dict):
        for name, entry in given.items():
            if not isinstance(name, str) or not NAME_RE.fullmatch(name) or not isinstance(entry, dict):
                continue
            got = {}
            if "on" in entry:
                got["on"] = entry["on"] if isinstance(entry["on"], bool) else False
            if "strength" in entry:
                strength = _pct(entry["strength"])
                if strength is not None:
                    got["strength"] = strength
            out["effects"][name] = got
    return out


def read_settings(folder):
    """(word, obj): "default" (no file, obj None), "invalid" (obj None) or "ok" (obj `_named`). Invalid by
    exactly `scffb.settings.load`'s rules: a link, not a regular file, over 64 KB, not readable, not
    UTF-8 JSON, not an object, or a `schema` (when there) that is a bool or not 1."""
    path = Path(folder) / SETTINGS_NAME
    try:
        if path.is_symlink():
            return "invalid", None
        st = path.stat()
    except FileNotFoundError:
        return "default", None
    except OSError:
        return "invalid", None
    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
        return "invalid", None
    try:
        with winutil.open_shared(path) as fh:
            data = _read_upto(fh, MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return "invalid", None
        obj = json.loads(data.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return "invalid", None
    if not isinstance(obj, dict):
        return "invalid", None
    schema = obj.get("schema", 1)
    if isinstance(schema, bool) or schema != 1:
        return "invalid", None
    return "ok", _named(obj)


# ------------------------------------------------------------------------------------- the block

def state_words(status, settings_word):
    """(known, word, kind, text) for a fresh status (None: not known). Only the pairs of `ROWS`, `active`
    with `dry` a bool and `off` with why `settings` have words; any other pair is not known. `waiting` /
    `stream` takes its text from STREAM_WHY_TEXTS when the status's `sources.stream_why` is one of its
    words (`stream_why`)."""
    if not isinstance(status, dict):
        return (False,) + NOT_KNOWN
    state, why = status.get("state"), status.get("why")
    if not isinstance(state, str) or not isinstance(why, str):
        return (False,) + NOT_KNOWN
    if state == "active" and why == "":
        dry = status.get("dry")
        row = DRY if dry is True else (LIVE if dry is False else None)
    elif state == "off" and why == "settings":
        row = BAD_SETTINGS if settings_word == "invalid" else OFF
    else:
        row = ROWS.get((state, why))
        if row is not None and (state, why) == ("waiting", "stream"):
            text = STREAM_WHY_TEXTS.get(stream_why(status))
            row = row[:2] + (text,) if text is not None else row
    if row is None:
        return (False,) + NOT_KNOWN
    return (True,) + row


def stream_why(status):
    """The status's `sources.stream_why` when it is one of STREAM_WHY_TEXTS' words, else None (a value of
    another type or word, no `sources` object, no key)."""
    sources = status.get("sources") if isinstance(status, dict) else None
    value = sources.get("stream_why") if isinstance(sources, dict) else None
    return value if isinstance(value, str) and value in STREAM_WHY_TEXTS else None


def _own_words(value, longest, shortest):
    return value if isinstance(value, str) and shortest <= len(value) <= longest \
        and WORDS_RE.fullmatch(value) else None


def effect_words(name, entry):
    """(label, text) of an effect: the status entry's own (`label` 1 to 24 characters, `text` up to 60,
    only letters, digits, spaces and ,.'()/%-), else EFFECT_WORDS, else the name as words and ""."""
    entry = entry if isinstance(entry, dict) else {}
    table = EFFECT_WORDS.get(name)
    label = _own_words(entry.get("label"), 24, 1)
    if label is None:
        label = table[0] if table else name.replace("_", " ").capitalize()
    text = _own_words(entry.get("text"), 60, 0)
    if text is None:
        text = table[1] if table else ""
    return label, text


def _effect_row(name, entry, on, strength):
    label, text = effect_words(name, entry)
    return {"name": name, "label": label, "text": text, "on": on, "strength": strength}


def _effects(status, word, named):
    """The block's effect rows (`block`)."""
    out = []
    from_file = named.get("effects", {}) if word == "ok" else {}
    if isinstance(status, dict):
        listed = status.get("effects")
        if not isinstance(listed, dict):
            return out
        for name, entry in listed.items():
            if len(out) >= MAX_EFFECTS:
                break
            if not isinstance(name, str) or not NAME_RE.fullmatch(name):
                continue
            entry = entry if isinstance(entry, dict) else {}
            mine = from_file.get(name, {})
            on = mine["on"] if "on" in mine else (entry.get("on") if isinstance(entry.get("on"), bool) else None)
            strength = mine["strength"] if "strength" in mine else _pct_in_range(entry.get("strength"))
            out.append(_effect_row(name, entry, on, strength))
        return out
    for name, mine in from_file.items():
        if len(out) >= MAX_EFFECTS:
            break
        if "on" in mine and "strength" in mine:
            out.append(_effect_row(name, None, mine["on"], mine["strength"]))
    return out


def block(installed_now, status, word, named):
    """`service.ffb`: None when not installed; else the dict dashboard/STATE.md describes. `status` is a
    fresh status or None, `word` and `named` `read_settings`'s reading."""
    if not installed_now:
        return None
    status = status if isinstance(status, dict) else None
    named = named if word == "ok" and isinstance(named, dict) else {}
    known, words, kind, text = state_words(status, word)
    status_master = _pct_in_range(status.get("master")) if status is not None else None
    if word == "invalid":
        enabled, master = None, status_master
    else:
        enabled = named.get("enabled", DEFAULT_ENABLED)
        if "master" in named:
            master = named["master"]
        elif status_master is not None:
            master = status_master
        else:
            master = DEFAULT_MASTER
    cap = status.get("cap") if status is not None else None
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not math.isfinite(cap) \
            or not 0 < cap <= 100:
        cap = None
    elif float(cap).is_integer():
        cap = int(cap)
    return {"known": known, "word": words, "kind": kind, "text": text,
            "enabled": enabled, "settings": word, "master": master, "cap": cap,
            "effects": _effects(status, word, named)}


def look_words(installed_now, status, status_word, settings_word):
    """`status.ffb`: what the dashboard reads, in words; `state` and `why` only when they are words the
    service writes (the why's shape checked, at most 32 letters)."""
    if not installed_now:
        return {"installed": False, "status": None, "state": None, "why": None, "settings": None}
    state = status.get("state") if isinstance(status, dict) else None
    why = status.get("why") if isinstance(status, dict) else None
    return {"installed": True, "status": status_word,
            "state": state if state in STATES else None,
            "why": why if isinstance(why, str) and WHY_RE.fullmatch(why) else None,
            "settings": settings_word}


# ------------------------------------------------------------------------------------ the change

def parse_change(key, value):
    """(name, set key, set value) for a request's `key` and `value`, or ValueError with the reason.
    `name` is the effect's name (None for `enabled` and `master`). The two arguments are built from
    fixed words and checked values only: `enabled`, `master` or `<name>.on` / `<name>.strength` with the
    name by NAME_RE; `true` / `false` from "on" / "off", or the digits of a whole number 0 to 100."""
    if not isinstance(key, str):
        raise ValueError("key must be enabled, master, <effect>.on or <effect>.strength")
    name = None
    if key == "enabled":
        set_key, kind = "enabled", "on"
    elif key == "master":
        set_key, kind = "master", "strength"
    else:
        head, dot, tail = key.partition(".")
        if not dot or not NAME_RE.fullmatch(head) or tail not in SUFFIXES:
            raise ValueError("key must be enabled, master, <effect>.on or <effect>.strength")
        kind = SUFFIXES[SUFFIXES.index(tail)]
        name = head
        set_key = "%s.%s" % (name, kind)
    if kind == "on":
        if not isinstance(value, str) or value not in ("on", "off"):
            raise ValueError("value must be on or off")
        return name, set_key, "true" if value == "on" else "false"
    if type(value) is not int or not 0 <= value <= 100:
        raise ValueError("value must be a whole number from 0 to 100")
    return name, set_key, "%d" % value


def _safe_arg(arg):
    return isinstance(arg, str) and arg != "" and not arg.startswith("-") and "\x00" not in arg


class Writer:
    """The one writer of the settings file: `python <script> set --data <folder> <key> <value>`, the
    script and the folder fixed when the dashboard's service is made. `set` answers by the exit code
    alone and never raises: "ok" (0), "invalid" (1: the settings file is not valid, nothing changed),
    "refused" (2: the key or value is not taken), "failed" (anything else, a time-out, an OSError)."""

    ANSWERS = {0: "ok", 1: "invalid", 2: "refused"}

    def __init__(self, script, folder, root=None, timeout=SET_TIMEOUT_SECONDS):
        self.script = str(script)
        self.folder = str(folder)
        self.root = str(root if root is not None else config.REPO_ROOT)
        self.timeout = timeout
        self.runs = 0

    def command(self, key, value):
        return [sys.executable, self.script, "set", "--data", self.folder, key, value]

    def set(self, key, value):
        if not (_safe_arg(key) and _safe_arg(value)):
            return "refused"
        self.runs += 1
        try:
            done = subprocess.run(self.command(key, value), cwd=self.root, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=self.timeout,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:                              # noqa: BLE001 - a time-out, an OSError: never raises
            return "failed"
        return self.ANSWERS.get(done.returncode, "failed")
