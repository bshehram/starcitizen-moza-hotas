# `videos/`: working notes

The five how-to videos (setup, the dashboard, SC Guide, the bindings and cards, force feedback) and the kit
that makes them: `python videos/make.py <name>` films a video from `<name>/storyboard.toml` (Windows Sandbox
or a hidden browser), speaks it, cuts it; `--check` only reads the storyboard. What each command does is in
[`README.md`](README.md) and at the top of `make.py`. All five are on YouTube, linked from the READMEs.

## Rules

- **Never map the game's `LIVE` folder into the Sandbox:** it holds the launcher's login files, and the
  Sandbox is online.
- **Nothing that was not seen is promised:** what a film did not show is said with "if", or asked.
- **The page's words are checked** at the end of each step against the names and ids of this PC's own game
  logs (`capture.Privacy`): one hit stops the take.
- **A video made again is a new upload with a new link** (YouTube cannot swap a file). Search the repo for the
  old link, change it everywhere (the READMEs, every `youtube.txt`), and hand the user the texts to paste: they
  upload and publish. `test_videos.py` fails on a link the README's table does not have.
- **The installer's questions are not written here:** `film.ps1` takes `drive.ps1`'s functions and
  `runs.json`'s questions, so a changed question is mended there, once, with its test.
- **A film is a heavy run** (Windows Sandbox or a browser, real clicks through `SendInput`): never while the
  game runs.
- **`out/` is git-ignored** (takes, videos, the voice). `clips/` is tracked and left out of GitHub's ZIP: copy
  a clip again after a new cut.
- **Two PowerShell files, on purpose:** `film.ps1` runs in a Windows that has no Python yet, `voice.ps1`
  reaches Windows' voices without a package. Both Windows PowerShell 5.1, plain ASCII.
- **Video 5 says the AB6 is the one tested base;** two players have since reported an AB9 working. When it is
  made again, change its step `bases`.
- After a binding changes: `python videos/bindings/test_bindings.py`; after a game patch:
  `python videos/guide/test_guide.py`. When one fails, the video says something that is no longer so.

## Index

| Open | When |
| --- | --- |
| [notes/kit.md](notes/kit.md) | Before you change a storyboard, the kit or a video: every file's job (the table at its top), "On YouTube", and "What to know before you change something": a new action, the pointer, times, the voice, winget, a page's film, a drawn step, a machine of its own, a step's length |

Tests: `python videos/test_videos.py`, and `test_guide.py`, `test_bindings.py`, `test_ffb.py` in their folders.
