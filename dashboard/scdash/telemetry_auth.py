"""The game's side of 5.0's telemetry, read from the game's own files (plan T981, stage A1): the
passphrase a client must send, and the game's telemetry switches. Standard library only.

On 5.0 a telemetry client sends `authorization: Bearer <passphrase>`; the game makes the passphrase
itself when its field is empty and saves it in the profile [PTU, build 13461600: the program's own
setting text]. This module finds it, and the switches beside it, and hands them out so that the text
cannot be printed by accident. Nothing here uses the network; the reader (`telemetry.py`) is the one
caller, and only `telemetry_h2` calls `Secret.reveal()`.

`read_game_side(live_dir, data_dir=None, environ=None)` returns a `GameSide`:

- `candidates`: `[(source, Secret), ...]`, distinct by text, in the order `"profile"` (the attribute
  `GameTelemetryPassphrase` of `<live_dir>/user/client/0/Profiles/default/attributes.xml`),
  `"user.cfg"` (a line `server.game.telemetry.passphrase = value` in `<live_dir>/user.cfg`) and
  `"file"` (the first line of `<data_dir>/telemetry/passphrase.txt`, the rescue path of plan 5.5,
  looked for only when `data_dir` is given). Only a text `valid()` passes is a candidate.
- `enabled`, `external`, `triggers`, `debug`: True, False or None, from the first source that says
  so, in the order `user.cfg`, the environment, the profile (`SWITCHES` names each).
- `port`: an int 1024 to 65535 from `user.cfg`, else the environment; else None.
- `profile`: `"read"`, `"missing"` or `"unreadable"`.
- `stamp`: `{"profile": ..., "user.cfg": ..., "file": ...}`, each `(mtime_ns, size)` of the file as
  it was opened, or None when it was not opened, so a caller can tell "the same file as when it was
  refused".

Where 5.0 keeps the passphrase is not seen yet: that it is that attribute is inferred from the
program's strings and from where the game keeps its other settings [inferred, plan T981 F2 F4 F5].
The names of the switches are read from the PTU program [PTU]; how their values are written is not
known [verify, LIVE], so a boolean reads 1, true, on, yes as True and 0, false, off, no as False,
case ignored, and anything else is None. `LocalServicesAccess` is True when it holds the word
`external` (case ignored) or is `1`, False when it is `local` or `0`, else None. The environment
names of `external`, `triggers` and `debug` are the program's pattern for its one seen environment
form (`SERVER_GAME_TELEMETRY_ENABLED`), not seen themselves [verify, LIVE].

Rules this file keeps, and why:

- **The passphrase is a secret.** `Secret` shows `<passphrase>` in `repr`, `str` and every format,
  has no `__dict__`, cannot be pickled or changed, and gives its text only through `reveal()`.
  Nothing here prints, logs or raises with a file's content.
- **The game's files are only read** (R5): through `winutil.open_shared`, which shares read, write and
  delete, so the game can replace a file while we hold it; one read of at most `PROFILE_CAP`
  (`USER_CFG_CAP` for `user.cfg`), closed at once. A file larger than its cap is not read at all.
  Nothing is written, renamed or locked.
- **`read_game_side` never raises** (R6); unknown is None, never a guess. A profile that is missing
  is `missing`; one over the cap, not UTF-8, holding a NUL, `<!DOCTYPE` or `<!ENTITY` (refused before
  any XML parsing, case ignored), not well formed (cut in half: the game may be mid-write, and the
  next attempt reads again) or with a root other than `Attributes` is `unreadable`, and gives
  nothing: no candidate and no switch.
- **Only a valid text is a candidate** (R4, the game's own rule, F2): 1 to 128 characters, each
  0x20 to 0x7E, no space first or last. That also keeps a line break out of the header.
- **Each source is read as written, never cleaned up into a passphrase.** In the profile a value is
  what XML makes of it (`&amp;` is `&`, and XML turns a literal tab or line break inside a value
  into a space; `&#9;` stays a tab); an attribute given twice: the last wins. In `user.cfg` a line is
  `name = value` (names case ignored, the last assignment wins); the value is everything after the
  first `=`, with spaces and tabs at either end taken off and one pair of matching quotes, `"` or
  `'`, removed; a line whose first character is `;` or `--` is a comment, and a line without `=`
  says nothing. Lines end at LF only (a CR before it is taken off). The rescue file's first line
  loses only its line end and a UTF-8 byte order mark: a space typed at either end makes it no
  candidate rather than a guess at what was meant.
- **The tests' fence is the caller's:** the function reads only the folders it is given, and is
  only ever given the folder of the log the service follows.

Tests: `python -m unittest discover -s dashboard/tests -p "test_telemetry_auth.py"`.
"""
import hmac
import os
import xml.etree.ElementTree as ET
from collections import namedtuple
from pathlib import Path

from . import winutil

PROFILE = ("user", "client", "0", "Profiles", "default", "attributes.xml")   # under the LIVE folder [seen]
USER_CFG = ("user.cfg", "USER.cfg")         # under the LIVE folder; one file on Windows, tried in turn elsewhere
RESCUE = ("telemetry", "passphrase.txt")    # under the dashboard's data folder (plan 5.5)

PROFILE_CAP = 256 * 1024                    # the profile is about 8 KB today [seen]
USER_CFG_CAP = 64 * 1024
RESCUE_CAP = 4 * 1024                       # one line of at most 128 characters is all it is for

MAX_LEN = 128                               # "Up to 128 characters" [PTU]
SOURCES = ("profile", "user.cfg", "file")
PROFILE_WORDS = ("read", "missing", "unreadable")

PASSPHRASE_CVAR = "server.game.telemetry.passphrase"     # [PTU]
PASSPHRASE_ATTR = "GameTelemetryPassphrase"              # [PTU]

# field: (user.cfg name, environment name, profile attribute)
SWITCHES = {
    "enabled": ("server.game.telemetry.enabled", "SERVER_GAME_TELEMETRY_ENABLED", "GameTelemetryEnabled"),
    "external": ("grpc.client.server.external", "GRPC_CLIENT_SERVER_EXTERNAL", "LocalServicesAccess"),
    "triggers": ("server.game.telemetry.trigger.actions.enabled",
                 "SERVER_GAME_TELEMETRY_TRIGGER_ACTIONS_ENABLED", "GameTelemetryTriggerActions"),
    "debug": ("server.game.telemetry.debug.displayinfo", "SERVER_GAME_TELEMETRY_DEBUG_DISPLAYINFO",
              "GameTelemetryDebugInfo"),
}
PORT = ("grpc.client.server.port", "GRPC_CLIENT_SERVER_PORT")   # (user.cfg name, environment name); no profile form
PORT_RANGE = (1024, 65535)                  # "1024 to 65535" [PTU]

TRUE_WORDS = ("1", "true", "on", "yes")
FALSE_WORDS = ("0", "false", "off", "no")

_BOM = b"\xef\xbb\xbf"

GameSide = namedtuple("GameSide", "candidates enabled port external triggers debug profile stamp")


class Secret:
    """A passphrase: `reveal()` gives the text; `repr`, `str` and every format give `<passphrase>`.
    Two are equal when their texts are. It cannot be pickled or changed, and has no `__dict__`; a copy
    is the same object."""

    __slots__ = ("__text",)

    def __init__(self, text):
        if not isinstance(text, str):
            raise TypeError("a passphrase is a str")
        object.__setattr__(self, "_Secret__text", text)

    def reveal(self):
        return self.__text

    def __repr__(self):
        return "<passphrase>"

    __str__ = __repr__

    def __format__(self, spec):
        return format("<passphrase>", spec)

    def __eq__(self, other):
        if not isinstance(other, Secret):
            return NotImplemented
        return hmac.compare_digest(self.__text.encode("utf-8", "surrogatepass"),
                                   other.__text.encode("utf-8", "surrogatepass"))

    def __hash__(self):
        return hash((Secret, self.__text))

    def __setattr__(self, name, value):
        raise AttributeError("a Secret cannot be changed")

    def __delattr__(self, name):
        raise AttributeError("a Secret cannot be changed")

    def __reduce_ex__(self, protocol):
        raise TypeError("a passphrase is not pickled")

    def __reduce__(self):
        raise TypeError("a passphrase is not pickled")

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def valid(text):
    """True only for a str of 1 to MAX_LEN characters, every one 0x20 to 0x7E, with no space first or
    last: the game's own rule for a passphrase (R4)."""
    if not isinstance(text, str) or not 1 <= len(text) <= MAX_LEN:
        return False
    if text[0] == " " or text[-1] == " ":
        return False
    return all(" " <= ch <= "~" for ch in text)


def read_game_side(live_dir, data_dir=None, environ=None):
    """The game's side, as a GameSide (see the module's text). `live_dir` is the game's LIVE folder
    (the folder of the log the caller follows), `data_dir` the dashboard's data folder (None: no rescue
    file is looked for), `environ` a mapping of environment names (None: `os.environ`). Reads only, and
    never raises."""
    try:
        return _read_game_side(live_dir, data_dir, environ)
    except Exception:                       # a last resort: each part below already holds its own
        return GameSide([], None, None, None, None, None, "unreadable",
                        {"profile": None, "user.cfg": None, "file": None})


# ---------------------------------------------------------------------------- the parts

def _read_game_side(live_dir, data_dir, environ):
    environ = os.environ if environ is None else environ
    live = _folder(live_dir)
    stamp = {"profile": None, "user.cfg": None, "file": None}

    attrs, profile = None, "missing"
    if live is not None:
        data, stamp["profile"], profile = _read(live.joinpath(*PROFILE), PROFILE_CAP)
        if data is not None:
            attrs = _profile_attrs(data)
            profile = "read" if attrs is not None else "unreadable"
    attrs = attrs or {}

    cfg = {}
    if live is not None:
        for name in USER_CFG:
            data, got, word = _read(live / name, USER_CFG_CAP)
            if word == "missing":
                continue
            stamp["user.cfg"] = got
            if data is not None:
                cfg = _cfg_values(data)
            break

    rescue = None
    folder = _folder(data_dir)
    if folder is not None:
        data, stamp["file"], _word = _read(folder.joinpath(*RESCUE), RESCUE_CAP)
        if data is not None:
            rescue = _first_line(data)

    candidates = []
    for source, text in (("profile", attrs.get(PASSPHRASE_ATTR)), ("user.cfg", cfg.get(PASSPHRASE_CVAR)),
                         ("file", rescue)):
        if valid(text) and all(held.reveal() != text for _, held in candidates):
            candidates.append((source, Secret(text)))

    switches = {}
    for field, (cfg_name, env_name, attr) in SWITCHES.items():
        from_profile = _access if field == "external" else _bool
        switches[field] = _first(_bool(cfg.get(cfg_name.lower())), _bool(_env(environ, env_name)),
                                 from_profile(attrs.get(attr)))
    port = _first(_port(cfg.get(PORT[0].lower())), _port(_env(environ, PORT[1])))

    return GameSide(candidates, switches["enabled"], port, switches["external"], switches["triggers"],
                    switches["debug"], profile, stamp)


def _folder(value):
    """A Path for a folder given as str or path-like; None for None or anything else."""
    if value is None:
        return None
    try:
        return Path(value)
    except (TypeError, ValueError):
        return None


def _read(where, cap):
    """(bytes or None, stamp or None, word) for one file, `where`: opened through `winutil.open_shared`,
    its size and write time taken from the open handle, read once if it is no larger than `cap`, closed
    at once. The word is "read", "missing" or "unreadable"; a file over the cap gives its stamp and no
    bytes. (No parameter here is called `path`: `test_telemetry_path` forbids that name in every
    telemetry module.)"""
    try:
        fh = winutil.open_shared(where)
    except (FileNotFoundError, NotADirectoryError):
        return None, None, "missing"
    except Exception:
        return None, None, "unreadable"
    stamp = None
    try:
        st = os.fstat(fh.fileno())
        stamp = (st.st_mtime_ns, st.st_size)
        if st.st_size > cap:
            return None, stamp, "unreadable"
        data = fh.read(cap)
        if not isinstance(data, bytes):
            return None, stamp, "unreadable"
        return data, stamp, "read"
    except Exception:
        return None, stamp, "unreadable"
    finally:
        try:
            fh.close()
        except Exception:
            pass


def _profile_attrs(data):
    """{name: value} of the profile's `Attr` elements, the last of a name winning; None when the bytes
    are not a profile this reads (see the module's text). The checks run on the bytes, then on the
    text, before any XML parsing; the text, not the bytes, goes to the parser, so a declared encoding
    cannot change what was checked."""
    try:
        upper = data.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper or b"\x00" in data:
            return None
        if data.startswith(_BOM):
            data = data[len(_BOM):]
        text = data.decode("utf-8")
        upper = text.upper()
        if "<!DOCTYPE" in upper or "<!ENTITY" in upper or "\x00" in text:
            return None
        root = ET.fromstring(text)
        if root.tag != "Attributes":
            return None
        attrs = {}
        for el in root.iter("Attr"):
            name, value = el.get("name"), el.get("value")
            if isinstance(name, str) and isinstance(value, str):
                attrs[name] = value
        return attrs
    except Exception:
        return None


def _cfg_values(data):
    """{name in lower case: value} of `user.cfg`'s assignments, the last of a name winning (see the
    module's text for the line rules)."""
    try:
        if data.startswith(_BOM):
            data = data[len(_BOM):]
        values = {}
        for line in data.decode("utf-8", errors="replace").split("\n"):
            if line.endswith("\r"):
                line = line[:-1]
            head = line.lstrip(" \t")
            if head.startswith((";", "--")) or "=" not in head:
                continue
            name, value = head.split("=", 1)
            name, value = name.strip(" \t").lower(), value.strip(" \t")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if name:
                values[name] = value
        return values
    except Exception:
        return {}


def _first_line(data):
    """The rescue file's first line, without its line end or a UTF-8 byte order mark; nothing else is
    taken off."""
    try:
        if data.startswith(_BOM):
            data = data[len(_BOM):]
        line = data.decode("utf-8", errors="replace").split("\n", 1)[0]
        return line[:-1] if line.endswith("\r") else line
    except Exception:
        return None


def _env(environ, name):
    """The environment's value for `name`, or None (a mapping that fails to answer is no answer)."""
    try:
        value = environ.get(name)
    except Exception:
        return None
    return value if isinstance(value, str) else None


def _bool(text):
    """True, False or None (any text but the known words, and no text)."""
    if not isinstance(text, str):
        return None
    word = text.strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    return None


def _access(text):
    """The profile's `LocalServicesAccess`: True for a value holding `external` (case ignored) or equal
    to 1, False for `local` or 0, else None."""
    if not isinstance(text, str):
        return None
    word = text.strip().lower()
    if "external" in word or word == "1":
        return True
    if word in ("local", "0"):
        return False
    return None


def _port(text):
    """An int in PORT_RANGE written as plain decimal digits, else None."""
    if not isinstance(text, str):
        return None
    word = text.strip()
    if not (1 <= len(word) <= 5 and word.isascii() and word.isdigit()):
        return None
    number = int(word)
    return number if PORT_RANGE[0] <= number <= PORT_RANGE[1] else None


def _first(*values):
    """The first value that is not None, else None."""
    for value in values:
        if value is not None:
            return value
    return None
