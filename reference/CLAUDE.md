# `reference/` — working notes for Claude

Bulk reference material: the game-derived action catalog, a printable HTML binding sheet and the
binding issue log. The human-facing description is in [`README.md`](README.md); this file is the
working guidance for editing or relying on these files.

## What you need to know

- **`SC_KEYBINDS_DATABASE_v<version>.md` is generated and patch-specific.** Don't hand-edit it.
  Regenerate with `python tools/gamedata.py catalog` (from the project root) when a new SC patch
  ships; the tool rewrites the versioned file and deletes the old snapshot. See
  [`../tools/CLAUDE.md`](../tools/CLAUDE.md) and [`../CLAUDE.md` §7](../CLAUDE.md).
- **After a refresh, update the version stamp** referenced at the top of [`../CLAUDE.md`](../CLAUDE.md)
  (and its folder-layout block) if the version changed.
- **The catalog is authoritative for names, labels AND actionmaps.** It is built from the game's
  own `defaultProfile.xml`, so each `##` section heading is the real actionmap an action must be
  bound under, and the default-binding columns show what the game binds out of the box. (The old
  starbinder-sourced catalog grouped by a keyword *category* that was **not** the actionmap —
  that caveat no longer applies, but don't carry over an actionmap guess from older notes.)
- **Some action names appear in more than one actionmap** (`v_pitch`, `v_view_yaw`,
  `v_flightready`, `v_starmap` …) — once for ships, once for ground vehicles.
  A binding under `spaceship_*` does **not** cover the `vehicle_*` copy. (The door and port actions
  had the two copies in 4.10 and have one in 5.0, in `seat_general`, where MTQ toggle A's six are
  since 2026-12-18: [`ISSUES.md`](ISSUES.md) item 41.)
- **The joystick default column matters.** Those defaults apply to `js1` and stay live under
  `MOZA.xml` unless rebound or cleared — see the `GHOST` report from `gamedata.py check`.
- **`MOZA_BINDINGS.html` is hand-authored**, not script-generated. Edit it directly if you change
  bindings, the same way you'd update the cards.
- **[`ISSUES.md`](ISSUES.md) is the dated issue log** (items 1 to 31 were root
  [`../CLAUDE.md`](../CLAUDE.md) §6 until 2026-11-30; that section now lists the open items and
  points here). A Claude doc: it may link to `CLAUDE.md` files. New items go at the end, numbered
  on, and an open one also gets a line in root §6. Section numbers inside it are root
  `CLAUDE.md`'s. Some of its sentences are quoted by `STATUS` in `tools/regen_cards.py`
  (`'In': 'reference/ISSUES.md item N'`) and checked by `dashboard/tests/test_rig.py`: rewrite a
  quoted sentence only with its quote, then regenerate (root `CLAUDE.md` §8.3).

- **[`PERFORMANCE.md`](PERFORMANCE.md) is the frame-rate note** (2026-12-11): the measuring tools
  with their commands, how to read a capture, and the owner's rules for this work. It names no part
  of the PC: the parts, the settings and the power-off history stay in memory
  (`pc-performance-setup`, `pc-usb-dropouts`), because the repo is public. The PC is set by the
  owner's private system-refresh kit, so change settings through it, not by hand.

## Where the detail lives

- Catalog generation and why starbinder was dropped: [`../CLAUDE.md` §7](../CLAUDE.md) and
  [`../tools/CLAUDE.md`](../tools/CLAUDE.md).
- Reference links (SC wiki, community tools): [`../CLAUDE.md` §9](../CLAUDE.md).

**`README.md` here holds the public list of what is flown and what is not** (since Dec 25, 2026; it was the front page's *Status*).
Change it with root `CLAUDE.md` §4 or §6: a binding confirmed in a ship moves up, a new or moved one goes to *Not confirmed yet*,
and the counts in *The profile in short* follow.
