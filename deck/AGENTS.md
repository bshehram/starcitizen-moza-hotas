# `deck/`: working notes

Two pages of our own, PIPS (power) and CAM (camera), in the StarDeck profile of the user's Stream Deck + XL,
and the plugin their keys belong to (SC Keys, in Rust). `python deck/layout.py check | apply | undo | remove`
writes the pages into the deck's profile and takes them out; `python deck/plugin/package.py` builds the plugin.
The user's page is [`README.md`](README.md); the plan is `.claude/scbot/notes/T1249/PLAN.md` (git-ignored).

**Where it stands:** built, reviewed and installed on the user's deck on 2027-01-01 (`check` exit 0, the plugin
connected and ready **[seen]**). **Not pressed yet,** on the deck or in the game: what a first press has to
show is "Open" in the plugin's notes.

## Rules

- **The MOZA rig is primary, the deck secondary** (the user): nothing moves off the rig for it, and `MOZA.xml`
  is not touched.
- **Ask the user before every `apply`, `undo`, `remove` or plugin install on the real deck:** the Stream Deck
  app has to be closed and started again, with the game closed.
- **Never StarDeck's own folder, its settings or the user's other profiles.** A clash with a StarDeck key is
  fixed on the rig's side.
- **No picture of CIG's here.** StarDeck's cells are copied from the user's own profile at apply time and never
  stored in the repo; the pictures in `imgs/` and `plugin/sdPlugin/imgs/` are ours.
- **The repo is public, and the profile holds the deck's device id:** no output, test or file here may.
  Backups go to `deck/data/` (git-ignored). No `.xml` file under `deck/`.
- **The plugin must never** have F4 and an Alt key down together (Alt + F4 closes the game), leave a key down,
  or press a key while another window is in front. Don't loosen a check of these.
- **The real key sender is behind the cargo feature `real-keys`,** which only `package.py` turns on: tests
  press nothing.

## Index

| Open | When |
| --- | --- |
| [notes/layout.md](notes/layout.md) | Before you change `layout.py` or `layout.json`: the exit codes, the three kinds of cell, why `goto`, requirements L-R1 to L-R8, what `remove` and `undo` do, a cell taken out of the file |
| [notes/plugin.md](notes/plugin.md) | Before you change the plugin: "What it must never do", "Two limits it cannot lift", its settings and modes, what it cannot show or move, its tests, crates and package; and "Open", what is still to be seen |

Tests: `python deck/test_layout.py` (on an invented profile) and
`cargo test --locked --manifest-path deck/plugin/Cargo.toml`.
