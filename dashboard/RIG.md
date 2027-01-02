# `dashboard/RIG.md`: the rig reference data (`web/rig/`)

The schema of `web/rig/rig.json` and the images beside it, for whoever builds the page's "Rig
reference" section or changes the generator. How to regenerate the files, and what to do after a
change, is in root [`../AGENTS.md`](../AGENTS.md) §8.3 and §8.5; how the service serves them is in
[`STATE.md`](STATE.md) and [`AGENTS.md`](AGENTS.md) ("The rig files"). The last section describes
`data/rig/actions.json`, the game's actions marked bound or not, which `tools/gamedata.py actions`
writes into the service's data folder.

## The files

`web/rig/rig.json` and the eight PNGs beside it are the data and art of the page's "Rig reference"
section. `tools/regen_cards.py` writes them (`--dashboard-only` without a browser) from the card
tables and the literals after them in that script, the art in `diagrams/`, `MOZA.xml` and the
action catalog in `reference/`. Nothing in the folder is edited by hand, and `tests/test_rig.py`
fails until it is regenerated after any of those changed. Schema 2 (2026-11-28, revised the same day
after its two reviews; the changes are listed at the end). The file is UTF-8 JSON with LF line
endings, about 90 KB.

**How the files are written.** The generator makes every file in memory and checks it all first. A
run a check refuses (the card tables and `MOZA.xml` disagree, a disc's name no longer matches the
one read by eye, and the rest of the list in root `AGENTS.md` §8.2) writes nothing. Then each file
goes through a temporary file in the folder and is renamed into place, retried for about two seconds
while a reader (the dashboard's service, a browser) holds the old one. A file that already holds the
same thing is left alone: `rig.json` when its bytes are the same, a PNG when `png_facts()` is the
same (the chunk types in order, the header, the palette and transparency, and the pixels as RGBA),
so a run on a Pillow with another zlib build does not rewrite images whose pixels have not changed.
`rig.json` is written last. **A write that still fails** (a file held for longer, the disk full) can
leave a mixed set, for example new images beside an old `rig.json`: the test catches it, and a rerun
repairs it. Temporary files a killed run left behind are swept at the next run.

**A missing key means the value is absent, never false or "none" by accident.** Where absence has
a meaning, the field's row below says what it is. Every value is generated: "how it is known"
names the source.

## Top level

| Field | Type | What it is | How it is known |
| --- | --- | --- | --- |
| `_meta` | object | Provenance, hashes, the status key, counts (below). | Generator. |
| `modes` | list | The five operator modes, in the order a filter lists them. | `MODES` in the script; the knob from `MOZA.xml`. |
| `live_modes` | object | The page's mode filters, by `view.mode` of the live views (`flight`, `mining`, `salvage`) -> the list of mode ids the filter covers, the filter's own mode first: `flight` = `["combat", "missile", "scan"]`, `mining` = `["mining"]`, `salvage` = `["salvage"]`. Every mode is under one filter. | `LIVE_MODES`: flight is the guns mode ("Guns mode covers combat-flight", root `AGENTS.md` §4) and the two other modes a pilot flies in. |
| `maps` | object | Per actionmap of `MOZA.xml`: in which modes it is live, dead or not known, why, and a note on every unknown cell. | `MAPS`, each list resting on quoted whole sentences. |
| `devices` | list | `js1` (stick), `js2` (throttle). | `CARDS`. |
| `views` | list | The eight image views, in page order (js1 then js2). | `VIEWS`; sizes, hashes and disc sizes measured. |
| `rows` | list | The 96 card rows, in card order. | The card tables, `MOZA.xml`, `STATUS`, the discs found in the art. |

## `_meta`

| Field | Type | Meaning |
| --- | --- | --- |
| `schema` | int | 2. Bumped when a field changes meaning. |
| `generated` | `YYYY-MM-DD` | The day a hash last changed: an input (tables, art, profile, catalog) or the code that makes the files (`hash.code`). A run that changes nothing keeps the date. No finer time. |
| `generated_by`, `source`, `doc` | string | Provenance in words; `doc` names this file. |
| `catalog` | string | The catalog file read, relative to the repo (`reference/SC_KEYBINDS_DATABASE_v5.0.md`). |
| `status` | object | The meaning of each status, and `missing`: what a row or variant without `status` means. |
| `hash` | object | 12 hex digits each. `tables`: the script's literals the files are made from (its `SOURCES`: the card tables, `CARDS`, `MODES`, `LIVE_MODES`, `MAPS`, `STATUS`, `CARD_ART`, `VIEWS`, `READINGS`, `DISCS`, `DISC_FINDER`, `RIG_ART`, `FINGERPRINTS`), as values. `code`: the script's rig code as Python parses it: `jnum` and every statement between the "dashboard rig reference" heading and `main`, written out by `canon()` (node types and fields; no positions, comments, blank lines or docstrings), so only a change to the code itself moves it. `diagrams`: each source PNG's bytes. `profile`: the bindings of `MOZA.xml`, as parsed. `catalog`: the catalog rows of the actionmaps used, as parsed. Line endings move none of them. |
| `counts` | object | `rows` (96), `views` (8), `discs` (103: the numbered marks), `status` (rows' and variants' statuses counted together: flown 23, unverified 27, trial 5, none 68). |

## `modes[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | `combat`, `missile`, `scan`, `mining`, `salvage`. The keys of every `modes` object below. |
| `name` | string | Screen name: Combat, Missile, Scan, Mining, Salvage. |
| `operator` | string | The game's operator mode: Guns, Missile, Scanning, Mining, Salvage. |
| `tag` | string or null | The printed card's tag for it (`Msl:`, `Mine:`, `Salv:`); null for combat (untagged on the card) and scan (no card tag). |
| `knob` | object | The MTQ mode knob detent that sets the mode: `{device, button, detent, row}`, e.g. Mining = js2 button 20, detent 4, row `js2-20`. Button from `MOZA.xml` (`v_set_<mode>_mode`), detent checked against the card row's hint. |

Flight and Quantum operator modes are not on the knob (root `AGENTS.md` §4) and not modes here.

## `maps.<actionmap>`

`{live: [mode], dead: [mode], unknown: [mode], why: [{file, ref, text}], note?}`. Every mode is in
exactly one list. `dead` = the docs say the map is off there; `unknown` = the docs do not say, or
contradict each other. `why` quotes whole sentences of root `AGENTS.md`, of its issue log `reference/ISSUES.md` (`file`
is then that path) or of `MOZA.xml`'s comments the lists rest on, `ref` = where each sits ("§4
Targeting", "reference/ISSUES.md item 20"; for `MOZA.xml` a phrase of its comment). The test
checks that each occurs exactly once in its file (in `AGENTS.md` and `ISSUES.md` together), in
that place, as whole sentences. `note` (string or absent) is present on every map with an unknown cell and says why it is
unknown. Unknown today: `spaceship_hud` (star map), `spaceship_docking`, `spaceship_radar` (ping),
`turret_movement` (taken to be live only inside a turret, a state the data does not have)
and `spaceship_quantum` in every mode (engaging the quantum drive needs NAV master mode, where
weapons are offline, and these modes are operator modes; the data has no master modes), and the two
targeting maps in missile and scan mode (the docs conflict).

## `devices[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | `js1`, `js2`. |
| `name` | string | Screen name: Stick, Throttle. |
| `product` | string | "MOZA MHG grip on the AB6 base", "MOZA MTQ throttle panel". |
| `title`, `sub`, `legend` | string | The printed card's heading, subheading and footer, as printed (the stick card's footer still holds the tag key; the screen should use `views[].notes`). |
| `views` | list of string | The device's view ids, in page order. |

## `views[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | `grip_front`, `grip_side`, `base`, `keypad`, `dials`, `levers`, `right_module`, `left_module` (lower-case letters, digits, underscores). |
| `device` | string | `js1` or `js2`. |
| `title` | string | Short tab name: Grip front, Grip side, Base, Keypad, Dials and switches, Levers, Right module, Left module. |
| `caption` | string | A longer line ("MTQ throttle panel: keypad"). |
| `image` | string | The PNG beside `rig.json`: `<id>.png`. |
| `w`, `h` | int | Its native size in pixels. All coordinates below are in these pixels, origin top left. |
| `hash` | string | 16 hex digits: sha256 of `"<w>x<h>:"` plus the pixels as RGBA bytes. The test decodes the PNG with the standard library and compares. |
| `source` | object | `{diagram, box: [x0, y0, x1, y1]}`: where the image comes from: `diagrams/<diagram>.png` (the stem only, so that the only strings in the file ending `.png` are the images beside it), the crop after trimming. The image is that box at 1:1, never scaled. |
| `buttons` | list of int | Every number drawn in the view, ascending. Each has exactly one disc in the image, and the image has no other disc. |
| `disc_min` | int | The smallest disc's shorter side, in pixels. |
| `digit_min` | int | The shortest digit height inside a disc, in pixels (7 to 9). |
| `scale_18` | number | `18 / disc_min`: the smallest scale at which every disc is at least 18 px across. A fact of the art: since 2026-12-01 (T144) the page reads it for nothing, and its diagram's floor is the gaps between the numbers it draws over the discs, each at least 30 px (`dashboard/AGENTS.md`, "The layout"). |
| `notes` | list of string | The card footer's sentences about this view, in card order; may be empty. Each is whole sentences, without the tag key. |
| `rows` | list of string | The ids of the rows on this view, in card order. |

**How large to draw a view.** No page text goes under 18 px. The art's own digits are `digit_min`
px tall at 1x; an 18 px label's digits are about 13 px tall, so the art's numbers reach that at
`13 / digit_min` and are smaller below it. A page that draws its own numbers over the discs (the
designer's plan) needs only `scale_18` for the discs to hold them; the page as built draws its own
discs at 30 px or more whatever the scale, so `scale_18` sets nothing there (since 2026-12-01).
Measured 2026-11-28 (the two modules' images since 2026-12-01: 362 x 330 and 308 x 236, their
captions painted out):

| View | Image | `disc_min` | `digit_min` | `scale_18` | Art digits at 13 px | Rows |
| --- | --- | --- | --- | --- | --- | --- |
| Grip front | 413 x 453 | 17 | 7 | 1.06 | 1.86x | 22 |
| Grip side | 288 x 308 | 16 | 8 | 1.12 | 1.62x | 10 |
| Base | 492 x 370 | 14 | 7 | 1.29 | 1.86x | 10 |
| Keypad | 209 x 267 | 15 | 7 | 1.2 | 1.86x | 10 |
| Dials and switches | 279 x 268 | 15 | 8 | 1.2 | 1.62x | 20 |
| Levers | 392 x 344 | 16 | 9 | 1.12 | 1.44x | 6 |
| Right module | 362 x 372 | 15 | 8 | 1.2 | 1.62x | 13 |
| Left module | 308 x 279 | 16 | 9 | 1.12 | 1.44x | 5 |

The PNGs are 4-bit palette images: one color (`#E4ECF2`) in 16 opacity steps on a transparent
ground, made for the page's dark panel. MOZA's sample readings are painted out: the numbers
("65535", "0", "32767"; the axis words X and Y beside two of them stay), and the two lit level bars
are dimmed to match the unlit ones. So are MOZA's captions "Right Module" and "Left Module"
(since 2026-12-01): the page prints its own above each diagram. The
printed cards keep them all (`READINGS` in `tools/regen_cards.py` lists what is painted out). The
device's own engravings stay as drawing: A1 to A4, the knob's 1 to 5, the lever detents, "Slider"
and "Dial" are raster and under 18 px at some scales, and each fact they carry is also in the page's
own type (a row's place, the numbers over the discs, the axis rows). There is no ninth image of the
whole throttle panel: the cards' `cards/*.svg` hold it.

## `rows[]`

| Field | Type | Meaning | How it is known |
| --- | --- | --- | --- |
| `id` | string | Stable id: device and label, lower case, runs of other characters as `-`: `js1-12`, `js1-57-59`, `js2-x-y`, `js2-z-rz`. It changes only if the printed label does. | Generated from the label. |
| `device` | string | `js1` or `js2`. | Card. |
| `label` | string | As printed on the card badge: `12`, `57-59`, `X / Y`, `Slider`. | Card. |
| `buttons` | list of int | The button numbers, ranges expanded (`57-59` -> `[57, 58, 59]`); empty for an axis row. | Label. |
| `inputs` | list of string | The profile inputs: `js1_button12`, `js2_roty`, `js2_x` + `js2_y`. | Label; an axis row's from the table. |
| `view` | string | The one view the row is on. A button row is on the view that draws its numbers; an axis row on the view `VIEWS` gives it (stick axes: grip side; throttle axes: levers; mini-stick: left module). | `VIEWS`. |
| `drawn` | bool | A view's image shows the control: true for every button row, and for the axis rows whose name the art writes inside a crop (RY, RX, Dial, Slider, X / Y). False for the stick's X, Y and RZ and the throttle's Z / RZ (MOZA draws the grip twist RZ, under the front grip, outside every crop; the others nowhere). | `VIEWS`. |
| `text` | string | The primary function in whole words for the screen ("Cycle sub-targets forward"), worded after the game's label of the action it names. No status word. | Table (`Screen`), whose `Actions` must be the actions `MOZA.xml` binds there. |
| `where` | string | Where the control is, in words, for every row ("Right hat up", "Trigger second stage", "Rocker press", "Keypad A1"). | Table (`Where`). |
| `group` | string | The physical control the row belongs to, as root `AGENTS.md` §3 names it ("right hat", "COM hat", "upper encoder", "keypad", "trigger"). Rows of one control share it; 33 groups. | Table (`Group`). |
| `unbound` | `true` or absent | Nothing is bound to the control. Absent = bound. An unbound row has no status and is "none" in every mode. | Table, checked against `MOZA.xml`. |
| `status` | string or absent | The primary function's status: `flown`, `unverified` or `trial` (`_meta.status` says what each means). Absent = the docs record neither a flight report nor a doubt about how that binding behaves (doubts about which physical control carries a number, and about the game defaults the profile clears, are not statuses). On a row with `jobs`, the more doubtful of its jobs' statuses (flown < absent < unverified < trial). | `STATUS` in the script, each entry quoting whole sentences of root `AGENTS.md`. |
| `status_ref` | string or absent | Where the status's sentences sit: places in root `AGENTS.md` ("§4 Mining; §11.1") or items of its issue log ("reference/ISSUES.md item 24"); present with `status`, except on a row whose jobs carry their own (read the jobs'). | The quotes' places in `STATUS`. |
| `status_when` | string or absent | When a `flown` confirmation was made, where the docs say: a date ("2026-11-26") or a month and build ("June 2026, Alpha 4.8"). Absent = the docs give no date (one exception, toggle A's two rows: "Status values" below). So a page can say how old a confirmation is. | `STATUS` (`When`), checked to sit beside a quote. |
| `jobs` | list or absent | Only where a tap and a hold on one press do different things (no row since 2026-12-08, when the ALT and AP keys, js2 8 and 10, became one action each on the press: root `reference/ISSUES.md` item 35; until then those two): `[{press: "tap" or "hold", text, actions: [action], modes: {mode: "live" / "none" / "unknown"}, status?, status_ref?, status_when?}]`. | Table (`Jobs`), checked against the actions' activation modes. |
| `variants` | list or absent | The other operator modes' jobs on the same press: `[{mode, text, card, status?, status_ref?, status_when?}]`, in card order. `text` is the screen wording ("Salvage beam spacing wider (step)"), `card` the printed one ("gap +"). | Table (`ScreenVariants`, `Variants`, `VariantActions`), `STATUS`. |
| `card` | object | The printed card's wording: `{primary, hint?}` (hint absent when the card prints none). The card's variants are `variants[].card`. | Table. |
| `modes` | object | For each mode id: what the press does there (below). | `MOZA.xml` actionmaps and `maps`. |
| `actions` | list | Every action on the row's inputs: `{part, map, action, label, activation, stock?}`. `part` = `primary` or the variant's mode; `label` the in-game label; `activation` the effective activation mode: the profile's `activationMode`, else the catalog's stock mode, null where the catalog gives none (the stick and mini-stick axes, the Dial, and seven salvage actions); `stock: true` = a stock joystick binding the profile leaves in place (only the trigger's "Weapon Preset - Fire"). Read by `reference/build_reference.py` for `controls.json`'s `parts[].actions` (plan T781 stage K2). | `MOZA.xml`, the catalog. |
| `discs` | list | The row's marks on its view, in the view image's pixels: `[{n, word?, x, y, w, h, box}]`. A button row has one per button (`n` = the number, in `buttons` order); an axis row the art draws has one per word the art writes for it (`n` null, `word` = "Dial", "RX", "X", "Y"...); an undrawn axis row has none. `x`, `y` = the center (may end in .5); `w`, `h` = the size of the art's own mark; `box` = false for a round disc, true for a box-shaped badge (the grip rocker 22-24, the throttle's power rocker 22-24, toggles 25-30 and switch 49-51) and for every word. | Found by code in the PNG (`find_discs`), named from rough positions in `DISCS`; the test finds them again. |

### Reading `modes`

`row.modes[mode]` is one of:

- `"variant"`: the press changes job in this mode; the job is the `variants` entry with that `mode`.
- `"primary"`: the primary job acts in this mode (`text`). Whether that is "keeps its job" or "its
  own job belongs to this mode" shows in the other modes: a row that is `"primary"` in all five stays
  live in every mode (60 rows: power panel, countermeasures, strafe, look-behind, throttle, lights,
  doors...); one that is `"none"` in combat and `"primary"` in mining is a mining control (js2 1,
  Slider).
- `"none"`: nothing on this press acts in this mode (the docs say its maps are off there), e.g.
  target cycling on js1 8 in Mining mode, or every mode of an unbound row.
- `"unknown"`: what acts here is not known: the docs do not say whether its map is live in this
  mode (radar ping and the star map everywhere; targeting in missile and scan mode).

**Reading a page filter** (`live_modes`): a row is live under a filter when it is `"primary"` or
`"variant"` in any of the filter's modes. When the first such mode is not the filter's first one, the
page names that mode on the row (under Flight, js1 2 shows "Missile" and js1 17-19 "Scan"). A row is
`unknown` under a filter when it is unknown in some of its modes and live in none, and does nothing
when it is `"none"` in all of them.

So under a Mining filter: `variant` = changes job, `primary` with `modes.combat == "primary"` =
keeps its job, `primary` with `modes.combat != "primary"` = a job of this mode, `none` = does
nothing, `unknown` = say nothing. A tap / hold row's `jobs[].modes` tell which half acts (no row
has jobs since 2026-12-08; until then js2 10 in Mining: the hold, Autoland, was live, and for the
tap, docking, the docs did not say).

Counts (2026-11-28): combat 78 primary / 15 none / 3 unknown; missile 60 / 2 variant / 18 / 16;
scan 62 / 0 / 18 / 16; mining 61 / 7 / 25 / 3; salvage 62 / 15 / 16 / 3. Under the Flight filter:
82 rows live, 11 do nothing, 3 unknown (the star map, the quantum drive, the radar ping).

## Status values (counted on 96 rows and 27 variants, 2026-12-09)

| Status | Rows | Variants | Meaning |
| --- | --- | --- | --- |
| `flown` | 20 | 3 | Confirmed in a ship: root `AGENTS.md` says it worked in flight. |
| `unverified` | 20 | 7 | Bound, not yet confirmed in a ship. Most are loaded in the game; a binding changed since the last load is unverified too, and its quote says so (none after the load of 6:37 PM on 2026-12-08). |
| `trial` | 0 | 5 | The docs call the binding a trial. |
| absent | 56 | 12 | The docs record neither a flight report nor a doubt about the binding. |

No row carries per-job statuses since 2026-12-08 (until then js2 10's: tap = Docking, unverified;
hold = Autoland, flown, 2026-11-27). Seventeen rows carry `status_when`: js1 17 and 19, the scan-angle buttons (2026-11-28), js1 29 and the AB6 wing buttons 52 and 56 (2026-11-26), js2 RY (2026-11-27), the NAV, SPD, ALT and AP keys js2 5, 7, 8 and 10 (2026-12-08),
the five WPN-hat shield-face buttons js2 52 to 56 (2026-11-28),
js2 Slider and Dial ("June 2026, Alpha 4.8"); so do three variants (the Mining jobs of js1 12, 13
and 24, 2026-11-27). js1 3's confirmation has no date in
the docs. One exception to "absent = no date": toggle A's two rows, js2 25 and 26 (flown since
2026-12-02), carry no `status_when` although the docs date their confirmation, because "Dec 2" beside
the mark put 23 px of the dials page's rows out of sight at 1920x1080 with the terminal and the ship
band on (T163); the user kept them undated on 2026-12-02 (`DECISIONS.md` RG-3; it was OP-5).

The page draws only `trial`'s mark (since T221, 2026-12-03, the user's choice, `DECISIONS.md`
VW-10): `flown` and `unverified`, and `status_when`, stay in the file for the docs, the tests and the
session recorder, and draw nothing, in the rows, the Actions list and the key alike.

## Guarantees the test makes

Every input `MOZA.xml` binds has a row; every row not `unbound` names a bound input, and an
`unbound` row none. Each row names the actions its wording is about, and those are exactly the
actions bound on its input in each mode. The printed cards (`cards/*.svg`) say what the tables say.
The 96 row ids are pinned in the test. Each button a view claims has exactly one disc in its image
and no disc is unclaimed; each numbered row has a mark per button on its view; every disc still
carries the name read by eye (a fingerprint of the art under it), and disc names agree with the
`where` words inside each hat, rocker and encoder. The readings listed are painted out. Statuses
and `maps` match the script. Every sentence they quote occurs exactly once in its file, in the place
named, as whole sentences: it starts where a sentence starts (the file's start, a new paragraph, an
XML comment's start, after `.`, `!` or `?`, at a table cell, or at a list item or blockquote line;
not after a colon or a dash in mid-line) and ends where one ends. The activity strips' statuses in
`reference/controls.hand.json` agree. Each PNG decodes and has its stated size and hash. With Pillow,
`rig.json` is byte for byte what the generator makes today, and each PNG the same image by
`png_facts()`; without Pillow that comparison is skipped, and the test says on the console what it
did not check.

**Advisory, not checked:** the generator prints a warning, and nothing fails, when no quote of a
status uses a word of that status (`STATUS_WORDS`), when a status that is not a trial quotes the
word "trial", or when no quote of a `maps` entry names a mode it calls live or dead (`MODE_WORDS`).

**Not guaranteed:** that the wording describes its action well (only that it is about that action);
that a quoted sentence means what the status or the map claims (it is checked to exist, to be unique,
to sit in its place and to be whole sentences, not read), or that the sentence after it does not
take it back; that MOZA drew no sample reading `READINGS` does not list; that `generated` was not
edited by hand to another day in the allowed range (when no hash moved, the generator keeps the date
it finds).

## Changes since the first version of schema 2

The first review's fix round (2026-11-28):

- `live_modes`: values are lists of modes, the filter's own mode first (were one mode each).
- `_meta.hash.art_code` is now `_meta.hash.code`, and covers all of the script's rig code;
  `generated` moves when it changes.
- `maps.*.note` (new, on every map with an unknown cell); `maps.*.why[].ref` is now a checked place.
  `spaceship_quantum` is unknown in every mode (was live in combat).
- `status_when` (new) on rows, jobs and variants; `status_ref` is derived from the quotes' places.
- `_meta.status.missing` reworded (what an absent status means).
- Screen wording: js1 2 "Launch missiles" (no hold claim), js1 20 "Radar ping (hold and release)",
  js2 24 "... press again to spin down" (taken out on 2026-12-27: it does not). The printed cards are unchanged.

After the second review (2026-11-28); no field changed meaning, so still schema 2:

- `_meta.hash.code` is taken over the parsed code (`canon()`) and includes `jnum`: a comment, a
  blank line or a docstring no longer moves it. `canon()` is written so that every Python from 3.8
  gives the same text (it leaves out the empty fields 3.13's `ast.dump` drops, and unwraps 3.8's
  `Index`); only 3.12 was there to run it on.
- `_meta.hash.tables` no longer covers `STATUS_WORDS` and `MODE_WORDS`, which became advisory and
  shape nothing in the files.
- `_meta.doc` names this file (it named a section of `STATE.md` that was never written).
- PNGs are compared by `png_facts()`, not bytes; a file that already holds the same thing is not
  rewritten, and `rig.json` is written last.

## `data/rig/actions.json`: the game's actions, bound and not bound (schema 1)

Every action of the installed game, grouped as its Keybindings menu groups them, each marked bound
(and to which control of the rig) or not, and for the ship groups the controls with room for one
more. Its decisions and their reasons are in [`DECISIONS.md`](DECISIONS.md), section 9 (AC-1 to
AC-7); this is the file as built.

- **Written by** `python tools/gamedata.py actions` (`--check` builds in memory, writes nothing, and
  exits 10 when the file would change; `--p4k`, `--mapping`, `--rig`, `--out`, `--saved`, `--lists`, `--time-limit`).
  From the game's `Data.p4k` (its `defaultProfile.xml` and English `global.ini`, read with full sharing and
  in bounded pieces), `build_manifest.id`, `MOZA.xml`, `web/rig/rig.json` and the game's saved profile
  (`--saved`, default `Profiles\default\actionmaps.xml` beside the controls folder the repo is in; none
  when the repo is elsewhere, as in a worktree or a clone), and the hand table of the lists (`--lists`, default
  `reference/keys.hand.json`). Read-only toward the game.
- **The saved profile** gives the keyboard, mouse and gamepad bindings the user changed in the game
  (stage K1a of plan T781). Only its `<actionmap>/<action>/<rebind>` elements are read, with full sharing,
  at most 4 MiB (`SAVED_MAX`), parsed by the standard library. Nothing of its path, and nothing of it but
  rebinds, reaches the list or the command's output. A missing, empty, cut, non-XML or over-large file, or
  one whose root is not `<ActionMaps>`, is never an error: every binding is the game's stock one, and
  `_meta.saved` says why. Its rules, in `saved_overlay()`, the one place that decides them:
  - the input's prefix names the slot: `kb<N>_` keyboard, `mo<N>_` mouse, `gp<N>_` gamepad, in lower case
    as the game writes them; `js<N>_` rebinds are skipped (the stick's side stays `MOZA.xml`'s,
    `slot_state()`), and change nothing in the list, its problems included;
  - nothing but spaces after the prefix is a clear;
  - **the slot rule:** a rebind replaces every stock input the game wrote in that slot's own attribute or
    child element (`keyboard`, `mouse`, `gamepad`) of that action in that actionmap, and nothing else, so a
    stock `keyboard="mouse1"` is in the keyboard slot. **[verify]**: read from CIG's own layouts
    (`layout_all_blank.xml` clears each device once), never seen in a file of the user's, which on
    2026-12-14 held joystick rebinds only;
  - several rebinds of one slot of one action: the last wins (an action named twice in one actionmap too);
  - a rebind's own `activationMode` is its mode; a rebind without one has none, whatever the stock child
    element said **[verify]**;
  - a prefix not known (an upper-case one included) is a `saved-unread` problem, and a keyboard, mouse or
    gamepad rebind of an action this build does not have in that actionmap a `saved-unknown` one; neither
    changes a binding.
- **It lives in the service's data folder,** git-ignored. There is no tracked copy, and no test
  depends on one.
- **Written** through a temporary file in the same folder and a rename (retried for about two seconds
  while a reader holds the old file); a run that changes nothing leaves the file and its `generated`
  date alone; a killed run's temporary files (`.actions.json.*.part`) are swept at the next run that writes, once they
  are a minute old (a run's own temporary file lives for milliseconds, so two runs at once keep theirs).
  An existing list that is damaged (a field of another type than the builder reads) is treated as no list:
  rebuilt from the game's files, or exit 11 without them.
  UTF-8, LF, one action per line. About 165 KB (2026-11-28).
- **Without the game's files** (the archive missing or not readable at that moment) the game part of
  the existing list is kept, the profile and rig parts are rebuilt, and `_meta.game_read` is false.
  With no existing list it exits 11.
- **Exit codes** start at 10, because Python's own are 1 and 2: 0 written or current, 10 `--check`
  found a difference, 11 no archive and no list, 12 no zstd decoder, 13 `rig.json` missing or not
  schema 2, 14 the profile could not be read, 15 the archive or the build file changed while it was
  read (nothing written), 16 any other failure it caught (a damaged archive, a directory over 2 GiB, an entry over 64 MiB or
  one that does not unpack to the size its directory record gives, a missing or unreadable
  `build_manifest.id`),
  17 its own `--time-limit` was reached (it ends itself). The last line on stdout is its cost:
  `done in 0.54 s, peak 82 MB`.

**Top level:** `_meta`, `scopes`, `groups`, `lists` (the keyboard-only, ground, tool and on-foot lists, stage
K1b of plan T781; null when the hand table was not read: see *`lists`* below).

| `_meta` field | Meaning |
| --- | --- |
| `schema` | 1. |
| `generated` | The day a hash last moved. |
| `generated_by`, `doc` | Provenance; `doc` names this file. |
| `build` | `{version, branch, change, date}` of the build the game part was read from (`build_manifest.id`). |
| `game_read` | True when this run read the game's files; false when it kept the game part of the list before it. |
| `saved` | `{read, why, rebinds: {kb, mouse, pad}, cleared}`: whether the game's saved profile was read, and else why (`missing`, `unreadable`, or `kept` when the game's files were not read and the inputs were kept); the slots its rebinds change on actions of this build, counted by the rebind's prefix (a `kb1_mouse2` counts under `kb`), and the slots it clears. The counts are 0 when it was not read. |
| `previous` | `{version}` of the build the list was made for before this one, or null. |
| `removed` | `[{group, id, label, state}]`: listed actions of that earlier build that this build no longer has. |
| `sources`, `states` | In words: how each kind of fact is known, and what each state means. |
| `activation` | The game's activation modes: `{name: {press, hold, release, taps, press_after, release_within, words, tag}}`; `words` is empty for the modes nobody here has checked (`smart_toggle`, `hold_toggle`, `all`, `press_quicker`). `tag` is the short word a row can carry: `double tap` (more than one tap), `hold` (a name starting `hold` but `hold_toggle`, or `delayed_hold`, or a press after up to 0.25 s with no release), `hold 0.5 s` / `hold 1.5 s` (the same with a longer wait), `tap` (a release within a time, no press), and `""` for the rest (`press`, and the four unchecked modes). In 4.10: `tap`, `tap_quicker` tap; `double_tap`, `double_tap_nonblocking` double tap; `delayed_press`, `delayed_press_quicker`, `hold`, `hold_no_retrigger`, `delayed_hold`, `delayed_hold_no_retrigger` hold; `delayed_press_medium` hold 0.5 s; `delayed_press_long`, `delayed_hold_long` hold 1.5 s. |
| `hash` | 12 hex digits each: `game` (the build, the activation table, every actionmap and action as parsed, with their resolved names), `profile`, `rig` (the mode ids, the maps' live / dead / unknown, and each row's id, inputs, buttons, unbound flag and modes), `tables` (`SCOPE`, `SCOPES`, `STATES`, `SOURCES`), `code` (the builder's model and actions sections, parsed as `regen_cards.py` parses its own, the key words and the saved-profile reader included), `saved` (whether the saved profile was read, and its keyboard, mouse and gamepad rebinds with their modes as parsed; a joystick rebind does not move it; kept from the earlier list when the game's files were not read), `lists` (the hand table as read, with the tools' names it resolved; null when no table was read; kept from the earlier list when the game's files were not read). |
| `counts` | `groups`, `total` and `scopes.<id>`, each `{groups, actions, named, listed, bound, unbound, stock, cleared, hidden, new}`. `unbound` counts listed actions only; `hidden` counts actions with no menu name that are not listed. Per group and per scope: `listed = bound + unbound + stock + cleared`, and `named + hidden + (listed actions without a name) = actions`. |
| `unsorted` | Actionmaps of the game in no part of `SCOPE` (shown as `new`). Empty normally. |
| `problems` | `[{kind, map, action, inputs, defined_in?}]`: `unknown`, `wrong-map` (with `defined_in`), `multi-bind` (two or more rebinds of one device type: an action has one slot per device type, so a joystick rebind beside a gamepad one is none; since plan T790 stage B1), `no-row` (a bound input no row of `rig.json` carries), `other-device` (a rebind to a keyboard or mouse input, or to an input with no known device prefix; a gamepad rebind is not one since plan T790 stage B1, as `MOZA.xml` carries a controller block on purpose), `extra-default` (the game gives the action more than one joystick default, or one with a modifier), `unchecked` (the game's files were not read and the kept list does not hold the action), `saved-unread` and `saved-unknown` (a rebind of the saved profile with a prefix not known or an input over 100 characters, which is not applied, or for an action this build lacks in that actionmap: `{kind, map, action, inputs}`, each text of the saved profile cut to its first 100 characters and an ellipsis), `unworded-key` (`{kind, token, dev}`: a key token of any of the build's actions, or of a saved rebind, with no word in the builder's tables, once per device and token; it is shown upper-cased, letters, digits and `_` only), `more` (`{kind, of, count}`: of each of `saved-unread`, `saved-unknown` and `unworded-key` the first 100 are listed, and this counts the rest of kind `of`; with the cut, it bounds what a saved profile the game did not write can add to the list: review T792), and the lists' three: `list-unknown` (`{kind, map, action, where}`: an entry of the hand table naming an actionmap, or an action in an actionmap, this build lacks, or one not of the form `map/action`, `map` then the whole text, `action` `""`; `where` is `activities.<name>.maps` / `.first`, `contexts.<name>.maps` / `.first` / `.also`, `skip` or `words`; or `{kind, map: "", action: "", where: "tools", tool, key}`: a tool or head whose name key global.ini lacks; the entry is dropped and the run goes on), `list-unworded` (`{kind, map, action, where: "contexts.<name>"}`: an action of a context marked complete with a binding in force and neither a menu name, `words` nor `skip`; it is left out), `lists-unread` (`{kind, why}`, `why` `missing`, `unreadable` or `damaged`: the hand table was not read, and `lists` is null). Empty normally. |

**`lists`** (stage K1b of plan T781): `{activities: {<name>: {total, items}}, contexts: {<name>: {title, total,
items}}, tools: [...]}`, activities and contexts in the hand table's order. The lists are worked out from the
game's files, `MOZA.xml` and the saved profile at each build, from **every** action of the build (an unnamed one
included, which `groups` may not list); the hand table only orders, leaves out and words. `total` is always
`len(items)`: the builder cuts nothing (the service does). An item:

| Field | Meaning |
| --- | --- |
| `map`, `id` | The actionmap and the action. |
| `label` | The game's menu name, untouched; for an action with no menu name, the hand table's `words`. |
| `worded` | `true` when `label` is the hand table's words, not the game's. Absent otherwise. |
| `act` | The action's activation mode, as on a listed action. |
| `first` | `true` when the hand table's `first` put it at the head of the list. |
| `new` | `true` when the action is new since the earlier build's list (as on a listed action). |
| `inputs` | Its `inputs` (above) less the slots the user cleared: the bindings in force, every device. |

- **Rule 1, an activity's list** (`travel`, `mining`, `salvage`, `combat`, `cargo`: keyboard and mouse actions
  the rig does not carry): every action of the activity's `maps` that has a menu name or `words`, holds a
  keyboard or mouse binding in force, is not the rig's, and is not in `skip`. *Not the rig's*: its joystick
  state is not `bound`, and not a `stock` default whose live input a row of `rig.json` carries (`unbound`,
  `cleared`, and a stock default on an input no control of the rig sends, are listed; none of the last kind
  in 4.10). So a binding added to `MOZA.xml` takes its action out at the next build. `activity_list()`.
- **Rule 2, a context's list** (`ground`, `tool.<family>`, `foot`: the rig is not in hand, so no test of it):
  every action of the context's `maps`, then its `also` picks from other maps, that has a menu name or
  `words`, holds a keyboard, mouse or gamepad binding in force, and is not in `skip`. A context the table
  marks `complete` must word or skip every action of its maps (and picks) with a binding: one it does not is
  left out with a `list-unworded` problem; in the others it is left out with no problem. `context_list()`.
- **The order:** the `first` entries the rule gives, in `first`'s order, then the rest in the game's order,
  the maps in the table's order (a context's `also` picks after its maps). An action can be in two lists.
- **`tools`**: `[{class, family, name, heads?: [{class, family, name}]}]`, each tool and head of the hand
  table with the game's own name: `item_Name<class>` in global.ini, or the table's `name_key`, matched without
  regard to letter case (`grin_salvage_repair_01` is "Cambio SRT" by `item_Namegrin_salvage_01`). A tool's
  family is the longest `class` here that the item's class starts with (the service decides it; so
  `grin_multitool_01_default_salvage_repair` is a multi-tool), and a multi-tool's is its head's.
- **The hand table**, `reference/keys.hand.json` (tracked, typed by hand, the one place to change a list):
  `activities` `{<name>: {maps, first}}`, `contexts` `{<name>: {title, maps, also, first, complete?}}`,
  `tools`, `skip` and `words` (`{"map/action": text}`: the reason it is left out of every list; the words for
  an action with no menu name, which name the job, never a device, since the inputs show the keys; `words` for
  a named action are not used). `first` and `also` may be left out, and `complete` (false). It is read with a
  size bound (`HAND_MAX`, 1 MiB); a missing one, one that is not UTF-8 JSON, or one of another shape is not
  read (`read_hand()`, `hand_table()`): `lists` is null with one `lists-unread` problem, and everything else
  is as with it. An entry the build cannot place is dropped (`hand_entries()`) with a `list-unknown` problem.
- **Without the game's files** the earlier list's `lists`, `hash.lists` and its list problems are kept as they
  were. A list written before `lists` existed is still usable; one whose `lists` is of another shape is a
  damaged list.

**`scopes[]`**: `{id, name}` for `ship` ("In a ship"), `seat` ("Other seats and cameras"), `new`, `off`
("On foot, ground, menus"), in that order. `SCOPE` in `gamedata.py` sorts the actionmaps.

**`groups[]`**, one per actionmap in the game's order: `id`, `name` (the menu's name, or the id with
`unnamed: true`), `scope`, `counts`, then, except on `off` groups, `modes` (`{live, dead, unknown}`
copied from `rig.json`'s `maps`, or null when it has no entry) and `room`, then `actions`.

**`room`**: `{known, buttons: {free, maybe}, axes: {free, maybe}}`, rig row ids, a
`maybe` as `{row, modes}`. `free` is a row with nothing bound, or one idle in every mode the group is
live in; `maybe` hangs on a cell the docs leave unknown; `known` is false when the rig data knows no
live mode for the group, and then only the rows with nothing bound are listed. A row that carries a
game default still live from a ship, seat or new group counts as busy where that group is live.

**`groups[].actions[]`**, in the game's order: every action with a menu name, and one without
(`hidden: true`, its id as its label) only when it touches the stick.

| Field | Meaning |
| --- | --- |
| `id`, `label`, `desc` | The action's name, the game's menu name, its description when it is not the label again. |
| `act` | The game's activation mode, read in any letter case, or its trigger flags joined (`press+release`), or `""`. |
| `press` | The game's file gives it a mode or a trigger flag. |
| `analog` | It has an `optionGroup`, or a stock default that is an axis. An action can be both, or neither. Neither says anything about what a button can fire. |
| `keys` | The game's stock bindings `{kb, mouse, pad, js}`, a key only when non-empty; a mouse input goes under `mouse` by its own name, whichever attribute holds it. |
| `inputs` | The keyboard, mouse and gamepad bindings in force: the stock ones, with the saved profile's changes laid over them. In the order kb, mouse, pad, each device in the game's order, each input once; head tracking (`HMD_...`) left out. Absent when there is none. Each `{dev, raw, parts, axis?, mode?, src, was?}`, or `{dev, src, cleared, was}`; the fields are in the next table. |
| `state` | `bound`, `unbound`, `stock` or `cleared`, as `gamedata.slot_state()` decides it (the function `check` uses for its GHOST lines). |
| `input`, `mode`, `row` | `bound` only: the profile's input, its `activationMode` when it sets one, the `rig.json` row carrying it (absent, with a `no-row` problem, when none does). |
| `stock` | `stock` only: `{input, row?, with?}`: the default as it lands on joystick 1, its row, and the `map/action` names the profile binds to the same input. |
| `cleared` | `cleared` only: `{input, row?}`: the game default the profile removes. |
| `slot_cleared` | `unbound` only: the profile clears a joystick slot the game gives no default. |
| `new` | Not in the earlier build's list (until the next build change). |

**`inputs[]`**, one binding each (stage K1a of plan T781):

| Field | Meaning |
| --- | --- |
| `dev` | `kb`, `mouse` or `pad`, by the input's own name as `keys` files it (a mouse input the game wrote under `keyboard` is `mouse`); for a clear, the slot's device. |
| `raw` | The game's string as written; for a user's change, the saved rebind's text after its prefix. |
| `parts` | The words, one per token, modifiers first in the order written (`f5+lalt` is `["Left Alt", "F5"]`), from the tables in `gamedata.py` (`key_parts()`; the gamepad in the Xbox controller's words: `shoulderl+back` is `["LB", "View"]`). A token with no word is the game's own name, upper-cased, with an `unworded-key` problem. |
| `axis` | `true` when the last key token is an axis (`maxis_*`, `thumb[lr][xy]`). Absent otherwise. |
| `mode` | Only when this binding's activation mode is not the action's `act`: the device element's own (`v_ads_toggle` is `tap`, its gamepad element `hold`), or the saved rebind's. A device element's trigger flags without a mode (`onHold="1"`, 9 gamepad elements in 4.10, such as the scanning angle and mining power steps) are not read: they name no mode of the table. |
| `src` | `stock`, or `user` when the saved profile holds it. |
| `was` | `user` only: the stock inputs of the slot it replaced, `[{raw, parts}]`, `[]` when the slot was empty. |
| `cleared` | `user` only, `true`: the user emptied the slot. No `raw`, no `parts`. |

The game part of the builder keeps, per action, `binds` (`stock_binds()`: each stock keyboard, mouse and
gamepad input with the slot it was written in and its element's own mode), from which `inputs` are made
for every action of the build, listed or not (`game_inputs()`). **Without the game's files** the kept
list's `inputs` are kept as they were (their words checked again for `unworded-key`), the saved profile
is not applied, and `_meta.saved.why` is `kept`. A list written before `inputs` existed is still usable;
one whose `inputs` are of another shape is a damaged list.

**Counted on 2026-11-28** (build 4.10.201.48085, the profile of that morning): 50 groups, 1,104
actions, 753 named, 769 listed (119 bound, 608 not bound, 32 stock, 10 cleared), 335 hidden, no
problem and no unsorted actionmap. In ship groups 431 listed: 119 bound, 310 not bound, 1 stock
(*Weapon Preset - Fire*), 1 cleared. `tests/test_actions.py` tests the builder on an invented game part
(`tests/samples/actions_game.json`, with the input forms added in `inputs_sample()`) and small archives
it builds, the saved-profile cases on invented files in a temporary folder (named `.xml.txt`), and on the
installed game when `Data.p4k` is there (with its saved profile, read-only: no `unworded-key`,
`saved-unread` or `saved-unknown`, the 4.10 tags, `v_ads_toggle`'s modes). Counted on 2026-12-14 (build
4.10.201.48085, the saved profile of 5:36 AM): 411 listed actions have `inputs`, no problem, and
`_meta.saved` read with no keyboard, mouse or gamepad rebind. With the hand table of that day (stage K1b):
travel 25, mining 1, salvage 2, combat 36, cargo 8; ground 25, tractor beam 9, mining attachment 2, salvage and
repair 2, multi-tool 1, on foot 94; no list problem. `tests/test_actions.py` tests the two rules, the order,
`also`, an unknown entry, an unworded action, a missing and a damaged table and the tools' names on the invented
game part with an invented table (`HAND_T`, `lists_sample()`), the tracked table's shape, and, with the game,
the lists of the installed build (test 16).
