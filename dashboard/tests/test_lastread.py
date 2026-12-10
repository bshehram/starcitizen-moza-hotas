"""`scdash.py last`, the closing state's reader (plan T539 §5.6, K1-R15, K1-R12's reader half):
`scdash/lastread.py` and `cmd_last`.

Every recording, last.json and session summary here is made in a temporary data folder; every figure
is invented. Times are fixed to UTC-8 (`TZ`), the way test_recordread.py fixes them.
"""
import scdash_testlib  # noqa: F401  (the browser tripwire and the service fence)
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scdash import closing, lastread, recorder, recordread  # noqa: E402

TZ = timezone(timedelta(hours=-8))
T0 = int(datetime(2026, 12, 9, 19, 26, 51, 963000, tzinfo=timezone.utc).timestamp() * 1000)   # 11:26:51 AM local
NOW = T0 + 3 * 3_600_000
RUN = "run-2026-12-09T19-26-51-963Z.jsonl"
OLDER = "run-2026-12-08T19-00-00-000Z.jsonl"
BALANCE = 987654321
SCRIPT = Path(__file__).resolve().parents[1] / "scdash.py"
SAMPLES = Path(__file__).resolve().parent / "samples" / "record" / "data"


def line(k, dt_ms, **f):
    return dict({"t": T0 + dt_ms, "m": dt_ms, "k": k}, **f)


def run_lines(end=True):
    """A run: head, readings, the page, the log's session, a fuel reading that goes, game gone, the tail."""
    out = [line("head", 0, v=1, why="game appeared", tz="-08:00"),
           line("log", 50, what="session", first="2026-12-09T19:26:40.000Z", change=False),
           line("tel", 100, full=1, r={"balance_auec": BALANCE, "locomotion": "SEATED", "crew_role": "PILOT",
                                       "health": 100.0, "vehicle_class": "DRAK_Golem", "fuel_hydrogen_frac": 0.974,
                                       "gear": "DEPLOYED", "warn_qdrv": "NOMINAL", "warn_hit": "MAJOR_ON",
                                       "speed_mps": 12.5, "o.actor.vitals.heart_rate": 72.5}),
           line("page", 200, full=1, state="In game", where="Levski", ship="Drake Golem", view="now", balance=True),
           line("tel", 2_000_000, r={"fuel_hydrogen_frac": None}),
           line("svc", 3_000_000, what="game gone"),
           line("page", 3_001_000, full=1, state="No game running", where=None)]
    if end:
        out.append(line("end", 3_300_000, why="tail over"))
    return out


def write_lines(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines).encode())
    return path


class Case(unittest.TestCase):
    def folder(self):
        d = Path(tempfile.mkdtemp(prefix="scdash-last-"))
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def data(self, lines=None, last=True, summary=True, older=None):
        data = self.folder()
        rd = recordread.record_dir(data)
        lines = run_lines() if lines is None else lines
        write_lines(rd / RUN, lines)
        if older is not None:
            write_lines(rd / OLDER, older)
        if last:
            c = closing.fold(lines, name=RUN)
            if older is not None:
                c = closing.fold(lines, base=closing.fold(older, name=OLDER).items(), name=RUN)
            (rd / lastread.LAST).write_text(json.dumps(c.as_dict(T0 + 3_400_000)), encoding="utf-8")
        if summary:
            s = data / "sessions"
            s.mkdir()
            doc = {"schema": 1, "start": "2026-12-09T19:26:40.000Z", "end": "2026-12-09T20:16:44.000Z",
                   "ended": {"how": "quit", "t": "2026-12-09T20:16:44.000Z", "reason": None},
                   "places": [{"code": "x", "name": "Area 18", "t": "a"}, {"code": "y", "name": "Levski", "t": "b"}],
                   "ships": [{"name": "Drake Golem"}, {"name": "Drake Golem"}],
                   "contracts": [{"title": "Missing Mining Team", "status": "active"},
                                 {"title": "Done Job", "status": "complete"}, {"title": "Lost Job", "status": "failed"}],
                   "refinery": [{"t": "x", "count": 2, "station": "y"}],
                   "trade_totals": {"spent": 1000.0, "earned": 5000.0, "rewards": 0.0}}
            (s / "2026-12-09T19-26-40Z_48085.json").write_text(json.dumps(doc), encoding="utf-8")
        return data

    def text(self, data, **kw):
        return lastread.command(data, tz=TZ, now_ms=NOW, **kw)


class TheText(Case):
    def test_the_groups_and_one_line_of_each(self):
        out, code = self.text(self.data())
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("Last recording   run-2026-12-09T19-26-51-963Z   Wed, Dec 9, 11:26 AM to 12:21 PM"
                                            " (tail over)"), lines[0])
        self.assertIn("Game gone        12:16:51 PM", lines)
        self.assertIn("Each value with the time it was last known.", lines)
        for title in ("You", "Ship", "Flight", "The page"):
            self.assertIn(title, lines)
        self.assertIn("  Balance             987,654,321 aUEC      12:16:51 PM", lines)
        self.assertIn("  Seat                SEATED, PILOT         12:16:51 PM", lines)
        self.assertIn("  Hydrogen fuel       97.4%                 12:00:11 PM", lines)       # went earlier
        self.assertIn("  Warning, hit        MAJOR_ON              12:16:51 PM", lines)
        self.assertIn("  Speed               12.5 m/s              12:16:51 PM", lines)
        self.assertIn("  Place               Levski                12:16:51 PM", lines)
        self.assertIn("  State               In game               12:16:51 PM", lines)     # not the tail's
        self.assertFalse(any("NOMINAL" in x or "heart_rate" in x for x in lines))
        self.assertIn("1 more item with --all.", lines)
        self.assertFalse(any(x.startswith("Problem:") for x in lines), lines)

    def test_all_shows_the_other_names(self):
        out, _ = self.text(self.data(), show_all=True)
        self.assertIn("Other", out.splitlines())
        self.assertIn("  o.actor.vitals.heart_rate 72.5", out)

    def test_the_logs_part(self):
        lines = self.text(self.data())[0].splitlines()
        i = lines.index("From the log's summary of this session (data/sessions/2026-12-09T19-26-40Z_48085.json)")
        self.assertEqual(lines[i + 1:i + 8], ["  Ended               quit, 12:16:44 PM", "  Last place          Levski",
                                              "  Ships               Drake Golem", "  Contracts open      1",
                                              "    Missing Mining Team", "  Refinery orders     1",
                                              "  Trade               spent 1,000 aUEC, earned 5,000 aUEC, rewards 0 aUEC"])
        out = self.text(self.data(summary=False))[0]
        self.assertIn("No session summary of the log matches this recording.", out)

    def test_a_summary_of_the_run_before_is_not_this_ones(self):
        data = self.data()
        doc = json.loads((data / "sessions" / "2026-12-09T19-26-40Z_48085.json").read_text(encoding="utf-8"))
        doc["end"] = "2026-12-09T19:20:00.000Z"                    # ended before the recording began
        (data / "sessions" / "2026-12-09T19-26-40Z_48085.json").write_text(json.dumps(doc), encoding="utf-8")
        self.assertIn("No session summary", self.text(data)[0])

    def test_another_day_carries_its_date_and_an_earlier_recording_is_said(self):
        older = [{"t": T0 - 86_400_000, "m": 0, "k": "head", "tz": "-08:00"},
                 {"t": T0 - 86_400_000 + 10, "m": 10, "k": "tel", "full": 1, "r": {"thirst": 55.0}},
                 {"t": T0 - 86_400_000 + 20, "m": 20, "k": "end", "why": "tail over"}]
        out, _ = self.text(self.data(older=older))
        self.assertIn("  Thirst              55.0                  Dec 8, 11:26 AM (an earlier recording)", out.splitlines())


class Problems(Case):
    def problems(self, data):
        return [x for x in self.text(data)[0].splitlines() if x.startswith("Problem:")]

    def test_missing_unreadable_and_link(self):
        data = self.data(last=False)
        self.assertEqual(self.problems(data), ["Problem: last.json is missing"])
        p = recordread.record_dir(data) / lastread.LAST
        p.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.problems(data), ["Problem: last.json cannot be read"])
        p.write_text(json.dumps({"v": 2}), encoding="utf-8")
        self.assertEqual(self.problems(data), ["Problem: last.json cannot be read"])
        p.unlink()
        other = self.folder() / "elsewhere.json"
        other.write_text(json.dumps({"v": 1, "items": {}}), encoding="utf-8")
        os.link(other, p)                                       # a second name: not a plain file
        self.assertEqual(self.problems(data), ["Problem: last.json is reached through a link: not read"])

    def test_cut_short(self):
        data = self.data(lines=run_lines(end=False))
        self.assertEqual(self.problems(data), ["Problem: the newest recording was cut short (no end line)"])

    def test_disagreeing_items_are_named_never_their_values(self):
        data = self.data()
        p = recordread.record_dir(data) / lastread.LAST
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["items"]["balance_auec"]["v"] = BALANCE + 1
        obj["items"]["gear"]["t"] += 1
        del obj["items"]["health"]
        p.write_text(json.dumps(obj), encoding="utf-8")
        probs = self.problems(data)
        self.assertEqual(probs, ["Problem: last.json and the recording disagree on 3 items (balance_auec, gear, health)"])
        self.assertNotIn(str(BALANCE + 1), probs[0])
        self.assertNotIn(str(BALANCE), probs[0])

    def test_a_last_json_of_another_recording_is_merged_not_checked(self):
        data = self.data()
        p = recordread.record_dir(data) / lastread.LAST
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["recording"]["name"] = OLDER
        obj["items"]["thirst"] = {"v": 40.0, "t": T0 - 5}
        obj["items"]["health"] = {"v": 1.0, "t": T0 - 5}           # older than the fold's: the fold wins
        p.write_text(json.dumps(obj), encoding="utf-8")
        doc = lastread.gather(data)
        self.assertEqual(doc["problems"], [])
        self.assertEqual(doc["items"]["thirst"], {"v": 40.0, "t": T0 - 5, "s": None})      # written before K2: no s
        self.assertEqual(doc["items"]["health"]["v"], 100.0)


class Exits(Case):
    def test_an_empty_folder_exits_1(self):
        empty = self.folder()
        self.assertEqual(self.text(empty), ("no recording yet\n", 1))
        r = subprocess.run([sys.executable, str(SCRIPT), "last", "--data", str(empty)], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual((r.returncode, r.stdout), (1, "no recording yet\n"))

    def test_last_json_alone_is_read(self):
        data = self.data()
        os.remove(recordread.record_dir(data) / RUN)
        out, code = self.text(data)
        self.assertEqual(code, 0)
        self.assertIn("987,654,321 aUEC", out)

    def test_the_json_has_four_keys(self):
        doc = json.loads(self.text(self.data(), json_=True)[0])
        self.assertEqual(sorted(doc), ["items", "problems", "recording", "summary"])
        self.assertEqual(doc["items"]["balance_auec"], {"v": BALANCE, "t": T0 + 3_000_000, "s": T0 + 100})
        self.assertEqual(doc["recording"]["name"], RUN)
        self.assertEqual(doc["summary"]["contracts_open"], 1)
        r = subprocess.run([sys.executable, str(SCRIPT), "last", "--json", "--data", str(self.data())],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(sorted(json.loads(r.stdout)), ["items", "problems", "recording", "summary"])

    def test_run_folds_that_recording_alone(self):
        older = [{"t": T0 - 86_400_000, "m": 0, "k": "head"},
                 {"t": T0 - 86_400_000 + 10, "m": 10, "k": "tel", "full": 1, "r": {"thirst": 55.0}},
                 {"t": T0 - 86_400_000 + 20, "m": 20, "k": "end", "why": "service stopped"}]
        doc = lastread.gather(self.data(older=older), run="2026-12-08")
        self.assertEqual(doc["items"], {"thirst": {"v": 55.0, "t": T0 - 86_400_000 + 20, "s": T0 - 86_400_000 + 10}})
        self.assertEqual(doc["recording"]["why"], "service stopped")


class TheList(Case):
    OLDER = [{"t": T0 - 86_400_000, "m": 0, "k": "head"},
             {"t": T0 - 86_400_000 + 10, "m": 10, "k": "tel", "r": {"balance_auec": 1000}},
             {"t": T0 - 86_400_000 + 20, "m": 20, "k": "end", "why": "service stopped"}]

    def test_by_folding_the_recordings(self):
        out, code = self.text(self.data(older=self.OLDER), list_=True)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "run-2026-12-09T19-26-51-963Z   Wed, Dec 9, 11:26 AM to 12:21 PM (tail over)   987,654,321 aUEC",
            "run-2026-12-08T19-00-00-000Z   Tue, Dec 8, 11:26 AM to 11:26 AM (service stopped)   1,000 aUEC"])

    def test_from_closings_jsonl_the_last_line_of_a_name_wins(self):
        data = self.data()
        rd = recordread.record_dir(data)
        a = closing.fold(run_lines(), name=RUN).as_dict(1)
        b = json.loads(json.dumps(a))
        b["items"]["balance_auec"]["v"] = 5
        (rd / lastread.CLOSINGS).write_bytes((json.dumps(a) + "\n{torn\n" + json.dumps(b) + "\n").encode())
        out, _ = self.text(data, list_=True)
        self.assertEqual(out.splitlines(), ["run-2026-12-09T19-26-51-963Z   Wed, Dec 9, 11:26 AM to 12:21 PM (tail over)   5 aUEC"])
        self.assertEqual(self.text(self.folder(), list_=True), ("no recording yet\n", 1))


class OldRecordings(Case):
    def test_the_sample_recording_of_test_recordread_folds(self):
        doc = lastread.gather(SAMPLES, run="2026-12-03")
        it = doc["items"]
        self.assertEqual(it["vehicle_class"]["v"], "DRAK_Golem")
        self.assertEqual(it["decoys"]["v"], 48)
        self.assertEqual(it["page.where"]["v"], "Daymar")
        self.assertEqual(it["page.ship"]["v"], "Drake Golem")
        self.assertEqual(len(it), 22)
        self.assertEqual(doc["recording"]["why"], "service stopped")
        self.assertEqual({e["t"] for e in it.values()}, {doc["recording"]["end"]})
        out, code = lastread.command(SAMPLES, tz=TZ, now_ms=NOW)
        self.assertEqual(code, 0)
        self.assertIn("Problem: last.json is missing", out)

    def test_a_recording_the_writer_makes_today_folds(self):
        data = self.folder()
        clock = {"wall": T0 / 1000, "mono": 10 ** 12}
        r = recorder.Recorder(data, _Log(), clock=lambda: clock["wall"], mono_ns=lambda: clock["mono"])
        r.open("game appeared", {"rig": "on", "tel": "on"})
        r.emit("tel", clock["mono"] + 10 ** 8, {"r": {"locomotion": "SEATED", "vehicle_class": "MISC_Test", "decoys": 4}})
        r.emit("svc", clock["mono"] + 2 * 10 ** 9, {"what": "game gone"})
        r.close("tail over")
        r.stop()
        r.join(5)
        path = recordread.find_recording(None, data)
        rec = recordread.load(path, data)
        c = closing.fold(rec.lines, name=path.name)
        self.assertEqual({k: e["v"] for k, e in c.items().items()},
                         {"locomotion": "SEATED", "vehicle_class": "MISC_Test", "decoys": 4})
        self.assertEqual(c.recording()["why"], "tail over")
        gone = c.recording()["game_gone"]
        self.assertIsNotNone(gone)
        self.assertEqual({e["t"] for e in c.items().values()}, {gone})
        # last.json, whoever wrote it, is made to agree with the fold: no Problem line
        (recordread.record_dir(data) / lastread.LAST).write_text(json.dumps(c.as_dict(1)), encoding="utf-8")
        self.assertEqual(lastread.gather(data)["problems"], [])


PISCES = Path(__file__).resolve().parent / "samples" / "pisces_vtol.jsonl"
PISCES_RUN = "run-2026-12-09T23-06-15-330Z.jsonl"


class TheVtol(Case):
    """T555: the VTOL row of the Ship group, only for a class whose VTOL word the recording shows moving
    within one stay (the band's rule, DECISIONS TM-19); the raw reading kept for --all and --json."""

    def pisces(self):
        """The Dec 9, 3:06 PM recording, cut to its class, type, VTOL, gear and seat readings and its
        head, svc and end lines (samples/pisces_vtol.jsonl): the C8R Pisces read DEPLOYED in every stay."""
        lines = [json.loads(x) for x in PISCES.read_text(encoding="utf-8").splitlines()]
        data = self.folder()
        rd = recordread.record_dir(data)
        write_lines(rd / PISCES_RUN, lines)
        c = closing.fold(lines, name=PISCES_RUN)
        (rd / lastread.LAST).write_text(json.dumps(c.as_dict(lines[-1]["t"])), encoding="utf-8")
        return data, lines

    def test_the_pisces_session_gives_no_vtol_state(self):
        data, lines = self.pisces()
        self.assertEqual(closing.fold(lines).items()["vtol"]["v"], "DEPLOYED")   # the reading, as it came
        self.assertEqual(lastread.vtol_moved(lines), set())
        out, code = self.text(data)
        self.assertEqual(code, 0)
        self.assertIn("  Class               ANVL_C8R_Pisces       3:35:20 PM", out.splitlines())
        self.assertNotIn("VTOL", out)
        self.assertIn("  Gear                DEPLOYED              3:35:20 PM", out.splitlines())
        out, _ = self.text(data, show_all=True)
        self.assertNotIn("VTOL", out)
        self.assertIn("  vtol                DEPLOYED              3:35:19 PM", out.splitlines())   # Other, raw
        out, _ = self.text(data, json_=True)
        self.assertEqual(json.loads(out)["items"]["vtol"]["v"], "DEPLOYED")

    def vtol_run(self, words, cls="DRAK_Golem", gap=5_000):
        out = [line("head", 0, v=1, why="game appeared", tz="-08:00"),
               line("tel", 100, full=1, r={"vehicle_class": cls, "vtol": words[0], "gear": "DEPLOYED"})]
        out += [line("tel", 100 + gap * (i + 1), r={"vtol": w}) for i, w in enumerate(words[1:])]
        out += [line("svc", 3_000_000, what="game gone"), line("end", 3_300_000, why="tail over")]
        return out

    def test_a_vtol_that_moved_is_shown(self):
        lines = self.vtol_run(["DEPLOYED", "RETRACTING", "RETRACTED"])
        self.assertEqual(lastread.vtol_moved(lines), {"DRAK_Golem"})
        out, _ = self.text(self.data(lines))
        self.assertIn("  VTOL                RETRACTED             12:16:51 PM", out.splitlines())

    def test_what_does_not_move_a_vtol(self):
        # One word all along; a change inside the settle second only; a word and UNSPECIFIED.
        self.assertEqual(lastread.vtol_moved(self.vtol_run(["RETRACTED", "RETRACTED"])), set())
        self.assertEqual(lastread.vtol_moved(self.vtol_run(["DEPLOYED", "RETRACTED"], gap=500)), set())
        self.assertEqual(lastread.vtol_moved(self.vtol_run(["DEPLOYED", "UNSPECIFIED", "DEPLOYED"])), set())
        # A new stay (another class) starts over: its first word moves nothing.
        two = self.vtol_run(["DEPLOYED"]) [:2] + [line("tel", 9_000, r={"vehicle_class": "ANVL_C8R_Pisces", "vtol": "RETRACTED"}),
                                                  line("tel", 20_000, r={"gear": "RETRACTED"})]
        self.assertEqual(lastread.vtol_moved(two), set())
        out, _ = self.text(self.data(self.vtol_run(["RETRACTED", "RETRACTED"])))
        self.assertNotIn("VTOL", out)
        self.assertEqual(lastread.vtol_moved([None, {"t": "x", "k": "tel"}, {"t": 1, "k": "tel", "r": {"vehicle_class": 5}}]),
                         set())


class _Log:
    def warning(self, *a, **k):
        pass

    info = debug = error = warning


if __name__ == "__main__":
    unittest.main()
