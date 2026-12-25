"""tools/alone/daylight.py: what the page /daylight holds (plan T1160). No browser: that is dashboard/tests/test_page_alone_daylight.py.
What is true of every page is tools/test_pages.py's.

Run: `python tools/test_pages_daylight.py`.
"""
import json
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


if __name__ == "__main__":
    unittest.main()
