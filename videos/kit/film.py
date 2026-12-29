"""Films a storyboard in Windows Sandbox: makes the take's folder, starts the Sandbox, waits for film.ps1, closes it.

The rules of the installer's own runs hold here too, because their code is used: one Sandbox at a time, nothing starts
while the game runs, and the Sandbox closes when the game does start (tools/install_fixture/sandbox/start.py).
"""
import ctypes
import ctypes.wintypes
import datetime
import json
import shutil
import sys
import threading
import time
from pathlib import Path

from story import OUT, REPO, Wrong

SANDBOX = REPO / "tools" / "install_fixture" / "sandbox"
sys.path.insert(0, str(SANDBOX))
import start  # noqa: E402

HERE = Path(__file__).resolve().parent
SCREEN = (1920, 904)             # the filmed Windows' screen: the picture above the caption, dot for dot
HEADER = 33                      # the line with a menu that the Sandbox's window has inside its own frame
CONSOLE = {"font": 32, "columns": 88, "rows": 25}
MINUTES = 100


def prepare(name, story, spoken, branch):
    folder = OUT / name / "takes" / datetime.datetime.now().strftime("%m%d-%H%M%S")
    goes_in, comes_out = folder / "in", folder / "out"
    goes_in.mkdir(parents=True)
    comes_out.mkdir()
    for file in (HERE / "film.ps1", SANDBOX / "drive.ps1", SANDBOX / "runs.json"):
        shutil.copyfile(file, goes_in / file.name)
    shutil.copytree(SANDBOX.parent / "live", goes_in / "live")
    page = "https://" + story["page"]
    steps = [{"id": step["id"], "do": step["do"], "with": step.get("with"), "seconds": round(spoken[step["id"]] + 0.35, 2)}
             for step in story["steps"] if "do" in step]
    (goes_in / "film.json").write_text(json.dumps({
        "page": page + ("" if branch == "main" else "/tree/" + branch) + "#quick-start",
        "screen": SCREEN, "console": CONSOLE, "steps": steps}, indent=1), encoding="utf-8")
    camera = shutil.which("ffmpeg")
    if not camera:
        raise Wrong("ffmpeg is not here. README.md says how to get it.")
    text = (SANDBOX / "installer.wsb").read_text(encoding="utf-8")
    text = text[text.index("<Configuration>"):].replace("drive.ps1", "film.ps1").replace(
        "</MappedFolders>", "<MappedFolder><HostFolder>{ffmpeg}</HostFolder><SandboxFolder>C:\\SandboxTools</SandboxFolder>"
        "<ReadOnly>true</ReadOnly></MappedFolder></MappedFolders>")
    for mark, path in (("{in}", goes_in), ("{out}", comes_out), ("{ffmpeg}", Path(camera).resolve().parent)):
        text = text.replace(mark, str(path).replace("&", "&amp;"))
    (folder / "run.wsb").write_text(text, encoding="utf-8")
    return folder


def size_window(size, minutes=3):
    """Makes the Sandbox's own window as large as the filmed screen: the Windows in it takes that size over."""
    user = ctypes.windll.user32
    user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    end = time.monotonic() + minutes * 60
    while time.monotonic() < end:
        window = user.FindWindowW(None, "Windows Sandbox")
        if window:
            inner, outer = ctypes.wintypes.RECT(), ctypes.wintypes.RECT()
            user.GetClientRect(window, ctypes.byref(inner))
            user.GetWindowRect(window, ctypes.byref(outer))
            wide = size[0] + (outer.right - outer.left) - inner.right
            high = size[1] + HEADER + (outer.bottom - outer.top) - inner.bottom
            if (inner.right, inner.bottom) != (size[0], size[1] + HEADER):
                user.SetWindowPos(window, None, 0, 0, wide, high, 0x0002 | 0x0004 | 0x0010)     # stay put, stay behind
        time.sleep(2)


def film(name, story, spoken, branch):
    """A take: its `out` folder with take.mkv and marks.jsonl."""
    try:
        for _ in range(30):                  # the last take's Sandbox needs a moment to be gone
            if not start.running(start.WINDOWS_OF_IT):
                break
            time.sleep(2)
        start.ready()
        folder = prepare(name, story, spoken, branch)
        print("Filming. Leave the Sandbox's window open and keep the mouse off it. The take: %s" % folder)
        threading.Thread(target=size_window, args=(SCREEN,), daemon=True).start()
        why = start.run_it(folder, MINUTES)
    except start.CannotRun as stop:
        raise Wrong(str(stop)) from None
    done = folder / "out" / "done.json"
    fault = why or json.loads(done.read_text(encoding="utf-8-sig")).get("fault", "")
    if fault:
        raise Wrong("The take was not finished: %s\nWhat there is: %s" % (fault, folder / "out"))
    return folder / "out"
