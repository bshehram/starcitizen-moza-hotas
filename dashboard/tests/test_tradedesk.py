"""Plan T943 stage TD2: the trade desk's own module (scdash/tradedesk.py), without the service.

The command lines (P3, P4, P9), the trim (P7), the run on a thread with a stand-in for the reader (P5, P8),
the row keys (R-N1), the pin's record and its steps from the log (R-N2, R-N4), and the module's imports (P6).
**No test here starts the real tools/trade.py**: every run is `tradedesk_standin.py`, driven by a control
file. All data is invented."""
import ast
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib  # noqa: F401 - puts dashboard/ on sys.path
from scdash import tradedesk as td
from scdash.service import write_json

HERE = Path(__file__).resolve().parent
STANDIN = HERE / "tradedesk_standin.py"
FIXTURE = HERE / "tradedesk_fixture"
ROUTES = json.loads((FIXTURE / "routes.json").read_text(encoding="utf-8"))
MARKET = json.loads((FIXTURE / "market.json").read_text(encoding="utf-8"))
T0 = 1797523200.0                        # 2026-12-17 16:00 UTC, invented


class Mono:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class StandIn(unittest.TestCase):
    """A Desk over a temporary folder whose runs are the stand-in, driven by `control`."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.control = self.dir / "control.json"
        self.argv_log = self.dir / "argv.jsonl"
        env = mock.patch.dict(os.environ, {"SCDASH_TRADE_STANDIN": str(self.control),
                                           "SCDASH_TRADE_STANDIN_LOG": str(self.argv_log)})
        env.start()
        self.addCleanup(env.stop)
        self.mono = Mono()
        self.lines = []
        self.done = threading.Event()

    def control_is(self, **steps):
        self.control.write_text(json.dumps({k.replace("_", ":"): v for k, v in steps.items()}), encoding="utf-8")

    def desk(self, timeouts=(20.0, 20.0)):
        return td.Desk(STANDIN, self.dir / "trade", write_json, root=HERE, on_done=self.done.set,
                       log=self.lines.append, mono=self.mono, wall=lambda: T0, timeouts=timeouts)

    def run_once(self, desk, ship="Test Hauler", place="Testport Gamma", balance=None, read=None):
        self.done.clear()
        got = desk.ask(ship, place, balance, read)
        if got == "started":
            self.assertTrue(self.done.wait(60), "the run did not end")
            desk.thread.join(10)
        return got

    def argvs(self):
        if not self.argv_log.is_file():
            return []
        return [json.loads(x) for x in self.argv_log.read_text(encoding="utf-8").splitlines()]

    def desk_bytes(self):
        p = self.dir / "trade" / td.DESK_NAME
        return p.read_bytes() if p.is_file() else None


# ------------------------------------------------------------------------------- the command lines

class Commands(unittest.TestCase):
    def test_p4_the_built_lists_whole(self):
        got = td.commands("Test Hauler", "Testport Gamma", 2000000, "S/tools/trade.py", python="PY")
        tail = ["--budget", "2000000", "--auto-load", "--stations-only", "--systems", "all", "--top", "10", "--json"]
        base = ["PY", "-B", "S/tools/trade.py", "routes", "--ship", "Test Hauler"]
        self.assertEqual(got["routes"], [("log", base + ["--from", "Testport Gamma"] + tail),
                                         ("store", base + tail), (None, base + ["--no-start"] + tail)])
        self.assertEqual(got["market"], ["PY", "-B", "S/tools/trade.py", "market", "--auto-load", "--stations-only", "--systems", "all",
                                         "--top", "12", "--json", "--offline"])
        self.assertEqual(td.commands("Test Hauler", None, None, "s")["routes"][0][1][0], sys.executable)

    def test_p4_a_place_outside_the_rule_skips_its_step(self):
        for bad in ("-x", "--from", "a\nb", "a" * 61, 'Area"18', "Area'18", "", " lead", "a\\b", "a\x00b", 5, None):
            got = td.commands("Test Hauler", bad, None, "s", python="PY")
            self.assertEqual([h for h, _ in got["routes"]], ["store", None], repr(bad))
            self.assertTrue(all("--from" not in a for _, a in got["routes"]))
        self.assertEqual(td.commands("Test Hauler", "a" * 60, None, "s")["routes"][0][0], "log")

    def test_p4_a_ship_outside_the_rule_gives_no_command(self):
        for bad in ("-x", "a\nb", "a" * 61, 'Golem"OX', "", None, 7):
            self.assertIsNone(td.commands(bad, "Area18", None, "s"), repr(bad))

    def test_p9_the_budget_is_a_whole_number_or_nothing(self):
        for bad in (None, 0, -5, 2.5, True, "2000000", 10 ** 13, float("nan")):
            argv = td.commands("Test Hauler", None, bad, "s")["routes"][0][1]
            self.assertNotIn("--budget", argv, repr(bad))
        self.assertIn("--budget", td.commands("Test Hauler", None, 1, "s")["routes"][0][1])

    def test_p3_one_function_builds_argument_lists(self):
        src = (Path(td.__file__)).read_text(encoding="utf-8")
        tree = ast.parse(src)
        makers = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                  and any(isinstance(x, ast.Constant) and x.value == "-B" for x in ast.walk(n))]
        self.assertEqual(makers, ["commands"], "only `commands` puts -B (the start of a list of arguments)")
        popen_callers = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                         and any(isinstance(c, ast.Call) and getattr(c.func, "id", None) == "popen"
                                 for c in ast.walk(n))]
        self.assertEqual(popen_callers, ["run_child"])

    def test_p6_no_network_module_and_no_sctrade(self):
        tree = ast.parse(Path(td.__file__).read_text(encoding="utf-8"))
        names = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                names.update(a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                names.add((n.module or "").split(".")[0])
        for bad in ("socket", "http", "urllib", "ssl", "requests", "asyncio", "sctrade", "ftplib", "smtplib"):
            self.assertNotIn(bad, names)
        svc = (Path(td.__file__).parent / "service.py").read_text(encoding="utf-8")
        self.assertNotIn("sctrade", svc)


# ------------------------------------------------------------------------------- the trim

class Trim(unittest.TestCase):
    def test_the_keys_the_desk_reads_are_kept_by_name(self):
        r = td.trim_routes(ROUTES)
        self.assertEqual(sorted(r), ["cargodeck", "command", "generated_utc", "rows", "ship", "start", "warnings"])
        cd = r["cargodeck"]
        self.assertEqual((cd["best_confirmed"], cd["patch"], len(cd["rows"])), (2, "4.10.3", 2))
        row = cd["rows"][0]
        self.assertEqual(row["buy"]["terminal"], "stanton/testgamma")
        self.assertEqual(row["check"]["verdict"], "differs")
        self.assertNotIn("distance_gm", row)
        self.assertNotIn("args", cd)
        own = r["rows"][1]
        self.assertEqual((own["kind"], len(own["legs"]), own["legs"][1]["commodity"]), ("circuit", 2, "Copper"))
        self.assertNotIn("others", own["legs"][0]["buy"])
        m = td.trim_market(MARKET)
        self.assertEqual(sorted(m), ["command", "generated_utc", "left_out", "rows", "totals", "warnings"])
        self.assertEqual(m["rows"][0]["change_pct"], 9.1)

    def test_p7_hostile_strings_numbers_and_sizes(self):
        bad = json.loads(json.dumps(ROUTES))
        row = bad["cargodeck"]["rows"][0]
        row["buy"]["name"] = "S" * 5000
        row["commodity"] = "Ti\nn\x1b[31m\u202e"
        row["net_profit"] = float("nan")
        row["minutes"] = True
        row["load"] = float("inf")
        row["extra"] = "<script>"
        bad["cargodeck"]["rows"] = [row] * 400
        bad["rows"] = bad["rows"] * 200
        r = td.trim_routes(bad)
        cd0 = r["cargodeck"]["rows"][0]
        self.assertEqual(len(cd0["buy"]["name"]), 60)
        self.assertEqual(cd0["commodity"], "Ti n[31m")
        self.assertEqual((cd0["net_profit"], cd0["minutes"], cd0["load"]), (None, None, None))
        self.assertNotIn("extra", cd0)
        self.assertEqual((len(r["cargodeck"]["rows"]), len(r["rows"])), (10, 10))
        text = json.dumps(r, allow_nan=False)
        self.assertNotIn("\n", "".join(json.loads(text)["cargodeck"]["rows"][0]["commodity"]))

    def test_p7_not_an_object_not_json_and_over_2_mb_are_no_answer(self):
        self.assertIsNone(td.parse(b"[1, 2]"))
        self.assertIsNone(td.parse(b"not json"))
        self.assertIsNone(td.parse(b"x" * (td.MAX_OUT + 1)))
        self.assertIsNone(td.parse(b"\xff\xfe"))
        self.assertIsNone(td.trim_routes({"unknown": 1}))
        self.assertIsNone(td.trim_routes([ROUTES]))
        self.assertEqual(td.parse(b'{"a": NaN}')["a"] != td.parse(b'{"a": NaN}')["a"], True)
        self.assertIsNone(td.number(float("nan")))

    def test_the_best_confirmed_row_is_kept_past_the_cap(self):
        many = json.loads(json.dumps(ROUTES))
        rows = [dict(many["cargodeck"]["rows"][0], rank=i + 1) for i in range(15)]
        many["cargodeck"]["rows"], many["cargodeck"]["best_confirmed"] = rows, 13
        got = td.trim_routes(many)["cargodeck"]["rows"]
        self.assertEqual([r["rank"] for r in got], list(range(1, 11)) + [13])

    def test_rn1_keys_are_stable_and_differ_by_route(self):
        a, b = td.trim_routes(ROUTES), td.trim_routes(json.loads(json.dumps(ROUTES)))
        keys = [r["key"] for r in a["rows"]] + [r["key"] for r in a["cargodeck"]["rows"]]
        self.assertEqual(keys, [r["key"] for r in b["rows"]] + [r["key"] for r in b["cargodeck"]["rows"]])
        self.assertEqual(len(set(keys)), 4)
        self.assertTrue(all(td.KEY_RE.fullmatch(k) for k in keys))
        moved = json.loads(json.dumps(ROUTES))
        moved["cargodeck"]["rows"][0]["net_profit"] = 1          # a figure moved: the same route, the same key
        moved["cargodeck"]["rows"][0]["sell"]["price"] = 1
        self.assertEqual(td.trim_routes(moved)["cargodeck"]["rows"][0]["key"], a["cargodeck"]["rows"][0]["key"])
        moved["cargodeck"]["rows"][0]["sell"]["terminal"] = "stanton/elsewhere"
        self.assertNotEqual(td.trim_routes(moved)["cargodeck"]["rows"][0]["key"], a["cargodeck"]["rows"][0]["key"])


class OwnRowsG9(unittest.TestCase):
    """Ruling G9: the 10 own rows with the highest profit_per_hour, of both kinds, a stable sort."""

    @staticmethod
    def answer(pph_legs, pph_circuits):
        leg, circuit = ROUTES["rows"][0], ROUTES["rows"][1]
        rows = []
        for i, v in enumerate(pph_legs):
            r = json.loads(json.dumps(leg))
            r["legs"][0]["commodity"], r["profit_per_hour"] = "Leg%d" % i, v
            rows.append(r)
        for i, v in enumerate(pph_circuits):
            r = json.loads(json.dumps(circuit))
            r["legs"][0]["commodity"], r["profit_per_hour"] = "Circ%d" % i, v
            rows.append(r)
        return dict(json.loads(json.dumps(ROUTES)), rows=rows)

    def names(self, obj):
        return [r["legs"][0]["commodity"] for r in td.trim_routes(obj)["rows"]]

    def test_g9_a_circuit_second_by_its_figure_is_the_second_own_row(self):
        legs = [100000 - 1000 * i for i in range(10)]               # 100,000 down to 91,000
        got = self.names(self.answer(legs, [50000, 99500, 10]))
        self.assertEqual(len(got), 10)
        self.assertEqual(got[:3], ["Leg0", "Circ1", "Leg1"])
        self.assertNotIn("Circ0", got)

    def test_g9_ties_keep_the_readers_order(self):
        got = self.names(self.answer([5000] * 10, [5000, 9000, 5000]))
        self.assertEqual(got, ["Circ1"] + ["Leg%d" % i for i in range(9)])

    def test_g9_a_row_without_a_finite_figure_is_never_first(self):
        obj = self.answer([None, "fast", 300, 200], [100])
        obj["rows"][0]["profit_per_hour"] = float("nan")
        got = self.names(obj)
        self.assertEqual(got, ["Leg2", "Leg3", "Circ0", "Leg0", "Leg1"])

    def test_g9_no_circuit_gives_what_the_trim_gave_before(self):
        legs = [100000 - 1000 * i for i in range(10)]
        self.assertEqual(self.names(self.answer(legs, [])), ["Leg%d" % i for i in range(10)])


# ------------------------------------------------------------------------------- the run

class Run(StandIn):
    def test_a_good_run_writes_the_trimmed_answer(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json", "requests": 3},
                        market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.assertEqual(self.run_once(desk, balance=1500000, read="2026-12-17T07:59:00-08:00"), "started")
        on_disk = json.loads(self.desk_bytes())
        self.assertEqual(on_disk, json.loads(json.dumps(desk.answer)))
        self.assertEqual(on_disk["routes"]["obj"], td.trim_routes(ROUTES))
        self.assertEqual(on_disk["market"]["obj"], td.trim_market(MARKET))
        self.assertEqual(on_disk["for"], {"ship": "Test Hauler", "place": "Testport Gamma", "start_how": "log",
                                          "budget": 1500000, "budget_read": "2026-12-17T07:59:00-08:00"})
        self.assertEqual((on_disk["requests"], on_disk["routes"]["exit"], on_disk["market"]["exit"]), (3, 0, 0))
        self.assertEqual((desk.state, desk.last["ok"], desk.failed), ("idle", True, None))
        self.assertEqual(td.read_answer(self.dir / "trade"), on_disk, "read back at a start, the same answer")
        self.assertIn("1500000", self.argvs()[0])
        self.assertTrue(any("trade desk: a run for Test Hauler, start log, exits 0,0" in x for x in self.lines))

    def test_r_s3_the_start_falls_back_on_exit_2(self):
        self.control_is(routes_store={"exit": 4, "out": "routes.json"}, market={"exit": 4, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk)
        self.assertEqual([("--from" in a, "--no-start" in a) for a in self.argvs()[:2]], [(True, False), (False, False)])
        self.assertEqual(desk.answer["for"]["start_how"], "store")
        self.assertEqual(desk.answer["for"]["place"], "Testport Gamma", "the reader's own start name")
        self.assertEqual(desk.answer["routes"]["exit"], 4, "exit 4 is an answer")

    def test_g9_desk_json_holds_the_circuit_second(self):
        rows = OwnRowsG9.answer([100000 - 1000 * i for i in range(10)], [50000, 99500, 10])
        self.control.write_text(json.dumps({"routes:log": {"exit": 0, "raw": json.dumps(rows)},
                                            "market": {"exit": 0, "out": "market.json"}}), encoding="utf-8")
        desk = self.desk()
        self.run_once(desk)
        own = json.loads(self.desk_bytes())["routes"]["obj"]["rows"]
        self.assertEqual((len(own), own[1]["kind"], own[1]["legs"][0]["commodity"]), (10, "circuit", "Circ1"))
        pin = td.pin_record(desk.answer, own[1]["key"], T0)
        self.assertEqual(sorted(pin["done"]), ["buy", "buy2", "sell", "sell2"])

    def test_p8_each_failure_keeps_the_good_file(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk)
        good = self.desk_bytes()
        cases = [({"routes:log": {"exit": 3}}, td.NO_DATA),
                 ({"routes:log": {"exit": 1}}, td.FAILED % 1),
                 ({}, td.UNKNOWN_SHIP),
                 ({"routes:log": {"exit": 0, "raw": "not json"}}, td.UNREADABLE),
                 ({"routes:log": {"exit": 0, "raw": "[1, 2]"}}, td.UNREADABLE),
                 ({"routes:log": {"exit": 0, "bytes": 3 * 1024 * 1024}}, td.UNREADABLE),
                 ({"routes:log": {"exit": 0, "raw": '{"nothing": "known"}'}}, td.UNREADABLE)]
        for control, reason in cases:
            self.control.write_text(json.dumps(control), encoding="utf-8")
            self.mono.t += td.GAP_SECONDS + 1
            self.assertEqual(self.run_once(desk), "started")
            self.assertEqual(desk.failed["reason"], reason, control)
            self.assertFalse(desk.last["ok"])
            self.assertEqual(self.desk_bytes(), good, "a failed run never replaces a good desk.json")
            self.assertIsNotNone(desk.answer)

    def test_exit_2_carries_the_readers_own_reason(self):
        """T950's note (review T951): tools/trade.py exits 2 for a ship it does not know and for a known ship
        with no cargo size, and says which as the first line of its STDOUT (`main`'s `say` writes to stdout;
        its stderr holds the request lines): `names.Unresolved`'s 'no ship matches "<name>"' and '"<name>"
        matches more than one ship: ...', and `run_routes`' 'The cargo size of <name> is not known [game]:
        give it with --scu N.'. The failed note carries the last step's line, scrubbed and cut to
        REASON_MAX; UNKNOWN_SHIP only when stdout has no readable line. Stderr's lines are never the reason."""
        unknown = 'no ship matches "Test Hauler"'
        many = '"Test Hauler" matches more than one ship: Test Hauler Alpha, Test Hauler Beta'
        no_cargo = "The cargo size of Test Hauler is not known [game]: give it with --scu N."
        noisy = "a\x07b\x1b[31m " + "word " * 40
        cases = [(unknown + "\n", unknown), (many + "\n", many), (no_cargo + "\n", no_cargo),
                 ("\n \t \n" + no_cargo + "\nsecond line\n", no_cargo),
                 (noisy, ("ab[31m" + " word" * 40)[:td.REASON_MAX]),
                 ("", td.UNKNOWN_SHIP), (" \n\t\n", td.UNKNOWN_SHIP)]
        desk = self.desk()
        for raw, want in cases:
            step = {"exit": 2, "raw": raw, "requests": 2, "err": "trade.py: error: never the reason"}
            self.control_is(routes_log=step, routes_store=step, routes_none=step)
            self.mono.t += td.GAP_SECONDS + 1
            self.assertEqual(self.run_once(desk), "started")
            self.assertEqual(desk.failed["reason"], want, raw)
            self.assertLessEqual(len(desk.failed["reason"]), td.REASON_MAX)
            self.assertIn(want, self.lines[-1], "the service's log line says the same reason")
        # each step's own line: the run fails on the last step's (--no-start, where only the ship can fail)
        self.control_is(routes_log={"exit": 2, "raw": 'no place matches "Testport Gamma"\n'},
                        routes_store={"exit": 2, "raw": "Where Test Hauler is is not known (the store does not say)\n"},
                        routes_none={"exit": 2, "raw": no_cargo + "\n"})
        self.mono.t += td.GAP_SECONDS + 1
        self.run_once(desk)
        self.assertEqual((desk.failed["reason"], len(self.argvs()) % 3), (no_cargo, 0))

    def test_reader_reason_reads_utf_8_stdout_only(self):
        self.assertEqual(td.reader_reason("no ship matches".encode("utf-8")), "no ship matches")
        for out in (b"\xff\xfeno ship", None, "no ship matches", b"x" * (td.MAX_OUT + 1), b"", b"\x00\x07\n"):
            self.assertIsNone(td.reader_reason(out), out if not isinstance(out, bytes) or len(out) < 99 else "big")

    def test_p8_a_market_failure_costs_the_market_block_only(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json"}, market={"exit": 1, "raw": "boom"})
        desk = self.desk()
        self.run_once(desk)
        self.assertEqual((desk.answer["market"]["obj"], desk.answer["market"]["exit"]), (None, 1))
        self.assertIsNotNone(desk.answer["routes"]["obj"])

    def test_p5_one_at_a_time_and_not_within_30_s(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json", "sleep": 1.5}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.done.clear()
        self.assertEqual(desk.ask("Test Hauler", "Testport Gamma", None), "started")
        self.assertEqual(desk.service_block(True)["state"], "asking")
        self.assertEqual(desk.ask("Test Hauler", "Testport Gamma", None), "busy")
        self.assertTrue(self.done.wait(60))
        desk.thread.join(10)
        self.mono.t += 29
        self.assertEqual(desk.ask("Test Hauler", "Testport Gamma", None), "soon")
        self.mono.t += 2
        self.control_is(routes_log={"exit": 0, "out": "routes.json"}, market={"exit": 0, "out": "market.json"})
        self.assertEqual(self.run_once(desk), "started")
        self.assertEqual(desk.runs, 4)

    def test_p5_a_run_past_its_limit_is_ended(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json", "sleep": 30})
        desk = self.desk(timeouts=(1.0, 1.0))
        t0 = time.monotonic()
        self.run_once(desk)
        self.assertLess(time.monotonic() - t0, 20)
        self.assertEqual(desk.failed["reason"], td.TIMED_OUT)
        self.assertEqual(desk.state, "idle")

    def test_a_ship_that_cannot_go_on_a_command_line_starts_nothing(self):
        self.control_is()
        desk = self.desk()
        self.assertEqual(desk.ask("-rf", "x", None), "no_ship")
        self.assertEqual((desk.runs, self.argvs()), (0, []))

    def test_p9_the_balance_is_in_the_routes_lines_only_and_the_file_as_the_budget_used(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk, balance=7654321)
        lines = self.argvs()
        self.assertEqual([a[0] for a in lines], ["routes", "market"])
        self.assertIn("7654321", lines[0])
        self.assertNotIn("7654321", lines[1], "the market run is sent no budget")
        self.assertEqual(self.desk_bytes().count(b"7654321"), 1, "only as for.budget, the budget the run used")

    def test_a_desk_json_of_another_shape_is_no_answer(self):
        folder = self.dir / "trade"
        folder.mkdir()
        for content in (b"{}", b"[]", b"junk", json.dumps({"schema": 2, "asked": "2026-12-17T07:00:00-08:00"}).encode()):
            (folder / td.DESK_NAME).write_bytes(content)
            self.assertIsNone(td.read_answer(folder))


# ------------------------------------------------------------------------------- the pin

class Pin(unittest.TestCase):
    def answer(self):
        return {"schema": 1, "asked": "2026-12-17T08:00:00-08:00", "routes": {"exit": 0, "obj": td.trim_routes(ROUTES)},
                "market": {"exit": 0, "obj": None}, "for": {}}

    def test_rn2_a_cargodeck_row_copied(self):
        a = self.answer()
        key = a["routes"]["obj"]["cargodeck"]["rows"][1]["key"]
        p = td.pin_record(a, key, T0)
        self.assertEqual((p["source"], p["net"], p["cost"], p["done"]), ("cd", 20002, 128000, {"buy": None, "sell": None}))
        self.assertEqual(p["legs"][0]["buy"], {"place": "Testport Gamma", "system": "Stanton",
                                               "terminal": "stanton/testgamma", "price": 2000, "ts": None,
                                               "src": "Player Scan"})
        self.assertEqual(p["check"]["verdict"], "ok")
        self.assertEqual(td.clean_pin(json.loads(json.dumps(p))), p, "a pin survives state.json as it is")

    def test_rn2_a_circuit_has_four_steps(self):
        a = self.answer()
        p = td.pin_record(a, a["routes"]["obj"]["rows"][1]["key"], T0)
        self.assertEqual(p["done"], {"buy": None, "sell": None, "buy2": None, "sell2": None})
        self.assertEqual((p["source"], p["legs"][1]["sell"]["place"], p["check"]), ("own", "Teststation Alpha / L1", None))

    def test_p10_a_key_no_row_has_is_no_pin(self):
        a = self.answer()
        for k in ("r" + "0" * 24, "x", None, 5, "R" + "a" * 24):
            self.assertIsNone(td.pin_record(a, k, T0))
        self.assertIsNone(td.pin_record(None, "r" + "0" * 24, T0))

    def test_clean_pin_refuses_what_does_not_fit(self):
        for raw in (None, [], {"key": "x"}, {"key": "r" + "0" * 24, "at": "junk", "source": "cd", "legs": [{}]},
                    {"key": "r" + "0" * 24, "at": "2026-12-17T08:00:00-08:00", "source": "cd", "legs": []}):
            self.assertIsNone(td.clean_pin(raw))


class MarkDone(unittest.TestCase):
    def pin(self, circuit=False):
        legs = [{"commodity": "Tin", "load": 60}] + ([{"commodity": "Copper", "load": 60}] if circuit else [])
        done = {"buy": None, "sell": None, **({"buy2": None, "sell2": None} if circuit else {})}
        return {"key": "r" + "1" * 24, "at": td._iso_local(T0), "legs": legs, "done": done}

    @staticmethod
    def trade(t, kind, commodity, result=None):
        return {"t": T0 + t, "kind": "commodity_" + kind, "commodity": commodity, "result": result, "item": "id"}

    def test_rn4_buy_after_the_pin_then_sell_after_the_buy(self):
        pin = self.pin()
        trades = [self.trade(-60, "buy", "Tin"), self.trade(-30, "sell", "Tin"),     # before the pin: nothing
                  self.trade(10, "buy", "Copper"),                                     # another commodity: nothing
                  self.trade(20, "sell", "Tin"),                                       # a sale before the buy: nothing
                  self.trade(30, "buy", "Tin", "Failed"),                              # not counted
                  self.trade(40, "buy", "Tin"), self.trade(50, "buy", "tin")]
        got = td.mark_done(pin, trades)
        self.assertEqual(got["done"], {"buy": td._iso_local(T0 + 40), "sell": None})
        self.assertIsNone(pin["done"]["buy"], "pure: the pin given is not changed")
        got2 = td.mark_done(got, trades + [self.trade(60, "sell", "TIN")])
        self.assertEqual(got2["done"]["sell"], td._iso_local(T0 + 60))
        self.assertIs(td.mark_done(got2, trades), got2, "nothing changed: the same object")

    def test_rn4_nothing_before_the_pin_and_no_commodity_marks_nothing(self):
        pin = self.pin()
        trades = [self.trade(-1, "buy", "Tin"), self.trade(5, "buy", None), self.trade(6, "sell", "Tin")]
        self.assertIs(td.mark_done(pin, trades), pin)

    def test_rn4_a_circuit_in_order(self):
        pin = self.pin(circuit=True)
        trades = [self.trade(5, "buy", "Copper"), self.trade(10, "buy", "Tin"), self.trade(20, "sell", "Tin"),
                  self.trade(30, "buy", "Copper"), self.trade(40, "sell", "Copper")]
        got = td.mark_done(pin, trades)
        self.assertEqual(got["done"], {s: td._iso_local(T0 + t) for s, t in
                                       (("buy", 10), ("sell", 20), ("buy2", 30), ("sell2", 40))})


if __name__ == "__main__":
    unittest.main()
