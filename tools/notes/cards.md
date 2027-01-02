# `regen_cards.py`: the cards and the dashboard's rig reference

The generator's working notes. Its internals and layout knobs are the root notes' §8.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

- **`regen_cards.py` rebuilds [`../cards/`](../../cards/AGENTS.md)** from the art in
  [`../diagrams/`](../../diagrams/AGENTS.md) plus binding tables embedded in the script. Key rules:
  - The cards are **not auto-derived from [`../MOZA.xml`](../../MOZA.xml)**. When a binding changes,
    edit the matching row in this script *and* the XML, then re-run. See [`../AGENTS.md` §8.3](../../AGENTS.md).
    The script does read the XML for the dashboard files, its joystick rebinds and clears only
    (`read_profile()`, since plan T790 stage B1: a gamepad rebind is no rig input and does not name
    the action; `test_rig.ReadProfileJoystickOnly`). It makes every file (rig and cards) in
    memory, checks them, and writes **nothing** when the tables and the XML disagree: a bound input
    with no row, a row whose input is bound nowhere, a row whose `Actions` / `VariantActions` are
    not the actions bound on its input, a variant with no action in its mode, two jobs live in one
    mode on one press, one of the words trial, unverified or flown (whole words, any case) in a
    row's `Screen`, `Where`, `ScreenVariants`, its jobs' `Screen`, its `Primary`, its `Hint` or a
    variant's `Text`, or in a column header (`Header`) (the card's wording since T221, 2026-12-03:
    "tractor dist + (trial)" was printed and shown on the dashboard; `Hint` and headers since its
    review T231). Other phrasing ("not yet tried") is not caught. Files are written through a temporary file, retried while a reader (the
    dashboard's service) holds the old one; a file that already holds the same thing is left alone
    (a PNG judged by `png_facts`: pixels, palette, chunk list), and `rig.json` goes last. A write
    that still fails can leave a mixed set, which `test_rig.py` catches and a rerun repairs. A
    killed run's leftovers are swept at the next start.
  - Needs Pillow and a Chromium-family browser (Chrome, Edge or Chromium; `CARD_BROWSER`
    overrides the search). Look at both PNGs after a run for clipped text.
  - **The same run also writes the dashboard's rig reference** into `../dashboard/web/rig/`
    (since 2026-11-27, schema 2 since 2026-11-28): `rig.json` and eight view images
    (`grip_front`, `grip_side`, `base`, `keypad`, `dials`, `levers`, `right_module`,
    `left_module`) in the page's colors, MOZA's sample readings painted out. Inputs besides the
    tables: `MOZA.xml` (actions and actionmaps per input), the catalog in `../reference/` (labels,
    stock activation modes, stock joystick bindings), the art. The literals after the tables say
    the rest: `CARD_ART` (the cards' six crops, unchanged), `VIEWS` (the screen's eight),
    `MODES` / `LIVE_MODES` / `MAPS` (which operator modes each actionmap is live in, and which
    modes each of the page's filters covers, with the whole sentences that say so and where they
    sit), `STATUS` (the one hand-kept place for flown / unverified / trial, each quoting root
    `AGENTS.md` or its issue log `reference/ISSUES.md`), `READINGS`, `DISCS` and `DISC_FINDER` (the number discs, found by code and named
    from rough positions), `FINGERPRINTS` (the names as read by eye), `RIG_ART`.
    `python tools/regen_cards.py --dashboard-only` writes just those files, without the browser.
    `--sheets <folder>` writes contact sheets to read the disc names by eye, `--fingerprints` prints
    the table to pin them (root `AGENTS.md` §8.3 and §8.5 say when). `STATUS_WORDS` and
    `MODE_WORDS` are advisory: the run prints a warning when a quote uses no word of its status or
    mode, and nothing fails. The schema is in [`../dashboard/RIG.md`](../../dashboard/RIG.md).
  - `dashboard/tests/test_rig.py` reads the tables with `ast` and **fails when any of those inputs
    (or the rig code) changed and the rig files were not regenerated**; it also checks the card
    tables against `MOZA.xml` (inputs and actions), the printed `cards/*.svg` against the tables,
    every quoted sentence against root `AGENTS.md` and `reference/ISSUES.md` (once in the two, in
    the place named, as whole sentences),
    the strips' statuses in `dashboard/reference/controls.hand.json` against `STATUS`, the PNGs
    themselves (decoded, hashed, discs found again, names against `FINGERPRINTS`) and the pinned row
    ids; with Pillow it compares the files with a fresh in-memory build (`rig.json` byte for byte,
    each PNG by `png_facts`). The rig code's hash is over the parsed code, so a comment or a blank
    line in it needs no regeneration. Run it with
    `python -m unittest discover -s dashboard/tests -p "test_rig.py"`. So after any card edit, run the
    full generator and commit `dashboard/web/rig/` with the cards.
  - **A change to what `controls.json` reads of the card tables moves the `inputs` hash of the
    dashboard's reference tables** (`dashboard/reference/*.json`): each row's `Label`, `Primary`,
    `Hint` and `Unbound`, its variants' tag and text, and its jobs' press and screen wording (since
    T221, 2026-12-03: a press row of `controls.hand.json` takes its job's own words) (`CARD_FIELDS`,
    `VARIANT_FIELDS`, `JOB_FIELDS` in `build_reference.py`, which `read_card_tables` cuts the rows to
    and `card_bytes` hashes, as Python parses them). A comment, any other code and any other field
    (a row's own `Screen`, `Where`, `Actions`, a variant's color) move nothing (since 2026-11-28;
    before, the whole file was hashed). After a change to one of those fields rerun
    `python dashboard/reference/build_reference.py` (35 s on 2026-11-28 with the game closed, 58 s
    with it running; it reads `Data.p4k`) and commit the tables. `--check` says whether they are current, and
    `dashboard/tests/test_reference.py` fails while a committed table's `inputs` is stale. An edit
    of `build_reference.py` itself moves every table's `generator` hash, which no test checks:
    rerun it then too.
  - `read_catalog()` reads a catalog row by the Markdown table's escape (`\|` is a pipe inside a
    cell, as `gamedata.py catalog` writes it) and stops the run on a row that starts like an
    action's but has not its seven cells. Until 2026-11-28 it split on every pipe and dropped such
    a row without a word. `test_rig.py` reads the catalog with a reader of its own by the same
    rule; its `CatalogRows` tests both.
  - The rounding helpers (`rnd`, `r1`) round half-to-even on purpose, to reproduce the original
    geometry exactly. Read [`../AGENTS.md` §8.4](../../AGENTS.md) before changing the render code.
