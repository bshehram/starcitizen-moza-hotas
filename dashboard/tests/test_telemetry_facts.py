"""`scdash.py telemetry-facts` (plan T981 stage A7): `scdash/telemetry_facts.py` and its command, over
invented logs, profiles and service logs in a temporary folder. No test reads the real game's files,
and every passphrase here is invented (`CANARY`, `TYPED`).

Run: `python -m unittest discover -s dashboard/tests -p "test_telemetry_facts.py"`.
"""
import calendar
import contextlib
import io
import os
import socket
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib

from scdash import telemetry_facts as tf

CANARY = "canary-walnut-harbor"
TYPED = "My Typed Pass 42!"

FIRST = calendar.timegm((2026, 12, 18, 1, 54, 4, 0, 0, 0)) + 0.72     # the invented log's first line
LAST = calendar.timegm((2026, 12, 18, 2, 30, 1, 0, 0, 0))             # and its last

LOG_50 = """<2026-12-18T01:54:04.720Z> BackupNameAttachment=" Build(13461600) 18 Dec 26 (01 54 04)"  -- used by backup system
<2026-12-18T01:54:04.720Z> Log started on Fri Dec 18 01:54:04 2026
<2026-12-18T01:54:04.720Z> FileVersion: 5.0.203.25460
<2026-12-18T01:54:04.722Z>    [Env Var  ] GRPC_CLIENT_SERVER_ENABLED=true
<2026-12-18T01:54:04.722Z>    [Env Var  ] SERVER_GAME_TELEMETRY_PASSPHRASE=canary-walnut-harbor
<2026-12-18T01:54:05.177Z> Branch: sc-alpha-5.0.0
<2026-12-18T01:54:05.177Z> Changelist: 13461600
<2026-12-18T01:54:06.000Z> server.game.telemetry.passphrase = canary-walnut-harbor
<2026-12-18T01:54:06.100Z> [CVar] server.game.telemetry.enabled = 1
<2026-12-18T01:54:06.200Z> [CVar] grpc.client.server.port = 2942
<2026-12-18T01:54:09.530Z> [Notice] Local services server is running on 127.0.0.1:2942
<2026-12-18T01:54:09.531Z> [Notice] <Register Service> Service 'sc.game.telemetry.v1.GameTelemetryService' registered
<2026-12-18T01:54:10.000Z> [Notice] New telemetry passphrase made
<2026-12-18T01:54:11.000Z> [Trace] GameTelemetryService request authorization: Bearer canary-walnut-harbor
<2026-12-18T01:55:00.000Z> [Warn] Missing or wrong telemetry passphrase. Send 'authorization: Bearer <passphrase>'.
<2026-12-18T01:56:00.000Z> [Notice] Client disconnected: the passphrase changed (id=7)
<2026-12-18T01:57:00.000Z> [Notice] an ordinary line that names nothing of interest
<2026-12-18T02:30:00.000Z> [Notice] Local services server stopped
<2026-12-18T02:30:01.000Z> [Notice] quit
"""
# The lines of LOG_50 the output must hold (the canary's are checked masked, below).
SHOWN_50 = ("GRPC_CLIENT_SERVER_ENABLED=true", "server.game.telemetry.enabled = 1",
            "grpc.client.server.port = 2942", "Local services server is running on 127.0.0.1:2942",
            "GameTelemetryService' registered", "New telemetry passphrase made",
            "Local services server stopped",
            "Missing or wrong telemetry passphrase. Send 'authorization:")

LOG_410 = """<2026-12-18T01:54:04.720Z> BackupNameAttachment=" Build(13220821) 17 Dec 26 (17 53 57)"  -- used by backup system
<2026-12-18T01:54:04.720Z> FileVersion: 4.10.201.48085
<2026-12-18T01:54:04.722Z>    [Env Var  ] GRPC_CLIENT_SERVER_ENABLED=true
<2026-12-18T01:54:05.177Z> Branch: sc-alpha-4.10.0
<2026-12-18T01:54:09.527Z> [Notice] <Register Service> Service 'sc.game.telemetry.v1.GameTelemetryService' registered [Team_OnlineTech][gRPC]
<2026-12-18T01:54:09.530Z>    [sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:2942 [Insecure]
<2026-12-18T02:30:01.000Z> [Notice] quit
"""

PROFILE_410 = """<Attributes Version="35">
 <Attr name="AutoZoomOnSelectedTarget" value="1"/>
 <Attr name="FOV" value="83.99"/>
</Attributes>
"""


def profile(passphrase=None):
    lines = ['<Attributes Version="35">', ' <Attr name="GameTelemetryEnabled" value="1"/>']
    if passphrase is not None:
        lines.append(' <Attr name="GameTelemetryPassphrase" value="%s"/>' % passphrase)
    return "\n".join(lines + ["</Attributes>", ""])


def local_stamp(t):
    """service.log's own time format (local) for epoch seconds."""
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + ",123"


class Folder:
    """An invented LIVE folder (log, profile, user.cfg) and a data folder, in a temporary folder."""

    def __init__(self, root, log_text=LOG_50, profile_text=None, user_cfg=None, service_log=None,
                 profile_mtime=None):
        self.live = root / "LIVE"
        self.data = root / "data"
        self.live.mkdir()
        self.data.mkdir()
        self.log = self.live / "Game.log"
        lib.write(self.log, log_text.encode("utf-8"))
        if profile_text is not None:
            where = self.live.joinpath("user", "client", "0", "Profiles", "default")
            where.mkdir(parents=True)
            self.profile = where / "attributes.xml"
            lib.write(self.profile, profile_text.encode("utf-8"))
            if profile_mtime is not None:
                os.utime(self.profile, (profile_mtime, profile_mtime))
        if user_cfg is not None:
            lib.write(self.live / "user.cfg", user_cfg.encode("utf-8"))
        if service_log is not None:
            lib.write(self.data / "service.log", service_log.encode("utf-8"))

    def facts(self, **kw):
        code, out = tf.facts(self.log, self.live, self.data, environ={}, **kw)
        return code, "\n".join(out)


class Masking(unittest.TestCase):
    def test_a_value_after_passphrase_is_masked(self):
        self.assertEqual(tf.mask("[Env Var  ] SERVER_GAME_TELEMETRY_PASSPHRASE=" + CANARY),
                         "[Env Var  ] SERVER_GAME_TELEMETRY_PASSPHRASE=<masked>")
        self.assertEqual(tf.mask("server.game.telemetry.passphrase = " + CANARY),
                         "server.game.telemetry.passphrase =<masked>")
        self.assertEqual(tf.mask("<2026-12-18T01:54:04.722Z> Passphrase: " + CANARY),
                         "<2026-12-18T01:54:04.722Z> Passphrase:<masked>")

    def test_no_mark_or_nothing_after_it_is_left_alone(self):
        for text in ("New telemetry passphrase made", "passphrase =", "passphrase:   ", "no word here = x"):
            self.assertEqual(tf.mask(text), text)

    def test_bearer_cuts_the_line(self):
        self.assertEqual(tf.mask("authorization: Bearer " + CANARY), "authorization: Bearer <masked>")
        self.assertEqual(tf.mask("x bearer " + CANARY), "x bearer <masked>")

    def test_the_mask_comes_before_the_cut_and_control_characters_go(self):
        line = "x" * 300 + " passphrase=" + CANARY
        self.assertNotIn(CANARY, tf.shown(line))
        self.assertEqual(len(tf.shown(line)), tf.CUT)
        long_value = "pass\x00phrase=" + "y" * 50 + CANARY
        self.assertEqual(tf.shown(long_value), "passphrase=<masked>")
        self.assertEqual(tf.shown("a\tb"), "a b")


class Parts(unittest.TestCase):
    def test_the_shape(self):
        from scdash.telemetry_auth import Secret
        for text, want in (("pilot-vanguard-missile", (22, "generated")), (CANARY, (20, "generated")),
                           ("Pilot-vanguard", (14, "other")), ("abc-def 9", (9, "other")), ("abc", (3, "other")),
                           ("abc-", (4, "other")), (TYPED, (17, "other"))):
            self.assertEqual(tf._shape(Secret(text)), want, text)

    def test_a_long_line_is_kept_in_its_first_long_bytes(self):
        data = b"a" * (tf.LONG + 10) + b"\nshort\n" + b"b" * (tf.LONG * 3) + b"\nend"
        for piece in (tf.PIECE, 1000, 7):
            with mock.patch.object(tf, "PIECE", piece):
                got = list(tf._lines(io.BytesIO(data)))
            self.assertEqual([n for n, _ in got], [1, 2, 3, 4], piece)
            self.assertEqual(got[0][1], b"a" * tf.LONG, piece)
            self.assertEqual(got[1][1], b"short", piece)
            self.assertEqual(got[2][1], b"b" * tf.LONG, piece)
            self.assertEqual(got[3][1], b"end", piece)


class TheFacts(unittest.TestCase):
    def test_a_50_log_shows_every_line_but_never_the_canary(self):
        with lib.TempDir() as root:
            f = Folder(root, profile_text=profile(CANARY), user_cfg="server.game.telemetry.passphrase = %s\n" % CANARY,
                       service_log="")
            code, out = f.facts()
        self.assertEqual(code, 0)
        self.assertNotIn(CANARY, out)
        self.assertNotIn("canary", out.lower())
        for text in SHOWN_50:
            self.assertIn(text, out)
        self.assertIn("SERVER_GAME_TELEMETRY_PASSPHRASE=<masked>", out)
        self.assertIn("server.game.telemetry.passphrase =<masked>", out)
        self.assertIn("authorization: Bearer <masked>", out)
        self.assertNotIn("an ordinary line", out)
        self.assertIn("Client disconnected", out)         # plan F3's line, after a Regenerate
        for text in ("FileVersion: 5.0.203.25460", "Branch: sc-alpha-5.0.0", "Changelist: 13461600", "Build(13461600)"):
            self.assertIn(text, out)
        self.assertIn("line 11: <2026-12-18T01:54:09.530Z> [Notice] Local services server is running on", out)
        self.assertNotIn("No line holds", out)
        # The profile's and user.cfg's passphrase: one text, so one candidate, from the profile.
        self.assertIn("profile    found, 20 characters, shape: generated", out)
        self.assertIn("user.cfg   none found (or the same text as a source above)", out)
        self.assertIn("enabled      True", out)

    def test_a_typed_passphrase_and_a_generated_one(self):
        with lib.TempDir() as root:
            f = Folder(root, profile_text=profile(TYPED), user_cfg="server.game.telemetry.passphrase = %s\n" % CANARY)
            code, out = f.facts()
        self.assertEqual(code, 0)
        self.assertIn("profile    found, 17 characters, shape: other", out)
        self.assertIn("user.cfg   found, 20 characters, shape: generated", out)
        self.assertIn("file       none found", out)
        for secret in (TYPED, CANARY, "Typed", "walnut"):
            self.assertNotIn(secret, out)

    def test_the_profile_written_before_during_and_after_the_session(self):
        for mtime, words in ((FIRST - 3600, "written before the session"), (FIRST + 600, "written during the session"),
                             (LAST + 60, "written after the session")):
            with lib.TempDir() as root:
                f = Folder(root, profile_text=profile(CANARY), profile_mtime=mtime)
                _code, out = f.facts()
            line = next(x for x in out.splitlines() if x.lstrip().startswith("profile ") and "written" in x)
            self.assertTrue(line.endswith(words), line)
            self.assertIn(tf.when(mtime), line)
            others = {"written before the session", "written during the session", "written after the session"} - {words}
            for other in others:
                self.assertNotIn(other, out)

    def test_a_410_log_and_profile(self):
        with lib.TempDir() as root:
            f = Folder(root, log_text=LOG_410, profile_text=PROFILE_410)
            code, out = f.facts()
        self.assertEqual(code, 0)
        self.assertIn("[sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:2942 [Insecure]", out)
        self.assertIn("No line holds: Local services, telemetry passphrase, New telemetry passphrase, "
                      "SERVER_GAME_TELEMETRY, server.game.telemetry, grpc.client.server", out)
        for source in ("profile", "user.cfg", "file"):
            self.assertIn("%-10s none found" % source, out)
        self.assertIn("enabled      None (no source says)", out)
        self.assertIn("profile      read", out)
        self.assertIn("user.cfg     not opened", out)
        self.assertIn("profile      read, written ", out)
        self.assertIn("no service.log in", out)
        for part in ("1. The session", "2. The log's lines", "3. The game's side", "4. Our side"):
            self.assertIn(part, out)

    def test_no_profile_and_no_matched_line(self):
        with lib.TempDir() as root:
            f = Folder(root, log_text="<2026-12-18T01:54:04.720Z> hello\n", service_log="")
            code, out = f.facts()
        self.assertEqual(code, 0)
        self.assertIn("2. The log's lines about local services and telemetry\n  none found", out)
        self.assertIn("profile      missing, not opened", out)
        self.assertIn("no build or branch line found", out)
        self.assertIn("    none found", out)

    def test_a_missing_log_is_exit_2(self):
        with lib.TempDir() as root:
            code, out = tf.facts(root / "nope.log", root, root, environ={})
        self.assertEqual(code, 2)
        self.assertIn("No log at", "\n".join(out))

    def test_service_log_lines_since_the_session(self):
        lines = ["%s INFO telemetry: before the session\n" % local_stamp(FIRST - 120),
                 "%s INFO something else: since\n" % local_stamp(FIRST + 5),
                 "%s INFO telemetry: streaming on port 2942 (auth sent)\n" % local_stamp(FIRST + 10),
                 "%s WARNING telemetry: refused: passphrase=%s\n" % (local_stamp(FIRST + 20), CANARY)]
        with lib.TempDir() as root:
            f = Folder(root, service_log="".join(lines))
            lib.write(f.data / "service.log.1", ("%s INFO telemetry: rotated, in the session\n"
                                                 % local_stamp(FIRST + 1)).encode("utf-8"))
            _code, out = f.facts(service_lines=["Status: Telemetry streaming on port 2942"])
        self.assertNotIn("before the session", out)
        self.assertNotIn("something else", out)
        self.assertIn("telemetry: streaming on port 2942 (auth sent)", out)
        self.assertIn("telemetry: refused: passphrase=<masked>", out)
        self.assertNotIn(CANARY, out)
        self.assertLess(out.index("rotated, in the session"), out.index("streaming on port 2942 (auth"))
        self.assertTrue(out.rstrip().endswith("Status: Telemetry streaming on port 2942"))

    def test_many_lines_keep_the_first_and_last_halves_and_a_long_line_is_cut(self):
        many = "".join("<2026-12-18T01:54:%02d.000Z> Local services line %d\n" % (i % 60, i) for i in range(250))
        long_line = "<2026-12-18T02:00:00.000Z> grpc.client.server " + "z" * (tf.LONG + 500) + "\n"
        with lib.TempDir() as root:
            f = Folder(root, log_text=many + long_line)
            _code, out = f.facts()
        self.assertIn("Local services line 0\n", out)
        self.assertIn("Local services line 99\n", out)
        self.assertNotIn("Local services line 100\n", out)
        self.assertIn("Local services line 249\n", out)
        self.assertIn("... 51 lines between not shown ...", out)
        self.assertIn("Lines      251,", out)
        cut = [x for x in out.splitlines() if "grpc.client.server zzz" in x]
        self.assertEqual(len(cut), 1)
        self.assertLessEqual(len(cut[0]), tf.CUT + len("  line 251: "))

    def test_lines_are_read_in_pieces(self):
        with mock.patch.object(tf, "PIECE", 7):
            with lib.TempDir() as root:
                f = Folder(root)
                _code, small = f.facts()
        with lib.TempDir() as root:
            _code, whole = Folder(root).facts()
        part = lambda text: text.split("  Lines")[1].split("3. The game's side")[0]   # noqa: E731
        self.assertIn("Local services server stopped", part(small))
        self.assertEqual(part(small), part(whole))


class NoSocket(unittest.TestCase):
    def test_facts_open_no_socket(self):
        def refuse(*a, **k):
            raise AssertionError("a socket was opened")
        with mock.patch.object(socket, "socket", refuse), mock.patch.object(socket, "create_connection", refuse):
            with lib.TempDir() as root:
                code, out = Folder(root, profile_text=profile(CANARY)).facts()
        self.assertEqual(code, 0)
        self.assertIn("4. Our side", out)


def _main(argv):
    """scdash.py's main, loaded from its file (the script beside the package)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("scdash_cli_for_tests", str(lib.DASHBOARD / "scdash.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.main(argv)


class TheCommand(unittest.TestCase):
    def run_it(self, f, error, extra=()):
        tries = []

        def refuse(*a, **k):
            tries.append(a)
            raise error
        lib.write(f.data / "config.json", b'{"port": 47899}')
        buf = io.StringIO()
        with mock.patch.object(socket, "socket", refuse), contextlib.redirect_stdout(buf):
            code = _main(["telemetry-facts", "--log", str(f.log), "--live", str(f.live), "--data", str(f.data)]
                         + list(extra))
        return code, buf.getvalue(), tries

    def test_with_sockets_refused_and_no_service_it_completes(self):
        for error in (OSError("refused by the test"), RuntimeError("refused by the test")):
            with lib.TempDir() as root:
                f = Folder(root, profile_text=profile(CANARY), service_log="")
                code, out, _tries = self.run_it(f, error)
            self.assertEqual(code, 0, error)
            self.assertIn("the service is not running", out.lower())
            self.assertIn("4. Our side", out)
            self.assertNotIn(CANARY, out)

    def test_a_missing_log_is_exit_2(self):
        with lib.TempDir() as root:
            f = Folder(root)
            os.remove(f.log)
            err = io.StringIO()
            with contextlib.redirect_stderr(err), mock.patch.object(socket, "socket", side_effect=AssertionError):
                code = _main(["telemetry-facts", "--log", str(f.log), "--data", str(f.data)])
        self.assertEqual(code, 2)
        self.assertIn("No log at", err.getvalue())

    def test_log_alone_reads_the_game_side_from_its_folder(self):
        with lib.TempDir() as root:
            f = Folder(root, profile_text=profile(TYPED))
            lib.write(f.data / "config.json", b'{"port": 47899}')
            buf = io.StringIO()
            with mock.patch.object(socket, "socket", side_effect=OSError), contextlib.redirect_stdout(buf):
                code = _main(["telemetry-facts", "--log", str(f.log), "--data", str(f.data)])
        self.assertEqual(code, 0)
        self.assertIn("profile    found, 17 characters, shape: other", buf.getvalue())


class SourceSdk(unittest.TestCase):
    """Plan T1009 stage S4a: the source under the title; with "sdk" the game's side read switches
    only (read_game_side never called), and no passphrase fact from Python. Invented values."""

    def test_sdk_reads_the_switches_only_and_says_where_the_passphrase_facts_are(self):
        import tempfile
        from unittest import mock
        from scdash import telemetry_auth, telemetry_facts
        with tempfile.TemporaryDirectory(prefix="scdash-facts-sdk-") as d:
            d = Path(d)
            log = d / "Game.log"
            log.write_bytes(b"<2026-12-18T20:00:00.000Z> Invented first line\n")
            (d / "user.cfg").write_text("server.game.telemetry.enabled = 1\nserver.game.telemetry.passphrase = "
                                        "canary-facts-sdk\n", encoding="utf-8")
            with mock.patch.object(telemetry_auth, "read_game_side", side_effect=AssertionError("read_game_side")):
                code, out = telemetry_facts.facts(log, d, d / "data", environ={}, source="sdk")
            own_code, own = telemetry_facts.facts(log, d, d / "data", environ={})
        text = "\n".join(out)
        self.assertEqual(code, 0)
        self.assertEqual(out[1], "Source: sdk")
        self.assertIn("  enabled      True", text)
        self.assertIn("Passphrase: not read here (source sdk", text)
        self.assertNotIn("found, ", text)
        self.assertNotIn("canary-facts-sdk", text)
        self.assertEqual(own[1], "Source: own")
        self.assertIn("user.cfg   found, 16 characters, shape: generated", "\n".join(own))


if __name__ == "__main__":
    unittest.main()
