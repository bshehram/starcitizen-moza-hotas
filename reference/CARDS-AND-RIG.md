# The button-reference cards and the dashboard's rig reference (root §8)

Root [`AGENTS.md`](../AGENTS.md) §8, moved here word for word on 2027-01-01: a pointer to §8 of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

Sections:

- 8. Regenerating the button-reference cards
  - 8.1 Rebuild them (one command)
  - 8.2 How a card is built (split diagrams + table, composited in SVG)
  - 8.3 Updating after you change a binding
  - 8.4 Layout knobs & gotchas (for whoever maintains the script)
  - 8.5 The dashboard's rig reference (written by the same run)

---

## 8. Regenerating the button-reference cards

The two cards - `MOZA_MHG_AB6_ref.png` (js1) and `MOZA_MTQ_ref.png` (js2) - are **printable cheat sheets** sized to fill a **US-Letter sheet in landscape** (11×8.5, ratio 1.294). Each is a **60 / 40 split**: the left ~60% holds the manufacturer diagram **split into its sub-views and stacked** (the two small views side by side on top, the one big view below); the right ~40% holds a **button# → function** lookup table in two columns. They're rebuilt by one committed script - [`tools/regen_cards.py`](../tools/regen_cards.py) - with **no hand-placement of numbers** anywhere (the numbers ride along inside the manufacturer art; see §8.2).

| Card | Device | Top-left band (two views side by side) | Bottom-left band (one big view) |
| --- | --- | --- | --- |
| `MOZA_MHG_AB6_ref` | js1 - grip 1-29 + base 49-62 + stick axes | MHG grip front (head + hats) · MHG grip side | AB6 base (smaller - far fewer buttons) |
| `MOZA_MTQ_ref` | js2 - throttle 1-65 + axes | Right Module · Left Module | Throttle panel (the button-dense view) |

### 8.1 Rebuild them (one command)

From the project root:

```sh
python tools/regen_cards.py
```

It writes the four card files into `cards/` - `MOZA_MHG_AB6_ref.png/.svg` and `MOZA_MTQ_ref.png/.svg` - overwriting the previous versions. The `.svg` is the editable source (self-contained: each recolored sub-view is embedded as a base64 PNG, so the SVG needs no sidecar files). **Print at "Fit to page" / 100%, landscape** - the image is already the page aspect, so it fills the sheet. **Requirements:** Python 3.8+ with **Pillow**, and **Chrome, Edge or Chromium** (used headless to rasterize SVG → PNG at 2×, ≈330 DPI). The script finds the browser on Windows, macOS and Linux; set `CARD_BROWSER=<path>` to choose one.

### 8.2 How a card is built (split diagrams + table, composited in SVG)

1. **Diagram layer - comes straight from the manufacturer PNG, never edited by hand.** `diagrams/MOZA_AB6.png` / `MOZA_MHG.png` / `MOZA_MTQ.png` already show every button numbered with a leader line. The script does **not** move, add, or relabel a single number - they're the manufacturer's own numbers riding along inside the image. Three helpers process them:
   - **`get_sub_diagram`** crops a **sub-rectangle** out of a source PNG so each packed view - throttle panel, Right/Left Module, grip head, grip side, base - is shown big on its own. The crop boxes (`x0, y0, x1, y1` in source pixels) are in the script's `CARD_ART` list (the dashboard's rig reference has its own eight in `VIEWS`, §8.5); re-verify only if MOZA ships new device art.
   - It then recolors the crop to white-background line work. Recolor math = **grayscale → invert → levels stretch** (Pillow `point`): `out = -k·luma + k·(1−black)`, `k = 1/(white−black)`, tuned `black=0.45`, `white=0.85` (navy bg → white, faint line-art → crisp dark).
   - **`add_diagram_stack`** lays the sub-views into the left ~60% as a column of **bands**: each band gets a height share (`HFrac`, equal by default) and holds one or more images placed **side by side**, each owning a cell = `Frac` of the zone width, fit/centered (optional caption under it). Resize a view by changing its `Frac` - e.g. the AB6 base's `Frac` is kept below the grips' so it reads smaller.
2. **Table layer - the part you edit.** Five Python lists - `AB6`, `MHG_L`/`MHG_R`, `MTQ_L`/`MTQ_R` - hold one dict per row. `add_row` / `new_card` draw each as a dark number badge + function text with alternating row shading, and `render_png` rasterizes via headless Chrome. The combined card's right column is `MHG_R + AB6`.

> **Source of truth is `MOZA.xml`, not these lists.** The lists are a hand-maintained *view* of the bindings, so when you change a binding you must edit both (see §8.3). Since 2026-11-28 two things check them against the XML: the rig generator writes nothing (neither `dashboard/web/rig/` nor the cards) when a bound input has no row, a row's input is bound nowhere, a row's `Actions` are not the actions bound on its input, a variant has no action in its mode, or one press would fire two jobs in one mode; and `dashboard/tests/test_rig.py` fails on the same, and when `cards/*.svg` no longer say what the tables say (§8.5). Neither can tell whether the wording describes its action well, only that it is about that action.

### 8.3 Updating after you change a binding

1. Edit [`MOZA.xml`](../MOZA.xml) as usual (and its inline comment / §4 of this doc).
2. Open `tools/regen_cards.py`, find the row whose `Label` is that **button number**, and edit its fields:

| Field | Meaning | Example |
| --- | --- | --- |
| `'Label'` | The number printed on the diagram (or an axis name / a range like `57-59`). **Must match the diagram.** | `'52'`, `'Slider'`, `'31-43'` |
| `'Primary'` | The main (combat / default) function - what the button does in flight. | `'Target: lock closest attacker'` |
| `'Hint'` | *(optional)* grayed parenthetical naming **where** the control is. Used heavily on the MTQ. | `'WPN hat up'`, `'keypad A1'` |
| `'Variants'` | *(optional)* the operator-mode alternates for that **same physical button**, built with `V('<tag>', '<text>', color)`. Keep `<text>` short (see note below). | `[V('Mine:', 'module 1', C_MINE), V('Salv:', 'focus all', C_SALV)]` |
| `'Unbound': True` | *(optional)* renders the row grayed (rest positions, reserved levers, absent axes). | rocker center `22`, levers `57-62` |
| `'Header'` | A row that is actually a section header inside a column (no badge). | `{'Header': 'AXES'}` |
| `'Screen'` | The primary function in whole words, for the dashboard (never printed). No status word in it, nor in any other wording of the row or a column header: the generator refuses trial, unverified and flown in `Screen`, `Where`, `ScreenVariants`, a job's `Screen`, `Primary`, `Hint`, a variant's text and `Header` (the card's wording since T221, 2026-12-03). | `'Cycle sub-targets forward'` |
| `'Where'` | Where the control is, in words, for the dashboard. Every row has one. | `'Right hat up'` |
| `'Group'` | The physical control the row belongs to, as §3 names it; a hat's five rows share one. | `'right hat'` |
| `'ScreenVariants'` | *(with Variants)* the screen wording of each variant, keyed by mode. | `{'mining': 'Activate mining module, slot 1'}` |
| `'Actions'` | The `MOZA.xml` actions the primary wording describes (`[]` when unbound). The run stops when the profile binds others on the row's input. | `['v_view_dynamic_zoom_rel_in']` |
| `'VariantActions'` | *(with Variants)* the same per card variant, keyed by mode. | `{'mining': ['v_mining_use_consumable1']}` |
| `'Inputs'` | *(axis rows only)* the profile inputs the row is. | `['js2_roty']` |
| `'Jobs'` | *(only where a tap and a hold do different things)* one entry per press, naming its `MOZA.xml` actions. | none since 2026-12-08 (until then the AP key: dock / autoland, and the ALT key) |

3. If the docs say something new about whether the binding works (flown, not yet tried, a trial), change its entry in `STATUS` in the same script, quoting the whole sentences of this file or of the issue log it rests on with the place each sits (`{'In': '§4 Mining', 'Text': '...'}`, or `'In': 'reference/ISSUES.md item 24'` for an item of the issue log); and `dashboard/reference/controls.hand.json` if the activity strips show that control (the test makes the two agree). A status change there also moves the dashboard's view baselines (Travel's and Cargo's `controls` blocks carry it): after `python dashboard/reference/build_reference.py`, run `python dashboard/tests/views_baseline.py --write` in a tree whose `dashboard/scdash/` is `main`'s, and commit `dashboard/tests/views_baseline.json` with them (`test_views_tracker.py` fails until then; T602). The same change moves the pinned `travel` or `cargo` digests (`PINNED`) in `dashboard/tests/test_views_fields.py` and `test_views_status.py`: check that with the mark taken off the old digests come back, then put the new ones in (seen 2026-12-27). A sentence a status or `MAPS` quotes must stay unique in this file and `reference/ISSUES.md` together.
4. Re-run the rebuild command (§8.1; the full one, so the cards follow), then `python -m unittest discover -s dashboard/tests -p "test_rig.py"`, and commit `dashboard/web/rig/` with the cards. When a row's `Label`, `Primary`, `Hint` or `Unbound`, or a variant's tag or text, changed (what the dashboard's `reference/controls.json` is made from), also run `python dashboard/reference/build_reference.py` and then its `--check` (about a minute; it reads `Data.p4k`), and commit `dashboard/reference/` with them: `dashboard/tests/test_reference.py` fails until then. It also runs when a strip row's actions in `MOZA.xml` changed, since `controls.json` names each strip row's actions from `dashboard/web/rig/rig.json` (plan T781 stage K2); `test_reference.py` fails until then too.
5. **A row added or taken out** (or a label changed, which changes the row's id): change the pinned `ROW_IDS` in `dashboard/tests/test_rig.py` to the new list, on purpose. The test fails until you do.
6. **After changing `RIG_ART` or `DISC_FINDER`** (or new art in `diagrams/`) the run refuses until the disc names are read again: `python tools/regen_cards.py --sheets <a folder outside the repo>`, read every tile, then paste the output of `python tools/regen_cards.py --fingerprints` over `FINGERPRINTS` (§8.5, *Number discs*).

The mode-tag colors are fixed: **`Mine:`** = amber `C_MINE`, **`Salv:`** = teal `C_SALV`, **`Msl:`/notes** = gray `C_NOTE`. These encode the [operator-mode reuse](BINDINGS-MINING-SALVAGE.md#5-operator-mode-reuse-mining--salvage) - one physical control doing a different job per mode.

> **Labels here are abbreviated.** Because the 40% columns are narrow, primary/variant/header text is deliberately **terser than `MOZA.xml`** (headers are just `PANEL BUTTONS 1-30`; variants are `Salv: gap +`, not `Salvage Beam Spacing Increase`). Same bindings, shorter wording - keep new lines short or they overflow the column.

> **You rarely touch anything else.** Button numbers and leader lines are baked into the diagram art, so adding/removing a binding is a one-row text edit. You only touch `get_sub_diagram`'s crop boxes / levels or swap the `MOZA_<device>.png` source if **MOZA ships a new device diagram** with a different layout.

### 8.4 Layout knobs & gotchas (for whoever maintains the script)

- **Per-card layout** lives in each `new_card({...})` call: `F` (global font scale - the narrow 40% table forces **1.18 / 1.15**), `CanvasW`/`CanvasH` (held at the 1.294 page ratio, rendered 2×), `Stack` (`X`, `W`, `Gap`, and `Rows` - the diagram bands, each `{'Imgs': [{'D', 'Frac', 'VA', 'Caption'}]}`), and `Cols` (the two table columns, each `{'X', 'W', 'Rows'}`). Want bigger diagrams? widen `Stack['W']` and shrink the columns / `F`.
- **Rendering.** `render_png` starts the browser through [`tools/headless.py`](../tools/headless.py) (`headless.run`, T350): the helper seeds the run's profile folder so the browser tries no Windows sign-in (on 2026-12-05 the tests' fresh-profile browsers locked the user's account), builds the shared part of the command line (headless, the profile, the GPU off) and guards the launch; `render_png` hands it only its own switches. It runs the browser with an argument list (no shell quoting), passes the SVG as a `file://` URI (`Path.as_uri()` percent-encodes the spaces in `…\Program Files\…`), renders from a copy of the SVG in a temp folder and screenshots there; the SVG and PNG reach `cards/` only after every card and the rig files are made, each through a temporary file (every generated file is written that way, so a reader never sees half of one). A run a check refuses writes nothing; a write that still fails can leave a mixed set, which `test_rig.py` catches and a rerun repairs (§8.5). An isolated temp profile folder keeps the headless run from colliding with a Chrome that's already open. Chrome writes "NNN bytes written…" to stderr even on success, so stderr is discarded and success is judged by the PNG existing.
- **Fonts.** The SVG asks for *Segoe UI*, then *Arial*. On a Mac it renders in Arial, which runs slightly wider - look at the PNG for clipped table text after regenerating there.
- **Rounding.** `rnd` / `r1` round half-to-even, the rule the original PowerShell (.NET `Math.Round`) used, so the port reproduces its geometry exactly. Verified 2026-11-23: the SVG markup matched the PowerShell output byte for byte apart from the embedded images, and the PNGs differed by at most 2/255 per pixel.
- SVGs are written UTF-8 **without BOM**.

### 8.5 The dashboard's rig reference (written by the same run)

Since 2026-11-27 `python tools/regen_cards.py` also writes `dashboard/web/rig/`: the data and
diagram images for the dashboard's "Rig reference" section (the user asked for the cards inside
the dashboard). Rebuilt on 2026-11-28 (schema 2)
so the page can be built from fields alone. Every field is described in
[`dashboard/RIG.md`](../dashboard/RIG.md).

- **Made from:** the card tables and the literals after them in the script; the art in `diagrams/`;
  `MOZA.xml` (which actions sit on each input, in which actionmap); the action catalog in
  `reference/` (labels, stock activation modes, the stock joystick bindings left in place); and the
  script's own rig code, as Python parses it (a comment, a blank line or a docstring does not count).
  A hash of each is in `rig.json`'s `_meta`; its `generated` date moves only when one of them does.
- **Made in memory, then written.** The run makes every rig file and both cards and checks them all
  first: a run a check refuses writes nothing. Then each file goes through a temporary file in its
  folder, retried for about two seconds while a reader holds the old one; a file that already holds
  the same thing is left alone (a PNG judged by its pixels, palette and chunk list, so a Pillow on
  another zlib build does not rewrite unchanged images), and `rig.json` goes last. A write that still
  fails (a file held for longer) can leave a mixed set: the test catches it, and a rerun repairs it.
  Temporary files a killed run left behind are swept at the next start.
- **`rig.json`:** 96 rows in card order, each with a stable id (`js1-12`), its buttons as numbers,
  its inputs, the one view it is on, the screen wording (`Screen`, `Where`, `Group`, variants), the
  card wording, its status, what it does in each operator mode, the `MOZA.xml` actions behind it,
  and its marks on the drawing (each number disc, found by code, round or box; each axis word).
- **The wording is tied to the actions.** Each card row names the actions its wording describes
  (`Actions`, and `VariantActions` per card variant). The run stops when `MOZA.xml` binds other
  actions on that input in that mode, so two actions swapped in the profile cannot pass under
  unchanged wording.
- **Operator modes** (combat = guns, missile, scan, mining, salvage, with their knob detents) come
  from `MAPS`: for each actionmap of `MOZA.xml`, the modes where it is live, dead, or not known, with
  the whole sentences of this file (or of `reference/ISSUES.md`, or of `MOZA.xml`'s comments) it
  rests on, and a `Note` for every
  unknown cell. Unknown today: `spaceship_hud`, `spaceship_docking`, `spaceship_radar`, `turret_movement` (taken
  to be live only inside a turret, a state the data does not have) and
  `spaceship_quantum` everywhere (engaging the quantum drive needs NAV master mode, and the data has
  no master modes), the targeting maps in missile and scan mode (the docs conflict). Settle one and
  change `MAPS`. The page's filters are in `LIVE_MODES`: Flight is combat, missile and scan.
- **Statuses** come from `STATUS` alone. Each entry quotes the whole sentences of this file or of the
  issue log it rests on and names where each sits (a section or a heading here, or
  `reference/ISSUES.md item N`), with the date or build of a confirmation where the docs give one
  (`When`). Toggle A's two rows (js2 25, 26) had no `When` from 2026-12-02 to 12-18 (`dashboard/DECISIONS.md` RG-3, a matter of the page's room then); since 2026-12-19 they carry the date of their flight in `seat_general`, which the page does not draw (VW-10).
  The test checks that every quote occurs exactly once in this file and
  `reference/ISSUES.md` together, in the place named, as whole sentences: it starts where a sentence starts (not after a colon
  or a mid-line dash) and ends where one ends. Whether a quote uses a word of its status
  (`STATUS_WORDS`, and `MODE_WORDS` for `MAPS`) is advisory: the generator prints a warning, and
  nothing fails. **Nothing can check that a sentence means what the status claims:** when you change
  a status or rewrite a sentence it quotes, read the two together. A row with no status is one the docs record neither a flight report
  nor a doubt about. `controls.hand.json`'s statuses for the activity strips must agree, and the test
  says so.
- **Eight PNGs**, named after their views: `grip_front`, `grip_side`, `base`, `keypad`, `dials`,
  `levers` (the throttle panel cut in three), `right_module`, `left_module`. One light color in 16
  opacity steps (`RIG_ART`), at native size, with MOZA's software annotations painted out
  (`READINGS`: the sample readings "65535", "0" and "32767", the lit level bars dimmed, and since
  2026-12-01 the captions "Right Module" and "Left Module", which the page prints itself; the axis
  words X and Y and the device's own engravings stay). The printed cards keep them all.
- **Number discs:** `DISCS` names each disc by a rough position read off the art; the generator
  finds the discs itself and refuses a view where a claimed number has no disc, two share one, or a
  disc is unclaimed. `FINGERPRINTS` pins the names as they were read by eye (all 103, on contact
  sheets, 2026-11-28): a hash of the art under each number's disc. When a name lands on another disc,
  or the art or the disc finder changes, the run and the test fail until the names are read again:
  `python tools/regen_cards.py --sheets <a folder outside the repo>` writes a contact sheet per view;
  read every tile, fix `DISCS` where a name is wrong, then paste the output of
  `python tools/regen_cards.py --fingerprints` into `FINGERPRINTS`.
- **`--dashboard-only`** writes just these files and needs no browser. The output is byte-identical
  from any working directory.
- **`dashboard/tests/test_rig.py` fails until you regenerate** after a card row, a status, a mode,
  the art, the rig code, `MOZA.xml` or the catalog changes. It also reads `cards/*.svg` and fails when
  a card row was changed and only `--dashboard-only` was run. It checks the images themselves (each
  PNG decoded with the standard library and hashed), the disc names (fingerprints, and the order of
  the discs within each hat, rocker and encoder), and pins the list of row ids. With Pillow it builds
  everything in memory and compares the committed files: `rig.json` byte for byte, each PNG by its
  pixels, palette and chunk list (another zlib build compresses the same image to other bytes).
  Without Pillow that comparison is skipped, and the run prints what it did not check. Run it with
  `python -m unittest discover -s dashboard/tests -p "test_rig.py"`.
- The dashboard page's rig reference section shows them (`dashboard/AGENTS.md`, "The page (stage
  3)").
