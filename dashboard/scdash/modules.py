"""Each ore's mining modules (T544, stage M): the mining modules to fit in the laser
`reference/mining.hand.json` names as fitted (since Dec 10, 2026 the Pitman on the Drake Golem Teach's
Special, DECISIONS PG-26; the Prospector's Helix I and Hofstede-S1 earlier that day, PG-25 and PG-24, and
the Hofstede-S2 on the Argo MOLE's turret 1 from Dec 9, PG-23) for an ore, one for
each of the laser's slots, and the sets to change to when a rock reads impossible, read from
`reference/mining.json` (T544 stage R, `reference/build_reference.py`; `RefData.mining_entry`). The
model only: the page writes the line (the look is the Designer's, T544 PLAN 6.5).

The user's rule (T544 PLAN 4.2, their answers of Dec 9, 2026; DECISIONS PG-26 since Dec 10): Rieger-C3 +
Focus III on every ship ore; when a rock reads impossible, the harder rungs in the table's order (two
Rieger-C3, then two Surge, fired). The builder works the rule out from `mining.hand.json`; this module
only reads and cuts what the table says.

`block(ref, ore)` gives the page's block for one ore (PLAN 6.4):

    {"mode": "ship", "setup": ["Rieger-C3", "Focus III"], "reach": null,
     "harder": [{"modules": ["Rieger-C3", "Rieger-C3"], "ratio": 1.32, "fire": null},
                {"modules": ["Surge", "Surge"], "ratio": 2.25, "fire": ["Surge", "Surge"]}],
     "gadget": null}

and with a laser of one slot (as the Hofstede-S1's rule of PG-24 was):

    {"mode": "ship", "setup": ["Rieger-C3"], "reach": null,
     "harder": [{"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}],
     "gadget": null}

- **A ship ore:** `setup` is the table's default set, one or two names (one for each of the laser's
  slots). `harder` is the table's rungs cut to at most two (`cut_harder`): the first rung that fires
  nothing (`fire` null: a set that is always on), if there is one, and the last rung (the most reach).
  Each rung names as many modules as `setup`. `ratio` is how much heavier a rock the rung breaks than
  the default set; `fire` the active modules to fire for it, one to as many as the rung names. `reach` is the table's mass after the
  default pair only when the table's `mass_proven` is true, else null: the scale of the masses is not
  confirmed in play (PLAN 4.1). `gadget` is `{"name": "Sabir", "ratio": 12.0}` or null.
- **A hand or vehicle ore:** `{"mode": "hand", "setup": null}` (or "vehicle"): no module applies.
- **An ore the table does not have,** or whose entry cannot be read whole (a mode that is not one of
  the three, a ship ore with no `setup` or a set that is not one or two names, a rung whose set is
  not the size of `setup`, a rung or gadget of another shape): null. A part is never shown alone: a block is the table's whole answer or nothing.
- **The table missing, unreadable or of another build than ores.json** (`RefData.mining_why`): null
  for every ore. The reason is noted once, by `RefData`, in `loaded` (which the service's status lists
  as `reference_tables`), never per ore.

How it is known: the sets and the ratios are worked out by the builder from the game's records
[game], with the formula for how a rock breaks read from the game's executable, not seen in play
[verify, PLAN 3.2]; the default and the order of the rungs are the user's (PLAN 4.2).

The block carries no words and no rounding: a module's name is the table's (cleaned and cut,
`catalog.cut`), a figure the table's own number. Never raises: a fault gives null.
"""
import math

from . import catalog

MODES = ("ship", "hand", "vehicle")      # mining.json's `mode` words
NO_MODULE = ("hand", "vehicle")          # the modes no module applies to
NAME_CHARS = 40                          # a module's or a gadget's name ("Rieger-C3", "Focus III")
_BAD = object()                          # "cannot be read", where None is an answer


def _name(x):
    return catalog.cut(x, NAME_CHARS) if isinstance(x, str) else None


def _names(x, lo, hi):
    """A list of `lo` to `hi` module names, each cleaned and cut; None when it is not one."""
    if not isinstance(x, (list, tuple)) or not lo <= len(x) <= hi:
        return None
    out = [_name(n) for n in x]
    return out if all(out) else None


def _figure(x):
    """A finite number above 0, as the table has it (an int stays an int); None for anything else."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
        return None
    return x


def _rung(r, slots=2):
    """A harder rung: {"modules": [`slots` names], "ratio": a number, "fire": null or [one to `slots`
    names]}; _BAD when it is not one. `slots` is the size of the ore's default set."""
    if not isinstance(r, dict):
        return _BAD
    pair, ratio = _names(r.get("modules"), slots, slots), _figure(r.get("ratio"))
    fire = None if r.get("fire") is None else _names(r.get("fire"), 1, slots)
    if pair is None or ratio is None or (r.get("fire") is not None and fire is None):
        return _BAD
    return {"modules": pair, "ratio": ratio, "fire": fire}


def _gadget(g):
    """{"name", "ratio"}, None for no gadget, _BAD when it is neither."""
    if g is None:
        return None
    if not isinstance(g, dict):
        return _BAD
    name, ratio = _name(g.get("name")), _figure(g.get("ratio"))
    return {"name": name, "ratio": ratio} if name and ratio is not None else _BAD


def cut_harder(rungs):
    """The rungs the page shows, in the table's order: the first that fires nothing (`fire` null), if
    there is one, and the last; one rung when they are the same; [] for none."""
    if not rungs:
        return []
    first = next((i for i, r in enumerate(rungs) if r["fire"] is None), None)
    last = len(rungs) - 1
    return [rungs[i] for i in ((first, last) if first is not None and first != last else (last,))]


def _block(ref, ore):
    if ref.mining_why():
        return None
    key = (ref.ore_pick(ore) or {}).get("ore") or ore
    entry = ref.mining_entry(key)
    if not isinstance(entry, dict) or entry.get("mode") not in MODES:
        return None
    mode = entry["mode"]
    if mode in NO_MODULE:
        return {"mode": mode, "setup": None}
    setup = entry.get("setup")
    pair = _names(setup.get("modules"), 1, 2) if isinstance(setup, dict) else None
    harder = entry.get("harder")
    rungs = [_rung(r, len(pair)) for r in harder] if isinstance(harder, list) and pair else [_BAD]
    gadget = _gadget(entry.get("gadget"))
    if pair is None or _BAD in rungs or gadget is _BAD:
        return None
    reach = _figure(setup.get("reach")) if ref.mining_mass_proven() else None
    return {"mode": mode, "setup": pair, "reach": reach, "harder": cut_harder(rungs), "gadget": gadget}


def block(ref, ore):
    """An ore's modules block (the module's docstring has the shape and its four cases), or None.
    Never raises."""
    try:
        return _block(ref, ore)
    except Exception:                    # noqa: BLE001 - a fault costs the block (null), never the caller's
        return None
