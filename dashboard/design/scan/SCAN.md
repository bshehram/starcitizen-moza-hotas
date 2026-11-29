# Scan readings on the Mining and Salvage views

A design for one Worker to build. Written 2026-11-29 between 5:54 and 6:30 AM (the clock was read)
by the Architect of queue task T062, for build 4.10.201.48085 (change 13220821).

How each fact is known: **[game]** read from the installed game's files, today unless a date is
given; **[seen]** read from a file on this PC or from a capture, today; **[ref]** from a community
source or an earlier session's note, named; **[verify]** my reasoning or an open point. Decisions
marked *mine* are open to change.

## What it is for, and what it is not

The pilot pings and the scanner shows a number. The dashboard cannot read that number (the plan,
`PLAN.md` §17, rules out reading the screen, drawing over the game and sending it input), so it
shows the other half: **a sorted list of every number this place can give, with what each one
is**, to be read at a glance from the seat.

- **Mining view:** every reading the current spot can give: each ship rock there times each
  cluster size the game allows for it.
- **Salvage view:** the readings of salvage: hull pieces, scrap fields and derelicts.

The idea came from a community app the user read about (queue task T060 audited it). The user
chose "Ideas only, from game data": nothing of that app's code or table is used here, and its
table is not a source. Every number below comes from our own readers.

Not in scope: any live number, any guess at what the pilot is looking at, any ranking by
likelihood beyond what the hero already shows, any new view.

## Where it stands

- **Designed and rendered, not built.** The block was drawn by the real page code in a scratch
  copy, with the model fields mocked, in the four arrangements: 9 scenes, 36 captures. For all 36
  a script read from the page what the fit dropped, the list's size and columns and any clipped
  name (none). **By eye** I looked at the two-target landscape capture and two whole sheets (Yela
  and the any-field Salvage list), all three before the last adjustments, and crops of the last
  renders: the not-known line, the Salvage list at ARC L4, the two-place list at Yela with two
  targets, the look-alike marks at the asteroid bases. The other sheets were not looked at one by
  one.
- **The Mining list needs no new reference data.** The Salvage list needs a new table,
  `reference/salvage.json`, which `build_reference.py` can make from records it already opens.
- **The user's one question is answered** ("The user's decision", 2026-11-29): with two targets the
  list stays and the Goal and Refine pair drops. Not yet reviewed by a second Architect.
- Not seen on the 15.6 inch panel. Nothing here was checked in a ship.

## The facts it rests on

### Rocks (already in `reference/ores.json`)

- **[game]** A rock's scan value is slot 4 of the 8 `signatures` in its entity record
  (`SSCSignatureSystemParams.radarProperties.baseSignatureParams`), read by
  `build_reference.py` (`build_ores`). All ship rock classes of one ore carry one value
  (asteroid and surface alike).
- **[ref]** A cluster reads the value times its rocks. `ores.json`'s own `_meta.lookup` says so
  and names a published example (Iron 4,270 x 4 = 17,080). Not seen by us in a ship.
- **[game]** Cluster sizes by tier: Legendary 2; Epic 2 or 3; Rare 2, 3 or 4; Uncommon 3, 4 or 5;
  Common 4, 5 or 6. Every placed ship rock has exactly one cluster preset, the one its spot row
  names **[seen: 383 spot rows, none differ]**.
- **[seen]** Counted over `ores.json` with `.claude/scbot/notes/T062/spot_readings.py`: 79 spots;
  **9 to 27 readings per spot** (12 at 32 spots, 15 at 23, 27 at Yela, 25 at the Aaron Halo);
  readings run from 6,340 to 25,800; **no two ores tie at any one spot** (the smallest gap is 30:
  Gold 7,170 and Bexalite 7,200 at Fairo). Terminus has two rock mixes, so one ore appears there
  as two rock classes with equal readings (the two places of the next point).
- **[seen]** Two spots are two places: Yela and Terminus each have two rock mixes, one whose ship
  rocks are all surface classes and one whose are all asteroid classes (a body and a belt). The
  generator already treats those as different places when it looks for look-alikes
  (`build_reference.py`, the comment at the `same_spots` rule). Ten Pyro L-point fields hold both
  kinds of rock class in one mix: one place.
- **[game]** 25 spots also hold hand-mined and ROC rocks: 3,000 and 4,000 per rock. Their
  clusters hold 10 to 25 rocks, and the x-rocks rule is not applied to them (`_meta.lookup`).
- **[verify]** Whether a reading can cover part of a cluster, after someone mined some of it.

### Salvage (new, read today)

Two probes, both with the generator's own `DataCore` reader, in `.claude/scbot/notes/T062/`:
`slot4_scan.py` (every entity class with slot 4 above zero: 1,736 of 30,083, in 42 s) and
`groups_probe.py` (what the placement presets place).

- **[game]** The 49 `HarvestableProviderPreset` records that place the rocks also place salvage:
  22 of them carry four more groups, `Salvage_FreshDerelicts`, `Salvage_BrokenShips_Poor`,
  `_Normal` and `_Elite`. `build_ores` skips them today (it keeps three group names).
- **[game]** What they place:

  | Group | Entity classes | Value each | Cluster |
  | --- | --- | --- | --- |
  | `Salvage_BrokenShips_*` | 19 `SalvageableRepairable_ShipDebris_{S,M,XL}_*` | 2,000 | a fixed 2 or 3 (nine presets, `Salvage_Cluster_*`) |
  | `Salvage_FreshDerelicts` | `SalvageScrap_ReclaimerMultiGeo` | 2,000 | 3 to 15 in Stanton and Nyx (`SalvageScrap`), 5 to 15 in Pyro (`SalvageScrap_Pyro`) |
  | `Salvage_FreshDerelicts` | `SalvageableDebris_AvengerTitan`, `_AresInferno`, `_Redeemer`, `_C2`, `_890` | 1,700, 1,850, 2,000, 2,400, 3,000 | none: one at a time, a small share |

- **[game]** Joined with `ores.json`'s `spots[].mixes`: **56 of the 79 spots have salvage** (every
  spot in space, and Yela and Terminus through a belt mix); the 23 without are planet and moon
  surfaces. Every one of the 56 has hull pieces in 2s and 3s and a scrap field; 27 of them also
  have one or two derelict classes. Six presets with salvage belong to no spot of the table
  (`HPP_Lagrange_Occupied`, `HPP_ShipGraveyard_001` and four more).
- **[game]** So by these records salvage reads 4,000 or 6,000 (hull pieces), 6,000 to 30,000 in
  steps of 2,000 (a scrap field), or one of five values from 1,700 to 3,000 (a derelict).
  **No multiple of 2,000 equals any ship-rock reading**, and every rock reading is above 6,339.
- **[ref]** That a group of pieces reads the sum: memory `sc-4103-gameplay-facts` ("scan
  signature in multiples of 2,000"; the Wiki API's Glaciem Ring page listed "wreck salvage 4,000 /
  6,000", which is the 2 and 3 above). Not seen by us in a ship.
- **[game]** 1,357 cargo container classes (`entities/scitem/carryables/tractorbeamonly/`) carry
  1,700 in the same slot, the value of the Avenger Titan derelict. **[verify]** whether a ping
  shows a container that way.
- **[verify]** What a "fresh derelict" class looks like in space (a whole hull, or its debris):
  the page calls it "Derelict" and names the class as the game does.
- A contract's wreck is another kind of record (`*_Unmanned_Salvage` ships): **[game]** those
  carry no value in this slot (T060's table), so the list has no row for them.

## The design

### One block for both views

A full-width pane, `scan`, in the look's own parts: a caption in the accent, a key on the right,
and the rows as **a sorted list that runs down each column and on to the next** (a list, not a
grid: the eye goes down a column to find a number). A row is the number (26 px, the brightest
thing in the pane), what it is (21 px) and how many (x3). A quiet foot line carries what is not in
the rows. Stylesheet: [`scan.css`](scan.css), tokens only, nothing under 18 px.

Two marks, each with its words in the key (a color alone never carries meaning here):

- a filled diamond and the accent: **a plan target**;
- the sign for "about equal" and the text color: **within 1% of a target's reading**: the
  look-alikes. When a spot has targets and no look-alike the key says "none within 1%".

### Mining

- **Where:** directly under the hero (the target ores' large readings), above the Goal and Refine
  pair. The hero is "the numbers I want"; the list is "every number here".
- **Rows:** every (ore, cluster size) of the spot's ship rocks, ascending by number, then by name;
  one row per (ore, size) even when two rock classes give it.
- **A spot that is two places** (Yela, Terminus) keeps the one list, with a small caption opening
  each place's rows: "Surface", then "Asteroids". The caption flows in the columns with its rows
  and never ends a column. A look-alike is marked only among the rows of the target's own place.
- **Title:** "Readings at ARC L4". **Foot:** what else reads here and is not a ship rock, from the
  salvage table and the spot's hand and ROC rocks: "Not ship rocks: salvage reads in 2,000s (4,000
  or 6,000 is 2 or 3 hull pieces, up to 30,000 a scrap field), 3,000 a derelict."
- **It replaces the "Look-alikes here" sentence** (*mine*). The marks say the same, in place, and
  the key says "none within 1%" where the sentence said "None within 1% at ARC L4."
- **No plan targets** (`ores_from` is "spot"): the same list with no marks and no key.
- **Spot not known** (`spot_known` false): no list. One line stands in its place, "Readings here:
  Spot not in the ore table: no list of readings, and look-alikes are unknown.", and the
  look-alike pane is not drawn (the line says it).
- **`data-cut`:** the list is 2, before the main pair in the page; its foot is 5; the one-line
  note is 2. So the fit drops, in order: controls past the first six (7), the head's timer chip
  (6), the foot (5), the Refine pane (4), the controls strip and the compact contract (3), then
  the Goal and Refine pair, **then the list**, then the third and second target ore (all 2, the
  later block first). The fit's last step puts back whatever then has room, most important first.

What that does, measured on the captures (view region 1140 x 891 with the terminal on in
landscape, 1080 x 863 in portrait; "controls 6" means the strip cut to six):

| Targets, spot | Landscape, terminal on (square) | Landscape, off (wide) | Portrait, terminal on (square) | Portrait, off (tall) |
| --- | --- | --- | --- | --- |
| 1 target, 15 readings | list 188 px, 4 columns; all else stays, foot dropped | 5 columns; everything | 4 columns; controls 6, foot dropped | 3 columns; controls 6, foot dropped |
| **2 targets, 15 readings** | **list stays; Goal and Refine dropped**; controls 6 | list stays; Goal and Refine dropped | list stays; Goal, Refine **and controls** dropped | everything |
| 3 targets, 15 readings | **list dropped**, Goal and Refine dropped; three ores and controls 6 | list, pair and controls dropped | list, pair and controls dropped | list stays; controls dropped |
| 1 target, 27 readings in two places (Yela) | list 317 px; controls and foot dropped | 7 columns, 219 px; controls 6 | list 317 px; controls dropped | 3 columns, 438 px; controls dropped |
| 2 targets, 27 readings in two places | list 317 px; pair and controls dropped | 259 px; pair and controls dropped | pair and controls dropped | controls 6, foot dropped |
| 1 target, 25 readings (the asteroid bases, nine look-alikes) | list 325 px with its foot; controls dropped | 7 columns, 228 px; controls 6 | list 325 px; controls dropped | 402 px; controls dropped |
| Spot not known | one line, 35 px; nothing dropped | same | same | same |

**So the list displaces:** always the look-alike sentence; with two targets the Goal and Refine
pair (and in portrait with the terminal on the controls strip too); at a spot with 25 or more
readings the controls strip even with one target; with three targets nothing, because the list
itself goes and the hero's nine readings stand alone.

### Salvage

- **Where:** under the "Next" line, above the contract and the sell pane.
- **Rows at a known spot** ("Scan readings at ARC L4"): what the records place there, ascending:

  | Number | What | How many |
  | --- | --- | --- |
  | 3,000 | Derelict · 890 | |
  | 4,000 | Hull pieces | x2 |
  | 6,000 | Hull pieces | x3 |
  | 6,000+ | Scrap field, up to 30,000 | x3 to x15 |

- **No wreck or spot known** ("Scan readings · any field"): the same list over every preset: the
  five derelicts (1,700 Avenger Titan, 1,850 Ares Inferno, 2,000 Redeemer, 2,400 C2, 3,000 890),
  then the hull pieces and the scrap field. A known spot with no salvage placed (a moon's surface)
  gets this list too. The view cannot know which wreck the pilot is at; it never claims to.
- **Foot:** "Every hull piece and scrap piece reads 2,000: reading ÷ 2,000 = pieces. A lone 1,700
  can also be a cargo container."
- **`data-cut`:** 3, before the controls in the page, so the sell pane (4) and then the controls
  (3) go before it, and the contract and the Goal figures stay after it. Its foot is 5.
- **Measured:** 2 columns and 163 to 228 px with the terminal on, 4 columns and 130 to 163 px in
  the wide shape. With the eight-row list in portrait with the terminal on, the sell pane and one
  control are dropped; in every other shape only controls past the first six go, or nothing.
- A missing or unreadable `salvage.json`: no block, and the view is as today.

### The data

**`reference/salvage.json`, new** (a new output of `build_reference.py`, main map `pieces`; no
hand file is needed). `ores.json` is not touched (*mine*: its reader recognizes rows by their
keys, and a new shape there would be a trap).

```json
{"_meta": {"build": "4.10.201.48085", "lookup": "...", "unknown_groups": [],
           "counts": {"pieces": 25, "presets": 22, "spots": 56}, "hand_keys": []},
 "pieces": {
   "SalvageableDebris_890": {"kind": "derelict", "name": "890", "signature": 3000, "src": "game"},
   "SalvageScrap_ReclaimerMultiGeo": {"kind": "scrap", "name": null, "signature": 2000, "src": "game"},
   "SalvageableRepairable_ShipDebris_S_Avenger_Wingtip": {"kind": "hull piece", "name": null, "signature": 2000, "src": "game"}},
 "spots": {
   "arc-l4-field": {"name": "ARC L4", "mixes": ["HPP_Lagrange_F"], "src": "game", "readings": [
     {"kind": "derelict", "piece": "SalvageableDebris_890", "name": "890", "signature": 3000, "min": 1, "max": 1, "scan_min": 3000, "scan_max": 3000},
     {"kind": "hull piece", "signature": 2000, "min": 2, "max": 2, "scan_min": 4000, "scan_max": 4000},
     {"kind": "hull piece", "signature": 2000, "min": 3, "max": 3, "scan_min": 6000, "scan_max": 6000},
     {"kind": "scrap", "signature": 2000, "min": 3, "max": 15, "scan_min": 6000, "scan_max": 30000}]}},
 "any": {"readings": ["... the same shape, over every preset ..."]},
 "others": {"cargo_container": {"signature": 1700, "classes": 1357, "src": "game"}}}
```

How the generator reads it (all from `Data\Game2.dcb`, already open):

1. In the loop over `HarvestableProviderPreset` records, keep the groups whose `groupName` starts
   with `Salvage_`. For each harvestable with a weight above zero, the entity class is found as
   for rocks (`harvestable` through the `HarvestablePreset` record's `entityClass`, else
   `harvestableEntityClass`). Its cluster preset's `clusterParamsArray` gives `(minSize, maxSize)`
   pairs; no `clustering` means one at a time.
2. **Kind, from the game's own group names:** `Salvage_FreshDerelicts` without clustering is a
   `derelict`, with clustering `scrap`; `Salvage_BrokenShips_*` is a `hull piece`. A group that
   starts with `Salvage_` and is none of these is listed in `_meta.unknown_groups`, printed, and
   left out of the readings.
3. **Signature:** slot 4, as for rocks (`dc.record(<class>, 3)` reaches it). A class with no value
   is left out and counted in `_meta.counts.no_signature`.
4. **Name** of a derelict: the class name after its first `_`, split at each lower-to-upper step
   ("AresInferno" to "Ares Inferno"). No ship table is consulted.
5. **Readings of a set of presets:** one row per derelict class; one row per distinct `(signature,
   min, max)` over the hull pieces' cluster entries; one row per scrap class with the smallest
   `min` and the largest `max` of its cluster entries. `scan_min` and `scan_max` are the signature
   times `min` and `max`. Sorted by `scan_min`, `scan_max`, `kind`, `name`.
6. **`spots`:** for each spot of the finished ore table, the readings of its `mixes`; a spot with
   none is left out. **`any`:** the readings of every preset.
7. **`others.cargo_container`:** over the entity classes whose record file is under
   `libs/foundry/records/entities/scitem/carryables/tractorbeamonly/`: when all with a value in
   slot 4 share one, that value and their count; otherwise the key is absent.

`--check` covers it as it covers every output: `salvage` joins `OUTPUTS` and `MAIN_MAP`, so
`--check` rebuilds it in memory and names it when the file would change, and `guard()` refuses a
hand edit. Editing the generator moves `_meta.generator` in **every** table, so the Worker runs
the generator once and commits all of `reference/*.json` (each other table changes only in
`_meta.generator` and `_meta.generated`).

**`scdash/refdata.py`**, two lookups, each cached per spot as `mining()` is:

- `spot_scan(spot)` returns `{"spot_known", "name", "groups": [{"label", "rows": [{"scan", "ore",
  "rocks", "alike": [(ore, scan)]}]}], "hand": [3000], "vehicle": [4000]}`. A row comes from a
  spot's ship row and that rock's own cluster sizes, one per (ore, rocks) in a group, ascending
  by scan then ore; `alike` is that rock class's look-alikes whose `same_spots` holds this spot.
  **Groups:** one, with a null label, unless the spot has several mixes, every mix's ship rocks
  are of one setting, and the settings differ: then one group per mix, labeled "Surface" or
  "Asteroids", surface first. `_ores_hook` drops a spot row's `mix` today and has to keep it.
  `hand` and `vehicle` are the distinct signatures of the spot's rocks of those modes (empty
  lists when it has none).
- `salvage_scan(spot)` returns `None` when the table is missing, else `{"here", "name",
  "readings", "cargo"}`: the spot's readings and `here` true, or `any`'s and `here` false.

**`scdash/views.py`**, the model fields (STATE.md's conventions: figures are worded strings):

```json
"scan": {"title": "Readings at CRU L5",
         "groups": [{"label": null, "rows": [
                  {"scan": "7,080", "name": "Beryl", "count": "×2", "target": true, "near": false},
                  {"scan": "10,620", "name": "Beryl", "count": "×3", "target": true, "near": false},
                  {"scan": "11,655", "name": "Agricium", "count": "×3", "target": true, "near": false},
                  {"scan": "16,960", "name": "Copper", "count": "×4", "target": false, "near": false}, "…"]}],
         "more": 0,
         "foot": "Not ship rocks: salvage reads in 2,000s (4,000 or 6,000 is 2 or 3 hull pieces, up to 30,000 a scrap field), 1,700 a derelict."},
"scan_note": null
```

| View | Key | Rule |
| --- | --- | --- |
| mining | `scan` | Null when the spot is not known or has no ship rows. `groups` as `spot_scan` gives them (a label is null, "Surface" or "Asteroids"). `target`: the view shows plan targets (`ores_from` is "plan") and the row's ore is one. `near`: not a target, and some target row **of the same group** lists this (ore, reading) in its `alike`. At a one-place spot those are exactly the pairs today's sentence names. |
| mining | `scan_note` | The sentence above when `spot_known` is false and the view has ores to show; else null. |
| mining | `alike` | Unchanged in the model. The page draws it only when `scan` and `scan_note` are both null. |
| salvage | `scan` | From `salvage_scan(spot)`, the spot found as Mining finds its own (`_spot`). `{"title", "here", "groups", "more", "foot"}` with one group and a null label; null when the table is missing. Rows: a derelict is "Derelict · 890" with no count; hull pieces "Hull pieces", "×2"; scrap "6,000+", "Scrap field, up to 30,000", "×3 to ×15". |

- **The Mining foot**, in this order, joined with ", " after "Not ship rocks: " and closed with a
  period; null when no part applies: (1) when the salvage table has the spot and its hull pieces
  and scrap share one signature: "salvage reads in 2,000s (4,000 or 6,000 is 2 or 3 hull pieces,
  up to 30,000 a scrap field)", each bit only when its rows exist; (2) "1,700 or 1,850 a derelict"
  over the distinct derelict values; (3) "3,000 each hand deposit"; (4) "4,000 each ROC deposit".
- **The Salvage foot:** the first sentence when every hull piece and scrap row shares one
  signature (worded with it), the second when `cargo` is set (worded with it).
- **Bounds:** at most `MAX_SCAN_ROWS` = 40 rows over all groups (today's most is 32, the two
  groups of Terminus), the rest counted in `more`; at most 4 groups;
  a name is the table's, cut at 40 characters; a title at 80; a foot at 240, cut at a whole part.
- **Nothing from the log is in the block.** Names come from the reference tables; a target from
  the plan is only matched against them. The page draws every string as a text node (`h()`,
  `t()`), as the views' rules require.

**The page** (`web/app.js`, `web/style.css`): one builder for the block (title, key, list, foot)
and one for the note line; `vMining` adds it after the hero with cut 2 and stops drawing the
look-alike pane when `scan` or `scan_note` is set; `vSalvage` adds it after "Next" with cut 3 and
the class `scan--words` (wider columns). The stylesheet takes `scan.css` as it is. The mockup's
prototype of both is in the git-ignored `data/design/scan/build_mock.py` (the `JS` string): it
shows the markup the stylesheet expects; it is not the build, and its `near` rule is a shortcut
(1% of a target's reading within the group) that agrees with the table in the scenes captured.

### When something fails

| Case | Result |
| --- | --- |
| `salvage.json` missing or not JSON | `salvage.scan` null, no block; the Mining foot has no salvage part. `RefData.loaded` says "salvage (missing)". |
| `ores.json` missing | As today: no ores, the view's empty block; `scan` and `scan_note` null. |
| A spot row names a rock the table lacks, or a rock with no signature or no cluster | That row is skipped; the others are listed. |
| A model from an older service (no `scan` key) | The page draws the view as today, the look-alike pane included. |
| More than 40 rows | 40 drawn, "and N more" at the end of the title's key. Not rendered in the mockup. |

## The user's decision

| # | Question | Recommendation | The other option | Answer |
| --- | --- | --- | --- | --- |
| 1 | With **two target ores**, the Mining view cannot hold the list, the Goal and Refine pair and the controls together. Which gives way? | **The list stays and the Goal and Refine pair drops** (sheet `m2.png`). While prospecting, "what is that number" is the question; the goal figures are on the Now view and do not move while mining (the log cannot see ore), and where to refine is on the Travel and Refinery views. In portrait with the terminal on, the controls strip drops too. | The list drops first: with two or more targets the view is exactly today's, and the list shows only with one target or in portrait with the terminal off. It costs the list on the plan's own two-ore runs. | **The recommendation:** "Drop Goal/Refine" (the user, 2026-11-29 about 6:38 AM, asked by SCBOT-1 with `m2.png`). |

Decided here, *mine*: the list replaces the look-alike sentence; with three targets the list goes
before any ore does; derelicts are named as the game names them, not "small / medium / large";
the Mining foot mentions salvage; the coincidences below are not marked.

## Only the user can check (in a ship, any session)

1. A ping on a cluster of rocks reads the value times the rocks (Iron x4 = 17,080).
2. Hull pieces read 4,000 or 6,000, and a scrap field a multiple of 2,000.
3. A lone cargo container reads 1,700 on the same scanner.
4. What a 1,700 to 3,000 "derelict" is when found.
5. A cluster someone has mined part of: does the reading drop?

## Considered and left out

- **A row's chance and the ore's share.** The hero has them for the targets; in the list they
  would double the width of every row.
- **Marking the six readings a pile of other things could equal** (1,700 x 4 = 6,800 = Lindinium
  x2, x6 = 10,200 = Lindinium x3, x9 = 15,300 = Laranite x4; 2,400 x 3 = 7,200 = Bexalite x2, x6 =
  Bexalite x4, x8 = Aslarite x5 **[seen: computed]**). Derelicts come one at a time by the
  records, so only cargo containers could add up, and that is unverified.
- **The list inside the right-hand pane**, in place of the look-alike sentence: two columns there
  make it 100 px taller, and the fit drops that pane first in a full view.
- **Salvage rows in `ores.json`'s spots:** see "The data".
- **A list for hand and ROC rocks:** their clusters are 10 to 25 rocks and the rule is not known
  to hold for them; the foot gives the per-rock values.
- **Reading the number from the screen:** out of scope (`PLAN.md` §17).

## The mockup and its captures

Git-ignored, in `dashboard/data/design/scan/`: `build_mock.py` patches a scratch copy of the page
(real `app.js` and `style.css` plus `scan.css`, the model fields mocked from the game's numbers),
`shoot.py` runs the test harness of that copy (a real service on a free port, a sanitized sample
log, a plan per scene, headless Edge) and writes `shots/` (36), `sheets/` (the four shapes of one
scene, half size) and `shoot.log` (what each capture dropped, the list's size and columns, any
clipped name: none). Scenes: `m1`, `m2`, `m3` (one, two, three targets at ARC L4), `yela`,
`yela2` (27 readings in two places), `bases` (25 readings, nine look-alikes, the longest spot
name), `unknown`, `s_here`, `s_any`. To run it again: copy `dashboard/scdash`, `web`, `reference` and `tests` to a
folder outside the repo, then `python build_mock.py <copy>` and `python shoot.py <copy>`.

**Not captured:** a Salvage view with a contract (no sample log has one); an alert or a hand-pick
bar above the view (each takes about 70 px from the region); the narrow arrangement (a window under 860 px wide) and the 2560 x 1300 tab; a rig color
other than the default; the list with `more` above zero.

## Build brief (one Worker)

**Goal.** Build the scan lists as this file describes: the salvage table, the two lookups, the
model fields, the block on both views, their tests and the docs.

**Read first.** This file and `scan.css`; `dashboard/STATE.md` (`mining`, `salvage`, the
conventions); `dashboard/CLAUDE.md`, "The page (stage 3)" (blocks, `data-cut`, the fit);
`build_reference.py` from `build_ores` to `assemble_ores`, `main`, `write_outputs`;
`scdash/refdata.py` (`_ores_hook`, `mining`); `scdash/views.py` (`mining_view`, `salvage_view`);
`web/app.js` (`vMining`, `vSalvage`, `fit`); `tests/test_reference.py`, `tests/test_views.py`,
`tests/test_page_browser.py` (`Scene`, `SMALL_TYPE`); the two probes in
`.claude/scbot/notes/T062/` and `data/design/scan/build_mock.py`.

**Files owned.** `dashboard/reference/build_reference.py`, `dashboard/reference/*.json` (through
the generator only), `dashboard/scdash/refdata.py`, `dashboard/scdash/views.py`,
`dashboard/web/app.js`, `dashboard/web/style.css`, `dashboard/tests/test_reference.py`,
`test_views.py`, `test_page_browser.py`, `test_page_static.py`, `dashboard/STATE.md`,
`dashboard/CLAUDE.md` and `dashboard/README.md` where they list the tables.
**Not owned:** `dashboard/PLAN.md` (the lead's: its "Reference data" table gains a row),
`dashboard/design/`, every other file.

**Order.** (1) The generator and `salvage.json`; run it, then `--check`. (2) The lookups and the
model, with their tests. (3) The page and the stylesheet, with theirs. (4) The docs. If the lead
splits it in two, the cut is after (2).

**Easy to break.**

- No text under 18 px and no color outside the tokens (`test_page_static.py` fails on both).
- Every string into the page as a text node; no `innerHTML`.
- The list is not drawn on the tick, and its block is rebuilt only when its data changes.
- `ores.json` changes in `_meta.generator` and `_meta.generated` only.
- The generator reads the game's files only; no community table is a source, and nothing is
  copied from the app T060 audited.
- `near` comes from the look-alikes the table already holds, not from a second 1% rule.
- Do not renumber another block's `data-cut`.
- Read the clock before writing a time; American English.

**Done when** (each can fail):

1. `python dashboard/reference/build_reference.py --check` says every file is up to date, one
   file more than it counted before the build, and `git diff --stat` on the other eight tracked
   tables shows two changed lines each.
2. For this build `salvage.json` holds: 56 spots, each a key of `ores.json`'s spots; derelict
   signatures exactly 1,700, 1,850, 2,000, 2,400 and 3,000; hull pieces only with `min == max` in
   {2, 3}; scrap 3 to 15 at `arc-l4-field` and 5 to 15 at `pyr1-l1-field`; `unknown_groups`
   empty; the cargo value 1,700 over 1,357 classes. A test pins these, skipped on another build.
3. For **every** spot of `ores.json`, the rows of `mining.scan` equal a list a test computes for
   itself from the raw JSON (signature times each size, one row per ore and size in a group,
   ascending): 9 to 25 rows at the 77 one-group spots; at `yela` a "Surface" group of 13 and an
   "Asteroids" group of 14; two groups at `terminus`; one group at `pyr1-l1-field`.
4. For every one-group spot and each of its ores as the one target, the `near` rows are exactly
   the (ore, reading) pairs `refdata.mining()` gives in `alike_here`: nine at
   `stanton-asteroid-mining-bases` with Aluminum (Ice, Iron and Silicon at 4, 5 and 6 rocks),
   three at `fairo` with Gold (Bexalite). At `yela` with Agricium there is none (the Titanium that
   reads within 1% is in the other group); at `terminus` with Agricium the three Titanium rows of
   the "Surface" group and none of the "Asteroids" group.
5. `spot_known` false gives `scan` null and the note; a renamed `salvage.json` gives
   `salvage.scan` null and both views still build; 60 synthetic readings give 40 rows and
   `more` 20.
6. In the browser tests, the two-target scene at 1920 x 1080 with the terminal on draws 15
   `.scan__row`, 6 of them targets, no `.scan__what` wider than its box, the look-alike pane
   absent and the main pair cut; a Yela scene draws the two captions inside the one list; the three-target scene cuts the list and no ore; at 1080 x 1920
   with the terminal off nothing is cut in the two-target scene; a row name holding
   `<img src=x>` appears as those characters; the small-type sweep passes on both views.
7. The whole suite passes (`python -m unittest discover -s dashboard/tests`), and the Worker has
   looked at its own captures of Mining and Salvage in the four shapes beside `sheets/m2.png` and
   `sheets/s_any.png`.

**How it will be attacked.** A reviewer should try first: a spot with two mixes (repeats); the
sort (a string sort puts "10,620" before "7,080"); a target named in another letter case; a plan
target that is not at the spot; `ores_from` "spot" (no marks); the put-back step of the fit (a
block restored above a more important one); the list on the tick; a hostile name; a
`salvage.json` with an unknown group; the other tables' bytes after the generator ran.

**Report.** What was built, the suite's count and time, the `--check` line, the captures' folder,
what differs from this file and why, and what was not checked.
