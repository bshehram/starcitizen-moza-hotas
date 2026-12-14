"""A stand-in for `tools/gamedata.py actions` (stage B).

The service's tests name this script in SCDASH_ACTIONS, and the service runs it with the
builder's own arguments (`actions --p4k ... --mapping ... --rig ... --out ... --time-limit N`).
It reads no game file: it does what the JSON file named in SCDASH_STANDIN tells it.

    code         the exit code (default 0)
    sleep        seconds to sleep first, after the time limit's timer has started (default 0)
    honor_limit  end with exit 17 when --time-limit is up, as the builder does (default true)
    copy         a file whose bytes are written to --out, through a temporary file and a rename
    stdout       text printed on stdout before the end
    stderr       text printed on stderr before the end
    late_stdout  text a grandchild prints on this script's stdout `late_after` seconds (default
                 0.5) after this script has ended: the pipe stays open until then
    calls        a file to which one JSON line is appended when the script starts
                 ({"phase": "start", "pid", "t", "argv", "how"}) and one when it ends normally
                 ({"phase": "end", "pid", "t"}); the tests count the children with it. `how` is
                 how it was started: its priority class, whether it has a console window, what its
                 standard input is (`nul`, `pipe`, `console`, ...) and its working folder

With no SCDASH_STANDIN, or one that cannot be read, it exits 16 and writes nothing.
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time


def note(path, entry):
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


def how_started():
    """What the service gave this process, as Windows reports it."""
    out = {"cwd": os.getcwd()}
    if os.name != "nt":
        return out
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GetPriorityClass.argtypes = [wintypes.HANDLE]
    k.GetConsoleWindow.restype = wintypes.HWND
    k.GetStdHandle.restype = wintypes.HANDLE
    k.GetFileType.argtypes = [wintypes.HANDLE]
    k.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    h = k.GetStdHandle(-10)                              # STD_INPUT_HANDLE
    mode = wintypes.DWORD()
    kind = k.GetFileType(h) if h else 0
    if kind == 2:                                        # FILE_TYPE_CHAR: the NUL device or a console
        stdin = "console" if k.GetConsoleMode(h, ctypes.byref(mode)) else "nul"
    else:
        stdin = {0: "none", 1: "disk", 3: "pipe"}.get(kind, str(kind))
    out.update(priority=k.GetPriorityClass(k.GetCurrentProcess()), console_window=bool(k.GetConsoleWindow()),
               stdin=stdin)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command")
    ap.add_argument("--p4k")
    ap.add_argument("--mapping")
    ap.add_argument("--rig")
    ap.add_argument("--out")
    ap.add_argument("--saved")            # stage K4: the saved profile and the hand table
    ap.add_argument("--lists")
    ap.add_argument("--time-limit", type=float, default=None)
    args = ap.parse_args()
    try:
        with open(os.environ["SCDASH_STANDIN"], encoding="utf-8") as f:
            plan = json.load(f)
    except (KeyError, OSError, ValueError):
        sys.stderr.write("actions_standin: no plan (SCDASH_STANDIN)\n")
        return 16
    note(plan.get("calls"), {"phase": "start", "pid": os.getpid(), "t": time.time(), "argv": sys.argv[1:],
                             "how": how_started()})
    if args.time_limit and plan.get("honor_limit", True):
        timer = threading.Timer(args.time_limit, lambda: os._exit(17))
        timer.daemon = True
        timer.start()
    time.sleep(float(plan.get("sleep", 0)))
    if plan.get("copy"):
        with open(plan["copy"], "rb") as f:
            data = f.read()
        tmp = args.out + ".standin-%d.part" % os.getpid()
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, args.out)
    if plan.get("stdout"):
        sys.stdout.write(plan["stdout"] + "\n")
    if plan.get("stderr"):
        sys.stderr.write(plan["stderr"] + "\n")
    sys.stdout.flush()
    sys.stderr.flush()
    if plan.get("late_stdout"):
        # A grandchild holding this script's stdout: the service's reader gets its line only after
        # this script has exited, so the line reaches the log only if the reader is waited for.
        code = "import sys, time; time.sleep(%r); sys.stdout.write(%r); sys.stdout.flush()" % (
            float(plan.get("late_after", 0.5)), plan["late_stdout"] + "\n")
        subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.DEVNULL, stdout=sys.stdout.fileno(),
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    note(plan.get("calls"), {"phase": "end", "pid": os.getpid(), "t": time.time()})
    return int(plan.get("code", 0))


if __name__ == "__main__":
    sys.exit(main())
