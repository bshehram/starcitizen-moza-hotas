"""T222: every command finds the game's LIVE folder in one order, the one `run` and `start` always
had: `--live`, else `live` in config.json, else the SCDASH_LIVE variable, else the repo's place in
the game install (`scdash.py`'s `_live_folder`). Before T222 `timeline` and `replay` skipped
config.json, so in a copy of the repo outside the game a player who had set `live` got "LIVE
folder unknown" (found by review T219).

Every LIVE folder here is a temporary one, and so is every data folder: `config.DATA_DIR` and
`config.REPO_ROOT` are patched in this process, and the commands run in a process of their own
run from a copy of the dashboard's code in a temporary folder, outside any game install. Nothing
here reads dashboard/data/, the real Game.log or port 47826."""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import config, service, timeline

RUN_A = "Game Build(13220821) 26 Nov 26 (15 11 12).log"      # run_a.log's backup name
RUN_A_PIECE = "26 Nov 26 (15 11 12)"
MENU_SESSION = "Build(13220821) 21 Nov 26 (11 15 16)"         # menu_return.log's session
ENV_SESSION = "Build(13220821) 21 Nov 26 (05 19 29)"          # courier.log's: SCDASH_LIVE's Game.log
REFUSED = "setting 'live' has the wrong type or is out of range; using None"   # load_settings' words
UNREADABLE = "config: config.json could not be read"


def tearDownModule():
    h.assert_only_the_run_left()          # the replays and the instance started here have all ended


def load_cli():
    """scdash.py as a module of its own, sharing this process's `scdash.config` (so its patches hold)."""
    spec = importlib.util.spec_from_file_location("scdash_cli_live_folder_test", str(h.SCRIPT))
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    return cli


def make_live(folder, game_log="menu_return.log", backup=True):
    """A LIVE folder: Game.log from a sample, and run_a.log as a backup in logbackups."""
    folder.mkdir(parents=True, exist_ok=True)
    if game_log:
        shutil.copy(lib.sample_path(game_log), folder / "Game.log")
    if backup:
        (folder / "logbackups").mkdir(exist_ok=True)
        shutil.copy(lib.sample_path("run_a.log"), folder / "logbackups" / RUN_A)
    return folder


def write_config(data_dir, obj):
    """config.json in `data_dir`: a dict as JSON, bytes as they are, None for no file."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / config.CONFIG_NAME
    if obj is None:
        if path.exists():
            path.unlink()
    elif isinstance(obj, bytes):
        path.write_bytes(obj)
    else:
        path.write_text(json.dumps(obj), encoding="utf-8")


class World:
    """Four LIVE folders, one for each place in the order, and a data folder; `place(...)` patches
    `config.DATA_DIR`, `config.REPO_ROOT` and the environment so that the ones asked for are in
    effect: `config` (config.json's `live`), `env` (SCDASH_LIVE), `repo` (the repo sits in a game
    install's mappings folder). The flag is the caller's to pass."""

    def __init__(self, root):
        self.root = root
        # Each folder's Game.log is another session, so the current log tells the folders apart.
        self.flag = make_live(root / "flag" / "LIVE", game_log="ship_death.log")
        self.config = make_live(root / "config" / "LIVE")
        self.env = make_live(root / "env" / "LIVE", game_log="courier.log")
        self.install = make_live(root / "install" / "LIVE", game_log="carried_ship.log")
        self.repo_in_game = self.install / "user" / "client" / "0" / "controls" / "mappings"
        self.repo_elsewhere = root / "elsewhere" / "a" / "b" / "c" / "d" / "mappings"
        self.data = root / "data"
        self.data.mkdir()

    @contextlib.contextmanager
    def place(self, config_live=None, env=False, repo=False, config_obj=None):
        """`config_live`: config.json's `live` (a value to write, or None for none); `config_obj`
        replaces the whole file (bytes for a damaged one)."""
        if config_obj is not None:
            write_config(self.data, config_obj)
        elif config_live is not None:
            write_config(self.data, {"live": config_live})
        else:
            write_config(self.data, None)
        with mock.patch.dict(os.environ), mock.patch.object(config, "DATA_DIR", self.data), \
                mock.patch.object(config, "REPO_ROOT", self.repo_in_game if repo else self.repo_elsewhere):
            os.environ.pop(config.LIVE_ENV, None)
            if env:
                os.environ[config.LIVE_ENV] = str(self.env)
            yield


class TheOrder(unittest.TestCase):
    """`_live_for_logs` (timeline's and replay's) against `_resolve` (run's, start's, stop's,
    status's, open's), place by place."""

    @classmethod
    def setUpClass(cls):
        cls.cli = load_cli()

    def setUp(self):
        self._td = lib.TempDir()
        self.w = World(self._td.__enter__())
        self.addCleanup(self._td.__exit__, None, None, None)

    def logs_live(self, flag):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            live = self.cli._live_for_logs(flag)
        return live, err.getvalue()

    def runs_log(self, flag):
        args = argparse.Namespace(data=str(self.w.data), port=None, process=None, live=flag, log=None)
        paths, settings, notes, log = self.cli._resolve(args)
        return log, notes

    def check(self, expected, flag=None, **place):
        with self.w.place(**place):
            live, _ = self.logs_live(flag)
            log, _ = self.runs_log(flag)
        self.assertEqual(live, expected, "timeline/replay, %s, flag %r" % (place, flag))
        self.assertEqual(log, config.game_log(expected) if expected is not None else None,
                         "run/start, %s, flag %r" % (place, flag))

    def test_each_place_in_turn(self):
        w = self.w
        self.check(None)                                                       # nothing known
        self.check(w.install, repo=True)                                       # the repo's place
        self.check(w.env, env=True, repo=True)                                 # SCDASH_LIVE before it
        self.check(w.config, config_live=str(w.config), env=True, repo=True)   # config.json before that
        self.check(w.config, config_live=str(w.config))                        # config.json alone
        self.check(w.flag, flag=str(w.flag), config_live=str(w.config), env=True, repo=True)   # --live first
        self.check(w.flag, flag=str(w.flag))

    def test_an_empty_live_is_unset_and_an_empty_flag_skips_config_json(self):
        """An empty `live` in config.json counts as unset; `--live ""` skips config.json's `live`."""
        w = self.w
        self.check(w.env, config_live="", env=True, repo=True)
        self.check(w.install, config_live="", repo=True)
        # `--live ""` takes config.json's place, as in `run`: the next places decide
        self.check(w.env, flag="", config_live=str(w.config), env=True)

    def test_a_refused_value_is_said_in_run_s_words_and_the_next_place_decides(self):
        w = self.w
        for bad in (5, True, [str(w.config)], {"path": str(w.config)}, 1.5):
            with self.subTest(bad=bad):
                with w.place(config_live=bad, env=True, repo=True):
                    live, err = self.logs_live(None)
                    log, notes = self.runs_log(None)
                self.assertEqual(live, w.env)
                self.assertEqual(log, config.game_log(w.env))
                self.assertIn(REFUSED, notes, "the note run hands its service, which logs it as 'config: <note>'")
                self.assertEqual(err, "config: %s\n" % REFUSED)
                with w.place(config_live=bad):
                    live, err = self.logs_live(str(w.flag))       # with --live too, as run says it
                self.assertEqual(live, w.flag)
                self.assertEqual(err, "config: %s\n" % REFUSED)

    def test_a_file_that_cannot_be_read_is_said_and_the_next_place_decides(self):
        w = self.w
        with w.place(config_obj=b'{"live": "C:/x"', env=True):
            live, err = self.logs_live(None)
        self.assertEqual(live, w.env)
        self.assertRegex(err, r"^config: config\.json could not be read \([^\n]*\); using the defaults\n$")

    def test_other_problems_in_the_file_are_not_said(self):
        w = self.w
        with w.place(config_obj={"live": str(w.config), "port": "x", "no_such_setting": 1,
                                 "joysticks": {"expected": "x"}}):
            live, err = self.logs_live(None)
        self.assertEqual((live, err), (w.config, ""))


class TheCommands(unittest.TestCase):
    """`timeline` and `replay` through `main()` in this process. A replay is stopped before it
    starts anything: it is given the live port, which it refuses only after it has found its log."""

    @classmethod
    def setUpClass(cls):
        cls.cli = load_cli()

    def setUp(self):
        self._td = lib.TempDir()
        self.w = World(self._td.__enter__())
        self.addCleanup(self._td.__exit__, None, None, None)
        # The flag's folder: no backups, and run_a's session as its Game.log, so what it lists or
        # finds tells it from every other folder here.
        make_live(self.w.flag, game_log="run_a.log", backup=False)
        shutil.rmtree(self.w.flag / "logbackups")

    def main(self, *argv):
        """(exit code or SystemExit's message, stdout, stderr)"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = self.cli.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def listed(self, *extra, **place):
        with self.w.place(**place):
            code, out, err = self.main("timeline", "--list", "--json", *extra)
        self.assertEqual(code, 0, (out, err))
        return [r["session"] for r in json.loads(out)], err

    def test_timeline_list_takes_config_json_s_live(self):
        w = self.w
        sessions, err = self.listed(config_live=str(w.config))
        self.assertEqual(sorted(sessions), sorted(s["session"] for s in timeline.list_sessions(w.config)))
        self.assertIn(MENU_SESSION, sessions)
        self.assertEqual(err, "")
        # --live still wins: the flag's folder has only run_a's session as its Game.log
        sessions, err = self.listed("--live", str(w.flag), config_live=str(w.config), env=True, repo=True)
        self.assertEqual(sessions, ["Build(13220821) %s" % RUN_A_PIECE])

    def test_timeline_reads_the_current_game_log_from_config_json_s_live(self):
        w = self.w
        with w.place(config_live=str(w.config), env=True, repo=True):
            code, out, err = self.main("timeline")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Session   %s" % MENU_SESSION, out)

    def test_timeline_finds_a_session_by_name_in_config_json_s_live(self):
        w = self.w
        shutil.rmtree(w.env / "logbackups")                     # the next places could not find it
        shutil.rmtree(w.install / "logbackups")
        with w.place(config_live=str(w.config), env=True, repo=True):
            code, out, err = self.main("timeline", RUN_A_PIECE)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Session   Build(13220821) %s" % RUN_A_PIECE, out)

    def test_a_log_path_wins_over_every_place(self):
        w = self.w
        with w.place(config_live=str(w.config), env=True, repo=True):
            code, out, err = self.main("timeline", str(w.flag / "Game.log"), "--live", str(w.env))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Session   Build(13220821) %s" % RUN_A_PIECE, out)
        self.assertNotIn(MENU_SESSION, out)

    def test_unknown_names_config_json_too(self):
        with self.w.place():
            for argv, words in ((("timeline", "--list"), "pass --live"), (("timeline",), "pass a log path, --live")):
                code, out, err = self.main(*argv)
                self.assertEqual(code, "LIVE folder unknown: %s, set \"live\" in dashboard/data/config.json, or set %s"
                                 % (words, config.LIVE_ENV))

    def test_a_refused_value_gives_run_s_words_on_stderr_and_stdout_stays_json(self):
        w = self.w
        with w.place(config_live=7, env=True):
            code, out, err = self.main("timeline", "--list", "--json")
        self.assertEqual(code, 0)
        self.assertEqual([r["session"] for r in json.loads(out)],
                         [s["session"] for s in timeline.list_sessions(w.env)])
        self.assertEqual(err, "config: %s\n" % REFUSED)
        with w.place(config_live=7, env=True):
            code, out, err = self.main("timeline", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["summary"]["session"], ENV_SESSION)
        self.assertEqual(err, "config: %s\n" % REFUSED)

    def test_a_file_that_cannot_be_read_is_said_once(self):
        w = self.w
        damaged = b'{"live": "C:/x"'
        for argv in (("timeline", "--list"), ("timeline",), ("replay", RUN_A_PIECE, "--port", str(config.PORT))):
            with self.subTest(argv=argv), w.place(config_obj=damaged, env=True):
                code, out, err = self.main(*argv)
                self.assertEqual(err.count(UNREADABLE), 1, err)
                self.assertNotIn("Traceback", err)

    def test_replay_finds_its_log_through_config_json_s_live(self):
        w = self.w
        shutil.rmtree(w.env / "logbackups")
        shutil.rmtree(w.install / "logbackups")
        refused = "replay never uses the live port %d: pick another with --port" % config.PORT
        with w.place(config_live=str(w.config), env=True, repo=True):
            code, out, err = self.main("replay", RUN_A_PIECE, "--port", str(config.PORT))
        self.assertEqual(code, refused, "the log was found, so the next check refused the port")
        with w.place(env=True, repo=True):
            code, out, err = self.main("replay", RUN_A_PIECE, "--port", str(config.PORT))
        self.assertEqual(code, "No log found for %r" % RUN_A_PIECE, "without config.json's live it is not found")
        # --live wins: the flag's folder has no backups, and its Game.log is another session
        with w.place(config_live=str(w.config)):
            code, out, err = self.main("replay", RUN_A_PIECE, "--live", str(w.install), "--port", str(config.PORT))
        self.assertEqual(code, "No log found for %r" % RUN_A_PIECE)
        with w.place(config_live=str(w.config)):
            code, out, err = self.main("replay", RUN_A_PIECE, "--live", str(w.flag), "--port", str(config.PORT))
        self.assertEqual(code, refused, "the flag's Game.log is run_a's session, found by its name")

    def test_replay_says_a_refused_value(self):
        w = self.w
        with w.place(config_live=[1], env=True):
            code, out, err = self.main("replay", RUN_A_PIECE, "--port", str(config.PORT))
        self.assertEqual(err, "config: %s\n" % REFUSED)


# What a copy of the repo needs to run `timeline` and `replay`: the script, the package, the
# reference tables and the page (a replay serves it).
CLONE_PARTS = ("scdash", "reference", "web")


class FromACopyOutsideTheGame(unittest.TestCase):
    """The case review T219 met: the commands run from a copy of the dashboard's code in a temporary
    folder, which no game install holds, with SCDASH_LIVE unset, and only config.json's `live`."""

    @classmethod
    def setUpClass(cls):
        cls._td = lib.TempDir()
        cls.root = cls._td.__enter__()
        dash = cls.root / "clone" / "dashboard"
        dash.mkdir(parents=True)
        shutil.copy2(lib.DASHBOARD / "scdash.py", dash / "scdash.py")
        for part in CLONE_PARTS:
            shutil.copytree(lib.DASHBOARD / part, dash / part, ignore=shutil.ignore_patterns("__pycache__"))
        cls.script = dash / "scdash.py"
        cls.data = dash / "data"
        cls.live = make_live(cls.root / "game" / "LIVE")
        cls.other = make_live(cls.root / "other" / "LIVE", game_log="run_a.log", backup=False)

    @classmethod
    def tearDownClass(cls):
        cls._td.__exit__(None, None, None)

    def setUp(self):
        write_config(self.data, None)

    def run_copy(self, *args, timeout=60):
        env = dict(os.environ)
        env.pop(config.LIVE_ENV, None)
        env[h.ACTIONS_ENV] = "off"
        return subprocess.run([sys.executable, str(self.script)] + [str(a) for a in args], cwd=str(self.root),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=env)

    def test_0_the_copy_is_outside_any_game(self):
        p = self.run_copy("timeline", "--list")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("LIVE folder unknown", p.stderr)

    def test_timeline_list_with_only_config_json_s_live(self):
        write_config(self.data, {"live": self.live.as_posix()})
        p = self.run_copy("timeline", "--list", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(r["session"] for r in json.loads(p.stdout)),
                         sorted(s["session"] for s in timeline.list_sessions(self.live)))
        p = self.run_copy("timeline", "--list", "--json", "--live", self.other)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([r["session"] for r in json.loads(p.stdout)],
                         [s["session"] for s in timeline.list_sessions(self.other)], "--live still wins")

    def test_timeline_of_the_current_log_and_by_name(self):
        write_config(self.data, {"live": str(self.live)})
        p = self.run_copy("timeline")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Session   %s" % MENU_SESSION, p.stdout)
        p = self.run_copy("timeline", RUN_A_PIECE)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Session   Build(13220821) %s" % RUN_A_PIECE, p.stdout)

    def test_a_refused_value(self):
        write_config(self.data, {"live": 12})
        p = self.run_copy("timeline", "--list")
        self.assertEqual(p.stderr.splitlines()[0], "config: %s" % REFUSED)
        self.assertIn("LIVE folder unknown", p.stderr)

    def test_replay_with_only_config_json_s_live(self):
        write_config(self.data, {"live": str(self.live)})
        p = self.run_copy("replay", RUN_A_PIECE, "--port", h.free_port(), "--speed", "5000", "--exit-at-end",
                          timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("Replay of %s" % RUN_A, p.stdout)


class TheSameWordsAsRun(unittest.TestCase):
    """A refused `live` in `run`'s log and on `timeline`'s stderr: the same line. The instance follows
    a log of its own (`--log`), so the refused value never sends it anywhere."""

    def test_the_line(self):
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.data.mkdir(parents=True)
        inst.write_log(lib.sample_bytes("run_a.log"))
        service.write_json(inst.data / "config.json", {"live": 5, "port": inst.port})
        proc = inst.spawn(process="nosuchgame_%d.exe" % os.getpid())
        self.addCleanup(h.end_instance, inst.data, [proc])
        ok = h.wait_until(lambda: "config: " in (inst.data / "service.log").read_text(encoding="utf-8"), 15)
        self.assertTrue(ok, "the service logged its config notes")
        logged = [line.split(" WARNING ", 1)[1] for line in
                  (inst.data / "service.log").read_text(encoding="utf-8").splitlines() if " WARNING config: " in line]
        self.assertEqual(logged, ["config: %s" % REFUSED])
        cli = load_cli()
        err = io.StringIO()
        with mock.patch.dict(os.environ), mock.patch.object(config, "DATA_DIR", inst.data), \
                mock.patch.object(config, "REPO_ROOT", inst.dir / "a" / "b" / "c" / "d" / "repo"), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            os.environ.pop(config.LIVE_ENV, None)
            cli.main(["timeline", str(inst.log)])
        self.assertEqual(err.getvalue().splitlines(), logged)


if __name__ == "__main__":
    unittest.main()
