"""The service's loop, states, status file, logs, trace and replay (stage B2a; R8 to R12, R17,
R29 to R31, R33, R41, and the brief's "done when" 3 to 5). Everything runs on a stepped clock with
stand-in sources (a process list, an HID backend, a stream reader) and a FakeBase: no device, no
stream, no process list, no port."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from collections import namedtuple
from unittest import mock

import scffb_testlib as tl
import fixtures as fx

if str(tl.FFB.parent / "dashboard") not in sys.path:
    sys.path.insert(0, str(tl.FFB.parent / "dashboard"))

from scffb import base, effects, governor, limits, model, service, settings, sources  # noqa: E402

GAME_TABLE = [(100, "StarCitizen.exe"), (200, "MOZADeviceService.exe"), (300, "explorer.exe")]
SIZE_KEYS = {"cap", "spring_cap", "size"}     # every effect log start line since T852
B1F = "error" in governor.Flags._fields          # stage B1F's governor is on disk
B1F_SETTINGS = settings.from_obj({"enabled": 1}).enabled is False


def bit(*buttons):
    return sum(1 << (b - 1) for b in buttons)


class Backend:
    """A stand-in HID backend: `masks` {device name: mask, None, NOT_YET or an exception}."""

    def __init__(self, masks, fg=100, axes=None):
        self.masks, self.fg = masks, fg
        self.axes = {} if axes is None else axes      # {(device name, axis name): value or exception}
        self.found, self.released, self.closed = [], [], 0
        self.find_raises = None
        self.recording = 0                            # record_all() calls, and the finds before one
        self.found_before_recording = 0

    def record_all(self):
        self.recording += 1
        return True

    def axis_value(self, key, name):
        value = self.axes.get((key[4:], name))
        if isinstance(value, type) and issubclass(value, Exception):
            raise value("stand-in")
        return value

    def find(self, names):
        if not self.recording:
            self.found_before_recording += 1
        self.found.append(tuple(names))
        if self.find_raises:
            raise self.find_raises("stand-in")
        return {n: ("key-" + n if n in self.masks else None) for n in names}

    def buttons(self, key):
        value = self.masks.get(key[4:])
        if isinstance(value, type) and issubclass(value, Exception):
            raise value("stand-in")
        return value

    def release(self, key):
        self.released.append(key)

    def close(self):
        self.closed += 1

    def foreground(self):
        if isinstance(self.fg, type):
            raise self.fg("stand-in")
        return self.fg


class Reader:
    """A stand-in TelemetryReader: `snap` and `age`, or `raises`."""

    def __init__(self, snap, age=0.02):
        self.snap, self.age, self.raises = snap, age, None
        self.started = self.stopped = 0
        self.ports = []

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def set_port(self, port):
        self.ports.append(port)

    def latest(self):
        if self.raises:
            raise self.raises("stand-in")
        return (self.snap, self.age) if self.snap is not None else (None, self.age)


H = namedtuple("H", "svc clock table backend reader fake tmp seen")


def harness(tmp, masks=None, snap=None, info=None, table=None, trace=False, fg=100, make_base=None):
    clock = tl.Clock(1000.0)
    table = [list(GAME_TABLE if table is None else table)]
    backend = Backend({"mtq": bit(17)} if masks is None else masks, fg=fg)
    reader = Reader(fx.snapshot(boost_engaged=True) if snap is None else snap)
    fake = base.FakeBase(clock, info=service.DRY_INFO if info is None else info)
    svc = service.Service(
        tmp, dry=True, trace=trace, clock=clock, wall=lambda: 1.8e9 + clock(),
        sleep=lambda s: None, cpu=lambda: 0.0, game=sources.Game(plist=lambda: table[0]),
        make_rig=lambda: sources.Rig(lambda: backend, clock=clock),
        make_stream=lambda port, running: sources.Stream(tmp, port, running, reader=reader),
        make_base=make_base or (lambda: fake))
    seen = []
    real_tick = svc.governor.tick

    def tick(inputs, age, flags=None, cfg=None):
        seen.append(flags)
        return real_tick(inputs, age, flags, cfg)
    svc.governor.tick = tick
    svc.start()
    return H(svc, clock, table, backend, reader, fake, tmp, seen)


def steps(h, seconds):
    for _ in range(int(round(seconds / limits.TICK_S))):
        h.svc.step()
        h.clock.step(limits.TICK_S)


def status(h):
    with open(os.path.join(h.tmp, "status.json"), encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def log_text(tmp, kind="scffb"):
    folder = os.path.join(tmp, "log")
    return "".join(read(os.path.join(folder, n)) for n in sorted(os.listdir(folder))
                   if n.startswith(kind + "-"))


def write_settings(h, obj):
    text = obj if isinstance(obj, str) else json.dumps(obj)
    with open(os.path.join(h.tmp, "settings.json"), "w", encoding="utf-8") as fh:
        fh.write(text)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="scffb-svc-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def assertSilent(self, h):
        self.assertEqual(h.fake.live(), {}, "something is live on the base")


class States(Base):
    def test_active_with_every_source_ready(self):
        h = harness(self.tmp)
        steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("active", ""))
        self.assertIn(1, h.fake.live())                       # boost's slot

    def test_R11_base_open_only_while_the_game_runs_closed_within_10_s(self):
        h = harness(self.tmp, table=[(200, "MOZADeviceService.exe")])
        steps(h, 25.0)
        self.assertEqual(h.svc.state, "idle")
        self.assertEqual(h.fake.made("open"), [])
        self.assertIsNone(h.svc.rig)
        self.assertIsNone(h.svc.stream)
        h.table[0] = list(GAME_TABLE)
        steps(h, limits.IDLE_S + 1.0)
        self.assertEqual(h.svc.state, "active")
        self.assertEqual(len(h.fake.made("open")), 1)
        h.table[0] = [(200, "MOZADeviceService.exe")]
        gone = h.clock()
        while h.fake.opened and h.clock() < gone + 15:
            steps(h, limits.TICK_S)
        self.assertFalse(h.fake.opened)
        self.assertLessEqual(h.clock() - gone, 10.0)
        self.assertEqual(h.svc.state, "idle")
        self.assertEqual(h.reader.stopped, 1)
        self.assertEqual(h.backend.closed, 1)
        self.assertSilent(h)

    def test_R17_device_service_and_base_mode(self):
        h = harness(self.tmp, table=[(100, "StarCitizen.exe")])
        steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "cockpit"))
        self.assertEqual(h.fake.made("open"), [])
        for key, bad in (("mode_value", 1), ("mode_value", None), ("work_mode_value", 1),
                         ("work_mode_value", None), ("ffb_on", False), ("ffb_on", None)):
            info = dict(service.DRY_INFO, **{key: bad})
            h = harness(tempfile.mkdtemp(dir=self.tmp), info=info)
            steps(h, 1.0)
            self.assertEqual((h.svc.state, h.svc.why), ("waiting", "base mode"), key)
            self.assertSilent(h)
        info = dict(service.DRY_INFO)
        h = harness(tempfile.mkdtemp(dir=self.tmp), info=info)
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "active")
        h.fake._info["mode_value"] = 1                         # turned to DirectInput mid-play
        steps(h, limits.RETRY_S + 0.1)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "base mode"))
        self.assertSilent(h)
        self.assertEqual(h.fake.made("open"), h.fake.made("open")[:1])

    def test_failed_open_is_waiting_and_retried_after_retry_s(self):
        h = harness(self.tmp)
        h.fake.fail_on("open", base.BaseUnavailable, times=1)
        steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "base"))
        self.assertEqual(h.svc.governor.counts["faults"], 0)
        steps(h, limits.RETRY_S)
        self.assertEqual(h.svc.state, "active")

    def test_base_fault_closes_waits_and_reopens(self):
        h = harness(self.tmp)
        steps(h, 1.0)
        h.fake.fail_on("periodic", base.BaseFault, times=1)
        steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "base"))
        self.assertFalse(h.fake.opened)
        steps(h, limits.RETRY_S)
        self.assertEqual(h.svc.state, "active")
        self.assertEqual(len(h.fake.made("open")), 2)

    def test_sdk_file_missing_and_changed(self):
        Missing = type("Missing", (Exception,), {"__module__": "scffb.sdkfile"})
        Mismatch = type("Mismatch", (Exception,), {"__module__": "scffb.sdkfile"})
        h = harness(self.tmp)
        h.fake.fail_on("open", Missing)
        steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("waiting", "sdk file"))
        self.assertEqual(status(h)["sources"]["sdk_file"], "missing")
        h = harness(tempfile.mkdtemp(dir=self.tmp))
        h.fake.fail_on("open", Mismatch)
        steps(h, limits.RETRY_S * 3)
        self.assertEqual((h.svc.state, h.svc.why), ("fault", "sdk file changed"))
        self.assertEqual(len(h.fake.made("open", "raised")), 1)   # latched: never tried again
        self.assertEqual(status(h)["sources"]["sdk_file"], "changed")
        write_settings(h, {"schema": 1, "enabled": False})       # the switch off leaves it, and
        steps(h, 2.5)                                            # the file is checked again
        self.assertEqual(len(h.fake.made("open", "raised")), 2)
        self.assertEqual((h.svc.state, h.svc.why), ("fault", "sdk file changed"))


class Waiting(Base):
    def test_every_waiting_word_is_the_governors(self):
        """Done when 5: every word the service puts in flags.waiting is in WAITING_WHYS, and each
        of the six can be reached."""
        words = set()
        Missing = type("Missing", (Exception,), {"__module__": "scffb.sdkfile"})
        cases = [dict(snap=None), dict(masks={}), dict(table=[(100, "StarCitizen.exe")]),
                 dict(info=dict(service.DRY_INFO, ffb_on=False)), dict(), dict()]
        for n, kw in enumerate(cases):
            h = harness(tempfile.mkdtemp(dir=self.tmp), **kw)
            if n == 4:
                h.fake.fail_on("open", base.BaseUnavailable)
            if n == 5:
                h.fake.fail_on("open", Missing)
            if kw.get("snap", 1) is None:
                h.reader.snap, h.reader.age = None, None
            steps(h, 1.0)
            words |= {f.waiting for f in h.seen if f is not None}
        words.discard("")
        self.assertEqual(words, set(governor.WAITING_WHYS))
        for f in (f for f in h.seen if f is not None):
            self.assertIn(f.waiting, ("",) + governor.WAITING_WHYS)


class Switch(Base):
    def test_R8_settings_switch_on_off_missing_other_type_invalid_gone(self):
        h = harness(self.tmp)
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "active")                 # no file: on (the user's choice)
        write_settings(h, {"schema": 1, "enabled": False})
        steps(h, 2.1)
        self.assertEqual((h.svc.state, h.svc.why), ("off", "settings"))
        self.assertSilent(h)
        write_settings(h, {"schema": 1})                        # no key: on
        steps(h, 2.1)
        self.assertEqual(h.svc.state, "active")
        write_settings(h, "{not json")
        steps(h, 2.1)
        self.assertEqual((h.svc.state, h.svc.why), ("off", "settings"))
        self.assertEqual(status(h)["settings"], "invalid")
        self.assertSilent(h)
        os.unlink(os.path.join(self.tmp, "settings.json"))     # gone: the defaults, on
        steps(h, 2.1)
        self.assertEqual(h.svc.state, "active")
        self.assertEqual(status(h)["settings"], "default")
        if not B1F_SETTINGS:
            self.skipTest("a non-boolean enabled reads as off only with stage B1F's settings.py")
        write_settings(h, {"schema": 1, "enabled": "yes"})
        steps(h, 2.1)
        self.assertEqual((h.svc.state, h.svc.why), ("off", "settings"))

    def test_R8_rig_switch_when_one_is_set(self):
        with mock.patch.object(limits, "SWITCH", ("AB6", 57)):
            for value, want in ((bit(57), True), (0, False)):
                h = harness(tempfile.mkdtemp(dir=self.tmp), masks={"mtq": bit(17), "ab6": value})
                steps(h, 1.0)
                self.assertEqual(h.seen[-1].switch, want)
                self.assertEqual(h.svc.state, "active" if want else "off")
                self.assertIn("ab6", sum(h.backend.found, ()))
            riginput = sources._riginput()
            for value in (riginput.NOT_YET, None, RuntimeError):
                h = harness(tempfile.mkdtemp(dir=self.tmp), masks={"mtq": bit(17), "ab6": value})
                steps(h, 1.0)
                self.assertIsNone(h.seen[-1].switch)
                self.assertNotEqual(h.svc.state, "active")
                self.assertSilent(h)
        h = harness(tempfile.mkdtemp(dir=self.tmp), masks={"mtq": bit(17), "ab6": bit(57)})
        steps(h, 1.0)
        self.assertIsNone(h.seen[-1].switch)                    # SWITCH None: no rig switch
        self.assertEqual(h.svc.state, "active")
        self.assertIn("ab6", sum(h.backend.found, ()))          # looked for all the same (13.6)


class Knob(Base):
    def test_the_held_set_is_handed_over_and_the_knob_mutes_nothing(self):
        """R9 is withdrawn (plan 13.11; the user, Dec 13, about 6:26 PM: the switch is in the
        dashboard only): with the shipped constants no detent, between detents and a knob never
        seen mute nothing. (Whether a patched MUTED_DETENTS still mutes is the governor's test.)"""
        self.assertEqual(limits.MUTED_DETENTS, ())
        h = harness(self.tmp)
        steps(h, 0.5)
        self.assertEqual(h.seen[-1].knob, frozenset({17}))
        self.assertEqual(h.svc.state, "active")
        for mask, held in ((bit(17, 19), {17, 19}), (bit(19), {19}), (bit(20), {20}),
                           (bit(21), {21}), (0, set()), (bit(18), {18})):
            h.backend.masks["mtq"] = mask
            steps(h, 0.5)
            self.assertEqual(h.seen[-1].knob, frozenset(held))
            self.assertEqual((h.svc.state, h.svc.why), ("active", ""), mask)
            self.assertIs(status(h)["muted"], False)
        h = harness(tempfile.mkdtemp(dir=self.tmp), masks={"mtq": 0})   # never seen on a detent
        steps(h, 1.0)
        self.assertEqual((h.svc.state, h.svc.why), ("active", ""))

    def test_R9_mtq_not_readable_is_waiting_rig(self):
        riginput = sources._riginput()
        for masks in ({}, {"mtq": riginput.NOT_YET}, {"mtq": None}, {"mtq": RuntimeError}):
            h = harness(tempfile.mkdtemp(dir=self.tmp), masks=masks)
            steps(h, 1.0)
            self.assertIsNone(h.seen[-1].knob)
            self.assertEqual((h.svc.state, h.svc.why), ("waiting", "rig"))
            self.assertSilent(h)


class Errors(Base):
    def test_R12_a_model_that_raises_gives_ready_internal_error_with_nothing_playing(self):
        """Done when 5, second half."""
        h = harness(self.tmp)
        steps(h, 1.0)
        self.assertIn(1, h.fake.live())
        h.svc.model.read = mock.Mock(side_effect=ValueError("a path C:/x"))
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "ready")
        self.assertSilent(h)
        st = status(h)
        self.assertEqual(st["state"], "ready")
        if B1F:
            self.assertEqual(st["why"], "internal error")
            self.assertGreater(st["counts"]["errors"], 0)
        self.assertTrue(h.seen[-1] is not None and getattr(h.seen[-1], "error", True))
        h.svc.model.read = model.Model().read
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "active")
        log = log_text(self.tmp)
        self.assertEqual(log.count("internal error begins ValueError"), 1)
        self.assertEqual(log.count("internal error ends"), 1)
        self.assertNotIn("C:/x", log)

    def test_R12_states_above_ready_keep_their_word(self):
        # The knob mutes nothing since Dec 13 (no rig mute): the settings' switch is the stop.
        h = harness(self.tmp, masks={"mtq": bit(20)})
        write_settings(h, {"schema": 1, "enabled": False})
        h.svc.model.read = mock.Mock(side_effect=KeyError("x"))
        steps(h, 2.1)
        self.assertEqual((h.svc.state, h.svc.why), ("off", "settings"))
        self.assertSilent(h)

    def test_R12_every_source_raising_never_ends_the_loop(self):
        for what in ("latest", "buttons", "find", "foreground", "plist", "info", "open",
                     "stop_all", "periodic", "factory", "stream factory"):
            tmp = tempfile.mkdtemp(dir=self.tmp)
            h = harness(tmp)
            steps(h, 1.0)
            if what == "latest":
                h.reader.raises = OSError
            elif what == "buttons":
                h.backend.masks["mtq"] = RuntimeError
            elif what == "find":
                h.backend.masks["mtq"] = None
                h.backend.find_raises = OSError
            elif what == "foreground":
                h.backend.fg = OSError
            elif what == "plist":
                h.svc.game._plist = mock.Mock(side_effect=OSError("x"))
            elif what == "factory":
                h.svc._to_idle()
                h.svc._make_rig = mock.Mock(side_effect=OSError("x"))
            elif what == "stream factory":
                h.svc._to_idle()
                h.svc._make_stream = mock.Mock(side_effect=OSError("x"))
            elif what == "open":                               # a fault closes it; opens then fail
                h.fake.fail_on("periodic", base.BaseFault, times=1)
                h.fake.fail_on("open", base.BaseFault)
            elif what == "stop_all":                           # met on the way out of active
                h.fake.fail_on("stop_all", base.BaseFault)
                write_settings(h, {"schema": 1, "enabled": False})
            else:
                h.fake.fail_on(what, base.BaseFault)
            steps(h, limits.RETRY_S + 2.5)                     # no exception out of step()
            self.assertNotEqual(h.svc.state, "active", what)
            self.assertSilent(h)


class StatusFile(Base):
    KEYS = {"schema", "version", "written", "state", "why", "dry", "switch", "knob", "muted",
            "sources", "gate", "cap", "master", "settings", "effects", "counts", "game_ffb_frames"}

    def test_R29_shape_and_nothing_personal_in_status_logs_and_trace(self):
        # The snapshot carries plan 13.6's readings and a weapons list with invented words of its
        # own beside `ready_to_fire`; none of them, nor the R29 values, may reach a file (R60).
        snap = fx.snapshot(boost_engaged=True, g_limit=13.6, warn_hit="NOMINAL",
                           power_weapons=True, power_engines=True, warn_qdrv="OFF",
                           other={"weapons": {"weapons": [{"ready_to_fire": True,
                                                            "name": "INVENTED_GUN_7733"}]}})
        with mock.patch.object(governor.Governor, "torque", _torque, create=True):
            h = harness(self.tmp, trace=True, snap=snap, masks={"mtq": bit(17), "ab6": bit(1)})
            h.fake.torque_reading = {"x": 0.0304, "y": -0.0012}
            steps(h, 3.0)
        st = status(h)
        self.addCleanup(h.svc.shutdown)
        self.assertEqual(set(st), self.KEYS)
        self.assertEqual(set(st["sources"]), {"game", "stream", "stream_age_ms", "rig", "ab6",
                                              "cockpit", "sdk_file", "base", "base_mode",
                                              "stream_why"})              # T981 A5's key
        self.assertIs(st["sources"]["ab6"], True)
        self.assertEqual(set(st["gate"]), {"seated", "pilot", "spaceship", "front", "fresh"})
        self.assertEqual(set(st["counts"]), {"commands", "refused", "faults", "lapsed", "errors"})
        self.assertEqual(tuple(st["effects"]), settings.NAMES)               # the thirty-three
        self.assertEqual((st["state"], st["cap"], st["knob"], st["settings"]),
                         ("active", limits.HARD_CAP_PCT, 1, "default"))
        self.assertTrue(st["effects"]["boost"]["playing"])
        self.assertTrue(h.fake.made("torque"))
        texts = []
        for root, _dirs, files in os.walk(self.tmp):
            for name in files:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as fh:
                    texts.append(fh.read())
        blob = "\n".join(texts)
        for secret in (str(fx.BALANCE), fx.SEAT, fx.ENTITY_A, fx.PRESET, "100000001",
                       "INVENTED_GUN_7733"):
            self.assertNotIn(secret, blob)

    def test_R29_gate_keys_null_when_not_worked_out(self):
        h = harness(self.tmp, table=[(200, "MOZADeviceService.exe")])
        steps(h, 1.0)
        st = status(h)
        self.assertEqual(st["gate"], dict.fromkeys(("seated", "pilot", "spaceship", "front", "fresh")))
        self.assertEqual((st["state"], st["why"]), ("idle", ""))

    def test_R29_written_whole_through_a_temporary_file(self):
        replaced = []
        real = os.replace

        def spy(src, dst):
            replaced.append((os.path.dirname(str(src)), os.path.basename(str(dst))))
            return real(src, dst)
        with mock.patch.object(service.os, "replace", spy):
            h = harness(self.tmp)
            steps(h, 3.0)
        mine = [r for r in replaced if r[1] == "status.json"]
        self.assertGreaterEqual(len(mine), 2)
        self.assertTrue(all(os.path.samefile(d, self.tmp) for d, _ in mine))

    def test_R29_every_2_s_and_why_only_listed_words(self):
        allowed = {"idle": {""}, "active": {""}, "waiting": set(governor.WAITING_WHYS),
                   "off": set(governor.OFF_WHYS), "muted": set(governor.MUTED_WHYS),
                   "ready": set(governor.READY_WHYS) | {"internal error"},
                   "fault": set(governor.FAULT_WHYS)}
        h = harness(self.tmp)
        written = []
        real = service.write_whole
        with mock.patch.object(service, "write_whole",
                               lambda p, t, **kw: (written.append((h.clock(), t)), real(p, t, **kw))):
            steps(h, 6.0)
        times = [t for t, text in written if '"state"' in text]
        self.assertGreater(len(times), 2)
        self.assertTrue(all(b - a <= service.STATUS_S + limits.TICK_S + 1e-6
                            for a, b in zip(times, times[1:])))
        for _t, text in written:
            if '"state"' in text:
                obj = json.loads(text)
                self.assertIn(obj["why"], allowed[obj["state"]])


class Logs(Base):
    def test_T852_start_lines_carry_the_sizes_in_force(self):
        """Every start line carries the cap, the spring's cap and the size the governor shared
        each axis by, read at use (a patched limit is the one written), so the flight reader can
        restate 13.5's shared bed factor; an end line carries none."""
        with mock.patch.object(limits, "HARD_CAP_PCT", 37.5), \
                mock.patch.object(limits, "SPRING_CAP_PCT", 12.25), \
                mock.patch.object(effects, "SIZE_PCT", 29.0):
            h = harness(self.tmp)
            steps(h, 1.0)
            h.reader.snap = fx.snapshot(boost_engaged=False)
            steps(h, 1.0)
        lines = [json.loads(x) for x in log_text(self.tmp, "effects").splitlines()]
        starts = [x for x in lines if x["event"] == "start"]
        self.assertTrue(starts)
        for x in starts:
            self.assertEqual((x["cap"], x["spring_cap"], x["size"]), (37.5, 12.25, 29), x)
        ends = [x for x in lines if x["event"] == "end"]
        self.assertTrue(ends)
        self.assertFalse(any(SIZE_KEYS & set(x) for x in ends))

    def test_R30_effect_log_start_and_continuous_end(self):
        h = harness(self.tmp)
        steps(h, 1.0)
        h.reader.snap = fx.snapshot(boost_engaged=False)
        steps(h, 1.0)
        folder = os.path.join(self.tmp, "log")
        lines = [json.loads(x) for x in log_text(self.tmp, "effects").splitlines()]
        boost = [(x["event"], x["dry"]) for x in lines if x["effect"] == "boost"]
        self.assertEqual(boost, [("start", True), ("end", True)])
        keys = {"t", "mono_ns", "effect", "event", "axis", "magnitude", "duration_ms", "why", "dry"}
        # a start of a sent command carries "sent": true since plan 13.16.5; an end carries none
        self.assertEqual(set(lines[0]), keys | {"sent"} | SIZE_KEYS)       # sizes since T852
        self.assertIs(lines[0]["sent"], True)
        end = [x for x in lines if x["effect"] == "boost" and x["event"] == "end"][0]
        self.assertEqual(set(end), keys)

    def test_R30_trimmed_to_14_days_and_20_mb(self):
        folder = os.path.join(self.tmp, "log")
        os.makedirs(folder)
        wall = 1.8e9
        day = lambda n: service.datetime.fromtimestamp(wall - n * 86400, service.timezone.utc)\
            .strftime("%Y%m%d")
        for n in (0, 3, 13, 14, 30):
            with open(os.path.join(folder, "scffb-%s.log" % day(n)), "w") as fh:
                fh.write("x" * 1000)
        with mock.patch.object(service, "LOG_MAX_BYTES", 2500):
            service.Logs(folder, lambda: wall).trim()
        left = sorted(os.listdir(folder))
        self.assertEqual(left, ["scffb-%s.log" % day(3), "scffb-%s.log" % day(0)])


# The commands of T837's scripts, made with the effects' own builders so they carry real slots and
# ranks (T834's probe_log.py). The spool and the thump share slot 15; the tunnel's bed is on slot 9,
# its exit cue on the cue slot 24.
SPOOL = effects._bed("quantum", "sine", "x", effects.QUANTUM_PCT, effects.QUANTUM_PERIOD_MS,
                     "quantum spool")
THUMP = effects._event("quantum", "square", "x", effects.EXIT_PCT, effects.EXIT_PERIOD_MS,
                       effects.EXIT_MS, effects.EXIT_GAP_MS, "quantum exit")
TUNNEL_BED = effects._periodic("tunnel", "sine", "x", 20.0, effects.TUNNEL_PERIOD_MS,
                               limits.MAX_LIFE_MS, True, None, "tunnel", effects.BED,
                               slot=effects.SLOT["thrust"])
TUNNEL_EXIT = effects._event("tunnel", "square", "y", effects.CUE_PCT, 120, 120, None,
                             "tunnel exit", slot=effects.CUE_SLOT)
THUMP_X = effects._event("quantum", "square", "x", effects.EXIT_PCT, effects.EXIT_PERIOD_MS,
                         effects.EXIT_MS, effects.EXIT_GAP_MS, "quantum exit",
                         slot=effects.CUE_SLOT)
SPOOL_Y = effects._periodic("quantum", "sine", "y", 20.0, effects.QUANTUM_PERIOD_MS,
                            limits.MAX_LIFE_MS, True, None, "quantum spool", effects.BED,
                            slot=effects.SLOT["quantum"])


def springs(coefficient=20.0):
    """`stiffness`'s two springs, as effects.stiffness builds them."""
    saturation = limits.SPRING_CAP_PCT if effects.STIFF_SATURATION_PCT is None \
        else effects.STIFF_SATURATION_PCT
    return [effects.Command("stiffness", effects.STIFF_SLOTS[axis], "spring", None, axis,
                            saturation, None, limits.MAX_LIFE_MS, coefficient, True, None,
                            "g_force", effects.BED) for axis in ("x", "y")]


class EffectLogByRecord(Base):
    """T837 (T834's ruling, section 4, L1 to L4): the effect log's `end` lines follow the
    governor's live continuous records (`governor.Result.continuous`), not effect names. Through
    the real Service and Governor of `harness`, with only the effects scripted: `_wanted` returns
    what the script asks for on the present tick (the governor calls it once a tick with Inputs),
    a continuous command on every tick of its span and a one-shot on the first only. The
    harness's snapshot keeps the gate open; with `_wanted` replaced its boost no longer plays."""

    KEYS = {"t", "mono_ns", "effect", "event", "axis", "magnitude", "duration_ms", "why", "dry"}

    def run_script(self, script):
        """script: [(commands, seconds)]. Steps the service until it is active with nothing asked,
        then through the script, and on for 1 s with nothing asked. Returns (the effect log's
        lines, [(the tick's time, its Result)] of every tick of the script and after)."""
        h = harness(self.tmp)
        self.h = h
        box = {"cmds": []}

        def wanted(inputs, previous, state, cfg=None):
            out = box["cmds"]
            box["cmds"] = [c for c in out if c.continuous]   # a second call repeats no one-shot
            return list(out)
        h.svc.governor._wanted = wanted
        for _ in range(40):
            if h.svc.state == "active":
                break
            steps(h, limits.TICK_S)
        self.assertEqual(h.svc.state, "active")
        ticks = []
        real = h.svc.governor.tick

        def tick(inputs, age, flags=None, cfg=None):
            result = real(inputs, age, flags, cfg)
            ticks.append((h.clock(), result))
            return result
        h.svc.governor.tick = tick
        for cmds, seconds in list(script) + [([], 1.0)]:
            for k in range(int(round(seconds / limits.TICK_S))):
                box["cmds"] = [c for c in cmds if c.continuous or k == 0]
                steps(h, limits.TICK_S)
        lines = [json.loads(x) for x in log_text(self.tmp, "effects").splitlines()]
        return lines, ticks

    def of(self, lines, effect):
        return [(x["event"], x["why"]) for x in lines if x["effect"] == effect]

    def assertEndsFollowRecords(self, lines, ticks):
        """L1: an `end` line for a name exactly on each tick where it leaves Result.continuous,
        and on no other."""
        want, before = [], frozenset()
        for t, result in ticks:
            want += [(int(t * 1e9), name) for name in sorted(before - result.continuous)]
            before = result.continuous
        got = [(x["mono_ns"], x["effect"]) for x in lines if x["event"] == "end"]
        self.assertEqual(got, want)

    def test_L1_an_end_line_on_the_tick_a_name_leaves_the_records(self):
        """A spool that plays and stops, a tunnel's bed stopped on the tick its exit cue starts,
        and the two springs: each `end` line is on the tick its name left Result.continuous."""
        lines, ticks = self.run_script([([SPOOL], 1.0), ([], 0.5), ([TUNNEL_BED], 1.0),
                                        ([TUNNEL_EXIT], 0.5), (springs(), 1.0), ([], 1.0)])
        self.assertEqual(self.of(lines, "quantum"), [("start", "quantum spool"), ("end", "")])
        self.assertEqual([e for e, _w in self.of(lines, "stiffness")], ["start", "end"])
        ends = [x for x in lines if x["event"] == "end"]
        self.assertEqual([x["effect"] for x in ends], ["quantum", "tunnel", "stiffness"])
        self.assertEndsFollowRecords(lines, ticks)
        stop = [t for t, r in ticks if r.stops][0]          # the spool's stop is the first
        self.assertEqual(ends[0]["mono_ns"], int(stop * 1e9))

    def test_L2_exit_thump_after_a_spool_gets_no_end(self):
        """The quantum exit's thump (a one-shot named `quantum`) after a spool (a bed of that name)
        gets its `start` and no `end` (main wrote one 0.25 s after its start: T830's false
        spools)."""
        lines, ticks = self.run_script([([SPOOL], 1.0), ([], 1.0), ([THUMP], 1.0)])
        self.assertEqual(self.of(lines, "quantum"), [("start", "quantum spool"), ("end", ""),
                                                     ("start", "quantum exit")])
        self.assertEqual([x["effect"] for x in lines], ["quantum"] * 3)     # nothing else
        self.assertEndsFollowRecords(lines, ticks)
        thump = [t for t, r in ticks if r.sent and not r.sent[0].continuous]
        self.assertEqual(len(thump), 1)
        self.assertIn("quantum", dict(ticks)[thump[0]].playing)              # it did play

    def test_L2_bed_ends_on_the_tick_its_cue_starts(self):
        """The tunnel's bed (slot 9) stopped on the tick its exit cue (slot 24, the same name)
        starts: the bed's `end` on that tick, after the cue's `start`, with one mono_ns (main held
        it back 0.15 s, until the cue's record was gone)."""
        lines, ticks = self.run_script([([TUNNEL_BED], 1.0), ([TUNNEL_EXIT], 1.0)])
        tunnel = [x for x in lines if x["effect"] == "tunnel"]
        self.assertEqual([(x["event"], x["why"]) for x in tunnel],
                         [("start", "tunnel"), ("start", "tunnel exit"), ("end", "")])
        self.assertEqual(tunnel[1]["mono_ns"], tunnel[2]["mono_ns"])
        self.assertEqual(tunnel[1]["duration_ms"], 120)
        self.assertEndsFollowRecords(lines, ticks)

    def test_L3_one_shot_never_hides_a_continuous_start(self):
        """A `quantum` one-shot on x and a `quantum` bed on y on one tick: the governor sends x
        first, so the one-shot is first in Result.sent (main then gave the bed no `start`). Two
        `start` lines on that tick, then one `end` when the bed stops."""
        lines, ticks = self.run_script([([THUMP_X, SPOOL_Y], 0.5)])
        first = [r for _t, r in ticks if r.sent][0]
        self.assertEqual([(s.axis, s.continuous) for s in first.sent], [("x", False), ("y", True)])
        quantum = [x for x in lines if x["effect"] == "quantum"]
        self.assertEqual([(x["event"], x["why"]) for x in quantum],
                         [("start", "quantum exit"), ("start", "quantum spool"), ("end", "")])
        self.assertEqual(quantum[0]["mono_ns"], quantum[1]["mono_ns"])
        self.assertEqual([x["axis"] for x in quantum[:2]], ["x", "y"])
        self.assertEndsFollowRecords(lines, ticks)

    def test_L3_two_springs_one_start(self):
        """`stiffness` on x and y in one tick: one `start`, and one `end` when both are gone."""
        lines, ticks = self.run_script([(springs(), 1.0)])
        sent = [s for _t, r in ticks for s in r.sent if s.effect == "stiffness"]
        self.assertEqual({s.axis for s in sent[:2]}, {"x", "y"})
        self.assertEqual(self.of(lines, "stiffness"), [("start", "g_force"), ("end", "")])
        self.assertEndsFollowRecords(lines, ticks)

    def test_L4_status_shows_a_one_shot_playing(self):
        """While a one-shot's record is live, status shows it playing (Result.playing, unchanged);
        it gets no `end` line, its `start` line keeps its keys, and `_last_start` its wall time."""
        h = harness(self.tmp)
        box = {"cmds": []}

        def wanted(inputs, previous, state, cfg=None):
            out, box["cmds"] = box["cmds"], []
            return out
        h.svc.governor._wanted = wanted
        steps(h, 0.5)
        self.assertEqual(h.svc.state, "active")
        box["cmds"] = [THUMP]
        sent_at = h.clock()
        steps(h, limits.TICK_S)
        self.assertEqual(h.svc.result.continuous, frozenset())
        self.assertIn("quantum", h.svc.result.playing)
        self.assertIs(h.svc.status()["effects"]["quantum"]["playing"], True)
        self.assertEqual(h.svc._last_start["quantum"], 1.8e9 + sent_at)
        steps(h, 1.0)
        self.assertIs(h.svc.status()["effects"]["quantum"]["playing"], False)
        lines = [json.loads(x) for x in log_text(self.tmp, "effects").splitlines()]
        self.assertEqual(self.of(lines, "quantum"), [("start", "quantum exit")])
        self.assertEqual(set(lines[0]), self.KEYS | {"sent"} | SIZE_KEYS)
        self.assertEqual((lines[0]["sent"], lines[0]["duration_ms"]), (True, effects.EXIT_MS))


class Settings(Base):
    def test_R31_a_change_is_picked_up_within_2_s(self):
        h = harness(self.tmp)
        steps(h, 1.0)
        write_settings(h, {"schema": 1, "master": 40})
        steps(h, 2.05)
        self.assertEqual(status(h)["master"], 40)

    def test_R31_an_invalid_file_is_read_again_when_its_stamp_did_not_move(self):
        h = harness(self.tmp)
        path = os.path.join(self.tmp, "settings.json")
        bad = '{"schema": 1, "master": 40 '
        good = '{"schema": 1, "master": 40}'
        self.assertEqual(len(bad), len(good))
        write_settings(h, bad)
        steps(h, 2.1)
        self.assertEqual(h.svc.settings_word, "invalid")
        st = os.stat(path)
        write_settings(h, good)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual(settings.stamp(path), (st.st_size, st.st_mtime_ns))
        steps(h, 2.1)
        self.assertEqual(h.svc.settings_word, "ok")
        self.assertEqual(h.svc.state, "active")

    def test_learned_heights_loaded_and_saved_through_a_temporary_file(self):
        with open(os.path.join(self.tmp, "learned.json"), "w") as fh:
            json.dump({"schema": 1, "rest_alt": {"TEST_Skiff": 1.6, "bad name!": 2, "TEST_B": 99}},
                      fh)
        h = harness(self.tmp)
        self.assertEqual(h.svc.effects_state.learned(), {"TEST_Skiff": 1.6})
        h.svc.effects_state.learn("TEST_Skiff", 1.62)               # within 0.05 m: not saved
        steps(h, 0.1)
        h.svc.effects_state.learn("TEST_Barge", 3.0)
        steps(h, 0.1)
        with open(os.path.join(self.tmp, "learned.json")) as fh:
            self.assertEqual(json.load(fh)["rest_alt"], {"TEST_Skiff": 1.62, "TEST_Barge": 3.0})


class Trace(Base):
    def test_R33_trace_holds_the_inputs_fields_the_state_and_the_flags_only(self):
        h = harness(self.tmp, trace=True)
        steps(h, 0.5)
        h.reader.snap = fx.snapshot(boost_engaged=False)
        steps(h, 0.5)
        h.svc.shutdown()
        folder = os.path.join(self.tmp, "trace")
        lines = [json.loads(x) for x in read(os.path.join(folder, os.listdir(folder)[0])).splitlines()]
        snaps = [x for x in lines if "inputs" in x]
        sticks = [x for x in lines if "inputs" not in x]
        self.assertEqual(len(snaps), 2)                             # one per new snapshot
        for line in snaps:
            self.assertEqual(set(line), {"t", "inputs", "state", "why", "flags", "rig",
                                         "fire_mode", "load", "q", "knob", "tools",
                                         "tunnel", "tunnel_g", "rush"})          # 13.16.6
            self.assertEqual(set(line["inputs"]), set(model.FIELDS))
        self.assertEqual(snaps[0]["flags"]["knob"], [17])
        # one stick line per active tick (plan 13.6), and nothing else
        self.assertGreater(len(sticks), 10)
        for line in sticks:
            self.assertEqual(set(line), {"t", "stick", "torque"})
        gaps = {round(b["t"] - a["t"], 3) for a, b in zip(sticks, sticks[1:])}
        self.assertEqual(gaps, {limits.TICK_S})

    def test_replay_of_B1_fixtures_as_traces_gives_what_B1_tests_expect(self):
        """Done when 3."""
        streams = {"gear": fx.gear_cycle, "boost": fx.boost, "burst": fx.countermeasure_burst,
                   "landings": fx.two_landings, "turn": fx.turn, "vtol": fx.vtol_cycle}
        flags = service.make_flags(knob=17, front=True)
        for name, make in streams.items():
            run = tl.run(make())
            want = [service.format_call(c) for c in run.base.calls if c.method != "open"]
            self.assertTrue(any(" periodic " in w or " spring " in w for w in want), name)
            reader = model.Model()
            path = os.path.join(self.tmp, name + ".jsonl")
            with open(path, "w", encoding="utf-8") as fh:
                for t, snap in make():
                    fh.write(service.trace_line(reader.read(snap, t), "active", "", flags))
            self.assertEqual(service.replay(path), want, name)


def _torque(self):
    """Governor.torque() as plan 13.6 words it (a pass-through to the base), for the tests that
    run before stage E2 gives the governor its own; with E2's in place, it is used instead."""
    return self.base.torque()


def trace_lines(tmp):
    folder = os.path.join(tmp, "trace")
    return [json.loads(x) for x in read(os.path.join(folder, os.listdir(folder)[0])).splitlines()]


class NewTrace(Base):
    """Plan section 13.6 in the service (R60): the rig, the stick and torque line, status."""

    def harness(self, trace=True, **kw):
        torque = governor.Governor.torque if hasattr(governor.Governor, "torque") else _torque
        patcher = mock.patch.object(governor.Governor, "torque", torque, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        h = harness(tempfile.mkdtemp(dir=self.tmp), trace=trace, **kw)
        h.backend.axes.update({("ab6", "X"): 0.5012, ("ab6", "Y"): 0.4987,
                               ("mtq", "SL0"): 0.21, ("mtq", "SL1"): 0.0})
        h.fake.torque_reading = {"x": 0.0304, "y": -0.0012}
        return h

    def test_R60_the_rig_the_stick_and_the_torque_in_the_trace(self):
        h = self.harness(masks={"mtq": bit(17, 22), "ab6": bit(1)})
        steps(h, 1.0)
        h.svc.shutdown()
        lines = trace_lines(h.tmp)
        snaps = [x for x in lines if "inputs" in x]
        sticks = [x for x in lines if "stick" in x]
        self.assertEqual(snaps[-1]["rig"], {"ab6_held": [1], "ab6_pressed": [],
                                            "mtq_held": [17, 22], "mtq_pressed": [],
                                            "flaps": 0.21, "speedbrake": 0.0})
        self.assertEqual(snaps[0]["rig"]["ab6_pressed"], [])        # the first read: no press
        self.assertEqual(sticks[-1]["stick"], [0.5012, 0.4987])
        self.assertEqual(sticks[-1]["torque"], [0.0304, -0.0012])
        for name in ("g_limit", "master", "jump", "weapons_ready"):
            self.assertIn(name, snaps[-1]["inputs"])
        self.assertIn(snaps[-1]["fire_mode"], ("guns", "missiles", None))
        self.assertEqual(snaps[-1]["q"], 0.0)

    def test_R60_the_effects_state_and_q_as_written(self):
        from types import SimpleNamespace as NS
        inputs = model.Model().read(fx.snapshot(speed_mps=100.0, other=fx.density(1.53)), 1.0)
        flags = service.make_flags(knob=17, front=True)
        cases = ((None, (None, None)), (NS(), (None, None)),
                 (NS(fire_mode="guns", load=0.62049), ("guns", 0.62049)),
                 (NS(fire_mode="guns", load=0.2749912), ("guns", 0.27499)),   # T852
                 (NS(fire_mode="missiles", load=1), ("missiles", 1.0)),
                 (NS(fire_mode="rockets", load=float("nan")), (None, None)),
                 (NS(fire_mode=None, load=True), (None, None)))
        for state, want in cases:
            line = json.loads(service.trace_line(inputs, "active", "", flags, None, state))
            self.assertEqual((line["fire_mode"], line["load"]), want, state)
            self.assertEqual((line["q"], line["rig"]), (15300.0, None))
        no_speed = model.Model().read(fx.snapshot(speed_mps=fx.ABSENT), 1.0)
        self.assertIsNone(json.loads(service.trace_line(no_speed, "active", "", flags))["q"])

    def test_R60_torque_only_with_trace_only_while_active_at_most_every_0_2_s(self):
        h = self.harness(trace=False)
        steps(h, 2.0)
        self.assertEqual(h.svc.state, "active")
        self.assertEqual(h.fake.made("torque"), [])                 # a dry run without --trace
        h = self.harness()
        steps(h, 2.0)
        calls = [c.t for c in h.fake.made("torque")]
        self.assertGreater(len(calls), 5)
        # F-H: the plan's 0.2 s (R60), not service.TORQUE_S itself, which a change could lower.
        self.assertTrue(all(b - a >= 0.2 - 1e-9 for a, b in zip(calls, calls[1:])))
        write_settings(h, {"schema": 1, "enabled": False})       # off: no read, no stick line
        steps(h, 2.1)
        self.assertEqual(h.svc.state, "off")
        before = len(h.fake.made("torque"))
        lines_before = len([x for x in trace_lines(h.tmp) if "stick" in x])
        steps(h, 1.0)
        self.assertEqual(len(h.fake.made("torque")), before)
        self.assertEqual(len([x for x in trace_lines(h.tmp) if "stick" in x]), lines_before)
        h.svc.shutdown()

    def test_R60_a_torque_reading_that_is_not_one_is_not_kept_and_a_raise_reads_nothing(self):
        h = self.harness()
        h.fake.torque_reading = None
        steps(h, 0.5)
        h.fake.torque_reading = {"x": "0.1", "y": 0.0}
        steps(h, 0.5)
        h.fake.fail_on("torque")
        steps(h, 0.5)
        self.assertEqual(h.svc.state, "active")
        h.svc.shutdown()
        sticks = [x for x in trace_lines(h.tmp) if "stick" in x]
        self.assertTrue(sticks)
        self.assertTrue(all(x["torque"] == [None, None] for x in sticks))

    def test_R60_a_press_between_two_snapshot_lines_is_in_the_next_one(self):
        h = self.harness(masks={"mtq": bit(17), "ab6": 0})
        steps(h, 0.5)                                # the same snapshot object: no new line
        h.backend.masks["ab6"] = (bit(2), 0)         # a press and release inside one read
        steps(h, limits.TICK_S)
        h.backend.masks["ab6"] = 0
        steps(h, 0.2)
        h.reader.snap = fx.snapshot(boost_engaged=True)
        steps(h, limits.TICK_S)
        h.reader.snap = fx.snapshot(boost_engaged=True)
        steps(h, limits.TICK_S)
        h.svc.shutdown()
        snaps = [x for x in trace_lines(h.tmp) if "inputs" in x]
        self.assertEqual([x["rig"]["ab6_pressed"] for x in snaps], [[], [2], []])

    def test_R60_the_ab6_missing_is_not_waiting_and_status_says_so(self):
        h = self.harness(masks={"mtq": bit(17)})
        steps(h, 1.0)
        self.assertEqual(h.svc.state, "active")
        st = status(h)
        self.assertEqual((st["sources"]["rig"], st["sources"]["ab6"]), (True, False))
        h.svc.shutdown()
        lines = trace_lines(h.tmp)
        snap = [x for x in lines if "inputs" in x][-1]
        self.assertEqual((snap["rig"]["ab6_held"], snap["rig"]["ab6_pressed"]), (None, None))
        self.assertEqual([x for x in lines if "stick" in x][-1]["stick"], [None, None])

    def test_R60_flags_carry_the_rig_once_the_governor_has_the_field(self):
        h = self.harness(masks={"mtq": bit(17), "ab6": bit(1, 6)})
        steps(h, 0.5)
        if "rig" not in governor.Flags._fields:
            self.skipTest("governor.Flags has no `rig` before stage E2")
        rig = h.seen[-1].rig
        self.assertIsInstance(rig, sources.RigNow)
        self.assertEqual((rig.ab6_held, rig.stick), (frozenset({1, 6}), (0.5012, 0.4987)))

    def test_R60_the_boost_kick_shows_as_boost_in_status(self):
        if not callable(getattr(service.effects, "setting_name", None)):
            self.skipTest("effects.setting_name comes with stage E2")
        h = self.harness(snap=fx.snapshot(boost_engaged=False))
        steps(h, 1.0)
        st = status(h)
        self.assertEqual((st["effects"]["boost"]["playing"], st["effects"]["boost"]["last"]),
                         (False, None))
        h.svc.result = h.svc.result._replace(playing=frozenset({"boost_kick"}))
        h.svc._last_start = {"boost_kick": 1.8e9 + 5.0, "boost": 1.8e9 + 2.0}
        st = h.svc.status()
        self.assertEqual((st["effects"]["boost"]["playing"], st["effects"]["boost"]["last"]),
                         (True, service._iso(1.8e9 + 5.0)))
        self.assertNotIn("boost_kick", st["effects"])

    def test_R60_set_takes_the_new_effect_names(self):
        self.assertEqual(service._set_value("thrust.on", "false"), (["thrust", "on"], False))
        self.assertEqual(service._set_value("missile_warning.strength", "40"),
                         (["missile_warning", "strength"], 40))
        self.assertIsNone(service._set_value("wind.on", "true"))

    def test_R55_an_old_trace_line_still_reads_and_replays(self):
        reader = model.Model()
        old_fields = model.FIELDS[:model.FIELDS.index("g_limit")]
        path = os.path.join(self.tmp, "old.jsonl")
        flags = service.make_flags(knob=17, front=True)
        with open(path, "w", encoding="utf-8") as fh:
            for t, snap in fx.boost():
                obj = json.loads(service.trace_line(reader.read(snap, t), "active", "", flags))
                obj = {"t": obj["t"], "inputs": {f: obj["inputs"][f] for f in old_fields},
                       "state": "active", "why": "", "flags": obj["flags"]}
                fh.write(json.dumps(obj) + "\n")
        first = json.loads(read(path).splitlines()[0])
        inputs = service.inputs_from_trace(first)
        self.assertEqual(tuple(getattr(inputs, f) for f in model.FIELDS[len(old_fields):]),
                         (None,) * (len(model.FIELDS) - len(old_fields)))
        self.assertIsNone(service.rig_from_trace(first))
        run = tl.run(fx.boost())
        self.assertEqual(service.replay(path),
                         [service.format_call(c) for c in run.base.calls if c.method != "open"])

    def test_R60_a_traced_press_reaches_the_replay_once(self):
        reader = model.Model()
        flags = service.make_flags(knob=17, front=True)
        rig = sources.RigNow(frozenset({2}), (2,), frozenset({17}), (), None, None, None)
        quiet = rig._replace(ab6_pressed=())
        path = os.path.join(self.tmp, "press.jsonl")
        with open(path, "w", encoding="utf-8") as fh:
            for k, (t, snap) in enumerate(fx.boost()):
                if k % 4:                                  # a line every 4 snapshots: each one
                    continue                               # lasts several ticks of the replay
                fh.write(service.trace_line(reader.read(snap, t), "active", "", flags,
                                            rig if k in (8, 12) else quiet))
                if k == 8:
                    fh.write(service.stick_line(t, (0.5, 0.5), None))
        seen = []
        real = governor.Governor.tick

        def spy(gov, inputs, age, flags=None, cfg=None):
            seen.append(getattr(flags, "rig", None))
            return real(gov, inputs, age, flags, cfg)
        with mock.patch.object(governor.Governor, "tick", spy):
            service.replay(path)
        if "rig" not in governor.Flags._fields:
            self.skipTest("governor.Flags has no `rig` before stage E2")
        presses = [r.ab6_pressed for r in seen if r is not None and r.ab6_pressed]
        self.assertEqual(presses, [(2,), (2,)])           # one per traced line, not per tick
        self.assertGreater(len([r for r in seen if r is not None]), 10)

    def test_R60_a_new_trace_with_stick_lines_replays(self):
        h = self.harness(masks={"mtq": bit(17), "ab6": bit(1)})
        steps(h, 1.0)
        h.svc.shutdown()
        folder = os.path.join(h.tmp, "trace")
        path = os.path.join(folder, os.listdir(folder)[0])
        self.assertTrue(service.replay(path))
        rig = service.rig_from_trace([x for x in trace_lines(h.tmp) if "inputs" in x][-1])
        self.assertEqual(rig, sources.RigNow(frozenset({1}), (), frozenset({17}), (), None, 0.21,
                                             0.0))


TOOL_EFFECTS = ("laser", "module", "tool_mode", "jettison", "beam", "tractor")
# Plan section 13.10.6's seven new words of the effect log, and the radar ping's, by effect.
NEW_WHYS = (("laser", "laser"), ("module", "module"), ("tool_mode", "tool mode"),
            ("jettison", "jettison"), ("beam", "beam scrape"), ("beam", "beam field"),
            ("tractor", "tractor throw"), ("ping", "ping"))


def _part_a():
    """True once stage E5's part A is on disk: effects.State keeps the six firing beliefs."""
    return isinstance(getattr(service.effects.State(), "tools", None), dict)


class ToolsInService(Base):
    """Plan section 13.10.6 in the service and the settings (R69, part B of stage E5): the six
    mining and salvage effects and the radar ping in settings, status, `set` and the effect log;
    the trace's `knob` and `tools`; an old trace still reads and replays."""

    harness = NewTrace.harness                  # its harness, without running its tests again

    def test_R69_status_lists_the_twenty_one_and_tractor_is_off_by_default(self):
        h = self.harness()
        steps(h, 1.0)
        st = status(h)
        self.assertEqual(tuple(st["effects"]), settings.NAMES)
        self.assertEqual(len(st["effects"]), 33)       # with section 13.16's twelve (RW8) after them
        self.assertTrue(set(TOOL_EFFECTS + ("ping",)) <= set(st["effects"]))
        self.assertEqual(st["effects"]["tractor"],
                         {"on": False, "strength": 100, "playing": False, "last": None})
        for name in ("laser", "module", "tool_mode", "jettison", "beam", "ping"):
            self.assertEqual((st["effects"][name]["on"], st["effects"][name]["strength"]),
                             (True, 100), name)
        write_settings(h, {"schema": 1, "effects": {"tractor": {"on": True, "strength": 40},
                                                    "laser": {"on": False}}})
        steps(h, 2.1)
        st = status(h)
        self.assertEqual(st["settings"], "ok")
        self.assertEqual((st["effects"]["tractor"]["on"], st["effects"]["tractor"]["strength"]),
                         (True, 40))
        self.assertEqual((st["effects"]["laser"]["on"], st["effects"]["laser"]["strength"]),
                         (False, 100))
        self.assertEqual(st["effects"]["beam"]["on"], True)
        h.svc.shutdown()

    def test_R69_set_takes_the_six_and_the_ping(self):
        self.assertEqual(service._set_value("tractor.on", "true"), (["tractor", "on"], True))
        self.assertEqual(service._set_value("tool_mode.strength", "40"),
                         (["tool_mode", "strength"], 40))
        self.assertEqual(service._set_value("ping.on", "False"), (["ping", "on"], False))
        self.assertEqual(service._set_value("beam.strength", "70.5"), (["beam", "strength"], 70.5))
        for key in ("tractors.on", "tool mode.on", "laser.size", "jettison"):
            self.assertIsNone(service._set_value(key, "true"), key)
        args = type("A", (), {"key": "tractor.on", "value": "true", "data": self.tmp})()
        with mock.patch("builtins.print"):
            self.assertEqual(service.cmd_set(args), service.EXIT_OK)
        got, word = settings.load(os.path.join(self.tmp, "settings.json"))
        self.assertEqual((word, got.effect("tractor").on, got.effect("laser").on), ("ok", True, True))

    def test_R69_the_effect_log_writes_the_new_why_words(self):
        h = self.harness()
        steps(h, 0.5)
        sent = tuple(governor.Sent(0.0, name, 18, "periodic", "sine", "x", 70.0, 40, None, None,
                                   False, why) for name, why in NEW_WHYS)
        h.svc._log_effects(h.svc.result._replace(sent=sent, playing=frozenset()), h.clock())
        lines = [json.loads(x) for x in log_text(h.tmp, "effects").splitlines()]
        got = [(x["effect"], x["why"]) for x in lines if x["effect"] in TOOL_EFFECTS + ("ping",)]
        self.assertEqual(got, list(NEW_WHYS))
        h.svc.shutdown()

    def test_R69_the_trace_knob_is_the_resolved_knob(self):
        inputs = model.Model().read(fx.snapshot(), 1.0)
        flags = service.make_flags(knob=frozenset({20}), front=True)
        for knob, want in ((1, 1), (4, 4), (5, 5), (0, None), (6, None), (True, None),
                           ("4", None), (4.0, None), (None, None)):
            line = json.loads(service.trace_line(inputs, "active", "", flags, knob=knob))
            self.assertEqual(line["knob"], want, knob)
            self.assertEqual(line["flags"]["knob"], [20])
        self.assertIsNone(json.loads(service.trace_line(inputs, "active", "", flags))["knob"])
        # live: the governor's resolved knob, which keeps the last detent between two
        h = self.harness(masks={"mtq": bit(20), "ab6": 0})
        steps(h, 0.5)
        for mask in (bit(21), 0):
            h.backend.masks["mtq"] = mask
            steps(h, 0.2)
            h.reader.snap = fx.snapshot(boost_engaged=True)
            steps(h, 0.2)
        h.svc.shutdown()
        snaps = [x for x in trace_lines(h.tmp) if "inputs" in x]
        self.assertEqual([(x["knob"], x["flags"]["knob"]) for x in snaps],
                         [(4, [20]), (5, [21]), (5, [])])

    def test_R69_the_trace_tools_as_written(self):
        from types import SimpleNamespace as NS
        inputs = model.Model().read(fx.snapshot(), 1.0)
        flags = service.make_flags(knob=17, front=True)
        off = dict.fromkeys(service.TOOL_BELIEFS, False)

        def tools(beliefs=None, why=None, power=None, newest=None, **extra):
            t = {"beliefs": dict(off, **(beliefs or {})),
                 "why": dict(dict.fromkeys(service.TOOL_BELIEFS), **(why or {})),
                 "power": power, "newest": newest}
            t.update(extra)
            return NS(tools=t)
        # salvage beliefs listed in section 13.10.5's order, whatever the dict's own order
        salvage = NS(tools={"beliefs": {"fracture": True, "laser": False, "right": False,
                                        "focused": True, "left": False, "disintegrate": False},
                            "why": {"fracture": "press", "focused": "press"}, "power": None,
                            "newest": "fracture"})
        cases = (
            (None, None), (NS(), None), (NS(tools="tools"), None), (NS(tools={}), None),
            (NS(tools={"beliefs": ["laser"]}), None),
            (tools(), {"laser": False, "beams": [], "power": None, "why": None}),
            # 13.10.6's invented example: firing at 60 % power
            (tools({"laser": True}, {"laser": "press"}, 0.6, "laser"),
             {"laser": True, "beams": [], "power": 0.6, "why": "press"}),
            (salvage, {"laser": False, "beams": ["focused", "fracture"], "power": None,
                       "why": "press"}),
            # the newest change's word, not another belief's
            (tools({"left": True}, {"laser": "type", "left": "press"}, None, "laser"),
             {"laser": False, "beams": ["left"], "power": None, "why": "type"}),
            # only True is on; only the seven words; only a belief's name as the newest
            (tools({"laser": 1, "right": "true"}, {"laser": "D:/Temp/not-a-word"}, 0.123456,
                   "laser"),
             {"laser": False, "beams": [], "power": 0.1235, "why": None}),
            (tools({}, {"laser": "speed"}, float("nan"), "wind"),
             {"laser": False, "beams": [], "power": None, "why": None}),
            (tools({}, {"laser": "speed"}, 1.5, "laser"),
             {"laser": False, "beams": [], "power": None, "why": "speed"}),
            (tools({}, {"laser": "lost"}, True, "laser", why_extra="x"),
             {"laser": False, "beams": [], "power": None, "why": "lost"}),
            (NS(tools={"beliefs": {}, "why": "press", "newest": "laser"}),
             {"laser": False, "beams": [], "power": None, "why": None}),
        )
        for state, want in cases:
            line = json.loads(service.trace_line(inputs, "active", "", flags, None, state))
            self.assertEqual(line["tools"], want, state)
        for word in service.BELIEF_WHYS:
            line = json.loads(service.trace_line(inputs, "active", "", flags, None,
                                                 tools({}, {"right": word}, 0.0, "right")))
            self.assertEqual((line["tools"]["why"], line["tools"]["power"]), (word, 0.0))
        self.assertEqual(service.BELIEF_WHYS,
                         ("press", "release", "type", "mode", "seat", "lost", "speed"))
        if hasattr(service.effects, "BELIEFS"):                 # part A's own list
            self.assertEqual(tuple(service.effects.BELIEFS), service.TOOL_BELIEFS)

    def test_R69_a_fresh_effects_state_traces_every_belief_off(self):
        if not _part_a():
            self.skipTest("effects.State keeps the beliefs with part A of stage E5")
        inputs = model.Model().read(fx.snapshot(), 1.0)
        line = json.loads(service.trace_line(inputs, "active", "", service.make_flags(knob=17),
                                             None, service.effects.State()))
        self.assertEqual(line["tools"], {"laser": False, "beams": [], "power": None, "why": None})

    def test_R69_a_mining_tap_and_the_type_switch_reach_the_trace(self):
        if not _part_a():
            self.skipTest("effects.State keeps the beliefs with part A of stage E5")
        h = self.harness(masks={"mtq": bit(20), "ab6": 0})            # the knob on 4: Mining
        steps(h, 0.5)
        self.assertEqual(h.svc.state, "active")
        for button in (1, 24):                     # the trigger tapped, then the laser's type
            h.backend.masks["ab6"] = bit(button)
            steps(h, limits.TICK_S)
            h.backend.masks["ab6"] = 0
            steps(h, 0.2)
            h.reader.snap = fx.snapshot(boost_engaged=True)
            steps(h, limits.TICK_S)
        h.svc.shutdown()
        snaps = [x for x in trace_lines(h.tmp) if "inputs" in x]
        self.assertEqual([x["knob"] for x in snaps], [4, 4, 4])
        self.assertEqual([x["rig"]["ab6_pressed"] for x in snaps], [[], [1], [24]])
        self.assertEqual([(x["tools"]["laser"], x["tools"]["why"]) for x in snaps],
                         [(False, None), (True, "press"), (False, "type")])
        self.assertEqual([x["tools"]["beams"] for x in snaps], [[], [], []])
        if getattr(service.effects, "FLAPS_FULL_AT_ONE", None) is True:
            self.assertEqual(snaps[1]["tools"]["power"], 0.21)    # SL0, the harness's lever

    def test_R69_a_trace_with_knob_and_tools_replays_as_one_without_them(self):
        reader = model.Model()
        flags = service.make_flags(knob=17, front=True)
        rig = sources.RigNow(frozenset({1}), (1,), frozenset({20}), (), None, 0.6, 0.0)
        from types import SimpleNamespace as NS
        state = NS(tools={"beliefs": {"laser": True}, "why": {"laser": "press"}, "power": 0.6,
                          "newest": "laser"})
        new, old = (os.path.join(self.tmp, n + ".jsonl") for n in ("new", "old"))
        with open(new, "w", encoding="utf-8") as fn, open(old, "w", encoding="utf-8") as fo:
            for k, (t, snap) in enumerate(fx.boost()):
                text = service.trace_line(reader.read(snap, t), "active", "", flags,
                                          rig if k == 3 else rig._replace(ab6_pressed=()),
                                          state, knob=4)
                fn.write(text)
                obj = json.loads(text)
                del obj["knob"], obj["tools"]
                fo.write(json.dumps(obj) + "\n")
        first = json.loads(read(new).splitlines()[0])
        self.assertEqual((first["knob"], first["tools"]["laser"]), (4, True))
        self.assertEqual(service.inputs_from_trace(first),
                         service.inputs_from_trace(json.loads(read(old).splitlines()[0])))
        self.assertEqual(service.rig_from_trace(first).flaps, 0.6)
        self.assertTrue(service.replay(new))
        self.assertEqual(service.replay(new), service.replay(old))


# Plan section 13.16.4's twelve effects besides the ping (which is in the twenty-one), in order.
WIDER_EFFECTS = ("tunnel", "proximity", "ground_rush", "autopilot", "shields", "master_mode",
                 "power", "air_edge", "liftoff", "boost_ready", "switch", "fuel")
# The eleven Inputs fields of section 13.16.6, and readings that give each a value (invented).
WIDER_FIELDS = ("esp", "g_safe", "warn_prox", "warn_shld", "power_powerplants", "power_shields",
                "power_sensors", "lights_on", "lamp", "boost_reserves", "fuel_hydrogen")
WIDER_READINGS = {"esp": True, "g_safe": False, "warn_prox": "MINOR_ON", "warn_shld": "NOMINAL",
                  "power_powerplants": True, "power_shield_generators": True,
                  "power_sensors": False, "lights_on": True, "light_amplification": False,
                  "boost_reserves_frac": 0.62, "fuel_hydrogen_frac": 0.91}
WIDER_VALUES = (True, False, "MINOR_ON", "NOMINAL", True, True, False, True, False, 0.62, 0.91)
# Section 13.16.6's words of the effect log.
WIDER_WHYS = ("tunnel entry", "tunnel", "tunnel exit", "proximity", "proximity major",
              "ground rush", "autopilot", "shields up", "shields down", "to nav", "to scm",
              "power on", "air edge", "liftoff", "boost ready", "ping", "lights", "night vision",
              "fuel quarter", "fuel tenth", "touchdown firm", "touchdown hard")


class WiderInService(Base):
    """Plan section 13.16.6 in the service (RW1's trace part and RW8's shapes, stage E7a): the
    thirty-three in status, the eleven fields and `tunnel`, `tunnel_g` and `rush` in the trace,
    the dropped cues and `sent` in the effect log; an old trace still reads and replays."""

    harness = NewTrace.harness

    def test_RW8_status_lists_the_thirty_three_the_twelve_after_the_twenty_one(self):
        h = self.harness()
        steps(h, 1.0)
        st = status(h)
        self.assertEqual(tuple(st["effects"]), settings.NAMES)
        self.assertEqual(tuple(st["effects"])[21:], WIDER_EFFECTS)
        self.assertEqual(tuple(st["effects"]).count("ping"), 1)
        for name in WIDER_EFFECTS:
            self.assertEqual(st["effects"][name],
                             {"on": True, "strength": 100, "playing": False, "last": None}, name)
        write_settings(h, {"schema": 1, "effects": {"tunnel": {"on": False, "strength": 30},
                                                    "fuel": {"strength": 55}}})
        steps(h, 2.1)
        st = status(h)
        self.assertEqual(st["settings"], "ok")
        self.assertEqual((st["effects"]["tunnel"]["on"], st["effects"]["tunnel"]["strength"]),
                         (False, 30))
        self.assertEqual((st["effects"]["fuel"]["on"], st["effects"]["fuel"]["strength"]),
                         (True, 55))
        h.svc.shutdown()

    def test_RW8_set_takes_the_twelve(self):
        for name in WIDER_EFFECTS:
            self.assertEqual(service._set_value(name + ".on", "false"), ([name, "on"], False))
            self.assertEqual(service._set_value(name + ".strength", "40"),
                             ([name, "strength"], 40))
        for key in ("tunnels.on", "ground rush.on", "boost_ready.size"):
            self.assertIsNone(service._set_value(key, "true"), key)

    def test_RW1_the_eleven_fields_in_the_trace_line(self):
        inputs = model.Model().read(fx.snapshot(**WIDER_READINGS), 1.0)
        flags = service.make_flags(knob=17, front=True)
        line = json.loads(service.trace_line(inputs, "active", "", flags))
        self.assertEqual(tuple(line["inputs"][f] for f in WIDER_FIELDS), WIDER_VALUES)
        self.assertEqual(set(line["inputs"]), set(model.FIELDS))
        back = service.inputs_from_trace(line)
        self.assertEqual(tuple(getattr(back, f) for f in WIDER_FIELDS), WIDER_VALUES)
        self.assertEqual(back, inputs)

    def test_RW8_tunnel_tunnel_g_and_rush_as_written(self):
        from types import SimpleNamespace as NS
        inputs = model.Model().read(fx.snapshot(), 1.0)
        flags = service.make_flags(knob=17, front=True)
        cases = ((None, (False, None, False)), (NS(), (False, None, False)),
                 (NS(tunnel=None, tunnel_g=0.0, rush_on=False), (False, 0.0, False)),
                 (NS(tunnel={"since": 880.25, "v0": 166.2, "moved": 0}, tunnel_g=16.43217,
                     rush_on=True), (True, 16.432, True)),
                 (NS(tunnel={}, tunnel_g=12, rush_on=1), (True, 12.0, False)),
                 (NS(tunnel=None, tunnel_g=float("nan"), rush_on="yes"), (False, None, False)),
                 (NS(tunnel=None, tunnel_g=True, rush_on=None), (False, None, False)),
                 (NS(tunnel=None, tunnel_g=float("inf")), (False, None, False)))
        for state, want in cases:
            line = json.loads(service.trace_line(inputs, "active", "", flags, None, state))
            self.assertEqual((line["tunnel"], line["tunnel_g"], line["rush"]), want, state)
            self.assertEqual(line["q"], 0.0)                # beside q and load, which still write
            self.assertIn("load", line)

    def test_RW8_a_live_trace_carries_the_three_keys_on_every_snapshot_line(self):
        h = self.harness(snap=fx.snapshot(**WIDER_READINGS))
        steps(h, 1.0)
        h.svc.shutdown()
        snaps = [x for x in trace_lines(h.tmp) if "inputs" in x]
        self.assertTrue(snaps)
        for line in snaps:
            self.assertEqual({"tunnel", "tunnel_g", "rush", "load", "q"} - set(line), set())
            self.assertIs(type(line["tunnel"]), bool)
            self.assertIs(type(line["rush"]), bool)
            self.assertEqual(tuple(line["inputs"][f] for f in WIDER_FIELDS), WIDER_VALUES)

    def test_RW1_an_old_trace_without_the_eleven_still_reads_and_replays(self):
        reader = model.Model()
        flags = service.make_flags(knob=17, front=True)
        from types import SimpleNamespace as NS
        state = NS(tunnel=None, tunnel_g=None, rush_on=False)
        new, old = (os.path.join(self.tmp, n + ".jsonl") for n in ("new", "old"))
        with open(new, "w", encoding="utf-8") as fn, open(old, "w", encoding="utf-8") as fo:
            for t, snap in fx.boost():
                text = service.trace_line(reader.read(snap, t), "active", "", flags, None, state)
                fn.write(text)
                obj = json.loads(text)
                for key in ("tunnel", "tunnel_g", "rush"):
                    del obj[key]
                for f in WIDER_FIELDS:
                    del obj["inputs"][f]
                fo.write(json.dumps(obj) + "\n")
        first_old = json.loads(read(old).splitlines()[0])
        self.assertFalse(set(WIDER_FIELDS) & set(first_old["inputs"]))
        inputs = service.inputs_from_trace(first_old)
        self.assertIsNotNone(inputs)
        self.assertEqual(tuple(getattr(inputs, f) for f in WIDER_FIELDS),
                         (None,) * len(WIDER_FIELDS))
        self.assertEqual(inputs, service.inputs_from_trace(json.loads(read(new).splitlines()[0])))
        self.assertTrue(service.replay(old))
        self.assertEqual(service.replay(new), service.replay(old))
        # A line with the eleven given values reads them back, and replays.
        with open(new, "w", encoding="utf-8") as fn:
            for t, snap in fx.boost():
                snap["readings"].update(WIDER_READINGS)
                fn.write(service.trace_line(reader.read(snap, t), "active", "", flags, None,
                                            state))
        first = service.inputs_from_trace(json.loads(read(new).splitlines()[0]))
        self.assertEqual(tuple(getattr(first, f) for f in WIDER_FIELDS), WIDER_VALUES)
        self.assertTrue(service.replay(new))

    def test_RW8_the_new_why_words_pass_and_no_other_parenthesis_does(self):
        for word in WIDER_WHYS:
            self.assertEqual(service._word(word), word)
            self.assertEqual(service._word(word + service.DROPPED), word + " (dropped)")
        for bad in ("x (y)", "(dropped)", "ping(dropped)", "ping (dropped) (dropped)",
                    "ping (Dropped)", "ping (dropped)x", "ping )", "a" * 65, "ping\n(dropped)"):
            self.assertEqual(service._word(bad), "", bad)
        self.assertEqual(service._word(" (dropped)"), " (dropped)")    # an empty word, dropped

    def test_RW8_a_dropped_cue_reaches_the_log_once_not_sent_and_a_played_one_sent(self):
        h = self.harness()
        steps(h, 0.5)
        h.svc.effects_state.dropped = [{"effect": "proximity", "why": "proximity major"},
                                       {"effect": "switch", "why": "lights"},
                                       {"effect": "wind", "why": "gust"},          # not a name
                                       "junk", {"why": "ping"},                     # no effect
                                       {"effect": "fuel", "why": 3},                # why not text
                                       {"effect": "power", "why": "power (on)"}]    # not a word
        played = (governor.Sent(0.0, "shields", 24, "periodic", "square", "x", 70.0, 80, 240,
                                None, False, "shields down"),)
        result = h.svc.result._replace(sent=played, playing=frozenset())
        h.svc._log_effects(result, h.clock())
        self.assertEqual(h.svc.effects_state.dropped, [])                # emptied once read
        h.svc._log_effects(result._replace(sent=()), h.clock())          # a tick with no choosing
        lines = [json.loads(x) for x in log_text(h.tmp, "effects").splitlines()]
        mine = [x for x in lines if x["effect"] in ("shields", "proximity", "switch", "fuel",
                                                    "power", "wind")]
        self.assertEqual([(x["effect"], x["why"], x["sent"]) for x in mine],
                         [("shields", "shields down", True),
                          ("proximity", "proximity major (dropped)", False),
                          ("switch", "lights (dropped)", False),
                          ("fuel", " (dropped)", False),
                          ("power", "", False)])
        for x in mine[1:]:
            self.assertEqual((x["event"], x["axis"], x["magnitude"], x["duration_ms"]),
                             ("start", None, None, None))
            self.assertEqual(set(x), set(mine[0]))
        self.assertEqual((mine[0]["event"], mine[0]["axis"], mine[0]["magnitude"]),
                         ("start", "x", 70.0))
        steps(h, 2.1)
        st = status(h)
        self.assertIsNotNone(st["effects"]["shields"]["last"])            # it played
        for name in ("proximity", "switch", "fuel", "power"):              # dropped: never played
            self.assertIsNone(st["effects"][name]["last"], name)
        h.svc.shutdown()

    def test_RW8_no_dropped_list_logs_nothing_more(self):
        h = self.harness()
        steps(h, 0.5)
        before = log_text(h.tmp, "effects") if os.path.isdir(os.path.join(h.tmp, "log")) else ""
        for value in (None, (), ({"effect": "proximity", "why": "proximity"},), "proximity", {}):
            h.svc.effects_state.dropped = value
            h.svc._log_effects(h.svc.result._replace(sent=()), h.clock())
        after = log_text(h.tmp, "effects") if os.path.isdir(os.path.join(h.tmp, "log")) else ""
        self.assertEqual(after, before)
        h.svc.shutdown()


class Console(Base):
    def test_R41_a_live_service_points_the_console_away_before_moza_is_imported(self):
        order = []
        fake_moza = type("M", (), {"MozaBase": staticmethod(
            lambda: (order.append("base"), base.FakeBase(tl.Clock()))[1])})
        with mock.patch.object(service, "console_to_null", lambda: order.append("console")), \
                mock.patch.object(service, "_import_moza",
                                  lambda: (order.append("moza"), fake_moza)[1]):
            service.make_service(self.tmp, dry=False, game=sources.Game(plist=lambda: []))
            self.assertEqual(order, ["console", "moza", "base"])
            del order[:]
            service.make_service(self.tmp, dry=True, game=sources.Game(plist=lambda: []))
            self.assertEqual(order, [])


# ------------------------------------------------------------- why there is no stream (plan T981 A5)

CANARY = "canary-walnut-harbor"


def strip_why(st):
    """A status with `written` and `sources.stream_why` blanked, to compare the rest."""
    return dict(st, written=None, sources=dict(st["sources"], stream_why=None))


class StreamWhy(Base):
    """status.json's `sources.stream_why`: the stream reader's `refused` or `off in game` while the
    service waits for the stream, and nothing else changed by it."""

    def waiting(self, answer=None, trace=False):
        """A harness with no snapshot (waiting / stream) whose reader's status() is `answer` (a dict,
        or a callable giving one); None: a reader with no status() at all, as before the stage."""
        h = harness(tempfile.mkdtemp(dir=self.tmp), trace=trace)
        h.reader.snap, h.reader.age = None, None
        if answer is not None:
            h.reader.status = answer if callable(answer) else (lambda: answer)
        self.addCleanup(h.svc.shutdown)
        return h

    def test_each_word_and_the_state_why_effects_and_sends_the_same_as_without_it(self):
        plain = self.waiting()
        steps(plain, 2.0)
        base_st = status(plain)
        self.assertEqual((base_st["state"], base_st["why"]), ("waiting", "stream"))
        self.assertIsNone(base_st["sources"]["stream_why"])
        for word in ("refused", "off in game"):
            with self.subTest(word=word):
                h = self.waiting({"state": word, "reason": "fixed words"})
                steps(h, 2.0)
                st = status(h)
                self.assertEqual(st["sources"]["stream_why"], word)
                self.assertEqual((st["state"], st["why"]), ("waiting", "stream"))
                self.assertEqual(strip_why(st), strip_why(base_st))
                self.assertEqual(h.seen, plain.seen)                       # the governor's flags
                self.assertEqual(h.fake.calls, plain.fake.calls)           # what the base was sent
                self.assertIn("stream why=%s" % word.replace(" ", "_"), log_text(h.tmp))
                self.assertSilent(h)
        for other in ({"state": "waiting"}, {"state": "streaming"}, {"state": "idle"}, {},
                      {"state": "no-schema", "reason": "the cached layout is not known to be this program file's"},
                      lambda: 1 / 0, lambda: ["refused"]):
            with self.subTest(other=other):
                h = self.waiting(other)
                steps(h, 2.0)
                st = status(h)
                self.assertIsNone(st["sources"]["stream_why"])
                self.assertEqual(strip_why(st), strip_why(base_st))
                self.assertNotIn("stream why=", log_text(h.tmp))

    def test_asked_at_most_once_a_second_and_only_while_waiting_for_the_stream(self):
        asked = []
        h = self.waiting(lambda: (asked.append(h.clock()), {"state": "refused"})[1])
        steps(h, 5.0)
        self.assertGreaterEqual(len(asked), 4)
        self.assertLessEqual(len(asked), 6)
        for a, b in zip(asked, asked[1:]):
            self.assertGreaterEqual(b - a, service.WHY_S - 1e-9)
        self.assertEqual(status(h)["sources"]["stream_why"], "refused")
        h.reader.snap, h.reader.age = fx.snapshot(boost_engaged=True), 0.02      # the stream is back
        steps(h, 1.0)
        n = len(asked)
        steps(h, 3.0)
        st = status(h)
        self.assertNotEqual((st["state"], st["why"]), ("waiting", "stream"))
        self.assertIsNone(st["sources"]["stream_why"])
        self.assertEqual(len(asked), n)                       # not asked while not waiting for it
        self.assertIn("stream why=-", log_text(h.tmp))
        h.reader.snap, h.reader.age = None, None
        steps(h, 1.0)
        self.assertEqual(status(h)["sources"]["stream_why"], "refused")
        h.table[0] = []                                        # the game gone: idle, no word
        steps(h, 3.0)
        st = status(h)
        self.assertEqual(st["state"], "idle")
        self.assertIsNone(st["sources"]["stream_why"])

    def test_status_command_prints_the_word_beside_the_stream_lines(self):
        import argparse
        import contextlib
        import io
        h = self.waiting({"state": "off in game"})
        steps(h, 1.0)
        fh = service.take_lock(os.path.join(h.tmp, service.LOCK))
        self.addCleanup(service.release_lock, fh)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = service.cmd_status(argparse.Namespace(data=h.tmp))
        self.assertEqual(code, service.EXIT_OK)
        lines = out.getvalue().splitlines()
        i = next(n for n, line in enumerate(lines) if '"stream_age_ms"' in line)
        self.assertEqual(lines[i + 1].strip(), '"stream_why": "off in game",')

    def test_R3_the_passphrase_reaches_no_file(self):
        """A stand-in reader whose game side holds the canary, through waiting (refused, then off in
        game), a stretch of snapshots with the trace on and the game's end: the canary is in no file
        under the data folder, before the service ends or after."""
        from scdash import telemetry_auth
        side = telemetry_auth.GameSide([("profile", telemetry_auth.Secret(CANARY))], True, 3100, False,
                                       False, False, "read", {"profile": (1, 2), "user.cfg": None, "file": None})
        word = ["refused"]

        def auth():
            return side

        h = self.waiting(trace=True)

        def reader_status():                  # as the real reader: it asks auth() and keeps words only
            got = auth()
            return {"state": word[0], "reason": "the game refused the passphrase from profile",
                    "auth": "sent", "auth_source": got.candidates[0][0], "refused": 1,
                    "game_side": {"enabled": got.enabled, "port": got.port, "external": got.external,
                                  "triggers": got.triggers, "debug": got.debug, "profile": got.profile}}
        h.reader.status = reader_status
        h.reader.auth = auth
        h.svc._make_stream = lambda port, running: sources.Stream(h.tmp, port, running, reader=h.reader,
                                                                  auth=auth)
        seen = []

        def look():
            for folder, _dirs, files in os.walk(h.tmp):
                for name in files:
                    with open(os.path.join(folder, name), "rb") as f:
                        data = f.read()
                    seen.append(name)
                    self.assertNotIn(CANARY.encode("ascii"), data, name)
                    self.assertNotIn(CANARY.encode("utf-16-le"), data, name)
        steps(h, 3.0)
        self.assertEqual(status(h)["sources"]["stream_why"], "refused")
        look()
        word[0] = "off in game"
        steps(h, 2.0)
        self.assertEqual(status(h)["sources"]["stream_why"], "off in game")
        look()
        h.reader.snap, h.reader.age = fx.snapshot(boost_engaged=True), 0.02
        steps(h, 3.0)
        look()
        h.table[0] = []
        steps(h, 3.0)
        h.svc.shutdown()
        look()
        self.assertIn("status.json", seen)
        self.assertTrue(any(n.startswith("scffb-") for n in seen))
        self.assertTrue(any(n.startswith("trace-") for n in seen))


# ---------------------------------------------- which reader: stream_source (plan T1009 stage S4b)

MAIN_SOURCES = ["game", "stream", "stream_age_ms", "stream_why", "rig", "ab6", "cockpit", "sdk_file",
                "base", "base_mode"]                 # status.json's `sources` on main, in its order
SUMMARY = "stream compare: paired=3 same=3 differ=0 missed=0 bridge_frames=9 bridge_gap=0 no_bridge=0 first_s=0.5"


class FakeStream:
    """Stands in for sources.Stream's class: records how the service made it."""
    made = []
    plays = True                                 # False: no snapshot at all (None, None)
    word = None                                  # what why() gives

    def __init__(self, *args, **kw):
        self.args, self.kw = args, kw
        self.source = kw.get("source", "own")
        self.snap, self.age = (fx.snapshot(boost_engaged=True), 0.02) if FakeStream.plays else (None, None)
        self.word = FakeStream.word
        self.closed, self.ports = 0, []
        FakeStream.made.append(self)

    def latest(self):
        return (self.snap, self.age) if self.snap is not None else (None, self.age)

    def set_port(self, port):
        self.ports.append(port)

    def why(self):
        return self.word

    def compare(self):
        return {"paired": 3, "same": 3, "differ": 0, "missed": 0, "no_bridge": 0, "diff_paths": [],
                "errors": 0} if self.source == "both" else None

    def summary(self):
        return SUMMARY if self.source == "both" else None

    def close(self):
        self.closed += 1


class StreamSource(Base):
    """The service hands the settings' `stream_source` to sources.Stream, makes the stream again
    when it changes, says it in status.json outside `own`, and logs `both`'s summary line."""

    def make(self, settings_obj=None, word=None, snap=True):
        FakeStream.made.clear()
        FakeStream.plays, FakeStream.word = snap, word
        patch = mock.patch.object(sources, "Stream", FakeStream)
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.mkdtemp(dir=self.tmp)
        if settings_obj is not None:
            with open(os.path.join(tmp, "settings.json"), "w", encoding="utf-8") as fh:
                json.dump(settings_obj, fh)
        clock = tl.Clock(1000.0)
        table = [list(GAME_TABLE)]
        backend = Backend({"mtq": bit(17)})
        fake = base.FakeBase(clock, info=service.DRY_INFO)
        svc = service.Service(
            tmp, dry=True, clock=clock, wall=lambda: 1.8e9 + clock(), sleep=lambda s: None,
            cpu=lambda: 0.0, game=sources.Game(plist=lambda: table[0]),
            make_rig=lambda: sources.Rig(lambda: backend, clock=clock), make_base=lambda: fake)
        svc.start()
        h = H(svc, clock, table, backend, None, fake, tmp, [])
        self.addCleanup(svc.shutdown)
        return h

    def test_own_is_handed_on_and_status_is_mains(self):
        for obj in (None, {}, {"stream_source": "own"}, {"stream_source": "SDK"}):
            with self.subTest(settings=obj):
                h = self.make(obj)
                steps(h, 3.0)
                self.assertEqual([s.source for s in FakeStream.made], ["own"])
                made = FakeStream.made[0]                  # called as on main, `source` added
                self.assertEqual(made.args, (h.svc.data, None, h.svc.game.is_running))
                self.assertEqual(made.kw, {"source": "own"})
                st = status(h)
                self.assertEqual(list(st["sources"]), MAIN_SOURCES)          # no key of S4b's
                self.assertNotIn("stream source=", log_text(h.tmp))
                self.assertNotIn("stream compare:", log_text(h.tmp))

    def test_both_status_keys_and_the_summary_at_the_games_exit(self):
        h = self.make({"stream_source": "both"})
        steps(h, 3.0)
        self.assertEqual([s.source for s in FakeStream.made], ["both"])
        st = status(h)
        self.assertEqual(list(st["sources"]), MAIN_SOURCES + ["stream_source", "stream_compare"])
        self.assertEqual(st["sources"]["stream_source"], "both")
        self.assertEqual(st["sources"]["stream_compare"], FakeStream.made[0].compare())
        self.assertEqual(st["state"], "active")                  # the old reader feeds it as in own
        self.assertIn("stream source=both", log_text(h.tmp))
        self.assertNotIn(SUMMARY, log_text(h.tmp))
        h.table[0] = []                                          # the game exits
        steps(h, 3.0)
        self.assertEqual(log_text(h.tmp).count(SUMMARY), 1)
        self.assertEqual(FakeStream.made[0].closed, 1)
        self.assertIsNone(status(h)["sources"]["stream_compare"])  # no stream open
        h.svc.shutdown()
        self.assertEqual(log_text(h.tmp).count(SUMMARY), 1)      # nothing open at the stop

    def test_both_summary_at_the_services_stop(self):
        h = self.make({"stream_source": "both"})
        steps(h, 1.0)
        h.svc.shutdown()
        text = log_text(h.tmp)
        self.assertEqual(text.count(SUMMARY), 1)
        self.assertLess(text.index(SUMMARY), text.index("end cpu="))

    def test_sdk_no_bridge_waits_on_the_stream_and_plays_nothing(self):
        h = self.make({"stream_source": "sdk"}, word="no bridge", snap=False)
        steps(h, 3.0)
        self.assertEqual([s.source for s in FakeStream.made], ["sdk"])
        st = status(h)
        self.assertEqual((st["state"], st["why"]), ("waiting", "stream"))
        self.assertEqual(st["sources"]["stream_why"], "no bridge")
        self.assertEqual(st["sources"]["stream_source"], "sdk")
        self.assertNotIn("stream_compare", st["sources"])
        self.assertIn("stream why=no_bridge", log_text(h.tmp))
        self.assertSilent(h)
        self.assertNotIn("stream compare:", log_text(h.tmp))

    def test_a_changed_stream_source_remakes_the_stream_once(self):
        h = self.make()
        steps(h, 3.0)
        first = FakeStream.made[0]
        write_settings(h, {"stream_source": "both"})
        steps(h, 3.0)
        self.assertEqual([s.source for s in FakeStream.made], ["own", "both"])
        self.assertEqual((first.closed, FakeStream.made[1].closed), (1, 0))
        self.assertEqual(status(h)["state"], "active")
        steps(h, 10.0)
        self.assertEqual(len(FakeStream.made), 2)                # once, not at every read
        write_settings(h, {"stream_source": "both", "master": 50})   # another key: no remake
        steps(h, 3.0)
        self.assertEqual(len(FakeStream.made), 2)
        write_settings(h, {"stream_source": "sdk"})
        steps(h, 3.0)
        self.assertEqual([s.source for s in FakeStream.made], ["own", "both", "sdk"])
        text = log_text(h.tmp)
        self.assertEqual(text.count(SUMMARY), 1)                 # the closed `both` stream's line
        self.assertEqual((text.count("stream source=both"), text.count("stream source=sdk")), (1, 1))
        self.assertLess(text.index("stream source=sdk"), text.index(SUMMARY))   # logged, then closed

    def test_a_changed_stream_source_with_the_game_closed_makes_nothing_until_it_runs(self):
        h = self.make()
        steps(h, 1.0)
        h.table[0] = []                                          # the game exits: no stream
        steps(h, 3.0)
        write_settings(h, {"stream_source": "sdk"})
        steps(h, 3.0)
        self.assertEqual([s.source for s in FakeStream.made], ["own"])
        h.table[0] = list(GAME_TABLE)
        steps(h, limits.IDLE_S + 3.0)                            # the idle look finds it
        self.assertEqual([s.source for s in FakeStream.made], ["own", "sdk"])


if __name__ == "__main__":
    unittest.main()
