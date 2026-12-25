# SC Dashboard screenshots

The pictures of the SC Dashboard that the dashboard's guide ([`../README.md`](../README.md)) and
the project's README ([`../../README.md`](../../README.md)) show. Every one of them is made by a
script in this folder, so they can be made again when the page changes.

## What they are

- **29 images**, PNG with 256 colors (small, and sharp enough for text). Most are a full page in
  portrait, 1080 x 1920, the way the dashboard runs on a side monitor turned on its side; three
  are landscape, 1920 x 1080; three are strips cut out of a page (the ship band, the alerts, the
  no-connection banner); two are a window alone (force feedback's *Strength and effects*, whole and
  its top).
- **Real or staged.** `shots.json` lists every image with a caption that says which it is.
  - *Real*: a game log of the author's own play, replayed through the dashboard up to a chosen
    moment. The plan beside it (`plan.screens.json`) is invented, to fit the places in those
    sessions.
  - *Staged*: a sample log from the dashboard's tests (an invented session), or something added to a
    real session: the ship band's readings, the MODE word, force feedback playing with invented
    settings (`ffb.screens.json`), the text in the Claude panel (`terminal-screen.txt`, an invented
    exchange), a click or a typed search, a quick timer, or the service stopped on purpose.
- **The clock** in each image shows the moment it was made, not the moment it was played: the
  dashboard replays a log as if it were happening now.

## Making them again

You need Windows, Microsoft Edge, Python 3.12 or newer with the packages in
`tools/requirements.txt` (Pillow is the one this needs), and Star Citizen installed and **closed**:
the script stops when the game is running. The shots of real sessions need logs of your own (the
game keeps them in its `logbackups` folder).

From the project's root folder:

```sh
python dashboard/screenshots/capture.py --list                 # the shots, and the session slot each needs
python dashboard/screenshots/capture.py --find "<session>"     # when each view shows in it: pick a minute
python dashboard/screenshots/capture.py --session "mining=<session>@<time>" --session "travel=<session>@<time>" ... --out <folder>
python dashboard/screenshots/capture.py --install --out <folder>   # copies the checked images here
```

`capture.py` starts its browser the way the dashboard's tests do, with a prepared profile that keeps it from trying a blank-password Windows sign-in (on 2026-12-05 unprepared test browsers locked the user's account). It refuses to start its browser when `SCDASH_BROWSER_TESTS` is set to any value but empty or `1`, the setting that switches the real-browser tests off.

- `<session>` is a piece of a session's name as the game names its logs (the date and the start
  time, for example), or a log's path. `<time>` is the moment to cut that log at, in the log's own
  time (UTC), as `--find` prints it, such as `2026-01-31T18:45:00Z`. `<folder>` is any folder
  outside the repo; without `--out` a new temporary folder is used.
- A **slot** is a kind of moment a shot needs (`mining`, `travel`, `refinery`, `preflight`, `now`,
  `selling`); `shots.json` describes each. Give one `--session` per slot.
- `--only <id>,<id>` makes (or installs) just those shots. Every image carries the clock of the
  moment it was made, so making one again changes its file: make again only the ones a change
  touched.
- Each shot starts a dashboard of its own in a temporary folder, on a free port, with a stand-in
  for the game; it never touches your running dashboard, its settings or your plan, nor the force
  feedback service or its settings.
- With the repo anywhere but inside the game folder, set the `SCDASH_LIVE` variable to your `LIVE`
  folder first (`$env:SCDASH_LIVE = "<your LIVE folder>"` in PowerShell). The privacy check below
  learns the names to look for from the game's logs, and finds them only from the repo's place or
  through that variable (`--live` is not enough for it); without them the script makes nothing,
  rather than check blind.

## The privacy check, in plain words

These images are published, so nothing about the player may be in them.

- Before an image is kept, every word on the page (and every tooltip, and the Claude panel's text)
  is checked against the names and ids the script learns from your own game logs: your handle,
  other players' names, account and session ids, server names and addresses, your Windows user and
  PC names. One match and that image is not made.
- The image file holds pixels and nothing else: no text, time, color profile or camera data.
- Every image is looked at by eye, at full size, before it is installed.
- The names and times of your sessions are given on the command line only: no file in the repo
  holds them. A test fails if a session's name turns up in one of this folder's files; it cannot
  tell a session's time from any other time, so the sessions' times are never written down here
  (the times in `plan.screens.json` are invented).
- The dashboard's tests check this folder too: the images against `shots.json` (sizes, sizes on
  disk, nothing but pixels), and the folder's files for anything personal.
