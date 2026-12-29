# The how-to videos

Short videos that show how to set this up and use it, and what makes them. Each is made from a text file, its
storyboard: what is shown, the caption, and the words a computer voice says. When something changes, the storyboard is
changed and one command makes the video again.

| Video | Storyboard | What it shows |
| --- | --- | --- |
| [1. Setup](https://www.youtube.com/watch?v=DOIdTk7hS5g) (3:20) | `setup/storyboard.toml` | From the ZIP to the dashboard on the screen, filmed on a clean Windows |
| [2. SC Dashboard](https://www.youtube.com/watch?v=Yn58-8DC-t8) (2:45) | `dashboard/storyboard.toml` | What the dashboard shows while you play, and what you can press |
| [3. SC Guide](https://www.youtube.com/watch?v=zcAihwiTEnk) (2:35) | `guide/storyboard.toml` | One question followed to its answer: how do I get my own Karna rifle? |
| [4. The bindings](https://www.youtube.com/watch?v=Z76Kw1O0cKo) (2:58) | `bindings/storyboard.toml` | The stick and the throttle on the printable cards, and loading the profile in the game |
| [5. Force feedback](https://www.youtube.com/watch?v=_DNRww_3WU4) (2:49) | `ffb/storyboard.toml` | What you feel in a short flight, switching it on, and how strong it is |

All five are on YouTube since December 29, 2026, also as [one playlist](https://www.youtube.com/playlist?list=PLBovFVKs1wcY). The finished files are not in this repo: `out/` is
left out of git. `clips/` has the moving pictures the pages show; they are left out of the ZIP that GitHub makes.

## Make one

```powershell
python videos/make.py get-voice         # once: fetch the voice (about 1.5 GB, into %LOCALAPPDATA%\sc-howto-voice)
python videos/make.py setup             # film it, then make the video
python videos/make.py setup --again     # make it from the last take, after a change of words or captions
python videos/make.py setup --check     # only read the storyboard, and say how long the words are
python videos/make.py voices            # hear the voices this Windows has
```

What comes out, in `videos/out/setup/`: the video (`setup.mp4`), a moving picture without sound for the front page
(`setup.gif`), subtitles (`setup.srt`), the title, description and chapters for YouTube (`youtube.txt`), and a picture
of each step (`sheet.jpg`).

What you need: Windows 11 (with **Windows Sandbox** turned on for the setup video), Python 3.12 or newer with Pillow
(`python -m pip install pillow`), and **ffmpeg** (`winget install Gyan.FFmpeg`). The voice
is [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) by hexgrad (Apache License 2.0); it speaks on your PC, and nothing
is sent anywhere. `voice = "Microsoft Zira"` in a storyboard takes one of Windows' own instead. Filming takes about ten minutes. Leave the
Sandbox's window open and keep the mouse off it meanwhile; the other videos are filmed without a window. The game has to be closed: when it starts, the Sandbox closes.

## What is real in them

- The dashboard's video is the dashboard itself, run on an invented session (`dashboard/session.py`): nobody's name, balance or
  places. The flight is filmed at its own speed and shown six times faster; what the hand presses is shown as it was. The screen with the stars
  is a drawing. It needs Microsoft Edge, which nobody sees, the game closed, and the game's folder in `SCDASH_LIVE` for the list of the game's actions.

- SC Guide's video is the guide itself, built from the installed game's own tables (`python tools/guide.py kb build` once, with
  the game closed). The Start menu, Setup's window and the game behind it are drawings.
- The bindings' cards and the plain boxes are drawn when the video is cut; the game's *Load* window is a real picture of it.
- The force feedback video's stick and ship are drawings: the stick moves as the program's own effects would move it, enlarged and
  five times slower. Its dashboard settings are filmed, with example data.
- The setup video is filmed in Windows Sandbox, a throwaway Windows with nothing of anybody's in it. The mouse and the
  keys are a script's; what they do, and what the setup answers, happens as it would for you. (There the window's title starts with *Administrator*; yours will not.)
- The long wait is shown faster, with a clock of the real time, and the voice says how long it took in that take.
- The letters in the setup's window are larger than on your PC, and the desktop is plain.
- The game in it is an empty folder. The pictures of a busy dashboard are the ones of
  [the dashboard guide](../dashboard/README.md), with example data, and the video says so.
