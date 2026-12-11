r"""T630: the Xbox controller on the Preflight view (dashboard/CLAUDE.md, "The preflight's gamepad row";
DECISIONS VW-57). The user plays on foot and in ground vehicles on an Xbox controller (root CLAUDE.md
§1); since Dec 11 it has a battery and is either on its USB cable or paired over Bluetooth. The row
says which, or that it is not found. It is a notice, never a failure: the preflight's verdict is the
joysticks' alone (VW-4).

**Why not Game.log.** The game logs `Connected xinput0: Gamepad` at start-up and when a pad connects
later, but never a disconnect, never the link, and the Razer keyboard's emulated pad got a line of
its own while it was enabled (seen in every log, Nov 27 to Dec 11: T630's notes). So the row is read
live from Windows, read only, with no handle to the game (SV-6):

- **Windows' device tree** (cfgmgr32: present nodes only), for the link:
  - **USB**: a started, problem-free USB node whose driver is the Xbox One / Series pad's
    (`USB_SERVICES`; `dc1-controller` seen for the user's Series pad, USB PID 0B12). An unplugged USB
    node is not present, so presence is the truth here. Matched by driver, never by Microsoft's
    vendor id alone: the Razer keyboard's emulated "Xbox 360 Controller for Windows" (VID 045E PID
    028E, `xusb22`, a child of the keyboard, disabled since Dec 5) has that id too [seen Dec 11].
  - **Bluetooth**: a present HID collection of a Microsoft pad that Windows makes over a Bluetooth
    HID service, `HID\{00001812-...}&Dev&VID_045E&PID_0B13&...&IG_` for the user's pad over
    Bluetooth LE ("HID-compliant game controller"; `&IG_` is XInput's interface mark;
    `BT_HID_SERVICES` also holds classic Bluetooth's HID UUID [ref, verify]). It is present only
    while the pad talks over Bluetooth: absent on the cable and with the pad switched off, present
    once the pad had paired by itself [seen Dec 11]. The paired pad's own Bluetooth nodes
    (`BTHLE\Dev_<address>` and its GATT services) stay present and started in every state, so their
    presence says nothing [seen].
- **XInput** (xinput1_4.dll), for what the game will see: slots 0 to 3, connected or not. A connected
  slot with no USB pad and no Bluetooth collection is a gamepad whose link is not known (`CONNECTED`:
  an emulated pad, or a wireless adapter's).

**No battery figure** (the user's word, Dec 11, relayed by the lead): the pad runs on regulated
lithium cells and its gauge never reads above 79 % [told]; Windows' Settings showed 79 % over
Bluetooth [seen, the user's screenshot], and XInput gave no battery on either link [seen]. A figure
that does not follow the charge is left out (VW-5's "a gap rather than a guess").

`judge` is pure and decides from what the sources found; `row` words it for the view. `Reader` is the
service's: one read per call, never raising (None when the platform or the read gives nothing).
Under the tests' fence (`fenced()`) the service's reader reads nothing: a test hands its own source,
or a spawned instance is given a fixed reading as JSON in `TEST_ENV` (honored under the fence only).
"""

import json
import os
import sys

FENCE_ENV = "SCDASH_TEST_NO_GAME"             # service.GAME_FENCE_ENV (a test holds them equal)
TEST_ENV = "SCDASH_TEST_GAMEPAD"               # a reading as JSON, for a spawned instance under the fence

USB, BLUETOOTH, CONNECTED, ABSENT = "usb", "bluetooth", "connected", "absent"
LINKS = (USB, BLUETOOTH, CONNECTED, ABSENT)

# The drivers of an Xbox One / Series pad on its USB cable: `dc1-controller` [seen Dec 11, the user's
# Series pad]; `xboxgip`, the Xbox Game Input Protocol driver the same stack names [seen Dec 11], for
# older pads [ref, verify].
USB_SERVICES = ("dc1-controller", "xboxgip")
BT_HID_SERVICES = ("{00001812-", "{00001124-")   # HID over GATT [seen], classic Bluetooth HID [ref]

NAME = "Xbox controller"
SLOT = "Gamepad"

# The row's words, one pair per link (`row`): the detail under the name, and the mark's text.
WORDS = {
    USB: ("Connected by USB cable", "USB"),
    BLUETOOTH: ("Connected over Bluetooth", "Bluetooth"),
    CONNECTED: ("A gamepad is connected; how is not known", "Found"),
    ABSENT: ("Not connected. Only needed off the ship", "Not found"),
}


def fenced():
    return bool(os.environ.get(FENCE_ENV))


def judge(usb, bluetooth, slots):
    """The reading from what the sources found. Pure.

    `usb`: a dict per USB pad node, `{"started": bool}` (started and with no problem).
    `bluetooth`: a dict per Bluetooth pad collection present.
    `slots`: None (XInput not read) or a dict per XInput slot, `{"connected": bool}`.

    Returns `{"link": one of LINKS}`: USB first (a pad on its cable talks over the cable), then a
    Bluetooth collection, then any XInput pad (`CONNECTED`), else `ABSENT`."""
    if any(isinstance(n, dict) and n.get("started") is True for n in (usb or ())):
        return {"link": USB}
    if any(isinstance(n, dict) for n in (bluetooth or ())):
        return {"link": BLUETOOTH}
    if any(isinstance(s, dict) and s.get("connected") is True for s in (slots or ())):
        return {"link": CONNECTED}
    return {"link": ABSENT}


def clean(reading):
    """A reading as `judge` makes it, or None for anything else (the hint the service keeps)."""
    if not isinstance(reading, dict) or reading.get("link") not in LINKS:
        return None
    return {"link": reading["link"]}


def row(reading):
    """The Preflight view's `gamepad` (dashboard/STATE.md, "`preflight`"), or None with no reading
    (a replay, the tests' fence, another platform, a read that failed): then the view has no row.
    `mark` is "ok" when connected and "info" when not found: never "bad", since the pad is not
    needed in a ship and the preflight's verdict never looks at it."""
    r = clean(reading)
    if r is None:
        return None
    detail, mark_text = WORDS[r["link"]]
    return {"slot": SLOT, "name": NAME, "link": r["link"], "detail": detail,
            "mark": "info" if r["link"] == ABSENT else "ok", "mark_text": mark_text}


def pick_usb(entries):
    """USB pad nodes from `(device_id, service, started)` for present USB nodes: Microsoft's vendor id
    and an Xbox One / Series driver (`USB_SERVICES`), so the Razer keyboard's emulated Xbox 360 pad
    (`xusb22`, a child of the keyboard) is never one. Pure."""
    return [{"started": started is True} for device_id, service, started in entries
            if "VID_045E&" in str(device_id).upper()
            and isinstance(service, str) and service.lower() in USB_SERVICES]


def bluetooth_pad(device_id):
    """Is a present HID node's id a Microsoft pad's XInput collection over Bluetooth? Pure."""
    u = str(device_id).upper()
    return (u.startswith("HID\\") and any(u[4:].startswith(x) for x in BT_HID_SERVICES)
            and "VID_045E" in u and "&IG_" in u)


def pick_bluetooth(device_ids):
    """Bluetooth pad collections from the ids of the present HID nodes. Pure."""
    return [{} for device_id in device_ids if bluetooth_pad(device_id)]


class Reader:
    """The service's reader: `read()` gives a reading (`judge`'s) or None, and never raises. `source`
    is a callable giving `(usb, bluetooth, slots)` as `judge` takes them, or a reading (a test's);
    None is Windows' (`windows_parts`), `TEST_ENV`'s reading under the tests' fence, or nothing (the
    fence without it, or another platform)."""

    def __init__(self, source=None):
        if source is None and fenced():
            source = _test_reading if os.environ.get(TEST_ENV) else None
        elif source is None and sys.platform == "win32":
            source = windows_parts
        self.source = source
        self.failures = 0                       # reads that raised (the service logs the first)

    def read(self):
        if self.source is None:
            return None
        try:
            got = self.source()
            if got is None or isinstance(got, dict):   # a reading already judged
                return clean(got)
            usb, bluetooth, slots = got
            return clean(judge(usb, bluetooth, slots))
        except Exception:                       # noqa: BLE001 - a reading that fails is no reading
            self.failures += 1
            return None


def _test_reading():
    """`TEST_ENV`'s reading (under the fence only, `Reader`); anything but a reading is none."""
    try:
        return clean(json.loads(os.environ.get(TEST_ENV) or "null"))
    except ValueError:
        return None


# ------------------------------------------------------------------ Windows (ctypes; loaded lazily)

SERVICE_KEY = ("A45C254E-DF1C-4EFD-8020-67D146A850E0", 6)      # DEVPKEY_Device_Service
_CM_FILTER_ENUMERATOR, _CM_FILTER_PRESENT = 0x1, 0x100
_CR_BUFFER_SMALL = 0x1A
_DN_STARTED = 0x8
_TYPE_STRING = 0x12
_XINPUT_OK, _XINPUT_SLOTS = 0, 4
_api = None


def _load():
    """The ctypes side, made once: cfgmgr32's calls and xinput1_4's (None when the DLL is missing)."""
    global _api
    if _api is not None:
        return _api
    import ctypes
    import uuid
    from ctypes import wintypes as wt

    class PROPKEY(ctypes.Structure):
        _fields_ = [("fmtid", ctypes.c_ubyte * 16), ("pid", wt.ULONG)]

    class STATE(ctypes.Structure):           # XINPUT_STATE: the packet number and the 12-byte gamepad
        _fields_ = [("packet", wt.DWORD), ("pad", ctypes.c_ubyte * 12)]

    key = PROPKEY()
    ctypes.memmove(key.fmtid, uuid.UUID(SERVICE_KEY[0]).bytes_le, 16)
    key.pid = SERVICE_KEY[1]
    cm = ctypes.WinDLL("cfgmgr32.dll")
    try:
        xi = ctypes.WinDLL("xinput1_4.dll")
    except OSError:
        xi = None
    _api = {"ctypes": ctypes, "wt": wt, "cm": cm, "xi": xi, "STATE": STATE, "service": key}
    return _api


def _ids(api, enumerator):
    """The ids of the present nodes under one enumerator ([] when the list cannot be read)."""
    ctypes, wt, cm = api["ctypes"], api["wt"], api["cm"]
    flags = _CM_FILTER_ENUMERATOR | _CM_FILTER_PRESENT
    for _ in range(3):                         # the list can grow between the two calls
        n = wt.ULONG()
        if cm.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), enumerator, flags) or not n.value:
            return []
        buf = ctypes.create_unicode_buffer(n.value)
        r = cm.CM_Get_Device_ID_ListW(enumerator, buf, n, flags)
        if r == 0:
            return [s for s in buf[:n.value].split("\0") if s]
        if r != _CR_BUFFER_SMALL:
            return []
    return []


def _usb_entry(api, device_id):
    """(device_id, service, started) of one USB node, or None when it cannot be found."""
    ctypes, wt, cm = api["ctypes"], api["wt"], api["cm"]
    inst = wt.DWORD()
    if cm.CM_Locate_DevNodeW(ctypes.byref(inst), device_id, 0):
        return None
    typ, size = wt.ULONG(), wt.ULONG(0)
    cm.CM_Get_DevNode_PropertyW(inst, ctypes.byref(api["service"]), ctypes.byref(typ), None, ctypes.byref(size), 0)
    service = None
    if 0 < size.value <= 1024:
        buf = (ctypes.c_ubyte * size.value)()
        if (cm.CM_Get_DevNode_PropertyW(inst, ctypes.byref(api["service"]), ctypes.byref(typ), buf,
                                        ctypes.byref(size), 0) == 0 and typ.value == _TYPE_STRING):
            service = ctypes.wstring_at(ctypes.addressof(buf), size.value // 2).split("\0")[0]
    status, problem = wt.ULONG(), wt.ULONG()
    started = (cm.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), inst, 0) == 0
               and bool(status.value & _DN_STARTED) and problem.value == 0)
    return device_id, service, started


def usb_nodes(api):
    entries = [_usb_entry(api, i) for i in _ids(api, "USB") if "VID_045E&" in i.upper()]
    return pick_usb([e for e in entries if e is not None])


def bluetooth_nodes(api):
    return pick_bluetooth(_ids(api, "HID"))


def xinput_slots(api):
    xi = api["xi"]
    if xi is None:
        return None
    ctypes = api["ctypes"]
    out = []
    for i in range(_XINPUT_SLOTS):
        st = api["STATE"]()
        out.append({"connected": xi.XInputGetState(i, ctypes.byref(st)) == _XINPUT_OK})
    return out


def windows_parts():
    """(usb, bluetooth, slots) from this PC: about 2 ms, the first read about 14 ms (it loads the
    DLLs) [seen Dec 11]. Raises when cfgmgr32 cannot be loaded (the Reader counts it)."""
    api = _load()
    return usb_nodes(api), bluetooth_nodes(api), xinput_slots(api)
