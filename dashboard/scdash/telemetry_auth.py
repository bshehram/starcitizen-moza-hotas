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
  it was opened (for a file that had not changed, as the read this call reused opened it: R16), or
  None when it was not opened, so a caller can tell "the same file as when it was refused".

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
  has no `__dict__`, cannot be pickled or changed, gives no state (`__getstate__` raises), and gives
  its text only through `reveal()`.
  Nothing here prints, logs or raises with a file's content, and the store of R16 keeps a passphrase
  only inside a `Secret`, never as a `str` or as the file's bytes (R3).
- **The game's files are only read** (R5), and opened only when they may have changed (R16): through
  `winutil.open_shared`, which shares read, write and delete; one read of at most `PROFILE_CAP`
  (`USER_CFG_CAP` for `user.cfg`), closed at once. A file larger than its cap is not read at all.
  Nothing is written, renamed or locked. The sharing does not make our handle harmless: while it is
  open, a `MoveFileEx` replace of the file fails (winerror 5) and so does an open for writing with
  no sharing (winerror 32); a rewrite through a sharing open, `ReplaceFile` and delete-then-move go
  through [seen, review T992's probe P2 and ruling T995's probe]. So the handle is held as rarely and
  as briefly as can be: about 0.13 ms, once or twice per change of the file.
- **A file is opened only when it may have changed** (R16, plan T981 section 15). Before each open the
  file is `os.stat`ed by name (about 0.009 ms; on this PC a stat blocked no save [seen, T995]). When
  its write time and size equal the pair taken before the last kept read of the same file in this
  process, that read's result is used again, its stamp included, and nothing is opened. A read is
  kept only when it gave `read` (the profile: it parsed) and its stat came `SETTLED_NS` (2 s) or more
  after the file's write time, so two saves inside one clock tick with the same size are not taken
  for one (the rule git uses for its index); the limit that stays: a file changed later with the
  same write time and size is not seen. `missing`, `unreadable` and a failed stat keep nothing and
  drop what was kept for the file. The store (`_STORE`) is one per process, at most `STORE_MAX`
  files (the least recently used dropped), under a lock never held during a file call; per file it
  keeps the pair, the handle's stamp, the passphrase inside a `Secret` (None when there is no valid
  text) and the values of the names `SWITCHES` and `PORT` list, nothing else. The environment is
  read at every call. `_forget()` empties the store, for tests.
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
import threading
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict, namedtuple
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

# R16 (ruling T995): what a kept read of one file is, and the store of them. `pair` is
# (st_mtime_ns, st_size) taken by name before the open, `stamp` the handle's own, `digest` what the
# parse made of the file. A digest's `secret` is a Secret or None, and its `values` hold the values of
# the names SWITCHES and PORT list and nothing else of the file.
SETTLED_NS = 2_000_000_000                  # a read is kept only this long after the file's last write
STORE_MAX = 8                               # files kept per process, the least recently used dropped
_Kept = namedtuple("_Kept", "pair stamp digest")
_Digest = namedtuple("_Digest", "secret values")
_STORE = OrderedDict()                      # the file's place as text -> _Kept; only under _STORE_LOCK
_STORE_LOCK = threading.Lock()              # never held during a file call


class Secret:
    """A passphrase: `reveal()` gives the text; `repr`, `str` and every format give `<passphrase>`.
    Two are equal when their texts are. It cannot be pickled or changed, gives no state
    (`__getstate__` raises TypeError, as pickling does), and has no `__dict__`; a copy is the same
    object."""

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

    def __getstate__(self):
        # Since Python 3.11 every object has a public `__getstate__`, which for a slotted class
        # returns its slots, the text among them [seen on 3.12.10, review T992 finding 4]. It is
        # blocked like pickling.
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


def read_switches(live_dir, environ=None):
    """The game's switches without its passphrase (plan T1009 stage S4a, R-P7): a GameSide whose
    `candidates` is always `[]`, with the `enabled`, `port`, `external`, `triggers` and `debug`,
    the `profile` word and the stamp `read_game_side(live_dir, None, environ)` gives for the same
    files (its stamp's "file" always None: no rescue file is looked for). For the dashboard's `sdk`
    source, where CIG's bridge reads the passphrase itself and Python never holds it.

    The profile and `user.cfg` are read under the same rule (R16: a file is opened only when its
    write time or size changed), with a store of their own: what is kept of a file is its pair, its
    stamp and the values of the names SWITCHES and PORT list, never a `Secret` and never the
    passphrase's text, so a kept read of `read_game_side`'s is never handed out here and one of
    this function's never there. The game keeps the switches in the same file as the passphrase, so
    the file's bytes pass through this call; nothing of them is kept past it but those values.
    Reads only, and never raises."""
    nothing = GameSide([], None, None, None, None, None, "unreadable",
                       {"profile": None, "user.cfg": None, "file": None})
    try:
        environ = os.environ if environ is None else environ
        live = _folder(live_dir)
        stamp = {"profile": None, "user.cfg": None, "file": None}
        switch_attrs = [attr for _cfg, _env, attr in SWITCHES.values()]
        cfg_names = [name.lower() for name, _env, _attr in SWITCHES.values()] + [PORT[0].lower()]

        def attrs_only(data):              # the profile's switches; the attributes parsed go with the call
            attrs = _profile_attrs(data)
            return None if attrs is None else _Digest(None, {n: attrs[n] for n in switch_attrs if n in attrs})

        def cfg_only(data):                # user.cfg's switches and port, nothing else of the file
            cfg = _cfg_values(data)
            return _Digest(None, {n: cfg[n] for n in cfg_names if n in cfg})

        def kept_read(where, cap, digest):
            # `_read_kept`'s rule, under a key of this function's own ("switches", place): a kept
            # read is reused when the file's (write time, size) is the pair taken before it.
            key = ("switches", str(where))
            pair = settled = None
            try:
                st = os.stat(where)
                pair = (st.st_mtime_ns, st.st_size)
                settled = time.time_ns() - st.st_mtime_ns >= SETTLED_NS
            except (FileNotFoundError, NotADirectoryError):
                _keep(key, None)
                return None, None, "missing"
            except Exception:
                pair = None
            if pair is not None:
                with _STORE_LOCK:
                    kept = _STORE.get(key)
                    if kept is not None and kept.pair == pair:
                        _STORE.move_to_end(key)
                        return kept.digest, kept.stamp, "read"
            data, got_stamp, word = _read(where, cap)
            made = None
            if data is not None:
                made = digest(data)
                if made is None:
                    word = "unreadable"
            data = None
            _keep(key, _Kept(pair, got_stamp, made) if word == "read" and pair is not None and settled else None)
            return made, got_stamp, word

        got, profile = None, "missing"
        if live is not None:
            got, stamp["profile"], profile = kept_read(live.joinpath(*PROFILE), PROFILE_CAP, attrs_only)
        attrs = got.values if got is not None else {}
        cfg = {}
        if live is not None:
            for name in USER_CFG:
                got, kept_stamp, word = kept_read(live / name, USER_CFG_CAP, cfg_only)
                if word == "missing":
                    continue
                stamp["user.cfg"] = kept_stamp
                if got is not None:
                    cfg = got.values
                break
        switches = {}
        for field, (cfg_name, env_name, attr) in SWITCHES.items():
            from_profile = _access if field == "external" else _bool
            switches[field] = _first(_bool(cfg.get(cfg_name.lower())), _bool(_env(environ, env_name)),
                                     from_profile(attrs.get(attr)))
        port = _first(_port(cfg.get(PORT[0].lower())), _port(_env(environ, PORT[1])))
        return GameSide([], switches["enabled"], port, switches["external"], switches["triggers"],
                        switches["debug"], profile, stamp)
    except Exception:                       # a last resort, as read_game_side's
        return nothing


# ---------------------------------------------------------------------------- the parts

def _read_game_side(live_dir, data_dir, environ):
    environ = os.environ if environ is None else environ
    live = _folder(live_dir)
    stamp = {"profile": None, "user.cfg": None, "file": None}

    # Each file through `_read_kept` (R16): a digest, or None when there is nothing to take from it.
    got, profile = None, "missing"
    if live is not None:
        got, stamp["profile"], profile = _read_kept(live.joinpath(*PROFILE), PROFILE_CAP, _profile_digest)
    attrs, profile_secret = (got.values, got.secret) if got is not None else ({}, None)

    cfg, cfg_secret = {}, None
    if live is not None:
        for name in USER_CFG:
            got, kept_stamp, word = _read_kept(live / name, USER_CFG_CAP, _cfg_digest)
            if word == "missing":
                continue
            stamp["user.cfg"] = kept_stamp
            if got is not None:
                cfg, cfg_secret = got.values, got.secret
            break

    rescue = None
    folder = _folder(data_dir)
    if folder is not None:
        got, stamp["file"], _word = _read_kept(folder.joinpath(*RESCUE), RESCUE_CAP, _rescue_digest)
        if got is not None:
            rescue = got.secret

    candidates = []
    for source, secret in (("profile", profile_secret), ("user.cfg", cfg_secret), ("file", rescue)):
        if secret is not None and all(held != secret for _, held in candidates):
            candidates.append((source, secret))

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


def _read_kept(where, cap, digest):
    """(digest or None, stamp or None, word) for one file, `where`, opened only when it may have changed
    (R16). The file is `os.stat`ed by name first: missing there, it is `missing` and nothing is opened;
    when its (write time, size) equal the pair taken before the last kept read of the same place, that
    read's digest and stamp are given again and nothing is opened; else it is read as `_read` reads it
    and `digest(bytes)` makes what is kept of it (None: the bytes are not a file this reads, so the word
    is `unreadable`). Any other failure of the stat goes on to the open. Kept only when the word is
    `read` and the stat was taken SETTLED_NS or more after the file's write time; every other outcome
    drops what was kept for the place."""
    key = str(where)
    pair = settled = None
    try:
        st = os.stat(where)
        pair = (st.st_mtime_ns, st.st_size)
        settled = time.time_ns() - st.st_mtime_ns >= SETTLED_NS
    except (FileNotFoundError, NotADirectoryError):
        _keep(key, None)
        return None, None, "missing"
    except Exception:
        pair = None
    if pair is not None:
        with _STORE_LOCK:
            kept = _STORE.get(key)
            if kept is not None and kept.pair == pair:
                _STORE.move_to_end(key)
                return kept.digest, kept.stamp, "read"
    data, stamp, word = _read(where, cap)
    made = None
    if data is not None:
        made = digest(data)
        if made is None:
            word = "unreadable"
    _keep(key, _Kept(pair, stamp, made) if word == "read" and pair is not None and settled else None)
    return made, stamp, word


def _keep(key, kept):
    """Put `kept` in the store for `key`, or with None drop what was kept for it; at most STORE_MAX
    places, the least recently used dropped."""
    with _STORE_LOCK:
        _STORE.pop(key, None)
        if kept is not None:
            _STORE[key] = kept
            while len(_STORE) > STORE_MAX:
                _STORE.popitem(last=False)


def _forget():
    """Empty the store (for tests)."""
    with _STORE_LOCK:
        _STORE.clear()


def _secret(text):
    """A Secret for a valid text, else None."""
    return Secret(text) if valid(text) else None


def _profile_digest(data):
    """What is kept of a profile: its passphrase and its switches' values; None when it does not parse."""
    attrs = _profile_attrs(data)
    if attrs is None:
        return None
    names = [attr for _cfg, _env, attr in SWITCHES.values()]
    return _Digest(_secret(attrs.get(PASSPHRASE_ATTR)), {n: attrs[n] for n in names if n in attrs})


def _cfg_digest(data):
    """What is kept of `user.cfg`: its passphrase and the values of the switches' and the port's names."""
    cfg = _cfg_values(data)
    names = [name.lower() for name, _env, _attr in SWITCHES.values()] + [PORT[0].lower()]
    return _Digest(_secret(cfg.get(PASSPHRASE_CVAR)), {n: cfg[n] for n in names if n in cfg})


def _rescue_digest(data):
    """What is kept of the rescue file: the passphrase on its first line."""
    return _Digest(_secret(_first_line(data)), {})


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
