"""A scripted stand-in for `scbridge` (plan T1009 stage S3's tests): run as
`[sys.executable, fake_bridge.py, <script file>, <command> ...]`.

The script file is JSON: {"layout": <the line to print, an object or a text>, "run": [steps]}.
A step is one of {"line": {...}} (printed as one JSON line), {"raw": "text"} (the text and a newline),
{"sleep": s}, {"half": "text"} (written without a newline, then exit 0), {"exit": n},
{"wait_stdin": true} (block until stdin closes, then exit 0; with the script's top-level
"ignore_stdin": true the close is never noticed, and only a kill ends it), {"stderr": "text"},
{"repeat": n, "line": {...}} (a frame line n times, `frame.header.sequence` rising from its value).
After the last step it waits for stdin to close, as the real bridge does, and at any moment a
closed stdin ends it with exit 0 (R-S8). It appends one JSON line per event to
`<script file>.record`: {"event": "start", "argv": [...], "pid": n}, {"event": "stdin closed"}.
Test data only: every value in a script is invented.
"""
import json
import os
import sys
import threading
import time


def record(script, **kw):
    with open(script + ".record", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(kw) + "\n")


def main():
    script, command = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
    with open(script, encoding="utf-8") as fh:
        plan = json.load(fh)
    record(script, event="start", argv=sys.argv[2:], pid=os.getpid())
    out = sys.stdout.buffer
    lock = threading.Lock()

    def watch():
        try:
            while sys.stdin.buffer.read(4096):
                pass
        except (OSError, ValueError):
            pass
        record(script, event="stdin closed")
        with lock:
            os._exit(0)

    if command == "layout":
        line = plan.get("layout", "")
        out.write((line if isinstance(line, str) else json.dumps(line)).encode("utf-8") + b"\n")
        out.flush()
        return 0
    if not plan.get("ignore_stdin"):                 # a bridge that never notices its stdin close
        threading.Thread(target=watch, daemon=True).start()
    for step in plan.get("run", []):
        with lock:
            if "line" in step and "repeat" in step:
                obj = step["line"]
                base = obj["frame"]["header"]["sequence"]
                parts = []
                for i in range(step["repeat"]):
                    obj["frame"]["header"]["sequence"] = base + i
                    parts.append(json.dumps(obj).encode("utf-8") + b"\n")
                out.write(b"".join(parts))
                out.flush()
            elif "line" in step:
                out.write(json.dumps(step["line"]).encode("utf-8") + b"\n")
                out.flush()
            elif "raw" in step:
                out.write(step["raw"].encode("utf-8") + b"\n")
                out.flush()
            elif "half" in step:
                out.write(step["half"].encode("utf-8"))
                out.flush()
                os._exit(0)
            elif "exit" in step:
                out.flush()
                os._exit(int(step["exit"]))
            elif "stderr" in step:
                sys.stderr.write(step["stderr"] + "\n")
                sys.stderr.flush()
        if "sleep" in step:
            time.sleep(float(step["sleep"]))
        if step.get("wait_stdin"):
            break
    while True:
        time.sleep(0.05)


if __name__ == "__main__":
    sys.exit(main())
