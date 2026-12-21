"""Each ore's mining modules (T544, stage M): the mining modules to fit in the laser
`reference/mining.hand.json` names as fitted (since Dec 10, 2026 the Pitman on the Drake Golem Teach's
Special, DECISIONS PG-26, PG-28, PG-36 and PG-38; the Prospector's Helix I and Hofstede-S1 earlier that day, PG-25 and
PG-24, and the Hofstede-S2 on the Argo MOLE's turret 1 from Dec 9, PG-23) for an ore, one for
each of the laser's slots, and the sets to change to when a rock reads impossible, read from
`reference/mining.json` (T544 stage R, `reference/build_reference.py`; `RefData.mining_entry`), and for
an ore mined by hand or with a ground vehicle the vehicle the user owns for it (T657 stage W,
`RefData.mining_tools`). The model only: the page writes the line (the look is the Designer's, T544
PLAN 6.5).

The user's rule since Dec 19, 2026 (DECISIONS PG-36; two Rieger-C3 from Dec 12, PG-28, plan T657;
Rieger-C3 + Focus III before it, PG-26): Rieger-C3 + Focus III on every ship ore, and one Overrun +
one Deluge on the four hardest, fitted for a trip to them (the entry's `trip`; two Overrun until Dec
13), and since Dec 21 (PG-38, the rule's `by_ore`) two Rieger-C3 on Taranite and two Focus III on
Hephaestanite; when a rock reads impossible, the harder rungs in the table's order (two Rieger-C3, the spare in
the Focus III's place, then one Overrun + one Deluge, always on, listed where they reach at least 1.05
times as far as the set before them, then two Surge, fired); the Sabir on the rock as the last resort,
on top of the last rung (the gadget's `with`). The builder works the rule out from
`mining.hand.json`; this module only reads and cuts what the table says.

`block(ref, ore)` gives the page's block for one ore (T544 PLAN 6.4; Lindinium's, as the table of Dec 13
has it):

    {"mode": "ship", "setup": ["Overrun", "Deluge"], "reach": null,
     "harder": [{"modules": ["Surge", "Surge"], "ratio": 1.65, "fire": ["Surge", "Surge"]}],
     "gadget": {"name": "Sabir", "ratio": 2.86, "with": ["Surge", "Surge"]}}

and with a laser of one slot (as the Hofstede-S1's rule of PG-24 was):

    {"mode": "ship", "setup": ["Rieger-C3"], "reach": null,
     "harder": [{"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}],
     "gadget": null}

- **A ship ore:** `setup` is the table's fitted set (the default, the trip set or the ore's own), one
  or two names (one for each of the laser's slots). `harder` is the table's rungs cut to at most two (`cut_harder`): the first rung that fires
  nothing (`fire` null: a set that is always on), if there is one, and the last rung (the most reach).
  Each rung names as many modules as `setup`. `ratio` is how much heavier a rock the rung breaks than
  the default set; `fire` the active modules to fire for it, one to as many as the rung names. `reach` is the table's mass after the
  default pair only when the table's `mass_proven` is true, else null: the scale of the masses is not
  confirmed in play (PLAN 4.1). `gadget` is `{"name": "Sabir", "ratio": 2.87, "with": ["Surge",
  "Surge"]}` or null: `ratio` is how much heavier a rock it breaks than the default set with the modules
  `with` names in the laser (a rung's set, fired as that rung fires), `with` null in a table from before
  Dec 12 (the gadget over the default set then).
- **A hand or vehicle ore:** `{"mode": "hand", "setup": null, "modes": ["hand", "vehicle"],
  "tool": "ATLS GEO"}` (or "vehicle"): no module applies. `modes` is the entry's list of its rocks'
  classes (each one of the three words; Carinite's both), `[mode]` when the table has none or another
  shape. `tool` is the table's `tools.vehicle.name` (cleaned and cut as a module's name) when "vehicle"
  is among the modes, or when the mode is hand and `tools.vehicle` has a `low_power` (the vehicle's beam
  turned down for small rocks, listed beside the hand tool: the user's words of Dec 12, PG-28); else
  null, and null for a table with no `tools` or with one this module cannot read. A fault there costs
  `tool` alone, never the block.
- **An ore the table does not have,** or whose entry cannot be read whole (a mode that is not one of
  the three, a ship ore with no `setup` or a set that is not one or two names, a rung whose set is
  not the size of `setup`, a rung or gadget of another shape, a gadget's `with` that is not one to as
  many names as `setup`): null. A part is never shown alone: a block is the table's whole answer or nothing.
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


def _gadget(g, slots=2):
    """{"name", "ratio", "with"}, None for no gadget, _BAD when it is neither. `with` is null when the
    table has none (a table from before Dec 12), else one to `slots` names."""
    if g is None:
        return None
    if not isinstance(g, dict):
        return _BAD
    name, ratio = _name(g.get("name")), _figure(g.get("ratio"))
    rung = None if g.get("with") is None else _names(g.get("with"), 1, slots)
    if not name or ratio is None or (g.get("with") is not None and rung is None):
        return _BAD
    return {"name": name, "ratio": ratio, "with": rung}


def _modes(entry):
    """The entry's `modes`, a list of one to three of the three words, each once; [mode] for anything else."""
    x = entry.get("modes")
    if isinstance(x, list) and 1 <= len(x) <= len(MODES) and all(isinstance(m, str) and m in MODES for m in x) \
            and len(set(x)) == len(x):
        return list(x)
    return [entry["mode"]]


def _tool(ref, mode, modes):
    """The ground vehicle for a hand or vehicle ore (the table's `tools.vehicle.name`, cleaned and cut), or
    None: see the module's docstring. Never raises."""
    try:
        tools = ref.mining_tools()
        vehicle = tools.get("vehicle") if isinstance(tools, dict) else None
        if not isinstance(vehicle, dict):
            return None
        low = vehicle.get("low_power")
        if "vehicle" in modes or (mode == "hand" and isinstance(low, dict) and _figure(low.get("factor")) is not None):
            return _name(vehicle.get("name"))
        return None
    except Exception:                    # noqa: BLE001 - a fault costs the tool (null), never the block
        return None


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
        modes = _modes(entry)
        return {"mode": mode, "setup": None, "modes": modes, "tool": _tool(ref, mode, modes)}
    setup = entry.get("setup")
    pair = _names(setup.get("modules"), 1, 2) if isinstance(setup, dict) else None
    harder = entry.get("harder")
    rungs = [_rung(r, len(pair)) for r in harder] if isinstance(harder, list) and pair else [_BAD]
    gadget = _gadget(entry.get("gadget"), len(pair)) if pair else _BAD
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
