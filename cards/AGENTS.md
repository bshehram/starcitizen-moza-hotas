# `cards/`: the printable button cards

Two cheat sheets, a PNG and its SVG each: one for `js1`, one for `js2`. For people, with the print settings: [`README.md`](README.md).

- **Generated: never edit the four files.** `python tools/regen_cards.py`, from the repo root, writes all four.
- **`MOZA.xml` is the source of truth, not the cards.** Their wording comes from tables kept by hand inside `tools/regen_cards.py`: a binding change is an edit to the XML and to its row there, then a run. The generator and `dashboard/tests/test_rig.py` refuse a row that does not match the profile, and the test fails when the SVGs no longer say what the tables say. Nothing checks that the wording describes its action well.
- **The button numbers are part of MOZA's art** in [`../diagrams/`](../diagrams/AGENTS.md): no number is placed by hand.

Every step after a binding change, the layout knobs and the render's traps: `../reference/CARDS-AND-RIG.md` (root §8). What each binding is: `../reference/BINDINGS.md`.
