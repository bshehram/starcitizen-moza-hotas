"""Where a contract is taken, and what its guild asks and gives, in words (plan T1076; 5.0's contract boards).

Star Citizen 5.0 hands out contracts at boards in the guild halls of one planet; the mobiGlas lists only
a few of those. `briefs.json` carries it (T1071): a contract row's and a family's `board` and `guild`, and the
top-level `boards` (the halls) and `guilds` (names, ranks, what each rank starts at). Every word of it that the
page shows is made here, so that the contract table's row, a picked family's card, the desk panel's "Picked"
line and a held contract's block never differ in a word. Nothing here opens a file: the figures come through
`RefData` (`boards`, `guild`, `board_wheres`). A table without those parts (an older build's) words nothing.

The guild's ranks are the records' requirement only: nothing here knows the user's standing."""
from .catalog import cut
from .words import number

AT_MOBIGLAS, AT_GUILD, AT_NOTICE = "mobiGlas", "Guild board", "Notice board"
AT = (AT_MOBIGLAS, AT_GUILD, AT_NOTICE)          # the contract table's "Taken at" filter, in order
CHARS = 160                                      # a text of this module: catalogs.CARD_CHARS (a test)
WHERE = {"indoors": "indoors", "mixed": "partly indoors", "open": "in the open"}   # refdata.SITE_WORDS
SITE_PEOPLE = {"outlaws": "An outlaws' site", "not outlaws": "Not an outlaws' site", "neutral": "A neutral site"}


def _count(x):
    return x if isinstance(x, int) and not isinstance(x, bool) and x >= 0 else 0


def _texts(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _signed(x):
    return "{:+,.0f}".format(round(x))


def _span(v):
    """A span [low, high] of two numbers, or None."""
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return v[0], v[1]
    return None


def _board_word(kinds, guilds, ref):
    """'Mercenary Guild board', 'notice board', 'guild boards' (several guilds, or one the table does not
    name), 'guild and notice boards' for both kinds."""
    if "career" in kinds and "notice" in kinds:
        return "guild and notice boards"
    if "career" not in kinds:
        return "notice board"
    name = (ref.guild(guilds[0]) or {}).get("name") if len(guilds) == 1 else None
    return "%s board" % name if name else "guild boards"


def _job_text(reach, ref):
    """How far from the board the job lies: 'job: same town, same region, Nyx I', or None."""
    b = ref.boards() or {}
    words = {"town": "same town", "region": "same region", "planet": b.get("body") or "same planet",
             "system": b.get("system") or "same system"}
    near = [words[r] for r in reach if r in words]
    return "job: " + ", ".join(near) if near else None


def _where_text(counts, foot):
    """Whether the targets stand in the open, over the board's contracts (`counts`: how many carry each
    word, None for none): 'indoors', 'indoors on 3, partly indoors on 4', '... , ? on 2' where the record
    gives none for some. With none at all: 'indoors or open: ?' on foot, else None."""
    known = [(w, counts[w]) for w in WHERE if counts.get(w)]
    unknown = sum(n for w, n in counts.items() if w not in WHERE)
    if not known:
        return "indoors or open: ?" if foot and unknown else None
    if len(known) == 1 and not unknown:
        return WHERE[known[0][0]]
    return ", ".join("%s on %s" % (w, number(n)) for w, n in [(WHERE[w], n) for w, n in known] + ([("?", unknown)] if unknown else []))


def hall_text(ref):
    """'a guild hall on Nyx I (25 on the map, such as Rayari Embleton Hub)': where the boards stand, a hall named as the
    star map names it, which is its site and not its town (T1081; every hall has the same boards [game]); '(25 towns)'
    where the table names no site, 'a guild hall' with no more known."""
    b = ref.boards() or {}
    n, sites = _count(b.get("halls")), _texts(b.get("sites"))
    where = "%s on the map, such as %s" % (number(n), sites[0]) if sites and n > 1 else sites[0] if sites else \
        "%s town%s" % (number(n), "" if n == 1 else "s")
    return "a guild hall" + (" on %s" % b["body"] if b.get("body") else "") + (" (%s)" % where if n else "")


def at_words(fam, ref):
    """The "Taken at" filter's words that fit a family, in `AT`'s order; [] with a table that knows no
    board at all (then nothing is claimed of the mobiGlas either)."""
    if ref.boards() is None:
        return []
    b = fam.get("board") if isinstance(fam.get("board"), dict) else {}
    kinds = _texts(b.get("kinds"))
    fits = {AT_MOBIGLAS: not b or _count(b.get("of")) > _count(b.get("only_board")),
            AT_GUILD: "career" in kinds, AT_NOTICE: "notice" in kinds}
    return [w for w in AT if fits[w]]


def taken_cell(fam, ref, up_to=None):
    """Where a family's contracts are taken, None when none is handed out at a board (the mobiGlas):
    {"text": the short words ('Guild hall: Mercenary Guild board', 'Guild hall: notice board', 'Guild hall
    board, some in the mobiGlas'), "hall": the card's sentence ('Take it at a guild hall on Nyx I (25 on the
    map, such as Rayari Embleton Hub): Mercenary Guild board'; '18 of 65 at a guild hall on Nyx I (...):
    Mercenary Guild board; 47 in the mobiGlas'), "job": how far the job lies, "where": open or indoors}. `fam` is the whole family's
    row or `RefData.family_span(key, up_to)`, whose `board` is then of those contracts alone."""
    b = fam.get("board") if isinstance(fam, dict) and isinstance(fam.get("board"), dict) else None
    at, of = _count((b or {}).get("board")), _count((b or {}).get("of"))
    if not at:
        return None
    kinds, mobi = _texts(b.get("kinds")), max(0, of - _count(b.get("only_board")))
    word = _board_word(kinds, _texts(b.get("guilds")), ref)
    if not mobi:
        text = "Guild hall: " + word
    else:
        text = "Guild hall %s, %s in the mobiGlas" % ("notice board" if "career" not in kinds else "board",
                                                      "also" if mobi == of else "some")
    hall = "%s at %s: %s" % ("Take it" if at == of else "%s of %s" % (number(at), number(of)), hall_text(ref), word)
    if mobi:
        hall += "; also in the mobiGlas" if mobi == of else "; %s in the mobiGlas" % number(mobi)
    return {"text": cut(text, CHARS), "hall": cut(hall, CHARS), "job": cut(_job_text(_texts(b.get("reach")), ref), CHARS),
            "where": cut(_where_text(ref.board_wheres(fam.get("key"), up_to), fam.get("setting") == "foot"), CHARS)}


def taken_text(row, ref):
    """One contract's (a brief row's) `taken` words, None for one of the mobiGlas: 'Guild hall: Mercenary
    Guild board', with ', also in the mobiGlas' where the record does not hide it there."""
    b = row.get("board") if isinstance(row, dict) and isinstance(row.get("board"), dict) else None
    if b is None or b.get("kind") not in ("career", "notice"):
        return None
    word = _board_word([b["kind"]], _texts([b.get("guild")]), ref)
    return cut("Guild hall: %s%s" % (word, ", also in the mobiGlas" if b.get("mobiglas") is True else ""), CHARS)


def _rank(g, step):
    """'Contractor (1,550)': a guild's rank and the standing it starts at; None for a step it lacks."""
    ranks, starts = _texts(g.get("ranks")), g.get("from") if isinstance(g.get("from"), list) else []
    if isinstance(step, bool) or not isinstance(step, int) or not 0 <= step < len(ranks):
        return None
    start = starts[step] if step < len(starts) else None
    known = isinstance(start, (int, float)) and not isinstance(start, bool)
    return ranks[step] + (" (%s)" % number(round(start)) if known else "")


def guild_cell(fam, ref):
    """What a family's guild asks and gives, None with no guild: {"name", "rank": 'Contractor (1,550)',
    'none to Contractor (1,550)' where some ask for none, None where none does, "rank_min": the lowest
    step asked (None with no `rank`), "rep": '+100 to +200 Mercenary Guild'}. The lowest step asks for nothing (it starts at 0), so it reads 'none'."""
    g = fam.get("guild") if isinstance(fam, dict) and isinstance(fam.get("guild"), dict) else None
    if g is None:
        return None
    info = ref.guild(g.get("key")) or {}
    name, rank, rep = info.get("name"), None, _span(g.get("rep"))
    asked = _span(g.get("rank"))
    if asked and asked[1] > 0:
        lo, hi = _rank(info, asked[0]), _rank(info, asked[1])
        rank = None if hi is None else hi if asked[0] == asked[1] else "%s to %s" % (lo if asked[0] > 0 and lo else "none", hi)
        rank = rank or "?"                           # asked, and the table does not name the rank
    words = None
    if rep:
        words = _signed(rep[0]) if rep[0] == rep[1] else "%s to %s" % (_signed(rep[0]), _signed(rep[1]))
        words += " " + (name or "guild")
    elif rank and name:
        rank = "%s %s" % (name, rank)
    return {"name": cut(name, CHARS), "rank": cut(rank, CHARS), "rank_min": asked[0] if rank else None,
            "rep": cut(words, CHARS)}


def guild_needs(row, ref):
    """The guild rank one contract asks for: 'Mercenary Guild Contractor (1,550)', or None."""
    g = row.get("guild") if isinstance(row, dict) and isinstance(row.get("guild"), dict) else None
    step = g.get("rank") if g else None
    if isinstance(step, bool) or not isinstance(step, int) or step <= 0:
        return None
    info = ref.guild(g.get("key")) or {}
    return cut("%s %s" % (info.get("name") or "Guild", _rank(info, step) or "rank ?"), CHARS)


def guild_rep(row, ref):
    """The guild standing one contract gives: '+100 with Mercenary Guild', or None."""
    g = row.get("guild") if isinstance(row, dict) and isinstance(row.get("guild"), dict) else None
    rep = g.get("rep") if g else None
    if isinstance(rep, bool) or not isinstance(rep, (int, float)) or not rep:
        return None
    return cut("%s with %s" % (_signed(rep), (ref.guild(g.get("key")) or {}).get("name") or "its guild"), CHARS)


def board_site(row):
    """What a board contract's record says of its site, in `RefData.site_for`'s shape, for a contract whose
    record lists no site: {"candidates": None, "where": the template's word (briefs.hand.json) or None,
    "own_people": None, "own_not_hostile": None, "people": whose site the job picks, in words, or None
    (several kinds, or none named)}. None for a contract that is not a board's."""
    b = row.get("board") if isinstance(row, dict) and isinstance(row.get("board"), dict) else None
    if b is None:
        return None
    people = _texts(b.get("people"))
    return {"candidates": None, "where": b.get("where") if b.get("where") in WHERE else None, "own_people": None,
            "own_not_hostile": None, "people": SITE_PEOPLE.get(people[0]) if len(people) == 1 else None}
