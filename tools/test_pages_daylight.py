"""tools/alone/daylight.py: what the page /daylight holds (plan T1160). No browser: that is dashboard/tests/test_page_alone_daylight.py.
What is true of every page is tools/test_pages.py's.

Run: `python tools/test_pages_daylight.py`.
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pages  # noqa: E402
import test_pages as P  # noqa: E402


class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.opened = P.opened(lambda: pages.data_of(pages.SECTIONS["daylight"]))
        from scdash import config, daylight, refdata
        from scdash.names import LocationNames
        cls.DL = daylight
        cls.sites = refdata.RefData().day_sites(LocationNames.load(config.REFERENCE_DIR / "locations.json"))

    def test_the_files_it_is_made_from(self):
        self.assertEqual(sorted({Path(p).name for p in self.opened}), ["daylight.json", "locations.json"])

    def test_its_shape(self):
        meta = json.loads((pages.ROOT / "dashboard" / "reference" / "daylight.json").read_text(encoding="utf-8"))["_meta"]
        self.assertEqual(list(self.data), ["schema", "build", "catalog", "clocks"])
        self.assertEqual((self.data["schema"], self.data["build"]), (1, {"version": meta["build"], "change": meta["change"]}))
        self.assertEqual(self.data["catalog"], json.loads(self.DL.catalog(self.sites)[0]))
        self.assertEqual([len(self.data["catalog"]["bodies"]), sum(len(b["places"]) for b in self.data["catalog"]["bodies"])], [27, 1166])

    def test_every_bodys_clock_is_as_it_stands_with_nothing_seen(self):
        self.assertEqual(set(self.data["clocks"]), {b["key"] for b in self.data["catalog"]["bodies"]})
        for key, c in self.data["clocks"].items():
            self.assertEqual(c["shift_ms"], 0, key)
            self.assertIn(c["trust"]["state"], ("worked_out", "unchecked"), key)
            self.assertEqual(c["trust"], self.DL.trust(self.DL.judge((), self.sites, key, self.data["build"]["change"])))


class Hook(unittest.TestCase):
    """What the page does otherwise than the dashboard: app.js asks `dsAlone`, which is null there; daylight.js gives it."""

    def test_the_dashboard_has_none_and_the_page_gives_what_is_asked(self):
        app, own = pages.read(pages.WEB / "app.js"), pages.read(pages.ALONE / "daylight.js")
        self.assertEqual(re.findall(r"^ *(?:const|let|var) dsAlone\b[^;]*;", app, re.M), ["  const dsAlone = null;"])
        cut = "".join(p.text for p in pages.cut("app.js", app, {"kit", "daylight", *(x for s in pages.SECTIONS.values() for x in s.parts)}))
        self.assertNotIn("const dsAlone", cut, "outside the marks: the page has its own")
        self.assertEqual(app.count("dsAlone."), cut.count("dsAlone."), "asked in the section and the clock's drawing alone")
        body = own[own.index("  const dsAlone = {"):]
        self.assertEqual(set(re.findall(r"\bdsAlone\.(\w+)", app)), set(re.findall(r"^    (\w+): ", body[:body.index("\n  };")], re.M)))

    def test_a_body_a_filter_and_a_region_have_a_word_of_their_own_in_the_address(self):
        word = lambda s: s.lower().replace(" ", "-")
        for b in pages.data_of(pages.SECTIONS["daylight"])["catalog"]["bodies"]:
            grounds = {e["g"] for e in b["places"] if e.get("g")}
            self.assertEqual(len({word(g) for g in grounds} | {"no-trees"}), len(grounds) + 1, b["key"])
            for w in [b["key"]] + [word(g) for g in grounds] + [e["p"] for e in b["places"] if e["k"] == "region"]:
                self.assertRegex(w, r"^[a-z0-9-]+$")


if __name__ == "__main__":
    unittest.main()
