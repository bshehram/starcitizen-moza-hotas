"""Plan T964 P4 (review T977, finding F): the state is a function of the log alone. Nothing of the ledger, its
carried `lots` or the user's "Not carrying" ids enters it, and the hold, the summary and the ledger built from it
leave it as it was: the same log read with and without them gives the same `State`.

The log is stage SW2a's invented fixture, samples/kiosk/kiosk_hold.log.
"""
import copy
import json
import unittest

import scdash_testlib as lib  # puts dashboard/ on the path, and loads the browser tripwire
from scdash import hold, ledger, pipeline
from scdash.summary import build_summary
from scdash.words import iso

SAMPLE = "kiosk/kiosk_hold.log"


def read():
    return pipeline.read_whole(lib.sample_path(SAMPLE), lib.NAMES).state


def frozen(st):
    return json.dumps(st.to_dict(), sort_keys=True, default=str)


def scramble(x):
    """Every container in `x` emptied, every value in it set to None: a shared object would change the state."""
    if isinstance(x, dict):
        for k in list(x):
            scramble(x[k])
            x[k] = None
    elif isinstance(x, list):
        for v in x:
            scramble(v)
        x.clear()


class StateIsTheLogs(unittest.TestCase):
    def test_p4_a_ledger_its_lots_and_gone_ids_never_enter_the_state(self):
        plain, st = read(), read()
        self.assertTrue(st.trade and st.kiosk_lists and st.lost, "the fixture has rows, lists and a lost ship")
        snapshot = copy.deepcopy((st.trade, st.kiosk_lists, st.lost, st.vehicles))
        now = max(r["t"] for r in st.trade) + 3600
        res = st.trade[0]["item"]
        cls = next(v["class"] for v in st.vehicles.values() if v.get("class"))
        lot = {"id": hold.lot_id(now - 86400, res, "x"), "t": iso(now - 86400), "resource": res, "commodity": "Beryl",
               "scu": 30.0, "left": 30.0, "left_sure": True, "paid": 1.0, "per_scu": 1.0, "place": "Levski",
               "auto": True, "ship": {"class": cls}, "sales": []}
        sm = {"session": "S1", "end": iso(now - 80000), "world_entries": 1, "contracts": [], "ships": [],
              "hold": {"lots": [lot], "sales": [], "lost": []}}
        led = ledger.build([sm], now)
        self.assertEqual([x["id"] for x in led["lots"]], [lot["id"]], "a carried lot of the state's resource and class")
        first = hold.build(st.trade, st.kiosk_lists, st.lost, st.vehicles, led["lots"], None, now)
        gone = [x["id"] for x in first["lots"]][:1]
        for _ in range(2):
            out = hold.build(st.trade, st.kiosk_lists, st.lost, st.vehicles, led["lots"], gone, now)
            json.dumps(out, allow_nan=False)
            scramble(out)
            scramble(first)
            block = build_summary(st)["hold"]
            ledger.digest({"session": "S2", "end": iso(now), "world_entries": 1, "hold": block})
            scramble(block)
        scramble(led)
        self.assertEqual((st.trade, st.kiosk_lists, st.lost, st.vehicles), snapshot, "the state's own lists untouched")
        self.assertEqual(st.trade, plain.trade)
        self.assertEqual(frozen(st), frozen(plain), "the same State with and without the ledger")


if __name__ == "__main__":
    unittest.main()
