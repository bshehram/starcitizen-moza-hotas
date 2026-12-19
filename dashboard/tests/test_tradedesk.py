"""Plan T943 stage TD2: the trade desk's own module (scdash/tradedesk.py), without the service.

The command lines (P3, P4, P9), the trim (P7), the run on a thread with a stand-in for the reader (P5, P8),
the row keys (R-N1), the pin's record and its steps from the log (R-N2, R-N4), and the module's imports (P6).
**No test here starts the real tools/trade.py**: every run is `tradedesk_standin.py`, driven by a control
file. All data is invented."""
import ast
import json
import os
import subprocess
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
MARGINS = json.loads((FIXTURE / "margins.json").read_text(encoding="utf-8"))   # M-V8: MG1's expected/margins.json


def margin_secrets(doc):
    """M-V7: what a log line and `service.trade.last` never carry, read from a margins answer: each row's
    commodity, the terminal and place at its two ends, and its margin and prices of four digits or more."""
    out = set()
    for d in doc["divisions"]:
        for r in d["rows"]:
            out |= {r["commodity"], str(int(r["margin"]))}
            for e in (r["buy"], r["sell"]):
                out |= {e["terminal"], e["place"], str(int(e["price"]))}
    return sorted(x for x in out if not x.isdigit() or len(x) >= 4)
MARGINS_TAIL = ["--sort", "scu", "--auto-load", "--stations-only", "--top", "3", "--json"]   # plan T998 M-V3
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

    def run_once(self, desk, ship="Test Hauler", place="Testport Gamma", balance=None, read=None, holds=None,
                 how=None, system=None):
        self.done.clear()
        got = desk.ask(ship, place, balance, read, holds, how, system)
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
        tail = ["--local-budget", "2000000", "--auto-load", "--stations-only", "--systems", "all", "--top", "10",
                "--json"]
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

    def test_p4_a_ship_outside_the_rule_gives_no_routes(self):
        # Plan T998 M-V2 (changed on purpose): no command was None; a run needs no ship now
        for bad in ("-x", "a\nb", "a" * 61, 'Golem"OX', "", None, 7):
            got = td.commands(bad, "Area18", None, "s", python="PY")
            self.assertEqual((got["routes"], got["sell"]), ([], {}), repr(bad))
            self.assertEqual(got["margins"], [(None, ["PY", "-B", "s", "margins"] + MARGINS_TAIL)], repr(bad))

    def test_p9_the_budget_is_a_whole_number_or_nothing(self):
        for bad in (None, 0, -5, 2.5, True, "2000000", 10 ** 13, float("nan")):
            argv = td.commands("Test Hauler", None, bad, "s")["routes"][0][1]
            self.assertNotIn("--local-budget", argv, repr(bad))
        self.assertIn("--local-budget", td.commands("Test Hauler", None, 1, "s")["routes"][0][1])

    def test_t1000_the_balance_is_never_sent_as_the_budget_cargodeck_gets(self):
        # Plan T1000 T1: `--budget` is the reader's flag that also goes to SC CargoDeck; the desk's balance,
        # from the game's telemetry stream, goes only as `--local-budget`, which the reader keeps on this PC.
        got = td.commands("Test Hauler", "Testport Gamma", 1234567, "s", python="PY", holds=[
            {"resource": "r", "commodity": "Gold", "scu": 4}])
        argvs = [a for _h, a in got["routes"]] + list(got["sell"].values()) + [got["market"]]
        self.assertTrue(argvs and all("--budget" not in a for a in argvs), argvs)
        self.assertEqual([a[a.index("--local-budget") + 1] for _h, a in got["routes"]], ["1234567"] * 3)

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


class BalanceHereT1000(unittest.TestCase):
    """Plan T1000 T1: what the reader's --local-budget adds to its answer, kept by name (the counts only: the
    balance itself stays `for.budget`), and a pin of a row the balance cut says its figures are worked out here."""

    def cut(self):
        obj = json.loads(json.dumps(ROUTES))
        cd = obj["cargodeck"]
        cd["local_budget"] = {"budget": 7654321, "capped": 1, "left_out": 3}
        cd["rows"][1].update(cd_rank=1, capped={"scu": 64, "fees": 10, "net_profit": 99999, "profit_per_hour": 5,
                                                "extra": 1})
        cd["rows"][0].update(cd_rank=2, capped=None)
        return obj

    def test_the_new_keys_are_kept_and_the_balance_is_not(self):
        r = td.trim_routes(self.cut())["cargodeck"]
        self.assertEqual(r["local_budget"], {"capped": 1, "left_out": 3})
        self.assertNotIn(b"7654321", json.dumps(r).encode())
        self.assertEqual((r["rows"][0]["cd_rank"], r["rows"][0]["capped"]), (2, None))
        self.assertEqual(r["rows"][1]["capped"], {"scu": 64, "fees": 10, "net_profit": 99999, "profit_per_hour": 5})
        plain = td.trim_routes(ROUTES)["cargodeck"]
        self.assertNotIn("local_budget", plain)
        self.assertTrue(all("capped" not in x and "cd_rank" not in x for x in plain["rows"]))

    def test_a_pin_of_a_cut_row_is_marked_here(self):
        a = {"schema": 1, "asked": "2026-12-17T08:00:00-08:00", "routes": {"exit": 0, "obj": td.trim_routes(self.cut())},
             "market": {"exit": 0, "obj": None}, "for": {}}
        rows = a["routes"]["obj"]["cargodeck"]["rows"]
        cut, whole = td.pin_record(a, rows[1]["key"], T0), td.pin_record(a, rows[0]["key"], T0)
        self.assertIs(cut["here"], True)
        self.assertNotIn("here", whole)
        self.assertEqual(td.clean_pin(json.loads(json.dumps(cut))), cut, "the mark survives state.json")
        own = td.pin_record(a, a["routes"]["obj"]["rows"][0]["key"], T0)
        self.assertNotIn("here", own)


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
                        margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.assertEqual(self.run_once(desk, balance=1500000, read="2026-12-17T07:59:00-08:00"), "started")
        on_disk = json.loads(self.desk_bytes())
        self.assertEqual(on_disk, json.loads(json.dumps(desk.answer)))
        self.assertEqual(on_disk["routes"]["obj"], td.trim_routes(ROUTES))
        self.assertEqual(on_disk["market"]["obj"], td.trim_market(MARKET))
        self.assertEqual(on_disk["for"], {"ship": "Test Hauler", "place": "Testport Gamma", "start_how": "log",
                                          "budget": 1500000, "budget_read": "2026-12-17T07:59:00-08:00",
                                          "ship_how": None, "holds": [], "system": None})
        self.assertEqual((on_disk["schema"], on_disk["sell"]), (3, None), "no group asked: no sell child")
        self.assertEqual(on_disk["margins"], {"exit": 0, "obj": json.loads(json.dumps(td.trim_margins(MARGINS)))})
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
        self.assertEqual((desk.failed["reason"], len(self.argvs()) % 4), (no_cargo, 0))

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
        self.assertEqual(desk.runs, 6, "two runs of routes, margins and market (plan T998: margins in every run)")

    def test_p5_a_run_past_its_limit_is_ended(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json", "sleep": 30})
        desk = self.desk(timeouts=(1.0, 1.0))
        t0 = time.monotonic()
        self.run_once(desk)
        self.assertLess(time.monotonic() - t0, 20)
        self.assertEqual(desk.failed["reason"], td.TIMED_OUT)
        self.assertEqual(desk.state, "idle")

    def test_a_ship_that_cannot_go_on_a_command_line_is_not_sent(self):
        # Plan T998 M-V2 (changed on purpose): it was "no_ship", nothing started; now margins and market run
        self.control_is(margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.assertEqual(self.run_once(desk, ship="-rf", place="x"), "started")
        self.assertEqual(self.argvs(), [["margins"] + MARGINS_TAIL, ["market", "--auto-load", "--stations-only",
                                        "--systems", "all", "--top", "12", "--json", "--offline"]])
        self.assertEqual((desk.answer["routes"], desk.answer["for"]["ship"]), (None, None))

    def test_p9_the_balance_is_in_the_routes_lines_only_and_the_file_as_the_budget_used(self):
        self.control_is(routes_log={"exit": 0, "out": "routes.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk, balance=7654321)
        lines = self.argvs()
        self.assertEqual([a[0] for a in lines], ["routes", "margins", "market"])
        self.assertIn("7654321", lines[0])
        self.assertNotIn("7654321", lines[1], "the margins run is sent no budget (plan T998 M-T4)")
        self.assertNotIn("7654321", lines[2], "the market run is sent no budget")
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


# ------------------------------------------------------------------------------- plan T964 stage SW3: sell

SELL = json.loads((FIXTURE / "sell.json").read_text(encoding="utf-8"))
SELL_TAIL = ["--auto-load", "--stations-only", "--systems", "all", "--top", "6", "--json"]


def group(name="Beryl", scu=62.0, res="res-beryl"):
    return {"resource": res, "commodity": name, "scu": scu}


def lot(lid, t, res="res-beryl", name="Beryl", left=31.0, per=15000.0, place="Testport Alpha"):
    return {"id": lid, "t": t, "resource": res, "commodity": name, "scu": left, "left": left, "per_scu": per,
            "place": place}


class SellCommands(unittest.TestCase):
    def test_p7_the_sell_list_whole_for_one_two_and_four_groups(self):
        base = ["PY", "-B", "S/tools/trade.py", "sell", "--ship", "Test Hauler"]
        gs = [group(), group("Tin", 12.5, "res-tin"), group("Iron", 3, "res-iron"), group("Gold", 1, "res-gold")]
        for n, pairs in ((1, ["--hold", "Beryl=62"]), (2, ["--hold", "Beryl=62", "--hold", "Tin=12.5"]),
                         (4, ["--hold", "Beryl=62", "--hold", "Tin=12.5", "--hold", "Iron=3"])):
            got = td.commands("Test Hauler", "Testport Gamma", 2000000, "S/tools/trade.py", python="PY", holds=gs[:n])
            self.assertEqual(got["sell"], {"log": base + ["--from", "Testport Gamma"] + pairs + SELL_TAIL,
                                           "store": base + pairs + SELL_TAIL,
                                           None: base + ["--no-start"] + pairs + SELL_TAIL}, n)
            self.assertEqual([h for h, _ in got["routes"]], ["log", "store", None])
            self.assertEqual(len(got["holds"]), min(n, 3), "the fourth group is not asked")
            self.assertTrue(all("--budget" not in a for a in got["sell"].values()), "the balance goes to routes only")
        self.assertEqual(td.commands("Test Hauler", None, None, "s")["sell"], {}, "no group: no sell")

    def test_p7_a_group_outside_the_rules_is_not_asked(self):
        for name in ("-x", "--hold", 'Be"ryl', "Be'ryl", "Be\nryl", "a" * 61, "Be=ryl", "", " Beryl", "a\\b", 5, None):
            self.assertEqual(td.asked_holds([group(name)]), [], repr(name))
        for scu in (0, -1, 1e9, float("nan"), float("inf"), "1e9", "62.123", "-1", True, None, "0", 0.001, [62]):
            self.assertEqual(td.asked_holds([group(scu=scu)]), [], repr(scu))
            got = td.commands(None, "Testport Gamma", None, "s", holds=[group(scu=scu)])
            self.assertEqual((got["sell"], got["holds"]), ({}, []), repr(scu))    # plan T998: never None now
        self.assertEqual(td.asked_holds([group(name="Bad\n"), group("Tin")]), [group("Tin", "62")],
                         "a bad group is left off; the next keeps its own place")
        self.assertEqual([td.scu_arg(x) for x in (62, 62.0, 31.25, 0.5, "999999.99", 999999.994)],
                         ["62", "62", "31.25", "0.5", "999999.99", "999999.99"])

    def test_p17_no_ship_sell_without_ship_and_no_routes(self):
        got = td.commands(None, "Testport Gamma", 5000, "S", python="PY", holds=[group()])
        self.assertEqual(got["routes"], [])
        self.assertEqual(got["sell"], {"log": ["PY", "-B", "S", "sell", "--from", "Testport Gamma", "--hold", "Beryl=62"]
                                       + SELL_TAIL})
        got = td.commands("-bad", None, None, "S", python="PY", holds=[group()])
        self.assertEqual(got["sell"], {None: ["PY", "-B", "S", "sell", "--no-start", "--hold", "Beryl=62"] + SELL_TAIL})
        got = td.commands(None, "Testport Gamma", 5000, "S", python="PY")      # plan T998 M-V2: was None
        self.assertEqual((got["routes"], got["sell"], [a for _s, a in got["margins"]]),
                         ([], {}, [["PY", "-B", "S", "margins"] + MARGINS_TAIL]), "no ship and no group: margins")

    def test_mv9_the_ship_less_sell_lists(self):
        """Plan T998 M-V9: `sell_no_ship` is the list of (start_how, argv) a ship-less sell walks, `--from <place>`
        first with a safe place, then `--no-start`; never `--ship`, a budget or a system; [] with no group. `sell`
        is what it was: with a ship one list a start, with none one list, `sell_no_ship`'s first."""
        base, pairs = ["PY", "-B", "S", "sell"], ["--hold", "Beryl=62"]
        lists = []
        for ship in ("Test Hauler", None, "-bad"):
            got = td.commands(ship, "Testport Gamma", 2000000, "S", python="PY", holds=[group()], system="Stanton")
            self.assertEqual(got["sell_no_ship"], [("log", base + ["--from", "Testport Gamma"] + pairs + SELL_TAIL),
                                                   (None, base + ["--no-start"] + pairs + SELL_TAIL)], ship)
            lists += [a for _h, a in got["sell_no_ship"]]
            for place in (None, "-x", 'Area"18', "a" * 61):        # no safe place: `--no-start` alone
                got = td.commands(ship, place, 2000000, "S", python="PY", holds=[group()], system="Stanton")
                self.assertEqual(got["sell_no_ship"], [(None, base + ["--no-start"] + pairs + SELL_TAIL)], (ship, place))
                lists += [a for _h, a in got["sell_no_ship"]]
            for holds in (None, [], [group(scu=0)], [group("Be=ryl")]):   # no group asked: no sell of either kind
                got = td.commands(ship, "Testport Gamma", 2000000, "S", python="PY", holds=holds)
                self.assertEqual((got["sell"], got["sell_no_ship"]), ({}, []), (ship, holds))
        self.assertEqual(len(lists), 18)
        for a in lists:     # no option of a ship, a budget or a system as a whole argument; `--systems` is another
            self.assertFalse({"--ship", "--budget", "--local-budget", "--system"} & set(a), a)
            self.assertIn("--systems", a)
            self.assertFalse({"Test Hauler", "2000000", "Stanton"} & set(a), a)
        own = base + ["--ship", "Test Hauler"]
        got = td.commands("Test Hauler", "Testport Gamma", 2000000, "S", python="PY", holds=[group()], system="Stanton")
        self.assertEqual(got["sell"], {"log": own + ["--from", "Testport Gamma"] + pairs + SELL_TAIL,
                                       "store": own + pairs + SELL_TAIL,
                                       None: own + ["--no-start"] + pairs + SELL_TAIL}, "with a ship as it was")
        for place in ("Testport Gamma", None):
            got = td.commands(None, place, 5000, "S", python="PY", holds=[group()])
            self.assertEqual(list(got["sell"].items()), [got["sell_no_ship"][0]], "with no ship as it was: %s" % place)

    def test_hv2_hold_groups(self):
        hold = {"lots": [lot("h1", 300.0, left=10.0, per=100.0), lot("h2", 200.0, res="res-tin", name="Tin", left=50.0,
                                                                     per=100.0),
                         lot("h3", 100.0, left=20.0, per=100.0), lot("h4", 50.0, res="res-x", name="?", left=9.0),
                         lot("h5", 40.0, res="res-y", name="Iron", left=5.0, per=None), "junk",
                         lot("h6", 30.0, res="res-z", name="Gold", left=0.0)]}
        got = td.hold_groups(hold)
        self.assertEqual([(g["commodity"], g["scu"], g["paid"], g["newest"]["id"], g["ids"]) for g in got],
                         [("Tin", 50.0, 5000.0, "h2", ["h2"]), ("Beryl", 30.0, 3000.0, "h1", ["h1", "h3"]),
                          ("Iron", 5.0, None, "h5", ["h5"])], "by what was paid for what is left; '?' and empty out")
        for bad in (None, {}, {"lots": "x"}, 5):
            self.assertEqual(td.hold_groups(bad), [])


class SellTrim(unittest.TestCase):
    def test_hv4_the_keys_are_kept_by_name(self):
        got = td.trim_sell(SELL)
        self.assertNotIn("sources", got)
        self.assertNotIn("time_model", got)
        h = got["holds"][0]
        self.assertEqual(sorted(h), ["cargodeck", "commodity", "illegal", "key", "left_out", "passed", "rows", "scu"])
        self.assertEqual([r["rank"] for r in h["cargodeck"]["rows"]], [1, 2, 3, 4, 5, 6])
        row = h["cargodeck"]["rows"][1]
        self.assertEqual((row["origins"], row["stock"], row["verdict"]),
                         (["UEX", "scan"], {"level": 4, "name": "medium", "src": "scan", "age_h": 0.9}, "ok"))
        self.assertEqual(h["cargodeck"]["rows"][2]["detail"], "ours 16,000")
        self.assertEqual(h["rows"][0]["key"], h["cargodeck"]["rows"][1]["key"], "the same terminal, the same key")
        self.assertEqual(td.trim_sell(json.loads(json.dumps(got))), got, "trimmed twice, the same")
        for bad in (None, [], "x", {"holds": "x"}, {"rows": []}):
            self.assertIsNone(td.trim_sell(bad), repr(bad))

    def test_p10_hostile_rows_and_stock(self):
        obj = json.loads(json.dumps(SELL))
        r = obj["holds"][0]["cargodeck"]["rows"][0]
        r.update(place="x" * 500 + "\x1b[31m", price=float("nan"), minutes=True, evil={"a": 1},
                 notes=["n1", "n2", "n3", "n4", "n5"], origins=["UEX", "SCTT", "scan", "x"], ours={"flags": list("abcde")})
        own = obj["holds"][0]["rows"][0]
        del own["stock"]
        obj["holds"] = obj["holds"] * 4
        got = td.trim_sell(obj)
        row = got["holds"][0]["cargodeck"]["rows"][0]
        self.assertEqual((len(row["place"]), row["price"], row["minutes"], "evil" in row), (60, None, None, False))
        self.assertEqual((len(row["notes"]), len(row["origins"]), len(row["ours"]["flags"])), (4, 3, 4))
        self.assertIsNone(got["holds"][0]["rows"][0]["stock"], "no stock (a reader older than SW1b): null")
        self.assertEqual(len(got["holds"]), 3)
        for level in (0, 8, 2.5, "3", True, None, float("nan"), 10 ** 400):
            self.assertIsNone(td.stock({"level": level, "name": "empty", "src": "UEX", "age_h": 1.0}), repr(level))
        self.assertEqual(td.stock({"level": 2.0, "name": "low\n", "src": "scan", "age_h": "x", "more": 1}),
                         {"level": 2, "name": "low", "src": "scan", "age_h": None})
        for bad in ("empty", 1, [1], None):
            self.assertIsNone(td.stock(bad))

    def test_hv4_the_best_rows_are_kept_past_six(self):
        obj = json.loads(json.dumps(SELL))
        cd = obj["holds"][0]["cargodeck"]
        cd["rows"] = [dict(cd["rows"][0], rank=i, terminal="t/%d" % i) for i in range(1, 11)]
        obj["holds"][0]["rows"] = [dict(obj["holds"][0]["rows"][0], rank=i) for i in range(1, 9)]
        for best, single, ranks in ((9, 10, [1, 2, 3, 4, 5, 6, 9, 10]), (2, 10, [1, 2, 3, 4, 5, 6, 10]),
                                    (None, 7, [1, 2, 3, 4, 5, 6, 7]), (True, "8", [1, 2, 3, 4, 5, 6])):
            cd.update(best_confirmed=best, best_single=single)
            got = td.trim_sell(obj)["holds"][0]
            self.assertEqual([r["rank"] for r in got["cargodeck"]["rows"]], ranks, (best, single))
            self.assertEqual(len(got["rows"]), 6)

    def test_hn1_sell_keys(self):
        a = td.sell_key("Beryl", {"terminal": "pyro/x", "place": "X"})
        self.assertRegex(a, r"^r[0-9a-f]{24}$")
        self.assertEqual(a, td.sell_key("beryl", {"terminal": "pyro/x", "place": "Y"}))
        self.assertNotEqual(a, td.sell_key("Tin", {"terminal": "pyro/x"}))
        self.assertNotEqual(a, td.sell_key("Beryl", {"terminal": "pyro/y"}))
        self.assertEqual(td.sell_key("Beryl", {"place": "X", "system": "Pyro"}),
                         td.sell_key("Beryl", {"terminal": None, "place": "x", "system": "pyro"}))
        self.assertNotEqual(a, td.row_key("cd", [{"commodity": "Beryl", "sell": {"terminal": "pyro/x"}}], False))


GOOD_SELL = dict(routes_log={"exit": 0, "out": "routes.json", "requests": 3}, sell={"exit": 0, "out": "sell.json"},
                 market={"exit": 0, "out": "market.json"})


class SellRun(StandIn):
    def test_the_three_children_in_order_and_schema_2(self):
        self.control_is(**GOOD_SELL)
        desk = self.desk()
        self.assertEqual(self.run_once(desk, holds=[group()], how="aboard"), "started")
        kinds = [a[0] for a in self.argvs()]
        self.assertEqual(kinds, ["routes", "sell", "margins", "market"])
        self.assertEqual(self.argvs()[1], ["sell", "--ship", "Test Hauler", "--from", "Testport Gamma", "--hold",
                                           "Beryl=62"] + SELL_TAIL)
        on_disk = json.loads(self.desk_bytes())
        self.assertEqual(on_disk["schema"], 3)
        self.assertEqual(on_disk["for"]["holds"], [{"resource": "res-beryl", "commodity": "Beryl", "scu": 62.0}])
        self.assertEqual(on_disk["for"]["ship_how"], "aboard")
        self.assertEqual(on_disk["sell"], {"exit": 0, "obj": json.loads(json.dumps(td.trim_sell(SELL)))})
        self.assertEqual(td.read_answer(self.dir / "trade"), on_disk, "schema 3 written and read back")
        self.assertEqual((desk.last["sell_exit"], desk.last["groups"], desk.last["ship_how"], desk.last["children"]),
                         (0, 1, "aboard", ["routes", "sell", "margins", "market"]))

    def test_the_sell_sends_the_start_routes_ended_up_with(self):
        self.control_is(routes_store={"exit": 0, "out": "routes.json"}, sell={"exit": 4, "out": "sell.json"},
                        market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk, holds=[group()])
        self.assertEqual(self.argvs()[2], ["sell", "--ship", "Test Hauler", "--hold", "Beryl=62"] + SELL_TAIL)
        self.assertEqual(desk.answer["sell"]["exit"], 4, "exit 4 with a readable object is the answer")
        self.assertIsNotNone(desk.answer["sell"]["obj"])

    def test_p9_a_sell_child_that_fails_never_fails_the_run(self):
        ends = [({"exit": 2, "raw": "--hold Beryl: no commodity matches\n"}, "--hold Beryl: no commodity matches"),
                ({"exit": 2}, td.FAILED % 2), ({"exit": 3}, td.NO_DATA), ({"exit": 1}, td.FAILED % 1),
                ({"exit": 0, "raw": "not json"}, td.UNREADABLE), ({"exit": 0, "raw": "[1]"}, td.UNREADABLE),
                ({"exit": 0, "raw": "{\"holds\": 5}"}, td.UNREADABLE),
                ({"exit": 0, "out": "sell.json", "sleep": 4}, td.SELL_TIMED_OUT)]
        for step, reason in ends:
            self.mono.t += 100
            self.control_is(**dict(GOOD_SELL, sell=step))
            desk = self.desk(timeouts=(20.0, 20.0, 1.5))
            self.assertEqual(self.run_once(desk, holds=[group()]), "started")
            a = desk.answer
            self.assertIsNotNone(a, step)
            self.assertEqual(a["routes"]["obj"], td.trim_routes(ROUTES), step)
            self.assertEqual(a["market"]["obj"], td.trim_market(MARKET), step)
            self.assertEqual((a["sell"]["obj"], a["sell"]["reason"]), (None, reason), step)
            self.assertEqual(json.loads(self.desk_bytes()), json.loads(json.dumps(a)), "the good run is written")
            self.assertTrue(desk.last["ok"])

    def test_p17_no_ship_runs_sell_and_market_only(self):
        self.control_is(**GOOD_SELL)
        desk = self.desk()
        self.assertEqual(self.run_once(desk, ship=None, holds=[group()], how="aboard"), "started")
        self.assertEqual(self.argvs(), [["sell", "--from", "Testport Gamma", "--hold", "Beryl=62"] + SELL_TAIL,
                                        ["margins"] + MARGINS_TAIL,
                                        ["market", "--auto-load", "--stations-only", "--systems", "all", "--top", "12",
                                         "--json", "--offline"]])
        a = json.loads(self.desk_bytes())
        self.assertEqual((a["routes"], a["for"]["ship"], a["for"]["ship_how"], a["for"]["start_how"]),
                         (None, None, None, "log"))
        self.assertEqual(td.read_answer(self.dir / "trade"), a, "a run with no ship is read back")
        self.assertEqual(desk.last["children"], ["sell", "margins", "market"])
        good = self.desk_bytes()
        self.mono.t += 100
        self.control_is(**dict(GOOD_SELL, sell={"exit": 3}))
        self.run_once(desk, ship=None, holds=[group()])
        self.assertEqual(desk.failed["reason"], td.NO_DATA, "no ship and no sell answer: a failed run")
        self.assertEqual(self.desk_bytes(), good, "a failed run never replaces a good file")
        self.mono.t += 100                     # plan T998 M-V2 (changed on purpose): was "no_ship", nothing run
        self.assertEqual(self.run_once(desk, ship=None, holds=[]), "started")
        self.assertEqual((desk.last["children"], desk.failed["reason"]), (["margins"], td.FAILED % 2),
                         "margins alone, and it did not answer: a failed run")
        self.assertEqual(self.desk_bytes(), good)

    def test_hv7_the_log_line_and_last_carry_no_name_amount_or_price(self):
        self.control_is(**GOOD_SELL)
        desk = self.desk()
        self.run_once(desk, holds=[group(), group("Tin", 7.5, "res-tin")], how="on the kiosk")
        line = next(x for x in self.lines if "a run for" in x)
        self.assertIn("ship on the kiosk, 2 group(s), children routes+sell+margins+market, sell exit 0", line)
        for secret in ("Beryl", "Tin", "62", "7.5", "18900", "20000"):
            self.assertNotIn(secret, line + json.dumps(desk.service_block(True)))

    def test_hv5_schema_1_is_read_and_other_shapes_are_not(self):
        self.control_is(**GOOD_SELL)
        desk = self.desk()
        self.run_once(desk, holds=[group()])
        two = json.loads(self.desk_bytes())
        one = {k: v for k, v in two.items() if k != "sell"}
        one.update(schema=1, **{"for": {k: v for k, v in two["for"].items() if k not in ("holds", "ship_how")}})
        got = td.clean_answer(one)
        self.assertEqual((got["schema"], got["for"]["holds"], got["for"]["ship_how"], got["sell"]), (3, [], None, None))
        self.assertEqual(got["routes"], two["routes"])
        self.assertIsNone(td.clean_answer(dict(one, routes=None)), "schema 1 has no run without routes")
        self.assertIsNone(td.clean_answer(dict(two, routes=None, sell=None)))
        self.assertIsNone(td.clean_answer(dict(two, routes=None, sell={"exit": 2, "obj": None, "reason": "x"})))
        for schema in (4, 0, True, "3", None):    # plan T998 M-V6: 3 is read now
            self.assertIsNone(td.clean_answer(dict(two, schema=schema)), repr(schema))


class SellPin(unittest.TestCase):
    def answer(self):
        return td.clean_answer({"schema": 2, "asked": "2026-12-17T18:14:00-08:00",
                                "for": {"holds": [{"resource": "res-beryl", "commodity": "Beryl", "scu": 62.0}]},
                                "routes": None, "sell": {"exit": 0, "obj": SELL}, "market": None})

    def test_hn2_a_sell_row_pinned_opens_on_its_sell_step(self):
        a = self.answer()
        row = a["sell"]["obj"]["holds"][0]["cargodeck"]["rows"][1]
        groups = td.hold_groups({"lots": [lot("h1", T0 - 600, left=40.0, per=15000.0, place="Testport Alpha"),
                                          lot("h2", T0 - 3600, left=22.0, per=16000.0, place="Testport Beta")]})
        rec = td.pin_record(a, row["key"], T0, groups)
        self.assertEqual((rec["source"], rec["key"], rec["asked"]), ("sell", row["key"], a["asked"]))
        leg = rec["legs"][0]
        paid = 40.0 * 15000.0 + 22.0 * 16000.0
        self.assertEqual((leg["commodity"], leg["load"], leg["buy"]["price"], leg["buy"]["src"], leg["buy"]["place"]),
                         ("Beryl", 62.0, paid / 62.0, "log", "Testport Alpha"))
        self.assertEqual(td._epoch(leg["buy"]["ts"]), T0 - 600, "the newest lot's buy time")
        self.assertEqual(leg["sell"]["terminal"], row["terminal"])
        self.assertEqual((rec["done"]["buy"], rec["done"]["sell"]), (leg["buy"]["ts"], None))
        self.assertAlmostEqual(rec["net"], 62.0 * row["price"] - paid, places=1)
        self.assertEqual((rec["cost"], rec["check"]["verdict"]), (paid, "ok"))
        self.assertEqual(td.clean_pin(json.loads(json.dumps(rec))), json.loads(json.dumps(rec)), "kept as saved")
        sale = {"kind": "commodity_sell", "commodity": "Beryl", "result": None}
        self.assertIs(td.mark_done(rec, [dict(sale, t=T0 - 900)]), rec, "a sale before the buy marks nothing")
        done = td.mark_done(rec, [dict(sale, t=T0 + 60)])["done"]
        self.assertEqual(td._epoch(done["sell"]), T0 + 60, "the next counted sale marks the sell step")

    def test_hn2_no_group_no_pin_and_route_pins_unchanged(self):
        a = self.answer()
        key = a["sell"]["obj"]["holds"][0]["rows"][0]["key"]
        self.assertIsNone(td.pin_record(a, key, T0, []), "the load is no longer in the hold")
        self.assertIsNone(td.pin_record(a, key, T0, td.hold_groups({"lots": [lot("h1", T0, res="res-tin", name="Tin")]})))
        self.assertIsNone(td.pin_record(a, "r" + "0" * 24, T0, td.hold_groups({"lots": [lot("h1", T0)]})))

# ------------------------------------------------------------------------------- the best margins (plan T998 MG2)

GOOD_M = {"routes:log": {"exit": 0, "out": "routes.json", "requests": 3}, "sell": {"exit": 0, "out": "sell.json"},
          "margins": {"exit": 0, "out": "margins.json"}, "market": {"exit": 0, "out": "market.json"}}


class MarginCommands(unittest.TestCase):
    def test_mv1_mv3_the_margins_lists_with_and_without_a_system(self):
        base = ["PY", "-B", "S", "margins"]
        got = td.commands(None, None, 5000, "S", python="PY", system="Pyro")
        self.assertEqual(got["margins"], [("Pyro", base + ["--system", "Pyro"] + MARGINS_TAIL),
                                          (None, base + MARGINS_TAIL)])
        self.assertTrue(all("5000" not in a and "--budget" not in a for _s, a in got["margins"]), "no balance")
        for bad in ("-x", "--system", 'Py"ro', "Py'ro", "Py\\ro", "a\nb", "", " Pyro", "a" * 61, None, 5, ["Pyro"]):
            got = td.commands("Test Hauler", None, None, "S", python="PY", system=bad)
            self.assertEqual(got["margins"], [(None, base + MARGINS_TAIL)], repr(bad))

    def test_mv3_the_three_constants(self):
        self.assertEqual((td.MARGIN_TOP, td.MARGIN_SORT, td.MARGIN_CD), (3, "scu", True), "the user's answers, Dec 18")
        with mock.patch.object(td, "MARGIN_CD", False), mock.patch.object(td, "MARGIN_SORT", "pct"), \
                mock.patch.object(td, "MARGIN_TOP", 2):
            argv = td.commands(None, None, None, "S", python="PY")["margins"][0][1]
        self.assertEqual(argv, ["PY", "-B", "S", "margins", "--sort", "pct", "--auto-load", "--stations-only", "--top",
                                "2", "--no-cd", "--json"])


class MarginTrim(unittest.TestCase):
    def test_mv5_the_keys_are_kept_by_name(self):
        t = td.trim_margins(MARGINS)
        self.assertEqual(sorted(t), ["command", "divisions", "generated_utc", "options", "system", "warnings"])
        self.assertGreater(len(MARGINS["options"]), 2, "the file has options the trim drops")
        self.assertEqual((t["system"], t["options"]),
                         (MARGINS["system"], {"sort": MARGINS["options"]["sort"], "top": MARGINS["options"]["top"]}))
        self.assertEqual([d["key"] for d in t["divisions"]], ["within", "out"])
        w, out = t["divisions"]
        self.assertEqual(sorted(w), ["cargodeck", "from", "key", "left_out", "rows", "to", "totals"])
        row, src = w["rows"][0], MARGINS["divisions"][0]["rows"][0]
        self.assertEqual(sorted(row), sorted(list(td._MARGIN_ROW) + ["key"]))
        self.assertTrue(src["buy"]["others"], "the file's end has `others`")
        self.assertNotIn("others", row["buy"])
        self.assertEqual((row["buy"]["stock"], row["sell"]["stock"], row["cd"]),
                         (src["buy"]["stock"], src["sell"]["stock"], src["cd"]))
        self.assertTrue(row["buy"]["stock"] and row["cd"])
        out_src = MARGINS["divisions"][1]["rows"][0]
        self.assertEqual((out["rows"][0]["via"], out["rows"][0]["jumps"]), (out_src["via"], out_src["jumps"]))
        self.assertTrue(out_src["via"])
        nulls = json.loads(json.dumps(MARGINS))                        # the file has no null path nor stock
        nulls["divisions"][1]["rows"][-1].update(via=None, jumps=None)
        nulls["divisions"][0]["rows"][0]["sell"]["stock"] = None
        tn = td.trim_margins(nulls)
        last = tn["divisions"][1]["rows"][-1]
        self.assertEqual((last["via"], last["jumps"], tn["divisions"][0]["rows"][0]["sell"]["stock"]), (None, None, None),
                         "no path and no stock stay null")
        self.assertEqual(sorted(w["left_out"]), sorted(["illegal", "unknown_legality", "unconfirmed", "no_stock",
                                                        "manual_load", "not_station"]))
        self.assertEqual(sorted(w["cargodeck"]), ["above", "above_more", "asks", "state"])
        self.assertEqual(td.trim_margins(json.loads(json.dumps(t))), t, "trimmed again: the same")

    def test_mv5_at_most_four_asks(self):
        """M-V5: a division's `cargodeck.asks`, at most 4, the first ones in the reader's order (review T1016,
        its mutation D17: a cap of 5 passed every test)."""
        many = json.loads(json.dumps(MARGINS))
        cd = many["divisions"][1]["cargodeck"]
        cd["asks"] = [dict(cd["asks"][0], to=f"System {i}") for i in range(6)]
        got = td.trim_margins(many)["divisions"][1]["cargodeck"]["asks"]
        self.assertEqual([a["to"] for a in got], [f"System {i}" for i in range(4)])
        cd["asks"] = cd["asks"][:4]
        self.assertEqual(len(td.trim_margins(many)["divisions"][1]["cargodeck"]["asks"]), 4, "four are all kept")
        self.assertEqual(td.MAX_ASKS, 4)

    def test_p10_a_hostile_answer(self):
        bad = json.loads(json.dumps(MARGINS))
        w = bad["divisions"][0]
        w["rows"][0].update(extra="x", commodity="C" * 500, margin=float("nan"), margin_pct=True, more_buyers=None)
        w["rows"][0]["buy"]["price"] = False
        w["rows"] += [dict(w["rows"][1]) for _ in range(6)]                       # nine rows
        w["surprise"], bad["secret"] = {"a": 1}, "x"
        w["cargodeck"]["above"] = [dict(w["cargodeck"]["above"][0], rank=i) for i in range(5)]
        w["cargodeck"]["above_more"] = 2
        t = td.trim_margins(bad)
        r = t["divisions"][0]["rows"][0]
        self.assertEqual((len(r["commodity"]), r["margin"], r["margin_pct"], r["buy"]["price"], r["more_buyers"]),
                         (60, None, None, None, None))
        self.assertNotIn("extra", r)
        self.assertNotIn("secret", t)
        self.assertNotIn("surprise", t["divisions"][0])
        self.assertEqual(len(t["divisions"][0]["rows"]), 3)
        cd = t["divisions"][0]["cargodeck"]
        self.assertEqual((len(cd["above"]), cd["above_more"]), (3, 4), "the reader's 2 and the 2 the trim cut")
        self.assertEqual(td.trim_margins(dict(bad, divisions=[dict(bad["divisions"][0], cargodeck=dict(
            w["cargodeck"], above_more=None)), bad["divisions"][1]]))["divisions"][0]["cargodeck"]["above_more"], 2)
        third = dict(bad, divisions=bad["divisions"] + [dict(bad["divisions"][1], key="other")])
        for obj in (third, dict(bad, divisions=bad["divisions"][::-1]), dict(bad, divisions=bad["divisions"][:1]),
                    dict(bad, divisions="x"), dict(bad, divisions=[bad["divisions"][0], 5]), [], None, {"rows": []}):
            self.assertIsNone(td.trim_margins(obj))


class MarginPin(unittest.TestCase):
    def answer(self):
        return td.clean_answer({"schema": 3, "asked": "2026-12-18T10:05:00-08:00", "for": {"system": "Pyro"},
                                "routes": None, "sell": None, "margins": {"exit": 0, "obj": MARGINS}, "market": None})

    def test_mn1_a_margin_rows_key(self):
        a = self.answer()
        rows = [r for d in a["margins"]["obj"]["divisions"] for r in d["rows"]]
        keys = [r["key"] for r in rows]
        self.assertTrue(all(td.KEY_RE.fullmatch(k) for k in keys))
        self.assertEqual(len(set(keys)), sum(len(d["rows"]) for d in MARGINS["divisions"]))
        self.assertEqual(td.trim_margins(MARGINS)["divisions"][0]["rows"][0]["key"], keys[0], "stable")
        r = rows[0]
        self.assertNotEqual(r["commodity"], r["commodity"].upper())
        self.assertEqual(td.margin_key(dict(r, commodity=r["commodity"].upper())), r["key"], "letter case aside")
        other = next(x for x in rows if x["sell"]["terminal"] != r["sell"]["terminal"])
        self.assertNotEqual(td.margin_key(dict(r, sell=other["sell"])), r["key"])
        self.assertNotEqual(td.row_key("cd", [r], False), r["key"])
        self.assertNotEqual(td.sell_key(r["commodity"], r["sell"]), r["key"])
        bare = {"commodity": "Testium", "buy": {"place": "Teststation Alpha", "system": "Pyro"},
                "sell": {"place": "Teststation Beta", "system": "PYRO"}}
        self.assertEqual(td.margin_key(bare), td.margin_key(dict(bare, buy={"place": "teststation alpha",
                                                                             "system": "pyro"})))

    def test_mn1_the_digest_is_r_n1s_with_the_kind_margin(self):
        """M-N1: a digest of the kind "margin", the commodity and the two terminals with their systems, never a
        route's or a CargoDeck row's over the same ends (review T1016, its mutation D15: the kind "route" passed)."""
        rows = [r for d in MARGINS["divisions"] for r in d["rows"]]
        for r in rows:
            self.assertTrue(r["buy"]["terminal"] and r["sell"]["terminal"])
            for kind in ("route", "cd", "margin"):
                self.assertNotEqual(td.margin_key(r), td.row_key(kind, [r], False), kind)

    def test_mn1_two_terminals_of_one_name_in_two_systems(self):
        """T1023's finding: Pyro and Nyx each have a Stanton Gateway; the same commodity there and one other
        end are two trades with two keys."""
        a = {"commodity": "Testium", "buy": {"terminal": "Teststation Gateway / Shop", "system": "Pyro"},
             "sell": {"terminal": "Teststation Beta / TDD", "system": "Stanton"}}
        b = dict(a, buy=dict(a["buy"], system="Nyx"))
        self.assertNotEqual(td.margin_key(a), td.margin_key(b))
        self.assertEqual(td.margin_key(a), td.margin_key(dict(a, buy=dict(a["buy"], system="PYRO"))))

    def test_mn2_the_pin_record_and_mark_done(self):
        a = self.answer()
        row = a["margins"]["obj"]["divisions"][1]["rows"][0]
        src = MARGINS["divisions"][1]["rows"][0]                      # an out row: its two ends in two systems
        self.assertNotEqual(src["buy"]["system"], src["sell"]["system"])
        rec = td.pin_record(a, row["key"], T0)
        self.assertEqual((rec["source"], rec["per_scu"], rec["net"], rec["minutes"], rec["per_hour"], rec["cost"]),
                         ("margins", src["margin"], None, None, None, None))
        leg = rec["legs"][0]
        self.assertEqual((leg["commodity"], leg["load"], leg["buy"]["place"], leg["buy"]["terminal"],
                          leg["sell"]["system"], leg["sell"]["price"], leg["sell"]["src"], leg["sell"]["ts"]),
                         (src["commodity"], None, src["buy"]["place"], src["buy"]["terminal"], src["sell"]["system"],
                          src["sell"]["price"], src["sell"]["src"], src["sell"]["ts_utc"]))
        self.assertEqual(rec["done"], {"buy": None, "sell": None})
        self.assertEqual(td.clean_pin(json.loads(json.dumps(rec))), json.loads(json.dumps(rec)), "kept as saved")
        buy = {"kind": "commodity_buy", "commodity": src["commodity"], "result": None}
        sale = dict(buy, kind="commodity_sell")
        done = td.mark_done(rec, [dict(sale, t=T0 + 30), dict(buy, t=T0 + 60), dict(sale, t=T0 + 120)])["done"]
        self.assertEqual((td._epoch(done["buy"]), td._epoch(done["sell"])), (T0 + 60, T0 + 120))
        self.assertIsNone(td.pin_record(a, "r" + "0" * 24, T0))


class FenceMV8(unittest.TestCase):
    def test_the_standins_margins_answer_is_mg1s_output(self):
        """M-V8: the stand-in answers `margins` from a copy of MG1's `tools/trade_fixture/expected/margins.json`
        (the reader's own output on its invented fixture), the same bytes but line endings (review T1016, finding
        1: MG2's own invented file was still in its place)."""
        mg1 = HERE.parent.parent / "tools" / "trade_fixture" / "expected" / "margins.json"
        ours = FIXTURE / "margins.json"
        self.assertEqual(ours.read_bytes().replace(b"\r\n", b"\n"), mg1.read_bytes().replace(b"\r\n", b"\n"))
        self.assertEqual(MARGINS["command"], "margins")


class MarginRun(StandIn):
    def test_p7_the_system_sent_and_the_retry_without_it(self):
        desk = self.desk()
        self.control_is(**{"routes:log": GOOD_M["routes:log"], "market": GOOD_M["market"],
                           "margins:system": GOOD_M["margins"]})
        self.run_once(desk, system="Pyro")
        ms = [a for a in self.argvs() if a[0] == "margins"]
        self.assertEqual(ms, [["margins", "--system", "Pyro"] + MARGINS_TAIL])
        self.assertEqual((desk.answer["for"]["system"], desk.last["system"], desk.last["margins_exit"]), ("Pyro", "Pyro", 0))
        self.assertIn("margins exit 0, system Pyro", self.lines[-1])
        self.argv_log.unlink()
        self.mono.t += 100
        self.control_is(**{"routes:log": GOOD_M["routes:log"], "market": GOOD_M["market"],
                           "margins:system": {"exit": 2, "raw": "unknown system Pyro\n"}, "margins:any": GOOD_M["margins"]})
        self.run_once(desk, system="Pyro")
        self.assertEqual([a for a in self.argvs() if a[0] == "margins"],
                         [["margins", "--system", "Pyro"] + MARGINS_TAIL, ["margins"] + MARGINS_TAIL])
        self.assertEqual((desk.answer["for"]["system"], desk.answer["margins"]["exit"], desk.last["system"]), (None, 0, None))
        self.assertIn("margins exit 2>0, system Pyro>-", self.lines[-1])
        self.argv_log.unlink()
        self.mono.t += 100                     # an exit other than 2 is not asked again
        self.control_is(**{"routes:log": GOOD_M["routes:log"], "market": GOOD_M["market"],
                           "margins:system": {"exit": 3}, "margins:any": GOOD_M["margins"]})
        self.run_once(desk, system="Pyro")
        self.assertEqual(len([a for a in self.argvs() if a[0] == "margins"]), 1)
        self.assertEqual(desk.answer["margins"], {"exit": 3, "reason": td.NO_DATA})
        self.argv_log.unlink()
        self.mono.t += 100                     # an unsafe system is never sent
        self.run_once(desk, system="--rm")
        self.assertEqual([a for a in self.argvs() if a[0] == "margins"], [["margins"] + MARGINS_TAIL])

    def test_p9_the_mv4_table(self):
        """Each of routes, sell, margins answered (A), failed (F) or not run (-): the run is kept, or fails and
        leaves the good desk.json (plan T998 M-V4; the table is in dashboard/CLAUDE.md)."""
        r_ok, r_fail, r_unknown = {"exit": 0, "out": "routes.json"}, {"exit": 3}, {"exit": 2}
        s_ok, s_fail = {"exit": 0, "out": "sell.json"}, {"exit": 1}
        m_ok, m_fail, m_four = {"exit": 0, "out": "margins.json"}, {"exit": 3}, {"exit": 4, "out": "margins.json"}
        m_bad = {"exit": 0, "raw": json.dumps({"divisions": [{"key": "out"}, {"key": "within"}]})}
        ship, none = "Test Hauler", None
        cases = [  # (ship, routes, sell or None for no hold, margins, kept, reason or what the answer holds)
            (ship, r_ok, None, m_fail, True, {"margins": {"exit": 3, "reason": td.NO_DATA}}),
            (ship, r_fail, s_ok, m_fail, True, {"routes": {"exit": 3, "reason": td.NO_DATA}}),
            (ship, r_fail, None, m_ok, True, {"routes": {"exit": 3, "reason": td.NO_DATA}, "sell": None}),
            (ship, r_unknown, s_fail, m_ok, True, {"routes": {"exit": 2, "reason": td.UNKNOWN_SHIP}}),
            (ship, r_fail, s_fail, m_fail, False, td.NO_DATA),
            (ship, r_unknown, None, m_bad, False, td.UNKNOWN_SHIP),
            # plan T998 M-V9: after a refused ship the sell goes out without it, and its answer keeps the run
            (ship, r_unknown, s_ok, m_fail, True, {"routes": {"exit": 2, "reason": td.UNKNOWN_SHIP}, "sell": {"exit": 0},
                                                   "for": {"ship": "Test Hauler", "start_how": "log"}}),
            (ship, r_unknown, s_fail, m_fail, False, td.UNKNOWN_SHIP),
            (ship, r_ok, None, m_four, True, {"margins": {"exit": 4}}),
            (none, None, s_ok, m_fail, True, {"routes": None}),
            (none, None, None, m_ok, True, {"routes": None, "sell": None}),
            (none, None, s_fail, m_ok, True, {"routes": None}),
            (none, None, s_fail, m_fail, False, td.FAILED % 1),
            (none, None, None, m_fail, False, td.NO_DATA),
            (none, None, None, m_bad, False, td.UNREADABLE)]
        desk = self.desk()
        self.control_is(**GOOD_M)
        self.run_once(desk)
        good = self.desk_bytes()
        for i, (sh, routes, sell, margins, kept, want) in enumerate(cases):
            self.mono.t += 100
            control = {"margins": margins, "market": GOOD_M["market"]}
            if routes is not None:
                control.update({"routes:log": routes, "routes:store": routes, "routes:none": routes})
            if sell is not None:
                control["sell"] = sell
            self.control.write_text(json.dumps(control), encoding="utf-8")
            self.assertEqual(self.run_once(desk, ship=sh, holds=[group()] if sell is not None else None), "started", i)
            if kept:
                self.assertTrue(desk.last["ok"], i)
                on_disk = json.loads(self.desk_bytes())
                self.assertEqual(on_disk, json.loads(json.dumps(desk.answer)), i)
                self.assertEqual(td.read_answer(self.dir / "trade"), on_disk, "read back: %d" % i)
                for k, v in want.items():
                    got = on_disk[k]
                    self.assertEqual({x: got[x] for x in v} if isinstance(v, dict) else got, v, (i, k))
                self.assertEqual(desk.last["children"][-1], "market", i)
                good = self.desk_bytes()
            else:
                self.assertEqual((desk.last["ok"], desk.failed["reason"]), (False, want), i)
                self.assertEqual(self.desk_bytes(), good, "a run with no answer never replaces desk.json: %d" % i)
                self.assertNotIn("market", desk.last["children"], i)

    def test_mv6_schema_1_2_and_3(self):
        self.control_is(**GOOD_M)
        desk = self.desk()
        self.run_once(desk, holds=[group()], system="Pyro")
        three = json.loads(self.desk_bytes())
        self.assertEqual((three["schema"], three["for"]["system"], three["margins"]["exit"]), (3, "Pyro", 0))
        self.assertEqual(td.clean_answer(three), three)
        two = {k: v for k, v in three.items() if k != "margins"}
        two.update(schema=2, **{"for": {k: v for k, v in three["for"].items() if k != "system"}})
        one = {k: v for k, v in two.items() if k != "sell"}
        one.update(schema=1, **{"for": {k: v for k, v in two["for"].items() if k not in ("holds", "ship_how")}})
        for old in (two, one, dict(two, margins=three["margins"], **{"for": three["for"]})):
            got = td.clean_answer(old)
            self.assertEqual((got["schema"], got["margins"], got["for"]["system"]), (3, None, None), old["schema"])
            self.assertEqual(got["routes"], three["routes"])
        only = dict(three, routes={"exit": 2, "reason": "no ship matches it"}, sell=None)
        got = td.clean_answer(only)
        self.assertEqual((got["routes"], got["sell"], got["margins"]), (only["routes"], None, three["margins"]))
        failed = {"exit": 3, "reason": td.NO_DATA}
        self.assertIsNone(td.clean_answer(dict(only, margins=failed)), "schema 3 with no child answered")
        self.assertIsNone(td.clean_answer(dict(three, schema=2, routes=None, sell=None)), "schema 2 keeps its rule")
        self.assertEqual(td.clean_failed(dict(failed, reason="x" * 500))["reason"], "x" * td.REASON_MAX)

    def test_mv7_the_log_line_and_last(self):
        self.control_is(**GOOD_M)
        desk = self.desk()
        self.run_once(desk, holds=[group()], system="Pyro")
        line = next(x for x in self.lines if "a run for" in x)
        self.assertIn("children routes+sell+margins+market, sell exit 0, margins exit 0, system Pyro", line)
        self.assertEqual((desk.last["margins_exit"], desk.last["system"]), (0, "Pyro"))
        secrets = margin_secrets(MARGINS)
        self.assertGreater(len(secrets), 8)
        for secret in secrets:
            self.assertNotIn(secret, line + json.dumps(desk.service_block(True)))

    def test_p1_the_hint_carries_the_system_and_nothing_runs_without_an_ask(self):
        self.control_is(**GOOD_M)
        desk = self.desk()
        h = desk.hint(True, None, None, None, system="Pyro")
        self.assertEqual(h["system"], "Pyro")
        self.assertIsNone(desk.hint(True, None, None, None, system='Py"ro')["system"])
        self.assertIsNone(desk.hint(True, None, None, None)["system"])
        self.assertEqual((desk.runs, self.argvs()), (0, []))


REFUSED = {"exit": 2, "raw": 'no ship matches "Test Hauler"\n', "requests": 1}
WALK_TAIL = ["--hold", "Beryl=62"] + SELL_TAIL


class SellWalkMV9(StandIn):
    """Plan T998 M-V9 (ruling 5): the `sell` child never fails for the ship or the start alone. After a `routes`
    that ended on exit 2 (the ship refused) the sell has no `--ship`; a ship-less sell walks its starts, `--from`
    then `--no-start`, only on exit 2."""

    def sells(self):
        return [a for a in self.argvs() if a[0] == "sell"]

    def test_a_a_refused_ship_sends_the_sell_without_it(self):
        self.control_is(routes_log=REFUSED, routes_store=REFUSED, routes_none=REFUSED,
                        sell_log={"exit": 0, "out": "sell.json", "requests": 2}, sell_none={"exit": 1},
                        margins={"exit": 3}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.assertEqual(self.run_once(desk, holds=[group()], how="aboard"), "started")
        self.assertEqual([a[0] for a in self.argvs()], ["routes"] * 3 + ["sell", "margins", "market"])
        self.assertEqual(self.sells(), [["sell", "--from", "Testport Gamma"] + WALK_TAIL], "no --ship, the log's place")
        a = desk.answer
        self.assertEqual(a["routes"], {"exit": 2, "reason": 'no ship matches "Test Hauler"'})
        self.assertEqual(json.loads(json.dumps(a["sell"])), {"exit": 0, "obj": json.loads(json.dumps(td.trim_sell(SELL)))})
        self.assertEqual({k: a["for"][k] for k in ("ship", "ship_how", "start_how", "place")},
                         {"ship": "Test Hauler", "ship_how": "aboard", "start_how": "log", "place": "Testport Gamma"})
        self.assertEqual(json.loads(self.desk_bytes()), json.loads(json.dumps(a)), "kept, and written")
        self.assertEqual((desk.last["ok"], desk.last["sell_exit"], desk.last["children"], desk.last["requests"]),
                         (True, 0, ["routes", "sell", "margins", "market"], 5))
        line = next(x for x in self.lines if "a run for" in x)
        self.assertIn("a run for Test Hauler, start log, exits 2,2,2,0,3,0,", line)

    def test_b_no_ship_walks_from_the_place_to_no_start(self):
        self.control_is(sell_log={"exit": 2, "raw": 'no place matches "Testport Gamma"\n', "requests": 1},
                        sell_none={"exit": 0, "out": "sell.json", "requests": 2},
                        margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.assertEqual(self.run_once(desk, ship=None, holds=[group()]), "started")
        self.assertEqual(self.sells(), [["sell", "--from", "Testport Gamma"] + WALK_TAIL,
                                        ["sell", "--no-start"] + WALK_TAIL], "the two starts, in that order")
        a = desk.answer
        self.assertEqual(json.loads(json.dumps(a["sell"])), {"exit": 0, "obj": json.loads(json.dumps(td.trim_sell(SELL)))})
        self.assertEqual({k: a["for"][k] for k in ("ship", "ship_how", "start_how", "place")},
                         {"ship": None, "ship_how": None, "start_how": None, "place": None})
        self.assertEqual((desk.last["children"], desk.last["sell_exit"], desk.last["requests"]),
                         (["sell", "margins", "market"], 0, 3), "sell named once; each try's requests counted")
        line = next(x for x in self.lines if "a run for" in x)
        self.assertIn("a run for no ship, start none, exits 2,0,0,0,", line)
        self.assertIn("children sell+margins+market, sell exit 0,", line)

    def test_b_after_a_refused_ship_the_walk_too(self):
        self.control_is(routes_log=REFUSED, routes_store=REFUSED, routes_none=REFUSED,
                        sell_log={"exit": 2}, sell_none={"exit": 4, "out": "sell.json"},
                        margins={"exit": 3}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk, holds=[group()], how="last flown")
        self.assertEqual(self.sells(), [["sell", "--from", "Testport Gamma"] + WALK_TAIL,
                                        ["sell", "--no-start"] + WALK_TAIL])
        a = desk.answer
        self.assertEqual((a["sell"]["exit"], a["for"]["ship"], a["for"]["ship_how"], a["for"]["start_how"],
                          a["for"]["place"]), (4, "Test Hauler", "last flown", None, None))
        self.assertIn("exits 2,2,2,2,4,3,0,", next(x for x in self.lines if "a run for" in x))

    def test_b_the_last_try_is_the_one_worded(self):
        self.control_is(sell_log={"exit": 2, "raw": 'no place matches "Testport Gamma"\n'},
                        sell_none={"exit": 2, "raw": "--hold Beryl: no commodity matches\n"},
                        margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk, ship=None, holds=[group()])
        self.assertEqual(len(self.sells()), 2)
        self.assertEqual(desk.answer["sell"], {"exit": 2, "obj": None, "reason": "--hold Beryl: no commodity matches"})
        self.assertEqual((desk.answer["for"]["start_how"], desk.last["ok"]), (None, True), "kept: margins answered")

    def test_a_timed_out_sell_is_not_tried_again(self):
        slow = {"exit": 0, "out": "sell.json", "sleep": 4}
        for ship, routes in ((None, {}), ("Test Hauler", dict(routes_log=REFUSED, routes_store=REFUSED,
                                                               routes_none=REFUSED))):
            self.mono.t += 100
            self.argv_log.unlink(missing_ok=True)
            self.control_is(sell_log=slow, sell_none={"exit": 0, "out": "sell.json"}, margins={"exit": 3},
                            market={"exit": 0, "out": "market.json"}, **routes)
            desk = self.desk(timeouts=(20.0, 20.0, 1.5))
            self.run_once(desk, ship=ship, holds=[group()])
            self.assertEqual(self.sells(), [["sell", "--from", "Testport Gamma"] + WALK_TAIL], ship)
            want = 'no ship matches "Test Hauler"' if ship else td.SELL_TIMED_OUT   # M-V4: the first failed child's
            self.assertEqual((desk.last["ok"], desk.failed["reason"], desk.last["sell_exit"]), (False, want, None), ship)
            self.assertIn("children %ssell+margins," % ("routes+" if ship else ""), self.lines[-1])
        self.mono.t += 100
        self.argv_log.unlink()
        self.control_is(sell_log=slow, sell_none={"exit": 0, "out": "sell.json"}, margins={"exit": 0, "out": "margins.json"},
                        market={"exit": 0, "out": "market.json"})
        desk = self.desk(timeouts=(20.0, 20.0, 1.5))
        self.run_once(desk, ship=None, holds=[group()])
        self.assertEqual(len(self.sells()), 1)
        self.assertEqual(desk.answer["sell"], {"exit": None, "obj": None, "reason": td.SELL_TIMED_OUT}, "kept by margins")

    def test_a_sell_that_did_not_start_is_not_tried_again(self):
        def popen(argv, **kw):
            if "sell" in argv:
                raise OSError("no such file")
            return subprocess.Popen(argv, **kw)
        self.control_is(margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = td.Desk(STANDIN, self.dir / "trade", write_json, root=HERE, on_done=self.done.set, log=self.lines.append,
                       mono=self.mono, wall=lambda: T0, timeouts=(20.0, 20.0), popen=popen)
        self.run_once(desk, ship=None, holds=[group()])
        self.assertEqual(desk.runs, 3, "one sell try, then margins and market")
        self.assertEqual(desk.answer["sell"], {"exit": None, "obj": None, "reason": td.NOT_STARTED})

    def test_a_otherwise_the_sell_keeps_the_ship_and_the_start_routes_ended_on(self):
        """`routes` answering, or failing by exit 3, another exit code, an unreadable answer, a timeout or a child
        that did not start: the one sell, with `--ship`, as before (plan T964 H-V3); its exit 2 is not walked."""
        own = ["sell", "--ship", "Test Hauler"]
        cases = [({"exit": 0, "out": "routes.json"}, own + ["--from", "Testport Gamma"]),
                 ({"exit": 3}, own + ["--from", "Testport Gamma"]),
                 ({"exit": 1}, own + ["--from", "Testport Gamma"]),
                 ({"exit": 0, "raw": "not json"}, own + ["--from", "Testport Gamma"]),
                 ({"exit": 0, "out": "routes.json", "sleep": 4}, own + ["--from", "Testport Gamma"])]
        for routes, want in cases:
            self.mono.t += 100
            self.argv_log.unlink(missing_ok=True)
            self.control_is(routes_log=routes, routes_store={"exit": 0, "out": "routes.json"},
                            sell_log={"exit": 2}, sell_none={"exit": 0, "out": "sell.json"}, sell={"exit": 0, "out": "sell.json"},
                            margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
            desk = self.desk(timeouts=(1.5, 20.0, 20.0))
            self.run_once(desk, holds=[group()])
            self.assertEqual(self.sells(), [want + WALK_TAIL], routes)
            self.assertEqual((desk.answer["sell"]["exit"], desk.answer["for"]["start_how"]), (2, "log"), routes)
        # the store's start: `routes` refused at --from, answered with no start; the sell keeps both
        self.mono.t += 100
        self.argv_log.unlink()
        self.control_is(routes_log=REFUSED, routes_store={"exit": 0, "out": "routes.json"}, sell={"exit": 0, "out": "sell.json"},
                        margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = self.desk()
        self.run_once(desk, holds=[group()])
        self.assertEqual(self.sells(), [own + WALK_TAIL])
        # a routes child that did not start
        def popen(argv, **kw):
            if "routes" in argv:
                raise OSError("no such file")
            return subprocess.Popen(argv, **kw)
        self.mono.t += 100
        self.argv_log.unlink()
        self.control_is(sell_log={"exit": 2}, sell_none={"exit": 0, "out": "sell.json"},
                        margins={"exit": 0, "out": "margins.json"}, market={"exit": 0, "out": "market.json"})
        desk = td.Desk(STANDIN, self.dir / "trade", write_json, root=HERE, on_done=self.done.set, log=self.lines.append,
                       mono=self.mono, wall=lambda: T0, timeouts=(20.0, 20.0), popen=popen)
        self.run_once(desk, holds=[group()])
        self.assertEqual(self.sells(), [own + ["--from", "Testport Gamma"] + WALK_TAIL])
        self.assertEqual(desk.answer["routes"], {"exit": None, "reason": td.NOT_STARTED})


if __name__ == "__main__":
    unittest.main()
