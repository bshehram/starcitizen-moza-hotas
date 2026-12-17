"""Normalizing names, and resolving what the user types (R-N1, R-N4, R-N5).

Names compare lower-cased with every character outside a-z0-9 removed, then through `ALIASES`
(each entry was a name one source spells otherwise; `status` lists what is still unmatched).
"""
import re

# normalized spelling -> the normalized spelling of the index (R-N1)
ALIASES = {
    'checkmatestation': 'checkmate',
    'kabirsoutpost': 'kabirspost',
    'sheperdsrest': 'shepherdsrest',
    'starlightservice': 'starlightservicestation',
    'area18': 'area18',
    # added from `status` on the live cache, 2026-12-16 (T932)
    'greenimperialhousingexchange': 'grimhex',      # UEX's station name for Grim HEX
    'hickesresearch': 'hickesresearchoutpost',      # UEX
    'deakinsresearch': 'deakinsresearchoutpost',    # UEX
}
SYSTEM_TAG = re.compile(r'\((stanton|pyro|nyx)\)')   # UEX: "Pyro Gateway (Stanton)"
# Commodity spellings that differ between the sources (normalized, after the (ore)/(raw) fold).
COMMODITY_ALIASES = {}
# What the user may type for a ship or a place (R-N5), normalized -> normalized name.
SHIP_ALIASES = {'ox': 'golemox', 'lib': 'liberator', 'teach': 'golemteachsspecial',
                'teachs': 'golemteachsspecial'}
PLACE_ALIASES = {'nb': 'newbabbage', 'a18': 'area18'}
MAX_CANDIDATES = 12


def norm(s):
    k = re.sub(r'[^a-z0-9]', '', SYSTEM_TAG.sub('', str(s or '').lower()))
    return ALIASES.get(k, k)


def norm_commodity(s):
    """R-N4: `(ore)` and `(raw)` are one marker: `Laranite (Raw)` = `Laranite (Ore)`."""
    t = re.sub(r'\(\s*raw\s*\)', '(ore)', str(s or '').lower())
    k = re.sub(r'[^a-z0-9]', '', t)
    return COMMODITY_ALIASES.get(k, k)


class Unresolved(Exception):
    """A name that matched no candidate, or more than one: exit 2, never a pick."""

    def __init__(self, what, text, candidates):
        self.what, self.text, self.candidates = what, text, candidates
        if candidates:
            shown = ', '.join(candidates[:MAX_CANDIDATES]) + (' ...' if len(candidates) > MAX_CANDIDATES else '')
            msg = f'"{text}" matches more than one {what}: {shown}'
        else:
            msg = f'no {what} matches "{text}"'
        super().__init__(msg)


def drop_the(text):
    """R-N5a as `resolve` reads it: `text` without a leading "the" (`the OX` -> `OX`); "the" alone
    gives '', which names nothing. For the whole-name rules of a ship (T950)."""
    head = str(text).split()
    if head and head[0].lower() == 'the':
        return ' '.join(head[1:])
    return str(text)


def resolve(text, items, what, aliases=None, normalize=norm):
    """The keys `text` names among `items` ({key: [names]}), by R-N5's order: exact normalized
    name; alias; unique prefix; unique substring; every word present. A leading "the" is dropped
    (R-N5a: `the OX` = `ox`); a name that is only "the" names nothing. Raises Unresolved."""
    head = str(text).split()
    if head and head[0].lower() == 'the':
        if len(head) == 1:
            raise Unresolved(what, text, [])
        text = ' '.join(head[1:])
    q = normalize(text)
    words = [normalize(w) for w in str(text).split() if normalize(w)]
    if not q:
        raise Unresolved(what, text, [])
    names = {k: {normalize(n) for n in ns if normalize(n)} for k, ns in items.items()}

    def pick(test):
        return sorted(k for k, ns in names.items() if any(test(n) for n in ns))

    steps = [lambda n: n == q]
    if aliases and q in aliases:
        a = aliases[q]
        steps.append(lambda n: n == a)
    steps += [lambda n: n.startswith(q), lambda n: q in n]
    if len(words) > 1:
        steps.append(lambda n: all(w in n for w in words))
    for test in steps:
        found = pick(test)
        if len(found) == 1:
            return found
        if len(found) > 1:
            return found   # several on one step: the caller decides (a place's shops are all of it)
    raise Unresolved(what, text, [])
