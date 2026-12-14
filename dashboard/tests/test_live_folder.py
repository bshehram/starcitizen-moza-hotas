"""T222: every command finds the game's LIVE folder in one order, the one `run` and `start` always
had: `--live`, else `live` in config.json, else the SCDASH_LIVE variable, else the repo's place in
the game install (`config.live_folder` since T248; `scdash.py`'s `_live_folder` before). Before
T222 `timeline` and `replay` skipped config.json, so in a copy of the repo outside the game a
player who had set `live` got "LIVE folder unknown" (found by review T219).

T248 (review T236 N3): one function for the order, `config.live_folder(settings)`, used by the
commands, the service's actions step, the window that follows the game, `open`'s profile check
and the stream's program file. `OneFunction` reads the code for any other way of working the
folder out; `EveryCallerUsesIt` runs each caller with the function replaced.

Every LIVE folder here is a temporary one, and so is every data folder: `config.DATA_DIR` and
`config.REPO_ROOT` are patched in this process, and the commands run in a process of their own
run from a copy of the dashboard's code in a temporary folder, outside any game install. Nothing
here reads dashboard/data/, the real Game.log or port 47826."""
import argparse
import ast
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
    """`timeline`, `replay` and `record` through `main()` in this process. A replay is stopped before it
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

    def test_record_takes_config_json_s_live(self):
        """T248 (review T275 S1): `record` finds its LIVE folder as `timeline` does, config.json's
        `live` before SCDASH_LIVE and the repo's place, with no --live. What it hands its reader
        (`recordread.command`'s `live`) is looked at; the reader itself is test_recordread's."""
        from scdash import recordread
        w = self.w
        for flag, place, expected in ((None, dict(config_live=str(w.config)), w.config),
                                      (None, dict(config_live=str(w.config), env=True, repo=True), w.config),
                                      (None, dict(env=True, repo=True), w.env),
                                      (str(w.flag), dict(config_live=str(w.config), env=True), w.flag),
                                      (None, {}, None)):
            with self.subTest(flag=flag, place=place):
                got = []
                with w.place(**place), mock.patch.object(
                        recordread, "command", side_effect=lambda *a, **k: got.append(a[7]) or ""):
                    code, out, err = self.main("record", "--list", *(("--live", flag) if flag else ()))
                self.assertEqual((code, err), (0, ""), out)
                self.assertEqual(got, [expected])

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


# ---------------------------------------------------------------------------- one function (T248)

# The dashboard's own code: every .py under dashboard/ but the tests and the git-ignored data folder.
CODE_SKIP = ("tests", "data")

# What the finder reports (`own_ways`): each a way of working the LIVE folder out without
# `config.live_folder`, found wherever it stands (any method, subscript, comparison or name).
LIVE_KEY = "reads the live key"            # the word "live" as a string (a constant, or built of constants)
ENV = "reads SCDASH_LIVE"                  # LIVE_ENV, or a string holding SCDASH_LIVE
DEFAULT = "mentions default_live"          # a name, an attribute, an import or a string holding default_live
REPO_PLACE = "works out the repo's place"  # REPO_ROOT.parents
GAMEDATA = "takes gamedata's LIVE"         # tools/gamedata.py's own LIVE (REPO_ROOT.parents[4] there)

# Where the word "live" reads no setting, told apart by its place in the code alone (never by its
# file); nothing else is let through:
#   a key in a dict literal: a value written, as `load_settings(d, {"live": flag})`;
#   a key assigned to: a value written, as `settings["live"] = str(folder)` (a scene's config);
#   a side of a comparison whose other side is a name ending in `.mode` or named `mode`: the
#     service's mode, `self.mode == "live"`;
#   the default of a parameter named `mode`: `Service(..., mode="live")`;
#   the second argument of `getattr(args, ...)`: the --live flag, which is handed to load_settings.
# A docstring (a string standing alone as a statement) is never read.

# Each place allowed to work the folder out, by (file, function, what, text), with why. Every one
# must still be found, so the list cannot outlive the code it names.
ALLOWED = {
    ("scdash/config.py", "live_folder", LIVE_KEY, "'live'"): "the order: the live setting (--live over config.json's) ...",
    ("scdash/config.py", "live_folder", DEFAULT, "default_live"): "... else default_live",
    ("scdash/config.py", "default_live", ENV, "LIVE_ENV"): "default_live: SCDASH_LIVE ...",
    ("scdash/config.py", "default_live", REPO_PLACE, "REPO_ROOT.parents"): "... else the repo's place",
    ("scdash/config.py", "<module>", ENV, "'SCDASH_LIVE'"): "LIVE_ENV's definition",
    ("scdash.py", "<module>", ENV, "config.LIVE_ENV"): "--live's help names the variable (LIVE_DEFAULT)",
    ("scdash.py", "_live_unknown", ENV, "config.LIVE_ENV"): "\"LIVE folder unknown\" names the variable",
    ("scdash/rules.py", "<module>", LIVE_KEY, "'live'"): "rules.LIVE, the pick that ends a hand pick",
    ("scdash/views.py", "strip", LIVE_KEY, "'live'"): "the status strip's tone word",
    ("scdash/ffb.py", "<module>", LIVE_KEY, "'live'"): "ffb.LIVE, the force feedback block's `kind` word (plan T693 B3b-1)",
    ("scdash.py", "<module>", LIVE_KEY, "'live'"): "_OVERRIDES: the args attribute of --live, which the task cannot pass on",
    # The one exemption from the order (the lead's ruling for T248): the screenshot tool's wrapper
    # `default_live` takes SCDASH_LIVE, else the repo's place, and skips config.json's `live` on
    # purpose, because a screenshot tool does not follow the player's own config. Only
    # `config.default_live` inside that wrapper is let through, and the wrapper's call by its own
    # name in `main`: a wrapper that stops calling `config.default_live` (to follow config.json, say)
    # leaves its entry unused, and the test fails.
    ("screenshots/capture.py", "default_live", DEFAULT, "config.default_live"): "the screenshot tool's wrapper",
    ("screenshots/capture.py", "main", DEFAULT, "default_live"): "capture.py's call of its own wrapper",
    # The reference generator's --p4k default: Data.p4k found as tools/gamedata.py finds it (the
    # repo's place), a tool run by hand that reads the game's archive, not the dashboard's order.
    ("reference/build_reference.py", "parse_args", GAMEDATA, "gamedata.LIVE"): "build_reference's --p4k default",
}


def _dotted(node):
    """`a.b.c` for a Name or an Attribute chain, else ""."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _last(node):
    return _dotted(node).split(".")[-1]


def _folded(node):
    """The text of a string made of constants alone (`"li" + "ve"`, an f-string with no field),
    else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _folded(node.left), _folded(node.right)
        return a + b if a is not None and b is not None else None
    if isinstance(node, ast.JoinedStr):
        parts = [_folded(v) for v in node.values]
        return "".join(parts) if all(p is not None for p in parts) else None
    return None


class _OwnWay(ast.NodeVisitor):
    """The places in one module that work the LIVE folder out on their own. Each hit is (line,
    innermost function, what, text)."""

    def __init__(self):
        self.funcs = []
        self.hits = []
        self.words = set()               # ids of nodes where "live" reads no setting (see above)

    def _hit(self, node, what, text):
        self.hits.append((node.lineno, self.funcs[-1] if self.funcs else "<module>", what, text))

    def visit_FunctionDef(self, node):
        a = node.args
        params = a.posonlyargs + a.args
        for arg, default in list(zip(params[len(params) - len(a.defaults):], a.defaults)) \
                + list(zip(a.kwonlyargs, a.kw_defaults)):
            if default is not None and arg.arg == "mode":
                self.words.add(id(default))
        self.funcs.append(node.name)
        self.generic_visit(node)
        self.funcs.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Expr(self, node):
        if _folded(node.value) is None:  # a string standing alone is a docstring: read by nothing
            self.generic_visit(node)

    def visit_Dict(self, node):
        self.words.update(id(k) for k in node.keys if k is not None)
        self.generic_visit(node)

    def visit_Compare(self, node):
        sides = [node.left] + node.comparators
        if any(_last(s) == "mode" for s in sides):
            self.words.update(id(s) for s in sides)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Store):
            self.words.add(id(node.slice))
        self.generic_visit(node)

    def visit_Call(self, node):
        if _dotted(node.func) == "getattr" and len(node.args) >= 2 and _dotted(node.args[0]) == "args":
            self.words.add(id(node.args[1]))
        self.generic_visit(node)

    def _string(self, node, text):
        if text == "live" and id(node) not in self.words:
            self._hit(node, LIVE_KEY, repr(text))
        if config.LIVE_ENV in text:
            self._hit(node, ENV, repr(text))
        if "default_live" in text:
            self._hit(node, DEFAULT, repr(text))

    def visit_Constant(self, node):
        if isinstance(node.value, str):
            self._string(node, node.value)

    def visit_BinOp(self, node):
        text = _folded(node)
        if text is None:
            self.generic_visit(node)
        else:
            self._string(node, text)     # its pieces are part of it

    visit_JoinedStr = visit_BinOp

    def visit_Name(self, node):
        if node.id == "default_live":
            self._hit(node, DEFAULT, node.id)
        if node.id == "LIVE_ENV" and not isinstance(node.ctx, ast.Store):
            self._hit(node, ENV, node.id)

    def visit_Attribute(self, node):
        if node.attr == "default_live":
            self._hit(node, DEFAULT, _dotted(node) or node.attr)
        elif node.attr == "LIVE_ENV":
            self._hit(node, ENV, _dotted(node) or node.attr)
        elif node.attr == "parents" and _last(node.value) == "REPO_ROOT":
            self._hit(node, REPO_PLACE, "REPO_ROOT.parents")
        elif node.attr == "LIVE" and _last(node.value) == "gamedata":
            self._hit(node, GAMEDATA, "gamedata.LIVE")
        self.generic_visit(node)

    def visit_alias(self, node):
        for name in (node.name, node.asname):
            if name == "default_live":
                self._hit(self._import, DEFAULT, "import default_live")
            if name == "LIVE_ENV":
                self._hit(self._import, ENV, "import LIVE_ENV")

    def visit_ImportFrom(self, node):
        self._import = node
        self.generic_visit(node)

    visit_Import = visit_ImportFrom


def found(source):
    """Every hit in `source`: (line, function, what, text)."""
    finder = _OwnWay()
    finder.visit(ast.parse(source))
    return finder.hits


def own_ways(source):
    """(line, function, what) of every hit in `source`."""
    return [h[:3] for h in found(source)]


def dashboard_code():
    """(path relative to dashboard/, as posix; the file) for the dashboard's own code."""
    root = config.DASHBOARD_DIR
    for p in sorted(root.rglob("*.py")):
        parts = p.relative_to(root).parts
        if parts[0] in CODE_SKIP or any(x.startswith(".") or x == "__pycache__" for x in parts):
            continue
        yield p.relative_to(root).as_posix(), p


class OneFunction(unittest.TestCase):
    """T248 (review T236 N3): the service, its window and every command find the LIVE folder through
    `config.live_folder` alone, so the order cannot drift. Read from the code (the `ast` of each
    module), as the suite's other static checks do; `EveryCallerUsesIt` below runs the callers."""

    def test_nothing_else_works_the_folder_out(self):
        found_, used = [], set()
        for rel, path in dashboard_code():
            for line, func, what, text in found(path.read_text(encoding="utf-8")):
                key = (rel, func, what, text)
                if key in ALLOWED:
                    used.add(key)
                    continue
                found_.append("%s:%d (in %s) %s: %s" % (rel, line, func, what, text))
        self.assertEqual(found_, [], "use config.live_folder(settings) instead")
        self.assertEqual(sorted(set(ALLOWED) - used), [], "allowed but no longer found: take it out of ALLOWED")

    def test_the_order_is_where_it_is_said_to_be(self):
        hits = found((config.PACKAGE_DIR / "config.py").read_text(encoding="utf-8"))
        self.assertEqual(sorted({(f, w, t) for _, f, w, t in hits}),
                         [("<module>", ENV, "'SCDASH_LIVE'"), ("default_live", ENV, "LIVE_ENV"),
                          ("default_live", REPO_PLACE, "REPO_ROOT.parents"),
                          ("live_folder", DEFAULT, "default_live"), ("live_folder", LIVE_KEY, "'live'")])

    def test_the_files_read_include_every_caller(self):
        rels = {rel for rel, _ in dashboard_code()}
        for rel in ("scdash.py", "scdash/config.py", "scdash/service.py", "scdash/window.py",
                    "scdash/telemetry.py", "screenshots/capture.py", "reference/build_reference.py"):
            self.assertIn(rel, rels)
        self.assertFalse(any(r.startswith(("tests/", "data/")) for r in rels))

    def test_the_finder_sees_each_way(self):
        """The finder itself: each way of working the folder out is a hit (review T275's probes among
        them), and what the callers do now (the function, the flag handed to load_settings, the
        service's mode) is not."""
        bad = {
            "x = config.default_live()": DEFAULT,
            "x = default_live()": DEFAULT,
            "from scdash.config import default_live as dl\nx = dl()": DEFAULT,
            "from scdash import config as c\nx = c.default_live()": DEFAULT,
            "x = getattr(config, 'default_live')()": DEFAULT,
            "x = getattr(config, 'default_' + 'live')()": DEFAULT,
            "f = config.default_live\nx = f()": DEFAULT,
            "x = settings['live']": LIVE_KEY,
            "x = self.settings.get('live')": LIVE_KEY,
            "x = settings.get('live', None) or y": LIVE_KEY,
            "k = 'live'\nx = settings.get(k)": LIVE_KEY,
            "x = settings.get('li' + 've')": LIVE_KEY,
            "x = settings.get(f'li' f've')": LIVE_KEY,
            "x = settings.setdefault('live', None)": LIVE_KEY,
            "x = settings.pop('live', None)": LIVE_KEY,
            "x = operator.itemgetter('live')(settings)": LIVE_KEY,
            "x = [v for k, v in settings.items() if k == 'live']": LIVE_KEY,
            "match settings:\n    case {'live': x}: pass": LIVE_KEY,
            "x = f\"{settings['live']}\"": LIVE_KEY,
            "x = getattr(settings, 'live')": LIVE_KEY,
            "x = os.environ.get(config.LIVE_ENV)": ENV,
            "x = os.getenv('SCDASH_LIVE')": ENV,
            "x = os.environ[LIVE_ENV]": ENV,
            "x = _os.environ.get('SCDASH_LIVE')": ENV,
            "x = getenv(config.LIVE_ENV, '')": ENV,
            "x = dict(os.environ).get('SCDASH_LIVE')": ENV,
            "env = os.environ\nx = env.get(config.LIVE_ENV)": ENV,
            "x = os.environ.copy()[config.LIVE_ENV]": ENV,
            "from os import environ as E\nx = E.get('SCDASH_LIVE')": ENV,
            "x = os.getenv(key='SCDASH_LIVE')": ENV,
            "x = os.environ.get('SCDASH_' + 'LIVE')": ENV,
            "from scdash.config import LIVE_ENV as V\nx = os.environ[V]": ENV,
            "x = config.REPO_ROOT.parents[4]": REPO_PLACE,
            "x = gamedata.LIVE / 'Data.p4k'": GAMEDATA,
        }
        for src, what in bad.items():
            self.assertIn(what, [w for _, _, w in own_ways(src)], src)
        good = ("x = config.live_folder(settings)", "x = config.live_folder()",
                "s, n = config.load_settings(d, {'live': flag})", "x = getattr(args, 'live', None)",
                "s = {'live': None}", "s['live'] = str(d)", "x = self.mode == 'live'", "x = mode != 'live'",
                "def f(mode='live'):\n    pass", "def f(*, mode='live'):\n    pass",
                "def f():\n    '''Never settings['live'] or config.default_live(): SCDASH_LIVE.'''",
                "x = os.environ.get('LOCALAPPDATA')", "x = 'alive'", "x = self.live_dir")
        for src in good:
            self.assertEqual(own_ways(src), [], src)


class EveryCallerUsesIt(unittest.TestCase):
    """Each caller, run: what it uses is what `config.live_folder` gives for its settings. Every
    folder is a temporary one; no browser, service thread or game is started."""

    def setUp(self):
        self._td = lib.TempDir()
        self.d = self._td.__enter__()
        self.addCleanup(self._td.__exit__, None, None, None)
        self.picked = self.d / "PICKED"
        self.calls = []

    def fake(self, settings=None):
        self.calls.append(settings)
        return self.picked

    def test_the_function(self):
        with mock.patch.dict(os.environ), mock.patch.object(config, "REPO_ROOT", self.d / "a" / "b" / "c" / "d" / "r"):
            os.environ[config.LIVE_ENV] = str(self.d / "ENV")
            self.assertEqual(config.live_folder({"live": str(self.d / "SET")}), self.d / "SET")
            for settings in ({"live": ""}, {"live": None}, {}, None, "not settings"):
                self.assertEqual(config.live_folder(settings), self.d / "ENV", settings)
            self.assertEqual(config.live_folder(), self.d / "ENV")
            os.environ.pop(config.LIVE_ENV)
            self.assertIsNone(config.live_folder({"live": ""}))

    def service(self, inst, live):
        """A live-mode Service made in this process (never run), its actions step switched on."""
        from test_service import Probe, settings
        with mock.patch.dict(os.environ, {h.ACTIONS_ENV: str(self.d / "builder.py")}):
            svc = service.Service(inst.data, inst.log, settings(live=live), probe=Probe(False), names=lib.NAMES)
        self.addCleanup(svc.close)
        return svc

    def test_the_service_s_actions_step_and_its_window(self):
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.write_log(h.log_bytes())
        with mock.patch.object(config, "live_folder", side_effect=self.fake):
            svc = self.service(inst, str(self.d / "SET"))
        self.assertEqual((svc._actions.live, svc.gamewin.live_dir), (self.picked, self.picked))
        self.assertEqual(len(self.calls), 2, "the step and the window")
        self.assertTrue(all(c is svc.settings for c in self.calls), "called with the service's settings")
        # and unpatched: the setting, as the order says
        svc = self.service(inst, str(self.d / "SET"))
        self.assertEqual((svc._actions.live, svc.gamewin.live_dir), (self.d / "SET", self.d / "SET"))

    def gamewindow(self, settings):
        from scdash import window
        return window.GameWindow(settings, live=True, port=lambda: 1, pages=lambda: 0, log=_Lines(),
                                 mono=lambda: 100.0)

    def test_the_window_that_follows_the_game(self):
        """Made with the function replaced, the window's open checks the profile against the
        function's folder (a profile there is refused), not against the setting's."""
        from scdash import window
        settings = {"live": str(self.d / "SET"), "window": {"profile": str(self.picked / "browser")}}
        with mock.patch.object(config, "live_folder", side_effect=self.fake):
            gw = self.gamewindow(settings)
        self.assertEqual((gw.live_dir, self.calls), (self.picked, [settings]))
        with mock.patch.object(gw, "_where_for_game", return_value=None), \
                mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "launch", side_effect=AssertionError("launched")):
            gw._open_for_game_inner(False)
        self.assertIn("the window was not opened", gw.status()["last"])
        self.assertIn("inside the game's folder", gw.status()["last"])
        self.assertEqual(self.gamewindow(settings).live_dir, self.d / "SET", "unpatched: the setting")

    def test_the_profile_check_with_no_folder_given(self):
        from scdash import window
        with mock.patch.object(config, "live_folder", side_effect=self.fake):
            with self.assertRaises(window.Refused) as cm:
                window.profile_dir(str(self.picked / "browser"), repo=self.d / "repo")
        self.assertIn("inside the game's folder", str(cm.exception))
        self.assertEqual(self.calls, [None])

    def test_open(self):
        """`open`: its profile check takes the folder config.live_folder gives for its settings
        (config.json's `live` among them); with the function replaced, a profile in the function's
        folder is refused, and nothing is started."""
        cli = load_cli()
        data = self.d / "data"
        game = self.d / "SET"
        write_config(data, {"live": str(game), "window": {"profile": str(self.picked / "browser")}})
        args = argparse.Namespace(data=str(data), port=None, process=None, live=None, log=None, browser=None)
        from scdash import window
        seen = []

        def spy(settings=None):
            seen.append(settings)
            return self.picked
        out = io.StringIO()
        from scdash import winutil
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(config, "live_folder", side_effect=spy), \
                mock.patch.object(cli, "_ensure_running", side_effect=AssertionError("started")), \
                mock.patch.object(cli, "HAS_CONSOLE", True), \
                mock.patch.object(winutil, "message_box", side_effect=AssertionError("a message box")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli._open(args)
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("inside the game's folder", out.getvalue())
        self.assertTrue(seen and all(isinstance(s, dict) and s.get("live") == str(game) for s in seen))

    def test_the_stream_s_program_file(self):
        from scdash import telemetry
        with mock.patch.object(config, "live_folder", side_effect=self.fake):
            self.assertEqual(telemetry.default_exe(), str(self.picked / "Bin64" / "StarCitizen.exe"))
        self.assertEqual(self.calls, [None])


class _Lines:
    def __init__(self):
        self.lines = []

    def info(self, fmt, *a):
        self.lines.append(fmt % a)

    warning = error = exception = info


if __name__ == "__main__":
    unittest.main()
