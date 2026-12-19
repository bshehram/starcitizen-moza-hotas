"""R-P2 through the real printer (plan T1009 4.6; review T1022 F3, its probe `probe_p5.py` made a test).

Since stage S7 the tests' frames are printed in Python (`stream_lib.printed`, for the stand-in bridge and
the golden frames of `test_telemetry_layout`). This file holds that printing against the bridge itself:
frames (13 edge cases and 300 made from a fixed seed over the real layout) are written as one capture
(`wire_lib`, CIG's framing) and printed by the real `scbridge dump`. For every frame the dump's frame must
be what `printed()` gives for the same tree, and the two must give the same sparse form and the same
`Readings.build` (floats to 6 significant digits, `norm`): 0 differences.

It runs only when the bridge is built: `scsdk/bin/scbridge.exe` there and passing its check against
`build.json` and the SDK pin (`telemetry_sdk.check_program`); else it skips, saying why. The bridge
is started only through `SdkReader._spawn`, the reader's one start (`test_telemetry_static` pins it
in the reader), for `layout` and `dump`; `dump` reads the capture alone and opens no socket. Every
value is invented. Run: `python -m unittest discover -s dashboard/tests -p "test_telemetry_bridge_dump.py"`.
"""
import json
import random
import tempfile
import unittest
from pathlib import Path

import scdash_testlib as lib  # noqa: F401 - puts dashboard/ on sys.path
import test_telemetry_layout as tl
import wire_lib
from stream_lib import printed, wire_json

from scdash import telemetry_readings as readings_mod
from scdash import telemetry_sdk as sdk

SEED = 1022
GENERATED = 300
FIRST_SEQUENCE = 5000
DUMP_TIMEOUT_S = 60


def bridge_or_skip(case):
    """The repo's bridge program when it passes its check; else the test skips, saying why."""
    program = sdk.DEFAULT_PROGRAM
    why = sdk.check_program(program, program.parent / "build.json", sdk.DEFAULT_MANIFEST)
    if why is not None:
        case.skipTest("scsdk/bin/scbridge.exe: %s (build it with tools/scsdk.py build)" % why)
    return program


def edge_cases(lay):
    """The review's 13: an `optional` enum at 0 and at 1, a 2,000-character string, an empty sub-message
    present, NaN and the infinities (repeated and scalar), a zero, no-presence zeros, an ordinal the
    layout lacks, an empty repeated field, an empty frame, and every optional field set to its zero."""
    inf = float("inf")
    out = [
        {"actor": {"state": {"operator_mode": 0}}},
        {"actor": {"state": {"operator_mode": 1}}},
        {"vehicle": {"state": {"name": "x" * 2000}}},
        {"vehicle": {"state": {"shields": {"faces": []}}}},
        {"vehicle": {"state": {"shields": {"faces": [0.0, float("nan"), inf, -inf, 0.82]}}}},
        {"vehicle": {"state": {"health": float("nan")}}},
        {"vehicle": {"state": {"health": inf}}},
        {"vehicle": {"state": {"health": 0.0}}},
        {"game": {"state": 0, "menu_open": False, "game_mode": ""}},
        {"game": {"state": 99}},
        {"events": {"events": []}},
        {},
        optional_zeros(lay, lay.frame),
    ]
    return out


def optional_zeros(lay, mname, depth=0):
    out = {}
    for name, f in lay.messages.get(mname, {}).items():
        if f.repeated:
            continue
        if f.type == "message" and depth < 4:
            out[name] = optional_zeros(lay, f.type_name, depth + 1)
        elif f.optional:
            out[name] = {"double": 0.0, "float": 0.0, "bool": False, "string": "", "enum": 0}.get(f.type, 0)
    return out


class RealPrinter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="scdash-dump-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def dump(self, reader, capture):
        """`scbridge dump` of the capture, started through the reader's one start: its stdout lines."""
        proc = reader._spawn("dump", "--capture", str(capture), "--fields", "none")
        try:
            out, err = proc.communicate(timeout=DUMP_TIMEOUT_S)
        finally:
            reader._close(proc)
        self.assertEqual(proc.returncode, 0, err.decode("utf-8", "replace")[:400])
        self.assertEqual(err, b"", "the dump said nothing on stderr")
        # split on b"\n" alone, as the reader does: str.splitlines() would also cut at a U+2028 inside a string
        return [json.loads(x.decode("utf-8")) for x in out.split(b"\n") if x.strip()]

    def test_the_real_dump_is_what_the_tests_print(self):
        program = bridge_or_skip(self)
        reader = sdk.SdkReader(self.dir / "LIVE", game_running=lambda: False, program=program)
        lay = reader._load_layout()
        self.assertIsNotNone(lay, "a bridge that passed its check prints its layout")
        rng = random.Random(SEED)
        trees = [dict(tree, header={"sequence": FIRST_SEQUENCE + i, "game_time_unix_ms": 1797612345678})
                 for i, tree in enumerate(edge_cases(lay) + [tl.gen(rng, lay, lay.frame) for _ in range(GENERATED)])]
        capture = self.dir / "frames.sctlm"
        capture.write_bytes(wire_lib.capture(wire_lib.encode(lay, lay.frame, tree) for tree in trees))
        dumped = {o["frame"]["header"]["sequence"]: o["frame"] for o in self.dump(reader, capture) if o.get("t") == "frame"}
        self.assertEqual(sorted(dumped), list(range(FIRST_SEQUENCE, FIRST_SEQUENCE + len(trees))))

        build = readings_mod.Readings(lay, lay.frame).build
        diffs, withheld = [], 0
        for i, tree in enumerate(trees):
            real, ours = dumped[FIRST_SEQUENCE + i], wire_json(printed(lay, lay.frame, tree))
            if tl.norm(real) != tl.norm(ours):
                diffs.append((i, "the printed frame"))
            a, b = lay.sparse(real), lay.sparse(ours)
            if tl.norm(a) != tl.norm(b):
                diffs.append((i, "the sparse form"))
            a, b = build(a), build(b)
            diffs += [(i, key) for key in tl.PARTS if tl.norm(a[key]) != tl.norm(b[key])]
            withheld += bool(a["withheld"])
        self.assertEqual(diffs, [], "frames where the real printer and the tests' printing differ")
        self.assertEqual(len(trees), 13 + GENERATED)
        self.assertGreater(withheld, 0, "some of the frames hold what the readings withhold")


if __name__ == "__main__":
    unittest.main()
