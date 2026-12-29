# `videos/`: working notes

The how-to videos and the kit that makes them (task T1211, 2026-12-28, the user's decisions of that day: captions on the
screen and a computer voice; YouTube and a silent moving picture on the front page). Five are planned: 1 setup, 2 the
dashboard, 3 SC Guide, 4 the bindings and cards, 5 force feedback. What each command does is in [`README.md`](README.md)
and at the top of `make.py`.

| File | What it does |
| --- | --- |
| `make.py` | The one command. Order: words, take, words again (now `{minutes}` is known), cut, clip, YouTube's text. |
| `kit/story.py` | Reads and checks a storyboard. Its keys are explained at the top of `setup/storyboard.toml`. |
| `kit/voice.py` | The words. A line is made once and kept in `out/voice/` under a hash of its words. |
| `kit/kokoro_say.py`, `kokoro.txt` | Kokoro's voice `af_heart` (the user's pick, 2026-12-28, over Windows' three), in a Python of its own in `%LOCALAPPDATA%/sc-howto-voice` (it holds `.xml` files, and the game lists every `.xml` under the mappings folder as a control profile): every package pinned, the model by revision, offline after `get-voice`. |
| `kit/voice.ps1` | Windows' own OneCore voices, for a storyboard whose voice starts with "Microsoft". |
| `kit/film.py` | Makes the take's folder and runs the Sandbox, with the code of [`../tools/install_fixture/sandbox/start.py`](../tools/install_fixture/sandbox/start.py): one at a time, never while the game runs, closed when the game starts. |
| `kit/film.ps1` | Runs inside the Sandbox: mouse, clicks, keys, the recording, and `marks.jsonl`. |
| `kit/page.py` | Films the dashboard's page (`film = "page"`): a set is `capture.py`'s scene (a service of its own, a stand-in game and telemetry), the browser starts through `tools/headless.py`, and the camera keeps each picture that differs. |
| `kit/desk.py` | The drawn desk: a screen with stars for the game, and the filmed page upright, flat or as a window. |
| `dashboard/session.py` | Video 2's invented session: the log's lines, the sets, and a `do_` function for each thing a step does. |
| `kit/cut.py` | Take and words into the video, picture by picture with Pillow. |
| `<video>/storyboard.toml`, `youtube.txt` | The video itself: change these first. |

## What to know before you change something

- **A new action** for a storyboard is a function `Do-Name` in `film.ps1`; `do = "name"` calls it. `story.py` reads the
  names from there, so a wrong one stops before anything is filmed.
- **The installer's questions are not written here.** `film.ps1` takes `drive.ps1`'s functions and `runs.json`'s questions, so a
  changed question is mended there, once, with its test.
- **Clicks are real ones** (`SendInput`, at a place UI Automation gives), so the filmed windows behave as they do for a
  person. The installer's window gets its keys through the console, whatever has the focus.
- **The pointer is not in the take.** `film.ps1` writes down where it is, and `cut.py` draws a large one with a ring at each click.
- **Times:** ffmpeg records with `-copyts`, so the take's times and the marks' are the same clock.
- **The filmed screen** is `film.SCREEN`, the size of the picture above the caption. `film.py` sizes the Sandbox's own window
  and Windows in it takes the size over. `CONSOLE` sets the letters of the installer's window, through that Windows' own settings.
- **A word the voice gets wrong:** `out/voice/sounds.txt` has the sounds of the lines made last. Respell it under `[sounds]` in the
  storyboard, as it sounds or as `[word](/sounds/)`; the caption and the subtitles keep the right spelling.
- **The installer's window** is shown as wide as it is, down to the line it writes in (`view = "console"`), or from its top.
- **winget** comes as packages, by `drive.ps1`'s `Add-Winget`: GitHub's API refused after about ten takes in an hour.
- **A page's film** draws about once a second, so a flight is filmed six times longer and shown six times faster (`fast = true`, `page.FASTER`).
  `--only travel,mining` films and cuts those scenes alone. A set takes under a minute to open. `film.look()` says what fills the picture, and the camera goes there in one soft move (`cut.Glide`).
  A function `before_<name>` in `session.py` runs before the step begins, off the film. A new set begins with a soft change.
- **The page's words are checked** at the end of each step against the names and ids of this PC's own game logs (`capture.Privacy`): one hit stops the take.
- **The Start menu's All** is set to its List view before the film starts: a script's mouse could not switch it.
- **A step's length** is its words or its action, whichever is longer. Waits without any movement are cut to 1.2 seconds;
  `fast = true` runs the whole step at the speed that fits the words, with a clock of the real time.
- **Never map the game's `LIVE` folder into the Sandbox** (the lead's word, 2026-12-28): it holds the launcher's login files,
  and the Sandbox is online. So SC Guide, which reads `Data.p4k`, is named in words and shown in a picture.
- **Nothing that was not seen is promised.** The Sandbox asks no administrator question, so that sentence says "if". A blue
  "Windows protected your PC" box was not seen either: the small line about it is a question.
- **Two PowerShell files,** though the repo's tools are Python: `film.ps1` runs in a Windows that has no Python yet, and
  `voice.ps1` reaches Windows' voices without a package. Both are for Windows PowerShell 5.1, plain ASCII.

Tests: `python videos/test_videos.py` (nothing is filmed or spoken; a few seconds).
