# `dashboard/screenshots/` — working notes for Claude

The two READMEs' screenshots (`<id>.png`), the manifest that the script and the test both read
(`shots.json`), and `capture.py`, which makes the images: `python dashboard/screenshots/capture.py --list`
(its docstring has the whole of how). The human page is [`README.md`](README.md). The manifest's fields,
the steps, the privacy procedure and every trap are in `notes/capturing.md`.

## Rules

- **Privacy, on every image, before `--install`:** the page's text check (`capture.py` runs it: one hit, no image, exit 1), the PNG's chunks (IHDR, PLTE, IDAT and IEND only), every image opened at full size and read by eye (nothing else sees text inside pixels), the repo scan, then `test_privacy.py` and `test_screenshots.py`. The five steps are in `notes/capturing.md`, "The privacy procedure".
- **No real session's name, time or path in a tracked file here.** A slot is a kind of moment; the session and the minute go on the command line and in a lead's notes. The README's example times are invented: the test cannot catch a bare time.
- **Never a player's own plan.** The shots use the invented `plan.screens.json`, and the fleet and the prices are the tests' fixtures on purpose: a shot does not change with the user's fleet or the day's prices.
- **Capture `main`'s page, with nothing uncommitted.** A scene runs the service and the page of the checkout `capture.py` sits in, so another crew's unfinished files would show: use an export or a worktree at `main`, with `SCDASH_LIVE` set.
- **Not while the game runs:** `capture.py` stops before every scene while `StarCitizen.exe` runs (a scene runs a service, a browser and, for one shot, a `Data.p4k` read).
- **The browser comes through `../../tools/headless.py`,** by way of `../tests/test_page_browser.py`: never start one another way.
- **A file's name is its link:** the READMEs link `<id>.png`, so renaming one breaks them.
- **"staged" is in the caption** of every shot with something staged, and no "real session" in a sample's.
- **Recapture with `--only`** the ids a change touches, the whole set only when the look itself changes: the clock in an image is the capture's own, so every recapture rewrites the file. Compare a new image with the installed one before `--install`.
- **The privacy scan from a worktree is blind** unless `PRIVSCAN_LIVE` names the game's LIVE folder: read its "logs read" line.

## Index

| Open | When | Holds |
| --- | --- | --- |
| `notes/capturing.md` | before a capture run, a new shot or step, or a change to `shots.json` | the files, "The manifest", "Steps", "Plan times", "Slots", "The privacy procedure", "Traps" |
