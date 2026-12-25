"""tools/alone/ores.py: what the page /ores holds (plan T1160). No browser: that is dashboard/tests/test_page_alone_ores.py.
What is true of every page is tools/test_pages.py's.

- `Data`: the files it is made from; the dashboard's catalog as it stands, less the mining modules and Nyx I's towns, "<1%" for a
  share it words "0%", and with each ore's numbers on the scanner; a price stops the build; no text of it names a price or a
  player's ship; it has yields, so the section credits them.

Run: `python tools/test_pages_ores.py`.
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pages  # noqa: E402
import test_pages as P  # noqa: E402

ORES = pages.SECTIONS["ores"]


def texts(x):
    """Every text in it, but the names of its fields."""
    if isinstance(x, str):
        yield x
    for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
        yield from texts(v)


class Data(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.data, cls.opened = P.opened(lambda: pages.data_of(ORES))
        from scdash import catalog
        cls.build = staticmethod(catalog.build)

    def test_the_files_it_is_made_from(self):
        self.assertEqual(sorted({Path(p).name for p in self.opened}), ["crafting.json", "locations.json", "mining.json", "ores.json", "refineries.json"])

    def test_it_is_the_dashboards_catalog_without_the_modules(self):
        meta = json.loads((pages.ROOT / "dashboard" / "reference" / "ores.json").read_text(encoding="utf-8"))["_meta"]
        self.assertEqual(list(self.data), ["schema", "build", "catalog"])
        self.assertEqual(self.data["build"], {"version": meta["build"], "change": meta["change"]})
        want = self.build(*pages.sources())
        self.assertTrue(any(r["modules"] for r in want["ores"]), "the dashboard's has them")
        little = []
        for r in want["ores"]:
            del r["modules"]
            for at in [*r["at"].values(), *(s for b in (r["best_spots"] or {}).values() if b for s in b["spots"])]:
                k = "text" if "text" in at else "share"
                if at[k] == "0%":
                    little.append(r["ore"])
                    at[k] = "<1%"
        self.assertEqual(set(little), {"Carinite (Pure)"}, "what is there is never at 0%")
        self.assertTrue([s.pop("ground") for p in want["places"] for g in p["groups"] for s in g["spots"] if "ground" in s], "the dashboard's has them")
        scan = {r["ore"]: r.pop("scan") for r in self.data["catalog"]["ores"]}
        self.addCleanup(lambda: [r.update(scan=scan[r["ore"]]) for r in self.data["catalog"]["ores"]])
        self.assertEqual(self.data["catalog"], want)
        self.assertEqual((len(want["ores"]), sum(len(g["spots"]) for s in want["places"] for g in s["groups"])), (meta["counts"]["ores"], meta["counts"]["spots"]))

    def test_the_numbers_an_ore_reads_are_the_tables(self):
        """`scan`: each number stands in ores.json for that ore's rocks, or is one rock's own; rocks 0 where one alone reads another."""
        scan = {r["ore"]: r["scan"] for r in self.data["catalog"]["ores"]}
        self.assertEqual((scan["Taranite"], scan["Gold"][:2], scan["Aphorite"], scan["Vlk Limpet"]), ([[3555, 1], [7110, 2], [10665, 3], [14220, 4]], [[1782, 0], [3585, 1]], [[3000, 1]], []))
        table = json.loads((pages.ROOT / "dashboard" / "reference" / "ores.json").read_text(encoding="utf-8"))["ores"]
        for r in self.data["catalog"]["ores"]:
            rocks = table[r["ore"]]["rocks"].values() if table[r["ore"]].get("rocks") else ()
            known = {x["signature"] for x in rocks if x.get("signature")} | {z.get("scan") for x in rocks for c in x.get("clusters") or () for z in c["sizes"]} | {c["alone"]["scan"] for x in rocks for c in x.get("clusters") or () if c.get("alone")}
            with self.subTest(ore=r["ore"]):
                self.assertLessEqual({n for n, _ in r["scan"]}, known)
                self.assertEqual(r["scan"], sorted(r["scan"]))
                if r["rock"]:
                    self.assertIn([int(r["rock"].replace(",", "")), 1], r["scan"])
                if r["top"]:
                    self.assertIn([int(r["top"].replace(",", "")), int(r["top_rocks"][1:])], r["scan"], "the likeliest cluster, as the table says it")

    def test_a_price_stops_the_build(self):
        self.assertEqual([r["ore"] for r in self.data["catalog"]["ores"] if r["sell"] is not None], [])
        from scdash import refdata
        ref, names = pages.sources()
        priced = refdata.RefData(prices=pages.ROOT / "dashboard" / "tests" / "prices_fixture.json", fleet=refdata.OWN_FLEET)
        with self.assertRaisesRegex(ValueError, "price of UEX's .*: [A-Z]"):
            ORES.data(priced, names)

    def test_no_text_names_a_price_or_a_players_ship(self):
        said = [t for t in texts(self.data) if re.search(r"(?i)price|auec|rieger|module|golem|pitman", t)]
        self.assertEqual(said, [])

    def test_its_refinery_yields_are_credited(self):
        self.assertTrue(any(r["refine"] for r in self.data["catalog"]["ores"]), "with no yields it needs no credit")
        self.assertEqual([c[2] for c in ORES.credits], ["https://uexcorp.space"])


if __name__ == "__main__":
    unittest.main()
