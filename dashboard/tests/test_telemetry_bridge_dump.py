"""R-P2 through the real printer (plan T1009 4.6; review T1022 F3, its probe `probe_p5.py` made a test).

`test_telemetry_layout` holds R-P2 against `printed()`, a Python imitation of the bridge's printing.
This file holds it against the bridge itself: frames (13 edge cases and 300 made from a fixed seed
over the real layout) are encoded once, written as one capture (CIG's framing: each record its
length as a varint, then its bytes), and printed by the real `scbridge dump`. For every frame,
`Readings.build(layout.sparse(the dump's frame))` must equal `Readings.build(the old decoder's tree
of the same bytes)` in `readings`, `withheld`, `other` and `events` (floats to 6 significant digits,
`norm`): 0 differences.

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


def varint(n):
    out = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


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

    def test_the_real_dump_against_the_old_decoder(self):
        program = bridge_or_skip(self)
        reader = sdk.SdkReader(self.dir / "LIVE", game_running=lambda: False, program=program)
        lay = reader._load_layout()
        self.assertIsNotNone(lay, "a bridge that passed its check prints its layout")
        rng = random.Random(SEED)
        trees = edge_cases(lay) + [tl.gen(rng, lay, lay.frame) for _ in range(GENERATED)]
        records = []
        for i, tree in enumerate(trees):
            tree = dict(tree, header={"sequence": FIRST_SEQUENCE + i, "game_time_unix_ms": 1797612345678})
            records.append(tl.encode(lay, lay.frame, tree))
        capture = self.dir / "frames.sctlm"
        capture.write_bytes(b"".join(varint(len(d)) + d for d in records))
        lines = self.dump(reader, capture)
        printed = {o["frame"]["header"]["sequence"]: o["frame"] for o in lines if o.get("t") == "frame"}
        self.assertEqual(sorted(printed), list(range(FIRST_SEQUENCE, FIRST_SEQUENCE + len(records))))

        schema = tl.schema_of(lay)
        old_rd, new_rd = readings_mod.Readings(schema, lay.frame), readings_mod.Readings(lay, lay.frame)
        diffs = []
        for i, data in enumerate(records):
            a = old_rd.build(schema.decode(lay.frame, data))
            b = new_rd.build(lay.sparse(printed[FIRST_SEQUENCE + i]))
            for key in ("readings", "withheld", "other", "events"):
                if tl.norm(a[key]) != tl.norm(b[key]):
                    diffs.append((i, key))
        self.assertEqual(diffs, [], "frames where the real printer and the old decoder differ")
        self.assertEqual(len(records), len(edge_cases(lay)) + GENERATED)


if __name__ == "__main__":
    unittest.main()
