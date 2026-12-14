"""The machine's one hold on the AB6 (plan T693 section 13.18: L1 to L4, L7; R77, R78, R80, and the
Reviewer's properties 1 to 5 of 13.18.8): `scffb/hold.py`, and `moza.MozaBase` taking it, giving it
back and refusing to send without it, on the stand-in DLL of test_moza_effects.

"Another process" is a real child process (`Holder`, `sys.executable -c`), never a second handle in
this one. No test touches the machine's own hold file: every path is in a temporary folder, or is
the one scffb_testlib names (SCFFB_HOLD), or is computed from an `env` dict and never opened."""
import importlib.util
import inspect
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import scffb_testlib as tl  # noqa: F401  (the fence, SCFFB_HOLD and sys.path, before scffb)
from scffb import base, hold, moza, probe
from test_moza_effects import SENDERS, CommandLib, record, spring_record
from test_moza_reads import Hid, Temp

# The child: `hold PATH` takes the hold as "bench", says "ready", gives it back on a line from its
# input and says "released"; `try PATH` takes once and says "taken" (exit 0) or "held" (exit 3).
CHILD = r'''
import sys
sys.path.insert(0, sys.argv[1])
from scffb import hold
mode, path = sys.argv[2], sys.argv[3]
if mode == "try":
    try:
        h = hold.take("bench", path, tries=1)
    except hold.Held:
        print("held", flush=True)
        sys.exit(3)
    print("taken", flush=True)
    h.release()
    sys.exit(0)
h = hold.take("bench", path, tries=1)
print("ready", flush=True)
sys.stdin.readline()
h.release()
print("released", flush=True)
sys.stdin.readline()
'''


def child_try(path):
    """('taken' or 'held', exit code) from a child process's one take of `path`."""
    p = subprocess.run([sys.executable, "-c", CHILD, str(tl.FFB), "try", str(path)],
                       capture_output=True, text=True, timeout=60)
    return p.stdout.strip(), p.returncode


class Holder:
    """A child process holding the hold on `path` until `release()`, `kill()` or `close()`."""

    def __init__(self, path):
        self.proc = subprocess.Popen([sys.executable, "-c", CHILD, str(tl.FFB), "hold", str(path)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        line = self.proc.stdout.readline().strip()
        if line != "ready":
            self.close()
            raise AssertionError("the holder did not take the hold: %r" % line)
        self.pid = self.proc.pid

    def release(self):
        self.proc.stdin.write("\n")
        self.proc.stdin.flush()
        assert self.proc.stdout.readline().strip() == "released"

    def kill(self):
        self.proc.kill()
        self.proc.wait(30)

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()
                self.proc.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
                self.proc.wait(30)
        for f in (self.proc.stdin, self.proc.stdout):
            try:
                f.close()
            except OSError:
                pass


class Dir(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-hold-test-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.file = self.tmp / "machine" / "hold.lock"

    def holder(self, path=None):
        h = Holder(self.file if path is None else path)
        self.addCleanup(h.close)
        return h


# -- hold.py ---------------------------------------------------------------------------------------

class TakeAndRelease(Dir):
    def test_take_release_take_again(self):
        h = hold.take("service", self.file)
        self.assertTrue(h.taken)
        self.assertTrue(self.file.is_file())
        self.assertTrue(hold.held(self.file))
        h.release()
        self.assertFalse(h.taken)
        self.assertFalse(hold.held(self.file))
        h.release()                                         # idempotent
        with hold.take("bench", self.file) as again:
            self.assertTrue(hold.held(self.file))
        self.assertFalse(again.taken)
        self.assertFalse(hold.held(self.file))

    def test_a_second_handle_in_one_process_is_refused_too(self):
        h = hold.take("service", self.file)
        try:
            with self.assertRaises(hold.Held) as cm:
                hold.take("bench", self.file, tries=2, wait=0.01)
            self.assertEqual(cm.exception.note["what"], "service")
            self.assertEqual(cm.exception.note["pid"], os.getpid())
        finally:
            h.release()

    def test_R77_another_process_is_refused_and_takes_it_once_released(self):
        child = self.holder()
        self.assertTrue(hold.held(self.file))
        with self.assertRaises(hold.Held) as cm:
            hold.take("service", self.file)
        self.assertEqual(cm.exception.note["pid"], child.pid)
        self.assertEqual(cm.exception.note["what"], "bench")
        child.release()
        self.assertFalse(hold.held(self.file))
        with hold.take("service", self.file):
            self.assertEqual(child_try(self.file), ("held", 3))     # and the other way round
        self.assertEqual(child_try(self.file), ("taken", 0))

    def test_R77_a_killed_holder_frees_the_hold_within_2_s(self):
        child = self.holder()
        self.assertTrue(hold.held(self.file))
        child.kill()
        end = time.monotonic() + 2.0
        while hold.held(self.file) and time.monotonic() < end:
            time.sleep(0.02)
        self.assertFalse(hold.held(self.file))
        stale = hold.note(self.file)                        # the killed holder's note stays,
        self.assertEqual(stale["pid"], child.pid)           # and means nothing: it takes
        with hold.take("service", self.file):
            self.assertEqual(hold.note(self.file)["what"], "service")

    def test_M13_take_tries_again_after_a_refusal(self):
        """take()'s retry (review T748 M13): without it the service meets BaseHeld at once and
        waits RETRY_S. The defaults are 3 tries, 0.05 s apart."""
        real, calls, slept = hold._lock, [], []

        def refuse_twice(fh):
            calls.append(1)
            if len(calls) <= 2:
                raise OSError("stand-in: held for a moment")
            real(fh)
        with mock.patch.object(hold, "_lock", refuse_twice), \
                mock.patch.object(hold.time, "sleep", slept.append):
            h = hold.take("service", self.file)
        h.release()
        self.assertEqual((len(calls), slept), (3, [0.05, 0.05]))
        calls.clear()
        del slept[:]
        with mock.patch.object(hold, "_lock", refuse_twice), \
                mock.patch.object(hold.time, "sleep", slept.append):
            with self.assertRaises(hold.Held):
                hold.take("service", self.file, tries=2, wait=0.01)
        self.assertEqual((len(calls), slept), (2, [0.01]))
        self.assertFalse(hold.held(self.file))


class Note(Dir):
    def test_written_read_and_removed(self):
        before = time.strftime("%Y-%m-%d %H:%M:%S")
        h = hold.take("bench", self.file)
        try:
            n = hold.note(self.file)
            self.assertEqual(set(n), {"pid", "what", "since"})
            self.assertEqual((n["pid"], n["what"]), (os.getpid(), "bench"))
            self.assertRegex(n["since"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
            self.assertGreaterEqual(n["since"], before)
            self.assertTrue((self.file.parent / "hold.json").is_file())
            self.assertEqual(sorted(p.name for p in self.file.parent.iterdir()),
                             ["hold.json", "hold.lock"])            # no temporary file left
        finally:
            h.release()
        self.assertFalse((self.file.parent / "hold.json").exists())
        self.assertIsNone(hold.note(self.file))

    def test_junk_reads_as_none(self):
        self.file.parent.mkdir(parents=True)
        n = self.file.parent / "hold.json"
        for junk in (b"{not json", b"[1, 2]", b"\xff\xfe", b"", b"42"):
            n.write_bytes(junk)
            self.assertIsNone(hold.note(self.file), junk)
        n.write_bytes(b"{not json")
        with hold.take("service", self.file):                 # a junk note does not stop a take
            self.assertEqual(hold.note(self.file)["what"], "service")

    def test_held_writes_no_note(self):
        self.assertFalse(hold.held(self.file))
        self.assertFalse((self.file.parent / "hold.json").exists())
        self.file.with_suffix(".json").write_text('{"pid": 1, "what": "x"}', encoding="utf-8")
        self.assertFalse(hold.held(self.file))                 # nor removes one
        self.assertEqual(hold.note(self.file)["what"], "x")

    def test_a_lock_file_named_like_its_note_gets_no_note(self):
        f = self.tmp / "hold.json"
        with hold.take("service", f):
            self.assertTrue(hold.held(f))
        self.assertTrue(f.exists())
        self.assertEqual(f.read_bytes(), b"")                 # no note was written over it

    def test_M21_release_removes_the_note_before_it_unlocks(self):
        """Unlocking first would let a new holder take the hold and write its note, and the old
        holder then remove it (review T748 M21)."""
        note_file = self.file.with_suffix(".json")
        real, seen = hold._unlock, []

        def spy(fh):
            seen.append(note_file.exists())
            real(fh)
        h = hold.take("bench", self.file)
        self.assertTrue(note_file.exists())
        with mock.patch.object(hold, "_unlock", spy):
            h.release()
        self.assertEqual(seen, [False])
        self.assertFalse(hold.held(self.file))

    def test_F2_a_note_longer_than_note_max_is_not_read(self):
        self.assertEqual(hold.NOTE_MAX, 4096)
        self.file.parent.mkdir(parents=True)
        n = self.file.with_suffix(".json")
        body = '{"pid": 1, "what": "x"}'
        n.write_text(body + " " * (hold.NOTE_MAX - len(body)), encoding="utf-8")   # exactly the max
        self.assertEqual(hold.note(self.file)["what"], "x")
        n.write_text(body + " " * (hold.NOTE_MAX - len(body) + 1), encoding="utf-8")
        self.assertIsNone(hold.note(self.file))
        n.write_text('{"pid": 1, "what": "x", "pad": "%s"}' % ("a" * 200000), encoding="utf-8")
        self.assertIsNone(hold.note(self.file))

    def test_F2_a_take_sweeps_a_killed_holders_temporary_notes(self):
        self.file.parent.mkdir(parents=True)
        folder = self.file.parent
        stale = [folder / "hold.json.99999.tmp", folder / "hold.json.1.tmp"]
        keep = [folder / "hold.json.x.tmp", folder / "other.json.5.tmp", folder / "hold.json.5",
                folder / "notes.txt"]
        for f in stale + keep:
            f.write_bytes(b"{")
        self.assertFalse(hold.held(self.file))                 # held() sweeps nothing
        self.assertEqual([f.exists() for f in stale], [True, True])
        first = hold.take("service", self.file)
        try:
            self.assertEqual([f.exists() for f in stale], [False, False])
            self.assertEqual([f.exists() for f in keep], [True] * 4)
            stale[0].write_bytes(b"{")
            with self.assertRaises(hold.Held):                 # a refused take sweeps nothing
                hold.take("bench", self.file, tries=1)
            self.assertTrue(stale[0].exists())
        finally:
            first.release()


class Unusable(Dir):
    def test_a_parent_that_is_a_file(self):
        (self.tmp / "machine").write_bytes(b"a file")
        with self.assertRaises(hold.Unusable):
            hold.take("service", self.file)
        self.assertTrue(hold.held(self.file))                  # fails closed

    def test_a_hold_file_that_is_a_folder(self):
        self.file.mkdir(parents=True)
        with self.assertRaises(hold.Unusable):
            hold.take("service", self.file)
        self.assertTrue(hold.held(self.file))

    def test_a_relative_path(self):
        with self.assertRaises(hold.Unusable):
            hold.take("service", Path("scffb-relative") / "hold.lock")
        self.assertTrue(hold.held("hold.lock"))
        self.assertFalse(Path("scffb-relative").exists())


class PathRule(Dir):
    def env(self, **kw):
        out = {"LOCALAPPDATA": str(self.tmp / "local"), "XDG_STATE_HOME": str(self.tmp / "state")}
        out.update(kw)
        return out

    def default(self):
        return (self.tmp / ("local" if os.name == "nt" else "state")) / "scffb" / "hold.lock"

    def test_scffb_hold_wins(self):
        self.assertEqual(hold.path(self.env(SCFFB_HOLD=str(self.file), SCFFB_TEST="1")), self.file)

    def test_R80_a_test_with_no_file_named_raises(self):
        for env in ({"SCFFB_TEST": "1"}, self.env(SCFFB_TEST="1"), self.env(SCFFB_TEST="1",
                                                                           SCFFB_HOLD="")):
            with self.assertRaisesRegex(RuntimeError, "SCFFB_HOLD"):
                hold.path(env)
        with mock.patch.dict(os.environ, {"SCFFB_HOLD": ""}), self.assertRaises(RuntimeError):
            hold.take("service", None)                        # under the fence, with none named
        self.assertEqual(hold.path(self.env(SCFFB_TEST="0")), self.default())

    def test_an_empty_scffb_hold_counts_as_not_set(self):
        self.assertEqual(hold.path(self.env(SCFFB_HOLD="")), self.default())

    def test_the_default_place(self):
        self.assertEqual(hold.path(self.env()), self.default())
        name = "LOCALAPPDATA" if os.name == "nt" else "XDG_STATE_HOME"
        home = (Path.home() / "AppData" / "Local" if os.name == "nt"
                else Path.home() / ".local" / "state")
        for value in ("", "relative/folder"):                  # computed, never opened
            self.assertEqual(hold.path(self.env(**{name: value})), home / "scffb" / "hold.lock")
        env = self.env()
        del env[name]
        self.assertEqual(hold.path(env), home / "scffb" / "hold.lock")

    def test_property_3_the_same_file_from_any_folder_and_any_copy(self):
        env = self.env()
        a, b = self.tmp / "a", self.tmp / "b"
        a.mkdir()
        b.mkdir()
        cwd = os.getcwd()
        try:
            os.chdir(str(a))
            first = hold.path(env)
            os.chdir(str(b))
            second = hold.path(env)
        finally:
            os.chdir(cwd)
        self.assertEqual(first, second)
        self.assertTrue(first.is_absolute())
        copy = self.tmp / "elsewhere" / "hold_copy.py"           # another tree's copy of the file
        copy.parent.mkdir()
        shutil.copyfile(str(tl.PACKAGE / "hold.py"), str(copy))
        spec = importlib.util.spec_from_file_location("hold_copy_under_test", str(copy))
        other = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(other)
        self.assertEqual(other.path(env), first)
        self.assertEqual(os.environ.get("SCFFB_HOLD"), str(hold.path()))  # os.environ by default

    def test_R80_testlib_names_a_temporary_file(self):
        named = Path(os.environ["SCFFB_HOLD"])
        self.assertEqual(hold.path(), named)
        self.assertTrue(named.is_absolute())
        self.assertTrue(str(named).startswith(tempfile.gettempdir()))
        env = dict(os.environ)
        env.pop("SCFFB_HOLD")
        env.pop("SCFFB_TEST")
        self.assertNotEqual(hold.path(env), named)            # not the machine's file


# -- MozaBase and the hold -------------------------------------------------------------------------

class Base(Temp):
    def setUp(self):
        super().setUp()
        self.lib = CommandLib()
        self.file = self.tmp / "machine" / "hold.lock"
        for name, value in (("UNITS_CONFIRMED", record()), ("SPRING_CONFIRMED", spring_record())):
            p = mock.patch.object(moza, name, value)        # every command reaches _send
            p.start()
            self.addCleanup(p.stop)

    def holder(self):
        h = Holder(self.file)
        self.addCleanup(h.close)
        return h

    def mb(self, cls=moza.MozaBase, **kw):
        kw.setdefault("hold_path", self.file)
        b = cls(self.manifest, self.tmp, self.loader, sleep=lambda s: None, **kw)
        self.addCleanup(b.close)
        return b

    def commands(self):
        return [c for c in self.lib.calls if c in SENDERS]


class Sending(Base):
    def test_R77_held_by_another_process_no_load(self):
        child = self.holder()
        for cls, word in ((moza.MozaBase, "service"), (moza.BenchBase, "bench")):
            b = self.mb(cls)
            with self.assertRaises(base.BaseHeld) as cm:
                b.open()
            self.assertIsInstance(cm.exception, base.BaseUnavailable)
            self.assertEqual(str(cm.exception),
                             "held by another scffb program (bench, pid %d)" % child.pid)
            self.assertEqual(self.loads, [])
            self.assertEqual(self.lib.calls, [])
            self.assertIsNone(b.sdk)
            self.assertEqual(cls.HOLD_WHAT, word)
        child.release()
        info = self.mb().open()
        self.assertEqual(info["model"], "AB6")
        self.assertEqual(hold.note(self.file)["what"], "service")

    def test_a_junk_note_gives_question_marks(self):
        child = self.holder()
        self.file.with_suffix(".json").write_text('{"what": "C:/x y", "pid": true}',
                                                  encoding="utf-8")
        with self.assertRaises(base.BaseHeld) as cm:
            self.mb().open()
        self.assertEqual(str(cm.exception), "held by another scffb program (?, pid ?)")
        child.release()

    def test_open_close_open_again(self):
        b = self.mb()
        b.open()
        self.assertTrue(hold.held(self.file))
        self.assertEqual(b.open()["model"], "AB6")            # open twice: one hold, no new load
        self.assertEqual(len(self.loads), 1)
        b.close()
        self.assertFalse(hold.held(self.file))
        b.close()                                             # twice is harmless
        b.open()
        self.assertTrue(hold.held(self.file))
        self.assertEqual(child_try(self.file), ("held", 3))
        b.close()
        self.assertFalse(hold.held(self.file))
        self.assertEqual(child_try(self.file), ("taken", 0))

    def test_property_2_taken_before_the_load_and_given_back_after_the_end(self):
        seen = {}

        def loader(path, flags):
            seen["load"] = hold.held(self.file)
            self.loads.append(path)
            return self.lib
        shutdown = self.lib.h_Moza_Shutdown

        def end():
            seen["end"] = hold.held(self.file)
            return shutdown()
        self.lib.h_Moza_Shutdown = end
        b = moza.MozaBase(self.manifest, self.tmp, loader, sleep=lambda s: None,
                          hold_path=self.file)
        self.addCleanup(b.close)
        b.open()
        b.periodic(1, "sine", "y", 5, 25, 200)                 # a session, so close stops it
        b.close()
        self.assertEqual(seen, {"load": True, "end": True})
        self.assertFalse(hold.held(self.file))

    def test_R77_a_failed_open_after_the_take_frees_it(self):
        cases = {"no base listed": lambda: setattr(self.lib, "devices", []),
                 "start raises": lambda: setattr(self.lib, "init_code", 1),
                 "the load raises": lambda: setattr(self, "loader", self.failing_loader),
                 "the device open raises": lambda: setattr(self.lib, "h_Moza_DeviceOpen",
                                                           lambda device_id, handle: 8)}
        for name, arrange in cases.items():
            with self.subTest(name):
                self.lib = CommandLib()
                self.loader = Temp.loader.__get__(self)
                arrange()
                b = self.mb()
                with self.assertRaises(Exception):
                    b.open()
                self.assertFalse(hold.held(self.file), name)
                self.assertIsNone(b.handle)
                b.close()
                self.assertEqual(child_try(self.file), ("taken", 0))

    def failing_loader(self, path, flags):
        raise OSError("stand-in load failure")

    def test_R77_an_unusable_hold_file_no_load(self):
        (self.tmp / "machine").write_bytes(b"a file where the folder goes")
        b = self.mb()
        with self.assertRaises(base.BaseUnavailable) as cm:
            b.open()
        self.assertNotIsInstance(cm.exception, base.BaseHeld)
        self.assertEqual(str(cm.exception), "the hold file cannot be used")
        self.assertEqual((self.loads, self.lib.calls), ([], []))

    def test_a_close_that_raises_still_frees_the_hold(self):
        b = self.mb()
        b.open()
        b.periodic(1, "sine", "y", 5, 25, 200)

        def boom():
            raise OSError("stand-in shutdown failure")
        self.lib.h_Moza_Shutdown = boom
        with self.assertRaises(OSError):
            b.close()
        self.assertFalse(hold.held(self.file))

    def test_M13_open_rides_over_a_moment_of_refusal(self):
        real, calls = hold._lock, []

        def refuse_once(fh):
            calls.append(1)
            if len(calls) == 1:
                raise OSError("stand-in: held for a moment")
            real(fh)
        with mock.patch.object(hold, "_lock", refuse_once), \
                mock.patch.object(hold.time, "sleep", lambda s: None):
            self.assertEqual(self.mb().open()["model"], "AB6")
        self.assertEqual(len(calls), 2)

    def test_M20_an_interrupt_during_the_open_frees_the_hold(self):
        """A KeyboardInterrupt or SystemExit in the load or later must not keep the hold in a
        process that goes on living (review T748 M20: `except Exception` would)."""
        def interrupted_loader(path, flags):
            raise KeyboardInterrupt

        def exiting_list(infos, count):
            raise SystemExit(9)
        for where in ("load", "start", "device list"):
            with self.subTest(where):
                self.lib = CommandLib()
                self.loader = Temp.loader.__get__(self)
                if where == "load":
                    self.loader = interrupted_loader
                elif where == "start":
                    self.lib.h_Moza_Initialize = lambda: (_ for _ in ()).throw(KeyboardInterrupt)
                else:
                    self.lib.h_Moza_DeviceGetList = exiting_list
                b = self.mb()
                with self.assertRaises((KeyboardInterrupt, SystemExit)):
                    b.open()
                self.assertFalse(hold.held(self.file))
                self.assertIsNone(b._session)                  # the console is given back too
                self.assertEqual(child_try(self.file), ("taken", 0))


# The public methods that only read or open and close: every other public method of MozaBase and
# BenchBase must be refused on a reader (property 1). Arguments by parameter name: a method with a
# parameter not here fails the test until it is added.
READS = {"open", "info", "torque", "torque_xy", "close"}
ARGS = {"slot": 1, "wave": "sine", "axis": "y", "magnitude": 5, "period_ms": 25,
        "duration_ms": 200, "coefficient": 10, "saturation": 5}


def public_methods(cls):
    return sorted(n for n, _ in inspect.getmembers(cls, inspect.isfunction)
                  if not n.startswith("_"))


class Reader(Base):
    def call(self, b, name):
        params = [p for p in inspect.signature(getattr(type(b), name)).parameters.values()
                  if p.name != "self" and p.default is inspect.Parameter.empty]
        missing = [p.name for p in params if p.name not in ARGS]
        self.assertEqual(missing, [], "no test argument for %s" % name)
        return getattr(b, name)(*[ARGS[p.name] for p in params])

    def test_R78_property_1_a_reader_beside_a_holder_reads_and_sends_nothing(self):
        child = self.holder()
        for cls in (moza.MozaBase, moza.BenchBase):
            names = public_methods(cls)
            self.assertTrue({"periodic", "spring", "stop", "stop_all", "start_ffb"} <= set(names))
            b = self.mb(cls, reader=True)
            info = b.open()
            self.assertEqual(info["model"], "AB6")
            self.assertEqual(b.info()["spring"], 75)
            self.assertEqual(b.torque(), {"x": -0.0076, "y": 0.0014})
            for started in (False, True):                      # True: as if a session ran
                for name in names:
                    if name in READS:
                        continue
                    b.started = started
                    with self.subTest(cls=cls.__name__, method=name, started=started):
                        try:
                            self.call(b, name)
                        except base.Refused as e:
                            self.assertRegex(str(e), "^no hold: a reader sends nothing$")
                        else:
                            self.assertFalse(started, "%s was not refused" % name)
                        self.assertEqual(self.commands(), [])
                        self.assertEqual(self.lib.sent, [])
            b.started = False
            b.close()
            self.assertTrue(hold.held(self.file))              # the child's hold, still held
        self.assertEqual(child_try(self.file), ("held", 3))
        child.release()
        self.assertFalse(hold.held(self.file))

    def test_a_reader_never_writes_or_removes_the_note(self):
        child = self.holder()
        b = self.mb(reader=True)
        b.open()
        b.close()
        self.assertEqual(hold.note(self.file)["pid"], child.pid)
        child.release()

    def test_the_method_list_check_can_fail(self):
        class Extra(moza.MozaBase):
            def vibrate(self, slot):
                self._send(moza.CMD_OPERATION, [slot, moza.OP_START])

            def wobble(self, knob):
                pass
        self.assertIn("vibrate", public_methods(Extra))
        b = self.mb(Extra, reader=True)
        b.open()
        with self.assertRaises(base.Refused):
            self.call(b, "vibrate")
        with self.assertRaises(AssertionError):
            self.call(b, "wobble")                             # an argument the test lacks

    def test_F1_a_readers_sdk_sends_nothing_by_any_public_method(self):
        """Review T748 F1: a reader's `sdk` is handed around (the probe, the preset tool), so its
        own `command()` must refuse too. Every public method of Sdk, found by listing the class, is
        called on a sender's sdk and on a reader's: the ones that reach one of the DLL's senders
        on the sender's are refused on the reader's, and no call on the reader's reaches one."""
        args = {"handle": 0x1234, "command_id": moza.CMD_CONTROL,
                "values": [moza.CONTROL_STOP_ALL], "device_id": 1,
                "name": "Main_Steer_SpringCoefficient", "parameter_id": 87}
        names = public_methods(moza.Sdk)
        self.assertIn("command", names)

        def call(sdk, name):
            params = [p for p in inspect.signature(getattr(moza.Sdk, name)).parameters.values()
                      if p.name != "self" and p.default is inspect.Parameter.empty]
            self.assertEqual([p.name for p in params if p.name not in args], [], name)
            return getattr(sdk, name)(*[args[p.name] for p in params])
        sender = self.mb()
        sender.open()
        reader = self.mb(reader=True)
        reader.open()
        self.assertTrue(reader.sdk.reader)
        self.assertFalse(sender.sdk.reader)
        sends = set()
        for name in names:                                     # what can send, as the DLL sees it
            mark = len(self.lib.calls)
            try:
                call(sender.sdk, name)
            except moza.SdkCallError:
                pass
            if any(c in SENDERS for c in self.lib.calls[mark:]):
                sends.add(name)
        self.assertEqual(sends, {"command"})
        for name in names:
            mark = len(self.lib.calls)
            with self.subTest(method=name):
                try:
                    call(reader.sdk, name)
                    refused = False
                except base.Refused as e:
                    self.assertEqual(str(e), "no hold: a reader sends nothing")
                    refused = True
                except moza.SdkCallError:
                    refused = False
                self.assertEqual([c for c in self.lib.calls[mark:] if c in SENDERS], [])
                self.assertEqual(refused, name in sends)
        sent = list(self.lib.sent)
        with self.assertRaises(base.Refused):                  # the review's probe9, as it was
            reader.sdk.command(reader.handle, moza.CMD_CONTROL, [moza.CONTROL_STOP_ALL], wait=True)
        self.assertEqual(self.lib.sent, sent)


# -- the readers, and the service meeting a held base ---------------------------------------------

class Readers(unittest.TestCase):
    def test_R78_the_probe_makes_a_reader(self):
        made = []

        class Spy:
            devices_seen = None

            def __init__(self, *args, **kw):
                made.append(kw)

            def open(self):
                raise base.BaseUnavailable("stand-in")

            def close(self):
                pass
        with mock.patch.object(probe.sdkfile, "fenced", return_value=False), \
                mock.patch.object(moza, "MozaBase", Spy):
            result = probe.probe(names=["moza cockpit.exe"], hid=Hid(0))
        self.assertEqual(made, [{"reader": True}])
        self.assertEqual(result["sdk"]["error"], "BaseUnavailable: stand-in")


class Service(Temp):
    def test_property_5_a_held_base_is_waiting_not_a_fault(self):
        import test_service as ts
        from scffb import limits
        h = ts.harness(self.tmp)
        h.fake.fail_on("open", base.BaseHeld, times=1)
        ts.steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "base"))
        self.assertEqual(h.svc.governor.counts["faults"], 0)
        ts.steps(h, limits.RETRY_S)
        self.assertEqual(h.svc.state, "active")

    def test_property_5_with_the_stand_in_dll_and_a_holding_process(self):
        import test_service as ts
        from scffb import limits
        self.lib = CommandLib()
        file = self.tmp / "machine" / "hold.lock"
        made = []

        def make_base():
            b = moza.MozaBase(self.manifest, self.tmp, self.loader, sleep=lambda s: None,
                              hold_path=file)
            made.append(b)
            self.addCleanup(b.close)
            return b
        p = mock.patch.object(moza, "UNITS_CONFIRMED", record())
        p.start()
        self.addCleanup(p.stop)
        child = Holder(file)
        self.addCleanup(child.close)
        h = ts.harness(tempfile.mkdtemp(dir=str(self.tmp)), make_base=make_base)
        ts.steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "base"))
        self.assertEqual(h.svc.governor.counts["faults"], 0)
        self.assertEqual(self.loads, [])
        child.release()
        ts.steps(h, limits.RETRY_S + 1.0)
        self.assertEqual(h.svc.state, "active")
        self.assertTrue(hold.held(file))
        self.assertEqual(child_try(file), ("held", 3))


if __name__ == "__main__":
    unittest.main()
