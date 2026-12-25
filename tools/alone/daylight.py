"""The page /daylight: is it light there now, and until when (tools/pages.py builds it)."""
import json

ORDER = 1
NAME = "Daylight"
TITLE = "Daylight on every planet and moon · Star Citizen"
DESCRIPTION = "Is it light there now, and until when? Every place on the planets and moons of Star Citizen, with its local time and its ground."
LINE = "Where it is light now on every planet and moon, for how long, and what ground a place stands on."
PARTS = ("kit", "daylight")
ICONS = ("check", "clock", "down", "find", "x")
OLD = "times may be up to 30 min off until this page is updated"
NOTES = ("Times are your own clock’s.",)
CREDITS = (("Start angles", "VerseTime by dydrmr", "https://github.com/dydrmr/VerseTime"),)


def data(ref, names):
    """Every place and every body's clock as it stands with nothing seen: no sighting of anybody's is read."""
    from scdash import daylight
    sites = ref.day_sites(names)
    meta = json.loads((ref.folder / "daylight.json").read_text(encoding="utf-8"))["_meta"]
    clocks = {}
    for key in sites.order:
        c = daylight.judge((), sites, key, meta["change"])
        clocks[key] = {"shift_ms": int(round(c["shift"] * 60000)), "trust": daylight.trust(c)}
    return {"schema": 1, "build": {"version": meta["build"], "change": meta["change"]},
            "catalog": json.loads(daylight.catalog(sites)[0]), "clocks": clocks}
