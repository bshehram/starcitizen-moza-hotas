# `cards/` — working notes for Claude

Generated printable cheat sheets (PNG + editable SVG), one per device. The human-facing
description, the print settings, and what each card stacks are in [`README.md`](README.md); this
file is the working guidance for editing these files.

## What you need to know

- **These four files are generated — never hand-edit them.** Rebuild with `python tools/regen_cards.py`
  (run from the project root, on any OS); it overwrites all four. See [`../tools/AGENTS.md`](../tools/AGENTS.md).
- **Source of truth is [`../MOZA.xml`](../MOZA.xml), not these cards.** The function text comes
  from binding tables hand-maintained inside `regen_cards.py`, so when a binding changes you must
  edit **both** the XML and the matching row in the script, then re-run it. Since 2026-11-28 the
  generator and `dashboard/tests/test_rig.py` check that every bound input has a row, every row
  names a bound input and the actions bound to it, and the test fails when these files no longer
  say what the tables say (it reads every `<text>` of the SVGs). Nothing checks that the wording
  describes its action well. This is the most common way the cards drift — see
  [`../AGENTS.md` §8.3](../AGENTS.md).
- **Button numbers ride along inside the diagram art** in [`../diagrams/`](../diagrams/AGENTS.md);
  the generator never places a number by hand.

## Where the detail lives

- Build pipeline, layout knobs, and the headless-render gotchas: [`../AGENTS.md` §8](../AGENTS.md)
  and [`../tools/AGENTS.md`](../tools/AGENTS.md).
- The binding meanings behind the table text: [`../AGENTS.md` §4](../AGENTS.md).
