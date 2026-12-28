"""moza.py's loader and reads (plan T693 R1, R14, R15, R16, R19) and probe.py, against a stand-in
DLL object and stand-in sources. No test loads the real DLL, reaches a device or lists processes."""
import os

os.environ["SCFFB_TEST"] = "1"
os.environ["SCDASH_TEST_NO_GAME"] = "1"

import ctypes  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
import unittest.mock  # noqa: E402
from pathlib import Path  # noqa: E402

import scffb_testlib as tl  # noqa: E402  (the fence and sys.path)
from scffb import base, moza, probe, sdkfile  # noqa: E402

WINDOWS = os.name == "nt"
READS = {"Moza_Initialize", "Moza_Shutdown", "Moza_GetSdkVersionString", "Moza_DeviceGetList",
         "Moza_DeviceOpen", "Moza_DeviceClose", "Moza_DeviceParameterGetIdByName",
         "Moza_DeviceParameterGetList", "Moza_DeviceParameterFetchSync", "Moza_ValueDestroy"}
VALUES = {86: 100, 87: 75, 88: 0, 89: 0, 312: 1, 400: 0, 401: 2}
NAMES = {86: "Main_Steer_AllStrengthCoefficient", 87: "Main_Steer_SpringCoefficient",
         88: "Main_Steer_DampCoefficient", 89: "Main_Steer_InertiaCoefficient",
         312: "Main_CtrlFfbEnable", 400: "Main_BaseWorkMode", 401: "Main_CtrlModeSet",
         95: "Main_Torque"}


def obj(arg):
    """The object behind a ctypes byref() argument."""
    return getattr(arg, "_obj", arg)


class Fn:
    """A stand-in DLL function: takes argtypes and restype like ctypes', calls a handler."""

    def __init__(self, lib, name):
        self.lib, self.name, self.argtypes, self.restype = lib, name, None, None

    def __call__(self, *args):
        self.lib.calls.append(self.name)
        return getattr(self.lib, "h_" + self.name)(*args)


class FakeLib:
    """A stand-in for MOZA_SDK.dll that answers the reads with an AB6 and an MTQ."""

    def __init__(self, init_code=0, devices=None):
        self.calls, self.looked_up = [], []
        self.init_code = init_code
        self.devices = devices if devices is not None else [
            (1, b"AB6", 0x346E, 0x1002, 2, 1), (2, b"MTQ", 0x346E, 0x1101, 2, 1 << 5)]

    def __getattr__(self, name):
        if name.startswith("Moza_"):
            self.looked_up.append(name)
            fn = Fn(self, name)
            object.__setattr__(self, name, fn)
            return fn
        raise AttributeError(name)

    def h_Moza_Initialize(self):
        return self.init_code

    def h_Moza_Shutdown(self):
        return None

    def h_Moza_GetSdkVersionString(self):
        return b"1.0.0.6"

    def h_Moza_DeviceGetList(self, infos, count):
        count = obj(count)
        for i, (did, name, vid, pid, cat, typ) in enumerate(self.devices):
            infos[i].id, infos[i].name, infos[i].vendorId, infos[i].productId = did, name, vid, pid
            infos[i].category, infos[i].type, infos[i].state = cat, typ, 1
            infos[i].portName = b"\\\\?\\usb#a-path-nobody-reads"
        count.value = len(self.devices)
        return 0

    def h_Moza_DeviceOpen(self, device_id, handle):
        obj(handle).value = 0x1234
        return 0

    def h_Moza_DeviceClose(self, handle):
        return 0

    def h_Moza_DeviceParameterGetIdByName(self, handle, name, pid):
        for k, v in NAMES.items():
            if v.encode() == name:
                obj(pid).value = k
                return 0
        return 12

    def h_Moza_DeviceParameterGetList(self, handle, infos, count):
        count = obj(count)
        if infos is None:
            count.value = len(NAMES)
            return 0
        for i, (k, v) in enumerate(sorted(NAMES.items())):
            infos[i].id, infos[i].name, infos[i].readable, infos[i].writable = k, v.encode(), 1, 1
        count.value = len(NAMES)
        return 0

    def h_Moza_DeviceParameterFetchSync(self, handle, pid, timeout, value):
        value = obj(value)
        value.type = moza.VT_INT
        value.data.intValue = VALUES[pid.value]
        return 0

    def h_Moza_ValueDestroy(self, value):
        return None


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scffb-moza-"))
        self.dll = self.tmp / "MOZA_SDK.dll"
        self.dll.write_bytes(b"stand-in dll bytes")
        self.manifest = {"schema": 1, "sdk": "1.0.0.6", "source": "https://example.invalid/x",
                         "files": [{"name": "MOZA_SDK.dll", "size": self.dll.stat().st_size,
                                    "sha256": hashlib.sha256(self.dll.read_bytes()).hexdigest()}]}
        self.loads = []
        self.lib = FakeLib()

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def loader(self, path, flags):
        self.loads.append((path, flags))
        return self.lib


class Load(Temp):
    def test_R15_absolute_path_and_limited_search(self):
        lib = moza.load(self.manifest, self.tmp, self.loader)
        self.assertIs(lib, self.lib)
        self.assertEqual(self.loads, [(str(self.dll), 0x100 | 0x800)])
        self.assertTrue(Path(self.loads[0][0]).is_absolute())

    def test_R15_relative_path_refused_before_the_loader(self):
        with self.assertRaises(sdkfile.Refused):
            moza.load_path("ffb/sdk/MOZA_SDK.dll", self.loader)
        with self.assertRaises(sdkfile.Refused):
            moza.load(self.manifest, "ffb/sdk", self.loader)
        self.assertEqual(self.loads, [])

    def test_R14_one_byte_changed_loads_nothing(self):
        self.dll.write_bytes(b"stand-in dll byteS")
        with self.assertRaises(sdkfile.Mismatch):
            moza.load(self.manifest, self.tmp, self.loader)
        self.assertEqual(self.loads, [])

    @unittest.skipUnless(WINDOWS, "share modes are Windows'")
    def test_R14_the_file_is_held_during_the_load(self):
        def loader(path, flags):
            with self.assertRaises(PermissionError):
                open(path, "r+b").close()
            return self.lib
        moza.load(self.manifest, self.tmp, loader)
        open(str(self.dll), "r+b").close()                # released after the load

    def test_R19_the_real_loader_is_fenced(self):
        with self.assertRaises(sdkfile.Fenced):
            moza.load(self.manifest, self.tmp)
        with self.assertRaises(sdkfile.Fenced):
            moza.load_path(str(self.dll))


class ReadsOnly(Temp):
    def test_R1_functions_are_reads_and_effect_commands(self):
        # Stage M1 held reads only; stage M2 adds the command senders, for MOZA's effect commands
        # alone (test_moza_effects.py tests what is sent).
        self.assertEqual(set(moza.FUNCTIONS), READS | {"Moza_ValueCreate", "Moza_DeviceCommandSend",
                                                       "Moza_DeviceCommandSendSync"})
        self.assertEqual(set(moza.COMMANDS), {603, 604, 606, 607, 609, 610})
        for name in moza.FUNCTIONS:
            self.assertNotRegex(name, r"SetValue|Hid|Callback")

    def test_R1_sdk_looks_up_only_the_listed_functions(self):
        moza.Sdk(self.lib)
        self.assertEqual(sorted(self.lib.looked_up), sorted(moza.FUNCTIONS))

    def test_R1_no_write_function_named_in_the_module(self):
        text = (tl.PACKAGE / "moza.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[\"']Moza_\w*SetValue\w*[\"']", text))
        self.assertIsNone(re.search(r"\bdef\s+(write|set_parameter|send)\w*", text))

    def test_struct_sizes_match_moza_h(self):
        self.assertEqual(ctypes.sizeof(moza.Value), 16)
        self.assertEqual(ctypes.sizeof(moza.DeviceInfo), 349)
        self.assertEqual(ctypes.sizeof(moza.ParameterInfo), 78)


class MozaBaseReads(Temp):
    def mb(self):
        self.slept = []
        b = moza.MozaBase(self.manifest, self.tmp, self.loader, sleep=self.slept.append)
        self.addCleanup(b.close)            # the machine's hold goes back (plan 13.18 L2)
        return b

    def test_open_waits_for_the_device_list_to_fill(self):
        devices = self.lib.devices
        self.lib.devices = []
        answer = self.lib.h_Moza_DeviceGetList

        def late(infos, count):
            if len(self.slept) >= 3:
                self.lib.devices = devices
            return answer(infos, count)
        self.lib.h_Moza_DeviceGetList = late
        info = self.mb().open()
        self.assertEqual(info["spring"], 75)
        self.assertEqual(len(self.slept), 3)

    def test_no_flight_base_after_the_wait(self):
        self.lib.devices = []
        mb = self.mb()
        with self.assertRaises(base.BaseUnavailable):
            mb.open()
        self.assertEqual(len(self.slept), round(moza.DEVICE_WAIT_S / moza.DEVICE_POLL_S))
        self.assertEqual(mb.devices_seen, [])

    def test_open_reads_and_close(self):
        mb = self.mb()
        info = mb.open()
        self.assertEqual(info, {"model": "AB6", "mode": "integrated", "mode_value": 2,
                                "work_mode": "force_feedback", "work_mode_value": 0,
                                "strength": 100, "spring": 75, "damper": 0, "inertia": 0,
                                "ffb_on": True})
        mb.close()
        mb.close()                                          # idempotent
        self.assertEqual(self.lib.calls[-2:], ["Moza_DeviceClose", "Moza_Shutdown"])
        self.assertEqual([c for c in self.lib.calls if c not in READS], [])

    def test_a_name_the_sdk_does_not_know_reads_as_none(self):
        saved = NAMES.pop(401)
        try:
            info = self.mb().open()
        finally:
            NAMES[401] = saved
        self.assertEqual((info["mode"], info["mode_value"]), (None, None))

    def test_service_missing_is_unavailable(self):
        self.lib = FakeLib(init_code=1)
        with self.assertRaises(base.BaseUnavailable):
            self.mb().open()

    def test_no_flight_base_is_unavailable_and_ends_the_sdk(self):
        self.lib = FakeLib(devices=[(2, b"MTQ", 0x346E, 0x1101, 2, 1 << 5)])
        with self.assertRaises(base.BaseUnavailable):
            self.mb().open()
        self.assertEqual(self.lib.calls[-1], "Moza_Shutdown")

    def test_effects_are_refused_while_the_units_are_not_confirmed(self):
        # Stage M2: built, and the service's base refuses every effect before any DLL call until
        # the bench's scale step has confirmed the units (R42; test_moza_effects.py has the rest).
        mb = self.mb()
        mb.open()
        before = list(self.lib.calls)
        with unittest.mock.patch.object(moza, "UNITS_CONFIRMED", None), \
                self.assertRaises(moza.UnitsUnconfirmed):
            mb.periodic(1, "sine", "x", 1, 50, 100)
        self.assertEqual(self.lib.calls, before)
        mb.close()

    def test_decode(self):
        v = moza.Value()
        for t, field, raw, want in ((moza.VT_INT, "intValue", -5, -5),
                                    (moza.VT_UINT, "uintValue", 7, 7),
                                    (moza.VT_DOUBLE, "doubleValue", 1.5, 1.5),
                                    (moza.VT_BOOL, "boolValue", 1, True)):
            v.type = t
            setattr(v.data, field, raw)
            self.assertEqual(moza.decode(v), want)
        text = ctypes.create_string_buffer(b"Integrated")
        v.type = moza.VT_STRING
        v.data.buf.data, v.data.buf.size = ctypes.cast(text, ctypes.c_void_p), 10
        self.assertEqual(moza.decode(v), "Integrated")
        v.type = moza.VT_NULL
        self.assertIsNone(moza.decode(v))


class Quiet(unittest.TestCase):
    def test_output_inside_quiet_does_not_reach_the_console(self):
        sink = tempfile.TemporaryFile()
        saved = os.dup(1)
        try:
            os.dup2(sink.fileno(), 1)
            with moza.quiet():
                os.write(1, b"LEAK")
            os.write(1, b"OK")
        finally:
            os.dup2(saved, 1)
            os.close(saved)
        sink.seek(0)
        self.assertEqual(sink.read(), b"OK")
        sink.close()

    def test_the_dlls_own_threads_are_quiet_for_the_whole_session(self):
        """The DLL writes from its own threads between calls (seen 2026-12-13): a stand-in thread
        started by Moza_Initialize writes between open() and close()."""
        import threading
        tmp = Path(tempfile.mkdtemp(prefix="scffb-quiet-"))
        try:
            dll = tmp / "MOZA_SDK.dll"
            dll.write_bytes(b"x")
            manifest = {"schema": 1, "files": [{"name": "MOZA_SDK.dll", "size": 1,
                                                "sha256": hashlib.sha256(b"x").hexdigest()}]}
            lib = FakeLib()
            go, done = threading.Event(), threading.Event()

            def writer():
                go.wait(5)
                os.write(1, b"LEAK")
                done.set()

            def initialize():
                threading.Thread(target=writer, daemon=True).start()
                return 0
            lib.h_Moza_Initialize = initialize
            mb = moza.MozaBase(manifest, tmp, lambda path, flags: lib, sleep=lambda s: None)
            sink = tempfile.TemporaryFile()
            saved = os.dup(1)
            try:
                os.dup2(sink.fileno(), 1)
                mb.open()
                go.set()
                self.assertTrue(done.wait(5))
                mb.close()
                os.write(1, b"OK")
            finally:
                os.dup2(saved, 1)
                os.close(saved)
            sink.seek(0)
            self.assertEqual(sink.read(), b"OK")
            sink.close()
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)


class Hid:
    """A stand-in HID backend: the MTQ found, NOT_YET once, then a mask."""

    def __init__(self, mask, found=True):
        riginput = probe._riginput()
        self.riginput, self.mask, self.found = riginput, mask, found
        self.answers = [riginput.NOT_YET, mask]
        self.released = self.closed = False

    def find(self, names):
        return {n: ("key" if self.found else None) for n in names}

    def buttons(self, key):
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def release(self, key):
        self.released = True

    def close(self):
        self.closed = True


class Probe(Temp):
    def test_game_running_stops_before_anything_is_loaded(self):
        hid = Hid(0)
        result = probe.probe(names=["starcitizen.exe", "moza cockpit.exe"], mozabase=object(),
                             hid=hid)
        self.assertTrue(result["game_running"])
        self.assertNotIn("sdk", result)
        self.assertFalse(hid.closed)

    def test_reads_base_and_knob(self):
        hid = Hid(1 << (19 - 1) | 1 << (3 - 1))
        mb = moza.MozaBase(self.manifest, self.tmp, self.loader, sleep=lambda s: None)
        out = self.tmp / "params.json"
        result = probe.probe(names=["moza cockpit.exe", "mozadeviceservice.exe", "explorer.exe"],
                             mozabase=mb, hid=hid, params_out=str(out))
        self.assertEqual(result["moza_processes"], ["moza cockpit.exe", "mozadeviceservice.exe"])
        self.assertEqual(result["sdk"]["info"]["spring"], 75)
        self.assertEqual([d["kind"] for d in result["sdk"]["devices"]],
                         ["aircraft: flight base", "aircraft: throttle panel"])
        self.assertNotIn("portName", json.dumps(result))
        self.assertNotIn("usb#", json.dumps(result))
        spring = [p for p in result["sdk"]["parameters_read"] if p["key"] == "spring"][0]
        self.assertEqual((spring["id"], spring["listed"]), (87, True))
        self.assertEqual(result["sdk"]["plan_f8_ids"]["87"], "Main_Steer_SpringCoefficient")
        self.assertEqual(result["knob"], {"found": True, "held_bits": True, "down": [19]})
        self.assertTrue(hid.released and hid.closed)
        self.assertIsNone(mb.handle)                      # closed after the read
        self.assertEqual(len(json.loads(out.read_text(encoding="utf-8"))), len(NAMES))

    def test_devices_reported_when_no_base_is_listed(self):
        self.lib = FakeLib(devices=[(2, b"MTQ", 0x346E, 0x1101, 2, 1 << 5)])
        mb = moza.MozaBase(self.manifest, self.tmp, self.loader, sleep=lambda s: None)
        result = probe.probe(names=[], mozabase=mb, hid=Hid(0))
        self.assertIn("no flight base", result["sdk"]["error"])
        self.assertEqual([d["name"] for d in result["sdk"]["devices"]], ["MTQ"])

    def test_knob_not_found(self):
        self.assertEqual(probe.read_knob(Hid(0, found=False)),
                         {"found": False, "held_bits": None, "down": None})

    @unittest.skipUnless(os.name == "nt", "the process list is Windows'")
    def test_a_program_with_an_umlaut_does_not_stop_the_probe(self):
        """tasklist answers in the console's code page: 0x81 is a u with an umlaut there and no character in
        cp1252 or UTF-8 (T1198: a traceback on 3.12, and on 3.15 for any such letter)."""
        printed = b'"M\x81ller.exe","4","Console","1","9 K"\r\n"StarCitizen.exe","8","Console","1","9 K"\r\n'

        def ran(args, **kw):
            real = subprocess.CompletedProcess(args, 0, printed, b"")
            if kw.get("text") or kw.get("encoding"):
                real.stdout = printed.decode(kw.get("encoding") or "cp1252", kw.get("errors") or "strict")
            return real

        with unittest.mock.patch.object(probe.subprocess, "run", ran):
            self.assertIn("starcitizen.exe", probe.process_names())

    def test_R19_probe_sources_are_fenced(self):
        with self.assertRaises(sdkfile.Fenced):
            probe.probe()
        with self.assertRaises(sdkfile.Fenced):
            probe.probe(names=[])

    def test_moza_is_not_imported_by_importing_probe(self):
        text = (tl.PACKAGE / "probe.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^from \. import [^\n]*\bmoza\b", text, re.M))
        self.assertIsNone(re.search(r"^import .*moza", text, re.M))


if __name__ == "__main__":
    unittest.main()
