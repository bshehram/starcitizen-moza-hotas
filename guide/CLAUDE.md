# `guide/`: working notes for Claude

SC Guide, the game's knowledge base with the user's own record. The human-facing page is
[`README.md`](README.md), which links only to other README files (the repo's docs convention).

- **Where the working notes are:** [`../tools/CLAUDE.md`](../tools/CLAUDE.md), in the entries for
  `guide/app/` (the app's rules and its tests), `guide.py` with `scguide/` (the pipeline: game tables,
  store, compile, patch day) and `guide_window.py` (the window, the shortcuts, the icon).
- **`app/` is tracked, `data/` never is.** `guide/data/` holds tables made from CIG's files, community
  snapshots and the user's own record (`data/user/`). None of it goes into git, a README, a picture or a
  test.
- **Never edit `data/app/` by hand.** `python tools/guide.py build` writes it, after a change in
  `data/user/`; `python tools/guide.py check` says what is stale.
- **Pictures for the README** come from the invented records in `tools/scguide_fixture/` alone, through
  `tools/guide_app_support.py`, never from `guide/data/`.
- **The README's figures** (blueprints, pieces of armor and clothing, build times) are 5.0's: read them
  again after a patch.
