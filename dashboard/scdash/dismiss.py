"""The keys of the boxes the user can dismiss on the page (plan DX §4, §5.1): an alert, and the
plan's notice. A key is the box's identity: two boxes with one key are the same thing, and a
changed key is a new box. It is a digest of what makes the box that box (an alert's `id`, `level`,
`kind` and `title`, and for the preflight alert the missing devices; the notice's text), never of
words that change with the clock (an alert's `text` and `do`, a time worded for the screen).

The dismissed keys are kept in the user block of data/state.json, `user.dismissed.keys`, newest
last, each once, at most MAX_KEYS. A stored key hides only the box whose key is equal to it (rule
H1: set membership on the whole key, no prefix, no "same kind"); whatever is lost errs toward
showing (rule H2).

Pure and standard library only, with no import from the package, so that `alerts`, `board`, `plan`
and `service` can all import it."""
import hashlib
import re

KEY_RE = re.compile(r"[an][0-9a-f]{24}")     # "a" an alert, "n" a note; matched whole (fullmatch)
MAX_KEYS = 200                               # dismissed keys kept, the newest; past it the oldest goes
KEY_TAIL = 4 * MAX_KEYS                      # entries of a stored list looked at, from its end
KINDS = ("a", "n")


def key(kind, *parts):
    """`kind` ("a" or "n") and the first 24 hex characters of a SHA-256 over the parts as UTF-8
    (errors replaced), each part followed by a unit separator, so ("ab", "c") and ("a", "bc")
    differ. A part that is None reads as ""; any other part is taken as its text."""
    if kind not in KINDS:
        raise ValueError("a key's kind is 'a' or 'n'")
    h = hashlib.sha256()
    for p in parts:
        h.update(("" if p is None else str(p)).encode("utf-8", "replace"))
        h.update(b"\x1f")
    return kind + h.hexdigest()[:24]


def is_key(x):
    """True for a text KEY_RE matches whole."""
    return isinstance(x, str) and KEY_RE.fullmatch(x) is not None


def clean(raw):
    """(keys, left_out) from any JSON value: each key a KEY_RE text, each once, the newest MAX_KEYS
    of the list's last KEY_TAIL entries (the newest are at the end). `left_out` names what was left
    out, for one log line: a value that is not a list, entries that are not keys or are doubled,
    entries before the tail, keys over the cap. Only the last KEY_TAIL entries are looked at, so a
    list of any length is read in the same time. Never raises."""
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["a dismissed.keys that is not a list"]
    cut = max(0, len(raw) - KEY_TAIL)
    keys, seen, bad = [], set(), 0
    # The newest copy of a doubled key is the one kept, at its newest place: read from the end.
    for x in reversed(raw[cut:]):
        if not is_key(x) or x in seen:
            bad += 1
            continue
        seen.add(x)
        keys.append(x)
    keys.reverse()
    left_out = []
    if bad:
        left_out.append("%d dismissed key(s) that were not keys, or doubled" % bad)
    over = cut + max(0, len(keys) - MAX_KEYS)
    if over:
        left_out.append("%d dismissed key(s) over %d" % (over, MAX_KEYS))
        keys = keys[-MAX_KEYS:]
    return keys, left_out


def added(keys, k):
    """`keys` with `k` moved to the end (newest), cut to the newest MAX_KEYS (a new list)."""
    out = [x for x in keys if x != k] + [k]
    return out[-MAX_KEYS:]


def notes_kept(keys, k):
    """Every "a" key of `keys`, and of the "n" keys only `k` (None: none of them), in their order."""
    return [x for x in keys if not x.startswith("n") or (k is not None and x == k)]
