"""The timeline command: its text and JSON, the session list, the PSOCacheGen skip, and the
`scdash.py` beside `scdash/` import trap (run from the project root and from inside dashboard/)."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import timedelta, timezone
from unittest import mock

import scdash_testlib as lib
import scdash
from scdash import config
from scdash import events as E
from scdash import timeline
from scdash.state import build_state
from scdash.summary import build_summary

PACIFIC = timezone(timedelta(hours=-8), "PST")


class TimelineTextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader, cls.summary = timeline.run(lib.sample_path("run_a.log"), lib.NAMES)
        cls.text = timeline.render_text(cls.reader, cls.summary, tz=PACIFIC)

    def test_header(self):
        self.assertIn("Session   Build(13220821) 26 Nov 26 (15 11 12)", self.text)
        self.assertIn("Started   Thu Nov 26, 2026 3:11:20 PM (PST)", self.text)
        self.assertIn("PASS: AB6 is joystick 1 and MTQ joystick 2", self.text)
        self.assertIn("1 MOZA AB6 FFB Base  2 MOZA MTQ Throttle Panel  3 Joystick (Razer Huntsman V3 Pro)", self.text)

    def test_the_run_in_local_time(self):
        for line in ("3:14:48 PM  Ship retrieved (XL Hangar)",
                     "3:17:10 PM  Hangar queue: place 2, up to 3 min 20 s",
                     "3:18:01 PM  Quantum destination obstructed",
                     "3:18:28 PM  Hangar ready after 1 min 18 s",
                     "3:19:04 PM  Quantum target: ARC-L4 Faint Glen Station, from New Babbage, fuel estimate 153,453",
                     "3:22:51 PM  Arrived at ARC-L4 Faint Glen Station",
                     "4:03:04 PM  Arrived at MIC-L2 Long Forest Station",
                     "4:05:32 PM  Left the pilot seat of the Drake Golem",
                     "4:21:31 PM  Refinery order completed at MIC-L2 Long Forest Station",
                     "4:37:29 PM  Left the server and quit the game"):
            self.assertIn(line, self.text)

    def test_summary(self):
        self.assertIn("Ended       quit at 4:37:29 PM", self.text)
        self.assertIn("Places      New Babbage -> ARC-L4 Faint Glen Station -> MIC-L2 Long Forest Station -> New Babbage",
                      self.text)
        self.assertIn("Deaths      none", self.text)

    def test_no_player_names(self):
        self.assertNotIn("Pilot_Example", self.text)
        js = json.dumps(timeline.render_json(self.reader, self.summary, tz=PACIFIC))
        self.assertNotIn("Pilot_Example", js)
        self.assertNotIn("OtherPilot", js)

    def test_json_has_the_same_lines(self):
        js = timeline.render_json(self.reader, self.summary, tz=PACIFIC)
        texts = [e["text"] for e in js["events"]]
        self.assertIn("Arrived at ARC-L4 Faint Glen Station", texts)
        self.assertEqual(js["events"][0]["t"], "2026-11-26T15:11:20-08:00")
        self.assertEqual(js["summary"]["session"], "Build(13220821) 26 Nov 26 (15 11 12)")

    def test_unfinished_log_is_running_not_crashed(self):
        data = lib.sample_bytes("run_a.log")
        cut = data.index(b"<2026-11-27T00:21:31")
        with lib.TempDir() as d:
            p = d / "Game.log"
            lib.write(p, data[:cut])
            reader, sm = timeline.run(p, lib.NAMES)
            self.assertEqual(sm["ended"]["how"], "running")
            q = d / "Game Build(13220821) 26 Nov 26 (15 11 12).log"
            lib.write(q, data[:cut])
            reader, sm = timeline.run(q, lib.NAMES)
            self.assertEqual(sm["ended"]["how"], "no quit line (crash or kill)")


class CarriedShipTimelineTest(unittest.TestCase):
    """T145: a Liberator retrieved, then the Pisces it carries boarded, printed under the
    Pisces's name (test_state.CarriedShipTest has the state's side)."""

    def test_the_liberator_is_named_for_its_seat_exits_and_listed_once(self):
        reader, sm = timeline.run(lib.sample_path("carried_ship.log"), lib.NAMES)
        text = timeline.render_text(reader, sm, tz=PACIFIC)
        for line in ("3:25:02 PM  Boarded the Anvil C8R Pisces Rescue",
                     "3:28:06 PM  Left the pilot seat of the Anvil C8R Pisces Rescue",
                     "3:28:14 PM  Boarded the Anvil Liberator",
                     "3:29:14 PM  Left the pilot seat of the Anvil Liberator",
                     "3:46:29 PM  Left the pilot seat of the Anvil Liberator",
                     "3:59:53 PM  Left the pilot seat of the Anvil Liberator"):
            self.assertIn(line, text)
        self.assertIn("Ships       Anvil C8R Pisces Rescue [retrieved], Drake Golem OX [retrieved], "
                      "Drake Golem [retrieved], Anvil Liberator [retrieved]", text)
        self.assertEqual(text.count("Pisces Rescue [retrieved]"), 1)


class Stage3LinesTest(unittest.TestCase):
    """The summary's new lines: contract kinds, the tally, the law and pay (on built samples, whose
    line shapes are unverified)."""

    def test_tally_kinds_law_and_pay_unverified_shapes(self):
        names = timeline.load_names()
        reader, sm = timeline.run(lib.sample_path("built_bounty.log"), names)
        text = timeline.render_text(reader, sm, tz=PACIFIC)
        self.assertIn("Terrorist Rel Hosk to be Neutralized (combat, active)", text)
        self.assertIn("Combat      destroyed 2, crippled 0, lost 0, downed 0", text)
        self.assertEqual(sm["tally"]["destroyed"], 2)
        reader, sm = timeline.run(lib.sample_path("built_law.log"), names)
        text = timeline.render_text(reader, sm, tz=PACIFIC)
        self.assertIn("Law         Crime committed: Aggravated Assault against someone", text)
        self.assertIn("Pay         50,250 aUEC (11:09:00 PM)", text)
        self.assertNotIn("Fined 1,500 UEC (11:06:00 PM); Vehicle", text.split("Notices")[-1])   # not twice
        js = json.dumps(timeline.render_json(reader, sm, tz=PACIFIC))
        for name in ("OtherPilot_2", "OtherPilot_3"):
            self.assertNotIn(name, text)
            self.assertNotIn(name, js)


class SaleQuantityTest(unittest.TestCase):
    """T183, from T179's check of a real summary: a commodity sale's line prints a bare number
    with no unit (`quantity[8]`), so neither the feed line `timeline` prints nor the summary may
    state it as SCU. A purchase's line gives its unit (cSCU), and keeps "N SCU of"."""

    AGRICIUM = "dc6fbcbb-5990-4ed5-82ee-93152dab7845"     # the game's resource id (reference/resources.json)
    TDD = "SCShop_CommEx_TDD_NewBabbage"                   # one place only in reference/shops.json

    @classmethod
    def setUpClass(cls):
        cls.reader, cls.summary = timeline.run(lib.sample_path("markers.log"), lib.NAMES)
        cls.text = timeline.render_text(cls.reader, cls.summary, tz=PACIFIC)

    def test_a_summary_s_trade_rows_carry_the_scu_mark(self):
        for trade in (self.summary["trade"],
                      timeline.render_json(self.reader, self.summary, tz=PACIFIC)["summary"]["trade"]):
            rows = [(r["kind"], r["scu"], r["scu_verified"]) for r in trade]
            self.assertIn(("commodity_buy", 32.0, True), rows)        # quantity[3200.000000 cSCU]
            self.assertIn(("commodity_sell", 9.0, False), rows)       # quantity[9]
            self.assertIn(("commodity_sell", 1.0, False), rows)       # quantity[1]
            others = [r["scu_verified"] for r in trade if not r["kind"].startswith("commodity_")]
            self.assertTrue(others)
            self.assertEqual(set(others), {None})                     # no commodity, nothing to verify

    def test_the_timeline_gives_a_sale_s_number_as_logged(self):
        self.assertIn("5:54:04 PM  Sold a commodity (9 as logged) for 240,279 aUEC at New Babbage", self.text)
        self.assertIn("5:54:29 PM  Sold a commodity (1 as logged) for 97 aUEC at New Babbage", self.text)
        self.assertNotIn("SCU of a commodity for 240,279", self.text)
        self.assertIn("7:33:40 PM  Bought 32 SCU of a commodity for 25,025 aUEC at New Babbage", self.text)

    def test_the_feed_line_says_scu_only_for_a_stated_unit(self):
        def sold(quantity):
            st = build_state([E.SessionStart("s", 0, 0.0, "s", None, None),
                              E.CommoditySell("s", 1, 10.0, self.TDD, self.AGRICIUM, 75942.0, quantity, None)],
                             timeline.load_names())
            return st.feed[-1]["text"], st.trade[-1]["scu_verified"]
        # the shape of the sale of 2026-12-02 8:24 AM [seen], read before as "Sold 8 SCU of Agricium"
        self.assertEqual(sold("8"), ("Sold Agricium (8 as logged) for 75,942 aUEC at New Babbage", False))
        self.assertEqual(sold("800.000000 cSCU"), ("Sold 8 SCU of Agricium for 75,942 aUEC at New Babbage", True))
        self.assertEqual(sold("8 SCU"), ("Sold Agricium (8 SCU as logged) for 75,942 aUEC at New Babbage", False))
        self.assertEqual(sold("x"), ("Sold Agricium for 75,942 aUEC at New Babbage", False))


class SessionListTest(unittest.TestCase):
    def test_list_skips_psocachegen_and_reads_head_and_tail(self):
        with lib.TempDir() as live:
            (live / "logbackups").mkdir()
            shutil.copy(lib.sample_path("run_a.log"), live / "logbackups" / "Game Build(13220821) 26 Nov 26 (15 11 12).log")
            shutil.copy(lib.sample_path("courier.log"), live / "logbackups" / "PSOCacheGen Build(1) 05 Nov 26 (10 07 12).log")
            shutil.copy(lib.sample_path("menu_return.log"), live / "Game.log")
            rows = timeline.list_sessions(live)
            self.assertEqual([r["session"] for r in rows],
                             ["Build(13220821) 21 Nov 26 (11 15 16)", "Build(13220821) 26 Nov 26 (15 11 12)"])
            self.assertEqual(rows[1]["ended"], "quit")
            self.assertAlmostEqual(rows[1]["length_s"], 5169.6, delta=1)
            self.assertTrue(rows[0]["current"])
            with self.assertRaises(SystemExit):
                timeline.run(live / "logbackups" / "PSOCacheGen Build(1) 05 Nov 26 (10 07 12).log")
            self.assertEqual(timeline.find_log("26 Nov 26 (15 11 12)", live).name,
                             "Game Build(13220821) 26 Nov 26 (15 11 12).log")

    def test_summary_of_a_session_that_never_quit(self):
        data = lib.sample_bytes("run_a.log")
        mem = lib.MemoryLog(data[:data.index(b"<2026-11-27T00:37:29")])
        from scdash import pipeline
        r = pipeline.LogReader("x.log", lib.NAMES, opener=mem.opener)
        r.poll()
        self.assertEqual(build_summary(r.state, complete=True)["ended"]["how"], "no quit line (crash or kill)")


class FindByNameTest(unittest.TestCase):
    """T193: a piece of a session's name finds the current Game.log too, by the name its backup will
    take, read from its first line as `--list` reads it: a session stays Game.log until the next
    launch moves it to logbackups. Each LIVE folder here is a temporary one."""

    BACKUP = "Game Build(13220821) 26 Nov 26 (15 11 12).log"     # run_a.log's session
    CURRENT = "Build(13220821) 21 Nov 26 (11 15 16)"             # menu_return.log's session

    def make_live(self, d, game_log=None, backups=(("run_a.log", BACKUP),)):
        if backups is not None:
            (d / "logbackups").mkdir()
            for sample, name in backups:
                shutil.copy(lib.sample_path(sample), d / "logbackups" / name)
        if game_log is not None:
            lib.write(d / "Game.log", game_log)
        return d

    def assert_not_found(self, arg, live):
        with self.assertRaises(SystemExit) as cm:
            timeline.find_log(arg, live)
        self.assertEqual(cm.exception.code, "No log found for %r" % arg)

    def test_the_current_game_log_by_a_piece_of_its_name(self):
        with lib.TempDir() as d:
            live = self.make_live(d, lib.sample_bytes("menu_return.log"))
            self.assertEqual(timeline.find_log("21 Nov 26 (11 15 16)", live), live / "Game.log")
            self.assertEqual(timeline.find_log("Game %s.log" % self.CURRENT, live), live / "Game.log")
            reader, sm = timeline.run(timeline.find_log("21 Nov 26 (11 15 16)", live), lib.NAMES)
            self.assertEqual(sm["session"], self.CURRENT)
            # a backup is found as before, and a name that matches nothing is still not found
            self.assertEqual(timeline.find_log("26 Nov 26 (15 11 12)", live), live / "logbackups" / self.BACKUP)
            self.assert_not_found("01 Jan 26 (00 00 00)", live)

    def test_with_no_logbackups_folder(self):
        with lib.TempDir() as d:
            live = self.make_live(d, lib.sample_bytes("menu_return.log"), backups=None)
            self.assertEqual(timeline.find_log("21 Nov 26 (11 15 16)", live), live / "Game.log")
            self.assert_not_found("26 Nov 26 (15 11 12)", live)

    def test_with_no_game_log(self):
        with lib.TempDir() as d:
            live = self.make_live(d)
            self.assertEqual(timeline.find_log("26 Nov 26 (15 11 12)", live), live / "logbackups" / self.BACKUP)
            self.assert_not_found("21 Nov 26 (11 15 16)", live)

    def test_a_backup_of_the_same_session_is_the_one_found(self):
        """Both are there only at the next launch, when the game copies the log to a new file in
        logbackups and then empties Game.log [seen 2026-12-02, inferred from the backups' file
        times]: the backup is the file that stays, so it is the one found."""
        with lib.TempDir() as d:
            name = "Game %s.log" % self.CURRENT
            live = self.make_live(d, lib.sample_bytes("menu_return.log"),
                                  backups=(("run_a.log", self.BACKUP), ("menu_return.log", name)))
            self.assertEqual(timeline.find_log("21 Nov 26 (11 15 16)", live), live / "logbackups" / name)

    def test_a_piece_that_matches_a_backup_and_game_log_names_both(self):
        with lib.TempDir() as d:
            live = self.make_live(d, lib.sample_bytes("menu_return.log"))
            with self.assertRaises(SystemExit) as cm:
                timeline.find_log("Nov 26", live)
            self.assertEqual(cm.exception.code.splitlines(),
                             ["More than one log matches 'Nov 26':", "  " + self.BACKUP,
                              "  Game.log (%s)" % self.CURRENT])

    def test_a_game_log_whose_first_line_names_no_session(self):
        first = b'<2026-11-21T19:15:24.592Z> BackupNameAttachment=" Build(13220821) 21 Nov 26 (11 15 16)"  -- used by backup system\r\n'
        cases = {
            "emptied": b"",
            "first line half written": first[:first.index(b' 16)"')],   # no closing quote yet
            "the name on the second line": b"<2026-11-21T19:15:24.592Z> Log started\r\n" + first,
            "the name past the first 4 KB": b"<2026-11-21T19:15:24.592Z> " + b"x" * 5000 + first,
        }
        for case, data in cases.items():
            with self.subTest(case), lib.TempDir() as d:
                live = self.make_live(d, data)
                self.assert_not_found("21 Nov 26 (11 15", live)
                self.assert_not_found("log-", live)        # session_id's fallback is no session name
        with lib.TempDir() as d:                                   # the same first line, whole
            live = self.make_live(d, first)
            self.assertEqual(timeline.find_log("21 Nov 26 (11 15", live), live / "Game.log")

    def test_a_log_the_game_is_still_writing_gives_the_same_answer(self):
        """The file held open for writing, as the game holds it, and growing between lookups."""
        data = lib.sample_bytes("menu_return.log")
        quit_at = data.index(b"<SystemQuit>")
        cuts = [200, 4000, 4096, 30000, quit_at - 40]
        with lib.TempDir() as d:
            live = self.make_live(d)
            with open(live / "Game.log", "wb", buffering=0) as game:
                done = 0
                for cut in cuts:
                    game.write(data[done:cut])
                    done = cut
                    self.assertEqual(timeline.find_log("21 Nov 26 (11 15 16)", live), live / "Game.log", cut)
                reader, sm = timeline.run(live / "Game.log", lib.NAMES)
                self.assertEqual(sm["ended"]["how"], "running")
                game.write(data[done:])
                self.assertEqual(timeline.find_log("21 Nov 26 (11 15 16)", live), live / "Game.log")

    def test_the_command_line_finds_the_current_session(self):
        """With --live in a process of its own; with SCDASH_LIVE in this process, config.DATA_DIR an
        empty temporary folder: since T222 a `live` in the checkout's own dashboard/data/config.json
        would come before the variable (review T236 S1)."""
        with lib.TempDir() as d:
            live = self.make_live(d, lib.sample_bytes("menu_return.log"))
            out = subprocess.run([sys.executable, "dashboard/scdash.py", "timeline", "21 Nov 26 (11 15 16)",
                                  "--live", str(live)],
                                 cwd=str(lib.DASHBOARD.parent), capture_output=True, text=True,
                                 encoding="utf-8", timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("Session   %s" % self.CURRENT, out.stdout)
            spec = importlib.util.spec_from_file_location("scdash_cli_timeline_test", str(lib.DASHBOARD / "scdash.py"))
            cli = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cli)
            data = d / "data"
            data.mkdir()
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.dict(os.environ, {config.LIVE_ENV: str(live)}), mock.patch.object(config, "DATA_DIR", data), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = cli.main(["timeline", "21 Nov 26 (11 15 16)"])
            self.assertEqual((code, stderr.getvalue()), (0, ""))
            self.assertIn("Session   %s" % self.CURRENT, stdout.getvalue())


class CommandLineTest(unittest.TestCase):
    """`import scdash` must find the package, not the script beside it, however it is run."""

    def test_package_not_script(self):
        self.assertTrue(hasattr(scdash, "__path__"))

    def run_cli(self, cwd, script):
        out = subprocess.run([sys.executable, script, "timeline", str(lib.sample_path("run_a.log"))],
                             cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Session   Build(13220821) 26 Nov 26 (15 11 12)", out.stdout)
        return out.stdout

    def test_from_project_root(self):
        self.run_cli(lib.DASHBOARD.parent, "dashboard/scdash.py")

    def test_from_inside_dashboard(self):
        self.run_cli(lib.DASHBOARD, "scdash.py")

    def test_json_option(self):
        out = subprocess.run([sys.executable, "dashboard/scdash.py", "timeline", str(lib.sample_path("courier.log")),
                              "--json"], cwd=str(lib.DASHBOARD.parent), capture_output=True, text=True,
                             encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(len(data["summary"]["contracts"]), 5)


class KioskMarkerTimelineTest(unittest.TestCase):
    """T215 (samples/kiosk_marker.log, the morning of 2026-12-03 at MIC-L1): a refinery request the
    game refused printed as a sale, and the summary counted it ("ore sold to a refinery 2 times");
    a parked ship's marker printed as its raw code, id and all, in the lines, the places and
    "Unnamed"."""

    @classmethod
    def setUpClass(cls):
        cls.reader, cls.summary = timeline.run(lib.sample_path("kiosk_marker.log"), timeline.load_names())
        cls.text = timeline.render_text(cls.reader, cls.summary, tz=PACIFIC)

    def test_the_refused_request_prints_as_refused_and_is_not_counted(self):
        self.assertIn("10:51:37 AM  Sold ore to the refinery (what and for how much is not logged)", self.text)
        self.assertIn("10:51:47 AM  Ore not sold to the refinery: the sale did not go through (InvalidQuantityError)",
                      self.text)
        self.assertIn("  Trade       ore sold to a refinery 1 time (amount not logged); 1 did not go through", self.text)
        rows = [(r["kind"], r["result"]) for r in self.summary["trade"]]
        self.assertEqual(rows, [("refinery_sell", None), ("refinery_sell", "InvalidQuantityError")])

    def test_the_marker_is_named_and_its_id_never_printed(self):
        self.assertIn("10:56:52 AM  Quantum target: your parked Anvil Liberator, from MIC L1, fuel estimate 0", self.text)
        self.assertIn("10:57:09 AM  Arrived at your parked Anvil Liberator", self.text)
        self.assertIn("  Places      MIC-L1 Shallow Frontier Station -> your parked Anvil Liberator", self.text)
        self.assertNotIn("Unnamed", self.text)
        self.assertNotIn("900000000021", self.text)
        self.assertNotIn("Unattended", self.text)
        lines = timeline.render_json(self.reader, self.summary, tz=PACIFIC, show_all=True)["events"]
        self.assertTrue(lines)
        self.assertFalse([x["text"] for x in lines if "900000000021" in x["text"]])


if __name__ == "__main__":
    unittest.main()
