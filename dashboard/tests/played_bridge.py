"""A stand-in for `scbridge` a running test instance starts (stream_lib.Bridge makes it a program):
`played_bridge.py <control file> layout | run ...`. What it prints is the control file's, read again as it
changes, so a test can play, hold, close and reopen the stream while the instance runs. It ends with exit 0
when its stdin closes, as the real bridge does (R-S8), and writes one JSON line per event to
`<control file>.record`: "start" (its arguments), "connected", "stdin closed". It opens no connection and
reads no other file."""
import json
import os
import sys
import threading
import time


def main():
    control, args = sys.argv[1], sys.argv[2:]
    out, lock = sys.stdout.buffer, threading.Lock()

    def record(**kw):
        with open(control + ".record", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(kw) + "\n")

    def say(obj):
        with lock:
            out.write(json.dumps(obj).encode("utf-8") + b"\n")
            out.flush()

    def read(last):
        try:
            with open(control, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return last

    plan = read({})
    if args[:1] == ["layout"]:
        say(plan["layout"])
        return
    record(event="start", argv=args)

    def watch():
        try:
            while sys.stdin.buffer.read(4096):
                pass
        except (OSError, ValueError):
            pass
        record(event="stdin closed")
        with lock:
            os._exit(0)

    threading.Thread(target=watch, daemon=True).start()
    say({"t": "hello", "bridge": "0.1.0", "sdk_tag": "sc-0.0.0-test", "sdk_commit": "000000000000",
         "schema": "sc.game.telemetry.v1"})
    connected, n, seq = False, 0, 1000
    while True:
        plan = read(plan)
        if not plan["open"]:
            if connected:
                say({"t": "status", "state": "disconnected", "why": "connect", "auth": "profile"})
            connected = False
            time.sleep(0.05)
            continue
        if not connected:
            say({"t": "status", "state": "connecting", "auth": "profile", "attempt": 0})
            say({"t": "status", "state": "connected", "auth": "profile", "actions": 0})
            record(event="connected")
            connected = True
        if plan["frames"] and not plan["hold"]:
            say({"t": "frame", "gap": 0, "frame": plan["frames"][n % len(plan["frames"])]})
            n, seq = n + 1, seq + 1
        time.sleep(1.0 / plan["rate"])


if __name__ == "__main__":
    main()
