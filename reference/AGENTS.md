# `reference/`: the profile's reference files

The detail behind root [`AGENTS.md`](../AGENTS.md), one topic a file (its index says which to open when), the game's action catalog and the issue log. For people: [`README.md`](README.md).

- **The files that hold the root file's numbered sections** (`CLAUDE_PARTS` in `dashboard/tests/test_rig.py` lists them and reads them as one document) keep every heading as it is and get no `## ` or `### ` line above the moved text. `tools/regen_cards.py` quotes their sentences and [`ISSUES.md`](ISSUES.md)'s: change one only with its quote.
- **`BINDINGS.md` says what `MOZA.xml` says:** change its row with every binding change.
- **New text:** a finding or change is a numbered item at the end of `ISSUES.md`; what stays open, a line in `OPEN.md`; a load's result, an entry at the end of `LOADS.md`.
- **The catalog, `SC_KEYBINDS_DATABASE_v<version>.md`, is generated** (`python tools/gamedata.py catalog`, after a patch): never edit it. Its headings are the true actionmaps; its joystick column stays live on `js1` unless rebound or cleared.
- **`MOZA_BINDINGS.html` is written by hand:** edit it with a binding change.
- **`README.md` is the public list of what is flown:** a binding confirmed in a ship moves up, a new or moved one goes to *Not confirmed yet*, its counts follow.
- **`PERFORMANCE.md` names no part of the PC** (public repo). PC settings change only through the user's private system-refresh kit.
