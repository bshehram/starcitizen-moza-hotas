#!/usr/bin/env python3
"""Runs the installer in Windows Sandbox, the throwaway clean Windows, and says what came out. RUN.md has the steps.

    python tools/install_fixture/sandbox/start.py a --out DIR              start run a, wait for it, print its result
    python tools/install_fixture/sandbox/start.py a --out DIR --prepare    make the run's folder, start nothing
    python tools/install_fixture/sandbox/start.py --read DIR               print the result of a run's folder again

    --branch NAME   the branch whose ZIP is tried (default: installer); it must be on GitHub
    --repo ADDRESS  the repo's page (default: this repo's own `origin`)

It turns nothing on or off, and it starts nothing while the game runs or while another Sandbox is open. The run's
folder holds `in` (what the Sandbox reads), `out` (what it writes) and the filled-in `run.wsb`; it must be outside the
repo. Inside, `drive.ps1` does the work with the answers of `runs.json`.

Exit codes: 0 everything held, 1 something did not, 2 it could not run.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
GOES_IN = ("drive.ps1", "runs.json")
SANDBOX = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsSandbox.exe"
GAME = "StarCitizen.exe"
WINDOWS_OF_IT = ("WindowsSandbox.exe", "WindowsSandboxClient.exe", "WindowsSandboxRemoteSession.exe",
                 "WindowsSandboxServer.exe")
SLACK_MIN = 10                           # what starting and closing the Sandbox may take on top of a run's own time


class CannotRun(Exception):
    """The text says why, for the person at the keyboard."""


def output_of(args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def running(names, look=output_of):
    """The programs of `names` that run now."""
    listed = look(["tasklist", "/FO", "CSV", "/NH"]).lower()
    return [name for name in names if '"%s"' % name.lower() in listed]


def repo_page(look=output_of):
    page = look(["git", "-C", str(REPO), "remote", "get-url", "origin"]).strip()
    page = re.sub(r"\.git$", "", page)
    if not page.startswith("https://github.com/"):
        raise CannotRun("This repo's origin is no page on GitHub. Name one with --repo.")
    return page


def zip_of(page, branch):
    """The address GitHub gives a branch's ZIP at, and the name a browser saves it under."""
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", page) or not re.fullmatch(r"[\w./-]+", branch):
        raise CannotRun("--repo takes https://github.com/<owner>/<repo>, --branch a branch's name.")
    return ("%s/archive/refs/heads/%s.zip" % (page, branch),
            "%s-%s.zip" % (page.rsplit("/", 1)[1], branch.replace("/", "-")))


def inside(folder, parent):
    try:
        folder.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def prepare(run, out, page, branch, now=None):
    """Makes the run's folder and gives it back. Nothing is started."""
    if inside(out, REPO):
        raise CannotRun("--out has to be a folder outside the repo.")
    url, name = zip_of(page, branch)
    stamp = (now or datetime.datetime.now()).strftime("%m%d-%H%M%S")
    folder = out.resolve() / ("%s-%s" % (run, stamp))
    goes_in, comes_out = folder / "in", folder / "out"
    goes_in.mkdir(parents=True)
    comes_out.mkdir()
    for one in GOES_IN:
        shutil.copyfile(HERE / one, goes_in / one)
    shutil.copytree(HERE.parent / "live", goes_in / "live")
    (goes_in / "run.json").write_text(json.dumps({"run": run, "url": url, "zip": name}), encoding="utf-8")
    text = (HERE / "installer.wsb").read_text(encoding="utf-8")
    text = text[text.index("<Configuration>"):]
    for mark, path in (("{in}", goes_in), ("{out}", comes_out)):
        text = text.replace(mark, str(path).replace("&", "&amp;").replace("<", "&lt;"))
    (folder / "run.wsb").write_text(text, encoding="utf-8")
    return folder


def ready(look=output_of, sandbox=SANDBOX):
    """Stops with the reason when the Sandbox must not or cannot start now."""
    if running([GAME], look):
        raise CannotRun("Star Citizen is running. The Sandbox waits until it is closed.")
    if not sandbox.is_file():
        raise CannotRun("Windows Sandbox is not turned on here. Turning it on is the lead's step, not this script's.")
    if running(WINDOWS_OF_IT, look):
        raise CannotRun("A Windows Sandbox is open already. Close it first: this script stops only its own.")


def sandboxes(look=output_of):
    """The ids of the Sandboxes that run, as `wsb list` gives them (Windows 11 24H2 and newer)."""
    try:
        return set(re.findall(r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", look(["wsb", "list"])))
    except OSError:
        return set()


def run_it(folder, minutes, look=output_of, launch=subprocess.Popen, sleep=time.sleep, clock=time.monotonic,
           sandbox=SANDBOX):
    """Starts the Sandbox, waits for `done.json`, and closes the Sandbox it started. Returns why it ended early."""
    before = sandboxes(look)
    launch([str(sandbox), str(folder / "run.wsb")])
    end, why = clock() + (minutes + SLACK_MIN) * 60, ""
    while not (folder / "out" / "done.json").is_file():
        if running([GAME], look):
            why = "Star Citizen was started, so the Sandbox was closed"
            break
        if clock() > end:
            why = "it was not done after %d minutes" % (minutes + SLACK_MIN)
            break
        sleep(5)
    mine = sandboxes(look) - before
    for one in mine:
        look(["wsb", "stop", "--id", one])
    if not mine:
        print("Close the Sandbox's window by hand: `wsb list` did not name it.")
    return why


def told(folder):
    """The result of a run as lines, and whether everything held."""
    out = folder / "out"
    lines, good = [], False
    steps = out / "steps.jsonl"
    for line in steps.read_text(encoding="utf-8").splitlines() if steps.is_file() else []:
        one = json.loads(line)
        rest = {k: v for k, v in one.items() if k not in ("at", "name", "seconds", "ok") and v not in ("", None, [])}
        mark = " " if one.get("ok", True) else "!"
        took = "" if "seconds" not in one else "%d s" % one["seconds"]
        words = "; ".join(str(v) if k == "note" else "%s: %s" % (k, v) for k, v in rest.items())
        lines.append("%s %s  %-32s %7s  %s" % (mark, one["at"], one["name"], took, words))
    done = out / "done.json"
    if done.is_file():
        result = json.loads(done.read_text(encoding="utf-8"))
        good = result["ok"]
        lines.append("")
        lines += ["%s %s: %s" % ("held  " if c["ok"] else "FAILED", c["in"], c["what"]) for c in result["checks"]]
        lines.append("Run %s: %s, %s minutes%s" % (result["run"], "everything held" if good else "NOT everything held",
                                                   result["minutes"], ". " + result["fault"] if result["fault"] else ""))
    else:
        lines.append("The run did not end: there is no done.json.")
    lines.append("Pictures, texts and the installer's logs: %s" % out)
    return lines, good


def main(argv=None):
    p = argparse.ArgumentParser(description="Run the installer in Windows Sandbox.", allow_abbrev=False)
    runs = json.loads((HERE / "runs.json").read_text(encoding="utf-8"))["runs"]
    p.add_argument("run", nargs="?", choices=sorted(runs))
    p.add_argument("--out", type=Path)
    p.add_argument("--branch", default="installer")
    p.add_argument("--repo")
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--read", type=Path)
    args = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        folder, why = args.read, ""
        if not folder:
            if not args.run or not args.out:
                p.error("name a run and --out, or --read a run's folder")
            if not args.prepare:
                ready()
            folder = prepare(args.run, args.out, (args.repo or repo_page()).rstrip("/"), args.branch)
            print("Run %s: %s\nIts folder: %s" % (args.run, runs[args.run]["what"], folder))
            if args.prepare:
                return 0
            why = run_it(folder, runs[args.run]["minutes"])
        lines, good = told(folder)
        print("\n".join(lines + (["Ended early: " + why] if why else [])))
        return 0 if good and not why else 1
    except CannotRun as stop:
        print(stop, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
