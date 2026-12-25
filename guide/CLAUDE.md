# `guide/`: working notes for Claude

SC Guide, the game's knowledge base with the user's own record. The human-facing page is
[`README.md`](README.md), which links only to other README files (the repo's docs convention).

- **Where the working notes are:** [`../tools/CLAUDE.md`](../tools/CLAUDE.md), in the entries for
  `guide/app/` (the app's rules and its tests), `guide.py` with `scguide/` (the pipeline: game tables,
  store, compile, patch day) and `guide_window.py` (the window, the shortcuts, the icon).
- **`app/` is tracked, `data/` never is.** `guide/data/` holds tables made from CIG's files, community
  snapshots and the user's own record (`data/user/`). None of it goes into git, a README or a test. A
  picture may show the game tables, never the rest (below).
- **Never edit `data/app/` by hand.** `python tools/guide.py build` writes it, after a change in
  `data/user/`; `python tools/guide.py check` says what is stale.
- **The pictures in `screenshots/`** (`blueprint.png`, `search.png`, here and on the front page) show the
  installed game's own tables and nothing else: the fixture's three invented records looked empty (T1157,
  T1159). `python guide/screenshots/capture.py --out <a folder outside the repo> [--install]` makes them, with
  the game closed: it builds the guide in a temporary folder from a copy of `data/game/live/`, takes both
  shots and re-encodes them. From a worktree, name the main checkout's tables with `--game`.
  - **Never in one:** the user's record (`data/user/`), a community layer (`data/ref/`), or a name or figure from
    UEX, SCMDB, sc-trade.tools or SC CargoDeck. The script never opens the first two. The third would come in
    through the tables shared with the dashboard, so `shops.json` and `refineries.json` go in empty, and every
    entry marked `ref`, `seen` or `user` is left out, with `ships.json`'s fleet. It then checks the built guide
    for all three and each page's whole text for personal values: a hit stops the run and nothing is installed.
  - **Then by eye:** open each picture at full size and read it, and run the repo scan of
    [`../dashboard/screenshots/CLAUDE.md`](../dashboard/screenshots/CLAUDE.md), *The privacy procedure*.
  - They name their patch in the caption: after a big patch take them again, and change the captions here and
    on the front page. A picture shows "?" for the day of the last session, as it does for anybody without a
    record.
- **The README's figures** (blueprints, pieces of armor and clothing, build times) are 5.0's: read them
  again after a patch.
