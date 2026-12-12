"""Tests for tools/headless.py. They start no real browser and cause no failed Windows sign-in.

    python tools/test_headless.py            (or: python -m unittest discover -s tools -p "test_headless.py")

Every test points the guard's state folder at a temporary folder (SCDASH_TESTBROWSER_STATE), fakes
the account reader, and replaces the process launch: in this process with a fake process on a fake
clock, in the tests that need two processes with real child Python processes whose stand-in browser
is a third Python that sleeps. Before any test runs, the module's launch seams are set to refuse and
the state folder to a temporary one, so a test that forgets its own fakes fails instead of launching.
One test calls the real read_account() and checks only its shape: a read, which cannot fail a sign-in.

Each requirement R1 to R13 of plan T350 §7 has tests named test_rN_...; the guard's tests run on
Windows only (the guard exists only there). Set HEADLESS_TOOL to test another copy of headless.py.
"""
import atexit
import datetime
import hashlib
import importlib.util
import inspect
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TOOL = Path(os.environ.get("HEADLESS_TOOL") or HERE / "headless.py").resolve()
spec = importlib.util.spec_from_file_location("headless", TOOL)
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

ON_WINDOWS = sys.platform == "win32"
COMPAT = "__COMPAT_LAYER"                       # Windows' compatibility layer: Edge relaunches under it (T475)
SEED = b'{"password_manager":{"os_password_blank":false,"os_password_last_changed":"15746918400000000"}}'
NOT_OBJECTS = {"not JSON": b"{not json", "a BOM before the seed": b"\xef\xbb\xbf" + SEED, "a list": b"[1]",
               "a string": b'"x"', "empty": b""}
BAD_READBACKS = {
    "missing": None,
    "not JSON": b"{not json",
    "a JSON number instead of the string": b'{"password_manager":{"os_password_blank":false,'
                                            b'"os_password_last_changed":15746918400000000}}',
    "the browser's write-back": b'{"password_manager":{"os_password_blank":false,'
                                b'"os_password_last_changed":"13250000000000000"}}',
    "blank true": b'{"password_manager":{"os_password_blank":true,"os_password_last_changed":"15746918400000000"}}',
    "blank 0, not false": b'{"password_manager":{"os_password_blank":0,"os_password_last_changed":"15746918400000000"}}',
    "no blank key": b'{"password_manager":{"os_password_last_changed":"15746918400000000"}}',
    "password_manager not an object": b'{"password_manager":"x"}',
    "a list": b"[1]",
}


def _refuse_launch(cmd, **kw):
    raise AssertionError("a test reached a real launch: %r" % (cmd,))


# Safety for the whole module: no real launch, no real state folder, no real account read by the guard.
_SAFE_STATE = tempfile.mkdtemp(prefix="headless-test-safe-")
atexit.register(shutil.rmtree, _SAFE_STATE, True)
os.environ[H.STATE_ENV] = str(Path(_SAFE_STATE) / "state")
H._popen = _refuse_launch
H._run = _refuse_launch
H.ACCOUNT_READER = lambda: {"bad": 0, "locked": False, "age_s": 1000}


def utc(*ymd):
    return datetime.datetime(*ymd, tzinfo=datetime.timezone.utc).timestamp()


class FakeProc:
    """A browser stand-in on the test's fake clock: alive until killed or `life` fake seconds passed."""

    def __init__(self, test, cmd, life):
        self.test, self.cmd, self.life, self.started, self.killed, self.waited = test, cmd, life, test.t, False, False

    def poll(self):
        if self.killed:
            return -9
        if self.life is not None and self.test.t - self.started >= self.life:
            return 0
        return None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        self.waited = True
        return self.poll()


class Base(unittest.TestCase):
    def patch(self, obj, name, value):
        p = mock.patch.object(obj, name, value)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="headless-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"
        env = mock.patch.dict(os.environ, {H.STATE_ENV: str(self.state)})
        env.start()
        self.addCleanup(env.stop)
        for k in [k for k in os.environ if k.upper() == COMPAT]:
            del os.environ[k]                   # the session's own (T475), if set: put back by env.stop
        self.t = 1800000000.0                  # an invented time (2027-01-15 UTC)
        self.bad, self.locked, self.age = 0, False, 3600
        self.reads, self.sleeps, self.launches, self.procs = 0, [], [], []
        self.on_read = self.on_sleep = self.on_launch = None
        self.proc_life = None
        self.patch(H, "ACCOUNT_READER", self.reader)
        self.patch(H, "_now", lambda: self.t)
        self.patch(H, "_sleep", self.fake_sleep)
        self.patch(H, "_popen", self.fake_popen)
        self.patch(H, "_run", self.fake_run)
        self.patch(H, "_WINDOWS", True)
        self.patch(H, "_last_bad", None)
        self.browser = self.tmp / "fakebrowser.exe"
        self.browser.write_bytes(b"not a browser, never run")
        self.prof = H.seed_profile(self.tmp / "prof")

    # fakes
    def reader(self):
        self.reads += 1
        if self.on_read:
            self.on_read(self.reads)
        return {"bad": self.bad, "locked": self.locked, "age_s": self.age}

    def fake_sleep(self, s):
        self.sleeps.append(s)
        self.t += s
        if self.on_sleep:
            self.on_sleep(len(self.sleeps))

    def fake_popen(self, cmd, **kw):
        self.launches.append(("popen", list(cmd), kw, H.in_launch()))
        if self.on_launch:
            self.on_launch(cmd)
        self.procs.append(FakeProc(self, cmd, self.proc_life))
        return self.procs[-1]

    def fake_run(self, cmd, **kw):
        self.launches.append(("run", list(cmd), kw, H.in_launch()))
        if self.on_launch:
            self.on_launch(cmd)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    # helpers
    def latch(self):
        return self.state / "TRIPPED.json"

    def proof(self):
        p = self.state / "proof.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def write_local_state(self, data):
        (self.prof / "Local State").write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())

    def lock_free(self):
        import msvcrt
        self.state.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.state / "canary.lock", os.O_RDWR | os.O_CREAT | os.O_BINARY)
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        else:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            return True
        finally:
            os.close(fd)

    def prove_first(self):
        """One canary start, so that a fresh proof exists; the record is cleared afterwards."""
        H.start(self.browser, self.prof)
        self.assertIsNotNone(self.proof())
        self.launches, self.sleeps = [], []


# ---------------------------------------------------------------------------------------------------
# R1, R2: the seed

class Seed(Base):
    def test_r1_seed_bytes_exact(self):
        p = H.seed_profile(self.tmp / "p")
        self.assertEqual((p / "Local State").read_bytes(), SEED)
        self.assertEqual(H._SEED_BYTES, SEED)
        self.assertEqual((p / "First Run").read_bytes(), b"")
        self.assertEqual(sorted(x.name for x in p.iterdir()), ["First Run", "Local State"])   # no temp left

    def test_r1_seed_value_is_a_string_of_2100_in_the_prefs_unit(self):
        v = json.loads(SEED)["password_manager"]["os_password_last_changed"]
        self.assertIsInstance(v, str)                       # a JSON number would read as absent
        self.assertEqual(v, H.SEED_LAST_CHANGED)
        # microseconds since 1601-01-01 UTC, the arithmetic checked against a known date first
        def pref_us(unix_s):
            return int(round(unix_s * 1000000)) + 11644473600 * 1000000
        self.assertEqual(pref_us(utc(2020, 1, 1)), 13222310400000000)
        self.assertEqual(pref_us(utc(2100, 1, 1)), int(v))
        self.assertNotIn("11644473600", TOOL.read_text(encoding="utf-8"))   # no date arithmetic in the helper
    def test_r1_an_existing_local_state_gets_the_two_keys_and_keeps_every_other(self):
        p = self.tmp / "p"
        p.mkdir()
        browser_doc = {"browser": {"enabled_labs_experiments": ["x"]}, "n": 12345678901234567890,
                       "password_manager": {"is_biometric_avaliable": False, "os_password_blank": True,
                                            "os_password_last_changed": "13250000000000000"}, "u": "\u00e9"}
        (p / "Local State").write_text(json.dumps(browser_doc), encoding="utf-8")
        H.seed_profile(p)
        want = json.loads(json.dumps(browser_doc))
        want["password_manager"].update(os_password_blank=False, os_password_last_changed=H.SEED_LAST_CHANGED)
        self.assertEqual(json.loads((p / "Local State").read_bytes()), want)
        self.assertTrue(H.seed_ok(p)[0])
        self.assertTrue((p / "First Run").exists())
        (p / "Local State").write_text('{"keep": 1, "password_manager": "not an object"}')
        H.seed_profile(p)
        self.assertEqual(json.loads((p / "Local State").read_bytes()),
                         {"keep": 1, "password_manager": {"os_password_blank": False,
                                                          "os_password_last_changed": H.SEED_LAST_CHANGED}})
        self.assertEqual(sorted(x.name for x in p.iterdir()), ["First Run", "Local State"])   # no temp left

    def test_r1_a_local_state_that_is_not_a_json_object_is_not_seeded(self):
        for name, data in NOT_OBJECTS.items():
            with self.subTest(name):
                (self.prof / "Local State").write_bytes(data)
                with self.assertRaises(H.NotSeeded):
                    H.seed_profile(self.prof)
                self.assertEqual((self.prof / "Local State").read_bytes(), data)

    def test_r1_a_lone_surrogate_in_local_state_is_not_seeded(self):
        (self.prof / "Local State").write_bytes(b'{"x": "\ud800", "password_manager": {}}')
        with self.assertRaises(H.NotSeeded):
            H.seed_profile(self.prof)

    def test_t649_nan_or_infinity_in_local_state_is_not_seeded_nor_read_back(self):
        """Review T648 item 3: Python's parser takes NaN and Infinity (and reads 1e999 as infinity),
        JSON does not, and the seed would write them back. Every read of a Local State refuses them:
        the seed (NotSeeded, the file left as it was), its read-back and prove's read of the pref."""
        seeded = json.loads(SEED)["password_manager"]
        cases = {"NaN": (b"NaN", "it holds NaN"), "Infinity": (b"Infinity", "it holds Infinity"),
                 "-Infinity": (b"-Infinity", "it holds -Infinity"),
                 "1e999": (b"1e999", "it holds the number 1e999"), "-1e999": (b"-1e999", "it holds the number -1e999")}
        for name, (raw, words) in cases.items():
            for where in ("top", "inside password_manager"):
                with self.subTest(name, where=where):
                    pm = b'"os_password_blank":false,"os_password_last_changed":"%s"' % H.SEED_LAST_CHANGED.encode()
                    if where == "top":
                        data = b'{"x":%s,"password_manager":{%s}}' % (raw, pm)
                    else:
                        data = b'{"password_manager":{"y":[1,%s],%s}}' % (raw, pm)
                    ls = self.prof / "Local State"
                    ls.write_bytes(data)
                    with self.assertRaises(H.NotSeeded) as cm:
                        H.seed_profile(self.prof)
                    self.assertIn("cannot be read as JSON (%s" % words, str(cm.exception))
                    self.assertEqual(ls.read_bytes(), data, "the file is left as it was")
                    ok, why = H.seed_ok(self.prof)
                    self.assertFalse(ok)
                    self.assertIn(words, why)
                    self.assertIsNone(H._pref_value(self.prof))
        # a finite float, a big integer and the word NaN inside a string are plain JSON: seeded as before
        ls = self.prof / "Local State"
        ls.write_bytes(b'{"f":1.5e300,"n":123456789012345678901234567890,"s":"NaN Infinity","password_manager":{}}')
        H.seed_profile(self.prof)
        doc = json.loads(ls.read_bytes())
        self.assertEqual((doc["f"], doc["n"], doc["s"]), (1.5e300, 123456789012345678901234567890, "NaN Infinity"))
        self.assertEqual(doc["password_manager"], seeded)
        self.assertEqual(H.seed_ok(self.prof), (True, "the two keys hold the seed"))
        self.assertEqual(H._pref_value(self.prof), H.SEED_LAST_CHANGED)

    def test_r1_an_unwritable_local_state_is_not_seeded(self):
        ls = self.prof / "Local State"
        ls.write_text('{"password_manager": {}}')
        os.chmod(ls, stat.S_IREAD)
        self.addCleanup(os.chmod, ls, stat.S_IREAD | stat.S_IWRITE)
        with self.assertRaises(H.NotSeeded):
            H.seed_profile(self.prof)
    def test_r1_existing_first_run_is_kept(self):
        p = self.tmp / "p"
        p.mkdir()
        (p / "First Run").write_bytes(b"x")
        H.seed_profile(p)
        self.assertEqual((p / "First Run").read_bytes(), b"x")
        self.assertEqual((p / "Local State").read_bytes(), SEED)

    def test_r1_off_windows_only_makes_the_folder(self):
        self.patch(H, "_WINDOWS", False)
        p = H.seed_profile(self.tmp / "a" / "b")
        self.assertTrue(p.is_dir())
        self.assertEqual(list(p.iterdir()), [])

    def test_r1_new_profile_is_a_seeded_temp_folder(self):
        self.patch(tempfile, "tempdir", str(self.tmp))
        p = H.new_profile("scdash-x-")
        self.assertEqual(p.parent, self.tmp)
        self.assertTrue(p.name.startswith("scdash-x-"))
        self.assertEqual((p / "Local State").read_bytes(), SEED)

    def test_r2_seed_ok_reads_back_the_two_keys(self):
        self.assertEqual(H.seed_ok(self.prof), (True, "the two keys hold the seed"))
        for name, data in BAD_READBACKS.items():
            with self.subTest(name):
                ls = self.prof / "Local State"
                if data is None:
                    ls.unlink()
                else:
                    ls.write_bytes(data)
                ok, why = H.seed_ok(self.prof)
                self.assertFalse(ok, name)
                self.assertTrue(why)
        self.assertEqual(list(inspect.signature(H.seed_ok).parameters), ["path"])



# ---------------------------------------------------------------------------------------------------
# R3: the command line

class Command(Base):
    def test_r3_command_is_the_plans_list(self):
        cmd = H.command("C:/b/browser.exe", "C:/p/prof", ["--remote-debugging-port=0", "about:blank"], ["Foo"])
        self.assertEqual(cmd, ["C:/b/browser.exe", "--headless=new", "--user-data-dir=C:/p/prof", "--disable-gpu",
                               "--no-first-run", "--no-default-browser-check",
                               "--disable-features=msWindowTabManagerPublic,Foo",
                               "--remote-debugging-port=0", "about:blank"])
        self.assertEqual(H.command(Path("b"), Path("p"))[:3], ["b", "--headless=new", "--user-data-dir=p"])
        self.assertEqual(H.SHARED_FLAGS, ("--headless=new", "--disable-gpu", "--no-first-run",
                                          "--no-default-browser-check"))

    def test_r3_one_merged_disable_features(self):
        cmd = H.command("b", "p", ["x"], ["A", "msWindowTabManagerPublic", "B,A", " C ", ""])
        features = [a for a in cmd if a.startswith("--disable-features")]
        self.assertEqual(features, ["--disable-features=msWindowTabManagerPublic,A,B,C"])
        self.assertEqual(H.command("b", "p")[6], "--disable-features=msWindowTabManagerPublic")

    def test_r3_refuses_args_that_restate_or_undo_the_shared_part(self):
        for a in ("--headless", "--headless=old", "--user-data-dir=C:/elsewhere", "--disable-features=X",
                  "--enable-gpu", "--use-gl=desktop", "--use-angle=d3d11", "--ignore-gpu-blocklist",
                  "--enable-gpu-rasterization",
                  # Chromium on Windows also takes -x and /x, and ignores a switch's case
                  "-user-data-dir=C:/elsewhere", "/user-data-dir=C:/elsewhere", "--USER-DATA-DIR=C:/x",
                  "--Headless=new", "-enable-gpu",
                  # and trims each argument first
                  " --user-data-dir=C:/elsewhere", "\t--headless=old", " --enable-gpu", "--use-gl=x "):
            with self.subTest(a):
                with self.assertRaises(ValueError):
                    H.command("b", "p", ["about:blank", a])

    def test_r3_allows_ordinary_args(self):
        args = ["--remote-debugging-port=0", "--screenshot=C:/out/x.png", "--window-size=1080,1920",
                "--dump-dom", "--hide-scrollbars", "--force-device-scale-factor=2", "about:blank",
                "file:///C:/x/page.html", "C:/x/page.html", "--"]
        self.assertEqual(H.command("b", "p", args)[7:], args)

    def test_r3_args_must_be_a_sequence_of_strings(self):
        with self.assertRaises(TypeError):
            H.command("b", "p", "--dump-dom")
        with self.assertRaises(TypeError):
            H.command("b", "p", (), "Foo")
        with self.assertRaises(TypeError):
            H.command("b", "p", [1])


# ---------------------------------------------------------------------------------------------------
# R5: the account read

class Account(Base):
    @unittest.skipUnless(ON_WINDOWS, "NetUserGetInfo exists only on Windows")
    def test_r5_real_read_account_shape(self):
        # The one real read (R14): NetUserGetInfo is a read and cannot fail a sign-in. The second read
        # shows the user comes from the process token, not from %USERNAME%. The raw fields show the
        # structure is read right (review T354 F3): its name is the token's user, 168 units a week.
        info = H._read_user_info()
        self.assertIsInstance(info, dict)
        self.assertTrue(info["token_user"])
        self.assertEqual(info["name"].casefold(), info["token_user"].casefold())
        self.assertEqual(info["units_per_week"], 168)
        self.assertNotEqual(info["bad"], 0xFFFFFFFF)
        for env in ({}, {"USERNAME": "no-such-user-invented"}):
            with mock.patch.dict(os.environ, env):
                acc = H.read_account()
            self.assertEqual(acc["bad"], info["bad"])
            self.assertIsInstance(acc, dict, env)
            self.assertEqual(set(acc), {"bad", "locked", "age_s"})
            self.assertIsInstance(acc["bad"], int)
            self.assertNotIsInstance(acc["bad"], bool)
            self.assertGreaterEqual(acc["bad"], 0)
            self.assertIsInstance(acc["locked"], bool)
            self.assertIsInstance(acc["age_s"], int)
            self.assertGreaterEqual(acc["age_s"], 0)

    def test_r5_off_windows_none(self):
        self.patch(H, "_WINDOWS", False)
        with mock.patch.object(H, "_read_user_info", side_effect=AssertionError("called")) as m:
            self.assertIsNone(H.read_account())
        m.assert_not_called()

    def test_r5_any_failure_is_none(self):
        with mock.patch.object(H.ctypes, "WinDLL", side_effect=OSError("no dll"), create=True):
            self.assertIsNone(H.read_account())
        with mock.patch.object(H, "_read_user_info", side_effect=ValueError("bad")):
            self.assertIsNone(H.read_account())
        with mock.patch.object(H, "_read_user_info", return_value=None):
            self.assertIsNone(H.read_account())

    def test_r5_the_structure_read_must_hold_what_it_must(self):
        good = {"token_user": "Invented", "name": "invented", "units_per_week": 168, "bad": 2, "flags": 0x211,
                "age_s": 1234}
        bad_cases = {"another user": {"name": "someone-else"}, "no name": {"name": None},
                     "no token user": {"token_user": ""}, "units per week not 168": {"units_per_week": 167},
                     "count unknown (0xFFFFFFFF)": {"bad": 0xFFFFFFFF}}
        with mock.patch.object(H, "_read_user_info", return_value=good):
            self.assertEqual(H.read_account(), {"bad": 2, "locked": True, "age_s": 1234})
        with mock.patch.object(H, "_read_user_info", return_value=dict(good, flags=0x201)):
            self.assertFalse(H.read_account()["locked"])
        for name, change in bad_cases.items():
            with self.subTest(name):
                with mock.patch.object(H, "_read_user_info", return_value=dict(good, **change)):
                    self.assertIsNone(H.read_account())

    def test_r5_the_helper_attempts_no_sign_in(self):
        src = TOOL.read_text(encoding="utf-8")
        code = "\n".join(line for line in src.splitlines() if not line.lstrip().startswith("#"))
        code = re.sub(r'"""[\s\S]*?"""', "", code)      # docstrings name LogonUser to explain it
        for word in ("LogonUser", "LsaLogon", "CredUI", "CreateProcessWithLogon", "WNetAddConnection"):
            self.assertNotIn(word, code)
        self.assertEqual(set(re.findall(r"\b(?:advapi|net)\.(\w+)", code)),
                         {"GetUserNameW", "NetUserGetInfo", "NetApiBufferFree"})
        self.assertNotIn("USERNAME", code)


# ---------------------------------------------------------------------------------------------------
# The guard (Windows only)

@unittest.skipUnless(ON_WINDOWS, "the guard exists only on Windows")
class Launch(Base):
    def test_r4_start_and_run_launch_exactly_command(self):
        args, off = ["--remote-debugging-port=0", "about:blank"], ["Foo"]
        want = H.command(self.browser, self.prof, args, off)
        H.start(self.browser, self.prof, args, off, stdout=subprocess.DEVNULL)      # the canary
        H.start(self.browser, self.prof, args, off)                                 # proven
        H.run(self.browser, self.prof, args, off, timeout=5, capture_output=True)
        self.assertEqual([x[1] for x in self.launches], [want, want, want])
        self.assertEqual(self.launches[0][2], {"stdout": subprocess.DEVNULL})
        self.assertEqual(self.launches[2][2], {"timeout": 5, "capture_output": True})

    def test_r4_no_public_function_takes_a_finished_command_line(self):
        surface = {"SEED_LAST_CHANGED", "SHARED_FLAGS", "ALWAYS_OFF", "CANARY_S", "PROOF_TTL_S", "OBSERVE_S",
                   "LOCK_WAIT_S", "STATE_ENV", "seed_profile", "new_profile", "seed_ok", "command", "start", "run",
                   "ended", "in_launch", "read_account", "status", "GuardTripped", "GuardUnavailable", "NotSeeded",
                   "CanaryEnded", "ACCOUNT_READER"}
        self.assertEqual(set(H.__all__), surface)
        defined = {n for n, v in vars(H).items() if not n.startswith("_")
                   and (inspect.isfunction(v) or inspect.isclass(v)) and v.__module__ == H.__name__}
        self.assertLessEqual(defined, surface)
        self.assertEqual(list(inspect.signature(H.start).parameters),
                         ["browser", "profile", "args", "disable_features", "popen_kw"])
        self.assertEqual(list(inspect.signature(H.run).parameters),
                         ["browser", "profile", "args", "disable_features", "timeout", "run_kw"])
        for kw in ({"executable": "C:/other.exe"}, {"shell": True}):
            with self.subTest(kw):
                with self.assertRaises(ValueError):
                    H.start(self.browser, self.prof, **kw)
                with self.assertRaises(ValueError):
                    H.run(self.browser, self.prof, **kw)
        self.assertEqual(self.launches, [])

    def test_r11_off_windows_launches_with_the_same_command_and_no_guard(self):
        self.patch(H, "_WINDOWS", False)
        self.patch(H, "ACCOUNT_READER", mock.Mock(side_effect=AssertionError("the guard read the account")))
        self.state.mkdir()
        self.latch().write_text("{}")                     # a latch is not looked at off Windows
        bare = self.tmp / "bare"
        bare.mkdir()                                       # not seeded: no seed check off Windows
        want = H.command(self.browser, bare, ["about:blank"])
        H.start(self.browser, bare, ["about:blank"])
        H.run(self.browser, bare, ["about:blank"], timeout=7)
        H.ended()
        self.assertEqual([x[1] for x in self.launches], [want, want])
        self.assertEqual(self.launches[1][2], {"timeout": 7})
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["TRIPPED.json"])
        self.assertEqual(self.sleeps, [])

    def test_r12_in_launch_only_inside_the_helpers_call(self):
        self.assertFalse(H.in_launch())
        other = []

        def look(cmd):
            t = threading.Thread(target=lambda: other.append(H.in_launch()))
            t.start()
            t.join()

        self.on_launch = look
        H.start(self.browser, self.prof)
        H.run(self.browser, self.prof)
        self.assertEqual([x[3] for x in self.launches], [True, True])
        self.assertEqual(other, [False, False])            # per thread
        self.assertFalse(H.in_launch())
        self.on_launch = mock.Mock(side_effect=OSError("no such file"))
        with self.assertRaises(OSError):
            H.run(self.browser, self.prof)
        self.assertFalse(H.in_launch())


@unittest.skipUnless(ON_WINDOWS, "the guard exists only on Windows")
class Checks(Base):
    def assert_nothing_started(self):
        self.assertEqual(self.launches, [])
        self.assertIsNone(self.proof())

    def test_r2_start_and_run_seed_every_launch(self):
        ls = self.prof / "Local State"
        for fn in (H.start, H.run):
            with self.subTest(fn=fn.__name__):
                # the browser's own write-back and other keys: set again, kept
                ls.write_text(json.dumps({"other": 7, "password_manager": {
                    "os_password_blank": False, "os_password_last_changed": "13250000000000000"}}))
                fn(self.browser, self.prof)
                doc = json.loads(ls.read_bytes())
                self.assertEqual(doc["other"], 7)
                self.assertEqual(doc["password_manager"]["os_password_last_changed"], H.SEED_LAST_CHANGED)
                ls.unlink()                                  # missing: written new
                fn(self.browser, self.prof)
                self.assertEqual(ls.read_bytes(), SEED)
        self.assertEqual(len(self.launches), 4)

    def test_r2_start_and_run_refuse_what_cannot_be_seeded(self):
        ls = self.prof / "Local State"
        for fn in (H.start, H.run):
            for name, data in NOT_OBJECTS.items():
                with self.subTest(name, fn=fn.__name__):
                    ls.write_bytes(data)
                    with self.assertRaises(H.NotSeeded):
                        fn(self.browser, self.prof)
                    self.assert_nothing_started()
                    self.assertTrue(self.lock_free())
                    self.assertFalse(H.in_launch())
            with self.subTest("unwritable", fn=fn.__name__):
                ls.write_text('{"password_manager": {}}')
                os.chmod(ls, stat.S_IREAD)
                try:
                    with self.assertRaises(H.NotSeeded):
                        fn(self.browser, self.prof)
                finally:
                    os.chmod(ls, stat.S_IREAD | stat.S_IWRITE)
                self.assert_nothing_started()
        self.assertFalse(self.latch().exists())

    def test_r2_the_read_back_decides(self):
        # Should the seeding not take, the read-back refuses: a number for the string, the browser's value.
        self.patch(H, "seed_profile", lambda path: Path(path))
        for name, data in BAD_READBACKS.items():
            for fn in (H.start, H.run):
                with self.subTest(name, fn=fn.__name__):
                    ls = self.prof / "Local State"
                    if data is None:
                        ls.unlink(missing_ok=True)
                    else:
                        ls.write_bytes(data)
                    with self.assertRaises(H.NotSeeded):
                        fn(self.browser, self.prof)
                    self.assert_nothing_started()
    def test_r6_unreadable_account_starts_nothing(self):
        cases = {"None": lambda: None, "raises": mock.Mock(side_effect=OSError("x")),
                 "no lock flag": lambda: {"bad": 0, "age_s": 5}, "negative": lambda: {"bad": -1, "locked": False,
                                                                                      "age_s": 5},
                 "a string": lambda: {"bad": "0", "locked": False, "age_s": 5},
                 "a bool count": lambda: {"bad": False, "locked": False, "age_s": 5}}
        for name, reader in cases.items():
            self.patch(H, "ACCOUNT_READER", reader)
            for fn in (H.start, H.run):
                with self.subTest(name, fn=fn.__name__):
                    with self.assertRaises(H.GuardUnavailable):
                        fn(self.browser, self.prof)
                    self.assert_nothing_started()
        self.assertFalse(self.latch().exists())
        self.assertFalse((self.state / "counter.json").exists())

    def test_r7_the_latch_refuses_start_run_and_prove(self):
        self.state.mkdir()
        self.latch().write_text('{"when": "earlier"}')
        for fn in (H.start, H.run):
            with self.assertRaises(H.GuardTripped) as cm:
                fn(self.browser, self.prof)
            self.assertIn(str(self.latch()), str(cm.exception))
        out = []
        self.assertEqual(H._main(["prove", str(self.browser)], out.append), 1)
        self.assertIn(str(self.latch()), "\n".join(out))
        with self.assertRaises(H.GuardTripped):
            H.ended()
        self.assert_nothing_started()
        self.assertEqual(self.latch().read_text(), '{"when": "earlier"}')

    def test_r8_own_process_rise_trips_with_the_latch_fields(self):
        H.ended()
        self.bad = 1
        with self.assertRaises(H.GuardTripped) as cm:
            H.ended()
        self.assertIn(str(self.latch()), str(cm.exception))
        self.assertIn("from 0 to 1", str(cm.exception))
        rec = json.loads(self.latch().read_text(encoding="utf-8"))
        self.assertEqual(set(rec), {"when", "before", "after", "locked", "where", "browser", "pid", "cwd", "helper"})
        self.assertEqual((rec["before"], rec["after"], rec["locked"], rec["where"]), (0, 1, False, "ended"))
        self.assertEqual(rec["pid"], os.getpid())
        self.assertEqual(rec["cwd"], os.getcwd())
        self.assertEqual(Path(rec["helper"]), TOOL)
        self.assertEqual(rec["when"], time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.t)))

    def test_r8_counter_json_rise_trips_a_fresh_process(self):
        self.state.mkdir()
        for age, trips in ((600, True), (601, False)):
            with self.subTest(age=age):
                self.patch(H, "_last_bad", None)
                (self.state / "counter.json").write_text(json.dumps({"bad": 0, "at": self.t - age}))
                self.bad = 1
                if trips:
                    with self.assertRaises(H.GuardTripped):
                        H.ended()
                    self.assertTrue(self.latch().exists())
                    self.latch().unlink()
                else:
                    with self.assertRaises(H.GuardUnavailable):    # older than OBSERVE_S: no last value
                        H.ended()
                    self.assertFalse(self.latch().exists())
                    rec = json.loads((self.state / "counter.json").read_text())
                    self.assertEqual(rec, {"bad": 1, "at": self.t})     # every read is recorded
    def test_r8_this_processs_own_base_outlives_a_stale_counter_json(self):
        H.ended()
        self.t += 700                                      # counter.json is now older than OBSERVE_S
        self.bad = 1
        with self.assertRaises(H.GuardTripped):
            H.ended()

    def test_r10_a_rise_in_the_hold_kills_the_canarys_browser(self):
        self.on_sleep = lambda n: setattr(self, "bad", 1) if n == 3 else None
        with self.assertRaises(H.GuardTripped):
            H.start(self.browser, self.prof)
        self.assertTrue(self.procs[0].killed)

    def test_r8_a_set_lock_flag_trips_without_a_rise(self):
        self.locked = True
        with self.assertRaises(H.GuardTripped) as cm:
            H.start(self.browser, self.prof)
        self.assertIn("LOCKED", str(cm.exception))
        self.assertTrue(json.loads(self.latch().read_text())["locked"])
        self.assertEqual(self.launches, [])

    def test_r8_the_first_latch_is_kept(self):
        H.ended()
        self.bad = 1
        with self.assertRaises(H.GuardTripped):
            H.ended()
        first = self.latch().read_bytes()
        self.patch(H, "_refuse_if_latched", lambda d: None)     # a second process that looked just before
        self.bad = 2
        with self.assertRaises(H.GuardTripped) as cm:
            H.ended()
        self.assertIn("already set by an earlier trip", str(cm.exception))
        self.assertEqual(self.latch().read_bytes(), first)

    def test_r8_0_is_clean_and_a_fall_to_0_is_clean(self):
        self.patch(H, "_last_bad", 3)
        H.ended()
        H.ended()
        self.assertEqual(json.loads((self.state / "counter.json").read_text())["bad"], 0)
        self.assertFalse(self.latch().exists())

    def test_r8_a_count_not_0_that_has_not_moved_refuses_without_a_latch(self):
        self.bad = 2
        with self.assertRaises(H.GuardUnavailable) as cm:          # no last value known
            H.ended()
        self.assertIn("next good Windows sign-in", str(cm.exception))
        self.assertIn("no earlier value known", str(cm.exception))
        with self.assertRaises(H.GuardUnavailable) as cm:          # the same as the last read
            H.ended()
        self.assertIn("the same as the last known value", str(cm.exception))
        self.assertFalse(self.latch().exists())
        self.assertEqual(json.loads((self.state / "counter.json").read_text())["bad"], 2)

    def test_r8_this_processs_read_comes_before_counter_json(self):
        self.state.mkdir()
        (self.state / "counter.json").write_text(json.dumps({"bad": 1, "at": self.t - 5}))
        self.bad = 1
        with self.assertRaises(H.GuardUnavailable):                # p from counter.json: the same
            H.ended()
        self.assertFalse(self.latch().exists())
        self.patch(H, "_last_bad", 0)                              # p from this process: 0 -> 1
        with self.assertRaises(H.GuardTripped):
            H.ended()
    def test_r8_a_fall_to_a_count_that_is_not_0_trips(self):
        # Windows sets the count to 1, not up, on a bad password more than ten minutes after the last
        # (review T354 F1): 3 then 1 can be a new failed sign-in.
        self.patch(H, "_last_bad", 3)
        self.bad = 1
        with self.assertRaises(H.GuardTripped) as cm:
            H.ended()
        self.assertIn("fell from 3 to 1", str(cm.exception))
        rec = json.loads(self.latch().read_text())
        self.assertEqual((rec["before"], rec["after"]), (3, 1))
    def test_r8_a_fall_against_counter_json_trips_a_fresh_process(self):
        self.state.mkdir()
        (self.state / "counter.json").write_text(json.dumps({"bad": 2, "at": self.t - 30}))
        self.bad = 1
        with self.assertRaises(H.GuardTripped):
            H.ended()

    def test_r8_a_proven_start_or_run_at_2_with_no_last_value_is_refused(self):
        self.prove_first()
        for fn in (H.start, H.run):
            with self.subTest(fn=fn.__name__):
                self.patch(H, "_last_bad", None)
                (self.state / "counter.json").unlink(missing_ok=True)
                self.bad = 2
                with self.assertRaises(H.GuardUnavailable):
                    fn(self.browser, self.prof)
        self.assertEqual(self.launches, [])
        self.assertFalse(self.latch().exists())

    def test_r8_a_file_in_the_state_path_is_not_taken_for_a_latch(self):
        self.state.write_text("a file where the state folder should be")
        with self.assertRaises(H.GuardTripped) as cm:
            H._trip(self.state, 0, 1, False, "test", None)
        self.assertIn("COULD NOT BE WRITTEN", str(cm.exception))
        self.assertNotIn("already set", str(cm.exception))

    def test_r8_a_rise_after_a_good_sign_in_trips(self):
        self.patch(H, "_last_bad", 3)
        H.ended()
        self.bad = 1
        with self.assertRaises(H.GuardTripped):
            H.ended()
    def test_r8_no_launch_at_all_unless_the_count_is_0(self):
        self.bad = 2                                       # a count left over: no last value known
        for fn in (H.start, H.run):
            with self.subTest(fn=fn.__name__):
                with self.assertRaises(H.GuardUnavailable) as cm:
                    fn(self.browser, self.prof)
                self.assertIn("next good Windows sign-in", str(cm.exception))
        out = []
        self.assertEqual(H._main(["prove", str(self.browser)], out.append), 1)
        self.assertIn("not 0", "\n".join(out))
        self.assert_nothing_started()
        self.assertFalse(self.latch().exists())
        self.assertTrue(self.lock_free())
        # a proven start too: proved at 0, then a count of 1 with the last known value 1
        self.bad = 0
        self.patch(H, "_last_bad", None)
        (self.state / "counter.json").unlink()
        self.prove_first()
        self.patch(H, "_last_bad", 1)
        self.bad = 1
        for fn in (H.start, H.run):
            with self.assertRaises(H.GuardUnavailable):
                fn(self.browser, self.prof)
        self.assertEqual(self.launches, [])
        self.assertFalse(self.latch().exists())
    def test_r10_the_count_is_read_again_once_the_lock_is_had(self):
        self.on_read = lambda n: setattr(self, "bad", 1) if n == 2 else None
        with self.assertRaises(H.GuardTripped):
            H.start(self.browser, self.prof)
        self.assertEqual(self.launches, [])
        self.assertEqual(json.loads(self.latch().read_text())["where"], "before start, lock had")
    def test_r8_a_latch_that_cannot_be_written_still_raises(self):
        H.ended()
        self.bad = 1
        with mock.patch.object(H.os, "open", side_effect=PermissionError("denied")):
            with self.assertRaises(H.GuardTripped) as cm:
                H.ended()
        self.assertIn("COULD NOT BE WRITTEN", str(cm.exception))

    def test_r9_a_check_before_start_and_before_run(self):
        for fn in (H.start, H.run):
            with self.subTest(fn=fn.__name__):
                self.bad = 0
                self.patch(H, "_last_bad", 0)
                self.bad = 1
                with self.assertRaises(H.GuardTripped):
                    fn(self.browser, self.prof)
                self.assertEqual(self.launches, [])
                self.assertEqual(json.loads(self.latch().read_text())["where"], "before %s" % fn.__name__)
                self.latch().unlink()
                (self.state / "counter.json").unlink(missing_ok=True)

    def test_r9_a_check_after_every_run(self):
        for proven in (False, True):
            with self.subTest(proven=proven):
                self.patch(H, "_last_bad", None)
                self.bad = 0
                (self.state / "counter.json").unlink(missing_ok=True)
                if proven:
                    self.prove_first()
                self.on_launch = lambda cmd: setattr(self, "bad", 1)     # the browser's sign-in
                with self.assertRaises(H.GuardTripped):
                    H.run(self.browser, self.prof)
                self.assertEqual(len(self.launches), 1)
                self.assertEqual(json.loads(self.latch().read_text())["where"], "after run")
                self.latch().unlink()
                self.on_launch = None

    def test_r9_the_canary_hold_checks_every_half_second_and_at_its_end(self):
        H.start(self.browser, self.prof)
        self.assertEqual(self.sleeps, [0.5] * 20)
        self.assertEqual(self.reads, 1 + 1 + 20 + 1)       # before, lock had, each 0.5 s, the end

    def test_r9_ended_checks(self):
        H.ended()
        self.assertEqual(self.reads, 1)
        self.bad = 2
        with self.assertRaises(H.GuardTripped):
            H.ended()


@unittest.skipUnless(ON_WINDOWS, "the guard exists only on Windows")
class Canary(Base):
    def test_r10_an_unproven_start_is_a_held_canary_and_writes_the_proof(self):
        proc = H.start(self.browser, self.prof)
        self.assertIsNone(proc.poll())
        self.assertEqual(self.t, 1800000000.0 + H.CANARY_S)
        st = self.browser.stat()
        self.assertEqual(self.proof(), {"browser": str(self.browser.resolve()), "size": st.st_size,
                                        "mtime_ns": st.st_mtime_ns,
                                        "helper_sha256": hashlib.sha256(TOOL.read_bytes()).hexdigest(),
                                        "at": self.t, "held_s": 10.0})
        self.assertTrue(self.lock_free())

    def test_r10_a_fresh_proof_starts_at_once(self):
        self.prove_first()
        self.t += 599
        H.start(self.browser, self.prof)
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(self.sleeps, [])

    def test_r10_a_proof_is_tied_to_the_browser_file_the_helper_and_ten_minutes(self):
        other = self.tmp / "other" / "fakebrowser.exe"
        other.parent.mkdir()

        def bigger():                                      # size only: the old mtime put back
            st = self.browser.stat()
            self.browser.write_bytes(self.browser.read_bytes() + b"!")
            os.utime(self.browser, ns=(st.st_atime_ns, st.st_mtime_ns))
            self.assertEqual(self.browser.stat().st_mtime_ns, st.st_mtime_ns)

        def newer():
            st = self.browser.stat()
            os.utime(self.browser, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))

        cases = {"other size": (bigger, self.browser), "other mtime": (newer, self.browser),
                 "601 s old": (lambda: setattr(self, "t", self.t + 601), self.browser),
                 "another file with the same size and time": (lambda: shutil.copy2(self.browser, other), other),
                 "another helper": (lambda: self.patch(H, "_helper_sha256", lambda: "0" * 64), self.browser)}
        for name, (change, browser) in cases.items():
            with self.subTest(name):
                self.prove_first()
                change()
                H.start(browser, self.prof)
                self.assertEqual(self.sleeps, [0.5] * 20, name)

    def test_r10_a_rise_in_the_hold_kills_the_canary_and_trips(self):
        self.on_sleep = lambda n: setattr(self, "bad", 1) if n == 7 else None
        with self.assertRaises(H.GuardTripped):
            H.start(self.browser, self.prof)
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(len(self.sleeps), 7)
        self.assertEqual(json.loads(self.latch().read_text())["where"], "canary hold")
        self.assertIsNone(self.proof())
        self.assertTrue(self.lock_free())
        self.assertFalse(H.in_launch())

    def test_r10_a_rise_seen_only_at_the_end_check_kills_and_trips(self):
        killed = []
        real = self.fake_popen

        def popen(cmd, **kw):
            p = real(cmd, **kw)
            p.kill = lambda: killed.append(True) or setattr(p, "killed", True)
            return p

        self.patch(H, "_popen", popen)
        self.on_read = lambda n: setattr(self, "bad", 1) if n == 23 else None
        with self.assertRaises(H.GuardTripped):
            H.start(self.browser, self.prof)
        self.assertEqual(killed, [True])
        self.assertEqual(json.loads(self.latch().read_text())["where"], "canary end")
        self.assertIsNone(self.proof())

    def test_r10_a_started_process_that_ends_in_the_hold_is_watched_to_the_end_and_refused(self):
        # T475: was "returned as it is" after a watch that stopped with it (a relaunching Edge's
        # launcher ends at 0.5 s while its child, the browser, runs on): now the full hold, then refused.
        self.proc_life = 3.0
        with self.assertRaises(H.CanaryEnded) as cm:
            H.start(self.browser, self.prof)
        self.assertIsInstance(cm.exception, H.GuardUnavailable)    # every caller that stops on one stops
        self.assertIn("ended 3.0 s into its 10 s hold, with exit code 0", str(cm.exception))
        self.assertEqual(self.sleeps, [0.5] * 20)          # the whole hold, not 6 reads
        self.assertEqual(self.reads, 1 + 1 + 20 + 1)
        self.assertEqual((self.procs[0].poll(), self.procs[0].killed, self.procs[0].waited), (0, False, True))
        self.assertIsNone(self.proof())
        self.assertFalse(self.latch().exists())
        self.assertTrue(self.lock_free())
        self.assertFalse(H.in_launch())

    def test_r10_a_rise_after_the_started_process_ended_is_still_caught_in_the_hold(self):
        self.proc_life = 0.5                               # a relaunching Edge's launcher (T473)
        self.on_sleep = lambda n: setattr(self, "bad", 1) if n == 15 else None
        with self.assertRaises(H.GuardTripped):
            H.start(self.browser, self.prof)
        self.assertEqual(len(self.sleeps), 15)
        self.assertEqual(json.loads(self.latch().read_text())["where"], "canary hold")
        self.assertIsNone(self.proof())
        self.assertTrue(self.lock_free())

    def test_r10_a_started_process_that_ends_just_before_the_end_check_is_refused(self):
        real = self.fake_popen

        def popen(cmd, **kw):
            p = real(cmd, **kw)
            p.poll = lambda: 0 if self.reads >= 23 else None          # ends during the end check
            return p
        self.patch(H, "_popen", popen)
        with self.assertRaises(H.CanaryEnded) as cm:
            H.start(self.browser, self.prof)
        self.assertIn("ended 10.0 s into", str(cm.exception))
        self.assertIsNone(self.proof())

    def test_r10_the_lock_is_dropped_when_the_hold_raises(self):
        self.on_read = lambda n: setattr(self, "ACCOUNT_FAILS", True) if n == 4 else None
        real = self.reader
        self.patch(H, "ACCOUNT_READER", lambda: None if getattr(self, "ACCOUNT_FAILS", False) else real())
        with self.assertRaises(H.GuardUnavailable):
            H.start(self.browser, self.prof)
        self.assertEqual(len(self.procs), 1)
        self.assertTrue(self.procs[0].killed)              # what start leaves behind when it raises: nothing
        self.assertIsNone(self.proof())
        self.assertFalse(self.latch().exists())            # an unreadable count is no trip
        self.assertTrue(self.lock_free())
        self.assertFalse(H.in_launch())
        self.ACCOUNT_FAILS = False
        self.launches, self.sleeps = [], []
        H.start(self.browser, self.prof)                   # gets the lock at once, and is a canary again
        self.assertEqual(self.sleeps, [0.5] * 20)

    def test_r10_run_reads_the_count_again_once_the_lock_is_had(self):
        self.on_read = lambda n: setattr(self, "bad", 1) if n == 2 else None
        with self.assertRaises(H.GuardTripped):
            H.run(self.browser, self.prof)
        self.assertEqual(self.launches, [])
        self.assertEqual(json.loads(self.latch().read_text())["where"], "before run, lock had")

    def test_r10_a_proof_dated_in_the_future_is_not_fresh(self):
        self.prove_first()
        rec = self.proof()
        rec["at"] = self.t + 5
        (self.state / "proof.json").write_text(json.dumps(rec))
        H.start(self.browser, self.prof)
        self.assertEqual(self.sleeps, [0.5] * 20)

    def test_r10_an_interrupt_in_the_hold_kills_drops_the_lock_and_goes_on(self):
        def interrupt(n):
            if n == 5:
                raise KeyboardInterrupt
        self.on_sleep = interrupt
        with self.assertRaises(KeyboardInterrupt):
            H.start(self.browser, self.prof)
        self.assertTrue(self.procs[0].killed)
        self.assertTrue(self.procs[0].waited)
        self.assertIsNone(self.proof())
        self.assertFalse(self.latch().exists())
        self.assertTrue(self.lock_free())
        self.assertFalse(H.in_launch())

    def test_r10_an_error_while_the_proof_is_made_kills_and_goes_on(self):
        # A failed replace of proof.json is ignored (best effort: no proof, the browser returned);
        # anything raised while the proof is made ends the canary like any error in the hold.
        self.patch(H, "_write_proof", mock.Mock(side_effect=OSError("the browser file went away")))
        with self.assertRaises(OSError):
            H.start(self.browser, self.prof)
        self.assertTrue(self.procs[0].killed and self.procs[0].waited)
        self.assertTrue(self.lock_free())

    def test_r10_a_proof_replace_that_fails_is_ignored(self):
        real = os.replace
        def replace(a, b):
            if Path(b).name == "proof.json":
                raise PermissionError("held by a reader")
            return real(a, b)
        with mock.patch.object(H.os, "replace", replace):
            proc = H.start(self.browser, self.prof)
        self.assertIsNone(proc.poll())                     # the canary passed: its browser is returned
        self.assertIsNone(self.proof())
        self.assertEqual([x for x in self.state.iterdir() if x.name.endswith(".tmp")], [])
        self.sleeps = []
        H.start(self.browser, self.prof)                   # no proof: the next start is a canary again
        self.assertEqual(self.sleeps, [0.5] * 20)
    def test_r10_a_latch_set_elsewhere_during_the_hold_kills_and_is_kept(self):
        self.on_sleep = lambda n: self.latch().write_text('{"by": "another process"}') if n == 4 else None
        with self.assertRaises(H.GuardTripped):
            H.start(self.browser, self.prof)
        self.assertTrue(self.procs[0].killed)
        self.assertIsNone(self.proof())
        self.assertEqual(self.latch().read_text(), '{"by": "another process"}')
        self.assertTrue(self.lock_free())

    def test_r10_run_without_a_proof_runs_under_the_lock_and_writes_no_proof(self):
        held = []
        self.on_launch = lambda cmd: held.append(not self.lock_free())
        H.run(self.browser, self.prof)
        self.assertEqual(held, [True])
        self.assertIsNone(self.proof())
        self.assertEqual(self.sleeps, [])
        self.prove_first()
        held.clear()
        H.run(self.browser, self.prof)                     # proven: not under the lock
        self.assertEqual(held, [False])


@unittest.skipUnless(ON_WINDOWS, "the guard exists only on Windows")
class Relaunch(Base):
    """T475: Edge with `__COMPAT_LAYER` in its environment relaunches itself (T473, seen 2026-12-08:
    the started process exits with 0 within 0.5 s, its child is the browser). The stand-in does the
    same, judged by the environment the launch gives it: `env=`, else this process's own."""

    def setUp(self):
        super().setUp()
        self.children = []
        self.patch(H, "_popen", self.relaunching_popen)
        self.patch(tempfile, "tempdir", str(self.tmp))     # prove's profile goes here

    def relaunching_popen(self, cmd, **kw):
        env = kw["env"] if "env" in kw else os.environ
        layer = any(k.upper() == COMPAT for k in env)
        self.launches.append(("popen", list(cmd), kw, layer))
        if self.on_launch:
            self.on_launch(cmd)
        if layer:                                          # the browser runs on as the child
            self.children.append(FakeProc(self, list(cmd) + ["--edge-skip-compat-layer-relaunch"], None))
        self.procs.append(FakeProc(self, cmd, 0.5 if layer else None))
        return self.procs[-1]

    def test_t475_with_the_layer_set_the_canary_holds_the_real_browser_and_proves(self):
        os.environ[COMPAT] = "RunAsInvoker"               # as in a VS Code session; put back by Base
        proc = H.start(self.browser, self.prof)
        self.assertEqual([x[3] for x in self.launches], [False], "the browser was given the layer")
        self.assertEqual(self.children, [], "the browser relaunched itself")
        self.assertIsNone(proc.poll(), "the process returned is not the browser")
        self.assertEqual(self.sleeps, [0.5] * 20)
        self.assertEqual(self.proof()["held_s"], 10.0)
        self.assertEqual(os.environ[COMPAT], "RunAsInvoker", "this process's own environment is not changed")

    def test_t475_the_layer_is_left_out_of_every_launch_in_any_case_and_from_a_callers_env(self):
        self.on_launch = StatusAndProve.write_back(self)
        for name in (COMPAT, "__compat_layer", "__Compat_Layer"):
            with self.subTest(name):
                self.launches = []
                os.environ[name] = "RunAsInvoker"
                given = {"PATH": "p", name: "RunAsInvoker", "KEEP": "1"}
                H.start(self.browser, self.prof)                       # the canary
                H.start(self.browser, self.prof, env=given)            # proven
                H.run(self.browser, self.prof, env=given)
                H.run(self.browser, self.prof)
                self.assertEqual(H._main(["prove", str(self.browser), "--hold", "1"], lambda s: None), 0)
                kws = [x[2] for x in self.launches]
                self.assertEqual(len(kws), 5)
                for kw in kws:
                    self.assertFalse(any(k.upper() == COMPAT for k in kw["env"]), kw)
                self.assertEqual(kws[1]["env"], {"PATH": "p", "KEEP": "1"})
                self.assertEqual(kws[2]["env"], {"PATH": "p", "KEEP": "1"})
                self.assertEqual(kws[0]["env"]["PATH"], os.environ["PATH"])  # the rest of its own
                self.assertEqual(given[name], "RunAsInvoker", "the caller's env is not changed")
                self.assertEqual(self.children, [])
                del os.environ[name]
                (self.state / "proof.json").unlink()

    def test_t475_without_the_layer_a_launch_is_left_as_the_caller_made_it(self):
        given = {"PATH": "p"}
        H.start(self.browser, self.prof, stdout=subprocess.DEVNULL)
        H.start(self.browser, self.prof, env=given)
        self.assertEqual(self.launches[0][2], {"stdout": subprocess.DEVNULL})
        self.assertIs(self.launches[1][2]["env"], given)

    def test_t475_a_start_that_finds_a_proof_once_it_has_the_lock_leaves_the_layer_out_too(self):
        # review GR, F2 (mutation H16): the launch after the lock, when another process proved it meanwhile
        os.environ[COMPAT] = "RunAsInvoker"
        fresh = iter([False, True])
        self.patch(H, "_proof_fresh", lambda d, browser: next(fresh))
        proc = H.start(self.browser, self.prof)
        self.assertEqual(self.sleeps, [], "no canary hold: the proof was found once the lock was had")
        self.assertEqual(len(self.launches), 1)
        given = self.launches[0][2].get("env", os.environ)          # no env=: it inherits this process's
        self.assertFalse(any(k.upper() == COMPAT for k in given), "the browser was given the layer")
        self.assertEqual(self.children, [])
        self.assertIsNone(proc.poll())

    def test_t475_off_windows_the_layer_is_left_out_too(self):
        self.patch(H, "_WINDOWS", False)
        os.environ[COMPAT] = "RunAsInvoker"
        H.start(self.browser, self.prof)
        H.run(self.browser, self.prof, timeout=7)
        self.assertEqual([any(k.upper() == COMPAT for k in x[2]["env"]) for x in self.launches], [False, False])


# ---------------------------------------------------------------------------------------------------
# Real child processes

CHILD = r'''
import importlib.util, json, os, subprocess, sys, time
from pathlib import Path
tool, work, action = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
spec = importlib.util.spec_from_file_location("headless", tool)
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
H.ACCOUNT_READER = lambda: json.loads((work / "count.json").read_text())
stand_ins, held = [], []
def popen(cmd, **kw):
    with open(work / "launches.txt", "a") as f:
        f.write(json.dumps({"pid": os.getpid(), "t": time.time()}) + "\n")
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    stand_ins.append(p)
    return p
def refuse(cmd, **kw):
    raise AssertionError("run in a child")
H._popen, H._run = popen, refuse
H.CANARY_S = float(os.environ.get("CHILD_CANARY_S", "1.5"))
real_hold = H._hold
def hold(*a):
    held.append(time.time())
    return real_hold(*a)
H._hold = hold
code = 0
try:
    if action == "ended":
        H.ended()
    elif action == "start":
        while not (work / "go").exists():
            time.sleep(0.005)
        H.start(sys.argv[4], sys.argv[5])
        with open(work / "starts.txt", "a") as f:
            f.write(json.dumps({"pid": os.getpid(), "held": len(held)}) + "\n")
    elif action == "status":
        code = H._main(["status"])
    elif action == "hold-lock":
        import msvcrt
        d = Path(os.environ[H.STATE_ENV])
        d.mkdir(parents=True, exist_ok=True)
        fd = os.open(d / "canary.lock", os.O_RDWR | os.O_CREAT | os.O_BINARY)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        (work / "locked").write_text("1")
        time.sleep(120)
except H.GuardTripped as e:
    print("TRIPPED", e)
    code = 5
except H.GuardUnavailable as e:
    print("UNAVAILABLE", e)
    code = 6
finally:
    for p in stand_ins:
        p.kill()
        p.wait()
sys.exit(code)
'''


@unittest.skipUnless(ON_WINDOWS, "the guard exists only on Windows")
class Processes(Base):
    def setUp(self):
        super().setUp()
        self.work = self.tmp / "work"
        self.work.mkdir()
        (self.work / "child.py").write_text(CHILD, encoding="utf-8")
        self.count(0)

    def count(self, bad, locked=False):
        (self.work / "count.json").write_text(json.dumps({"bad": bad, "locked": locked, "age_s": 3600}))

    def child(self, *args, cwd=None, wait=True):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CHILD_CANARY_S="1.5")
        env[H.STATE_ENV] = str(self.state)
        cmd = [sys.executable, str(self.work / "child.py"), str(TOOL), str(self.work)] + [str(a) for a in args]
        p = subprocess.Popen(cmd, cwd=str(cwd or self.tmp), env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT)
        if not wait:
            def stop():
                if p.poll() is None:
                    p.kill()
                if p.stdout is not None and not p.stdout.closed:
                    p.communicate(timeout=30)
                else:
                    p.wait(timeout=30)
            self.addCleanup(stop)
            return p
        out, _ = p.communicate(timeout=60)
        return p.returncode, out.decode("utf-8", "replace")

    def lines(self, name):
        p = self.work / name
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def hold_lock(self):
        p = self.child("hold-lock", wait=False)
        deadline = time.time() + 30
        while not (self.work / "locked").exists():
            self.assertIsNone(p.poll(), "the lock holder ended early")
            self.assertLess(time.time(), deadline)
            time.sleep(0.02)
        return p

    def test_r8_a_rise_is_seen_across_processes(self):
        code, out = self.child("ended")
        self.assertEqual(code, 0, out)
        self.count(1)
        code, out = self.child("ended")
        self.assertEqual(code, 5, out)
        self.assertIn("from 0 to 1", out)
        self.assertTrue(self.latch().exists())

    def test_r7_the_latch_refuses_another_process_in_another_folder(self):
        self.state.mkdir()
        self.latch().write_text('{"when": "earlier"}')
        (self.work / "go").write_text("")
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        code, out = self.child("start", self.browser, self.prof, cwd=elsewhere)
        self.assertEqual(code, 5, out)
        self.assertIn(str(self.latch()), " ".join(out.split()))
        self.assertEqual(self.lines("launches.txt"), [])

    def test_r10_two_processes_without_a_proof_make_one_canary(self):
        prof2 = H.seed_profile(self.tmp / "prof2")
        a = self.child("start", self.browser, self.prof, wait=False)
        b = self.child("start", self.browser, prof2, wait=False)
        time.sleep(0.5)                                    # both started and waiting at the barrier
        (self.work / "go").write_text("")
        for p in (a, b):
            out, _ = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, out)
        launches = sorted(x["t"] for x in self.lines("launches.txt"))
        starts = self.lines("starts.txt")
        self.assertEqual(len(launches), 2)
        self.assertEqual(sorted(x["held"] for x in starts), [0, 1])     # one canary, one proven start
        self.assertGreaterEqual(launches[1] - launches[0], 1.5)        # the second waited out the hold
        self.assertIsNotNone(self.proof())

    def test_r10_a_start_waits_for_the_lock_at_most_lock_wait_s(self):
        holder = self.hold_lock()
        self.patch(H, "LOCK_WAIT_S", 1.0)
        with self.assertRaises(H.GuardUnavailable) as cm:
            H.start(self.browser, self.prof)
        self.assertIn("canary lock", str(cm.exception))
        self.assertEqual(self.sleeps, [0.25] * 4)
        self.assertEqual(self.launches, [])
        out = []
        self.assertEqual(H._main(["prove", str(self.browser)], out.append), 1)    # prove refuses too
        holder.kill()                                      # Windows drops a dead process's lock
        holder.communicate()
        deadline = time.time() + 10
        while not self.lock_free():
            self.assertLess(time.time(), deadline, "the dead holder's lock was not dropped")
            time.sleep(0.05)
        self.sleeps = []
        H.start(self.browser, self.prof)
        self.assertEqual(self.sleeps, [0.5] * 20)

    def test_r13_status_from_another_process_writes_nothing(self):
        code, out = self.child("status")
        self.assertEqual(code, 0, out)
        self.assertIn("not made yet", out)
        self.assertIn("bad-password count 0", out)
        self.assertFalse(self.state.exists())


# ---------------------------------------------------------------------------------------------------
# R13: status and prove

@unittest.skipUnless(ON_WINDOWS, "the guard exists only on Windows")
class StatusAndProve(Base):
    def setUp(self):
        super().setUp()
        self.patch(tempfile, "tempdir", str(self.tmp))     # prove's profile goes here, to be seen removed

    def write_back(self, value="13250000000000000"):
        def go(cmd):
            prof = Path(next(a for a in cmd if a.startswith("--user-data-dir=")).split("=", 1)[1])
            (prof / "Local State").write_text(json.dumps({"password_manager": {
                "os_password_blank": False, "os_password_last_changed": value}}))
        return go

    def prove(self, *extra):
        out = []
        code = H._main(["prove", str(self.browser)] + list(extra), out.append)
        return code, "\n".join(out)

    def leftovers(self):
        return [p.name for p in self.tmp.iterdir() if p.name.startswith("scdash-prove-")]

    def test_r13_status_reads_only(self):
        st = H.status()
        self.assertFalse(st["state_dir_exists"])
        self.assertEqual(st["account"], {"bad": 0, "locked": False, "age_s": 3600})
        self.assertEqual((st["latch"], st["counter"], st["proof"]), (None, None, None))
        out = []
        self.assertEqual(H._main(["status"], out.append), 0)
        text = "\n".join(out)
        self.assertIn("not made yet", text)
        self.assertIn("latch:        none", text)
        self.assertFalse(self.state.exists())
        self.assertEqual(self.launches, [])

    def test_r13_status_shows_the_latch_the_count_and_the_proof_and_changes_nothing(self):
        H.start(self.browser, self.prof)                   # writes counter.json and proof.json
        self.state.joinpath("TRIPPED.json").write_text('{"when": "2026-01-02 03:04:05", "after": 1}')
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.state.iterdir()}
        self.launches = []
        st = H.status()
        self.assertIn("2026-01-02 03:04:05", st["latch"]["text"])
        self.assertEqual(st["counter"]["bad"], 0)
        self.assertIsNone(st["proof"]["fresh_why_not"])
        out = []
        H._main(["status"], out.append)
        text = "\n".join(out)
        self.assertIn("SET", text)
        self.assertIn("fresh", text)
        self.assertEqual({p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.state.iterdir()}, before)
        self.assertEqual(self.launches, [])

    def test_r13_prove_proven(self):
        self.on_launch = self.write_back()
        code, out = self.prove()
        self.assertEqual(code, 0, out)
        self.assertIn("PROVEN", out)
        self.assertIn("write-back seen 0.5 s after the start", out)
        self.assertEqual(self.launches[0][1][-2:], ["--remote-debugging-port=0", "about:blank"])
        self.assertTrue(Path(self.launches[0][1][2].split("=", 1)[1]).name.startswith("scdash-prove-"))
        self.assertEqual(len(self.sleeps), 120)            # 60 s, read every 0.5 s
        self.assertEqual(self.proof()["held_s"], 60.0)
        self.assertEqual(self.leftovers(), [])
        self.assertTrue(self.lock_free())

    def test_r13_prove_not_proven(self):
        code, out = self.prove("--hold", "5")
        self.assertEqual(code, 3, out)
        self.assertIn("NOT PROVEN", out)
        self.assertEqual(len(self.sleeps), 10)
        self.assertIsNone(self.proof())
        self.assertEqual(self.leftovers(), [])

    def test_r13_an_unreadable_write_back_is_not_proof(self):
        def garbage(cmd):
            prof = Path(next(a for a in cmd if a.startswith("--user-data-dir=")).split("=", 1)[1])
            (prof / "Local State").write_bytes(b"{half written")
        self.on_launch = garbage
        code, out = self.prove("--hold", "2")
        self.assertEqual(code, 3, out)

    def test_r13_prove_failed(self):
        self.on_launch = self.write_back()
        self.on_sleep = lambda n: setattr(self, "bad", 1) if n == 10 else None
        code, out = self.prove()
        self.assertEqual(code, 2, out)
        self.assertIn("FAILED", out)
        self.assertTrue(self.procs[0].killed)
        self.assertEqual(len(self.sleeps), 10)
        self.assertTrue(self.latch().exists())
        self.assertEqual(json.loads(self.latch().read_text())["where"], "prove hold")
        self.assertIsNone(self.proof())
        self.assertEqual(self.leftovers(), [])
        self.assertTrue(self.lock_free())

    def test_r13_prove_reads_the_count_again_once_the_lock_is_had(self):
        self.on_read = lambda n: setattr(self, "bad", 1) if n == 2 else None
        code, out = self.prove()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.launches, [])
        self.assertEqual(json.loads(self.latch().read_text())["where"], "prove, lock had")

    def test_r13_prove_says_its_browser_was_killed_when_the_count_turns_unreadable(self):
        real = self.reader
        self.patch(H, "ACCOUNT_READER", lambda: None if self.reads >= 4 else real())
        code, out = self.prove()
        self.assertEqual(code, 1, out)
        self.assertTrue(self.procs[0].killed)
        self.assertIn("was killed", out)
        self.assertNotIn("no headless browser was started", out)     # a browser was started
        self.assertFalse(self.latch().exists())
        self.assertEqual(self.leftovers(), [])

    def test_r13_prove_exit_mode_writes_no_proof(self):
        self.on_launch = self.write_back()
        self.proc_life = 2.0
        code, out = self.prove("--exit")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.launches[0][1][-2:], ["--dump-dom", "about:blank"])
        self.assertEqual(len(self.sleeps), 4)
        self.assertIsNone(self.proof())
        self.assertEqual(self.leftovers(), [])

    def test_r13_prove_refusals_exit_1(self):
        self.patch(H, "ACCOUNT_READER", lambda: None)
        self.assertEqual(self.prove()[0], 1)
        self.patch(H, "ACCOUNT_READER", self.reader)
        for hold in ("0", "-1", "nan", "inf"):
            self.assertEqual(self.prove("--hold", hold)[0], 1, hold)
        with mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                H._main(["prove"])
        self.assertEqual(cm.exception.code, 1)
        self.patch(H, "_WINDOWS", False)
        self.assertEqual(self.prove()[0], 1)
        self.assertEqual(self.launches, [])
        self.assertEqual(self.leftovers(), [])


if __name__ == "__main__":
    unittest.main()
