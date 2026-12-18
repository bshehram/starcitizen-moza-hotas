"""A stand-in for tools/trade.py in the trade desk's tests (plan T943 R-S9): never the real reader.

It does what the control file named by SCDASH_TRADE_STANDIN says, for the command it is run as:
`routes` with --from (key "routes:log"), with no start ("routes:store"), with --no-start ("routes:none"),
`sell` with --from ("sell:log", else "sell"), with --no-start ("sell:none", else "sell") or with neither ("sell";
plan T998 M-V9), `margins` with --system ("margins:system", else "margins") or without it ("margins:any", else
"margins"; plan T998 M-V8), or `market` ("market"). A key's value: {"exit": int, "out": "<a file name in tradedesk_fixture/>" or
"raw": "<text>" or "bytes": n (that many "x"), "sleep": seconds, "requests": n (stderr lines with " GET "),
"err": "<text>" (written to stderr after the request lines)}.
A key not given: exit 2 with nothing printed. Every run appends its argument list as one JSON line to the
file named by SCDASH_TRADE_STANDIN_LOG, when set. Standard library only; invented data only."""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv):
    log = os.environ.get("SCDASH_TRADE_STANDIN_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(argv) + "\n")
    control = json.loads(Path(os.environ["SCDASH_TRADE_STANDIN"]).read_text(encoding="utf-8"))
    if argv and argv[0] == "routes":
        key = "routes:log" if "--from" in argv else "routes:none" if "--no-start" in argv else "routes:store"
    elif argv and argv[0] == "margins":
        key = "margins:system" if "--system" in argv else "margins:any"
        if key not in control:
            key = "margins"
    elif argv and argv[0] == "sell":           # plan T998 M-V9: a sell's start, each key falling back to "sell"
        key = "sell:log" if "--from" in argv else "sell:none" if "--no-start" in argv else "sell"
        if key not in control:
            key = "sell"
    else:
        key = argv[0] if argv else ""
    step = control.get(key)
    if not isinstance(step, dict):
        return 2
    for _ in range(int(step.get("requests", 0))):
        sys.stderr.write("fetch: GET https://example.invalid/x 200\n")
    if "err" in step:
        sys.stderr.write(step["err"] + "\n")
    sys.stderr.flush()
    if step.get("sleep"):
        time.sleep(float(step["sleep"]))
    out = sys.stdout.buffer
    if "out" in step:
        out.write((HERE / "tradedesk_fixture" / step["out"]).read_bytes())
    elif "raw" in step:
        out.write(step["raw"].encode("utf-8"))
    elif "bytes" in step:
        n = int(step["bytes"])
        while n > 0:
            out.write(b"x" * min(n, 65536))
            n -= 65536
    out.flush()
    return int(step.get("exit", 0))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
