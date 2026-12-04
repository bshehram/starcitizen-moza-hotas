"""A stand-in for Claude Code in the terminal's tests: `python terminal_standin.py <mode> [code]`.

No test starts the real `claude`. This program is started instead, in the same pseudo-console, and
says what it sees. It shows no window: a program in a pseudo-console has none.

It prints, first:
1. One line of JSON: its arguments, the names of its environment variables, whether each standard
   stream is a terminal (and a console, by GetConsoleMode), the console's size, its priority class,
   its process id, whether it is in a job, and (with SCDASH_STANDIN_PROBE) whether a handle of
   its parent's was inherited. When SCDASH_STANDIN_REPORT names a file, the same
   JSON is written there too (a long line wraps on the screen; the file does not).
2. A line with "RED" in the 16-color red, "RGB" in a 24-bit color on a 24-bit ground, and a small
   box in box-drawing characters (stage D checks its colors with them).
3. A line of non-ASCII text: "é ☃ 😀" (the 😀 is U+1F600).

Then, by mode:
- `raw`: reads key records (raw mode: no echo, no line editing, Ctrl+C a key) and prints
  "KEY <the character's UTF-8 in hex>" for each; "SIZE <cols> <rows>" when the console's size
  changes. Three keys are commands: "F" floods (5,000 lines, then "FLOODDONE"), "K" starts one
  child attached to the console and one detached from it (each sleeps 60 s, so a test that fails
  while they are loose leaves nothing for long) and prints "KIDS <attached> <detached>",
  "X" prints "BYE <unix time>" and exits with `code` (default 7).
- `cooked`: prints "COOKED", then sleeps in the console's normal mode until interrupted; Ctrl+C
  prints "INTERRUPTED" and exits with 9.
- `deaf`: prints "DEAF" and never reads its input.
- `exit`: exits at once with `code` (default 3).
Every mode prints "READY" when it starts waiting, except:
- `silent` (stage 4b-B): prints nothing at all, reads nothing, and sleeps until it is ended.
- `screen` (the screenshots, dashboard/screenshots/capture.py): prints the file named by
  SCDASH_STANDIN_SCREEN, each of its lines ended with CR LF and nothing else of its bytes changed,
  and nothing more: no JSON line, no color or non-ASCII line, no READY. Then it sleeps until it is
  ended and reads nothing. A screenshot shows that file, never this program's arguments or
  environment, which carry temporary paths. No variable, or a file that cannot be read: it prints
  nothing and sleeps.
With SCDASH_STANDIN_REPORTS (stage 4b-B), the first line's JSON is also appended to that file, one
line per start, so a test sees every start of a service's terminal, not only the last.

Stage 4b-D (the page) adds, in `raw` mode: "Q" asks the terminal a question (the palette query
`ESC ] 4 ; 1 ; ? BEL`, which this PC's console host passes on to the terminal and xterm.js answers
[seen 2026-11-30]) and prints "ASKED"; "B" switches bracketed paste on (`ESC [ ? 2004 h`) and prints
"BRACKETED"; its fix round adds "L", which prints the word "LINKHERE" as a link to an https address
(OSC 8, `ESC ] 8 ; ; <address> ST`) and then " LINKED". With SCDASH_STANDIN_KEYS naming a file, every character read (the commands too) is
appended to it as its UTF-8 in hex, one line each, so a test can compare 50,000 keys without
reading them off the screen.
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GetStdHandle.argtypes = [wintypes.DWORD]
k32.GetStdHandle.restype = wintypes.HANDLE
k32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
k32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k32.GetCurrentProcess.restype = wintypes.HANDLE
k32.GetPriorityClass.argtypes = [wintypes.HANDLE]
k32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]


class COORD(ctypes.Structure):
    _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]


class SCREEN(ctypes.Structure):
    _fields_ = [("size", COORD), ("cursor", COORD), ("attr", wintypes.WORD),
                ("window", wintypes.SMALL_RECT), ("max", COORD)]


class KEY(ctypes.Structure):
    _fields_ = [("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("vk", wintypes.WORD),
                ("scan", wintypes.WORD), ("char", wintypes.WCHAR), ("state", wintypes.DWORD)]


class RECORD(ctypes.Structure):
    _fields_ = [("type", wintypes.WORD), ("key", KEY)]          # the union's other members are not read


k32.GetConsoleScreenBufferInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(SCREEN)]
k32.ReadConsoleInputW.argtypes = [wintypes.HANDLE, ctypes.POINTER(RECORD), wintypes.DWORD,
                                  ctypes.POINTER(wintypes.DWORD)]
PRIORITIES = {0x20: "normal", 0x4000: "below_normal", 0x40: "idle", 0x8000: "above_normal", 0x80: "high"}
STDIN, STDOUT, STDERR = -10, -11, -12
lock = threading.Lock()


def say(text):
    with lock:
        sys.stdout.write(text + "\r\n")
        sys.stdout.flush()


def size():
    info = SCREEN()
    if not k32.GetConsoleScreenBufferInfo(k32.GetStdHandle(STDOUT), ctypes.byref(info)):
        return None
    return [info.window.Right - info.window.Left + 1, info.window.Bottom - info.window.Top + 1]


def is_console(which):
    mode = wintypes.DWORD()
    return bool(k32.GetConsoleMode(k32.GetStdHandle(which), ctypes.byref(mode)))


def inherited():
    """SCDASH_STANDIN_PROBE is "<handle value>:<event name>": an inheritable event of the parent's.
    Is the value, in this process, that same event? Only if the parent let its handles be
    inherited. None without the variable."""
    probe = os.environ.get("SCDASH_STANDIN_PROBE")
    if not probe:
        return None
    value, name = probe.split(":", 1)
    k32.OpenEventW.restype = wintypes.HANDLE
    k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    own = k32.OpenEventW(0x00100000, False, name)                 # SYNCHRONIZE
    compare = ctypes.WinDLL("kernelbase").CompareObjectHandles
    compare.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    return bool(own) and bool(compare(own, wintypes.HANDLE(int(value))))


def hello(mode):
    in_job = wintypes.BOOL()
    k32.IsProcessInJob(k32.GetCurrentProcess(), None, ctypes.byref(in_job))
    report = {"argv": sys.argv[1:], "env": sorted(os.environ), "mode": mode, "pid": os.getpid(),
              "tty": {"stdin": sys.stdin.isatty(), "stdout": sys.stdout.isatty(), "stderr": sys.stderr.isatty()},
              "console": {"stdin": is_console(STDIN), "stdout": is_console(STDOUT), "stderr": is_console(STDERR)},
              "size": size(), "priority": PRIORITIES.get(k32.GetPriorityClass(k32.GetCurrentProcess()), "other"),
              "in_job": bool(in_job.value), "inherited": inherited()}
    line = json.dumps(report, sort_keys=True)
    every = os.environ.get("SCDASH_STANDIN_REPORTS")
    if every:
        with open(every, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    path = os.environ.get("SCDASH_STANDIN_REPORT")
    if path:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(line)
        os.replace(path + ".tmp", path)
    e = "\x1b"
    say(line)
    say(e + "[31mRED" + e + "[0m " + e + "[38;2;215;119;87;48;2;61;1;0mRGB" + e + "[0m ┌─┐│ │└─┘")
    say("é ☃ \U0001F600")


def watch_size():
    last = size()
    while True:
        time.sleep(0.05)
        now = size()
        if now != last:
            last = now
            say("SIZE %d %d" % tuple(now))


def raw(code):
    k32.SetConsoleMode(k32.GetStdHandle(STDIN), 0x0200)       # ENABLE_VIRTUAL_TERMINAL_INPUT alone: raw
    threading.Thread(target=watch_size, daemon=True).start()
    say("READY")
    records, got, high = (RECORD * 64)(), wintypes.DWORD(), None
    while True:
        if not k32.ReadConsoleInputW(k32.GetStdHandle(STDIN), records, 64, ctypes.byref(got)):
            sys.exit(5)
        for r in records[:got.value]:
            ch = r.key.char if r.type == 1 else ""
            # A key going down with a character; or Alt going up with one: a character no key makes
            # comes as Alt, numpad digits without a character, and the character on Alt's release
            # [seen 2026-11-28: U+2603, and an emoji's two halves one after the other].
            if not ch or ch == "\0" or not (r.key.down or r.key.vk == 0x12):
                continue
            if 0xD800 <= ord(ch) < 0xDC00:                        # the first half of a pair
                high = ch
                continue
            if high is not None:
                ch, high = (high + ch).encode("utf-16-le", "surrogatepass").decode("utf-16-le"), None
            for _ in range(max(1, r.key.repeat)):
                command(ch, code)


KEYS_FD = None                       # stage 4b-D: SCDASH_STANDIN_KEYS, opened on the first key
LINK = "https://example.invalid/scdash-test-link"   # stage 4b-D's fix round: the "L" key's link (a reserved name)


def log_key(ch):
    global KEYS_FD
    path = os.environ.get("SCDASH_STANDIN_KEYS")
    if not path:
        return
    if KEYS_FD is None:
        KEYS_FD = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0))
    os.write(KEYS_FD, (ch.encode("utf-8", "surrogatepass").hex() + "\n").encode("ascii"))


def command(ch, code):
    log_key(ch)
    if ch == "Q":                                  # stage 4b-D: a question to the terminal
        say("\x1b]4;1;?\x07ASKED")
    elif ch == "B":                                # stage 4b-D: bracketed paste on
        say("\x1b[?2004hBRACKETED")
    elif ch == "L":                                # stage 4b-D's fix round: a link (OSC 8) to an https address
        say("\x1b]8;;%s\x1b\\LINKHERE\x1b]8;;\x1b\\ LINKED" % LINK)
    elif ch == "F":
        for i in range(5000):
            say("\x1b[3%dmline %05d\x1b[0m %s" % (i % 7 + 1, i, "x" * 50))
        say("FLOODDONE")
    elif ch == "K":
        attached = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        detached = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                    creationflags=subprocess.DETACHED_PROCESS, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        say("KIDS %d %d" % (attached.pid, detached.pid))
    elif ch == "X":
        say("BYE %.3f" % time.time())
        sys.exit(code)
    else:
        say("KEY " + ch.encode("utf-8", "surrogatepass").hex())


def screen_bytes(path):
    """The bytes the `screen` mode prints for the file at `path`: its lines, each ended with CR LF
    (a line feed alone moves the cursor down without going back to the start of the row), the last
    line ended too. b"" when there is no file to read."""
    if not path:
        return b""
    try:
        data = open(path, "rb").read()
    except OSError:
        return b""
    lines = data.replace(b"\r\n", b"\n").split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    return b"".join(ln + b"\r\n" for ln in lines)


def screen():
    data = screen_bytes(os.environ.get("SCDASH_STANDIN_SCREEN"))
    if data:
        with lock:
            sys.stdout.buffer.write(data)
            sys.stdout.flush()
    while True:
        time.sleep(60)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "raw"
    code = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].lstrip("-").isdigit() else None
    if mode == "silent":
        while True:
            time.sleep(60)
    if mode == "screen":
        screen()
    hello(mode)
    if mode == "exit":
        sys.exit(3 if code is None else code)
    if mode == "cooked":
        say("COOKED")
        say("READY")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            say("INTERRUPTED")
            sys.exit(9)
    if mode == "deaf":
        say("DEAF")
        say("READY")
        while True:
            time.sleep(60)
    raw(7 if code is None else code)


if __name__ == "__main__":
    main()
