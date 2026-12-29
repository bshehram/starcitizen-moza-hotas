# The installer on a clean Windows: how to run it

1. **Before:** the game is closed, Windows Sandbox is turned on, and the branch is pushed to GitHub (the run downloads its ZIP from there).
2. **Start** one run at a time: `python tools/install_fixture/sandbox/start.py a --out <a folder outside the repo>`, then `c`, `b` and `d` (at most about 25, 45, 200 and 200 minutes). It starts the Sandbox, waits, closes it and prints the result.
3. **Meanwhile** leave the Sandbox's window open and do not minimize it: it answers itself, and its pictures and its button presses need the window. Do not start the game: the script then closes the Sandbox.
4. **Read** the printed list: each step with its time, exit code and picture, then `held` or `FAILED` for each thing that had to come out. `start.py --read <the run's folder>` prints it again; exit code 0 means everything held.
5. **Look** in the run's `out` folder: `NN-*.png` (each prompt before it was answered), `a1.txt` and the like (all that the installer's window showed), `steps.jsonl`, `*-listing.txt` (what is left), `setup\logs` (the installer's own logs).

## What each run is

| Run | Windows | What it does |
| --- | --- | --- |
| `a` | as it is: no winget, no Python | Double-click. The sentence about winget has to come, and nothing may change. |
| `b` | winget added as packages from its release page | The dashboard, the Guide and the bridge, every tool from nothing. Then *Remove*, and the bridge again under a folder with a space, an `&` and a letter that is not English. |
| `c` | as it is, Python installed by hand from python.org | The ZIP unblocked first, the dashboard alone, then *Check*, *Repair*, *Remove*, and a list of what is left. |
| `d` | winget added | A No to the administrator question, Microsoft's build tools without their C++ parts, and the tools' words with no internet. |

The game's folder in each is `tools/install_fixture/live/`, invented and without `Data.p4k`, so the Guide is left out.

## What is not as on a person's PC

- Nobody can click in the Sandbox. `drive.ps1` presses Windows' buttons through UI Automation, and types into the installer's window through the console, where keys arrive as the keyboard's do.
- The administrator question (UAC) has a desktop of its own that no script can press or picture. For `b` and the later part of `d` the script tells the throwaway Windows to say yes by itself, and writes down that it did. The installer never does that.
- Smart App Control is switched off inside the Sandbox for `b`, `c` and `d` (never on your PC): with it, Python's installer alone took over ten minutes there.
- When Edge cannot be driven, the ZIP comes by a plain download and the browser's mark is written on it by the script; when *Extract All* cannot be driven, Explorer's copy out of the ZIP is used. The step says which it was.

`drive.ps1` refuses to run outside the Sandbox. Its logic is tested on any Windows PC, against stand-ins and with nothing started: `python tools/install_fixture/sandbox/test_sandbox.py`.
