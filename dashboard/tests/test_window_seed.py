"""The window's profile is seeded against the Windows sign-in check before every launch (T647, the
user's yes to plan T627's question U1, Dec 11).

A Chromium browser starting from a profile folder whose `Local State` holds no answer newer than
the Windows password tries a Windows sign-in with an empty password (T345). `window.open_window`,
the one way `open` and the service's window with the game start the dashboard's browser, seeds a
profile not in use just before the launch (`window.seed_for_launch`: tools/headless.py's
`seed_profile`, read back with `seed_ok`), and starts nothing when the seed does not hold.

No real browser is started and no window is shown. The opener's own tests give it a launcher that
records the command line and reads the profile's seed at that moment; the service's opener
(`GameWindow._open_for_game_inner`) gets the same launcher, with nothing reaching Windows; `open`
runs as the command, against a real instance, with a stand-in "browser" behind a `.cmd` that
records the profile's `Local State` as it found it when it started. Every profile folder is a
temporary one. The default profile folder is only ever looked at with LOCALAPPDATA moved to a
temporary folder, and the user's real one is stood in for (`window.real_default_profiles`), except
in `TheRealFolder`, which hands the real one to the opener with the seed and the launch replaced by
recorders that touch nothing, to see it refused under the tests' fence (T649)."""
import contextlib
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_open as to
import test_service_helpers as h
import test_window_game as twg
from scdash import window, winutil

HL = window.headless_module()          # tools/headless.py, the module open_window seeds with
REAL_SEED_OK = HL.seed_ok              # the Recorder's own read, never counted among the calls
BROWSER = Path("C:/b/msedge.exe")
PREFS = b'{"browser":{"app_window_placement":{"127.0.0.1_":{"left":1,"top":2}}},"theme":"kept"}'
OTHER_STATE = {"browser": {"enabled_labs_experiments": ["x"]},
               "password_manager": {"os_password_blank": True, "os_password_last_changed": "13300000000000000",
                                    "other": 2},
               "profile": {"info_cache": {"Default": {"name": "kept"}}}}


def local_state(profile):
    p = Path(profile) / "Local State"
    return json.loads(p.read_bytes().decode("utf-8")) if p.exists() else None


class Recorder:
    """A launcher for `open_window`: records each command line and whether the profile held the seed
    when it was called (`headless.seed_ok`, read at that moment), and the order of the helper's calls
    around it (`calls`, filled by `watch`)."""

    def __init__(self, profile, proc=None):
        self.profile, self.proc = profile, proc
        self.cmds, self.seed_at_launch, self.calls = [], [], []

    def __call__(self, cmd):
        self.calls.append("launch")
        self.cmds.append(cmd)
        self.seed_at_launch.append(REAL_SEED_OK(self.profile)[0] if (Path(self.profile) / "Local State").exists()
                                   else None)
        return self.proc or to.FakeProc(alive=False)

    def watch(self):
        """Wrap the helper's two calls so that `calls` records them, in order, with the launch."""
        real_seed, real_ok = HL.seed_profile, HL.seed_ok

        def seed(path):
            self.calls.append("seed_profile")
            return real_seed(path)

        def ok(path):
            self.calls.append("seed_ok")
            return real_ok(path)
        return mock.patch.multiple(HL, seed_profile=seed, seed_ok=ok)


class SeedCase(unittest.TestCase):
    def setUp(self):
        self._td = lib.TempDir()
        self.d = self._td.__enter__()
        self.addCleanup(self._td.__exit__, None, None, None)
        self.profile = self.d / "profile"
        self.place = window.placement([])
        self.said = []

    def run_opener(self, launcher, pages=lambda: 0, profile=None, place=None, retry_ms=500):
        clock = to.FakeClock()
        return window.open_window(BROWSER, profile or self.profile, "http://127.0.0.1:1/", pages, retry_ms,
                                  place or self.place, say=self.said.append, launcher=launcher, clock=clock,
                                  sleep=clock.sleep)


@unittest.skipUnless(winutil.IS_WINDOWS, "the sign-in check and its seed are in Windows' build alone")
class TheOpener(SeedCase):
    """`window.open_window`, the one opener of `open` and the service."""

    def test_the_seed_then_its_check_then_the_launch(self):
        rec = Recorder(self.profile)
        with rec.watch():
            res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertEqual(rec.calls, ["seed_profile", "seed_ok", "launch"])
        self.assertEqual(rec.seed_at_launch, [True], "the profile held the seed when the browser was started")
        pm = local_state(self.profile)["password_manager"]
        self.assertIs(pm["os_password_blank"], False)
        self.assertEqual(pm["os_password_last_changed"], HL.SEED_LAST_CHANGED)
        self.assertTrue((self.profile / "First Run").is_file())

    def test_every_launch_is_seeded_again(self):
        """Edge writes its own answer back over the seed while it runs: the next launch seeds again."""
        rec = Recorder(self.profile)
        self.run_opener(rec)
        doc = local_state(self.profile)
        doc["password_manager"]["os_password_last_changed"] = "13400000000000000"   # Edge's own write-back
        (self.profile / "Local State").write_bytes(json.dumps(doc).encode("utf-8"))
        self.assertFalse(HL.seed_ok(self.profile)[0])
        res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertEqual(rec.seed_at_launch, [True, True])

    def test_only_the_two_keys_change_and_nothing_else_in_the_profile(self):
        """What the seed writes into a real profile: the two keys in Local State, every other key kept;
        `First Run` made when absent; the place and the page's settings (in Default) untouched."""
        self.profile.mkdir()
        (self.profile / "Local State").write_bytes(json.dumps(OTHER_STATE).encode("utf-8"))
        (self.profile / "Default").mkdir()
        (self.profile / "Default" / "Preferences").write_bytes(PREFS)
        storage = self.profile / "Default" / "Local Storage" / "leveldb"
        storage.mkdir(parents=True)
        (storage / "000003.log").write_bytes(b"theme=dark")
        before = {p.relative_to(self.profile): p.read_bytes() for p in self.profile.rglob("*") if p.is_file()}
        res = self.run_opener(Recorder(self.profile))
        self.assertEqual(res["outcome"], "opened", res)
        after = {p.relative_to(self.profile): p.read_bytes() for p in self.profile.rglob("*") if p.is_file()}
        self.assertEqual(set(after) - set(before), {Path("First Run")})
        self.assertEqual(after[Path("First Run")], b"")
        for rel in before:
            if rel != Path("Local State"):
                self.assertEqual(after[rel], before[rel], rel)
        want = json.loads(json.dumps(OTHER_STATE))
        want["password_manager"].update(os_password_blank=False, os_password_last_changed=HL.SEED_LAST_CHANGED)
        self.assertEqual(local_state(self.profile), want)

    def test_a_local_state_that_is_not_json_starts_nothing(self):
        self.profile.mkdir()
        (self.profile / "Local State").write_bytes(b"{not json")
        rec = Recorder(self.profile)
        res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "refused", res)
        self.assertEqual(rec.cmds, [], "nothing was started")
        self.assertTrue(res["text"].startswith("Nothing was started: the window's browser profile %s" % self.profile),
                        res["text"])
        self.assertIn("cannot be read as JSON (JSONDecodeError)", res["text"])
        self.assertIn("Windows sign-in", res["text"])
        self.assertEqual((self.profile / "Local State").read_bytes(), b"{not json", "the file was left as it was")

    def test_a_seed_that_does_not_read_back_starts_nothing(self):
        rec = Recorder(self.profile)
        with mock.patch.object(HL, "seed_ok", lambda p: (False, "the seed went missing")):
            res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "refused", res)
        self.assertEqual(rec.cmds, [])
        self.assertEqual(res["text"], window.SEED_REFUSED % (self.profile, "the seed went missing"))

    def test_a_check_that_raises_or_answers_oddly_starts_nothing(self):
        def boom(p):
            raise RuntimeError("no")
        for ok, words in ((boom, "could not be read back (RuntimeError)"), (lambda p: ("yes", "odd"), "(odd)")):
            rec = Recorder(self.profile)
            with mock.patch.object(HL, "seed_ok", ok):
                res = self.run_opener(rec)
            self.assertEqual((res["outcome"], rec.cmds), ("refused", []), words)
            self.assertIn(words, res["text"])

    def test_a_folder_that_cannot_be_made_starts_nothing(self):
        self.profile.write_bytes(b"a file where the folder should be")
        rec = Recorder(self.profile)
        res = self.run_opener(rec)
        self.assertEqual((res["outcome"], rec.cmds), ("refused", []), res)
        self.assertIn("the folder could not be made or written (FileExistsError", res["text"])

    def test_no_helper_starts_nothing(self):
        def gone():
            raise FileNotFoundError(2, "no such file")
        rec = Recorder(self.profile)
        with mock.patch.object(window, "headless_module", gone):
            res = self.run_opener(rec)
        self.assertEqual((res["outcome"], rec.cmds), ("refused", []), res)
        self.assertIn("tools/headless.py, which prepares it, could not be loaded (FileNotFoundError)", res["text"])
        self.assertFalse(self.profile.exists())

    def test_a_ticket_is_made_only_after_the_seed_held(self):
        """Stage 4b-C's ticket comes after the seed: a refused seed makes none."""
        self.profile.mkdir()
        (self.profile / "Local State").write_bytes(b"[]")            # JSON, but not an object
        made = []
        res = window.open_window(BROWSER, self.profile, "http://127.0.0.1:1/", lambda: 0, 500, self.place,
                                 launcher=Recorder(self.profile), clock=to.FakeClock(),
                                 ticket=lambda: made.append("t") or "abc")
        self.assertEqual(res["outcome"], "refused", res)
        self.assertIn("is not a JSON object", res["text"])
        self.assertEqual(made, [])

    def test_a_batch_problem_is_refused_before_the_seed(self):
        prof = self.d / "a&b" / "profile"
        rec = Recorder(prof)
        res = window.open_window(Path("C:/b/browser.cmd"), prof, "http://127.0.0.1:1/", lambda: 0, 500, self.place,
                                 launcher=rec, clock=to.FakeClock())
        self.assertEqual(res["outcome"], "refused", res)
        self.assertIn("batch file", res["text"])
        self.assertFalse(prof.exists(), "nothing was written")


@unittest.skipUnless(winutil.IS_WINDOWS, "the sign-in check and its seed are in Windows' build alone")
class InUse(SeedCase):
    """A profile in use is not seeded: its browser runs, keeps Local State itself, and a launch goes to it."""

    def test_a_profile_in_use_with_no_page_is_not_seeded(self):
        self.profile.mkdir()
        window.lock_file(self.profile).write_bytes(b"")
        rec = Recorder(self.profile)
        with rec.watch():
            res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertGreater(res["waited"], 0, "it waited for a page first")
        self.assertEqual(rec.calls, ["launch"], "no seed: the launch is handed to the running browser")
        self.assertFalse((self.profile / "Local State").exists())

    def test_a_profile_in_use_now_is_not_seeded_though_it_was_free_at_the_decision(self):
        """The profile is read again just before the seed: a browser that started from it after the
        decision keeps its Local State."""
        self.profile.mkdir()

        def place():
            window.lock_file(self.profile).write_bytes(b"")          # a browser starts from it meanwhile
            return self.place
        rec = Recorder(self.profile)
        with rec.watch():
            res = self.run_opener(rec, place=place)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertEqual(rec.calls, ["launch"])
        self.assertFalse((self.profile / "Local State").exists())

    def test_a_profile_whose_browser_ended_while_it_waited_is_seeded(self):
        self.profile.mkdir()
        lf = window.lock_file(self.profile)
        lf.write_bytes(b"")
        looks = []

        def pages():
            looks.append(1)
            if len(looks) == 2:
                lf.unlink()                                          # its browser ended during the wait
            return 0
        rec = Recorder(self.profile)
        res = self.run_opener(rec, pages=pages)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertEqual(rec.seed_at_launch, [True])

    def test_a_stale_lock_file_does_not_stop_the_seed(self):
        """A lock file older than the last Windows start (a power cut) is no browser running."""
        self.profile.mkdir()
        window.lock_file(self.profile).write_bytes(b"")
        rec = Recorder(self.profile)
        with mock.patch.object(winutil, "boot_time", return_value=time.time() + 60):
            res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertEqual(rec.seed_at_launch, [True])


class TheFence(SeedCase):
    """Under the tests' fence (SCDASH_TEST_NO_GAME, set for every test process) a browser is never
    started on the user's real default profile folder, however it is spelled: `open_window` refuses
    it before anything else (T649, review T648 F1). Every other folder is seeded and launched as
    without the fence, the default moved to a temporary folder included."""

    def setUp(self):
        super().setUp()
        self.assertTrue(os.environ.get(window.FENCE_ENV), "scdash_testlib sets the fence")
        self.lad = self.d / "localappdata"
        self.env = mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.lad)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.default = window.profile_dir(None)

    def test_a_moved_default_profile_is_seeded_and_opened_under_the_fence(self):
        self.assertEqual(self.default, self.lad / "scdash" / "browser")
        rec = Recorder(self.default)
        with rec.watch():
            res = self.run_opener(rec, profile=self.default)
        self.assertEqual(res["outcome"], "opened", res)
        if winutil.IS_WINDOWS:
            self.assertEqual(rec.calls, ["seed_profile", "seed_ok", "launch"])
            self.assertEqual(rec.seed_at_launch, [True])
        else:
            self.assertEqual(rec.calls, ["seed_profile", "launch"])
        self.assertTrue(self.default.is_dir())

    def test_a_stand_in_for_the_real_folder_is_refused_however_spelled(self):
        real = self.d / "real-localappdata" / "scdash" / "browser"   # stands in for the user's real folder
        spellings = [real, str(real), str(real).upper(), str(real).lower(), str(real) + os.sep]
        if winutil.IS_WINDOWS:
            spellings += ["\\\\?\\" + str(real), str(real).replace("\\", "/")]
        for spelled in spellings:
            with self.subTest(spelled=spelled):
                rec = Recorder(real)
                self.said.clear()
                with mock.patch.object(window, "real_default_profiles", return_value=[real]), rec.watch():
                    res = self.run_opener(rec, profile=spelled)
                self.assertEqual(res["outcome"], "refused", res)
                self.assertEqual(res["text"], window.FENCE_REFUSED % (window.FENCE_ENV, spelled))
                self.assertEqual((rec.calls, rec.cmds, res["cmd"]), ([], [], None), "nothing seeded or started")
                self.assertEqual(self.said, [])
                self.assertFalse(real.parent.parent.exists(), "nothing made")

    def test_a_stand_in_for_the_real_folder_in_use_is_refused_too(self):
        """In use, a launch would be handed to the browser running from it: refused all the same."""
        real = self.d / "real-localappdata" / "scdash" / "browser"
        for pages in (0, 1):
            with self.subTest(pages=pages):
                rec = Recorder(real)
                with mock.patch.object(window, "real_default_profiles", return_value=[real]), \
                        mock.patch.object(window, "profile_in_use", return_value=True), rec.watch():
                    res = self.run_opener(rec, profile=real, pages=lambda: pages)
                self.assertEqual(res["outcome"], "refused", res)
                self.assertEqual((rec.calls, rec.cmds), ([], []))

    def test_a_real_folder_that_cannot_be_worked_out_is_refused(self):
        rec = Recorder(self.profile)
        with mock.patch.object(window, "real_default_profiles", side_effect=OSError("no known folder")), rec.watch():
            res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "refused", res)
        self.assertEqual((rec.calls, rec.cmds), ([], []))

    @unittest.skipUnless(winutil.IS_WINDOWS, "the seed's keys")
    def test_without_the_fence_the_default_and_the_stand_in_are_seeded(self):
        """The fence is what refuses: the live service and `open` seed and open the default folder."""
        real = self.d / "real-localappdata" / "scdash" / "browser"
        for folder in (self.default, real):
            with self.subTest(folder=folder):
                rec = Recorder(folder)
                with mock.patch.dict(os.environ, {window.FENCE_ENV: ""}), \
                        mock.patch.object(window, "real_default_profiles", return_value=[real]):
                    res = self.run_opener(rec, profile=folder)
                self.assertEqual(res["outcome"], "opened", res)
                self.assertEqual(rec.seed_at_launch, [True])

    @unittest.skipUnless(winutil.IS_WINDOWS, "the seed's keys")
    def test_another_folder_is_seeded_under_the_fence(self):
        rec = Recorder(self.profile)
        res = self.run_opener(rec)
        self.assertEqual(res["outcome"], "opened", res)
        self.assertEqual(rec.seed_at_launch, [True])


class NoWrite:
    """A launcher, and the helper's two seed calls, that record and touch nothing: for the user's real
    folder, which no test may write or start a browser on, even with the code under test broken."""

    def __init__(self):
        self.calls = []

    def __call__(self, cmd):
        self.calls.append(("launch", cmd))
        return to.FakeProc(alive=False)

    def watch(self):
        def seed(path):
            self.calls.append(("seed_profile", str(path)))
            return Path(path)

        def ok(path):
            self.calls.append(("seed_ok", str(path)))
            return True, "the two keys hold the seed"
        return mock.patch.multiple(HL, seed_profile=seed, seed_ok=ok)


class TheRealFolder(SeedCase):
    """T649: the user's own default profile folder, as `real_default_profiles` finds it (the
    environment this process started with, and Windows' known folder; no stand-in), is never launched
    on under the fence, however it is spelled, with LOCALAPPDATA moved or not, from either source
    alone. Nothing here can write in it or start anything: the seed and the launch are recorders."""

    def spellings(self, folder):
        text = str(folder)
        out = [folder, text, text.upper(), text.lower(), text + os.sep]
        if winutil.IS_WINDOWS:
            out += ["\\\\?\\" + text, text.replace("\\", "/")]
        return out

    def refused(self, folder):
        nw = NoWrite()
        with nw.watch():
            res = self.run_opener(nw, profile=folder)
        self.assertEqual(res["outcome"], "refused", res)
        self.assertEqual(res["text"], window.FENCE_REFUSED % (window.FENCE_ENV, folder))
        self.assertEqual(nw.calls, [], "the user's real folder was seeded or launched on")

    def test_the_real_folder_is_never_launched_on_under_the_fence(self):
        self.assertTrue(os.environ.get(window.FENCE_ENV), "scdash_testlib sets the fence")
        reals = window.real_default_profiles()
        self.assertTrue(reals, "a real default folder is known here")
        moved = {"as started": {}, "LOCALAPPDATA moved": {"LOCALAPPDATA": str(self.d / "lad")}}
        for case, env in moved.items():
            for real in reals:
                for spelled in self.spellings(real):
                    with self.subTest(case, spelled=spelled), mock.patch.dict(os.environ, env):
                        self.refused(spelled)

    def test_each_source_alone_still_refuses(self):
        alone = {"the start environment": (winutil, "_known_folder", None),
                 "the known folder": (window, "_start_variable", None)}
        if not winutil.IS_WINDOWS:
            del alone["the known folder"]
        for source, (obj, name, value) in alone.items():
            with mock.patch.object(obj, name, return_value=value), \
                    mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.d / "lad")}):
                reals = window.real_default_profiles()
                self.assertEqual(len(reals), 1, source)
                with self.subTest(source=source):
                    self.refused(reals[0])


class TheMovedStart(SeedCase):
    """T649: a process started with LOCALAPPDATA moved into the temporary folder (test_open's
    `scdash.py open` runs so) has that folder as its start environment's default; it is the test's,
    and is seeded and launched. Stood in for here by `_start_variable` and the known folder."""

    def setUp(self):
        super().setUp()
        self.lad = self.d / "lad"
        self.moved = self.lad / "scdash" / "browser"
        self.elsewhere = self.d / "known-localappdata"

    def start_env(self, known):
        return [mock.patch.object(window, "_start_variable",
                                  side_effect=lambda name: str(self.lad) if name.upper() == "LOCALAPPDATA" else None),
                mock.patch.object(winutil, "_known_folder", return_value=None if known is None else str(known)),
                mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.lad)})]

    def opener(self, known, *extra):
        rec = Recorder(self.moved)
        with contextlib.ExitStack() as stack:
            for p in self.start_env(known) + list(extra):
                stack.enter_context(p)
            self.assertIn(window._folder_key(self.moved), [window._folder_key(p) for p in window.real_default_profiles()])
            stack.enter_context(rec.watch())
            res = self.run_opener(rec, profile=self.moved)
        return res, rec

    def test_the_moved_start_default_inside_the_temporary_folder_is_seeded_and_opened(self):
        for known in (self.elsewhere, None):
            with self.subTest(known=known):
                res, rec = self.opener(known)
                self.assertEqual(res["outcome"], "opened", res)
                self.assertEqual(rec.calls, ["seed_profile", "seed_ok", "launch"] if winutil.IS_WINDOWS
                                 else ["seed_profile", "launch"])

    def test_outside_the_temporary_folder_it_is_the_users_and_refused(self):
        res, rec = self.opener(self.elsewhere, mock.patch.object(window, "_temp_folder",
                                                                 return_value=str(self.d / "other-temp")))
        self.assertEqual(res["outcome"], "refused", res)
        self.assertEqual((rec.calls, rec.cmds), ([], []))

    def test_when_it_is_also_the_known_folders_it_is_refused(self):
        res, rec = self.opener(self.lad)
        self.assertEqual(res["outcome"], "refused", res)
        self.assertEqual((rec.calls, rec.cmds), ([], []))


class TheHelper(unittest.TestCase):
    def test_it_is_this_repos_tools_headless(self):
        self.assertEqual(window.HEADLESS, Path(window.config.REPO_ROOT) / "tools" / "headless.py")
        self.assertTrue(window._same_module_file(HL.__file__, window.HEADLESS))
        self.assertIs(window.headless_module(), HL)
        self.assertIs(sys.modules["headless"], HL)

    def test_another_file_loaded_as_headless_is_not_used(self):
        fake = type(sys)("headless")
        fake.__file__ = str(Path(lib.TESTS) / "headless.py")
        with mock.patch.dict(sys.modules, {"headless": fake}):
            with self.assertRaises(ImportError):
                window.headless_module()
            with lib.TempDir() as d:
                self.assertIn("could not be loaded (ImportError)", window.seed_for_launch(d / "p"))

    def test_it_is_loaded_from_the_file_when_not_imported_yet(self):
        with mock.patch.dict(sys.modules):
            sys.modules.pop("headless", None)
            mod = window.headless_module()
            self.assertIsNot(mod, HL)
            self.assertTrue(window._same_module_file(mod.__file__, window.HEADLESS))
            self.assertIs(sys.modules["headless"], mod)

    def test_a_file_that_fails_to_load_leaves_no_module_behind(self):
        with lib.TempDir() as d:
            bad = d / "headless.py"
            bad.write_text("raise RuntimeError('broken')\n", encoding="utf-8")
            with mock.patch.dict(sys.modules), mock.patch.object(window, "HEADLESS", bad):
                sys.modules.pop("headless", None)
                with self.assertRaises(RuntimeError):
                    window.headless_module()
                self.assertNotIn("headless", sys.modules)

    def test_the_helpers_own_frame_is_taken_off_its_words(self):
        e = HL.NotSeeded("headless: the profile's Local State X is not a JSON object; nothing was started")
        self.assertEqual(window._seed_words(e), "the profile's Local State X is not a JSON object")
        self.assertEqual(window._seed_words(PermissionError(13, "Access is denied")),
                         "the folder could not be made or written (PermissionError: Access is denied)")


@unittest.skipUnless(winutil.IS_WINDOWS, "the sign-in check and its seed are in Windows' build alone")
class TheServicesOpener(unittest.TestCase):
    """The window that opens with the game (`GameWindow`), with nothing reaching Windows."""

    def opener(self, profile, launcher, ticket=True):
        gw = twg.game_window(twg.Mono(), profile=str(profile) if profile is not None else None)
        gw.monitors = lambda: twg.DISPLAYS[2]
        gw.launcher = launcher
        made = []
        if ticket:
            gw.ticket = lambda: made.append("abc") or made[-1]
        with mock.patch.object(window, "find_browser", return_value=BROWSER):
            gw._open_for_game_inner(False)
        return gw, made

    def test_the_service_seeds_before_it_launches(self):
        with lib.TempDir() as d:
            prof = d / "profile"
            rec = Recorder(prof, proc=twg.Ended())
            with rec.watch():
                gw, made = self.opener(prof, rec)
            self.assertEqual(rec.calls, ["seed_profile", "seed_ok", "launch"])
            self.assertEqual(rec.seed_at_launch, [True])
            self.assertEqual(len(made), 1)
            self.assertNotIn("not opened", gw.status()["last"])

    def test_a_seed_that_does_not_hold_opens_nothing_and_says_why(self):
        with lib.TempDir() as d:
            prof = d / "profile"
            prof.mkdir()
            (prof / "Local State").write_bytes(b"\xef\xbb\xbf{}")       # a BOM: not read as JSON
            rec = Recorder(prof, proc=twg.Ended())
            gw, made = self.opener(prof, rec)
            self.assertEqual(rec.cmds, [])
            self.assertEqual(made, [], "no ticket for a launch that never came")
            last = gw.status()["last"]
            self.assertIn("the window was not opened (refused): Nothing was started", last)
            self.assertIn("cannot be read as JSON", last)
            self.assertTrue(any("window: the game started: the window was not opened (refused)" in line
                                for line in gw.log.lines), gw.log.lines)

    def test_a_moved_default_profile_is_seeded_by_the_service_under_the_fence(self):
        with lib.TempDir() as d, mock.patch.dict(os.environ, {"LOCALAPPDATA": str(d / "lad")}):
            rec = Recorder(d / "lad" / "scdash" / "browser", proc=twg.Ended())
            with rec.watch():
                gw, made = self.opener(None, rec)
            self.assertEqual(rec.calls, ["seed_profile", "seed_ok", "launch"])
            self.assertEqual(rec.seed_at_launch, [True])
            self.assertEqual(len(made), 1)

    def test_the_service_refuses_the_real_folder_under_the_fence(self):
        with lib.TempDir() as d:
            real = d / "real-localappdata" / "scdash" / "browser"    # stands in for the user's real folder
            rec = Recorder(real, proc=twg.Ended())
            with mock.patch.object(window, "real_default_profiles", return_value=[real]), rec.watch():
                gw, made = self.opener(real, rec)
            self.assertEqual((rec.calls, rec.cmds, made), ([], [], []), "nothing seeded, started or ticketed")
            last = gw.status()["last"]
            self.assertIn("the window was not opened (refused): Nothing was started: %s is set" % window.FENCE_ENV, last)
            self.assertFalse(real.parent.parent.exists())


# ---------------------------------------------------------------------------- `open`, the command

STAND_IN = r'''
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
prof = opts.get("user-data-dir")
state = None
if prof and os.path.exists(os.path.join(prof, "Local State")):
    with open(os.path.join(prof, "Local State"), "rb") as f:
        state = f.read().decode("utf-8", "replace")
out = os.path.join(here, "calls")
os.makedirs(out, exist_ok=True)
name = "%d-%d.json" % (time.time_ns(), os.getpid())
with open(os.path.join(out, name + ".part"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "local_state": state}, f)
os.replace(os.path.join(out, name + ".part"), os.path.join(out, name))
'''


class StandIn:
    """A stand-in browser that records its command line and the profile's Local State as it found it."""

    def __init__(self, folder):
        self.dir = Path(folder) / "seedbrowser"
        self.dir.mkdir(parents=True)
        script = self.dir / "seedbrowser.py"
        script.write_text(STAND_IN, encoding="utf-8")
        self.program = self.dir / "seedbrowser.cmd"
        self.program.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, script), encoding="ascii")

    def calls(self):
        folder = self.dir / "calls"
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))] \
            if folder.is_dir() else []


@unittest.skipUnless(winutil.IS_WINDOWS, "a .cmd stand-in, and the seed's keys")
class TheCommand(to.OpenCase):
    """`scdash.py open` (the command, the shortcut and the pinned button run it)."""

    def setUp(self):
        super().setUp()
        self.stand_in = StandIn(self.inst.dir)

    def run_open(self):
        cmd = self.open_cmd(browser=False) + ["--browser", str(self.stand_in.program)]
        return subprocess.run(cmd, cwd=str(h.REPO), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=90, env=to.open_env())

    def test_open_seeds_the_profile_before_the_browser_starts(self):
        r = self.run_open()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(h.wait_until(lambda: len(self.stand_in.calls()) == 1, 15, 0.1), r.stdout)
        call = self.stand_in.calls()[0]
        self.assertEqual(call["argv"][0], "--user-data-dir=%s" % self.profile)
        self.assertIsNotNone(call["local_state"], "the browser found a Local State when it started")
        pm = json.loads(call["local_state"])["password_manager"]
        self.assertEqual((pm["os_password_blank"], pm["os_password_last_changed"]), (False, HL.SEED_LAST_CHANGED))

    def test_open_with_the_default_moved_seeds_it_before_the_browser_starts(self):
        """T649: under the fence, `open` started with LOCALAPPDATA moved into a temporary folder and no
        profile setting (test_open's opening test runs so) seeds that default folder, then starts the
        browser on it: it is the test's, not the user's."""
        lad = self.inst.dir / "localappdata"
        self.write_config()                                  # no profile setting: the default one
        cmd = self.open_cmd(browser=False) + ["--browser", str(self.stand_in.program)]
        r = subprocess.run(cmd, cwd=str(h.REPO), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=90, env=to.open_env({"LOCALAPPDATA": str(lad)}))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(h.wait_until(lambda: len(self.stand_in.calls()) == 1, 15, 0.1), r.stdout)
        call = self.stand_in.calls()[0]
        self.assertEqual(call["argv"][0], "--user-data-dir=%s" % (lad / "scdash" / "browser"))
        self.assertIsNotNone(call["local_state"], "the browser found a Local State when it started")
        pm = json.loads(call["local_state"])["password_manager"]
        self.assertEqual((pm["os_password_blank"], pm["os_password_last_changed"]), (False, HL.SEED_LAST_CHANGED))

    def test_open_with_a_seed_that_cannot_hold_starts_nothing_and_says_why(self):
        self.profile.mkdir(parents=True)
        (self.profile / "Local State").write_bytes(b"not json")
        r = self.run_open()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Nothing was started: the window's browser profile %s could not be prepared" % self.profile,
                      r.stdout)
        self.assertIn("cannot be read as JSON (JSONDecodeError)", r.stdout)
        time.sleep(1.0)
        self.assertEqual(self.stand_in.calls(), [], "the stand-in was not started")
        self.assertEqual((self.profile / "Local State").read_bytes(), b"not json")


if __name__ == "__main__":
    unittest.main()
