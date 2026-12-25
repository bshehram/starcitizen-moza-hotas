"""The page /ores: every ore, where it is found and at what odds (tools/pages.py builds it).

Its table is the dashboard's own, cut from app.js and style.css; its data is the dashboard's catalog of ores, made here from
the tracked tables alone. Three things of the catalog stay out: a price (they are UEX's, not ours to publish: one that comes in
stops the build), the mining modules (one player's laser and habit) and Nyx I's towns and regions (`ground`, for the
dashboard's place chooser alone). The refinery yields stay, with their credit. An ore that is there is never said to be at "0%":
a share that rounds to nothing reads "<1%". One thing is more: `scan`, the numbers an ore reads on a ship's scanner, for the
search (`readings`).
Tests: tools/test_pages_ores.py, dashboard/tests/test_page_alone_ores.py.
"""
import json

ORDER = 2
NAME = "Ores"
TITLE = "Where every ore is found · Star Citizen"
DESCRIPTION = ("Every ore of Star Citizen: where it is found and at what odds, by planet, moon, belt and station, what its rocks read "
               "on the scanner and which refinery gives the most of it.")
LINE = "Where each ore is found, and at what odds."
PARTS = ("kit", "table", "ores")
ICONS = ("down", "find", "x")
OLD = "ores and odds may have changed until this page is updated"
NOTES = ()
NOTHING, LITTLE = "0%", "<1%"
CREDITS = (("Refinery yields", "players' reports at UEX", "https://uexcorp.space"),)


def readings(ref, ore, spots):
    """Every number a ship's scanner can show for this ore, by the dashboard's own table: [[number, rocks], ...], ascending. One
    rock's own number, that of each cluster size its rocks come in at one of `spots` (`RefData.spot_scan`), and, with 0 for the
    rocks, what a rock that stands alone reads where the game gives it another number (about half)."""
    one, every = ref.ore_reading(ore)["signature"], set()
    for spot in spots:
        for group in ref.spot_scan(spot)["groups"]:
            every.update((r["scan"], 0 if r["rocks"] == 1 and r["scan"] != one else r["rocks"]) for r in group["rows"] if r["ore"] == ore)
    return [list(x) for x in sorted(every | ({(one, 1)} if one else set()))]


def data(ref, names):
    from scdash import catalog
    doc = catalog.build(ref, names)
    priced = [r["ore"] for r in doc["ores"] if r["sell"] is not None]
    if priced or doc["prices_from"] is not None:
        raise ValueError("a price of UEX's is in the data, and the page may not publish one: %s" % (", ".join(priced) or doc["prices_from"]))
    spots = [spot for system in doc["places"] for group in system["groups"] for spot in group["spots"]]
    for r in doc["ores"]:
        del r["modules"]
        r["scan"] = readings(ref, r["ore"], [x["spot"] for x in spots])
        for at in r["at"].values():
            if at["share"] > 0 and at["text"] == NOTHING:
                at["text"] = LITTLE
        for best in (r["best_spots"] or {}).values():
            for s in best["spots"] if best else ():
                if s["share"] == NOTHING:
                    s["share"] = LITTLE
    for spot in spots:
        spot.pop("ground", None)
    meta = json.loads((ref.folder / "ores.json").read_text(encoding="utf-8"))["_meta"]
    return {"schema": 1, "build": {"version": meta["build"], "change": meta["change"]}, "catalog": doc}
