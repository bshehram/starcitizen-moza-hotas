"""The service's commands through the entry script, each in a process of its own (stage B2a; R10,
R32, R33 and the brief's "done when" 2 and 3). Every run uses a temporary data folder and the
tests' fence (SCFFB_TEST, inherited), under which the process look finds no game: the service
stays `idle` and opens nothing."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

import scffb_testlib as tl
import fixtures as fx

from scffb import model, service  # noqa: E402

SCRIPT = str(tl.FFB / "scffb.py")


def cli(*args, timeout=60):
    return subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, text=True,
                          timeout=timeout)


class Commands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scffb-cli-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_R32_status_and_stop_with_no_service_say_so(self):
        out = cli("stop", "--data", self.tmp)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "scffb: no service is running"))
        # status also names the logon task; under the fence the scheduler is never asked (task.Blocked)
        out = cli("status", "--data", self.tmp)
        self.assertEqual((out.returncode, out.stdout.strip().splitlines()),
                         (0, ["scffb: no service is running", "scffb: the logon task is not known"]))

    def test_R32_set_writes_the_whole_file_and_refuses_what_it_cannot(self):
        out = cli("set", "enabled", "false", "--data", self.tmp)
        self.assertEqual(out.returncode, 0, out.stdout)
        out = cli("set", "boost.strength", "40", "--data", self.tmp)
        self.assertEqual(out.returncode, 0, out.stdout)
        with open(os.path.join(self.tmp, "settings.json"), encoding="utf-8") as fh:
            obj = json.load(fh)
        self.assertEqual((obj["schema"], obj["enabled"], obj["effects"]["boost"]["strength"]),
                         (1, False, 40))
        for key, value in (("bogus", "1"), ("master", "150"), ("enabled", "yes"),
                           ("gear.on", "1"), ("master", "nan")):
            self.assertEqual(cli("set", key, value, "--data", self.tmp).returncode, 2, key)
        path = os.path.join(self.tmp, "settings.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{broken")
        out = cli("set", "enabled", "true", "--data", self.tmp)
        self.assertEqual((out.returncode, out.stdout.strip()), (1, service.INVALID_LINE))
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{broken")

    def test_R32_replay_of_a_file_it_cannot_read(self):
        path = os.path.join(self.tmp, "nothing.jsonl")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("not json\n")
        for target in (path, os.path.join(self.tmp, "missing.jsonl")):
            out = cli("replay", target, "--data", self.tmp)
            self.assertEqual(out.returncode, 1)
            self.assertEqual(out.stdout.strip(),
                             "scffb: the file is not a trace this can read")

    def test_replay_command_prints_the_commands(self):
        """Done when 3, through the entry script."""
        path = os.path.join(self.tmp, "gear.jsonl")
        reader = model.Model()
        flags = service.make_flags(knob=17, front=True)
        with open(path, "w", encoding="utf-8") as fh:
            for t, snap in fx.gear_cycle():
                fh.write(service.trace_line(reader.read(snap, t), "active", "", flags))
        out = cli("replay", path, "--data", self.tmp)
        self.assertEqual(out.returncode, 0, out.stderr[-1000:])
        want = [service.format_call(c) for c in tl.run(fx.gear_cycle()).base.calls
                if c.method != "open"]
        self.assertEqual(out.stdout.splitlines(), want)

    def test_a_run_in_a_window_says_that_it_runs_and_nothing_more(self):
        """T1158: two lines at once, there while it runs, then silence until it is stopped. Its output
        goes to a file, so a run that says nothing fails here and holds up nothing."""
        said = os.path.join(self.tmp, "said.txt")
        with open(said, "w", encoding="utf-8") as fh:
            first = subprocess.Popen([sys.executable, SCRIPT, "run", "--dry", "--data", self.tmp],
                                     stdout=fh, stderr=subprocess.STDOUT)
        self.addCleanup(lambda: first.poll() is None and first.kill())
        end = time.monotonic() + 30
        while not os.path.exists(os.path.join(self.tmp, "status.json")) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertIsNone(first.poll())
        with open(said, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(cli("stop", "--data", self.tmp).stdout.strip(), "scffb: stopped")
        self.assertEqual(first.wait(10), 0)
        lines = text.splitlines()
        self.assertEqual(len(lines), 2, text)
        self.assertIn("running dry", lines[0])
        for part, line in (("Ctrl+C", 0), ("scffb.py stop", 0), ("scffb.py status", 1)):
            self.assertIn(part, lines[line])
        with open(said, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), text)

    def test_R10_one_instance_idle_status_and_stop_within_2_s(self):
        """Done when 2 under the fence: a dry run goes to idle and writes status.json; a second
        run exits 3 and loads nothing; `stop` ends it within 2 s."""
        first = subprocess.Popen([sys.executable, SCRIPT, "run", "--dry", "--background",
                                  "--data", self.tmp], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: first.poll() is None and first.kill())
        status_path = os.path.join(self.tmp, "status.json")
        end = time.monotonic() + 30
        while not os.path.exists(status_path) and time.monotonic() < end:
            time.sleep(0.1)
        with open(status_path, encoding="utf-8") as fh:
            st = json.load(fh)
        self.assertEqual((st["state"], st["why"], st["dry"]), ("idle", "", True))
        second = cli("run", "--dry", "--data", self.tmp, timeout=30)
        self.assertEqual(second.returncode, 3)
        self.assertEqual(second.stdout.strip(), "scffb: another instance is running")
        out = cli("status", "--json", "--data", self.tmp)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(json.loads(out.stdout)["state"], "idle")
        out = cli("status", "--data", self.tmp)
        self.assertEqual((out.returncode, out.stdout.splitlines()[0]),
                         (0, "scffb: the service is running dry (nothing is sent to the base). The game is not: "
                             "effects start with it. (idle)"))
        began = time.monotonic()
        out = cli("stop", "--data", self.tmp)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "scffb: stopped"))
        self.assertEqual(first.wait(10), 0)
        self.assertLess(time.monotonic() - began, 2.0 + 1.5)     # 2 s, and a Python start-up
        self.assertFalse(os.path.exists(status_path))
        self.assertEqual(first.stdout.read() + first.stderr.read(), "")
        first.stdout.close()
        first.stderr.close()


DRY = textwrap.dedent(r"""
    import json, sys
    tests, tmp = sys.argv[1:3]
    sys.path.insert(0, tests)
    import scffb_testlib
    from test_service import harness, steps
    h = harness(tmp)
    steps(h, 2.0)
    print(json.dumps({"state": h.svc.state,
                      "loaded": sorted(m for m in sys.modules if m in ("scffb.moza", "scffb.sdkfile"))}))
""")


class FreshProcess(unittest.TestCase):
    def test_R33_a_dry_run_never_imports_moza_or_sdkfile(self):
        tmp = tempfile.mkdtemp(prefix="scffb-dry-")
        self.addCleanup(shutil.rmtree, tmp, True)
        out = subprocess.run([sys.executable, "-c", DRY, str(tl.TESTS), tmp], capture_output=True,
                             text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        result = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(result, {"state": "active", "loaded": []})


if __name__ == "__main__":
    unittest.main()
