"""Events to state, as a pure function.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES). Everything else in this file is
this project's own.

The state is a fold over the events of one log: `build_state(events, names)`, or `State.apply`
one event at a time. It never looks at the wall clock and never asks where an event came from
(the log today, the telemetry stream in stage 6). Anything that needs "now" (how long a queue has
waited, how long the session has run) is a function that takes the time as an argument:
`clock_facts(state, now)`. The same events give the same state, whether they were read in one
pass, in pieces, or again after a restart.

Started from CSR's `LogState` (sc_livelog.py, commit ba6dad0, lines 128-434):
contracts by mission id, objectives by objective id, the quantum target with its route and fuel,
and a capped place history. Changed on the way in: it takes events, not lines; it has no
fall-back to the wall clock (CSR used time.time() for untimed lines, which a replay cannot repeat); it
keeps one contract per mission id (the game announces a contract again after a relog, seen in
7 logs of 2026-11); and it adds the session, ships, hangar queue, refinery, trade, deaths and the
joystick preflight check.

`apply()` is for log events only. It returns the feed lines the event produced or changed (dicts
with plain words; an empty list for events not worth a line); the state keeps the last 50. Each
line has an `id` unique within the session and stable across rereads (the event's offset and a
small index), and a `rev` that grows when the line's text is changed later (a jump's route and
fuel arrive a millisecond after the target). The timeline collects them all.

Other players' names: the state keeps those it sees (killers, ship channel owners, actors, and in
stage 3 the players the law notices name) in a private set, and `to_dict()` and
`build_summary()` replace any of them found in a text with "another player", whatever text it
is (a contract title, an objective).

Stage 3 added: failed and withdrawn contracts and objectives, the law
notices and pay; pickups and drop-offs read from objective texts; the session's tally of ships
destroyed, crippled and lost, counted once per vehicle at its highest level; a death taken from
the body item; and, from the reference tables (refdata.py), each contract's kind, view, setting
and giver, the ship's job and cargo grid, and each shop's kind and place. What the page needs
beyond the state (the view, its model, alerts, timers) is board.build(); the state's own
`plan`, `timers`, `alerts` and `view` slots stay empty.
"""
import math
import re
from array import array
from bisect import bisect_left, bisect_right
from collections import deque

from . import config
from . import killtargets
from . import law
from . import refdata
from .names import AT_KINDS, GROUND_SITE, KEPT_NUMBER_RE, UNNAMED, KeptPlaces, LocationNames, marker_vehicle, norm
from .words import GAP, GAP_CHARS, bare, spaces
from .words import clean_all, clean_text, duration, iso, money, scu, ship_class

ALERT, MAJOR, MINOR = "alert", "major", "minor"

# How an <EndMission> CompletionType reads [seen: Complete 13 and Abandon 7 of 20 in 2026-11].
# `Fail` and `Deactivate` come from other tools [ref, unverified here]; a
# withdrawn contract is "Deactivate" in the line and "Withdrawn" in its notice. Any other type is
# kept as its own lower-case word.
END_STATUS = {"complete": "complete", "abandon": "abandoned", "fail": "failed", "failed": "failed",
              "deactivate": "withdrawn", "withdrawn": "withdrawn"}
ENDED = {"complete", "abandoned", "failed", "withdrawn"}

# T207: `preflight.text` while the joystick check is off (an empty `joysticks.expected`).
JOY_OFF_TEXT = "the joystick check is off: joysticks.expected is empty in config.json"

# Objective texts that name a stop. Courier pickups and drop-offs are seen in the
# user's logs (samples/courier.log); the hauling manifest is in the game's text and other tools'
# parsers only [ref], so a stop read from it is marked unverified.
COLLECT_RE = re.compile(r"^(?:Collect|Pick ?up|Retrieve)\s+(.+?)\s+[Ff]rom\s+(.+)$")
DELIVER_RE = re.compile(r"^Deliver\s+(.+?)\s+[Tt]o\s+(.+)$")
HAUL_RE = re.compile(r"^Deliver\s+(\d{1,7})\s*/\s*(\d{1,7})\s+(SCU|Cargo Box(?:es)?|Boxes|Box)"
                     r"(?:\s+of\s+(.+?))?\s+to\s+(.+)$", re.I)
OBJECTIVE_ID_RE = re.compile(r"^(pickup|dropoff)_[0-9A-Fa-f]{8}-[0-9A-Fa-f-]{27}_(\d{1,3})")
QUANTITY_RE = re.compile(r"^\s*([\d.]{1,20})\s*([A-Za-z]*)\s*$")

# The tally's vehicle levels [ref: CSR: level 1 is crippled (a soft death), 2 destroyed].
CRIPPLED, DESTROYED = 1, 2
TALLY_KEEP = 100                                     # vehicles remembered for the tally
BURST_GAP = 2.0                                      # seconds between items of one recovery burst

# T1074, a planet laid out in one file (Nyx I): which town its ground's number stands for.
MAX_SITES_SEEN = 60            # the newest sites the game loaded that count as evidence of where the user is
SITE_KEEP_S = 300.0            # on entering another region, sites loaded longer ago than this no longer count
TOWN_LEAST = 5                 # a town needs this many of those sites, and TOWN_LEAD times the next town's
TOWN_LEAD = 2
MAX_ENTITIES = 2000            # places whose entity number in this session's log is remembered (T1080)
MAX_PLANETS = 200              # planets' and moons' entity numbers (T1119): 29 a server's sign-in [seen, build 13468618]
MAX_SPOTS = 8                  # places of a contract's markers remembered, and how far apart, in meters, two of them
SAME_SPOT_M = 10.0             # are one: written again after a relog, a place moves by less than a millimeter [seen]
MAX_UNNAMED = 20               # arrivals at a target logged as a number, whose feed lines a later name changes
# T1109: when an arrival or the stream says what place a quantum target's number is.
NEAR_S = 60.0                  # a place entered this soon after the drive's end is the target [seen, 5.0's logs to Dec 23,
#                                2026: all but one of those that came in 90 s; the first wrong place came at 177 s]
SAID_S = 2.0                   # the stream's name has stood this long for this target before it is remembered
END_S, END_ETA_S = 10.0, 5.0   # at an arrival: the name's last sample no older, and its time left no more
START_KINDS = (AT_KINDS - {"gateway"}) | {"planet", "moon", "field"}      # where a trip to a gateway can start from
MAX_GROUND_IDS = 400           # numbers of a planet's regions, towns and sites remembered

GAME_STATES = ("not_running", "menu", "in_game", "ended")

# Plan T1127: the notices of the edge of private property, whose turrets fire at who stays. ("Trespassing on <a player>'s
# Private Property" is another one, about a player's land.) [seen, build 13468618]
PROPERTY_IN, PROPERTY_OUT = "Entering Private Property", "Leaving Private Property"

# Things a downed or dead player cannot do. While downed or dead, one of these means the user is
# up again without a respawn [seen 2026-11, 36 "Incapacitated" notices: 26 followed by a respawn,
# 8 by one of these with no respawn, 2 by leaving the server; one item-loss burst was followed by
# a quantum target two minutes later and no respawn, so those items were not the user's (CSR
# warned of bursts for a body nearby). The emergency-services notice preceded a respawn 23 times
# of 23.]
ACTIVE_KINDS = {"quantum_target", "seat_left", "channel_joined", "ship_retrieved", "shop_buy",
                "shop_sell", "hangar_queue", "commodity_sell", "commodity_buy", "rental",
                "refinery_sell"}

# T215: a refinery kiosk's answer belongs to the newest request still unanswered no older than this
# (the one answer seen came 0.46 s after its request; a shop's answer is looked for as far back), and
# so many requests are remembered for it.
REFINERY_ANSWER_SECONDS = 120.0

# T787 (plan T781 §4.6, stage K3): a head's line belongs to the item drawn when it comes at most this
# many milliseconds after the draw's line (0 to 1 ms in 35 of 35 multi-tool draws [seen 2026-12-14]).
HEAD_MS = 50
REFINERY_ASKS = 10

# Stage FW4. The push lines' state words [seen: 4.10.3 logs, 2026-12-05].
OBJECTIVE_IN_PROGRESS = "MISSION_OBJECTIVE_STATE_INPROGRESS"
OBJECTIVE_COMPLETED = "MISSION_OBJECTIVE_STATE_COMPLETED"
MISSION_COMPLETED = "MISSION_STATE_COMPLETED"
MAX_PUSH_IDS = 64              # distinct objective ids kept per contract and push state
MAX_UNKNOWN_STATES = 20        # state words counted in `unknown_states`; past this a new one is not added
MAX_STATE_WORD = 64            # a state word is cut to this before it is counted
# The accept's own first objectives are not work: an objective event on a contract less than this
# many seconds of event time after that contract's accept does not set its `worked_t`.
ACCEPT_BURST_S = 60.0
# The events that name a vehicle and whose handler reads or sets its record (`_vehicle`, or its
# `status`): each sets the record's `last` (stage FW4).
VEHICLE_KINDS = {"quantum_target", "ship_retrieved", "seat_left", "stowed", "vehicle_destroyed"}
# The events after which `bought` is worked out again from the trades.
TRADE_KINDS = {"commodity_buy", "commodity_sell", "shop_result"}
# Plan T964 H-S1 to H-S3 (stage SW2a): the commodity kiosk's block, its lists and the lost ships.
KIOSK_HOLD_S = 900.0          # a kiosk ship line counts for a trade at most this long before it (event times)
MAX_KIOSK_ITEMS = 40          # list lines kept for one list
MAX_KIOSK_LISTS = 8           # ships whose newest list is kept; the oldest list goes first
MAX_LOST = 20                 # lost ships kept
# The notable kind of each cargo deck notice (`CargoDeck.what`), and its text (the alert's title).
CARGO_NOTES = {"transfer_complete": ("cargo_transfer_complete", "Cargo Transfer Complete"),
               "obstruction": ("cargo_obstruction", "Cargo Transfer Interrupted: Loading Area Obstruction"),
               "repossessed": ("cargo_repossessed", "Cargo Repossessed")}

# Names that are not anyone's, when a killer or an actor is logged [my reasoning]; "you" is the
# word the law notices put where the user is ("... against you").
NOT_A_NAME = {"", "unknown", "none", "null", "invalid", "you", "another", "player"}   # never "another another player"
OTHER_PLAYER = "another player"
SELF_DESTRUCTED_OTHER = "self-destructed, credited to " + OTHER_PLAYER    # `_credited_other` (T1083)
HANDLE_MISSING = "the user's handle was not found: the game's login line was not read in this session, so no name in the log " \
                 "is taken as the user's"          # `State.handle_missing` (T1083)
YOU = "you"                                         # the user's own handle, in public output
MAX_OTHERS = 1000          # other players' names remembered at once (a real session meets dozens)
MAX_NAME = 100             # a capture longer than this is not a handle
NOT_REDACTED = {"names", "ref", "me", "_others", "_others_re", "_forgotten_rx", "_forgot_order",
                "_forgot_sorted", "_kept_lower", "forget_hook", "_forgot_counts", "_kept_counts",
                "_forgot_lens"}
# Forgotten names still hidden in output, as 8-byte hashes (Python's own string hash: the table
# lives in this process only): 50,000 cost 0.8 MB with the sorted copy. Past that the oldest go.
MAX_FORGOTTEN = 50000
# Lookups per "-" part of a run in _hide_forgotten: a part makes at most one per number of parts
# the names held have, so no run is cut short while they have at most 8 different numbers of
# parts (real handles have 1 to 3; round 4 of the stage 3 review: at 4, names of 1 to 5 parts made
# a nameless run of 80 parts be hidden from part 77).
HIDE_BUDGET = 8
# A run of a text that may hold a handle: the characters law.HANDLE_RE accepts, so a name learned
# with a leading, trailing or doubled "-" is found again once forgotten (stage 3 review, round 3:
# the old run, word parts joined by single hyphens, could not match those).
_RUN_RE = re.compile("[%s]+" % law.HANDLE_CHARS)
_PUNCT = ".,;:!?()[]{}\"'"
# The search in a text that holds a gap character (`words.GAP`; `_gap_replace`, T391): a text may
# have GAP_BUDGET lookups a character of the text without its gap characters, plus 256, and never
# fewer than GAP_FLOOR. A start makes at most one lookup for each length a seen name has, so no
# text reaches the bound while the names held have 32 different lengths or fewer, and no text of
# 200 characters or fewer reaches it at all (99 lengths at most: 3 to MAX_NAME, and a longer
# handle's). Past it the rest of the text is replaced whole (fails closed).
GAP_BUDGET = 32
GAP_FLOOR = 20000
_GAP_RUN = re.compile("[%s]+" % GAP_CHARS)
_WORD = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_")   # the pattern's edge class
_BOUND = object()                                   # the tag of the span past the bound


def _fold(ch):
    """A character as the names pattern keys it: one character that re.I takes as equal to it, the
    same for all the characters re.I takes as equal. Lower case of upper case where both stay one
    character, so long s, dotless i, the final sigma and the Kelvin sign key as "s", "i", "σ" and
    "k" (stage 3 review, round 4: kept "bos" cut "boſ-x" to "another player-x"); else lower case
    (ß); else the first character of it (U+0130 to "i", which re.I matches too). So two names
    that differ only in case share one branch, and the longer is still tried first: with a branch
    per case, a kept "Bob_Q" matched inside a kept "bob_q-Smith" and left "another player-Smith"
    (stage 3 review, round 3)."""
    up = ch.upper()
    if len(up) == 1:
        low = up.lower()
        if len(low) == 1:
            return low
    low = ch.lower()
    return low if len(low) == 1 else low[:1]


def _key(name):
    """A name as the names pattern keys it (_fold, character by character)."""
    return name.lower() if name.isascii() else "".join(map(_fold, name))


def _parts(name):
    """How many "-" parts a name has ('Bob_Q-Smith' 2, '-Lead' 2, 'Dbl--Hy' 3)."""
    return name.count("-") + 1


def norm_name(name):
    """A name as the scrubber holds it (T391): cleaned (`words.clean_text`), every gap character
    (`words.GAP`) taken out, trimmed. A name learned with U+200B inside, or wrapped in U+FEFF, is
    held without it, so the search finds it whether a text writes the character or not."""
    n = clean_text(name or "")
    if GAP.search(n) is not None:
        n = GAP.sub("", n)
    return n.strip()


def _gap_replace(text, find, word, lens):
    """`text`, which holds a gap character (`words.GAP`), with every seen name in it replaced, each
    run of gap characters read both ways: as nothing, and as the edge of the text (T391).

    `j` is the text without its gap characters, `at[i]` the place in the text of `j[i]`, and `cuts`
    the places in `j` where a run of them sat. A span of `j` may start at 0, after a character that
    is not a word character (`[A-Za-z0-9_]`, the names pattern's edges) or at a cut, and may end at
    the end, before such a character or at a cut. From every start, in order and none skipped (a
    start inside a span already found is tried too: that finds the second of two overlapping
    names), every length in `lens` (the lengths the seen names have) whose end is a place to end
    gives a candidate, and `find(j, a, b)` says what `j[a:b]` is, or None. Finds that share a
    character are one group, replaced as one span from its first start to its last end; finds
    that only touch are two groups. `word(tags)` gives a group's replacement from its finds' tags,
    or None to leave the group as the text has it. A replaced span runs from its first character
    in the text to its last, with the gap characters between; those at its two sides stay outside.
    Everything else is copied as it is: the caller cleans.

    Bounded: only a candidate counts, at most max(GAP_BUDGET * len(j) + 256, GAP_FLOOR) of them.
    Past that, everything from the current start to the end is one more span, and its group is
    replaced with "another player" (fails closed: hidden, never left)."""
    parts, at, cuts, pos = [], [], set(), 0
    for g in _GAP_RUN.finditer(text):
        a, b = g.span()
        parts.append(text[pos:a])
        at.extend(range(pos, a))
        cuts.add(len(at))
        pos = b
    parts.append(text[pos:])
    at.extend(range(pos, len(text)))
    j = "".join(parts)
    n = len(j)
    sizes = sorted({size for size in lens if 0 < size <= n})
    if not sizes:
        return text
    wordch = [c in _WORD for c in j]
    isend = [False] + [b == n or not wordch[b] or b in cuts for b in range(1, n + 1)]
    spans, budget = [], max(GAP_BUDGET * n + 256, GAP_FLOOR)
    for a in range(n):
        if a and wordch[a - 1] and a not in cuts:
            continue                                # no edge before it: no name starts here
        for size in sizes:
            b = a + size
            if b > n:
                break                               # ascending: every later length is longer
            if not isend[b]:
                continue                            # no edge after it: no candidate, not counted
            budget -= 1
            if budget < 0:                          # the rest of the text is replaced whole
                spans.append((a, n, _BOUND))
                break
            tag = find(j, a, b)
            if tag is not None:
                spans.append((a, b, tag))
        if budget < 0:
            break
    if not spans:
        return text
    spans.sort(key=lambda x: (x[0], x[1]))
    out, rp, i = [], 0, 0
    while i < len(spans):
        a, b, tag = spans[i]
        tags = [tag]
        i += 1
        while i < len(spans) and spans[i][0] < b:   # shares a character: the same group
            b = max(b, spans[i][1])
            tags.append(spans[i][2])
            i += 1
        w = OTHER_PLAYER if _BOUND in tags else word(tags)
        if w is None:
            continue
        out.append(text[rp:at[a]])
        out.append(w)
        rp = at[b - 1] + 1
    out.append(text[rp:])
    return "".join(out)


def _held_gap(gone, keep):
    """The held-text redaction for a text with a gap character (T391): `gone`, the names being
    forgotten, and `keep`, the names still known and the handle, as keys (`_key`). A group of finds
    with a name of `gone` in it is replaced whole with "another player", a kept name overlapping it
    included (neither is cut); a group of kept names only is left exactly as the text has it. A key
    in both counts as kept, as the plain pattern's `swap` has it. Nothing is cleaned here."""
    gone = gone - keep
    lens = sorted({len(k) for k in gone} | {len(k) for k in keep})

    def find(j, a, b):
        k = _key(j[a:b])
        return "keep" if k in keep else "gone" if k in gone else None

    def word(tags):
        return None if all(t == "keep" for t in tags) else OTHER_PLAYER
    return lambda text: _gap_replace(text, find, word, lens)


class _Redactor:
    """A pattern with its own replacement, where `redact` expects a pattern. With `gap`, a text that
    holds a gap character goes to it instead (`_held_gap`, T391)."""

    def __init__(self, rx, fn, gap=None):
        self.rx, self.fn, self.gap = rx, fn, gap

    def sub(self, _repl, text):
        if self.gap is not None and GAP.search(text) is not None:
            return self.gap(text)
        return self.rx.sub(self.fn, text)


def name_regex(names):
    """One pattern for many names, as a trie (so a thousand names cost the length of the longest
    at each place, not a thousand tries), whole words only, without regard to case. None for no
    names."""
    trie = {}
    for name in names:
        node = trie
        # One branch for every case of a character (_fold); re.I matches each of them.
        for ch in _key(name):
            node = node.setdefault(ch, {})
        node[""] = {}

    def build(node):
        alts = [re.escape(ch) + build(sub) for ch, sub in sorted(node.items()) if ch]
        if not alts:
            return ""
        body = alts[0] if len(alts) == 1 and "" not in node else "(?:%s)" % "|".join(alts)
        return body + "?" if "" in node and alts else body
    if not trie:
        return None
    return re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % build(trie), re.I)


def redact(rx, x):
    """Replace the names `rx` matches with "another player" in every text inside `x`, changing
    the containers in place (dict values, list and deque items, set members); a text or tuple
    comes back new."""
    if isinstance(x, str):
        return rx.sub(OTHER_PLAYER, x)
    if isinstance(x, dict):
        for k, v in list(x.items()):
            nv = redact(rx, v)
            if nv is not v:
                x[k] = nv
        return x
    if isinstance(x, (list, deque)):
        for i, v in enumerate(x):
            nv = redact(rx, v)
            if nv is not v:
                x[i] = nv
        return x
    if isinstance(x, tuple):
        return tuple(redact(rx, v) for v in x)
    if isinstance(x, set):
        new = {redact(rx, v) for v in x}
        x.clear()
        x.update(new)
        return x
    return x


class State:
    """The dashboard's state for one log. Feed it events in file order with `apply`.

    `ref` is the reference tables (refdata.RefData); the process's shared one by default. They
    give contracts their kind and view, ships their job and cargo grid, shops their kind and
    place, and commodities their names: generic game data, the same on every reread."""

    def __init__(self, names=None, ref=None, joysticks=None, joysticks_refused=False):
        self.names = names if names is not None else LocationNames()
        self.ref = ref if ref is not None else refdata.shared()
        # The preflight check's devices (T207: `joysticks.expected` in config.json, judged by
        # config.judge_joysticks): None is the default, the MOZA pair; an empty list turns it off.
        # `joysticks_refused`: the file's list was refused and the default stands in (the Preflight
        # view says so, review T210 N1). Both kept across sessions (reset() leaves them), never in
        # to_dict().
        self.expected_joysticks = ([dict(w) for w in joysticks] if joysticks is not None
                                   else config.default_joysticks())
        self.joysticks_refused = joysticks_refused is True
        # Called with the names of each forgetting pass, after the state's own texts lost them
        # (the reader holds every feed line for `timeline` and takes them out of those too).
        self.forget_hook = None
        self.reset()

    # ------------------------------------------------------------------ life cycle

    def reset(self, session=None):
        self.session = {"id": session, "start": None, "local": None, "build": None,
                        "version": None, "game": "not_running", "world": None,
                        "ended": None, "last_t": None, "events": 0, "spawns": 0,
                        "in_game_since": None, "in_game_s": 0.0, "unreadable": 0, "withheld": 0,
                        "withheld_tips": 0,
                        # stage FW4: pushes naming a mission the state does not hold (nothing opened)
                        "pushes_unheld": 0}
        # Stage FW4: push state words the state does not know, word -> count (at most
        # MAX_UNKNOWN_STATES words); and the open commodity buy (`_bought_now`), or None.
        self.unknown_states = {}
        self.bought = None
        # Plan T964 H-S1 / H-S3 (stage SW2a): the commodity kiosk now (`kiosk`: the ship it loads
        # into, that line's time, the list lines read since), the newest list of each ship
        # (`kiosk_lists`: vehicle id -> {"t", "stacks"}), and the user's ships logged destroyed
        # (`lost`). `kiosk` is also reset on leaving the world and at a respawn. Plan T998 M-R3 (stage MG4):
        # `kiosk_t`, the event time of the newest commodity-kiosk line of any kind (`kiosk_ship`, `kiosk_item`,
        # `kiosk_location` or `shop_offer`), for the view rule `kiosk`; None where `kiosk` is reset.
        self.kiosk = {"ship": None, "ship_t": None, "items": []}
        self.kiosk_t = None
        self.kiosk_lists = {}
        self.lost = []
        self._others = {}                                     # other players' names: never shown;
        self._others_re = None                                # a dict as an ordered set, oldest first
        self._forgotten_rx = None
        self.forgotten = 0                                    # how many times names were forgotten
        self._forgot_order = array("q")                       # hashes of forgotten names, oldest first
        self._forgot_sorted = array("q")                      # the same, sorted for lookups
        self._forgot_counts = set()                           # "-" parts counts of forgotten names
        self._forgot_lens = set()                             # lengths of forgotten names (T391)
        self._kept_lower = None                               # the names known, lower case (scrub)
        self._kept_counts = ()                                # the same of the names known
        self._pending_world = None
        self.me = {"handle": None, "player_id": None}         # memory only
        self.server = {"shard": None, "joined": None, "shards": []}
        self.joysticks = []
        self.preflight = {"ok": None, "text": "no joysticks logged yet", "order": None, "missing": []}
        if not self.expected_joysticks:               # T207: the check is off (the key only then)
            self.preflight = {"ok": None, "text": JOY_OFF_TEXT, "order": None, "missing": [], "off": True}
        self._joy_final = False
        self.profile = None
        # Stage 6: whether the game started its telemetry stream, and on which port: the log's
        # announcement in the start-up block ({"port", "t"}), else None. A log fact, not a
        # reading: no value from the stream is ever kept in the state.
        self.stream = None
        self._startup = True          # the start-up block: no front-end request or Spawned! yet
        self.location = None
        # Plan T1127: since when the user is on private property, the time of the game's notice, or None: they left it,
        # respawned, left the world or the planet. Memory only: `to_dict()` does not carry it.
        self.trespass = None
        # PLAN T277 §4.9 (built in stage P1 for the place pick's drop rule; stage PR builds on it):
        # the unbroken time at one place key, {"place", "t", "docked_t"} or None (`_stay_seen`);
        # `docked_t` is the stay's arrival, a landing made in play (`_arrive`), else None.
        self.stay = None
        # PLAN T277 §4.9 (stage PR, review T280's C1): the event time of the session's first event at
        # which the ship record was the user's own, aboard, with the ship table's job "mining", or
        # whose `seat_left` line named a vehicle of a class with that job (`_mining_seen`); None until
        # then, and it never moves once set. Log facts only: the stream's seat never sets it.
        self.mined_t = None
        self.places = []
        self.body = None
        self.near = None
        self.zone = {"jurisdiction": None, "armistice": None, "monitored": None, "monitored_down": None,
                     "t": None}
        # T1080: `entities`, the entity number of each place this session's log has named beside its number -> its
        # code (None: two places of one number), for a quantum target logged as the number alone (`_learn_entity`);
        # `_unnamed`, the feed lines that call a place by such a number before its name came: [(number, line)].
        # T1119: `planets`, the planets' and moons' own (`entities` drops its oldest, and they are the first named).
        self.entities = {}
        self.planets = {}
        self._unnamed = deque(maxlen=MAX_UNNAMED)
        # T1109: `_told`, what an arrival or the game's stream has said of such numbers in this session (`_numbered`
        # has the order; `names.kept` holds the earlier sessions'); `_said`, the name the stream gives now for where
        # the drive goes, {"name", "since"}, or None. The stream's readings are no part of the state otherwise.
        self._told = KeptPlaces()
        self._said = None
        # T1074: `surface`, where the user is on a planet laid out in one file, or None away from one: {"planet":
        # its code, "t", "stack": the numbers of the region, town and site the user is in, outermost first, "at":
        # the code of the site they jumped to, while the numbers allow it (T1080)}. The log gives those numbers
        # as the user moves, never the names: `_ground_ids` (number -> code) is worked out from `_sites`, the
        # newest sites the game loaded around the user (`_name_ground`).
        self.surface = None
        self._sites = deque(maxlen=MAX_SITES_SEEN)
        self._close_by = {}
        self._ground_ids = {}
        self.ship = None
        self.vehicles = {}
        self.quantum = None
        self.jumps = []
        self.contracts = {}                                   # mission id -> contract, in order
        self.hangar = {"queue": None, "ready": None, "waits": []}
        self.refinery = []
        self.trade = []
        self._refinery_asks = []                    # T215: (trade row, feed line) of the last requests to sell to a refinery
        self.blueprints = []
        self.health = {"status": "ok", "t": None, "injuries": []}
        self._incident = None
        self.deaths = []
        self.recoveries = []
        self._extra_lines = []                      # feed lines not tied to the event's own kind
        self.ships_lost = []
        self.screenshots = []
        self.storage = None
        self.left_server = []
        self.notable = []
        self.fabricator = []
        self.feed = deque(maxlen=config.FEED_LEN)
        self.codes = set()
        self._loc_ids = {}                                    # landing id -> location code
        self._landing = None
        # PLAN T277 §4.9 (round 4): was the landing id held now (`_landing`) set by a landing made in
        # play? Gained by a line that changes the id from zero or none to a non-zero value while the
        # session is in the game world and no incident is open; kept through a change straight from
        # one non-zero id to another only if that line is in play too, never gained by one. False
        # while no landing is held (None or "0"), after a reset, from a respawn (round 5d, NP-R60)
        # and from leaving the world (round 5e, NP-R62) until a line gains it anew (NP-R61).
        self._landed_in_play = False
        self._last_disconnect = None
        self._storage_seen = {}
        # Stage 3: the session's tally, its run-ins with the law, pay, where the ship was left.
        self.tally = {"destroyed": 0, "crippled": 0, "lost": 0, "downed": 0}
        self._tally = {}                                      # vehicle id -> its highest level
        self.law = []
        self.rewards = []
        self.ship_left = None
        self._burst = None                                    # the item-recovery burst being read
        self._body_id = None                                  # the id of the user's body item (T194)
        # T787 (plan T781 §4.6, stage K3): the item in the user's right hand, {"class", "id", "t",
        # "head"}, or None. Set by a draw (events.ItemDrawn), its `head` by a head's line within
        # HEAD_MS of it, ended by its stow (the same id on another port), replaced by another draw,
        # and cleared by the user's new body, a quit and the session's start. The id stays here:
        # `to_dict()` gives {"class", "t", "head"}.
        self.held = None
        self._last_inv = None                                 # the last inventory location code
        # Stage 3 fills these from the plan data; kept here so the shape does not change.
        self.plan = None
        self.timers = []
        self.alerts = []
        self.view = None

    def apply(self, ev):
        """Apply one log event. Returns the feed lines it produced or changed (a list).

        For log events only: a second source (the telemetry stream, stage 6) gets an entry point
        of its own, so that it cannot move the session's last-event time or event count."""
        if ev.kind == "unreadable":                  # counted, and nothing else changes
            self.session["unreadable"] += 1
            return []
        if ev.kind == "session_start":
            self.reset(ev.session)
        elif ev.session != self.session["id"] and self.session["id"] is not None and ev.session:
            # A log that does not begin with its first line (a fragment): adopt its session.
            self.reset(ev.session)
        if self.session["id"] is None:
            self.session["id"] = ev.session
        self.session["last_t"] = ev.t
        self.session["events"] += 1
        if ev.kind != "joystick" and self.joysticks and not self._joy_final:
            self._joy_final = True
            self._check_joysticks()
        self._extra_lines = lines = []
        if self._incident is not None and ev.kind in ACTIVE_KINDS and ev.t - self._incident["t"] > 5:
            self._recovered(ev)
        handler = getattr(self, "_on_" + ev.kind, None)
        in_world = self.session["game"] == "in_game"
        out = handler(ev) if handler else None
        if in_world and self.session["game"] != "in_game":
            self.stay = None                       # left the world (the menu, a disconnect, a quit): the stay ends
            self._landed_in_play = False           # and the landing's standing with it (round 5e, NP-R62)
            self._leave_ground()                   # T1074: and the planet's ground
            self._kiosk_reset()                    # plan T964 H-S1: and the kiosk's ship with them
        self._place_told(ev)
        if self.mined_t is None and self._mining_seen(ev):
            self.mined_t = ev.t
        self._vehicle_facts(ev)
        if ev.kind in TRADE_KINDS:
            self._bought_now()
        if out is not None:
            level, text = out
            line = self._line(ev, ev.kind, level, text)
            lines.append(line)
            if ev.kind == "quantum_target" and self.quantum and self.quantum["offset"] == ev.offset:
                self.quantum["_line"] = line          # the route and fuel fill it in later
            elif ev.kind == "quantum_arrived" and self.quantum and KEPT_NUMBER_RE.fullmatch(self.quantum["_id"]):
                self._unnamed.append((self.quantum["_id"], line))        # its name may come later (T1080)
        k = 0
        for line in lines:                            # ids: the offset and the order within it
            if "id" not in line:
                line["id"] = "%d.%d" % (ev.offset, k)
                k += 1
        return lines

    def _vehicle_facts(self, ev):
        """Stage FW4 (ruling U9), after the event's handler: a vehicle record is
        `own` once the ship record tied to its id is the user's own (it never goes back), and an
        event of VEHICLE_KINDS naming a vehicle the state holds sets that record's `last`: the
        event's kind, its time and the location code then (None when the user is at no place)."""
        sh = self.ship
        if sh and sh["own"] and sh["vehicle_id"] is not None:
            v = self.vehicles.get(sh["vehicle_id"])
            if v is not None:
                v["own"] = True
        if ev.kind in VEHICLE_KINDS:
            v = self.vehicles.get(getattr(ev, "vehicle_id", None))
            if v is not None:
                loc = self.location
                v["last"] = {"event": ev.kind, "t": ev.t,
                             "at": loc["code"] if loc and loc["left"] is None else None}

    def _bought_now(self):
        """Stage FW4 (ruling U7): the newest commodity buy whose result is None or
        "Success" with no sale of the same resource after it whose result is None or "Success";
        else None. Worked out again after every commodity buy, commodity sale and shop result, so
        a refused buy is the fact only between its two lines."""
        sold = set()
        for r in reversed(self.trade):
            ok = r["result"] in (None, "Success")
            if not ok:
                continue
            if r["kind"] == "commodity_sell":
                sold.add(r["item"])
            elif r["kind"] == "commodity_buy" and r["item"] not in sold:
                self.bought = {"commodity": r.get("commodity"), "resource": r["item"], "scu": r.get("scu"),
                               "price": r["price"], "per_scu": r.get("per_scu"), "at": r.get("at"),
                               "t": r["t"]}
                return
        self.bought = None

    def _mining_seen(self, ev):
        """Is this event evidence of mining aboard (PLAN T277 §4.9, `mined_t`)? After its handler,
        the ship record is the user's own, aboard, and the ship table gives it the job "mining"; or
        the event is a `seat_left` line naming a vehicle whose class has that job. The log never
        records taking a seat, so being aboard the mining ship is the evidence there is. Which ship
        has that job is ships.hand.json's (the fleet's `job`, by the ship's own class)."""
        if ev.kind == "seat_left" and (self.ref.ship(ev.vehicle_class, None) or {}).get("job") == "mining":
            return True
        sh = self.ship
        return bool(sh and sh["own"] and sh["aboard"]) and (self.ship_info() or {}).get("job") == "mining"

    def _line(self, ev, kind, level, text):
        line = {"t": ev.t, "session": ev.session, "offset": ev.offset, "kind": kind,
                "level": level, "text": text, "rev": 0}
        self.feed.append(line)
        return line

    # ------------------------------------------------------------------ helpers

    def _place(self, code):
        return self.place_word(code) if code else "somewhere unknown"

    def place_word(self, code, short=False):
        """A location code in words: the names table's name (`short`: its short form), except
        that a parked ship's marker (names.MARKER_PREFIX) is named for the ship it stands for when
        this state has seen that ship ("your parked Anvil Liberator"), else "your parked ship".
        Never the marker's id (T215). A number is named by what has been told of it (`_numbered`), else "an unnamed
        place"."""
        vid = marker_vehicle(code)
        if vid is not None and vid in self.vehicles:
            return "your parked %s" % self._ship_word(vid)
        if isinstance(code, str) and KEPT_NUMBER_RE.fullmatch(code):
            known, name = self._numbered(code)
            if name and not known:
                return name
            code = known or code
        return self.names.short(code) if short else self.names.name(code)

    def _mine(self, name):
        """Is this name the user's? With no handle read no name is (T1083): until then every name counted, and 5.0's
        changed login line made every player's name the user's from Dec 18 to 19, 2026 (`handle_missing` tells it)."""
        h = self.me["handle"]
        n = norm_name(name)
        mine = h is not None and n.lower() == h.lower()
        if not mine:
            self._other(n)                         # the user's own comes out again at the login line (`_on_login`)
        return mine

    def handle_missing(self):
        """Is the user in a world with no handle read in this session (T1083)? Then the login line has changed again: no
        name is taken as the user's, and the service's log and `scdash.py timeline` say so, once a session."""
        return self.me["handle"] is None and self.session["spawns"] > 0

    def _other(self, name):
        """Remember another player's name, privately, so no text of ours ever shows it.

        The name is kept as the scrubber holds every name (`norm_name`): cleaned the way every
        text is cleaned (a name with U+202E inside matched no cleaned text, and leaked: stage 3
        review), and without its gap characters, which the scrubber reads both ways in a text
        (T391). The set is bounded (MAX_OTHERS) and fails closed: see `_forget`."""
        name = norm_name(name)
        if not name or name.lower() in NOT_A_NAME or not 3 <= len(name) <= MAX_NAME:
            return
        h = self.me["handle"]
        if h is not None and name.lower() == h.lower():
            return
        if name in self._others:
            del self._others[name]                 # seen again: the newest, last to be forgotten
            self._others[name] = None
            return
        self._others[name] = None
        self._others_re = None
        if len(self._others) > MAX_OTHERS:
            self._forget(list(self._others)[:MAX_OTHERS // 2])

    def _forget(self, names):
        """Forget the oldest names, and first take each of them out of every text the state
        holds, so a forgotten name can never show up again in anything kept from before. The walk
        goes over all of the state's own containers (not a list of them), so one added later is
        covered too. Names are forgotten half the set at a time, so a flood of names costs one
        walk per MAX_OTHERS // 2 of them. A forgotten name met again is learned again.

        The walk's pattern holds the names kept and the user's handle too, and leaves those as
        they are: a pattern of the forgotten names alone matched "Bob" inside a kept "Bob-Smith"
        and left "another player-Smith" (stage 3 review, round 2). Matching longest first, a
        handle is always replaced whole or not at all. The forgotten names stay hidden in
        output as hashes (`_hide_forgotten`)."""
        gone = set(names)
        h = self.me["handle"]
        keep = {_key(n) for n in self._others if n not in gone} | ({_key(h)} if h else set())
        rx = name_regex(list(self._others) + ([h] if h else []))
        if rx is not None:
            def swap(m, keep=keep):
                return m.group(0) if _key(m.group(0)) in keep else OTHER_PLAYER
            fn = _Redactor(rx, swap, _held_gap({_key(n) for n in gone}, keep))
            for key, value in self.__dict__.items():
                if key not in NOT_REDACTED:
                    redact(fn, value)
            self._forgotten_rx = fn
            self.forgotten += 1
        for n in names:
            self._others.pop(n, None)
        self._others_re = None
        order = self._forgot_order
        order.extend(hash(n.lower()) for n in names)
        if len(order) > MAX_FORGOTTEN:
            del order[:len(order) - MAX_FORGOTTEN]
        self._forgot_sorted = array("q", sorted(order))
        self._forgot_counts.update(_parts(n) for n in names)  # at most MAX_NAME + 1 values
        self._forgot_lens.update(len(n) for n in names)       # 3 to MAX_NAME: the search's lengths
        if self.forget_hook is not None:
            self.forget_hook(list(names))

    def redact_held(self, obj):
        """Take the names forgotten last out of a container held outside the state (the reader's
        lines waiting for `take_lines`). The reader calls it when `forgotten` changes."""
        if self._forgotten_rx is not None:
            redact(self._forgotten_rx, obj)

    def redact_names(self, obj, names):
        """Replace `names` (forgotten ones, collected by `forget_hook`) with "another player" in
        every text inside `obj`, in place, with one pattern that also holds the names known now
        and leaves those whole for the scrubber, as `_forget` does. The reader uses it on its list
        of every feed line once, when the list is read, instead of at every forgetting pass: a
        walk per pass made `timeline` quadratic in the number of names (stage 3 review, round 3:
        20,000 names took 2.1 s)."""
        if not names:
            return obj
        h = self.me["handle"]
        keep = {_key(n) for n in self._others} | ({_key(h)} if h else set())
        rx = name_regex(list(names) + list(self._others) + ([h] if h else []))

        def swap(m, keep=keep):
            return m.group(0) if _key(m.group(0)) in keep else OTHER_PLAYER
        return redact(_Redactor(rx, swap, _held_gap({_key(n) for n in names}, keep)), obj)

    def _hide_forgotten(self, text, kept, counts):
        """A forgotten name met later in a text that teaches nothing (a contract title naming a
        player forgotten long ago) is still hidden: every run of handle characters in the text is
        looked up among the hashes of the names forgotten, longest first across its "-" parts. A
        span that is a name still known (`kept`, lower case) is left whole for the scrubber, so
        neither pass can cut a handle in two. Only after a flood of names (MAX_OTHERS): a normal
        session pays nothing.

        Bounded (stage 3 review, round 3: every span of every run was joined and looked up, so a
        2,000-character "a-a-a-..." took 1.8 s): from each part, a span is tried only with a number
        of parts that some name forgotten or known has (`counts`, ascending; most often 1 and 2)
        and only when it is 3 to MAX_NAME characters long, and it is a slice of the run, not a
        join. A run of n parts may make at most HIDE_BUDGET * n + 64 lookups; past that the rest of
        the run is replaced whole (fail closed: hidden, never cut). A part makes at most one
        lookup per number in `counts`, so a run is cut short only when the names held (forgotten
        or known) have more than HIDE_BUDGET (8) different numbers of parts, which takes names of
        9 parts or more (stage 3 review, round 4: the old budget of 4 hid nameless runs of 40
        parts once names of 1 to 6 parts were held)."""
        table = self._forgot_sorted
        size = len(table)
        top = counts[-1] if counts else 0

        def gone(low):
            k = hash(low)
            i = bisect_left(table, k)
            return i < size and table[i] == k

        def run(m):
            s = m.group(0)
            if len(s) < 3:
                return s
            low = s.lower()                       # ASCII only: the same length as `s`
            if "-" not in s:                      # one part: most words
                if len(s) > MAX_NAME or low in kept or not gone(low):
                    return s
                return OTHER_PLAYER
            starts, ends, at = [], [], 0
            for piece in s.split("-"):
                starts.append(at)
                at += len(piece)
                ends.append(at)
                at += 1
            n = len(starts)
            budget = HIDE_BUDGET * n + 64
            out, i = [], 0
            while i < n:
                a = starts[i]
                hit = None
                # the counts that fit: no more parts than are left, no longer than MAX_NAME
                most = min(n, i + top, bisect_right(ends, a + MAX_NAME)) - i
                for x in range(bisect_right(counts, most) - 1, -1, -1):
                    j = i + counts[x]
                    b = ends[j - 1]
                    if b - a < 3:
                        break                     # shorter still for every smaller count
                    budget -= 1
                    if budget < 0:                # crafted names: hide the rest of the run whole
                        out.append(OTHER_PLAYER)
                        return "-".join(out)
                    k = low[a:b]
                    if k in kept:
                        hit = s[a:b]
                    elif gone(k):
                        hit = OTHER_PLAYER
                    else:
                        continue
                    out.append(hit)
                    i = j
                    break
                if hit is None:
                    out.append(s[a:ends[i]])
                    i += 1
            return "-".join(out)
        return _RUN_RE.sub(run, text)

    def scrub(self, obj):
        """`obj` (JSON-like) with every other player's name seen in this session replaced by
        "another player", and the user's own handle by "you", in every text, whatever it is and
        wherever it came from. Control and bidi characters are taken out of every text too
        (`words.clean_text`), so nothing the log says can steer a screen or a console.

        A text that holds a gap character (`words.GAP`: one `clean_text` drops, or one a page shows
        as nothing) is searched in code (`_gap_replace`, T391): each run of them is read both as
        nothing and as the edge of the text, every seen name (known, the handle, forgotten) that is
        a whole word in some reading is replaced, and names that overlap are replaced together as
        one "another player"; "you" only for the handle overlapping no other name. Then it is
        cleaned. The search compiles nothing: a gap text pays only the names pattern's rebuild
        after a newly learned name, once a call, as a plain text does. A text with none takes the
        names pattern as before."""
        handle = self.me["handle"]
        if not self._others and not handle and not self._forgot_sorted:
            return clean_all(obj)
        mine = handle.lower() if handle else None
        if self._others_re is None:
            self._others_re = name_regex(list(self._others) + ([handle] if handle else []))
            self._kept_lower = None
        rx = self._others_re
        if self._forgot_sorted:
            if self._kept_lower is None:
                self._kept_lower = {n.lower() for n in self._others} | ({mine} if mine else set())
                self._kept_counts = {_parts(n) for n in self._kept_lower}
            kept = self._kept_lower
            counts = sorted(self._forgot_counts | set(self._kept_counts))

            def hide(s):
                return self._hide_forgotten(s, kept, counts)
        else:
            hide = None

        def name_for(m):
            return YOU if m.group(0).lower() == mine else OTHER_PLAYER

        searched = []                               # T391: made at the first text with a gap character

        def gap_search():
            keys = {_key(n) for n in self._others}
            me = _key(handle) if handle else None
            lens = {len(k) for k in keys} | ({len(me)} if me else set())
            table = self._forgot_sorted
            size = len(table)
            forgot = self._forgot_lens if size else set()

            def find(j, a, b):
                n = b - a
                if n in lens:
                    k = _key(j[a:b])
                    if k == me:
                        return "me"
                    if k in keys:
                        return "other"
                if n in forgot and n >= 3:          # forgotten: by the hash of its lower case, as
                    h = hash(j[a:b].lower())        # _hide_forgotten looks it up
                    i = bisect_left(table, h)
                    if i < size and table[i] == h:
                        return "other"
                return None
            searched.append((find, sorted(lens | forgot)))
            return searched[0]

        def gap_word(tags):
            return YOU if tags == ["me"] else OTHER_PLAYER

        def walk(x):
            if isinstance(x, str):
                s = spaces(x)
                if GAP.search(s) is not None:       # a gap character: every reading (T391)
                    find, lens = searched[0] if searched else gap_search()
                    return clean_text(_gap_replace(s, find, gap_word, lens))
                if hide:                            # first: it leaves known names whole
                    s = hide(s)
                return rx.sub(name_for, s) if rx is not None else s
            if isinstance(x, dict):
                return {clean_text(k) if isinstance(k, str) else k: walk(v) for k, v in x.items()}
            if isinstance(x, (list, tuple)):
                return [walk(v) for v in x]
            return x
        return walk(obj)

    def _vehicle(self, vid, cls=None):
        if vid is None:
            return None
        v = self.vehicles.get(vid)
        if v is None:
            v = {"class": cls, "name": None, "retrieved": None, "hangar": None,
                 "status": "seen", "t": None,
                 # stage FW4 (`_vehicle_facts`): tied to the user's own ship record; the newest event
                 "own": False, "last": None}
            self.vehicles[vid] = v
            if len(self.vehicles) > 50:
                del self.vehicles[next(iter(self.vehicles))]
        if cls and v["name"] and self._other_ships_name(v["name"], cls):
            # The name came from a ship channel by a guess (`_on_channel_joined`), and the line's
            # class shows it is another ship's: the class wins [seen: 4 logs of 2026-11-29 to
            # 12-01, a Liberator given the name of the Pisces it carried].
            v["name"] = None
        if cls and not v["class"]:
            v["class"] = cls
        return v

    def _ship_word(self, vid, cls=None):
        v = self.vehicles.get(vid) if vid else None
        if v and v.get("name") and not (cls and self._other_ships_name(v["name"], cls)):
            return v["name"]
        # No channel named it: the game's name of its class (`_class_word`, plan T442 R7).
        return self._class_word(cls or (v or {}).get("class"))

    def _name_fits(self, name, cls):
        """Could a ship channel's name be this vehicle class? Asked through the reference, the
        one name rule (`RefData.ship_fit`, plan T442 R1, R2): the class's own name in the table
        first, the words rule (`words.fit`) after it. The words alone miss the own names of most
        classes [game: ships.json; "Anvil F7C-M Super Hornet Mk II" is ANVL_Hornet_F7CM_Mk2,
        "Origin 890 Jump" ORIG_890Jump, "Drake Golem Teach's Special" DRAK_Golem_Teach]. Every
        place the state asks whether a name fits a class comes here, or to `_fit`."""
        return self.ref.ship_fit(name, cls) > 0

    def _other_ships_name(self, name, cls):
        """Is a name given to a vehicle (from a ship channel) another ship's, now that a line gives
        the vehicle's class `cls`? Only on evidence: the name does not fit the class
        (`_name_fits`), and it fits the class of another vehicle seen this session, or it is
        the name of a fleet ship of another class. A name that merely does not fit stays: the
        words reject right names (review T155, finding 1), and a name some ship other than the
        vehicle's own fits is the only sign of the carried-ship guess going wrong (T145)."""
        if not (name and cls) or self._name_fits(name, cls):
            return False
        # (Neither the vehicle itself nor one of its class can fit here: the name does not fit `cls`.)
        if any(o["class"] and self._name_fits(name, o["class"]) for o in self.vehicles.values()):
            return True
        # By name the reference finds the fleet's ships only, and never `cls`'s own here: its name
        # would have fitted (`_name_fits` compares the same way, `names.norm`).
        return self.ref.ship(None, name) is not None

    def _cap(self, lst, n=config.MAX_LIST):
        del lst[:-n]

    def _note(self, ev, kind, text):
        self.notable.append({"t": ev.t, "kind": kind, "text": text})
        self._cap(self.notable)

    def _close_stint(self, t):
        s = self.session
        if s["game"] == "in_game" and s["in_game_since"] is not None:
            s["in_game_s"] += max(0.0, t - s["in_game_since"])
        s["in_game_since"] = None

    # ------------------------------------------------------------------ session

    def _on_session_start(self, ev):
        s = self.session
        s.update(id=ev.name, start=ev.t, local=ev.local, build=ev.build, game="menu")
        return MAJOR, "Game started (build %s)" % (ev.build or "?")

    def _on_game_version(self, ev):
        self.session["version"] = ev.version

    def _on_joystick(self, ev):
        self.joysticks = [j for j in self.joysticks if j["index"] != ev.index]
        self.joysticks.append({"index": ev.index, "name": ev.name, "guid": ev.guid})
        self.joysticks.sort(key=lambda j: j["index"])
        if self._joy_final or not self._joy_missing():
            self._check_joysticks()        # a pass can be told at once; a failure waits (see apply)
        return MINOR, "Joystick %d: %s" % (ev.index + 1, ev.name)

    def _joy_missing(self):
        expected = self.expected_joysticks
        return [w for w, at in zip(expected, match_joysticks(self.joysticks, expected)) if at is None]

    def _check_joysticks(self):
        """The preflight check: both the AB6 base and the MTQ throttle must be
        connected. Their order in the `Connected joystick<n>` lines does not matter.

        Since T207 the devices are a setting (`self.expected_joysticks`, the MOZA pair by default),
        each matched to at most one listed joystick (`match_joysticks`): every device in the list
        must be connected, and its texts take the labels (`_and`). The MOZA pair's texts are the
        same, word for word, as before. An empty list turns the check off: the verdict, at the
        first joystick line, is a pass that says so (`off`), so the rig reader's gate (the
        service's `_rig_condition_of`, which waits for `ok` to be set) still opens with the list.

        - Either one missing is a failure, the red alert. When the AB6 is missing, the keyboard or
          the MTQ takes the first slot and the stick does not work [seen: 12 launches in
          logbackups with the AB6 missing, root CLAUDE.md §1].
        - Both present in another order is a pass, with a note. On 2026-11-27 (the 12:57 PM
          launch) the lines listed the keyboard, the MTQ, then the AB6, and the user, in the
          Golem, reported that both the AB6 and the MTQ worked [the user's report]. Why the order
          does not matter is unconfirmed; perhaps the saved profile ties each joystick instance
          to its device by product id. The earlier rule, "AB6 joystick 1 and MTQ joystick 2",
          was an inference never tested with every device present, and raised a false alarm.

        A verdict is shown at once when both are listed; a failure only once the joystick lines
        have had their moment (the first other event after them)."""
        expected = self.expected_joysticks
        if not expected:
            self.preflight = {"ok": True, "text": JOY_OFF_TEXT, "order": None, "missing": [], "off": True}
            return
        where = match_joysticks(self.joysticks, expected)
        missing = [w for w, at in zip(expected, where) if at is None]
        usual = all(at == i for i, at in enumerate(where))
        order = "usual" if usual else "differs"
        labels = [w["label"] for w in expected]
        if missing:
            first = next((j for j in self.joysticks if j["index"] == 0), None)
            text = "%s not connected; joystick 1 is %s" % (
                _and([w["label"] for w in missing]), first["name"] if first else "not listed")
            self.preflight = {"ok": False, "text": text, "order": order,
                              "missing": [w["name"] for w in missing]}
        elif usual:
            places = ["%s joystick %d" % (label, i + 1) for i, label in enumerate(labels)]
            places[0] = "%s is joystick 1" % labels[0]
            self.preflight = {"ok": True, "text": "%s, as usual" % _and(places),
                              "order": order, "missing": []}
        else:
            places = ", ".join("%s is joystick %d" % (w["label"], at + 1) for w, at in zip(expected, where))
            # "which has worked" is the user's rig's (root CLAUDE.md §1); another list is told the
            # order only (review T210 S2)
            worked = ", which has worked" if config.is_default_joysticks(expected) else ""
            self.preflight = {"ok": True, "order": order, "missing": [],
                              "text": "%s connected; listed in a different order than usual "
                                      "(%s)%s" % (_all_of(labels), places, worked)}

    def _on_login(self, ev):
        handle = norm_name(ev.handle)               # as the scrubber holds every name (T391)
        self.me["handle"] = handle
        self._others.pop(handle, None)
        self._others_re = None                      # the scrubber now knows the handle too
        return MINOR, "Logged in"

    def _on_character(self, ev):
        if ev.current or self.me["player_id"] is None:
            self.me["player_id"] = ev.player_id

    def _on_profile_loaded(self, ev):
        self.profile = {"name": ev.name, "t": ev.t}
        return MAJOR, "Control profile %s loaded" % ev.name

    def _on_front_end(self, ev):
        self._startup = False
        s = self.session
        was = s["game"]
        self._close_stint(ev.t)
        self._close_queue(ev.t, "back to the menu")
        self._close_jump(ev.t, "back to the menu")
        self._leave_zone(ev.t)
        self._pending_world = None
        s["game"] = "menu"
        s["world"] = None
        if ev.reason == "ProcessBootRequest":
            return MINOR, "Main menu"
        if was == "in_game" or ev.reason == "OnLobbyPostGameUnload":
            return MINOR, "Back at the main menu"
        return None

    def _close_jump(self, t, why):
        """A quantum target still open when the user leaves the world (the menu, a disconnect, a
        new server, a respawn) is over: else it would bring Travel back on the next server
        (stage 3 review)."""
        q = self.quantum
        if q and q["closed"] is None:
            q["closed"], q["closed_by"] = t, why

    def _leave_zone(self, t):
        """Out of the world: "Monitored Space Down" was about where the user was. Without a
        "Restored" notice it would stay down for good (stage 3 review)."""
        self.trespass = None                          # plan T1127: so was the private property
        self._cut_targets(t)
        if self.zone.get("monitored_down"):
            self.zone.update(monitored_down=None, t=t)

    def _cut_targets(self, t):
        """T1138: the server is left: the kill targets and the generators still being waited for would have come from it."""
        for c in self.contracts.values():
            if c["_kill"] is not None:
                c["_kill"].cut(t)

    def _on_join_server(self, ev):
        self._close_jump(ev.t, "joined a server")
        self._leave_zone(ev.t)
        self._pending_world = "pu"
        self.server["shard"] = ev.shard
        self.server["joined"] = ev.t
        if ev.shard and ev.shard not in self.server["shards"]:
            self.server["shards"].append(ev.shard)
        # The shard's name says which server the user was on: kept in the private form only, so
        # not in the feed line either (stage 3 review of the wiring).
        return MINOR, "Joining a server"

    def _on_stream_announced(self, ev):
        # Only in the start-up block: before the game's first front-end request and its first
        # `Spawned!` (the menu's), which come in that order; the line came 100 and more lines
        # before the front-end request in every backup [seen 2026-11-28]. The first one wins: a
        # line of that shape later in the log is not the game's announcement. (`session["game"]`
        # cannot say it: the session's first line already sets it to "menu".)
        #
        # 5.0's "Local services server is running on ..." lines (`late_ok`) are taken whenever they
        # come, and the newest wins: 5.0 can start the server from its options mid-session, and a
        # stop and a start can move the port [PTU build 13461600, provisional; events.py LOCAL_RE].
        if getattr(ev, "late_ok", False) is True:
            self.stream = {"port": ev.port, "t": ev.t}
        elif self._startup and self.stream is None:
            self.stream = {"port": ev.port, "t": ev.t}
        return None                                # no feed line

    def _on_stream_stopped(self, ev):
        # 5.0's "Local services server stopped": the stream's announcement is forgotten, whichever
        # line made it, so the service's gate shuts until another one comes (plan T981 5.6).
        self.stream = None
        return None                                # no feed line

    def _on_connecting(self, ev):
        if self._pending_world is None:
            self._pending_world = "other"         # Arena Commander and the like: no <Join PU>
        return None

    def _on_spawned(self, ev):
        self._startup = False
        s = self.session
        if s["game"] == "in_game":
            return self._respawn(ev)
        if self._pending_world is not None:
            s["game"] = "in_game"
            s["world"] = self._pending_world
            s["in_game_since"] = ev.t
            s["spawns"] += 1
            self._pending_world = None
            if self.health["status"] != "ok":          # a fresh entry into the world
                self.health = {"status": "ok", "t": ev.t, "injuries": []}
            if s["world"] == "pu":
                return MAJOR, "In the game world"
            return MAJOR, "In a game mode outside the universe (no server join logged)"
        return None                                # the menu's own spawn

    def _on_disconnected(self, ev):
        if ev.cause == 30010:                      # "Nub destroyed": between menu and game, not an end
            return None
        last = self._last_disconnect
        self._last_disconnect = (ev.t, ev.cause, ev.reason)
        if last and last[1] == ev.cause and last[2] == ev.reason and ev.t - last[0] < 2.0:
            return None                            # the twin line of the one just read
        what = disconnect_kind(ev.cause, ev.reason)
        self.left_server.append({"t": ev.t, "cause": ev.cause, "reason": ev.reason, "what": what})
        self._cap(self.left_server)
        self._close_stint(ev.t)
        self._close_queue(ev.t, "left the server")
        self._close_jump(ev.t, "left the server")
        self._leave_zone(ev.t)
        self._close_incident(ev.t)
        if self.session["game"] == "in_game":
            self.session["game"] = "menu"
        level = ALERT if what in ("server crash", "kicked for inactivity") else MAJOR
        return level, {"left": "Left the server", "menu": "Left to the main menu",
                       "server crash": "The server crashed: back to the menu",
                       "kicked for inactivity": "Kicked for inactivity"}.get(
                           what, "Disconnected (%s)" % ev.reason)

    def _on_quit(self, ev):
        self._close_stint(ev.t)
        self._close_queue(ev.t, "quit")
        self._close_incident(ev.t)
        self.held = None                              # T787: the session's end holds nothing
        self.trespass = None                          # plan T1127: ... and is on nobody's land
        self._cut_targets(ev.t)
        self.session["game"] = "ended"
        self.session["ended"] = {"t": ev.t, "how": "quit", "cause": ev.cause, "reason": ev.reason}
        return MAJOR, "Quit the game"

    # ------------------------------------------------------------------ places

    def _arrive(self, ev, code, how, docked, loc_id=None):
        loc = self.location
        if loc and loc["code"] == code and loc["docked"] == docked and loc["left"] is None:
            return None
        # PLAN T277 §4.9 (round 4): an arrival is a docked location reached by landing in play.
        # Not one: a docked location that follows a docked, unleft location of the same place
        # key (a new code of it, the storage screen), and a landing made outside play (a log-in at
        # a station and a re-join after the menu write theirs before `Spawned!`) or while an
        # incident was open (a respawn's place), or one never seen (a log fragment), or one a
        # respawn came after (round 5d, NP-R60: `_respawn` ends its standing), or a place the id
        # reached straight from a landing that was not one made in play (round 5e, NP-R61: a
        # respawn's place written again after `Spawned!`, a log-in's or a re-join's moved on).
        arrival = docked and self._landed_in_play and not (
            loc and loc["docked"] and loc["left"] is None
            and self.names.place(loc["code"]) == self.names.place(code))
        self.location = {"code": code, "how": how, "t": ev.t, "docked": docked,
                         "id": loc_id, "left": None, "by": None}     # `by`: `_inside_changed`
        self._drop_far_body(code)
        if self.names.known(code) and self.names.ground_planet(self.names.entry(code).get("body")) is None:
            self.trespass = None                      # plan T1127: a place off the planet
        self._stay_seen(ev.t, arrival)
        self.codes.add(code)
        # From CSR sc_livelog.py lines 199-204: a place joins the capped history when it differs
        # from the last one. Changed: codes are kept, not names.
        if not self.places or self.places[-1]["code"] != code:
            self.places.append({"code": code, "t": ev.t, "how": how})
            self._cap(self.places, config.MAX_PLACES)
        q = self.quantum
        if q and q["closed"] is None and docked:
            q["closed"], q["closed_by"] = ev.t, "docked"
        if how == "quantum":
            return MAJOR, "Arrived at %s" % self._place(code)
        return MAJOR, "At %s" % self._place(code)

    # `Update Inventory Location ... Landing [a] -> [b]. Location [c] -> [d]` [seen 2026-11]: `b`
    # is the place the user is landed at, 0 when not landed (it becomes 0 on leaving a station or
    # a city, and stays 0 in flight); `d` is a zone inside it and changes when walking from New
    # Babbage's city to a sub-location while `b` stays the same. So the landing id is the place,
    # and `RequestLocationInventory`, logged just after, names it.
    # T1080: both numbers are worked out from the star map (`names.by_number`), so the place is named by this line
    # alone: at sign-in up to 30 s before `RequestLocationInventory`, and where that line came minutes later or never
    # (Levski on Dec 19, 2026, 6 min 26 s; 15 of 121 logs' landings) [seen]. A number the table does not know names
    # nothing; a code the log itself has given for a landing id stands before the table's.
    def _on_inventory_location(self, ev):
        out = self._landing_changed(ev)
        inside = self._inside_changed(ev)
        if out and inside:                         # two steps in one line: out of a landing, into another place
            self._extra_lines.append(self._line(ev, ev.kind, *out))
        ground = self._ground_moved(ev)
        return inside or out or ground

    def _landing_code(self, number):
        """The code of the place a landing id stands for: the log's own pair, else the star map's, else None."""
        return self._loc_ids.get(number) or self.names.place_at(number)

    def _landing_changed(self, ev):
        # PLAN T277 §4.9 (round 4): whether this landing was made in play, judged at this line's
        # moment against the id held before it. The time of the line that later names the place
        # decides nothing: at a first log-in it can come a minute into play [seen: run_a.log
        # line 35]. A line that leaves the id as it was (a walk between zones, a re-join or a
        # respawn at the same station) changes nothing. Made in play also means no respawn came
        # after that line: `_respawn` sets the mark False (round 5d, NP-R60).
        # Round 5e (T373, NP-R61): only a change from zero or none is a landing. A line that takes
        # the id straight from one non-zero id to another is none: a jump through a jump point, or
        # the game writing a respawn's place again seconds after `Spawned!` [seen 2026-12-06]. It
        # keeps the standing of the landing it continues, and only while it is itself in play with
        # no incident open; it never gains it. The id held decides, not the line's own `Landing
        # [a]`: `a` keeps the last non-zero id in flight and is `[0]` on every entry into the world.
        if not ev.landing_to or ev.landing_to == "0":
            self._landed_in_play = False
        elif ev.landing_to != self._landing:
            in_play = self.session["game"] == "in_game" and self._incident is None
            if self._landing not in (None, "0"):
                in_play = in_play and self._landed_in_play
            self._landed_in_play = in_play
        self._landing = ev.landing_to
        loc = self.location
        if ev.landing_to == "0":
            if loc and loc["docked"] and loc["left"] is None:
                loc["left"] = ev.t
                self.stay = None                   # the location is left: the stay ends
                return MAJOR, "Left %s" % self._place(loc["code"])
            return None
        code = self._landing_code(ev.landing_to)
        if code:
            self._last_inv = code
        if loc and loc["docked"] and loc["left"] is None and (
                loc["id"] == ev.landing_to or (code and self.names.place(code) == self.names.place(loc["code"]))):
            loc["t"], loc["id"] = ev.t, ev.landing_to   # still here: moved inside it, or confirmed
            self._stay_seen(ev.t)                      # a walk between zones continues the stay
            return None
        if code:
            return self._arrive(ev, code, "inventory", True, ev.landing_to)
        return None

    def _inside_changed(self, ev):
        """T1080: a place with no landing of its own (an asteroid base, Security Post Kareah, an outpost's homestead):
        `Landing [0]` with the place's number as the `Location`, which changes again on leaving it [seen: 20 stays of
        13 s to 28 min in 121 logs]. The user is at it, not docked. These zones are small: a ship parked outside one
        is out of it, so leaving one puts the user back where the quantum drive had brought them (a mission beacon
        beside it), and the place a quantum drive ended at does not end with its zone."""
        loc, out = self.location, None
        code = self.names.place_at(ev.location_to) if ev.landing_to == "0" else None
        here = loc is not None and not loc["docked"] and loc["left"] is None
        if here and code and self.names.place(code) == self.names.place(loc["code"]):
            loc["t"] = ev.t                                  # still here, or where the quantum drive said
            self._stay_seen(ev.t)
            return None
        by = loc if here and loc["how"] == "quantum" else None
        if here and loc["id"] is not None and loc["id"] != ev.location_to:
            out = MAJOR, "Left %s" % self._place(loc["code"])
            by = loc["by"]
            if by:
                self.location = dict(by, t=ev.t)
                self._stay_seen(ev.t)
            else:
                loc["left"], self.stay = ev.t, None
        if code:
            self._last_inv = code
            out = self._arrive(ev, code, "inventory", False, ev.location_to)
            self.location["by"] = by
        return out

    # T1074. A planet laid out in one file (Nyx I, 5.0) has no codes in the log for its places. The same line
    # gives a number per region, town and site, and the planet's own number above them [seen, three flights of
    # Dec 18 and 19, 2026]: `Landing [0] -> Location [planet]` over it, then one non-zero number, the same in both
    # fields, per step in (the region's, the town's, the site's) and per step back out. The planet's number is
    # worked out from its star-map record (names.planet_of); the others are made while the game runs and are
    # in no file. So how deep the user is comes from the numbers, and the names from the sites the game loads
    # around them (`_on_site_loaded`): on every flight those were all in one region and most of them in one town.
    def _ground_moved(self, ev):
        planet = self.names.planet_of(ev.location_to)
        s = self.surface
        if planet is not None:                                # over the planet, in no region
            if s is None or s["planet"] != planet:
                s = self._over_planet(ev, planet)
            if s["stack"]:                                    # out of the region: away from the site jumped to
                s["at"] = None
            s["stack"], self._close_by = [], {}
            return self._ground_place(ev)
        if s is None:
            return None
        if not ev.landing_to or ev.landing_to == "0" or self._landing_code(ev.landing_to):
            planet, loc = s["planet"], self.location          # off to space, or straight to a place with a code
            self._leave_ground()
            self.trespass = None                              # plan T1127
            if loc and not loc["docked"] and loc["left"] is None and loc["how"] in ("surface", "quantum") \
                    and self.names.entry(loc["code"]).get("body") == self.names.entry(planet).get("body"):
                loc["left"], self.stay = ev.t, None
                return MAJOR, "Left %s" % self._place(planet)
            return None
        n, stack = ev.landing_to, s["stack"]
        if n in stack:
            del stack[stack.index(n) + 1:]
        else:
            if not stack:
                while self._sites and ev.t - self._sites[0][0] > SITE_KEEP_S:
                    self._sites.popleft()                     # another region: what loaded over the last one is old
            if len(stack) >= 2:
                del stack[2:]                                 # sites lie side by side in a town
            stack.append(n)
        if len(stack) < 2:
            self._close_by = {}
        return self._ground_place(ev)

    def _over_planet(self, ev, planet, at=None):
        self._leave_ground()
        self.surface = {"planet": planet, "t": ev.t, "stack": [], "at": at}
        return self.surface

    def _leave_ground(self):
        self.surface = None
        self._sites.clear()
        self._close_by = {}

    def _jumped_to_site(self, ev, code):
        """T1080: the quantum drive ended at a site or town of a planet's ground (5.0 routes a jump from orbit down to
        one): the user is at it until the log's numbers say otherwise (`_site_at`)."""
        if self.names.ground(code) is None or self.names.entry(code).get("kind") == "region":
            return
        planet, s = self.names.ground_planet(self.names.entry(code).get("body")), self.surface
        if planet is None:
            return
        if s is None or s["planet"] != planet:
            self._over_planet(ev, planet, code)
        else:
            s["at"] = code

    def _site_at(self):
        """The code of the site jumped to (`surface["at"]`) while the numbers allow it, else None, for good: a region
        or a town that is not the site's own ends it, as leaving its region does (`_ground_moved`)."""
        s = self.surface
        at = self.names.ground(s["at"]) if s and s["at"] else None
        if at is not None and any(own is not None and self._ground_ids.get(n) not in (None, own)
                                  for n, own in zip(s["stack"], at)):
            s["at"] = None
        return s["at"] if s else None

    def _learn_entity(self, ev, number, name):
        """T1080: the log names a place's entity beside its number. 5.0 gives a quantum target as the number alone
        when the star map has no code for it [seen: Nyx I, Levski and a town's hub site, Dec 18 and 19, 2026], and the
        name can come after it: the target, the arrival and the place then take the name, and their feed lines with
        them. Names that are no place in the table are passed over; a number with two places' names names neither."""
        if not number or not self.names.known(name):
            return
        if number in self.entities:
            had = self.entities[number]
            if had is not None and self.names.place(had) != self.names.place(name):
                self.entities[number] = None
                self._keep(number, ev.t)
            elif had is not None:
                self._keep(number, ev.t, had)
            return
        if len(self.entities) >= MAX_ENTITIES:
            del self.entities[next(iter(self.entities))]
        self.entities[number] = name
        self._keep(number, ev.t, name)
        if number in self.codes or any(j["_id"] == number and j["target"] != name for j in self.jumps):
            self._named_late(ev, number, name)

    def _named_late(self, ev, number, name):
        """A number is told to be the place `name` (a code; None: it has a name and no code, T1109): the jumps to it,
        the place the drive ended at and their feed lines say so, whatever they said before."""
        jumps = [j for j in self.jumps if j["_id"] == number]
        since = min((j["selected"] for j in jumps), default=0)
        said = {number} | {j["target"] for j in jumps}           # what the number was taken for until now
        new = name or number

        def was(code, how, t):
            return code == number or (how == "quantum" and code in said and t >= since)

        if name:
            self.codes.discard(number)
            self.codes.add(name)
        for j in jumps:
            j["target"] = new
            self._update_jump_line(j)
        for p in self.places:
            if was(p["code"], p["how"], p["t"]):
                p["code"] = new
        for k in range(len(self.places) - 1, 0, -1):             # the same place twice in a row is one
            if self.places[k]["code"] == self.places[k - 1]["code"]:
                del self.places[k]
        for v in self.vehicles.values():
            if v.get("last") and v["last"]["at"] == number:
                v["last"]["at"] = new
        if self.ship_left and self.ship_left["code"] == number:
            self.ship_left["code"] = new
        loc = self.location
        if loc and was(loc["code"], loc["how"], loc["t"]):
            if self.stay and self.stay["place"] in (loc["code"], self.names.place(loc["code"])):
                self.stay["place"] = self.names.place(new)
            loc["code"] = new
            if name:
                self._drop_far_body(name)
                if loc["left"] is None and loc["how"] == "quantum":
                    self._jumped_to_site(ev, name)
        for n, line in self._unnamed:
            text = "Arrived at %s" % self._place(new)
            if n == number and line["text"] != text:
                line["text"] = text
                line["rev"] += 1
                self._extra_lines.append(line)

    # T1109. 5.0 gives most quantum targets as the number alone, and the log's own pairs above name the planets and the
    # sites of a planet's ground, but no station, gateway or outpost. Two more words tell a number's place: the place
    # the user is at when the drive has ended (`_place_told`), and the name the game's stream gives while the drive
    # aligns and travels (`stream_destination`). What is told is kept for the sessions after this one (`names.kept`).

    def _numbered(self, number):
        """(code, name) of the place a quantum target's number stands for, each or both None: the log's own pair of this
        session, else what was told in it, else what earlier sessions kept."""
        if number in self.entities:
            return self.entities[number], None
        if number in self._told.rows:
            return self._told.get(number)
        return self.names.numbered(number)

    def _keep(self, number, t, code=None, name=None):
        if not KEPT_NUMBER_RE.fullmatch(number):
            return
        self._told.learn(number, t, code, name)
        if self.names.kept is not None:
            self.names.kept.learn(number, t, code, name)

    def _tell(self, ev, number, code=None, name=None):
        """An arrival (`code`) or the stream (`name`) says what place a quantum target's number is. The newer word
        wins, but never over the log's own pair of this session; a place the stream calls by another of its names, or
        by the one it gave before, is the same place. `ev`: the event, or for the stream its time as `ev.t`."""
        had, called = self._numbered(number)
        if name:
            same = name == called or (had is not None and self.names.called(had, name))
            if same or number in self.entities:
                if had or same:
                    self._keep(number, ev.t, had, name)
                return
        elif number in self.entities or (had and self.names.place(had) == self.names.place(code)):
            return
        self._keep(number, ev.t, code, name)
        self._named_late(ev, number, code)

    def _elsewhere(self, q, code):
        """Is this place another than the one the jump started from?"""
        e, start = self.names.entry(code), norm(q["start"])
        return self.names.place(code) != q["_from"] and (not start or start not in (norm(e.get("name")), norm(e.get("short"))))

    def _entered(self, q):
        """The code of the place the log has put the user at since the jump's target was set, or None."""
        loc = self.location
        if loc is None or loc is q["_loc"] or loc["left"] is not None or loc["how"] != "inventory" \
                or self.names.entry(loc["code"]).get("kind") not in AT_KINDS or not self._elsewhere(q, loc["code"]):
            return None
        return loc["code"]

    def _place_told(self, ev):
        """The first place the user enters after the drive has ended, within NEAR_S, is the quantum target. A jump to
        a gateway mostly logs no arrival line [seen: 9 of 11]: then the first place entered since the target was set
        counts when it is a gateway and the trip started at a known place that is none, for nothing but the drive
        crosses that way, and the drive goes to its target alone."""
        q = self.quantum
        if q is None or q["_done"]:
            return
        if self._incident is not None or q["closed_by"] not in (None, "arrival", "docked"):
            q["_done"] = True                      # a respawn's place, another server's: not the target's
            return
        code = self._entered(q)
        if code is None:
            return
        if q["arrived"] is None:
            if not q["_passed"] and self.names.entry(code).get("kind") == "gateway" and self._starts_afar(q):
                self._tell(ev, q["_id"], code)
                q["_done"] = True
            q["_passed"] = True
        else:
            if self.location["t"] - q["arrived"] <= NEAR_S:      # before it too: the zone's line can come first (T1080)
                self._tell(ev, q["_id"], code)
            q["_done"] = True

    def _starts_afar(self, q):
        place = self.names.find_place(q["start"])
        kinds = {e.get("kind") for e in self.names.table.values() if place and e.get("place") == place}
        return bool(kinds & START_KINDS) and "gateway" not in kinds

    def stream_destination(self, t, state, name, eta):
        """The quantum drive as the game's stream has it at `t` (T1109): the drive's `state`, the `name` of where it goes
        and the seconds left, each None when the stream does not say. Returns the feed lines it changed.

        The name is taken for the jump that is open in the log. One that stood already when this target was set was the
        last one's: it counts again only once it has gone or changed. A jump with no stop on its way goes to its target,
        so its name is the number's after SAID_S. With a stop [seen: every jump to a site on Nyx I, the planet first],
        whether the stream names the stop or the target on the way is not known [verify]: the page shows it while it
        stands (`jump_word`), and it is the number's only when the drive ended there (`_on_quantum_arrived`)."""
        self._extra_lines = lines = []
        word = name if state in ("aligning", "traveling") and isinstance(name, str) and name else None
        if word is None:
            self._said = None
        elif self._said is None or self._said["name"] != word:
            self._said = {"name": word, "since": t}
        q = self.quantum
        if q is None:
            return lines
        if word != q["_stale"]:
            q["_stale"] = None
        q["_said"] = word if q["_stale"] is None and q["closed"] is None and q["arrived"] is None else None
        if q["_said"] is None:
            return lines
        last = q["_last"]
        if eta is None and last and last["name"] == word:
            eta = last["eta"]
        q["_last"] = {"name": word, "t": t, "eta": eta}
        if not q["_stops"] and KEPT_NUMBER_RE.fullmatch(q["_id"]) and t - max(self._said["since"], q["selected"]) >= SAID_S:
            self._tell(_At(t), q["_id"], name=word)
        return lines

    def jump_word(self, q, short=False):
        """A quantum target in words: `place_word`'s, and while that knows no name the one the stream gives now, or for a
        target on the ground "a site on Nyx I": 20 of the 20 named ones set in Nyx were [seen, 5.0's logs to Dec 23]. The
        planet's own name, which the stream gives on the way there, says less."""
        w = self.place_word(q["target"], short=short)
        if w != UNNAMED:
            return w
        body = self.names.ground_body(q["start"]) if q.get("_surface") else None
        said = q.get("_said")
        return said if said and said != body else GROUND_SITE % body if body else w

    def _on_planet_seen(self, ev):
        self._learn_entity(ev, ev.entity, ev.name)
        if self.names.known(ev.name) and self.planets.get(ev.entity) != ev.name:
            self.planets[ev.entity] = ev.name
            while len(self.planets) > MAX_PLANETS:
                del self.planets[next(iter(self.planets))]

    def _on_entity_named(self, ev):
        self._learn_entity(ev, ev.entity, ev.name)

    def _on_site_loaded(self, ev):
        self._learn_entity(ev, ev.entity, ev.site)
        at = self.names.ground(ev.site)
        if at is None:
            return None
        self._sites.append((ev.t, at))
        s = self.surface
        if not self._on_ground():
            return None
        # Ground with no name of its own loads only a few kilometers away, a named site from far off [seen].
        if len(s["stack"]) > 1 and at[1] is not None and not self.names.known(ev.site):
            self._close_by[at[1]] = self._close_by.get(at[1], 0) + 1
        return self._ground_place(ev)

    def _on_town_zone(self, ev):
        self._learn_entity(ev, ev.entity, ev.town)
        at, s = self.names.ground(ev.town), self.surface
        if at is None or at[1] is None or s is None:
            return None
        self._sites.append((ev.t, at))
        if len(s["stack"]) > 1:
            self._close_by[at[1]] = self._close_by.get(at[1], 0) + 1
        return self._ground_place(ev) if self._on_ground() else None

    def _on_ground(self):
        """Is the user on the planet's ground by the log's numbers, and the location still the ground's own? What
        loads names the ground the user is on; it never moves them from a place another line gave."""
        s, loc = self.surface, self.location
        return bool(s and s["stack"] and loc and (
            loc["how"] == "surface" or loc["code"] == s["at"]
            or self.names.place(loc["code"]) == self.names.place(s["planet"])))

    def _ground_top(self, level, taken=()):
        """The code most of the newest loaded sites name (level 0 the region, 1 the town), or None when too few do,
        or too few more than name the next one. `taken`: codes another number already stands for."""
        n = {}
        for _t, at in self._sites:
            if at[level] is not None and at[level] not in taken:
                n[at[level]] = n.get(at[level], 0) + 1
        top = sorted(n.items(), key=lambda x: (-x[1], x[0]))[:2]
        if not top or top[0][1] < TOWN_LEAST or (len(top) > 1 and top[0][1] < TOWN_LEAD * top[1][1]):
            return None
        return top[0][0]

    def _name_ground(self):
        """Names the region and the town of `surface` (`_ground_ids`) from the evidence held now."""
        ids, stack = self._ground_ids, self.surface["stack"]
        close = sorted(self._close_by.items(), key=lambda x: (-x[1], x[0]))[:2]
        close = close[0][0] if close and (len(close) == 1 or close[0][1] > close[1][1]) else None
        for level, n in enumerate(stack[:2]):
            got = close if level == 1 and close else None     # what loads close by settles the town
            if got is None and n not in ids:
                got = self._ground_top(level, [c for k, c in ids.items() if k != n])
            if got is not None:
                if n not in ids and len(ids) >= MAX_GROUND_IDS:
                    ids.clear()
                ids[n] = got
        if len(stack) > 1 and stack[1] in ids:                # a town is in one region, and the file says which
            region = (self.names.ground(ids[stack[1]]) or (None,))[0]
            if region is not None:
                ids[stack[0]] = region

    def ground_now(self):
        """Where the user is on a planet's ground (T1074): {"planet", "region", "town": codes or None, "in_town": the
        log has them inside that town, "site": inside one of its sites (which one the log does not say), "at": the
        site's code where the quantum drive brought them to it, whose region and town these then are (T1080)}, or
        None away from such a planet. Outside a town, `town` is the one whose sites the game loads most."""
        s = self.surface
        if s is None:
            return None
        ids, stack, at = self._ground_ids, s["stack"], self._site_at()
        if at:
            region, town = self.names.ground(at)
            return {"planet": s["planet"], "region": region, "town": town, "in_town": town is not None,
                    "site": at != town, "at": at, "t": s["t"]}
        town = ids.get(stack[1]) if len(stack) > 1 else self._ground_top(1) if stack else None
        region = ids.get(stack[0]) if stack else None
        return {"planet": s["planet"], "region": region, "town": town, "in_town": len(stack) > 1 and town is not None,
                "site": len(stack) > 2, "at": None, "t": s["t"]}

    def _ground_place(self, ev):
        """The location after a step on the planet's ground, or after more of it has loaded: the town the user is
        in, else the region, else the planet, as far as each is known."""
        self._name_ground()
        g = self.ground_now()
        code = g["at"] or (g["town"] if g["in_town"] else None) or g["region"] or g["planet"]
        if self._arrive(ev, code, "surface", False) is None:
            return None
        region = self._place(g["region"]) if g["region"] else None
        if g["in_town"]:
            t = self.names.town(code)           # T1081: the name the star map shows, the town's own in brackets
            return MAJOR, "Near %s%s" % ("%s (%s)" % (t["map"], t["name"]) if t and t["map"] else self._place(code),
                                         ", %s" % region if region else "")
        return MAJOR, "In %s, %s" % (region, self._place(g["planet"])) if region \
            else "Over %s" % self._place(g["planet"])

    def _stay_seen(self, t, arrival=False):
        """`stay` after a location event at `t` (PLAN T277 §4.9): the unbroken time at one place key
        (`names.place` of the location's code). It starts at the first location event with that key
        (`t`); a walk between zones or a new code of the same place continues it (and may start one,
        after the menu). `docked_t` is the stay's arrival: the time of the first location event of
        the stay that `_arrive` found to be one (`arrival`, a landing made in play), and None while
        the stay has none, so a log-in at a station, a re-join after the menu and a respawn leave
        it None. The stay ends (None) when the location is left, the user leaves the world
        (`apply`) or at every respawn (`_respawn`, which starts a new one where it put the user, at
        the respawn's own time: round 5d, NP-R59); a new key starts a new one here. So leaving and
        docking again at the same code starts a new stay with a new `docked_t`."""
        loc = self.location
        if loc is None:
            return
        key = self.names.place(loc["code"])
        st = self.stay
        if st is None or st["place"] != key:
            st = self.stay = {"place": key, "t": t, "docked_t": None}
        if arrival and st["docked_t"] is None:
            st["docked_t"] = t

    def _on_location_inventory(self, ev):
        self.codes.add(ev.code)
        self._last_inv = ev.code                  # where a shared shop name is (shops.json lookup)
        if self._landing and self._landing != "0" and self._landing not in self._loc_ids:
            self._loc_ids[self._landing] = ev.code
        loc = self.location
        if loc and loc["code"] == ev.code and loc["docked"] and loc["left"] is None:
            return None                                # the storage screen opened, or a refresh
        return self._arrive(ev, ev.code, "inventory", True, self._landing)

    def _on_planet_cells(self, ev):
        b = self.body
        if b and int(b["t"]) == int(ev.t) and b["cells"] >= ev.cells:
            return None                            # same stats block: keep the body with most cells
        changed = not b or b["name"] != ev.body
        self.body = {"name": ev.body, "cells": ev.cells, "t": ev.t}
        self.codes.add(ev.body)
        if changed:
            return MINOR, "Near %s (physics stats)" % self._place(ev.body)
        return None

    def _on_terrain_loaded(self, ev):
        self.near = {"name": ev.body, "t": ev.t}

    def _drop_far_body(self, code):
        # T555: the planet or moon the user was last placed near (`body`, a physics stats block's;
        # `near`, a terrain line's) goes when a place in another star system is reached, as the
        # location table names both systems; an unknown system on either side drops nothing. The
        # stats blocks name no Nyx body and come every ten minutes, so a Stanton body read before a
        # jump otherwise stayed for the session [seen 2026-12-09: microTech, read at 2:50:46 PM, named
        # the band's place in Nyx after the 3:24 PM respawn and the Pisces' seat left at 3:19 PM].
        system = self.names.entry(code).get("system")
        if not system:
            return
        for attr in ("body", "near"):
            b = getattr(self, attr)
            if b is not None and self.names.entry(b["name"]).get("system") not in (None, system):
                setattr(self, attr, None)

    def _on_jurisdiction(self, ev):
        self.zone.update(jurisdiction=ev.name, t=ev.t)
        return MINOR, "Entered %s jurisdiction" % ev.name

    def _on_hostile_territory(self, ev):
        # Stage FW4: entering raises the alert; leaving raises nothing (the
        # entering alert runs out by itself) [game text, not seen in a log].
        if ev.entered:
            self._note(ev, "hostile_territory", "Entering Hostile Territory")
            return MAJOR, "Entering Hostile Territory"
        return MINOR, "Leaving Hostile Territory"

    def _on_cargo_deck(self, ev):
        # Stage FW4: the cargo deck's three notices that raise an alert [game text,
        # not seen in a log].
        spec = CARGO_NOTES.get(ev.what)
        if spec is None:                               # only from a hand-made event dict
            return None
        kind, text = spec
        self._note(ev, kind, text)
        return MAJOR, text

    def _on_armistice(self, ev):
        self.zone.update(armistice=ev.inside, t=ev.t)
        return MINOR, "Entering the armistice zone" if ev.inside else "Leaving the armistice zone"

    def _on_monitored(self, ev):
        self.zone.update(monitored=ev.inside, t=ev.t)
        return MINOR, "Entered monitored space" if ev.inside else "Left monitored space"

    def _on_monitored_down(self, ev):
        # "Monitored Space Down": the comm array that reports crimes here is offline [game text;
        # unverified in a log]. Not the same as leaving monitored space.
        self.zone.update(monitored_down=ev.down, t=ev.t)
        if ev.down:
            self._note(ev, "monitored_down", "Monitored space down")
            return MAJOR, "Monitored space down"
        return MINOR, "Monitored space restored"

    # ------------------------------------------------------------------ quantum travel

    # From CSR sc_livelog.py lines 219-232: a selected target starts a new travel and the route
    # line adds the fuel estimate. Changed: only a selection starts a travel, never a route line
    # (plotting a route logs route lines too: CSR's "a route for another code is a new target"
    # made 15 travels in 9 logs of 2026-11 that were never selected); the vehicle is kept, so an
    # arrival line for someone else's ship is not taken for the user's; and the route's
    # start is kept too.
    def _on_quantum_target(self, ev):
        q = self.quantum
        if q and q["_id"] == ev.code and q["vehicle_id"] != ev.vehicle_id and ev.t - q["selected"] < 1.0:
            # Two ships log the same selection at once: a ship and the carrier it sits in [seen:
            # an M80 and the Liberator carrying it, 2026-11-20 8:11:25 PM, the same millisecond].
            # One travel, which belongs to the ship the user boarded: the class that fits its name
            # best (an exact fit beats a shorter class the name merely contains).
            if self._fit(ev.vehicle_class) > self._fit(q["vehicle_class"]):
                old = q["vehicle_id"]
                q["vehicle_id"], q["vehicle_class"] = ev.vehicle_id, ev.vehicle_class
                v = self._vehicle(ev.vehicle_id, ev.vehicle_class)
                sh = self.ship
                if sh and sh["own"] and old is not None and sh["vehicle_id"] == old:
                    ov = self.vehicles.get(old)
                    if ov is not None and ov["name"] == sh["name"]:
                        ov["name"] = None               # it was given the wrong ship's name
                    sh["vehicle_id"], sh["class"] = ev.vehicle_id, ev.vehicle_class
                    if v is not None and not v["name"]:
                        v["name"] = sh["name"]
                else:
                    self._ship_seen(ev, ev.vehicle_id, ev.vehicle_class)
            return None
        v = self._vehicle(ev.vehicle_id, ev.vehicle_class)
        if v is not None and v["status"] == "seen":
            v["status"] = "flown"
        sh = self.ship
        if not (sh and sh["own"] and sh["aboard"] and sh["name"] and not self._flies(ev.vehicle_class)):
            self._ship_seen(ev, ev.vehicle_id, ev.vehicle_class)   # else: perhaps a carrier's line
        return self._new_jump(ev, ev.code, ev.vehicle_id, ev.vehicle_class)

    def _flies(self, cls):
        """Does this vehicle class fit the ship the user boarded (by its channel name)?"""
        return self._fit(cls) > 0

    def _fit(self, cls):
        """How well a class fits the boarded ship's name: 2 exactly, 1 roughly, 0 not."""
        sh = self.ship
        if not (sh and sh["own"] and sh["aboard"] and cls):
            return 0
        return self.ref.ship_fit(sh["name"], cls)

    def _new_jump(self, ev, code, vid, cls):
        q = self.quantum
        if q and q["closed"] is None and q["arrived"] is None:
            q["closed"], q["closed_by"] = ev.t, "new target"
        number, loc = code, self.location
        code = self._numbered(code)[0] or code                # T1080, T1109: 5.0 gives most places as a number
        self.codes.add(code)
        q = {"target": code, "_id": number, "vehicle_id": vid, "vehicle_class": cls, "selected": ev.t,
             "offset": ev.offset, "start": None, "fuel": None, "obstructed": None,
             "arrived": None, "closed": None, "closed_by": None,
             # T1109: where the user was (`_loc`, and its place key while there), the stops on the way, whether a place
             # was passed and whether the number is settled; the stream's name now, its last one, and the last target's.
             "_surface": False, "_loc": loc, "_from": self.names.place(loc["code"]) if loc and loc["left"] is None else None, "_stops": 0,
             "_passed": False, "_done": not KEPT_NUMBER_RE.fullmatch(number), "_said": None, "_last": None,
             "_stale": self._said["name"] if self._said else None}
        self.quantum = q
        self.jumps.append(q)
        self._cap(self.jumps)
        return MAJOR, self._jump_text(q)

    def _jump_text(self, q):
        text = "Quantum target: %s" % self._place(q["target"])
        if q["start"]:
            text += ", from %s" % q["start"]
        if q["fuel"] is not None:
            text += ", fuel estimate %s" % money(q["fuel"])
        return text

    def _update_jump_line(self, q=None):
        """The jump's feed line (the newest jump's), changed in place and handed out again with the same id."""
        q = q or self.quantum
        line = q.get("_line")
        if line is not None:
            text = self._jump_text(q)
            if text != line["text"]:
                line["text"] = text
                line["rev"] += 1
                self._extra_lines.append(line)

    def _route_for_jump(self, ev):
        q = self.quantum
        return q if (q and q["_id"] == ev.code and q["arrived"] is None and
                     (q["vehicle_id"] is None or ev.vehicle_id == q["vehicle_id"])) else None

    def _on_route_start(self, ev):
        q = self._route_for_jump(ev)
        if q:
            q["start"] = ev.start
            self._update_jump_line()

    def _on_route_fuel(self, ev):
        q = self._route_for_jump(ev)                # a route plotted for anything else is ignored
        if q:
            q["fuel"] = ev.fuel
            self._update_jump_line()
        return None

    def _on_route_stops(self, ev):
        """T1109: the route goes by a stop first: a planet, for a place on its ground, or a point around one."""
        q = self.quantum
        if ev.code is not None:
            q = self._route_for_jump(ev)
            if q:
                q["_stops"], q["_surface"] = max(q["_stops"], ev.stops), True
        elif q and q["arrived"] is None and ev.vehicle_id == q["vehicle_id"]:
            q["_stops"] += ev.stops

    def _on_quantum_obstructed(self, ev):
        if self.quantum and self.quantum["closed"] is None:
            self.quantum["obstructed"] = ev.t
        self._note(ev, "quantum_obstructed", "Quantum destination obstructed")
        return MAJOR, "Quantum destination obstructed"

    def _on_quantum_arrived(self, ev):
        q = self.quantum
        if q is None or q["arrived"] is not None or ev.vehicle_id is None:
            return None                            # no travel to close
        mine = ev.vehicle_id == q["vehicle_id"] or (q["vehicle_id"] is None and ev.vehicle_id in self.vehicles)
        if not mine:
            return None                            # another ship's arrival [seen: 5 of 83 lines]
        q["arrived"] = ev.t
        if q["closed"] is None:
            q["closed"], q["closed_by"] = ev.t, "arrival"
        last = q["_last"]
        if q["_stops"] and last and ev.t - last["t"] <= END_S and last["eta"] is not None and last["eta"] <= END_ETA_S \
                and KEPT_NUMBER_RE.fullmatch(q["_id"]):
            self._tell(ev, q["_id"], name=last["name"])          # T1109: the drive ended where the stream said
        self._place_told(ev)
        q["_said"] = None
        loc = self.location
        if loc and (loc["docked"] or loc["code"] == q["target"]) and loc["left"] is None and loc["t"] >= q["selected"] \
                and self.names.place(loc["code"]) == self.names.place(q["target"]):
            # Its landing zone's line came first, in this travel [seen: two gateways, in the same second] (T1080).
            return MAJOR, "Arrived at %s" % self._place(loc["code"])
        out = self._arrive(ev, q["target"], "quantum", False)
        self._jumped_to_site(ev, q["target"])
        return out

    # ------------------------------------------------------------------ ships

    def _ship_seen(self, ev, vid, cls):
        """A line names the vehicle the user flies. The ship channel notice gives the ship's
        name but no id, so the boarded ship takes the first vehicle seen that fits its name. A
        record the user has left, or whose name does not fit the class, is never filled in
        [seen 2026-11-20: a left 'RSI Ursa Medivac' record took the Liberator's class]."""
        if not vid:
            return
        v = self.vehicles.get(vid)
        sh = self.ship
        if sh and sh["vehicle_id"] == vid:
            if cls and sh["own"] and sh["name"] and self._other_ships_name(sh["name"], cls):
                # The record was tied to this vehicle by a guess the class now shows wrong: the
                # line is the evidence, so the record becomes this vehicle's (see `_vehicle`); its
                # class is the vehicle's, set below.
                sh["name"] = (v or {}).get("name") or self._class_word(cls)
            if cls and not sh["class"]:
                sh["class"] = cls
            return
        if sh and sh["own"] and sh["aboard"] and sh["vehicle_id"] is None and (
                cls is None or self._name_fits(sh["name"], cls)):
            sh["vehicle_id"], sh["class"] = vid, cls or sh["class"]
            if v is not None and sh["name"] and not v["name"]:
                v["name"] = sh["name"]
            return
        old = self.vehicles.get(sh["vehicle_id"]) if sh else None
        if sh and sh["own"] and sh["aboard"] and cls and v is not None and v["retrieved"] is not None \
                and v["name"] in (None, sh["name"]) and old is not None and old["name"] == sh["name"] \
                and old["class"] in (None, cls) and self._name_fits(sh["name"], cls):
            # A ship the user retrieved, of the model they boarded by its channel's name, while
            # the record is tied to another vehicle of that name and model: the same ship under a
            # new id, claimed after a loss the log did not record (`_on_channel_joined` ties the
            # boarding to the old id by its name). The record and its name move to the new id
            # [my reasoning; not seen in the 33 logs of 2026-11-27 to 12-01] (review T155,
            # finding 2: the record was named by its class, and the new vehicle by nothing).
            sh["vehicle_id"], sh["class"] = vid, cls
            v["name"] = sh["name"]
            return
        # Another vehicle: the channel notice is often missing [ref], so the line is the evidence.
        # Named, with no channel, by the game's name of its class (plan T442 R7), so the channel's
        # own notices match it (`_on_channel_left`).
        self.ship = {"name": (v or {}).get("name") or self._class_word(cls), "vehicle_id": vid,
                     "class": cls, "aboard": True, "seated": None, "t": ev.t, "own": True}

    def _on_ship_retrieved(self, ev):
        v = self._vehicle(ev.vehicle_id)
        v.update(retrieved=ev.t, hangar=ev.hangar, status="retrieved", t=ev.t)
        what = self._ship_word(ev.vehicle_id) if (v["name"] or v["class"]) else "Ship"
        return MAJOR, "%s retrieved%s" % (what, " (%s)" % ev.hangar if ev.hangar else "")

    def _on_channel_joined(self, ev):
        if not self._mine(ev.owner):
            self.ship = {"name": ev.name, "vehicle_id": None, "class": None, "aboard": True,
                         "seated": None, "t": ev.t, "own": False}
            return MINOR, ("Aboard another player's %s" if self.me["handle"] is not None else
                           "Aboard a ship (whose is not known): %s") % ev.name
        self.ship = {"name": ev.name, "vehicle_id": None, "class": None, "aboard": True,
                     "seated": None, "t": ev.t, "own": True}
        # A ship already known by this name, and neither stowed nor destroyed since, is the one
        # boarded: the user's ships sit inside one another, so the last retrieval can be another
        # ship [seen: 4 logs of 2026-11-29 to 12-01, the Pisces boarded to fly it into the
        # Liberator retrieved a minute before, which then took the Pisces's name]. A ship lost
        # with no line in the log and claimed again, under a new id, is boarded by its old id here
        # until a line with its class comes; `_ship_seen` then moves the record and its name to
        # the new id [my reasoning; not seen]. A name no line has borne out (no class yet) counts
        # only while the retrieval rule below would still give it: it may be that rule's wrong
        # guess, a carrier named for the ship it carries (review T159, N1).
        known = [(vid, v) for vid, v in self.vehicles.items()
                 if v["name"] == ev.name and v["status"] not in ("stowed", "destroyed")
                 and (v["class"] is not None
                      or (v["retrieved"] is not None and ev.t - v["retrieved"] < 600))]
        if known:
            vid, v = known[-1]
            self.ship["vehicle_id"], self.ship["class"] = vid, v["class"]
            return MAJOR, "Boarded the %s" % ev.name
        # The ship just retrieved is the one boarded, if it has no name yet (my reasoning: a
        # retrieval is followed by boarding that ship; 10 minutes covers a hangar queue).
        recent = max(((vid, v) for vid, v in self.vehicles.items() if v["retrieved"] is not None),
                     key=lambda kv: kv[1]["retrieved"], default=None)
        if recent and ev.t - recent[1]["retrieved"] < 600 and recent[1]["name"] in (None, ev.name) \
                and (recent[1]["class"] is None or self._name_fits(ev.name, recent[1]["class"])):
            vid, v = recent
            v["name"] = ev.name
            self.ship["vehicle_id"], self.ship["class"] = vid, v["class"]
        return MAJOR, "Boarded the %s" % ev.name

    def _on_channel_left(self, ev):
        self._mine(ev.owner)                       # remembers another player's name, if it is one
        sh = self.ship
        # The notice is the record's when the names are equal, or the same by `names.norm` (and not
        # empty): a record named from the table (R7) may be spelled otherwise than the channel, as 3
        # table names hold two spaces and 22 a straight apostrophe the game may print as U+2019
        # (plan T442 R9). A notice for another ship ("Drake Golem" for a "Drake Golem OX") is not.
        if sh and (sh["name"] == ev.name or (norm(ev.name) and norm(sh["name"]) == norm(ev.name))):
            sh["aboard"] = False
            return MINOR, "Left the %s" % ev.name
        return None

    def _on_seat_left(self, ev):
        self._vehicle(ev.vehicle_id, ev.vehicle_class)
        self._ship_seen(ev, ev.vehicle_id, ev.vehicle_class)
        if self.ship and self.ship["vehicle_id"] == ev.vehicle_id:
            self.ship["seated"] = False
        q = self.quantum
        if q and q["closed"] is None:
            q["closed"], q["closed_by"] = ev.t, "left seat"
        if self.ship and self.ship["vehicle_id"] == ev.vehicle_id and self.ship["own"]:
            # Where the ship was left, for the on-foot view: the place the user is at, else the
            # planet or moon in range (the log has nothing closer).
            loc = self.location
            self.ship_left = {"name": self._ship_word(ev.vehicle_id, ev.vehicle_class),
                              "vehicle_id": ev.vehicle_id, "class": ev.vehicle_class, "t": ev.t,
                              "code": loc["code"] if loc and loc["left"] is None else None,
                              "body": (self.body or self.near or {}).get("name")}
        return MAJOR, "Left the pilot seat of the %s" % self._ship_word(ev.vehicle_id, ev.vehicle_class)

    def _on_stowed(self, ev):
        v = self.vehicles.get(ev.vehicle_id)
        if v is None:
            return None                            # every hangar around logs its stows [seen]
        v["status"], v["t"] = "stowed", ev.t
        return MINOR, "Your %s was stowed" % self._ship_word(ev.vehicle_id)

    def _on_vehicle_destroyed(self, ev):
        self._mine(ev.killer)                      # remembers another player's name, if it is one
        pid = self.me["player_id"]
        own = ev.vehicle_id in self.vehicles or (pid is not None and ev.owner_id == pid)
        if not own:
            if self._count_kill(ev, pid):
                what = "destroyed" if ev.level_to >= DESTROYED else "crippled"
                ship = self._class_word(ev.vehicle_class)
                return MAJOR, "You %s %s %s" % (what, "an" if ship[:1] in "AEIOUaeiou" else "a", ship)
            if ev.reason == "GameRules":
                return MINOR, "Removed nearby: %s" % self._class_word(ev.vehicle_class)
            return MINOR, "Destroyed nearby: %s" % self._class_word(ev.vehicle_class)
        v = self._vehicle(ev.vehicle_id, ev.vehicle_class)
        v["status"], v["t"] = "destroyed", ev.t
        credited = self._credited_other(ev)
        self.ships_lost.append({"t": ev.t, "vehicle_id": ev.vehicle_id, "class": ev.vehicle_class,
                                "reason": ev.reason, "credited_other": credited})
        self._cap(self.ships_lost)
        if ev.level_to >= DESTROYED:
            # Plan T964 H-S3: a ship of the user's logged destroyed (not a crippling, which keeps the
            # ship and what it holds), whatever the reason; the hold ends the lots in it.
            self.lost.append({"vehicle_id": ev.vehicle_id, "class": ev.vehicle_class, "t": ev.t})
            self._cap(self.lost, MAX_LOST)
        if ev.reason != "GameRules" and ev.level_to >= DESTROYED and self._tally_level(ev, "lost"):
            self.tally["lost"] += 1
        how = {"SelfDestruct": SELF_DESTRUCTED_OTHER if credited else "self-destructed", "Ejection": "abandoned (ejection)",
               "Collision": "destroyed in a collision"}.get(ev.reason, "destroyed (%s)" % ev.reason)
        return MAJOR, "Your %s was %s" % (self._ship_word(ev.vehicle_id, ev.vehicle_class), how)

    def _credited_other(self, ev):
        """Does the log name another player as the killer of the user's own self-destructed ship (T1083)? Only that is
        said, and never the name: the log does not show whether that player did it by hand. On 2026-12-19 a ship left in
        another player's hangar went 33 s after the user left its seat, with a player as the killer; an empty ship on
        2026-12-12 went after the same 33 s with the ship itself as the killer [seen]. The killer of the 19 the user's logs
        hold is the user (15), another player (1), the ship itself (2, its own id) or another entity (1, a name ending in
        its id) [seen, Dec 19]. Told by the ids first: False while the user's player id is not known."""
        kid, name, pid = ev.killer_id, norm_name(ev.killer), self.me["player_id"]
        return ev.reason == "SelfDestruct" and pid is not None and kid not in ("0", ev.vehicle_id, pid) and \
            not self._mine(ev.killer) and name.lower() not in NOT_A_NAME and not name.endswith("_" + str(kid))

    def _class_word(self, cls):
        """A ship's name made from its class: the reference's name for it (the fleet's, else the game's
        table's), else the class's words (`words.ship_class`). The one way the state names a ship no
        channel named (plan T442 R7)."""
        s = self.ref.ship(cls)
        return (s or {}).get("name") or ship_class(cls)

    def _tally_level(self, ev, side):
        """Count a vehicle once, at the highest level it reaches (one line per
        damage-state change, 0 -> 1 crippled and 1 -> 2 destroyed). True when this line raises it."""
        seen = self._tally.get(ev.vehicle_id)
        if seen is not None and seen["level"] >= ev.level_to:
            return False
        if seen is None:
            self._tally[ev.vehicle_id] = seen = {"level": 0, "side": side, "class": ev.vehicle_class, "t": ev.t}
            if len(self._tally) > TALLY_KEEP:
                del self._tally[next(iter(self._tally))]
        was = seen["level"]
        seen.update(level=ev.level_to, t=ev.t)
        if side == "kill" and was == CRIPPLED:
            self.tally["crippled"] -= 1            # it was counted crippled; now it is destroyed
        return True

    def tally_recent(self, n=3):
        """The last vehicles of the tally (stage CB1, ruling U83): copies of the `_tally` rows whose
        `level` is CRIPPLED or more, each {"t", "class", "level", "side"} ("kill" or "lost"), sorted by
        `t`, the newest first (between two of one `t`, the one first met later), at most `n`. A row
        holds a vehicle's highest level and the time of the line that raised it (`_tally_level`), so a
        vehicle crippled and then destroyed is one row. `n` is a whole number from 0 up; anything else
        answers []. Not in `to_dict()`: the state's serialized form does not change."""
        if type(n) is not int or n < 0:
            return []
        rows = [(r.get("t"), i, r) for i, r in enumerate(self._tally.values())
                if isinstance(r.get("level"), int) and r["level"] >= CRIPPLED]
        rows.sort(key=lambda x: (x[0] if isinstance(x[0], (int, float)) else float("-inf"), x[1]), reverse=True)
        return [{"t": r.get("t"), "class": r.get("class"), "level": r["level"], "side": r.get("side")}
                for _t, _i, r in rows[:n]]

    def _count_kill(self, ev, pid):
        """A ship the user destroyed or crippled: the killer's id is the user's player id, and
        the ship is not the user's (CSR's rule) [unverified: no kill by the user is in
        the project's record]. Never on a self-destruct, whose killer can be anyone [seen]; never
        a wreck the game removes by its own rules (reason GameRules, the salvage drones [seen]);
        only a ship or vehicle class, since sentries are logged the same way [ref]."""
        if pid is None or ev.killer_id != pid or ev.owner_id == pid:
            return False
        if ev.reason in ("SelfDestruct", "GameRules") or ev.level_to < CRIPPLED:
            return False
        if not self.ref.is_vehicle(ev.vehicle_class):
            return False
        if not self._tally_level(ev, "kill"):
            return False
        self.tally["destroyed" if ev.level_to >= DESTROYED else "crippled"] += 1
        return True

    def _on_fatal_collision(self, ev):
        # `PlayerPilot: 1` alone makes it the user's crash: all 4 lines of 2026-11 were the user's
        # own ship [seen]. Whether the game ever logs this line for someone else's ship with a
        # player at the controls is unverified.
        if ev.vehicle_id not in self.vehicles and not ev.player_pilot:
            return None
        self._open_incident(ev, "crash")
        return ALERT, "Crashed the %s" % self._ship_word(ev.vehicle_id, ev.vehicle_class)

    # ------------------------------------------------------------------ health

    def _open_incident(self, ev, cause):
        if self._incident is None:
            self._incident = {"t": ev.t, "cause": cause, "items_lost": 0, "_last_item": None}
        return self._incident

    def _on_thrown_out(self, ev):
        if not self._mine(ev.actor):
            return None
        self._open_incident(ev, "ship destroyed")
        return MINOR, "Thrown out of the destroyed %s" % self._class_word(ev.vehicle_class)

    def _on_incapacitated(self, ev):
        self._open_incident(ev, "downed")
        if self.health["status"] == "ok":
            self.health.update(status="downed", t=ev.t)
            self.tally["downed"] += 1
        return ALERT, "Downed (incapacitated)"

    def _on_emergency(self, ev):
        self._open_incident(ev, "downed")
        if self.health["status"] == "ok":
            self.health.update(status="downed", t=ev.t)
            self.tally["downed"] += 1
            return ALERT, "Downed: emergency services on the way"
        return None

    def _on_injury(self, ev):
        self.health["injuries"].append({"severity": ev.severity, "part": ev.part, "tier": ev.tier,
                                        "t": ev.t})
        self._cap(self.health["injuries"], 20)
        self._note(ev, "injury", "%s injury, %s, tier %d" % (ev.severity, ev.part, ev.tier))
        return ALERT if ev.severity in ("Severe", "Critical") else MAJOR, \
            "%s injury: %s, tier %d" % (ev.severity, ev.part.lower(), ev.tier)

    def _on_body_received(self, ev):
        # The body the game gave the user at a spawn (events.BodyReceived): its id is the one
        # the user's own item-recovery burst carries on its body line [seen 2026-12-02: 3 bursts
        # of 3 that were deaths]. Only the user's name counts; any other is kept private.
        if self._mine(ev.player):
            self._body_id = ev.item_id
            self.held = None                          # a new body holds nothing (T787)
        return None

    def _on_item_drawn(self, ev):
        # T787: an item went into the user's right hand (events.ItemDrawn); it replaces any other.
        if self._mine(ev.player):
            self.held = {"class": ev.item_class, "id": ev.item_id, "t": ev.t, "head": None}
        return None

    def _on_item_head(self, ev):
        # T787: a multi-tool's head, written in the draw's instant: only within HEAD_MS after the
        # draw of the item still held (whole milliseconds, as the events' times are).
        h = self.held
        if h is not None and self._mine(ev.player) and 0 <= round((ev.t - h["t"]) * 1000) <= HEAD_MS:
            h["head"] = ev.item_class
        return None

    def _on_item_stowed(self, ev):
        # T787: the held item's id on another port is its stow; any other id changes nothing.
        if self.held is not None and ev.item_id == self.held["id"] and self._mine(ev.player):
            self.held = None
        return None

    def _users_body(self, ev):
        """Is this body item of a recovery burst the user's own? (T194)

        By its id, when both ids are known: the body item of the user's burst has the id of the
        body the game last gave the user [seen 2026-12-02: 3 of 3 deaths, each with 31 of 31 item
        ids given to the user earlier in its log], and another character's body has another id
        [seen 2026-12-02 at 7:40 PM: a
        burst of 37 items with no id of the user's, while the user sat alive in a ship]. Without
        an id (no body line yet in this log, or a line with no number), only when another death
        marker has already opened an incident (thrown out, downed, emergency services, a crash):
        in every death seen, the burst came about 30 s after the user was thrown out of a
        destroyed ship [seen: 3 deaths in the logs and the 3 in the samples]. Never on the body
        line alone: a burst for someone else's body starts with a body too."""
        if ev.item_id and self._body_id:
            return ev.item_id == self._body_id
        return self._incident is not None

    def _on_item_lost(self, ev):
        # A death is the body item, not the burst: the user's own burst starts
        # with the body ('body_01_noMagicPocket') [seen: 3 deaths in the logs, markers.log,
        # courier.log], and a burst for a corpse nearby can start with gear [ref:
        # star-citizen-live, 4.7-4.8]. A body line starts a burst of its own (a gear burst from
        # another body just before must not swallow the user's death: stage 3 review), and the
        # burst counts only when that body is the user's (_users_body): a burst for another
        # character's body starts with a body too [seen 2026-12-02, T194]. Its other items are
        # counted with it.
        is_body = ev.item_class.lower().startswith("body_")
        b = self._burst
        if b is None or is_body or ev.t - b["t"] > BURST_GAP:
            self._burst = b = {"t": ev.t, "body": is_body and self._users_body(ev)}
        b["t"] = ev.t
        if not b["body"]:
            return None                            # not the user's body: someone else's
        inc = self._open_incident(ev, "died")
        last = inc["_last_item"]
        inc["items_lost"] += 1
        inc["_last_item"] = ev.t
        if self.health["status"] != "dead":
            self.health.update(status="dead", t=ev.t)
        if last is None:                           # the body line, one per death
            return ALERT, "Died (a respawn confirms it)"  # attached gear comes back at the respawn (the user, Dec 10)
        return None

    def _recovered(self, ev):
        """Up again with no respawn: the incident was not a death (see ACTIVE_KINDS)."""
        inc, self._incident = self._incident, None
        self.recoveries.append({"t": inc["t"], "up": ev.t, "cause": inc["cause"],
                                "items_lost": inc["items_lost"], "treated": inc.get("treated")})
        self._cap(self.recoveries)
        self.health = {"status": "ok", "t": ev.t, "injuries": self.health["injuries"]}
        self._extra_lines.append(self._line(ev, "recovered", MINOR, "Up again, no respawn (so not a death)"))

    def _close_incident(self, t):
        """Leaving the server or quitting with an incident still open. Treated in a medical bed
        counts as a recovery; otherwise the log cannot tell, so it is noted and closed, neither a
        death nor a recovery [seen once: downed, then a disconnect 31 s later, 2026-11-23]."""
        inc, self._incident = self._incident, None
        if inc is None:
            return
        if inc.get("treated"):
            self.recoveries.append({"t": inc["t"], "up": inc["treated"], "cause": inc["cause"],
                                    "items_lost": inc["items_lost"], "treated": inc["treated"]})
            self._cap(self.recoveries)
        else:
            self.notable.append({"t": t, "kind": "left_while_downed",
                                 "text": "Left the server while %s (no respawn logged)" % inc["cause"]})
            self._cap(self.notable)

    def _respawn(self, ev):
        inc = self._incident
        self._incident = None
        self._kiosk_reset()                        # plan T964 H-S1
        self.trespass = None                       # plan T1127
        death = {"t": inc["t"] if inc else ev.t, "respawn": ev.t,
                 "cause": inc["cause"] if inc else "unknown",
                 "items_lost": inc["items_lost"] if inc else 0}
        self.deaths.append(death)
        self._cap(self.deaths)
        self.health = {"status": "ok", "t": ev.t, "injuries": []}
        self._close_queue(ev.t, "respawned")
        self._close_jump(ev.t, "respawned")
        # The respawn place is logged a few milliseconds BEFORE `Spawned!` (Update Inventory
        # Location, then RequestLocationInventory) [seen in the samples and every respawn]. Keep a
        # place set after the incident began; forget one from before it (where the user died).
        loc = self.location
        since = inc["t"] if inc else ev.t - 5
        if loc is not None and loc["t"] < since:
            self.location = None
        # T555: the planet or moon read before it goes the same way: a respawn in a med bed logs no
        # place, and the body from before the death is not where the user woke [seen 2026-12-09, 3:24
        # PM: "Near microTech" in Nyx].
        for attr in ("body", "near"):
            b = getattr(self, attr)
            if b is not None and b["t"] < since:
                setattr(self, attr, None)
        # PLAN T277 §4.9 (round 4): every respawn ends the stay. The user was put somewhere, did
        # not land there: a new stay starts at the place kept, with no arrival, else none. Round 5d
        # (T321, NP-R59): it starts at this `Spawned!` line's time, not at the kept location's (a
        # line from before the respawn), so nothing logged before a respawn falls inside the stay
        # after it.
        loc = self.location
        self.stay = {"place": self.names.place(loc["code"]), "t": ev.t, "docked_t": None} \
            if loc is not None and loc["left"] is None else None
        # Round 5d (NP-R60): the respawn ends the landing's standing with the stay, whether a
        # location was kept or not: until a landing from zero or none in play (round 5e, NP-R61), a
        # location set anew (a walk between zones at the same landing id, after a respawn that
        # forgot the place, or a change straight to another landing id) is no arrival.
        self._landed_in_play = False
        return MAJOR, "Respawned"

    def _on_medical_bed(self, ev):
        # "The bed has restored your health". It repeats every 120 s once a bed has been used
        # [seen: 34 gaps of 120 s], so on its own it says little. After a downing it is the best
        # sign the user was treated [seen 2026-11: 7 downings were followed by one; 6 of them had
        # no respawn after it, and the user acted normally or quit; once a respawn still came 9 s
        # later]. My reading: the downing ends here; the incident stays open, so a respawn soon
        # after is still a death, and activity or a quit closes it as a recovery.
        self.health["injuries"] = []
        inc = self._incident
        if inc is not None and self.health["status"] == "downed":
            inc["treated"] = ev.t
            self.health.update(status="ok", t=ev.t)
            return MAJOR, "Treated in a medical bed"
        return None

    def _on_regen_set(self, ev):
        self._note(ev, "regen_set", "Regeneration point set")
        return MAJOR, "Regeneration point set here"

    # ------------------------------------------------------------------ contracts

    # From CSR sc_livelog.py lines 296-299 (`_contract_for`): an objective belongs to the
    # contract with its mission id, else to the newest active one. Changed: a mission id this log
    # has not announced gets a record of its own (contracts carry over between launches) rather
    # than being pinned on another contract.
    def _contract_for(self, mid):
        if mid:
            return self.contracts.get(mid) or self._contract(mid, None, None)
        return next((c for c in reversed(list(self.contracts.values())) if c["status"] == "active"), None)

    def _contract(self, mid, title, t):
        key = mid or ("title:" + title if title else None)
        if key is None:
            return None
        c = self.contracts.get(key)
        if c is None and title:
            c = next((x for x in reversed(list(self.contracts.values()))
                      if x["title"] == title and x["mission_id"] is None), None)
        if c is None:
            c = {"mission_id": mid, "title": title, "status": None, "accepted": None,
                 "ended": None, "end_reason": None, "giver": None, "internal": None,
                 "objectives": [], "objective": None, "t": t,
                 # stage 3: from reference/contracts.json (see _classify), and what the log adds
                 "kind": None, "view": None, "setting": None, "giver_name": None, "type_name": None,
                 "lookup": None, "unmapped": False, "touched": t, "reward": None,
                 # stage FW4: the pushes' distinct objective ids (never
                 # output) and their counts, and when the contract was last worked (`_worked`)
                 "worked_t": None, "pushes": {"in_progress": 0, "completed": 0},
                 "_push_ids": {"in_progress": set(), "completed": set()},
                 # T1119: where its markers stand on a planet, the newest last (never output, `marker_spot`), each with
                 # `open`, is its objective still to be done, and `done`, when that was completed (plan T1127)
                 "_spots": [],
                 # T1138, T1186: what a guild's job is to kill or destroy, was it made? (`killtargets.Targets` or `Generators`,
                 # never output), once its marker came
                 "_kill": None}
            self.contracts[key] = c
            self._trim_contracts(key)
            self._classify(c)
        return c

    def _trim_contracts(self, keep):
        """At the cap, drop an ended contract first, oldest first; then one not known to be
        active; then the oldest active one. Never `keep`, the one just created (the first form
        dropped it, since it is not active yet when it is made: stage 3 review)."""
        while len(self.contracts) > config.MAX_CONTRACTS:
            order = [k for k in self.contracts if k != keep]
            old = next((k for k in order if self.contracts[k]["status"] in ENDED), None) or \
                next((k for k in order if self.contracts[k]["status"] != "active"), None) or order[0]
            del self.contracts[old]

    def _classify(self, c):
        """Kind, view, setting (on foot or in a ship) and giver from reference/contracts.json, in
        the order its `_meta.lookup` gives: the marker's contract name, its generator, the title.
        Asked again whenever one of those three arrives; the answers are cached."""
        info = self.ref.contract(c["internal"], c["giver"], c["title"])
        c.update(kind=info["kind"], view=info["view"], setting=info["setting"],
                 giver_name=info["giver"] or _generator_words(c["giver"]), type_name=info["type_name"],
                 lookup=info["how"], unmapped=bool(info["unmapped"]))
        if c.get("_raw"):
            self._look_again(c)

    def _look_again(self, c):
        """A contract the log had not placed is placed now (its title or marker came): its
        objectives stored meanwhile are worded again from their text as read (`_raw`, kept on the
        contract, never output): a player contract's as such contracts' are (the name learned
        now), an NPC contract's as written (stage 3 review, round 5)."""
        player = law.player_contract(c)
        if player is None:
            return
        pairs = c.pop("_raw")
        objs = c["objectives"]
        for o, raw in pairs:
            if not any(x is o for x in objs):
                continue
            text = raw if player is False else self._objective_words(c, raw, player)
            if text != o["text"]:
                o["text"] = text
                o["stop"] = _stop(text, o["id"])
        if objs:
            live = [x for x in objs if x["state"] == "active"]
            c["objective"] = (live or objs)[-1]["text"]

    def _touch(self, c, t):
        if c is not None and (c["touched"] is None or t >= c["touched"]):
            c["touched"] = t

    # From CSR sc_livelog.py lines 405-425 (the contract notices). Changed: a contract announced
    # again (same mission id) is updated, not added a second time; a failed or withdrawn contract
    # (stage 3) has handlers of this project's own below.
    def _on_contract_accepted(self, ev):
        title = self._title_words(ev.title)
        c = self._contract(ev.mission_id, title, ev.t)
        again = c["accepted"] is not None
        if c["title"] != title:
            c["title"] = title
            self._classify(c)
        if c["status"] in (None, "active"):
            c["status"] = "active"
        if c["accepted"] is None:
            c["accepted"] = ev.t
        self._touch(c, ev.t)
        if again:
            return MINOR, "Contract still active: %s" % title
        return MAJOR, "Contract accepted: %s" % title

    def _on_contract_complete(self, ev):
        title = self._title_words(ev.title)
        c = self._contract(ev.mission_id, title, ev.t)
        if not c["title"]:
            c["title"] = title
            self._classify(c)
        if c["status"] != "complete":
            c["status"] = "complete"
            c["ended"] = c["ended"] or ev.t
        # A drop-off gets no "Objective Complete" of its own: the contract completing is the
        # delivery [seen: courier.log, all four completed couriers; ref for hauls].
        for o in c["objectives"]:
            if o["state"] == "active" and (o.get("stop") or {}).get("kind") == "dropoff":
                o["state"] = "complete"
        return MAJOR, "Contract complete: %s" % title

    def _contract_end_notice(self, ev, status):
        """"Contract Failed:" or "Contract Withdrawn:" [game text, unverified in a log]. Its
        `<EndMission>` line can come first or after; the contract is announced once."""
        title = self._title_words(ev.title)
        c = self._contract(ev.mission_id, title, ev.t)
        if not c["title"]:
            c["title"] = title
            self._classify(c)
        if c["status"] == status:
            return None                            # its <EndMission> line said so already
        if c["status"] in (None, "active"):
            c["status"] = status
            c["ended"] = c["ended"] or ev.t
        self._note(ev, "contract_" + status, "Contract %s: %s" % (status, title))
        return MAJOR, "Contract %s: %s" % (status, title)

    def _on_contract_failed(self, ev):
        return self._contract_end_notice(ev, "failed")

    def _on_contract_withdrawn(self, ev):
        return self._contract_end_notice(ev, "withdrawn")

    # From CSR sc_livelog.py lines 301-324 (`_objective`): an objective is found by its id, else
    # by its text, and the contract's current objective is the newest one still open. Changed:
    # the hauling "drops" CSR tracks are left out of this adaptation; stage 3 reads pickups,
    # drop-offs and the hauling manifest with this project's own `_stop()` below.
    def _objective(self, ev, state):
        c = self._contract_for(ev.mission_id)
        if not c:
            return None
        text = ev.text
        b, at = bare(text)                   # the prefix is tested on the bare view (T416)
        optional = b.upper().startswith("OPTIONAL:")
        if optional and at is None:
            text = text[len("OPTIONAL:"):].strip()
        elif optional:
            # The rest as written, never the bare view's (which would glue two words a gap
            # character kept apart): from the first character after the prefix that the bare view
            # keeps and that is no space, to the end of the text.
            k = len("OPTIONAL:")
            while k < len(b) and b[k] == " ":
                k += 1
            text = text[at[k]:] if k < len(b) else ""
        plain = text
        player = law.player_contract(c)
        text = self._objective_words(c, text, player)
        shown = ev.text if text == plain else ("OPTIONAL: " if optional else "") + text
        objs = c["objectives"]
        o = (next((o for o in objs if ev.objective_id and o["id"] == ev.objective_id), None)
             or next((o for o in objs if o["text"] == text), None))
        if o is not None and state == "active" and ev.objective_id and o["id"] != ev.objective_id and \
                (o["state"] != "active" or any(s["id"] == ev.objective_id for s in c["_spots"])):
            # T1138: the same words and another objective: a job's second computer, or a place named again after a respawn, whose
            # marker is new too. It was not done yet, and its pushes and its marker have its own id [seen: Dec 23, 2026]. When the
            # one before was done is kept for `guildjobs.job_sites` (never output).
            o.update(id=ev.objective_id, done=None,
                     _before=((o.get("_before") or []) + ([o["done"]] if o["done"] is not None else []))[-config.MAX_OBJECTIVES:])
        if o is None:
            o = {"id": ev.objective_id, "text": text, "optional": optional, "state": state, "t": ev.t,
                 "done": None, "stop": None}
            objs.append(o)
            del objs[:-config.MAX_OBJECTIVES]
        if o["text"] != text or o.get("stop") is None:
            o["stop"] = _stop(text, ev.objective_id or o["id"])
        o.update(text=text, state=state)
        self._spot_state(c, ev.objective_id, state, ev.t)
        if c["_kill"] is not None:
            c["_kill"].told(state, ev.text, ev.objective_id, ev.t)
        if player is None:
            # not placed yet: the text as read, for when its title or marker comes (_look_again)
            raw = [pair for pair in c.get("_raw") or () if pair[0] is not o and any(x is pair[0] for x in objs)]
            c["_raw"] = raw + [[o, plain]]
        if state != "active" and o.get("done") is None:
            o["done"] = ev.t
        if c["status"] is None and state == "active":
            c["status"] = "active"                 # a contract from an earlier launch, still running
        live = [x for x in objs if x["state"] == "active"]
        c["objective"] = (live or objs)[-1]["text"]
        self._touch(c, ev.t)
        self._worked(c, ev.t)
        return c, shown

    def _worked(self, c, t):
        """Stage FW4: an objective notice on the contract, or a completed push,
        shows the user working it, unless it is less than ACCEPT_BURST_S of event time after the
        contract's accept (the accept's own first objectives). A contract with no accept time (one
        from an earlier launch) has no burst."""
        if c["accepted"] is not None and t - c["accepted"] < ACCEPT_BURST_S:
            return
        c["worked_t"] = t

    # Stage FW4 (ruling U8): the two push lines. A push never opens a contract.
    def _unknown_state(self, word):
        word = word[:MAX_STATE_WORD]
        if word in self.unknown_states:
            self.unknown_states[word] += 1
        elif len(self.unknown_states) < MAX_UNKNOWN_STATES:
            self.unknown_states[word] = 1

    def _on_objective_upserted(self, ev):
        c = self.contracts.get(ev.mission_id)
        if c is None:
            self.session["pushes_unheld"] += 1
            return None
        if ev.state == OBJECTIVE_IN_PROGRESS:
            which = "in_progress"
        elif ev.state == OBJECTIVE_COMPLETED:
            which = "completed"
        else:
            self._unknown_state(ev.state)              # nothing else happens
            return None
        if c["_kill"] is not None:
            c["_kill"].pushed(ev.objective_id, ev.flags, ev.created, which == "completed", ev.t)
        ids = c["_push_ids"][which]
        if ev.objective_id not in ids and len(ids) < MAX_PUSH_IDS:
            ids.add(ev.objective_id)
            c["pushes"][which] = len(ids)
        if which == "in_progress":
            return None                                # the contract is not touched
        self._spot_state(c, ev.objective_id, "complete", ev.t)
        o = next((o for o in c["objectives"] if o["id"] == ev.objective_id and o["state"] == "active"), None)
        if o is not None:
            # Its state, its done time and the touch. The contract's current `objective` is not
            # worked out again (ruling L5, review T338): as the "Contract Complete" notice does, so a
            # finished haul keeps its drop-off's words instead of the list's last open one. No feed
            # line: the notice, when it comes, has the words.
            o["state"] = "complete"
            if o.get("done") is None:
                o["done"] = ev.t
            self._touch(c, ev.t)
        self._worked(c, ev.t)
        return None

    def _on_mission_ended_push(self, ev):
        c = self.contracts.get(ev.mission_id)
        if c is None:
            self.session["pushes_unheld"] += 1
            return None
        if ev.state != MISSION_COMPLETED:
            self._unknown_state(ev.state)              # no contract ends on it
            return None
        already = c["status"] not in (None, "active") or c["ended"] is not None
        if c["status"] in (None, "active"):            # the status only when it has none yet
            c["status"] = "complete"
        if c["ended"] is None:                         # the end time only when unset
            c["ended"] = ev.t
        if already:
            return None                                # an end line ended it already: said there
        c["_ended_by"] = "push"                        # a later <EndMission> says nothing again
        # The feed line follows _on_mission_ended's rule for a completion.
        if c["accepted"] is not None and c["title"]:
            return None
        return MAJOR, "Contract ended: %s" % (c["title"] or c["internal"] or "a contract from an earlier launch")

    def _on_mission_left(self, ev):
        """The user is out of a mission: dropped, or left behind with the server, where no <EndMission> line comes (Dec 31,
        2026: a job left at 6:37 PM was shown as held until the quit at 7:24). A job that comes back is accepted anew, with
        an id of its own [seen]. Another player's leaving, or a player id not read, ends nothing."""
        c = self.contracts.get(ev.mission_id)
        if c is None or ev.player_id != self.me["player_id"] or c["status"] not in (None, "active") or c["ended"] is not None:
            return None
        c["status"], c["ended"], c["_ended_by"] = "abandoned", ev.t, "left"      # a later <EndMission> says nothing again
        return MAJOR, "Contract abandoned: %s" % (c["title"] or c["internal"] or "a contract from an earlier launch")

    def _objective_words(self, c, text, player):
        """An objective as the state keeps it. In a contract that names a player in its objectives
        (`player`, law.player_contract: "beacon" or "bounty"), one of a known shape is worded
        without the name, which is learned (a beacon's words for a beacon, "the target" for a
        bounty), and one of any other shape is not shown (counted in `withheld`) unless it is one
        of the game's nameless objectives. In a contract not placed (None), a known shape whose
        slot could be a handle is worded "the target" and nothing is learned (round 5: one-word
        NPC names were learned as players); the contract's placement looks at it again. In a
        contract known to be of another kind (False), nothing changes (round 4: "Rescue <player>"
        reached the page).

        The shapes and `law.NAMELESS_OBJECTIVES` are tested on the bare view of `text` (words.bare,
        T416), then on `text` as written when the bare view is no shape and the text holds a gap
        character; the slot learned is the matching reading's, without gap characters (law.token).
        Every return that is no wording returns `text` as written, never its bare view, so the
        scrubber still sees its gap characters (T391)."""
        if player is False:
            return text
        b = bare(text)[0]
        shape = law.player_objective(b)
        if shape is None and b is not text:
            shape = law.player_objective(text)
        if shape is not None:
            words, slot, who, neutral = shape
            if player:
                if who:
                    self._learn(slot)
                return words if player == "beacon" else neutral
            if not who or law.learnable(slot, self.ref.game_words(self.names)):
                return neutral
            return text
        if player and text not in law.NAMELESS_OBJECTIVES and b not in law.NAMELESS_OBJECTIVES:
            self.session["withheld"] += 1
            return law.WITHHELD_OBJECTIVE
        return text

    def _title_words(self, title):
        """A contract title as the state keeps it: a player bounty's title worded without the
        player, whose name is learned when it is one word (law.PLAYER_TITLES). The title's bare view
        (words.bare, T416) is tested first, then the title as written when the bare view is no
        player title; a title that is none is returned as written, gap characters included."""
        if not title:
            return title
        b = bare(title)[0]
        found = law.player_title(b)
        if found is None and b is not title:
            found = law.player_title(title)
        if found is None:
            return title
        words, slot = found
        self._learn(slot)                         # learnable() takes one word only
        return words

    def _on_objective_new(self, ev):
        c = self._objective(ev, "active")
        return (MINOR, "New objective: %s" % c[1]) if c else None

    def _on_objective_complete(self, ev):
        c = self._objective(ev, "complete")
        return (MINOR, "Objective complete: %s" % c[1]) if c else None

    def _on_objective_failed(self, ev):
        # Not the contract's end: a patrol's optional objective can fail and the contract still
        # complete [ref: QuantumWake].
        c = self._objective(ev, "failed")
        return (MAJOR, "Objective failed: %s" % c[1]) if c else None

    def _on_objective_withdrawn(self, ev):
        c = self._objective(ev, "withdrawn")
        return (MINOR, "Objective withdrawn: %s" % c[1]) if c else None

    # From CSR sc_livelog.py lines 241-247 (<EndMission>): the authoritative end of a contract;
    # an abandon raises no HUD notice. Changed: a mission this log never announced gets a record
    # of its own, since contracts carry over between launches; a failure or withdrawal already
    # announced by its notice is not announced again.
    def _on_mission_ended(self, ev):
        c = self.contracts.get(ev.mission_id) or self._contract(ev.mission_id, None, ev.t)
        kind = ev.completion.strip().lower()
        status = END_STATUS.get(kind, kind or "ended")
        if (status, c.get("_ended_by")) in (("complete", "push"), ("abandoned", "left")):
            # Stage FW4: its MissionEnded push (or its player-left line) ended it first (status, time and any feed line);
            # this line keeps its reason and announces nothing again.
            c["end_reason"] = ev.reason
            return None
        told = c["status"] == status
        if c["status"] in (None, "active"):
            c["status"] = status
        c["ended"] = c["ended"] or ev.t
        c["end_reason"] = ev.reason
        title = c["title"] or c["internal"] or "a contract from an earlier launch"
        if status == "complete":
            return None if c["accepted"] is not None and c["title"] else (MAJOR, "Contract ended: %s" % title)
        if told and status in ("failed", "withdrawn"):
            return None                            # its notice said so already
        if status in ("failed", "withdrawn") and c["status"] == status:
            self._note(ev, "contract_" + status, "Contract %s: %s" % (status, title))
        return MAJOR, "Contract %s: %s" % (status, title)

    def _on_mission_marker(self, ev):
        c = self._contract(ev.mission_id, None, ev.t)
        if (c["giver"], c["internal"]) != (ev.giver, ev.contract):
            c["giver"], c["internal"] = ev.giver, ev.contract
            self._classify(c)
            since = self.session["in_game_since"]
            kept = since is None or ev.t - since < killtargets.KEPT_S
            c["_kill"] = killtargets.of(ev.contract, kept) or killtargets.generators_of(ev.contract, kept)
        self._touch(c, ev.t)
        # T1119: the marker's place, kept when the log has named its zone's number as a planet's (at sign-in, minutes
        # before the first one [seen: 6 of 6 logs of build 13468618 with one on Nyx I]). Near a town the same place
        # comes again in the town's own frame, which says nothing here. How far it is from a center does not tell
        # planets apart: Hurston's markers stand 1,001 km out too.
        planet = self.planets.get(ev.zone) if ev.pos is not None else None
        if planet is not None:
            c["_spots"] = [s for s in c["_spots"] if s["id"] != ev.objective_id and
                           (s["planet"] != planet or math.dist(s["pos"], ev.pos) > SAME_SPOT_M)][1 - MAX_SPOTS:]
            c["_spots"].append({"id": ev.objective_id, "planet": planet, "pos": ev.pos, "open": True, "done": None})

    @staticmethod
    def _spot_state(c, objective_id, state, t):
        for s in c["_spots"]:
            if objective_id and s["id"] == objective_id and s["open"] is not (state == "active"):
                s.update(open=state == "active", done=t if state == "complete" else None)

    def marker_spot(self, c):
        """Where a contract's work is on a planet, by its markers: {"planet": the code, "pos": (x, y, z) in meters from its
        center, "open": is that marker's objective still to be done}, or None. The newest marker of an objective not done
        yet; with all of them done the newest, for "Go to ..." is done on arrival, and the work goes on there (T1119)."""
        spots = c["_spots"]
        return next((s for s in reversed(spots) if s["open"]), spots[-1] if spots else None)

    def _on_reward(self, ev):
        # "Awarded <n> aUEC": only legacy contracts log their pay [ref: QuantumWake].
        c = self.contracts.get(ev.mission_id) if ev.mission_id else None
        if c is None:                              # the contract that just completed, if any
            c = next((x for x in reversed(list(self.contracts.values()))
                      if x["status"] == "complete" and x["ended"] is not None and 0 <= ev.t - x["ended"] < 60), None)
        if c is not None:
            c["reward"] = ev.amount
        self.rewards.append({"t": ev.t, "amount": ev.amount, "mission_id": c["mission_id"] if c else None})
        self._cap(self.rewards)
        self._note(ev, "reward", "Awarded %s aUEC" % money(ev.amount))
        return MAJOR, "Awarded %s aUEC" % money(ev.amount)

    # ------------------------------------------------------------------ the law (stage 3)

    def _law(self, ev, kind, text, note=True, **extra):
        row = {"t": ev.t, "kind": kind, "text": text}
        row.update(extra)
        self.law.append(row)
        self._cap(self.law)
        if note:
            self._note(ev, kind, text)

    def _on_crimestat(self, ev):
        # "Decreased" has no text in global.ini [game] but a tool matches it [ref]: kept, not raised.
        text = "CrimeStat rating increased" if ev.up else "CrimeStat rating decreased"
        self._law(ev, "crimestat", text, note=ev.up, up=ev.up)
        return (ALERT if ev.up else MINOR), text

    def _learn(self, word, guess=False):
        """Learn a word from a notice as another player's name, only if it can be a handle and is
        no word of the game (law.learnable): the victim of a crime is as often a security force or
        a civilian ("Hurston Security" made the jurisdiction read "another player Dynamics":
        stage 3 review, round 2). A `guess` (a candidate of a shape the parser does not read) must
        also be no word of the game's notices (law.guessable: "Share is unavailable ..." taught
        "Share", round 4). The notice's own text never holds it."""
        if not word:
            return
        w = (law.guessable if guess else law.learnable)(word, self.ref.game_words(self.names))
        if w:
            self._other(w)

    def _on_crime(self, ev):
        # The victim can be anyone, so it is never worded; a victim of one word that can be a
        # handle is learned, so another text naming the same player hides it too.
        victim = (ev.victim or "").split()
        if len(victim) == 1:
            self._learn(victim[0])
        crime = law.crime_name(ev.crime) or "a crime"
        text = "Crime committed: %s%s" % (crime, " against someone" if victim else "")
        self._law(ev, "crime", text, crime=crime)
        return MAJOR, text

    def _on_crime_against_you(self, ev):
        # The charge notice's first slot is a player (law.py): worded as "another player" here,
        # and learned under the same rule.
        self._learn(ev.attacker)
        crime = law.crime_name(ev.crime) or "a crime"
        text = "Attacked: another player committed %s against you" % crime
        self._law(ev, "attacked", text, crime=crime)
        return ALERT, text

    def _on_fined(self, ev):
        text = "Fined %s UEC" % money(ev.amount)
        self._law(ev, "fined", text, amount=ev.amount)
        return MAJOR, text

    def _on_impounded(self, ev):
        text = "Vehicle impounded%s" % (": %s" % ev.vehicle if ev.vehicle else "")
        self._law(ev, "impounded", text, vehicle=ev.vehicle or None)
        return ALERT, text

    # ------------------------------------------------------------------ hangar, refinery, trade

    def _on_hangar_queue(self, ev):
        h = self.hangar
        q = h["queue"]
        if q is None:
            h["queue"] = q = {"joined": ev.t, "place": ev.place, "wait_s": ev.wait_s, "t": ev.t}
        else:
            q.update(place=ev.place, wait_s=ev.wait_s, t=ev.t)
        if ev.place is not None and ev.wait_s is not None:
            text = "Hangar queue: place %d, up to %s" % (ev.place, duration(ev.wait_s))
        else:
            text = "Joined the hangar queue"
        return MAJOR, text

    def _on_hangar_ready(self, ev):
        h = self.hangar
        q, h["queue"] = h["queue"], None
        h["ready"] = ev.t
        if q:
            h["waits"].append({"joined": q["joined"], "ready": ev.t, "wait_s": q["wait_s"],
                               "ended": None})
            self._cap(h["waits"], 20)
            return MAJOR, "Hangar ready after %s" % duration(ev.t - q["joined"])
        return MAJOR, "Hangar ready"

    def _close_queue(self, t, why):
        """A queue the user is no longer in: a respawn, the menu, leaving the server, a quit."""
        h = self.hangar
        q, h["queue"] = h["queue"], None
        if q:
            h["waits"].append({"joined": q["joined"], "ready": None, "wait_s": q["wait_s"], "ended": why})
            self._cap(h["waits"], 20)

    def _on_refinery_done(self, ev):
        self.refinery.append({"t": ev.t, "count": ev.count, "station": ev.station})
        self._cap(self.refinery)
        what = "Refinery order" if ev.count == 1 else "%d refinery orders" % ev.count
        self._note(ev, "refinery_done", "%s completed at %s" % (what, ev.station))
        return MAJOR, "%s completed at %s" % (what, ev.station)

    def _trade(self, ev, kind, shop, item, price, quantity=None, extra=None):
        # `at`: the last inventory location before the line, which says where a shop name shared
        # across a chain is (shops.json) [ref: CSR, QuantumWake].
        row = {"t": ev.t, "offset": ev.offset, "kind": kind, "shop": shop, "item": item,
               "price": price, "quantity": quantity, "result": None, "at": self._last_inv}
        if extra:
            row.update(extra)
        self.trade.append(row)
        self._cap(self.trade, config.MAX_TRADES)
        return row

    def shop_info(self, row):
        """A trade row's shop: kind, display name, and its place (shops.json's when the name is at
        one place only, else the place of the last inventory location before the line)."""
        s = self.ref.shop(row.get("shop")) or {}
        place = s.get("place")
        how = "table" if place else None
        if not place and row.get("at"):
            place, how = self.names.place(row["at"]), "last inventory location"
        return {"kind": s.get("kind"), "name": s.get("name") or row.get("shop"), "place": place,
                "place_name": self.names.place_name(place) if place else None, "place_from": how}

    def _where(self, shop):
        info = self.shop_info({"shop": shop, "at": self._last_inv})
        if info["place_name"]:
            return " at %s" % info["place_name"]
        return ""

    def _on_shop_buy(self, ev):
        self._trade(ev, "buy", ev.shop, ev.item, ev.price, ev.quantity)
        return MAJOR, "Bought %s%s for %s aUEC" % (
            ev.item, " x%d" % ev.quantity if ev.quantity and ev.quantity > 1 else "", money(ev.price))

    def _on_shop_sell(self, ev):
        self._trade(ev, "sell", ev.shop, ev.item, ev.price, ev.quantity)
        return MAJOR, "Sold %s%s for %s aUEC" % (
            ev.item, " x%d" % ev.quantity if ev.quantity and ev.quantity > 1 else "", money(ev.price))

    def _on_shop_result(self, ev):
        for row in reversed(self.trade[-10:]):
            if row["result"] is None and ev.t - row["t"] < 120 and \
                    (ev.shop is None or row["shop"] == ev.shop):
                row["result"] = ev.result
                if ev.result != "Success":
                    return MAJOR, "%s did not go through (%s)" % (
                        {"buy": "Purchase", "sell": "Sale"}.get(row["kind"], "Transaction"), ev.result)
                return None
        return None

    # Commodity quantities. The buy line says its unit, hundredths of an SCU:
    # `quantity[3200.000000 cSCU]` for 25,025 aUEC at `shopPricePerCentiSCU[7.82]`, which is
    # 32 SCU at 782 a SCU [seen: markers.log, the figures agree]. The sell line prints a bare
    # number, `quantity[9]`, read as SCU as other tools do [ref: SC-Game-log-Parser]; unverified:
    # the box data beside it fitted that reading in neither sale looked at, 2026-11-26 and
    # 2026-12-02, while the price of 2026-12-02 fits it: 9,493 a SCU against UEX's 10,000, its
    # row of 2026-11-27.
    def _on_commodity_sell(self, ev):
        name = self.ref.resource(ev.resource_id)
        amount, unit = _quantity(ev.quantity)
        scu_ = amount if unit in ("", "SCU") else (amount / 100.0 if unit == "cSCU" and amount is not None else None)
        self._trade(ev, "commodity_sell", ev.shop, ev.resource_id, ev.amount, ev.quantity,
                    {"box": ev.box, "commodity": name, "scu": scu_, "scu_verified": unit == "cSCU",
                     # plan T964 H-S2: the sale's own fields, and the kiosk's ship whatever `auto` is
                     "auto": ev.auto_loading, "mode": ev.mode, "boxes_scu": ev.boxes_scu,
                     "ship": self._kiosk_ship(ev.t)})
        what = "%s SCU of %s" % (scu(scu_), name or "a commodity") if scu_ is not None else (name or "a commodity")
        if scu_ is not None and unit != "cSCU":     # unverified: the number as logged, not called SCU (T183)
            what = "%s (%s%s as logged)" % (name or "a commodity", scu(amount), " " + unit if unit else "")
        return MAJOR, "Sold %s for %s aUEC%s" % (what, money(ev.amount), self._where(ev.shop))

    def _on_commodity_buy(self, ev):
        name = self.ref.resource(ev.resource_id)
        amount, unit = _quantity(ev.quantity)
        scu_ = (amount / 100.0 if unit == "cSCU" else amount if unit in ("", "SCU") else None) if amount is not None else None
        per = ev.price / scu_ if scu_ else None
        self._trade(ev, "commodity_buy", ev.shop, ev.resource_id, ev.price, ev.quantity,
                    {"commodity": name, "scu": scu_, "per_scu": per, "scu_verified": unit == "cSCU",
                     # plan T964 H-S2: a buy goes to the kiosk's ship only when it was auto-loaded
                     "auto": ev.auto_loading, "ship": self._kiosk_ship(ev.t) if ev.auto_loading is True else None})
        what = "%s SCU of %s" % (scu(scu_), name or "a commodity") if scu_ is not None else (name or "a commodity")
        return MAJOR, "Bought %s for %s aUEC%s" % (what, money(ev.price), self._where(ev.shop))

    # Plan T964 H-S1 (stage SW2a): the commodity kiosk's lines. None makes a feed line.
    def _kiosk_reset(self):
        self.kiosk = {"ship": None, "ship_t": None, "items": []}
        self.kiosk_t = None                        # plan T998 M-R3

    def _kiosk_ship(self, t):
        """The kiosk's ship for a trade at `t`: its id when its line was at most KIOSK_HOLD_S before
        `t` (event times, never the clock), else None."""
        k = self.kiosk
        if k["ship"] is None or k["ship_t"] is None or t - k["ship_t"] > KIOSK_HOLD_S:
            return None
        return k["ship"]

    def _on_kiosk_ship(self, ev):
        self.kiosk = {"ship": ev.vehicle_id, "ship_t": ev.t, "items": []}
        self.kiosk_t = ev.t                        # plan T998 M-R3

    def _on_kiosk_item(self, ev):
        self.kiosk_t = ev.t                        # plan T998 M-R3
        items = self.kiosk["items"]
        if len(items) < MAX_KIOSK_ITEMS:
            items.append(round(sum(b * n for b, n in ev.boxes), 3))

    def _on_kiosk_location(self, ev):
        """The list read since the ship line is that ship's newest list when the place is the
        kiosk's ship; another place (`LocationId[0]` [seen]) records none. The lines are used up in
        every case; the kiosk's ship stays."""
        self.kiosk_t = ev.t                        # plan T998 M-R3
        k = self.kiosk
        if k["ship"] is not None and ev.location_id == k["ship"]:
            self.kiosk_lists.pop(ev.location_id, None)
            self.kiosk_lists[ev.location_id] = {"t": ev.t, "stacks": sorted(k["items"])}
            while len(self.kiosk_lists) > MAX_KIOSK_LISTS:
                del self.kiosk_lists[next(iter(self.kiosk_lists))]
        k["items"] = []

    def _on_shop_offer(self, ev):
        """Plan T998 M-R3: a commodity kiosk's offer list (`LoadShopInventoryData`) sets `kiosk_t` and makes no
        feed line. It is the one kiosk line logged on every opening seen: 3 of 15 openings in the user's logs had no
        ship line (ruling d of the stage's brief, counts only)."""
        self.kiosk_t = ev.t

    def _on_refinery_sell(self, ev):
        # The line is made here, not returned, so that the kiosk's answer can change it in place
        # (`_on_refinery_result`); its id and place among the event's lines are as before.
        row = self._trade(ev, "refinery_sell", ev.shop, None, None)
        line = self._line(ev, "refinery_sell", MAJOR, "Sold ore to the refinery (what and for how much is not logged)")
        self._extra_lines.append(line)
        self._refinery_asks.append((row, line))
        del self._refinery_asks[:-REFINERY_ASKS]
        return None

    def _on_refinery_result(self, ev):
        """T215: the refinery kiosk's answer to a sale, which names no shop and no request. It is
        the answer to the newest request only, when that has no answer yet and is at most
        REFINERY_ANSWER_SECONDS old (seen: 0.46 s); otherwise, and for an answer of another kind
        than a sale (`type`), it is left alone. Never an older request: an answer logged twice
        would then turn a sale that went through into a refusal (review T224, finding 1), while
        newest-only can at worst miss a refusal, as before T215. A refusal is not a sale: the row
        keeps the result (as a shop's does), so it is not counted, and the request's line is
        changed in place, with the same id, rather than followed by a second line. A request that
        went through logged no answer at all [seen 2026-12-03]."""
        if ev.trade not in (None, "Selling") or not self._refinery_asks:
            return None
        row, line = self._refinery_asks[-1]
        if row["result"] is not None or ev.t - row["t"] >= REFINERY_ANSWER_SECONDS:
            return None
        row["result"] = ev.result
        if ev.result != "Success":
            line["text"] = "Ore not sold to the refinery: the sale did not go through (%s)" % ev.result
            line["rev"] += 1
            self._extra_lines.append(line)
        return None

    def _on_rental(self, ev):
        self._trade(ev, "rental", ev.shop, ev.item, ev.price)
        return MAJOR, "Rented %s for %s aUEC" % (ev.item, money(ev.price))

    def _on_storage_count(self, ev):
        # The count is what the freight elevator screen lists at that moment, which follows the
        # screen's filter: 156, 34, 42, 156 within 70 s with nothing moved [seen 2026-11-26
        # 5:45 PM log]. So it is not the stock; the largest count seen is the best hint.
        code = self._loc_ids.get(ev.location_id)
        prev = self._storage_seen.get(ev.location_id)
        self._storage_seen[ev.location_id] = ev.count
        top = max(ev.count, (self.storage or {}).get("max", 0)
                  if self.storage and self.storage["location_id"] == ev.location_id else 0)
        self.storage = {"location_id": ev.location_id, "code": code, "count": ev.count,
                        "max": top, "t": ev.t}
        if prev == ev.count:
            return None
        where = self._place(code) if code else "this location"
        return MINOR, "Storage screen at %s lists %d items" % (where, ev.count)

    def _on_fabricator_opened(self, ev):
        self.fabricator.append(ev.t)
        self._cap(self.fabricator)
        return MINOR, "Fabricator screen opened"

    def _on_blueprint(self, ev):
        self.blueprints.append({"t": ev.t, "name": ev.name})
        self._cap(self.blueprints)
        self._note(ev, "blueprint", "Blueprint received: %s" % ev.name)
        return MAJOR, "Blueprint received: %s" % ev.name

    def _on_gadget_placed(self, ev):
        gadget = ev.gadget.replace("Mining_Gadget_", "").replace("_", " ")
        if ev.rock:
            ore = ev.rock.rsplit("_", 1)[-1]
            return MINOR, "Placed a %s gadget on a %s rock" % (gadget, ore)
        return MINOR, "Placed a %s gadget loose (not on a rock)" % gadget

    def _on_screenshot(self, ev):
        self.screenshots.append({"t": ev.t, "name": ev.name})
        self._cap(self.screenshots)
        return MINOR, "Screenshot %s" % ev.name

    def _on_notice(self, ev):
        if ev.text in (PROPERTY_IN, PROPERTY_OUT):     # plan T1127; the feed has the notice as any other
            self.trespass = ev.t if ev.text == PROPERTY_IN else None
        withheld = bool(getattr(ev, "withheld", ""))
        for name in getattr(ev, "names", ()) or ():    # a notice worded without a name
            self._learn(name, guess=withheld)
        if ev.hint:
            if withheld:
                # A tip-shaped notice of a family: never shown, as every tip, and counted apart, so
                # `withheld` stays a count of feed lines (stage 3 review, round 4: the rescue
                # beacon's toast landed here uncounted).
                self.session["withheld_tips"] += 1
            return None
        if withheld:
            # A notice of a family that can name a player, in a shape the parser does not read:
            # shown as the family's neutral text, and counted so `status` can show that shapes
            # are being missed (stage 3 review, round 3).
            self.session["withheld"] += 1
        elif law.HANDLE_RE.match(one := bare(ev.text)[0]) and law.guessable(one, self.ref.game_words(self.names)):
            # A notice that is one word that can be a handle (hud_law_InfractionWarning is "%ls",
            # what fills it is not known): not shown, and counted (round 4). Nothing is learned.
            # The test reads the bare view (T416): "Bob<U+200B>_Pilot" is one word as "Bob_Pilot" is.
            self.session["withheld"] += 1
            return MINOR, law.ONE_WORD_WITHHELD
        return MINOR, ev.text

    # ------------------------------------------------------------------ output

    def unmapped(self):
        """Location codes seen that the names table does not know (for data/unmapped.json)."""
        return sorted(c for c in self.codes if not self.names.known(c) and not self.names.dynamic(c))

    def unmapped_contracts(self):
        """Contracts that reference/contracts.json could not place (its lookup's step 5: kind
        unknown, Mission view), for data/unmapped.json beside the location codes."""
        out, seen = [], set()
        for c in self.contracts.values():
            key = (c["internal"], c["giver"], c["title"])
            if c["unmapped"] and key not in seen:
                seen.add(key)
                out.append({"contract": c["internal"], "generator": c["giver"], "title": c["title"]})
        return out

    def ship_info(self, ship=None):
        """The reference facts for a ship record (the current one by default): display name, job,
        cargo grid in SCU, fleet or not. None when neither its class nor its name is known."""
        sh = ship if ship is not None else self.ship
        if not sh:
            return None
        return self.ref.ship(sh.get("class"), sh.get("name"))

    def current_contracts(self):
        """Active contracts, the most recently touched first (the log does not say which one the
        user is tracking)."""
        act = [c for c in self.contracts.values() if c["status"] == "active"]
        return sorted(act, key=lambda c: c["touched"] or c["t"] or 0, reverse=True)

    def _surface_out(self):
        g = self.ground_now()
        if g is None:
            return None
        return {"planet": self.names.place(g["planet"]), "region": self.names.place(g["region"]) if g["region"] else None,
                "town": self.names.place(g["town"]) if g["town"] else None, "in_town": g["in_town"], "site": g["site"],
                "at": self.names.place(g["at"]) if g["at"] else None, "t": iso(g["t"])}

    def to_dict(self, private=False):
        """The state as JSON-ready data. With private=False (what is shown or saved), other
        players' names are replaced in every text; private=True keeps them and adds `me` (the
        handle and player id), for memory only. Either way no text carries a control or bidi
        character."""
        n = self.names

        def place(code):
            if not code:
                return None
            e = n.entry(code)
            return {"code": code, "name": self.place_word(code), "short": self.place_word(code, short=True),
                    "kind": e.get("kind"), "body": e.get("body"), "place": n.place(code)}

        s = self.session
        loc = self.location
        q = self.quantum
        d = {
            "schema": 1,
            "session": {"id": s["id"], "start": iso(s["start"]), "local": s["local"],
                        "build": s["build"], "version": s["version"], "game": s["game"],
                        "world": s["world"], "ended": _times(s["ended"]),
                        "last_event": iso(s["last_t"]), "events": s["events"],
                        "spawns": s["spawns"], "in_game_s": round(s["in_game_s"], 1),
                        "in_game_since": iso(s["in_game_since"]), "unreadable": s["unreadable"],
                        "withheld": s["withheld"], "withheld_tips": s["withheld_tips"],
                        "pushes_unheld": s["pushes_unheld"]},
            # Stage FW4: push state words not known, and the open commodity buy.
            "unknown_states": dict(self.unknown_states),
            "bought": _times(self.bought),
            # The shard names (which servers the user was on) are in the private form only.
            "server": {"joined": iso(self.server["joined"]), "count": len(self.server["shards"])},
            "joysticks": [dict(j, number=j["index"] + 1) for j in self.joysticks],
            "preflight": dict(self.preflight),
            "profile": _times(self.profile),
            "stream": _times(self.stream),
            "location": dict(place(loc["code"]), how=loc["how"], t=iso(loc["t"]),
                             docked=loc["docked"], left=iso(loc["left"])) if loc else None,
            "places": [dict(place(p["code"]), t=iso(p["t"]), how=p["how"]) for p in self.places],
            "surface": self._surface_out(),
            "stay": {"place": self.stay["place"], "t": iso(self.stay["t"]),
                     "docked_t": iso(self.stay["docked_t"])} if self.stay else None,
            "mined_t": iso(self.mined_t),
            # T787: the item in the user's right hand, without its id (dashboard/STATE.md, "Additions").
            "held": {"class": self.held["class"], "t": iso(self.held["t"]), "head": self.held["head"]}
            if self.held else None,
            "body": dict(place(self.body["name"]), t=iso(self.body["t"])) if self.body else None,
            "zone": _times(self.zone),
            "ship": dict(_times(self.ship), info=self.ship_info()) if self.ship else None,
            "vehicles": {vid: dict(_times(v), last=_times(v.get("last"))) for vid, v in self.vehicles.items()},
            "quantum": _jump(q, place) if q else None,
            "jumps": [_jump(j, place) for j in self.jumps],
            "contracts": [_contract_out(c) for c in self.contracts.values()],
            "hangar": {"queue": _times(self.hangar["queue"]), "ready": iso(self.hangar["ready"]),
                       "waits": [_times(w) for w in self.hangar["waits"]]},
            "refinery": [_times(r) for r in self.refinery],
            "trade": [dict(_times(r), shop_info=self.shop_info(r)) for r in self.trade],
            # Stage 3: the session's tally, law, pay, where the ship was left, and the contracts
            # the reference table could not place.
            "tally": dict(self.tally),
            "law": [_times(x) for x in self.law],
            "rewards": [_times(x) for x in self.rewards],
            "ship_left": dict(_times(self.ship_left), where=self._place(self.ship_left["code"])
                              if self.ship_left["code"] else (self._place(self.ship_left["body"])
                                                              if self.ship_left["body"] else None))
            if self.ship_left else None,
            "unmapped_contracts": self.unmapped_contracts(),
            "blueprints": [_times(b) for b in self.blueprints],
            "health": {"status": self.health["status"], "t": iso(self.health["t"]),
                       "injuries": [_times(i) for i in self.health["injuries"]]},
            "deaths": [_times(x) for x in self.deaths],
            "recoveries": [_times(x) for x in self.recoveries],
            "ships_lost": [_times(x) for x in self.ships_lost],
            # Plan T964 H-S1 / H-S3 (stage SW2a)
            "kiosk": {"ship": self.kiosk["ship"], "ship_t": iso(self.kiosk["ship_t"]),
                      "items": list(self.kiosk["items"])},
            "kiosk_t": iso(self.kiosk_t),              # plan T998 M-R3
            "kiosk_lists": {vid: {"t": iso(x["t"]), "stacks": list(x["stacks"])}
                            for vid, x in self.kiosk_lists.items()},
            "lost": [_times(x) for x in self.lost],
            "screenshots": [_times(x) for x in self.screenshots],
            "storage": _times(self.storage),
            "left_server": [_times(x) for x in self.left_server],
            "notable": [_times(x) for x in self.notable],
            "feed": [dict(x, t=iso(x["t"])) for x in self.feed],
            "unmapped": self.unmapped(),
            # Stage 3: the plan data, timers, alerts and the view. Empty in stage 1.
            "plan": self.plan, "timers": list(self.timers), "alerts": list(self.alerts),
            "view": self.view,
        }
        if private:
            d["me"] = dict(self.me)
            d["server"].update(shard=self.server["shard"], shards=list(self.server["shards"]))
            return clean_all(d)
        return self.scrub(d)


# ---------------------------------------------------------------------- module helpers

TIME_KEYS = {"t", "joined", "ready", "retrieved", "selected", "arrived", "closed", "obstructed",
             "accepted", "ended", "respawn", "up", "treated", "touched", "done", "worked_t"}


class _At:
    """The time of something that is no event of the log's (T1109: the stream's word)."""
    __slots__ = ("t",)

    def __init__(self, t):
        self.t = t


def _times(d):
    if d is None:
        return None
    return {k: (iso(v) if k in TIME_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool) else v)
            for k, v in d.items() if not k.startswith("_")}


def _jump(q, place):
    out = _times(q)
    out["target"] = place(q["target"])
    return out


def _contract_out(c):
    out = _times(c)                                # leaves out "_raw", the objectives as read
    out["objectives"] = [_times(o) for o in c["objectives"]]
    return out


def _generator_words(g):
    """A generator name the table gives no giver for, in words ('Example_Generator' -> 'Example'; a guild
    hall's notice board, 'NoticeBoard_Nyx1' -> 'Notice board': its contracts name nobody, T1076)."""
    if not g:
        return None
    if g.startswith("NoticeBoard"):
        return "Notice board"
    words = re.sub(r"_?Generator$", "", g).replace("_", " ").strip()
    return words or None


def _quantity(text):
    """'3200.000000 cSCU' -> (3200.0, 'cSCU'); '9' -> (9.0, ''); junk -> (None, None)."""
    m = QUANTITY_RE.match(text or "")
    if not m:
        return None, None
    try:
        x = float(m.group(1))
    except ValueError:
        return None, None
    return (x, m.group(2)) if x == x and x < 1e9 else (None, None)


def _stop(text, objective_id):
    """A pickup or drop-off read from an objective's text and id, or None.

    - Courier [seen: courier.log]: "Collect Data Probe From HUR-L1 Green Glade Station" with id
      `pickup_<guid>_0`, "Deliver Data Probe To HUR-L3 Thundering Express Station" with
      `dropoff_<guid>_0`.
    - Hauling [game text, ref: CSR, QuantumWake, SC-Game-log-Parser; unverified]: "Deliver 0/177
      SCU of Potassium to Ruin Station above Pyro VI", or "Deliver 0/12 Cargo Boxes to <place>",
      with `dropoff_<guid>_<drop index>`.
    """
    kind, index = None, None
    m = OBJECTIVE_ID_RE.match(objective_id or "")
    if m:
        kind, index = m.group(1), int(m.group(2))
    h = HAUL_RE.match(text)
    if h:
        unit = "SCU" if h.group(3).upper() == "SCU" else "boxes"
        return {"kind": kind or "dropoff", "index": index, "item": h.group(4), "commodity": h.group(4),
                "place": h.group(5).strip(), "amount": int(h.group(1)), "total": int(h.group(2)),
                "unit": unit, "shape": "hauling", "verified": False}
    c = COLLECT_RE.match(text)
    if c and kind in (None, "pickup"):
        return {"kind": "pickup", "index": index, "item": c.group(1), "commodity": None,
                "place": c.group(2).strip(), "amount": None, "total": None, "unit": None,
                "shape": "courier", "verified": True}
    d = DELIVER_RE.match(text)
    if d and kind in (None, "dropoff"):
        return {"kind": "dropoff", "index": index, "item": d.group(1), "commodity": None,
                "place": d.group(2).strip(), "amount": None, "total": None, "unit": None,
                "shape": "courier", "verified": True}
    if kind:                                  # an id says pickup or drop-off, the text says no more
        return {"kind": kind, "index": index, "item": None, "commodity": None, "place": None,
                "amount": None, "total": None, "unit": None, "shape": "id only", "verified": False}
    return None


def _is_device(j, want):
    """A listed joystick is the device wanted when its name is the entry's (case-insensitive) or its
    GUID starts with the entry's prefix (an entry may have none: then the name alone)."""
    if (j.get("name") or "").strip().lower() == want["name"].lower():
        return True
    prefix = want.get("guid_prefix")
    return bool(prefix) and bool(j.get("guid")) and j["guid"].upper().startswith(prefix.upper())


def match_joysticks(joysticks, expected):
    """For each entry of `expected`, in order, the index of the listed joystick that is it, or None:
    each joystick stands for one entry at most (T207: two identical sticks need two lines). As many
    entries as can be are matched (augmenting paths), the entries tried in the list's order and the
    joysticks in their own (`joysticks` is sorted by index), each entry taking a free joystick
    before it moves another entry off one: so each entry gets the first joystick that is it whenever
    that leaves the rest matchable (two identical sticks keep the list's order), and the MOZA pair's
    match is the one before T207, word for word. Small by bound: at most config.JOYSTICKS_MAX entries."""
    joys = list(joysticks or [])
    wants = [[k for k, j in enumerate(joys) if _is_device(j, w)] for w in expected]
    owner = {}                                     # joystick position -> entry position

    def take(e, seen):
        for k in wants[e]:                         # a free joystick first, so nobody moves needlessly
            if k not in owner:
                seen.add(k)
                owner[k] = e
                return True
        for k in wants[e]:                         # else move the entry that holds one, if it can go
            if k in seen:
                continue
            seen.add(k)
            if take(owner[k], seen):
                owner[k] = e
                return True
        return False

    for e in range(len(wants)):
        take(e, set())
    got = {e: joys[k]["index"] for k, e in owner.items()}
    return [got.get(e) for e in range(len(wants))]


def expected_of(state):
    """The list a state checks (`State.expected_joysticks`), or the default for an object without one."""
    got = getattr(state, "expected_joysticks", None)
    return config.default_joysticks() if got is None else got


def _and(words):
    """'A', 'A and B', 'A, B and C'."""
    words = list(words)
    if len(words) <= 2:
        return " and ".join(words)
    return "%s and %s" % (", ".join(words[:-1]), words[-1])


def _all_of(words):
    """'A', 'A and B both', 'A, B and C all': the devices of a pass in another order."""
    words = list(words)
    return _and(words) + ("" if len(words) < 2 else " both" if len(words) == 2 else " all")


def disconnect_kind(cause, reason):
    """What a `<Channel Disconnected>` cause means [seen 2026-11]."""
    r = (reason or "").lower()
    if cause == 30016 and "exittomenu" in r:
        return "menu"
    if cause == 30016:
        return "left"                              # a quit when <SystemQuit> follows, else the menu
    if cause == 30028:
        return "kicked for inactivity"
    if cause == 30013:
        return "server crash"
    return "disconnected"


def build_state(events, names=None, joysticks=None):
    """The pure function: the state after these events, in order."""
    st = State(names, joysticks=joysticks)
    for ev in events:
        st.apply(ev)
    return st


def clock_facts(state, now):
    """What needs "now", which the state itself never reads. `now` is seconds since the epoch.

    Stage 3 builds its timers and alerts on this. The hangar queue counts as stuck once it has
    waited twice its estimate."""
    s = state.session
    in_game = s["in_game_s"]
    if s["game"] == "in_game" and s["in_game_since"] is not None:
        in_game += max(0.0, now - s["in_game_since"])
    q = state.hangar["queue"]
    waited = (now - q["joined"]) if q else None
    stuck = bool(q and q["wait_s"] and waited > 2 * q["wait_s"])
    return {"session_s": (now - s["start"]) if s["start"] is not None else None,
            "in_game_s": in_game,
            "hangar_waited_s": waited,
            "hangar_stuck": stuck}
