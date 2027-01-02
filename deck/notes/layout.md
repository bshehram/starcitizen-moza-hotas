# `deck/layout.py` and `layout.json`

The three kinds of cell, why `goto`, the requirements, `remove` and `undo`.

Moved word for word out of the always-loaded notes of `deck/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `deck/`; only the targets of relative links were rewritten for this folder.

## What the folder is, where it stands, and the rules in full

Two pages of our own, PIPS (power) and CAM (camera), in the StarDeck profile of the user's Stream Deck + XL, and the
plugin their keys belong to. The user's page is [`README.md`](../README.md). Asked for and chosen by the user on 2027-01-01
(the CAM page with the zoom on dial 5, pips on keys and dials, a plugin of our own, key look A); plan T1249, git-ignored:
`.claude/scbot/notes/T1249/PLAN.md` (the grids in its section 5, what only a press can prove in section 9).

**Where it stands (2027-01-01):** built, reviewed (T1254) and **installed on the user's deck at 11:55 AM**: after the app's start the
profile still held every cell as written (`check` exit 0, 11 pages), and the app's log has the plugin connected and ready **[seen]**.
**Not pressed yet,** on the deck or in the game. What is open is at the end.

## Rules

- **The MOZA rig is primary, the deck secondary** (the user, root [`../AGENTS.md`](../../AGENTS.md)); nothing moves off the rig for it, and
  `MOZA.xml` is not touched.
- **Ask the user before every `apply`, `undo`, `remove` or plugin install on the real deck:** the Stream Deck app has to be closed and
  started again, with the game closed. The app has no quit switch: it was asked to close through Windows' Restart Manager
  (`.claude/scbot/notes/T1249/sd_quit.py`), and started again through Explorer with `--runinbk`, as at sign-in.
- **Never StarDeck's own folder, its settings or the user's other profiles.** A clash with a StarDeck key is fixed on the rig's side
  (the LAMP story, `../reference/ISSUES.md` item 42).
- **No picture of CIG's here.** StarDeck's cells are copied from the user's own profile at apply time and never stored in
  the repo; the pictures in `plugin/sdPlugin/imgs/` and `imgs/` are ours, drawn by task T1251 (sources and `make.py` in
  `dashboard/data/design/deck/`, git-ignored; `stardeck/` in there is CIG's art and stays unpublished).
- **The repo is public:** the profile holds the deck's device id. No output, test or file here may; backups go to `deck/data/`
  (git-ignored). No `.xml` file under `deck/`.

## `layout.py` and `layout.json`

`python deck/layout.py check | apply | undo | remove`; exit 0 matches or done, 10 `check` found something to write, 2 refused and
nothing written, 1 failed. `--profiles-dir` with `--plugins-dir` works on a copy of the app's folders.

- **A cell is one of three:** `stroke` (our plugin, its settings as written), `copy` (one of the user's own StarDeck cells, as it is
  then, with `set` for changed fields and `no_press` to drop its press), `goto` (the app's own "Go to Page",
  with a 144 x 144 PNG from `imgs/`). A new cell is data only.
- **Why `goto` and not StarDeck's tab:** StarDeck 1.0.0's `page-nav` opens no page past its nine; 10 and 11 land on Scanning
  **[seen, CIG's deckview]**. `com.elgato.streamdeck.page.goto` counts from 1 **[seen, Elgato's packaged Galleon
  profile]**; the number is worked out at apply time. StarDeck 1.1.0 (a beta on 2026-12-28, skipped by the user) opens added
  pages: when it is stable, check that both pages still work.
- **Requirements L-R1 to L-R8** (plan section 6), each with a test of its name. `apply` builds the changed profile as a whole
  beside the old one, checks it, then swaps the folders with two renames. A run killed between the two leaves the
  profile missing until `undo`.
- **`remove` takes out everything of ours** and nothing else: the two pages, and by their ids every cell this tool ever wrote, one
  an older layout named or the user moved included. It refuses when someone else's key sits on our pages. This is the way out;
  `undo` is one step back, so after a second `apply` it gives back a profile that still has our pages.
- **`undo` takes the newest backup** (passing over one with a damaged record, by name) and keeps the profile it replaces in `deck/data/undone/`. An older one is copied by hand.
- **A cell taken out of `layout.json`** stays on the deck until it is cleared in the app or by `remove`; `check` names it. One of our keys
  dragged to another place by hand is written again in its old place by the next `apply`, and then stands twice.
- Tests: `python deck/test_layout.py` (47, about 15 s, on `fixture/`, an invented profile).
