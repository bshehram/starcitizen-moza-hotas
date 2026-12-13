"""The ONLY module that loads or calls MOZA_SDK.dll (plan T693 R16). Stage M1: the loader and the
reads. Stage M2: the effect commands of MOZA's guide (`COMMANDS`), each refused while the full scale
it needs is not set (`FULL_SCALE`, `PERIOD_RAW_PER_MS`; see "The effect commands" below).

- **The load** (R14, R15): `load()` holds every file the manifest lists through `sdkfile.held`
  (no write or delete sharing, hashed through that handle) and, while they are held, loads
  `MOZA_SDK.dll` by its absolute path with `sdkfile.LOAD_FLAGS` (the dependencies looked for in the
  DLL's own folder and System32 only). A relative path is refused before any loader is called.
  Under the tests' fence (`SCFFB_TEST`) the real loader raises `sdkfile.Fenced` (R19); a test hands
  in a stand-in loader.
- **The calls:** `FUNCTIONS` is every function this module looks up in the DLL: the reads (the
  SDK's start and end, the device list, opening and closing a device, the parameter list and a
  parameter's value) and, since stage M2, the two command senders and the list maker they need.
  There is no function here that writes a device parameter (R1), and `COMMANDS` holds only MOZA's
  effect commands.
- **The effect commands** (stage M2, plan section 5.3): every effect method calls
  `base.check_command` first (R2, R3), then converts our units to MOZA's raw fields; a command that
  is refused, or that needs a full scale not set, makes no DLL call at all. MOZA's documents state no
  full scale for `magnitude`, the coefficients and the saturations, and no unit for `period`
  [seen 2026-12-13, T700: the command guide, the API reference, the developer guide, the headers,
  the examples and the command repository inside the DLL]. So `FULL_SCALE` and `PERIOD_RAW_PER_MS`
  are None and every force send is refused (`ScaleUnset`) until an Architect fills each one from a
  cited source (plan section 5.3, "Units"); `ffb/BENCH.md` quotes each source.
- **The FFB session** starts at the first effect (or at `start_ffb()`): `MainCtrl_FfbControl(2)`
  then `(1)`, as MOZA's guide section 4 gives it. `open()` and `info()` stay reads only, and
  `close()` sends `stop_all` first only when a session was started.
- **Quiet:** the DLL logs to standard output from its own threads, between calls too [seen
  2026-12-13: the probe's second run printed its lines, from other thread ids, after the JSON]. So
  `MozaBase` points the process's standard output and error at the null device (`quiet()`) for the
  whole SDK session, from the load to `Moza_Shutdown`, and every call runs inside `quiet()` as
  well. A long-lived user of the SDK (the service) keeps its own output in its log files and its
  console at the null device. No log callback is registered: by MOZA's API reference the SDK then
  exposes no logs to the application.
- **MOZA's C API** (`moza.h` of SDK 1.0.0.6 [seen 2026-12-13]): the structures from `MOZA_VALUE`
  to `MOZA_COMMAND_INFO` are packed to 1 byte; `MOZA_ERRNO` is an int, 0 = no error.

What the AB6 says is read with `MozaBase.open()` / `info()` (the base protocol, plan section 5.3).
`BenchBase` adds a constant push and a damper for the bench alone (R4: only `bench.py` names it).
"""
import ctypes
import math
import os
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from . import base, limits, sdkfile

# Every DLL function this module may call: the reads, and the command senders for COMMANDS. No
# Moza_DeviceParameterSetValue* (R1).
FUNCTIONS = (
    "Moza_Initialize", "Moza_Shutdown", "Moza_GetSdkVersionString",
    "Moza_DeviceGetList", "Moza_DeviceOpen", "Moza_DeviceClose",
    "Moza_DeviceParameterGetIdByName", "Moza_DeviceParameterGetList",
    "Moza_DeviceParameterFetchSync", "Moza_ValueDestroy",
    "Moza_ValueCreate", "Moza_DeviceCommandSend", "Moza_DeviceCommandSendSync",
)

# The commands this module sends, by MOZA's command id: MOZA's effect commands and nothing else
# (FlightBase_Force_Feedback_Command_Guide.md section 2 [seen 2026-12-13]). 605 (ramp) and 608
# (envelope) are not used.
CMD_NEW, CMD_CONSTANT, CMD_PERIODIC, CMD_CONDITION, CMD_OPERATION, CMD_CONTROL = (
    603, 604, 606, 607, 609, 610)
COMMANDS = {CMD_NEW: "MainCtrl_FfbNewEffect", CMD_CONSTANT: "MainCtrl_FfbConstant",
            CMD_PERIODIC: "MainCtrl_FfbPeriodic", CMD_CONDITION: "MainCtrl_FfbCondition",
            CMD_OPERATION: "MainCtrl_FfbEffectOperation", CMD_CONTROL: "MainCtrl_FfbControl"}
# MainCtrl_FfbNewEffect's `type` (guide section 3): 1 Constant Force, 3 Square, 4 Sine, 8 Spring,
# 9 Damper.
EFFECT_TYPES = {"constant": 1, "square": 3, "sine": 4, "spring": 8, "damper": 9}
# MainCtrl_FfbEffectOperation's `operation` (guide 6.1) and MainCtrl_FfbControl's `control` (6.2).
OP_STOP, OP_START, OP_FREE = 0, 1, 2
CONTROL_START, CONTROL_RESET, CONTROL_STOP_ALL = 1, 2, 3
# `enableAxis`: the guide's 604 example sets field0 X, field1 Y, field2 DirectionEnable, with
# DirectionEnable 1 and both directions 0 for a Y-only force; a fixed struct is sent as its fields
# in order (c_api_example.c: "Fixed Struct/BitSet fields follow the documented flattened wire
# order"). 606 and 607 carry the same field as one uint8 (the generated header): X bit 0, Y bit 1,
# DirectionEnable bit 2, the same order [verify: inferred from 604's order; plan F9 says the same
# [ref: SC FFB]].
AXIS_BITS = {"x": 1, "y": 2}
DIRECTION_ENABLE = 4
COMMAND_TIMEOUT_MS = 100            # the guide's example: sendSync(..., 100)

# THE FULL SCALES: the raw value of each field that means 100 % of the base's force. MOZA's
# documents in SDK 1.0.0.6 state none of them [seen 2026-12-13, T700]: the guide gives `magnitude`
# as "int16 | Force magnitude" with an example of 600, the header gives the coefficients as int16
# and the saturations as uint16, and the command repository inside the DLL gives only each type's
# own range. None refuses every send that needs it (ScaleUnset), before any DLL call. Each is set
# only from a cited source, by an Architect (plan section 5.3, "Units"), and quoted in ffb/BENCH.md.
FULL_SCALE = {"magnitude": None, "coefficient": None, "saturation": None}
# MainCtrl_FfbPeriodic's `period` (uint32): raw units per millisecond. MOZA's documents give no unit
# (the guide names the field only); plan F9 says ms [ref: SC FFB]. None refuses every periodic send.
PERIOD_RAW_PER_MS = None
# The raw fields' own ranges (the generated header's types).
RAW_RANGE = {"magnitude": (-32768, 32767), "coefficient": (-32768, 32767),
             "saturation": (0, 65535), "period": (1, 0xFFFFFFFF), "duration": (1, 65535)}
# SDK errors that mean the base is gone or not open, not a failed command.
UNAVAILABLE_CODES = (1, 7, 8, 9)    # service not found, device not found, not open, invalid handle

# The parameters `open()` and `info()` read, by MOZA's names, looked up with the SDK's
# GetIdByName. The names are MOZA Cockpit 2.0.0.132's for the AB6 [seen 2026-12-13, Cockpit's
# app]; `Main_CtrlFfbEnable` is also in MOZA's command guide (id 312). SC FFB's ids for the others
# (86 to 89, plan F8) are [ref]: the probe prints the ids the SDK gives these names.
READ_PARAMETERS = (("mode", "Main_CtrlModeSet"), ("work_mode", "Main_BaseWorkMode"),
                   ("strength", "Main_Steer_AllStrengthCoefficient"),
                   ("spring", "Main_Steer_SpringCoefficient"),
                   ("damper", "Main_Steer_DampCoefficient"),
                   ("inertia", "Main_Steer_InertiaCoefficient"),
                   ("ffb_on", "Main_CtrlFfbEnable"))
# Main_CtrlModeSet is Cockpit's "force feedback mode" (`forceFeedbackMode`): 1 直接输入 DirectInput,
# 0 遥测力反馈 telemetry force feedback, 2 综合力反馈 integrated ("composite") force feedback
# [seen 2026-12-13, Cockpit 2.0.0.132's app]. SDK effects work in telemetry and integrated, not in
# DirectInput [ref: SC FFB, plan F8].
MODE_WORDS = {0: "telemetry", 1: "directinput", 2: "integrated"}
# Main_BaseWorkMode: Cockpit reads 0 as "force_feedback" and 1 as "force_induction"
# [seen 2026-12-13, Cockpit 2.0.0.132's app].
WORK_MODE_WORDS = {0: "force_feedback", 1: "force_induction"}

NO_ERROR = 0
ERROR_WORDS = {
    -1: "unknown", 1: "service not found", 2: "service version mismatch", 3: "invalid argument",
    4: "not initialized", 5: "already initialized", 6: "buffer too small", 7: "device not found",
    8: "device not open", 9: "invalid handle", 10: "busy", 11: "timeout", 12: "not supported",
    13: "parameter read error", 14: "parameter write error", 15: "index out of bounds",
    16: "pending",
}
CATEGORY_AS = 2                         # MOZA_DC_AS
TYPE_AS_FLIGHTBASE = 1 << 0             # MOZA_DT_AS_FLIGHTBASE
AS_TYPE_WORDS = {1 << 0: "flight base", 1 << 1: "throttle", 1 << 2: "rudder", 1 << 3: "motor",
                 1 << 4: "stick", 1 << 5: "throttle panel", 1 << 6: "accessory",
                 1 << 7: "force feedback throttle", 1 << 8: "control panel", 1 << 11: "display"}
CATEGORY_WORDS = {0: "unknown", 1: "racing", 2: "aircraft"}
STATE_WORDS = {0: "unknown", 1: "normal", 2: "disconnected"}
READ_TIMEOUT_MS = 500
# After Moza_Initialize the device list fills a moment later [seen 2026-12-13: empty at once]:
# `open()` asks again every DEVICE_POLL_S for at most DEVICE_WAIT_S.
DEVICE_WAIT_S = 5.0
DEVICE_POLL_S = 0.2
MAX_DEVICES = 64
MAX_PARAMETERS = 4096

# MOZA_VALUE_TYPE
VT_INVALID, VT_NULL, VT_INT, VT_UINT, VT_DOUBLE, VT_BOOL, VT_STRING, VT_BINARY, VT_LIST = range(9)


class _Buf(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("data", ctypes.c_void_p), ("size", ctypes.c_uint32)]


class _ValueData(ctypes.Union):
    _pack_ = 1
    _fields_ = [("intValue", ctypes.c_int64), ("uintValue", ctypes.c_uint64),
                ("doubleValue", ctypes.c_double), ("boolValue", ctypes.c_uint8), ("buf", _Buf)]


class Value(ctypes.Structure):
    """MOZA_VALUE: 16 bytes, packed."""
    _pack_ = 1
    _fields_ = [("type", ctypes.c_int), ("data", _ValueData)]


class DeviceInfo(ctypes.Structure):
    """MOZA_DEVICE_INFO: 349 bytes, packed. `portName` is read by nobody here (it is a USB path)."""
    _pack_ = 1
    _fields_ = [("id", ctypes.c_uint32), ("name", ctypes.c_char * 64),
                ("portName", ctypes.c_char * 256), ("vendorId", ctypes.c_uint16),
                ("productId", ctypes.c_uint16), ("category", ctypes.c_int), ("type", ctypes.c_int),
                ("state", ctypes.c_int), ("hidDeviceCount", ctypes.c_uint8),
                ("reserved", ctypes.c_void_p)]


class ParameterInfo(ctypes.Structure):
    """MOZA_PARAMETER_INFO: 78 bytes, packed."""
    _pack_ = 1
    _fields_ = [("id", ctypes.c_int32), ("name", ctypes.c_char * 64), ("readable", ctypes.c_uint8),
                ("writable", ctypes.c_uint8), ("reserved", ctypes.c_void_p)]


_P = ctypes.POINTER
_SIGNATURES = {
    "Moza_Initialize": ([], ctypes.c_int),
    "Moza_Shutdown": ([], None),
    "Moza_GetSdkVersionString": ([], ctypes.c_char_p),
    "Moza_DeviceGetList": ([_P(DeviceInfo), _P(ctypes.c_uint32)], ctypes.c_int),
    "Moza_DeviceOpen": ([ctypes.c_uint32, _P(ctypes.c_void_p)], ctypes.c_int),
    "Moza_DeviceClose": ([ctypes.c_void_p], ctypes.c_int),
    "Moza_DeviceParameterGetIdByName": ([ctypes.c_void_p, ctypes.c_char_p, _P(ctypes.c_int32)],
                                        ctypes.c_int),
    "Moza_DeviceParameterGetList": ([ctypes.c_void_p, _P(ParameterInfo), _P(ctypes.c_uint32)],
                                    ctypes.c_int),
    "Moza_DeviceParameterFetchSync": ([ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, _P(Value)],
                                      ctypes.c_int),
    "Moza_ValueDestroy": ([_P(Value)], None),
    "Moza_ValueCreate": ([ctypes.c_int, _P(Value), ctypes.c_uint32], ctypes.c_uint8),
    "Moza_DeviceCommandSend": ([ctypes.c_void_p, ctypes.c_int32, _P(Value)], ctypes.c_int),
    "Moza_DeviceCommandSendSync": ([ctypes.c_void_p, ctypes.c_int32, _P(Value), ctypes.c_int32,
                                    _P(Value)], ctypes.c_int),
}


class SdkCallError(base.BaseFault):
    """A DLL call returned an error; the text is MOZA's error in fixed words."""

    def __init__(self, function, code):
        self.function, self.code = function, code
        super().__init__("%s: %s" % (function, ERROR_WORDS.get(code, "error %d" % code)))


class ScaleUnset(base.Refused):
    """A send that needs a full scale MOZA's documents do not state (FULL_SCALE or
    PERIOD_RAW_PER_MS is None): refused before any DLL call. The text names the field."""


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def raw(field, percent):
    """Our percent of the base's force as MOZA's raw `field`, by FULL_SCALE; ScaleUnset while that
    full scale is None, Refused when the result is outside the field's own range."""
    scale = FULL_SCALE.get(field)
    if scale is None:
        raise ScaleUnset("full scale not set: %s" % field)
    value = int(round(percent / 100.0 * scale))
    low, high = RAW_RANGE[field]
    if not low <= value <= high:
        raise base.Refused(field)
    return value


def raw_period(period_ms):
    """A period in ms as MOZA's raw `period`, by PERIOD_RAW_PER_MS; ScaleUnset while it is None."""
    if PERIOD_RAW_PER_MS is None:
        raise ScaleUnset("full scale not set: period")
    value = int(round(period_ms * PERIOD_RAW_PER_MS))
    low, high = RAW_RANGE["period"]
    if not low <= value <= high:
        raise base.Refused("period")
    return value


# -- quiet ---------------------------------------------------------------------------------------

@contextmanager
def quiet():
    """Standard output and error at the null device for the length of the block, for the process's
    file descriptors and, on Windows, its standard handles; put back afterwards."""
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except (AttributeError, OSError, ValueError):
        pass
    try:
        saved = [os.dup(1), os.dup(2)]
    except OSError:
        yield
        return
    nul = os.open(os.devnull, os.O_WRONLY)
    handles = None
    try:
        os.dup2(nul, 1)
        os.dup2(nul, 2)
        if os.name == "nt":
            import msvcrt
            k32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
            k32.GetStdHandle.restype = ctypes.c_void_p
            k32.GetStdHandle.argtypes = [ctypes.c_uint32]
            k32.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
            out, err = ctypes.c_uint32(-11).value, ctypes.c_uint32(-12).value
            handles = (k32, out, err, k32.GetStdHandle(out), k32.GetStdHandle(err))
            h = msvcrt.get_osfhandle(nul)
            k32.SetStdHandle(out, h)
            k32.SetStdHandle(err, h)
        yield
    finally:
        _flush_c_streams()                            # the DLL's buffered lines go to the null device
        if handles is not None:
            k32, out, err, old_out, old_err = handles
            k32.SetStdHandle(out, old_out)
            k32.SetStdHandle(err, old_err)
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        for fd in saved + [nul]:
            os.close(fd)


def _flush_c_streams():
    """fflush(NULL) in the C runtime the DLL writes through (the UCRT it imports, shared with
    Python 3.5+ on Windows). The DLL logs through C stdio, which buffers fully when the output is a
    file or a pipe: without this its lines were written at the process's exit, after `quiet()` had
    put the console back [seen 2026-12-13, the probe's second run]."""
    if os.name != "nt":
        return
    try:
        ctypes.CDLL("ucrtbase.dll").fflush(None)
    except (OSError, AttributeError):
        pass


# -- the load ------------------------------------------------------------------------------------

def _ctypes_loader(path, flags):
    return ctypes.WinDLL(path, winmode=flags)


def load_path(path, loader=None):
    """Load the DLL at `path`, which must be absolute, with sdkfile.LOAD_FLAGS. Refused for a
    relative path and Fenced for the real loader under the tests' fence, both before any load."""
    text = os.fspath(path)
    if not Path(text).is_absolute():
        raise sdkfile.Refused("relative path")
    if loader is None:
        if sdkfile.fenced():
            raise sdkfile.Fenced("no SDK load under the tests' fence")
        loader = _ctypes_loader
    with quiet():
        return loader(text, sdkfile.LOAD_FLAGS)


def load(manifest=None, sdk_dir=None, loader=None):
    """The SDK's DLL, loaded while every listed file is held and has matched the manifest (R14);
    raises sdkfile.Missing, Mismatch, Refused or Fenced, loading nothing, otherwise."""
    with sdkfile.held(manifest, sdk_dir) as paths:
        return load_path(paths[0], loader)


# -- the calls -----------------------------------------------------------------------------------

class Sdk:
    """The DLL's functions in FUNCTIONS, signed, each called inside `quiet()`."""

    def __init__(self, lib):
        self._fn = {}
        for name in FUNCTIONS:
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = _SIGNATURES[name]
            self._fn[name] = fn
        self.started = False

    def _call(self, name, *args):
        with quiet():
            return self._fn[name](*args)

    def _check(self, name, *args):
        code = self._call(name, *args)
        if code != NO_ERROR:
            raise SdkCallError(name, code)

    def version(self):
        raw = self._call("Moza_GetSdkVersionString")
        return raw.decode("utf-8", "replace") if raw else None

    def start(self):
        self._check("Moza_Initialize")
        self.started = True

    def end(self):
        if self.started:
            self._call("Moza_Shutdown")
            self.started = False

    def devices(self):
        """Every device the SDK lists: {id, name, vendor_id, product_id, category, type, state,
        hid_devices}. The USB path is not read."""
        count = ctypes.c_uint32(MAX_DEVICES)
        infos = (DeviceInfo * MAX_DEVICES)()
        self._check("Moza_DeviceGetList", infos, ctypes.byref(count))
        out = []
        for info in infos[:min(count.value, MAX_DEVICES)]:
            out.append({"id": info.id, "name": info.name.decode("utf-8", "replace"),
                        "vendor_id": info.vendorId, "product_id": info.productId,
                        "category": info.category, "type": info.type, "state": info.state,
                        "hid_devices": info.hidDeviceCount})
        return out

    def open(self, device_id):
        handle = ctypes.c_void_p()
        self._check("Moza_DeviceOpen", ctypes.c_uint32(device_id), ctypes.byref(handle))
        if not handle.value:
            raise SdkCallError("Moza_DeviceOpen", -1)
        return handle.value

    def close(self, handle):
        self._check("Moza_DeviceClose", ctypes.c_void_p(handle))

    def parameter_id(self, handle, name):
        pid = ctypes.c_int32()
        self._check("Moza_DeviceParameterGetIdByName", ctypes.c_void_p(handle),
                    name.encode("utf-8"), ctypes.byref(pid))
        return pid.value

    def parameters(self, handle):
        """The device's parameter list as the SDK holds it: [(id, name, readable, writable)]."""
        count = ctypes.c_uint32(0)
        code = self._call("Moza_DeviceParameterGetList", ctypes.c_void_p(handle), None,
                          ctypes.byref(count))
        if code not in (NO_ERROR, 6):
            raise SdkCallError("Moza_DeviceParameterGetList", code)
        n = min(count.value, MAX_PARAMETERS)
        infos = (ParameterInfo * max(n, 1))()
        count = ctypes.c_uint32(n)
        self._check("Moza_DeviceParameterGetList", ctypes.c_void_p(handle), infos,
                    ctypes.byref(count))
        return [(i.id, i.name.decode("utf-8", "replace"), bool(i.readable), bool(i.writable))
                for i in infos[:min(count.value, n)]]

    def command(self, handle, command_id, values, wait=False):
        """One of COMMANDS with its fields in MOZA's order, as a list of integers (the C API's
        argument list, guide section 7); with `wait`, sent synchronously and its reply returned.
        Any other command id raises base.Refused before any DLL call."""
        if command_id not in COMMANDS:
            raise base.Refused("command")
        args = Value()
        if not self._call("Moza_ValueCreate", VT_LIST, ctypes.byref(args), len(values)):
            raise SdkCallError("Moza_ValueCreate", -1)
        try:
            items = ctypes.cast(args.data.buf.data, _P(Value))
            for i, v in enumerate(values):
                items[i].type = VT_INT
                items[i].data.intValue = int(v)
            if not wait:
                self._check("Moza_DeviceCommandSend", ctypes.c_void_p(handle),
                            ctypes.c_int32(command_id), ctypes.byref(args))
                return None
            reply = Value()
            self._check("Moza_DeviceCommandSendSync", ctypes.c_void_p(handle),
                        ctypes.c_int32(command_id), ctypes.byref(args),
                        ctypes.c_int32(COMMAND_TIMEOUT_MS), ctypes.byref(reply))
            try:
                return decode(reply)
            finally:
                if reply.type in (VT_STRING, VT_BINARY, VT_LIST):
                    self._call("Moza_ValueDestroy", ctypes.byref(reply))
        finally:
            self._call("Moza_ValueDestroy", ctypes.byref(args))

    def read(self, handle, parameter_id, timeout_ms=READ_TIMEOUT_MS):
        """A parameter's value fetched from the device now (a read command, never a write)."""
        value = Value()
        self._check("Moza_DeviceParameterFetchSync", ctypes.c_void_p(handle),
                    ctypes.c_int32(parameter_id), ctypes.c_int32(timeout_ms), ctypes.byref(value))
        try:
            return decode(value)
        finally:
            if value.type in (VT_STRING, VT_BINARY, VT_LIST):
                self._call("Moza_ValueDestroy", ctypes.byref(value))


def decode(value, depth=0):
    """A MOZA_VALUE as a Python value."""
    t = value.type
    if t == VT_INT:
        return value.data.intValue
    if t == VT_UINT:
        return value.data.uintValue
    if t == VT_DOUBLE:
        return value.data.doubleValue
    if t == VT_BOOL:
        return bool(value.data.boolValue)
    if t in (VT_STRING, VT_BINARY):
        buf = value.data.buf
        raw = ctypes.string_at(buf.data, buf.size) if buf.data and buf.size else b""
        return raw.decode("utf-8", "replace") if t == VT_STRING else raw.hex()
    if t == VT_LIST and depth < 4:
        buf = value.data.buf
        if not buf.data:
            return []
        items = ctypes.cast(buf.data, _P(Value))
        return [decode(items[i], depth + 1) for i in range(min(buf.size, 256))]
    return None


def flight_bases(devices):
    return [d for d in devices if d["category"] == CATEGORY_AS and d["type"] & TYPE_AS_FLIGHTBASE]


def describe(device):
    """A device's category and type in words."""
    if device["category"] == CATEGORY_AS:
        kind = ", ".join(w for bit, w in sorted(AS_TYPE_WORDS.items()) if device["type"] & bit)
    else:
        kind = "type %d" % device["type"]
    return "%s: %s" % (CATEGORY_WORDS.get(device["category"], str(device["category"])), kind or "?")


class MozaBase(base.Base):
    """The AB6 through MOZA's SDK: open, info and close (reads, stage M1) and the effect methods of
    the base protocol (stage M2). Every effect method runs `base.check_command`, then converts its
    units (`raw`, `raw_period`), and only then calls the DLL: a refused command, or one that needs a
    full scale not set, makes no DLL call. An SDK error becomes BaseFault with the error's name;
    "service not found", "device not found", "not open" and "invalid handle" become BaseUnavailable."""

    def __init__(self, manifest=None, sdk_dir=None, loader=None, sleep=time.sleep,
                 wait_s=DEVICE_WAIT_S):
        self._manifest, self._sdk_dir, self._loader = manifest, sdk_dir, loader
        self._sleep, self._wait_s = sleep, wait_s
        self.devices_seen = None        # the last device list open() read (for the probe)
        self._session = None            # the session's quiet(), from the load to the shutdown
        self.sdk = None
        self.handle = None
        self.device = None
        self.ids = {}                   # READ_PARAMETERS' key -> the id the SDK gives its name
        self.started = False            # the FFB session (MainCtrl_FfbControl 2 then 1) was started
        self._types = {}                # slot -> the effect type registered there this session

    def open(self):
        if self.handle is not None:
            return self.info()
        self._session = ExitStack()
        self._session.enter_context(quiet())
        try:
            sdk = Sdk(load(self._manifest, self._sdk_dir, self._loader))
            sdk.start()
        except BaseException as e:
            self._session.close()
            self._session = None
            if isinstance(e, SdkCallError):
                raise base.BaseUnavailable(str(e)) from None
            raise
        self.sdk = sdk
        try:
            waited = 0.0
            while True:
                self.devices_seen = sdk.devices()
                found = flight_bases(self.devices_seen)
                if found or waited >= self._wait_s:
                    break
                self._sleep(DEVICE_POLL_S)
                waited += DEVICE_POLL_S
            if not found:
                raise base.BaseUnavailable("no flight base listed")
            self.device = found[0]
            self.handle = sdk.open(self.device["id"])
            self.ids = {}
            for key, name in READ_PARAMETERS:
                try:
                    self.ids[key] = sdk.parameter_id(self.handle, name)
                except SdkCallError:
                    self.ids[key] = None
            return self.info()
        except BaseException:
            self.close()
            raise

    def info(self):
        if self.handle is None:
            raise base.BaseUnavailable("not open")
        raw = {}
        for key, _ in READ_PARAMETERS:
            pid = self.ids.get(key)
            raw[key] = self.sdk.read(self.handle, pid) if pid is not None else None
        out = {"model": self.device["name"], "mode": MODE_WORDS.get(raw["mode"]),
               "mode_value": raw["mode"], "work_mode": WORK_MODE_WORDS.get(raw["work_mode"]),
               "work_mode_value": raw["work_mode"]}
        for key in ("strength", "spring", "damper", "inertia"):
            out[key] = raw[key]
        out["ffb_on"] = None if raw["ffb_on"] is None else bool(raw["ffb_on"])
        return out

    # -- the effect commands (stage M2) ---------------------------------------------------------

    def _send(self, command_id, values, wait=False):
        """One command to the open base; SDK errors as BaseUnavailable or BaseFault."""
        if self.handle is None or self.sdk is None:
            raise base.BaseUnavailable("not open")
        try:
            return self.sdk.command(self.handle, command_id, values, wait)
        except SdkCallError as e:
            if e.code in UNAVAILABLE_CODES:
                raise base.BaseUnavailable(str(e)) from None
            raise

    def start_ffb(self):
        """MOZA's session start (guide section 4): MainCtrl_FfbControl(2), reset and free every
        effect, then (1), start the FFB calculation. Every slot must be registered again after it."""
        self._types = {}
        self._send(CMD_CONTROL, [CONTROL_RESET], wait=True)
        self._send(CMD_CONTROL, [CONTROL_START], wait=True)
        self.started = True

    def _register(self, slot, kind):
        """The slot registered with `kind`'s type this session (MainCtrl_FfbNewEffect, sent and
        checked synchronously as the guide asks); a slot that held another type is freed first."""
        if not self.started:
            self.start_ffb()
        if self._types.get(slot) == kind:
            return
        if slot in self._types:
            self._send(CMD_OPERATION, [slot, OP_FREE])
            del self._types[slot]
        reply = self._send(CMD_NEW, [EFFECT_TYPES[kind], slot], wait=True)
        if reply != slot:                   # 0 is a failure; 1 to 80 the index registered
            raise base.BaseFault("MainCtrl_FfbNewEffect: not registered")
        self._types[slot] = kind

    def _play(self, slot, kind, command_id, fields):
        """Register if needed, update the slot's parameters, then start it: an update does not
        extend a running effect's duration [ref: plan F8], so every send is followed by a start."""
        self._register(slot, kind)
        self._send(command_id, fields)
        self._send(CMD_OPERATION, [slot, OP_START])

    @staticmethod
    def _axis_field(axis):
        return AXIS_BITS[axis] | DIRECTION_ENABLE

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        base.check_command("periodic", slot, axis, magnitude, period_ms, duration_ms, wave=wave)
        fields = [slot,                              # effectBlockIndex
                  raw("magnitude", magnitude),       # magnitude (int16)
                  0,                                 # offset: always 0, zero-mean (plan A3)
                  0,                                 # phase
                  raw_period(period_ms),             # period (uint32)
                  int(round(duration_ms)),           # duration, ms (guide 5.1: "Duration in ms")
                  self._axis_field(axis),            # enableAxis (uint8)
                  0, 0]                              # directionX, directionY: angle * 100
        self._play(slot, wave, CMD_PERIODIC, fields)

    def _condition(self, kind, slot, axis, coefficient, saturation, duration_ms):
        c, s = raw("coefficient", coefficient), raw("saturation", saturation)
        fields = [slot,                              # effectBlockIndex
                  0,                                 # parameterBlockOffset
                  0,                                 # centerPointOffset: the base's own center
                  c, c,                              # positiveCoefficient, negativeCoefficient
                  s, s,                              # positiveSaturation, negativeSaturation
                  0,                                 # deadBand
                  int(round(duration_ms)),           # duration, ms
                  self._axis_field(axis),            # enableAxis (uint8)
                  0, 0]                              # directionX, directionY
        self._play(slot, kind, CMD_CONDITION, fields)

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        base.check_command("spring", slot, axis, saturation, None, duration_ms,
                           coefficient=coefficient)
        self._condition("spring", slot, axis, coefficient, saturation, duration_ms)

    def stop(self, slot):
        if not (isinstance(slot, int) and not isinstance(slot, bool) and slot in limits.SLOTS):
            raise base.Refused("slot")
        if self.handle is None:
            raise base.BaseUnavailable("not open")
        if self.started:                    # no session: nothing of ours plays
            self._send(CMD_OPERATION, [slot, OP_STOP])

    def stop_all(self):
        """MainCtrl_FfbControl(3), stop all effects (guide 6.2), sent and checked synchronously."""
        self._send(CMD_CONTROL, [CONTROL_STOP_ALL], wait=True)

    def close(self):
        """stop_all when a session was started, then release the device and end the SDK;
        idempotent. The release happens whether or not the stop worked."""
        sdk, handle, session = self.sdk, self.handle, self._session
        try:
            if self.started and handle is not None:
                self.stop_all()
        except base.BaseError:
            pass
        finally:
            self.started = False
            self._types = {}
        self.handle = None
        self.sdk = None
        self._session = None
        try:
            if sdk is not None:
                try:
                    if handle is not None:
                        sdk.close(handle)
                finally:
                    sdk.end()
        finally:
            if session is not None:
                session.close()


def check_constant(slot, axis, magnitude, duration_ms):
    """The refusals of a constant push (the bench's alone, R4): base.check_command's, on the
    magnitude's size; its sign is the direction."""
    if not _number(magnitude):
        raise base.Refused("magnitude")
    base.check_command("periodic", slot, axis, abs(magnitude), limits.PERIOD_MS[0], duration_ms,
                       wave="sine")                     # the same limits; wave and period unused


class BenchBase(MozaBase):
    """MozaBase with the two kinds the bench needs to measure the stick and no service may play
    (R4): a constant push and a damper. Only `bench.py` names this class (a text test holds it).
    Both pass the same refusals as every other command (`base.check_command`), and the same full
    scales."""

    def constant(self, slot, axis, magnitude, duration_ms):
        """A constant push on one axis; the sign of `magnitude` is its direction."""
        check_constant(slot, axis, magnitude, duration_ms)
        x, y = (1, 0) if axis == "x" else (0, 1)
        fields = [slot,                                  # effectBlockIndex
                  raw("magnitude", magnitude),           # magnitude (int16, signed)
                  int(round(duration_ms)),               # duration (guide 5.1: "Duration in ms")
                  x, y, 1,                               # enableAxis: field0 X, field1 Y,
                                                         # field2 DirectionEnable (guide 5.1)
                  0, 0]                                  # directionX, directionY: angle * 100
        self._play(slot, "constant", CMD_CONSTANT, fields)

    def damper(self, slot, axis, coefficient, saturation, duration_ms):
        """A damper on one axis, as `spring` with MOZA's Damper type (guide section 3, type 9)."""
        base.check_command("spring", slot, axis, saturation, None, duration_ms,
                           coefficient=coefficient)
        self._condition("damper", slot, axis, coefficient, saturation, duration_ms)
