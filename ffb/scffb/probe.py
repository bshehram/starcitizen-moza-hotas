"""`python ffb/scffb.py probe`: read once what MOZA's SDK, the AB6 and the rig say, and print it as
one JSON object (plan T693 stage M1, R37). Reads only: nothing is written to any device.

1. The game must be closed: with `StarCitizen.exe` in the process list the probe stops before it
   loads anything (exit 1).
2. MOZA's processes that run (names only; MOZA Cockpit's among them).
3. The SDK, loaded through `moza.load` (the held, hashed file); the devices it lists; the flight
   base opened once, its parameters read (`moza.MozaBase.info`: the force feedback mode, the work
   mode, strength, Spring, Damper, Inertia and the FFB switch, by MOZA's names, with the ids the
   SDK gives them), and closed.
4. From HID, through the dashboard's `HidBackend` (read only, shared): the MTQ's mode knob (js2
   buttons 17 to 21, its detents) as held bits, and which are down now. The AB6's levers are not
   read (the user's answer to Q1: no rig switch).

`moza` is imported inside the handler, so importing this module loads nothing. Under the tests'
fence every source is a stand-in handed to `probe()`.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import limits, sdkfile

GAME_PROCESS = "starcitizen.exe"
HID_WAIT_S = 1.5
HID_POLL_S = 0.05
EXIT_OK, EXIT_FAIL = 0, 1
DASHBOARD = Path(__file__).resolve().parent.parent.parent / "dashboard"


def _riginput():
    """The dashboard's HID reader, imported from dashboard/ (it imports no other dashboard module,
    plan F6); the entry script puts dashboard/ on sys.path, and this does too when it is missing."""
    if str(DASHBOARD) not in sys.path:
        sys.path.append(str(DASHBOARD))
    from scdash import riginput
    return riginput


def process_names():
    """The image names in the process list, lower case (Windows; elsewhere an empty list)."""
    if os.name != "nt":
        return []
    # as bytes: a program with a letter such as an umlaut in its name must not stop the probe, on any Python
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                         timeout=30, check=False).stdout.decode("utf-8", "replace")
    names = []
    for line in out.splitlines():
        if line.startswith('"'):
            names.append(line.split('","', 1)[0].strip('"').lower())
    return names


def moza_processes(names):
    return sorted({n for n in names if "moza" in n or n.startswith("cockpit")})


def read_knob(backend, wait_s=HID_WAIT_S, sleep=time.sleep):
    """{"found", "held_bits", "down"} for the MTQ's knob detents; the device is released after."""
    riginput = _riginput()
    found = backend.find([riginput.MTQ]).get(riginput.MTQ)
    out = {"found": found is not None, "held_bits": None, "down": None}
    if found is None:
        return out
    try:
        state = riginput.NOT_YET
        waited = 0.0
        while waited <= wait_s:
            state = backend.buttons(found)
            if state is None or state is not riginput.NOT_YET:
                break
            sleep(HID_POLL_S)
            waited += HID_POLL_S
        if isinstance(state, tuple):
            state = state[-1]
        if isinstance(state, int):
            out["held_bits"] = True
            out["down"] = [b for b in limits.KNOB_DETENTS if state >> (b - 1) & 1]
    finally:
        backend.release(found)
    return out


def probe(names=None, mozabase=None, hid=None, params_out=None):
    """The probe's object. `names`: the process list (lower case); `mozabase`: a MozaBase or a
    stand-in; `hid`: a HID backend. None takes the real one, refused under the fence."""
    if names is None:
        if sdkfile.fenced():
            raise sdkfile.Fenced("no process list under the tests' fence")
        names = process_names()
    result = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "game_running": GAME_PROCESS in names,
              "moza_processes": moza_processes(names)}
    if result["game_running"]:
        result["stopped"] = "the game is running: nothing loaded or read"
        return result
    if mozabase is None:
        if sdkfile.fenced():
            raise sdkfile.Fenced("no SDK under the tests' fence")
        from . import moza
        mozabase = moza.MozaBase(reader=True)      # reads only, beside a holder (plan 13.18 L4)
    result["sdk"] = _read_base(mozabase, params_out)
    if hid is None:
        hid = _riginput().default_backend()
    try:
        result["knob"] = read_knob(hid)
    finally:
        hid.close()
    return result


def _read_base(mb, params_out):
    from . import moza
    out = {}
    try:
        out["info"] = mb.open()
    except Exception as e:                            # the class and MOZA's fixed words only
        out["error"] = "%s: %s" % (type(e).__name__, e)
        seen = getattr(mb, "devices_seen", None)
        if seen is not None:
            out["devices"] = [dict(d, kind=moza.describe(d)) for d in seen]
        mb.close()
        return out
    try:
        sdk, handle = mb.sdk, mb.handle
        out["sdk_version"] = sdk.version()
        out["devices"] = [dict(d, kind=moza.describe(d)) for d in sdk.devices()]
        out["opened"] = mb.device["id"]
        params = sdk.parameters(handle)
        by_id = {p[0]: p for p in params}
        out["parameters_read"] = [
            {"key": key, "name": name, "id": mb.ids.get(key),
             "listed": mb.ids.get(key) in by_id,
             "readable": by_id[mb.ids[key]][2] if mb.ids.get(key) in by_id else None,
             "writable": by_id[mb.ids[key]][3] if mb.ids.get(key) in by_id else None}
            for key, name in moza.READ_PARAMETERS]
        out["plan_f8_ids"] = {str(pid): by_id[pid][1] if pid in by_id else None
                              for pid in (86, 87, 88, 89, 95, 96, 312)}
        out["parameter_count"] = len(params)
        if params_out:
            with open(params_out, "w", encoding="utf-8") as f:
                json.dump([{"id": p[0], "name": p[1], "readable": p[2], "writable": p[3]}
                           for p in params], f, indent=1)
    finally:
        mb.close()
    return out


def register(subparsers):
    p = subparsers.add_parser("probe", help="read the SDK's devices, the base's settings and the "
                                            "knob's HID state once (reads only; the game closed)")
    p.add_argument("--params-out", metavar="FILE",
                   help="also write the base's whole parameter list (ids, names, read/write) here")
    p.set_defaults(func=cmd_probe)


def cmd_probe(args):
    try:
        result = probe(params_out=args.params_out)
    except sdkfile.SdkError as e:
        print(json.dumps({"error": "%s: %s" % (type(e).__name__, e)}))
        return EXIT_FAIL
    json.dump(result, sys.stdout, indent=2, default=str)
    print()
    if result.get("game_running") or "error" in result.get("sdk", {}):
        return EXIT_FAIL
    return EXIT_OK
