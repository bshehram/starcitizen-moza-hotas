# Scan readings on the Mining and Salvage views

A design for one Worker to build. Written 2026-11-29 between 5:54 and 6:30 AM (the clock was read)
by the Architect of queue task T062, for build 4.10.201.48085 (change 13220821).

**Amended on 2026-11-29 from 12:28 PM (the clock was read) by the reviewer, queue task T067,** with
the user's answer of about 12:28 PM: the lists also hold the reading of a lone rock and of a lone
hull piece. The body below is the amended design and is complete in itself; "Review of 2026-11-29
(T067)" at the end is the record of how it came about.

How each fact is known: **[game]** read from the installed game's files, today unless a date is
given; **[seen]** read from a file on this PC or from a capture, today; **[ref]** from a community
source or an earlier session's note, named; **[verify]** my reasoning or an open point. Decisions
marked *mine* are open to change.

## What it is for, and what it is not

The pilot pings and the scanner shows a number. The dashboard cannot read that number (the plan,
`BUILD-HISTORY.md` §17, rules out reading the screen, drawing over the game and sending it input), so it
shows the other half: **a sorted list of every number this place can give, with what each one
is**, to be read at a glance from the seat.

- **Mining view:** every reading the current spot can give: each ship rock there times each
  cluster size the game allows for it, and the rock alone where the game does not always
  cluster it.
- **Salvage view:** the readings of salvage: hull pieces (alone, in twos and in threes), scrap
  fields and derelicts.

The idea came from a community app the user read about (queue task T060 audited it). The user
chose "Ideas only, from game data": nothing of that app's code or table is used here, and its
table is not a source. Every number below comes from our own readers.

Not in scope: any live number, any guess at what the pilot is looking at, any ranking by
likelihood beyond what the hero already shows, any new view.

## Where it stands

- **Designed and rendered, not built.** The block was drawn by the real page code in a scratch
  copy, with the model fields mocked, in the four arrangements. The set of record is round 2's
  (T067, 2026-11-29, on `main` at `2109eb8`, with the lone rows): 12 scenes, 48 captures. For all
  48 a script read from the page what the fit dropped, the list's size and columns and any
  clipped name (none). **By eye** the reviewer looked at one crop of the last renders: the 35-row
  list at Terminus with its two captions and its marks, the "and 6 more" key, and the nine-row
  Salvage list with its two rows at 2,000. The other round-2 sheets were not looked at one by
  one. T062 had looked at the first set's two-target capture, two whole sheets and four crops.
- **The Mining list needs two new keys in `reference/ores.json`** (the chance of clustering and
  the lone reading); the Salvage list needs a new table, `reference/salvage.json`.
  `build_reference.py` can make both from records it already opens.
- **The user's two questions are answered** ("The user's decision", 2026-11-29): with two targets
  the list stays and the Goal and Refine pair drops; and the lists show the lone readings now,
  from the game's records.
- **Reviewed on 2026-11-29 by a second Architect (queue task T067)**, who then folded the
  review's amendment and the user's second answer into this file. The record is "Review of
  2026-11-29 (T067)" at the end; the body needs nothing from it. The amended body has not had a
  second reader of its own.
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
- **[game]** Each cluster preset also carries a chance of clustering, `probabilityOfClustering`:
  25 on the Legendary preset, 40 on the Epic one, 100 on the Rare, Uncommon and Common ones (read
  by `.claude/scbot/notes/T067/probe2.py`). So a Legendary or an Epic rock does not always come
  in a cluster. **[ref]** The Star Citizen Wiki API prints the value as a chance beside the sizes
  ("Quantainium Deposit Signature: 3170 Cluster: 2-2 (25%)": its page for a Stanton mining base,
  4.10.3-LIVE.13165946, read 2026-11-29).
- **[game], not yet seen in a ship:** a rock that does not cluster stands alone and reads its
  bare value: 3,170 (Quantainium), 3,185 (Stileron), 3,200 (Savrilium), 3,370 (Ouratite), 3,385
  (Riccite), 3,400 (Lindinium). Ten ship rock classes, at 31 of the 79 spots. The user has seen
  lone pings in the game and gave no values (2026-11-29, through the lead), so no single one of
  these readings counts as seen.
- **[seen]** Counted over `ores.json` with `.claude/scbot/notes/T067/ores_check.py`, the lone rows
  added: 79 spots; **11 to 26 rows at the 77 one-place spots** (12 at 33 spots, 15 at 18, 26 at
  the Aaron Halo and at Stanton's asteroid mining bases), **29 at Yela and 35 at Terminus** (the
  two places of the next point; an ore that is in both places has its rows in both); 75 distinct
  readings, from 3,170 to 25,800; **no two ores tie at any one spot** (the smallest gap is 30:
  Gold 7,170 and Bexalite 7,200 at Fairo). No place holds two Legendary or two Epic ores, so no
  lone reading is within 1% of another ore's there.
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
  | `Salvage_BrokenShips_*` | 19 `SalvageableRepairable_ShipDebris_{S,M,XL}_*` | 2,000 | a fixed 2 or 3 (nine presets, `Salvage_Cluster_*`), each with a chance of clustering under 100 (0.1 to 0.8), so also one alone |
  | `Salvage_FreshDerelicts` | `SalvageScrap_ReclaimerMultiGeo` | 2,000 | 3 to 15 in Stanton and Nyx (`SalvageScrap`), 5 to 15 in Pyro (`SalvageScrap_Pyro`) |
  | `Salvage_FreshDerelicts` | `SalvageableDebris_AvengerTitan`, `_AresInferno`, `_Redeemer`, `_C2`, `_890` | 1,700, 1,850, 2,000, 2,400, 3,000 | none: one at a time, a small share |

- **[game]** Joined with `ores.json`'s `spots[].mixes`: **56 of the 79 spots have salvage** (every
  spot in space, and Yela and Terminus through a belt mix); the 23 without are planet and moon
  surfaces. Every one of the 56 has hull pieces (alone, in 2s, in 3s) and a scrap field; 27 of them also
  have one or two derelict classes. Six presets with salvage belong to no spot of the table
  (`HPP_Lagrange_Occupied`, `HPP_ShipGraveyard_001` and four more).
- **[game]** So by these records salvage reads 2,000, 4,000 or 6,000 (hull pieces), 6,000 to 30,000 in
  steps of 2,000 (a scrap field), or one of five values from 1,700 to 3,000 (a derelict).
  **No multiple of 2,000 equals any ship-rock reading**, and every cluster of rocks reads above 6,339.
  A lone hull piece's 2,000 is also the Redeemer derelict's value. A lone Epic or Legendary rock
  reads 3,170 to 3,400, which no multiple of 2,000 equals either.
- **[game], not yet seen in a ship:** a hull piece that does not cluster stands alone and reads
  2,000 (the user has seen lone pings, with no values).
- **[verify]** The scale of `probabilityOfClustering`. The ship presets hold 25, 40 and 100 and
  both scrap presets 100, which read as percent. The nine hull presets hold 0.1 to 0.8: as a
  fraction that is 10% to 80% (what the Wiki API prints: "Cluster: 3-3 (50%)" for 0.5), as
  percent it is under 1%. Nothing in the records says which. **The design does not depend on
  it:** a value under 100 means "not always", so the lone row is listed either way, and no
  chance is shown beside any row of either list.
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
  one row per (ore, size) even when two rock classes give it. A rock whose cluster preset's
  chance is under 100 (the Epic and Legendary ores today) also has a row at ×1, its bare value.
  A lone row has no mark of its own (*mine*): every row of the list rests on a rule not yet
  seen in a ship, and the key stays at two marks.
- **A spot that is two places** (Yela, Terminus) keeps the one list, with a small caption opening
  each place's rows: "Surface", then "Asteroids". The caption flows in the columns with its rows
  and never ends a column. A look-alike is marked only among the rows of the target's own place.
- **Title:** "Readings at ARC L4". **Foot:** what else reads here and is not a ship rock, from the
  salvage table and the spot's hand and ROC rocks: "Not ship rocks: salvage reads in 2,000s (2,000,
  4,000 or 6,000 is 1, 2 or 3 hull pieces, up to 30,000 a scrap field), 3,000 a derelict."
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

What that does, measured on round 2's captures (the page of `main` at `2109eb8` with the block
added; view region 1140 x 891 with the terminal on in landscape, 1080 x 863 in portrait;
"controls 6" means the strip cut to six; "pair" is Goal and Refine):

| Targets, spot | Landscape, terminal on (square) | Landscape, off (wide) | Portrait, terminal on (square) | Portrait, off (tall) |
| --- | --- | --- | --- | --- |
| 1 target, 15 rows (ARC L4) | list 188 px, 4 columns; all else stays, foot dropped | 5 columns; everything | 4 columns; controls 6, foot dropped | 3 columns; controls 6, foot dropped |
| **2 targets, 15 rows** | **list stays; pair dropped**; controls 6, foot dropped | list stays; pair dropped; controls 6 | list stays; pair **and controls** dropped | everything |
| 3 targets, 15 rows | **list dropped**, pair dropped; three ores and controls 6 | list, pair and controls dropped | list, pair and controls dropped | list stays; controls and foot dropped |
| 1 target, 29 rows in two places (Yela) | list 318 px; controls and foot dropped | 7 columns, 220 px; controls 6, foot dropped | list 318 px; controls and foot dropped | 3 columns, 476 px; pair and foot dropped, controls 6 |
| 2 targets, 29 rows in two places (Yela) | list 318 px; pair, controls and foot dropped | 260 px; pair and controls dropped | **list dropped**, controls dropped; the pair stays | 548 px; controls dropped |
| 1 target, 26 rows (the asteroid bases, nine look-alikes) | list 325 px with its foot; controls dropped | 7 columns, 228 px; controls 6 | list 325 px; controls dropped | 402 px; controls and foot dropped |
| 1 target, 35 rows in two places (Terminus) | list 382 px; pair and foot dropped, controls 6 | 7 columns, 292 px; controls dropped | list 445 px; pair and controls dropped | 624 px; pair and controls dropped |
| 2 targets, 35 rows in two places (Terminus) | **list dropped**, controls dropped; the pair stays | 292 px; pair and controls dropped | **list dropped**, controls dropped; the pair stays | 624 px; controls dropped |
| Spot not known | one line, 35 px; nothing dropped | same | same | same |

**So the list displaces:** always the look-alike sentence; with two targets the Goal and Refine
pair (and in portrait with the terminal on the controls strip too); at a spot with 26 or more
rows the controls strip even with one target, and at Terminus the pair as well; with three
targets nothing, because the list itself goes and the hero's nine readings stand alone.

**Where the list does not fit at all, it goes and the pair comes back.** That is the fit doing
its work, and it happens at the two two-place spots with two targets: at Terminus with the
terminal on, either way up, and at Yela in portrait with the terminal on (there by about a pixel
on the page of the day; the first set, two rows shorter, had the list stay). The user's choice
for two targets holds wherever the list fits.

### Salvage

- **Where:** under the "Next" line, above the contract and the sell pane.
- **Rows at a known spot** ("Scan readings at ARC L4"): what the records place there, ascending:

  | Number | What | How many |
  | --- | --- | --- |
  | 2,000 | Hull piece | x1 |
  | 3,000 | Derelict · 890 | |
  | 4,000 | Hull pieces | x2 |
  | 6,000 | Hull pieces | x3 |
  | 6,000+ | Scrap field, up to 30,000 | x3 to x15 |

- **No wreck or spot known** ("Scan readings · any field"): the same list over every preset, nine
  rows: 1,700 Avenger Titan, 1,850 Ares Inferno, 2,000 Redeemer (the three as "Derelict · ..."),
  2,000 Hull piece x1, 2,400 C2, 3,000 890, then the hull pieces at x2 and x3 and the scrap field.
  Two rows read 2,000 there: the derelict first (rows of one number sort by kind, then name). A
  known spot with no salvage placed (a moon's surface) gets this list too. The view cannot know
  which wreck the pilot is at; it never claims to.
- **Foot:** "Every hull piece and scrap piece reads 2,000: reading ÷ 2,000 = pieces. A lone 1,700
  can also be a cargo container."
- **`data-cut`:** 3, before the controls in the page, so the sell pane (4) and then the controls
  (3) go before it, and the contract and the Goal figures stay after it. Its foot is 5.
- **Measured** (round 2): 2 columns and 155 to 260 px with the terminal on, 3 columns and 163 to
  195 px in the wide shape, 2 columns and 218 to 294 px in the tall one. With the nine-row list
  and the terminal on, either way up, the sell pane and the controls past the first six are
  dropped; in every other shape only controls past the first six or the foot go, or nothing.
- A missing or unreadable `salvage.json`: no block, and the view is as today.

### The data

**`reference/salvage.json`, new** (a new output of `build_reference.py`, main map `pieces`; no
hand file is needed). `ores.json` gains two keys ("`reference/ores.json`" below); salvage rows
do not go into it (*mine*: its reader recognizes rows by their keys, and a new row shape there
would be a trap).

```json
{"_meta": {"build": "4.10.201.48085", "lookup": "...", "unknown_groups": [],
           "counts": {"pieces": 25, "presets": 22, "spots": 56, "no_signature": 0}, "hand_keys": []},
 "pieces": {
   "SalvageableDebris_890": {"kind": "derelict", "name": "890", "signature": 3000, "src": "game"},
   "SalvageScrap_ReclaimerMultiGeo": {"kind": "scrap", "name": null, "signature": 2000, "src": "game"},
   "SalvageableRepairable_ShipDebris_S_Avenger_Wingtip": {"kind": "hull piece", "name": null, "signature": 2000, "src": "game"}},
 "clusters": {
   "Salvage_Cluster_Poor_Common": {"sizes": [[2, 2]], "clustering": 0.5},
   "SalvageScrap": {"sizes": [[3, 5], [3, 8], [3, 15]], "clustering": 100.0}},
 "spots": {
   "arc-l4-field": {"name": "ARC L4", "mixes": ["HPP_Lagrange_F"], "src": "game", "readings": [
     {"kind": "hull piece", "signature": 2000, "min": 1, "max": 1, "scan_min": 2000, "scan_max": 2000},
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
   pairs; no `clustering` means one at a time. The cluster preset's `probabilityOfClustering` is
   read with it, as the record gives it.
2. **Kind, from the game's own group names:** `Salvage_FreshDerelicts` without clustering is a
   `derelict`, with clustering `scrap`; `Salvage_BrokenShips_*` is a `hull piece`. A group that
   starts with `Salvage_` and is none of these is listed in `_meta.unknown_groups`, printed, and
   left out of the readings.
3. **Signature:** slot 4, as for rocks (`dc.record(<class>, 3)` reaches it: checked by T067 for
   all 25 classes), written as an integer (the record holds 2000.0). A class with no value is
   left out and counted in `_meta.counts.no_signature` (0 on this build).
4. **Name** of a derelict: the class name after its first `_`, split at each lower-to-upper step
   ("AresInferno" to "Ares Inferno"). No ship table is consulted.
5. **Readings of a set of presets:** one row per derelict class; one row per distinct `(signature,
   min, max)` over the hull pieces' cluster entries, and `(signature, 1, 1)` for a hull piece
   whose cluster preset's chance is under 100 (all nine today); one row per scrap class with the
   smallest `min` and the largest `max` of its cluster entries (and a `min` of 1 if its preset's
   chance is under 100: neither is today). `scan_min` and `scan_max` are the signature times
   `min` and `max`. Sorted by `scan_min`, `scan_max`, `kind`, `name`.
6. **`spots`:** for each spot of the finished ore table, the readings of its `mixes`; a spot with
   none is left out. A spot's `src` is the ore spot's own, not always "game" (T067: `akiro-cluster`
   is "ref", tied to its preset by name, and it has salvage). **`any`:** the readings of every
   preset.
7. **`others.cargo_container`:** over the entity classes whose record file is under
   `libs/foundry/records/entities/scitem/carryables/tractorbeamonly/`: when all with a value in
   slot 4 share one, that value and their count; otherwise the key is absent.

8. **`clusters`:** each cluster preset a kept harvestable names: its `(minSize, maxSize)` pairs,
   sorted, and `clustering`, the record's `probabilityOfClustering` as it stands (no guess at its
   scale). No reader uses the map: it is the record of why a lone row is there.

**`reference/ores.json` gains two keys** (the user's answer of 2026-11-29; the first design left
this table alone). `build_ores`'s `cluster_preset()` also reads `probabilityOfClustering`, and
`assemble_ores` writes on each entry of a rock's `clusters[]`:

- `"clustering"`: the value as the record gives it (25.0, 40.0 or 100.0 on the ship presets);
- on a ship rock with a signature whose value is under 100, `"alone": {"scan": <signature>,
  "lookalikes": [...]}`, the look-alikes in the shape the sizes have.

The lone reading joins the generator's `readings` list as `(mode, ore, 1, signature, class)`, so
look-alikes are found for it and through it by the one rule. None exists today: only another
lone reading is within 1% of 3,170 to 3,400, and no place holds two such ores, so every
`same_spots` under an `alone` is empty and no existing `lookalikes` list changes. **`sizes[]` stays
as it is:** `refdata.mining()` and the hero read every entry of it, and an entry there would put
a lone rock in the hero with a share nobody knows. `_ores_hook` passes the `alone` object through
(it has no `rocks` or `chance` key), its look-alikes slimmed like the others. `_meta.lookup` says
what the two keys are. On this build 10 ship rock classes gain `alone`: those of Quantainium,
Stileron and Savrilium (Legendary) and of Ouratite, Riccite and Lindinium (Epic).

`--check` covers the new table as it covers every output: `salvage` joins `OUTPUTS` and
`MAIN_MAP`, so `--check` rebuilds it in memory and names it when the file would change, and
`guard()` refuses a hand edit. Editing the generator moves `_meta.generator` in **every** table,
so the Worker runs the generator once and commits all of `reference/*.json` (`ores.json` changes
as above; each other table changes only in `_meta.generator` and `_meta.generated`).

**`scdash/refdata.py`**, two lookups, each cached per spot as `mining()` is:

- `spot_scan(spot)` returns `{"spot_known", "name", "groups": [{"label", "rows": [{"scan", "ore",
  "rocks", "alike": [(ore, scan)]}]}], "hand": [3000], "vehicle": [4000]}`. A row comes from a
  spot's ship row and that rock's own cluster sizes (and its `alone` entry: a row with `rocks` 1,
  its `alike` from `alone`'s look-alikes), one per (ore, rocks) in a group, ascending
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
         "foot": "Not ship rocks: salvage reads in 2,000s (2,000, 4,000 or 6,000 is 1, 2 or 3 hull pieces, up to 30,000 a scrap field), 1,700 a derelict."},
"scan_note": null
```

| View | Key | Rule |
| --- | --- | --- |
| mining | `scan` | Null when the spot is not known or has no ship rows. `groups` as `spot_scan` gives them (a label is null, "Surface" or "Asteroids"). `target`: the view shows plan targets (`ores_from` is "plan") and the row's ore is one. `near`: not a target, and some target row **of the same group** lists this (ore, reading) in its `alike`. At a one-place spot those are exactly the pairs today's sentence names, except that two **targets** that read alike are not marked near: they are named in the key instead ("Gold, Bexalite within 1%", `scan.pairs`; the user's choice of 2026-12-01, after `T134` found the key said "none within 1%"). |
| mining | `scan_note` | When `spot_known` is false and the view has ores to show, the sentence without its caption: "Spot not in the ore table: no list of readings, and look-alikes are unknown." (the page writes the caption "Readings here" before it: T067, from the mockup). Else null. |
| mining | `alike` | Unchanged in the model. The page draws it only when `scan` and `scan_note` are both null. |
| salvage | `scan` | From `salvage_scan(spot)`, the spot found as Mining finds its own (`_spot`). `{"title", "here", "groups", "more", "foot"}` with one group and a null label; null when the table is missing. Rows: a derelict is "Derelict · 890" with no count; a lone hull piece "Hull piece", "×1"; hull pieces "Hull pieces", "×2"; scrap "6,000+", "Scrap field, up to 30,000", "×3 to ×15". `target` and `near` are false on every Salvage row. |

- **The Mining foot**, in this order, joined with ", " after "Not ship rocks: " and closed with a
  period; null when no part applies: (1) when the salvage table has the spot and its hull pieces
  and scrap share one signature: "salvage reads in 2,000s (2,000, 4,000 or 6,000 is 1, 2 or 3 hull pieces,
  up to 30,000 a scrap field)", each bit only when its rows exist; (2) "1,700 or 1,850 a derelict"
  over the distinct derelict values; (3) "3,000 each hand deposit"; (4) "4,000 each ROC deposit".
  Several values in one part are joined as "a, b or c".
- **The Salvage foot:** the first sentence when every hull piece and scrap row shares one
  signature (worded with it), the second when `cargo` is set (worded with it).
- **Bounds:** at most `MAX_SCAN_ROWS` = 40 rows over all groups (today's most is 35, the two
  groups of Terminus). Past that the first 40 in the list's own order stay (group by group,
  ascending), the rest are counted in `more`, and a group left with no row is not sent (*mine*:
  the rows cut are the largest clusters of the last group, the rarest sizes, and the hero still
  has a target's readings). The page writes "and N more" as the last entry of the title's key and
  draws the key when a row is a target or `more` is above zero. At most 4 groups; a mix whose
  ship rocks have no setting has no label, so such a spot is one group; a name is the table's,
  cut at 40 characters; a title at 80; a foot at 240, cut at a whole part.
- **Nothing from the log is in the block.** Names come from the reference tables; a target from
  the plan is only matched against them. The page draws every string as a text node (`h()`,
  `t()`), as the views' rules require.

**The page** (`web/app.js`, `web/style.css`): one builder for the block (title, key, list, foot)
and one for the note line; `vMining` adds it after the hero with cut 2 and stops drawing the
look-alike pane when `scan` or `scan_note` is set; `vSalvage` adds it after "Next" with cut 3 and
the class `scan--words` (wider columns). The stylesheet takes `scan.css` as it is. The mockup's
prototype of both is in the git-ignored `data/design/scan/build_mock.py` (the `JS` string): it
shows the markup the stylesheet expects; it is not the build, and its `near` rule is a shortcut
(1% of a target's reading within the group) that agrees with the table in the scenes captured
(and at every spot, target and group of today's table: T067's `ores_check.py`).

**The markup `scan.css` expects** (written out by the review T067 from that prototype, because a
git-ignored file is not in a worktree). The block's node gets `blk scan frame` (and `scan--words`
on Salvage) from `drawBlocks`; `h()` and `t()` are the page's own:

```html
<section data-cut="2">                                  <!-- 3 on Salvage -->
  <h2 class="scan__title cap">
    <span class="scan__name">Readings at ARC L4</span>      <!-- t(): one line, the whole text as its title -->
    <span class="scan__key">                                <!-- only when a row is a target or `more` is above zero -->
      <span class="scan__k scan__k--target"><i class="scan__m"></i>plan target</span>
      <span class="scan__k scan__k--near"><i class="scan__m"></i>within 1% of a target</span>
                                   <!-- or, with no near row: <span class="scan__k">none within 1%</span> -->
      <span class="scan__k">and 6 more</span>               <!-- last, and only when `more` is above zero -->
    </span>
  </h2>
  <ol class="scan__list">
    <li class="scan__sub cap">Surface</li>                  <!-- only for a group with a label -->
    <li class="scan__row scan__row--target">                <!-- or scan__row--near, or neither -->
      <i class="scan__m"></i><b class="scan__n num">7,110</b>
      <span class="scan__what">Taranite</span><span class="scan__x num">×2</span>   <!-- no scan__x without a count -->
    </li>
  </ol>
  <p class="scan__foot" data-cut="5">Not ship rocks: …</p>  <!-- t() with a two-line clamp; absent when null -->
</section>
<!-- the note line: the block's node gets `blk scan--none` -->
<div data-cut="2"><p><span class="cap">Readings here</span><span>Spot not in the ore table: …</span></p></div>
```

### When something fails

| Case | Result |
| --- | --- |
| `salvage.json` missing or not JSON | `salvage.scan` null, no block; the Mining foot has no salvage part. `RefData.loaded` says "salvage (missing)". |
| `ores.json` missing | The plan's target ores still show, each marked not in the ore table; `scan` is null and `scan_note` is "The ore table is missing: no list of readings, and look-alikes are unknown." (the page writes "Readings here" before it). With no plan targets: no ores and the view's empty block, as before. (Corrected after the build's review, `T134`, 2026-12-01: the row said there would be no ores.) |
| A spot row names a rock the table lacks, or a rock with no signature or no cluster | That row is skipped; the others are listed. |
| A model from an older service (no `scan` key) | The page draws the view as today, the look-alike pane included. |
| More than 40 rows | The first 40 drawn, "and N more" last in the title's key ("Bounds"). Drawn in the mockup with the limit mocked at 20: `sheets/more.png`. |
| `salvage.json` parses but has another shape (a later schema, a hand edit); or anything raises while `scan`, its foot or `salvage.scan` is made (added by T067) | That part alone is null: `mining.scan` without its foot, or no `scan`, and the view as today. Each of the three is made inside its own guard in `views.py`; without one, `board` drops the whole view's model. |
| A table with no reading for the spot and none in `any` (added by T067) | `salvage.scan` null: a title with no rows is never drawn. |

## The user's decision

| # | Question | Recommendation | The other option | Answer |
| --- | --- | --- | --- | --- |
| 1 | With **two target ores**, the Mining view cannot hold the list, the Goal and Refine pair and the controls together. Which gives way? | **The list stays and the Goal and Refine pair drops** (sheet `m2.png`). While prospecting, "what is that number" is the question; the goal figures are on the Now view and do not move while mining (the log cannot see ore), and where to refine is on the Travel and Refinery views. In portrait with the terminal on, the controls strip drops too. | The list drops first: with two or more targets the view is exactly today's, and the list shows only with one target or in portrait with the terminal off. It costs the list on the plan's own two-ore runs. | **The recommendation:** "Drop Goal/Refine" (the user, 2026-11-29 about 6:38 AM, asked by SCBOT-1 with `m2.png`). |
| 2 | The game gives a cluster a chance of forming, so a Legendary or Epic rock and a hull piece can stand alone. Show those lone readings now, from the game's records, or only once one has been seen in a ship? (asked by the review, T067) | **Now.** Without them a ping of 2,000 on Salvage reads as a Redeemer derelict or as nothing, and the Mining list is not every reading. It costs one to three more rows at 31 spots. | Wait for a sighting: the lists stay as first drawn. | **Now, from the game's records** (the user, 2026-11-29 at about 12:28 PM, asked by SCBOT-1). Asked whether they had ever pinged a lone rock or piece, they said yes, they have seen lone pings in the game, and gave no values. So each lone row is **[game], not yet seen in a ship**. |

Decided here, *mine*: the list replaces the look-alike sentence; with three targets the list goes
before any ore does; derelicts are named as the game names them, not "small / medium / large";
the Mining foot mentions salvage; the coincidences below are not marked; a lone row has no mark
of its own and no chance beside it; past 40 rows the first 40 stay.

## Only the user can check (in a ship, any session)

1. A ping on a cluster of rocks reads the value times the rocks (Iron x4 = 17,080).
2. Hull pieces read 4,000 or 6,000, and a scrap field a multiple of 2,000.
3. A lone cargo container reads 1,700 on the same scanner.
4. What a 1,700 to 3,000 "derelict" is when found.
5. A cluster someone has mined part of: does the reading drop?
6. A lone hull piece reads 2,000.
7. A lone Legendary or Epic rock reads its bare value (Quantainium 3,170). The user has seen
   lone pings; a value read off the scanner settles 6 or 7.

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
- **Reading the number from the screen:** out of scope (`BUILD-HISTORY.md` §17).
- **A chance beside a lone row** ("25% of the time"): the scale of the game's value is not known
  for the hull pieces (the facts), and the rows of the list carry no chance anywhere.
- **A "not yet seen in a ship" mark on the lone rows:** every row rests on the sum rule, which is
  not seen either; the labels are in this file.
- **A lone entry in a rock's `sizes[]`:** it would reach the hero ("The data").

## The mockup and its captures

Git-ignored, in `dashboard/data/design/scan/` of the repo's main checkout: `build_mock.py` patches
a scratch copy of the page (real `app.js` and `style.css` plus `scan.css`, the model fields mocked
from the game's numbers; since round 2 with the lone rows, the row limit and its words),
`shoot.py` runs the test harness of that copy (a real service on a free port, a sanitized sample
log, a plan per scene, headless Edge) and writes `shots/` (48), `sheets/` (the four shapes of one
scene, half size) and `shoot.log` (what each capture dropped, the list's size and columns, any
clipped name: none).

**The set there is round 2's**, taken by T067 on 2026-11-29 at 12:31 PM (the time on `shoot.log`)
on a scratch copy of `main` at `2109eb8`, so with the light look's stage S1 and actions C1 in the
page, and before S2, S3 and C2. T062's first set (36 captures without the lone rows, among them
the sheet `m2.png` the user answered question 1 from) is kept beside it in `round1/`, with the
scripts as they were. Scenes: `m1`, `m2`, `m3` (one, two, three targets at ARC L4), `yela`,
`yela2` (29 rows in two places), `bases` (26 rows, nine look-alikes, the longest spot name),
`terminus`, `terminus2` (35 rows in two places, one and two targets), `more` (the Aaron Halo with
the row limit mocked at 20, to draw "and 6 more"), `unknown`, `s_here`, `s_any`.
`sheets/crop_round2_terminus_more_sany.png` is the crop the reviewer looked at. To run it again:
copy `dashboard/scdash`, `web`, `reference` and `tests` to a folder outside the repo, then
`python build_mock.py <copy>` and `python shoot.py <copy>` (73 s for the 48).

**Not captured:** the light look; a Salvage view with a contract (no sample log has one); an
alert or a hand-pick bar above the view (each takes about 70 px from the region); the narrow
arrangement (a window under 860 px wide) and the 2560 x 1300 tab; a rig color other than the
default; a Pyro spot's scrap row ("10,000+" in the number column).

## Build brief (one Worker)

**Goal.** Build the scan lists as this file describes: the salvage table, the two lookups, the
model fields, the block on both views, their tests and the docs.

**Read first.** This file and `scan.css`; `dashboard/STATE.md` (`mining`, `salvage`, the
conventions); `dashboard/CLAUDE.md`, "The page (stage 3)" (blocks, `data-cut`, the fit);
`build_reference.py` from `build_ores` to `assemble_ores`, `main`, `write_outputs`;
`scdash/refdata.py` (`_ores_hook`, `mining`); `scdash/views.py` (`mining_view`, `salvage_view`);
`web/app.js` (`vMining`, `vSalvage`, `fit`); `tests/test_reference.py`, `tests/test_views.py`,
`tests/test_page_browser.py` (`Scene`, `SMALL_TYPE`); the two probes in
`.claude/scbot/notes/T062/` and `data/design/scan/build_mock.py`. (The notes, the mockup and its sheets are git-ignored, so in a worktree they are missing: read
them in the repo's main checkout. T067's probes are in `.claude/scbot/notes/T067/`: `probe2.py`
reads the chance of clustering.)

**Files owned.** `dashboard/reference/build_reference.py`, `dashboard/reference/*.json` (through
the generator only), `dashboard/scdash/refdata.py`, `dashboard/scdash/views.py`,
`dashboard/web/app.js`, `dashboard/web/style.css`, `dashboard/tests/test_reference.py`,
`test_views.py`, `test_page_browser.py`, `test_page_static.py`, `dashboard/STATE.md`,
`dashboard/CLAUDE.md` and `dashboard/README.md` where they list the tables.
**Not owned:** `dashboard/BUILD-HISTORY.md` (the lead's: its "Reference data" table gains a row),
`dashboard/design/`, every other file.

**Order.** (1) The generator and `salvage.json`; run it, then `--check`. (2) The lookups and the
model, with their tests. (3) The page and the stylesheet, with theirs. (4) The docs. If the lead
splits it in two, the cut is after (2).

**Easy to break.**

- No text under 18 px and no color outside the tokens (`test_page_static.py` fails on both).
- Every string into the page as a text node; no `innerHTML`.
- The list is not drawn on the tick, and its block is rebuilt only when its data changes.
- `ores.json` changes in `_meta` and by the two new keys only, `clustering` and `alone`; a rock's
  `sizes[]` and every `lookalikes` list stay as they are, and so does the hero.
- A lone row comes from `alone`, never from a chance compared with a guess at its scale: the
  one test is "under 100".
- The generator reads the game's files only; no community table is a source, and nothing is
  copied from the app T060 audited.
- `near` comes from the look-alikes the table already holds, not from a second 1% rule.
- Do not renumber another block's `data-cut`.
- Added by T067, the rules the settings stages set for every later page stage
  (`design/settings/SETTINGS.md`, "The stages and their briefs"): a page-level query is written
  `@container page (...)` (the block's own are `@container view`, which is right); no `vw` or
  `vh`; a box measured on the screen is divided by `drawnScale()`; a fixed fill only inside a
  signal surface, and every color a token, so the block has both looks. `scan.css` as it stands
  keeps them: appended to the stylesheet of `main` at `2109eb8`, `test_page_static.py` passed
  (34 tests) **[seen by T067]**. Capture the block in the light look too: the mockup predates it.
- Added by T067: a fault while the list or its foot is made must not cost the view ("When
  something fails", the two added rows).
- Read the clock before writing a time; American English.

**Done when** (each can fail):

1. `python dashboard/reference/build_reference.py --check` says every file is up to date, one
   file more than it counted before the build. `git diff` on the seven tracked tables besides
   `ores.json` shows `_meta.generator` and `_meta.generated` changed and nothing else (one line
   where a table was already generated that day). For `ores.json` the Worker shows once, with a
   script named in the report, that with `clustering` and `alone` taken out its `ores` and
   `spots` equal those of the commit before; a test holds that `clustering` is on every
   `clusters[]` entry, and that `alone` is on exactly the ship rocks whose value is under 100
   (10 classes on this build), with `scan` equal to the rock's `signature`.
2. For this build `salvage.json` holds: 56 spots, each a key of `ores.json`'s spots; derelict
   signatures exactly 1,700, 1,850, 2,000, 2,400 and 3,000; hull pieces only with `min == max` in
   {1, 2, 3}, all three at every spot; scrap 3 to 15 at `arc-l4-field` and 5 to 15 at
   `pyr1-l1-field`; `clusters` with the nine `Salvage_Cluster_*` presets at 0.1 to 0.8 and both
   scrap presets at 100; `unknown_groups` empty; the cargo value 1,700 over 1,357 classes. A test
   pins these, skipped on another build.
3. For **every** spot of `ores.json`, the rows of `mining.scan` equal a list a test computes for
   itself from the raw JSON (signature times each size, one more row at x1 where the rock has
   `alone`, one row per ore and size in a group, ascending): 11 to 26 rows at the 77 one-group
   spots; at `yela` a "Surface" group of 14 and an "Asteroids" group of 15; at `terminus` 20 and
   15; one group of 12 at `pyr1-l1-field`; a x1 row at 31 spots and none at `arc-l4-field`.
4. For every one-group spot and each of its ores as the one target, the `near` rows are exactly
   the (ore, reading) pairs `refdata.mining()` gives in `alike_here`: nine at
   `stanton-asteroid-mining-bases` with Aluminum (Ice, Iron and Silicon at 4, 5 and 6 rocks),
   three at `fairo` with Gold (Bexalite). At `yela` with Agricium there is none (the Titanium that
   reads within 1% is in the other group); at `terminus` with Agricium the three Titanium rows of
   the "Surface" group and none of the "Asteroids" group. The same test finds, for every spot,
   group and target, the rows within 1% of one of the target's readings by plain arithmetic, and
   they are the `near` rows: the table's rule is per setting, the two agree everywhere today
   (the lone rows included: none is near), and a patch that parts them fails here and is looked
   at.
5. `spot_known` false gives `scan` null and the note; a renamed `salvage.json` gives
   `salvage.scan` null and both views still build; 60 synthetic readings give 40 rows and
   `more` 20, the 40 being the first of the list in its order.
6. (What the fit drops is measured in "Mining", on the page of `main` at `2109eb8`; this build
   comes after S2, S3 and C2, and several fits are tight, one by a pixel. The rules to hold are
   the order, the Goal and Refine pair cut before the list and the list before any ore, and the
   look-alike pane absent. Take the outcomes again on the page of the day, and say in the report
   where they differ from the table.)
   In the browser tests, the two-target scene at 1920 x 1080 with the terminal on draws 15
   `.scan__row`, 6 of them targets, no `.scan__what` wider than its box, the look-alike pane
   absent and the main pair cut; a Yela scene draws the two captions inside the one list; the three-target scene cuts the list and no ore; at 1080 x 1920
   with the terminal off nothing is cut in the two-target scene; a row name holding
   `<img src=x>` appears as those characters; the small-type sweep passes on both views. A
   one-target Terminus scene draws 35 `.scan__row` under two captions, three of them at ×1; the
   any-field Salvage scene draws nine rows, two of them reading 2,000.
7. The whole suite passes (`python -m unittest discover -s dashboard/tests`), and the Worker has
   looked at its own captures of Mining and Salvage in the four shapes beside `sheets/m2.png` and
   `sheets/s_any.png`.

**How it will be attacked.** A reviewer should try first: a spot with two mixes (repeats); the
sort (a string sort puts "10,620" before "7,080"); a target named in another letter case; a plan
target that is not at the spot; `ores_from` "spot" (no marks); the put-back step of the fit (a
block restored above a more important one); the list on the tick; a hostile name; a
`salvage.json` with an unknown group; the other tables' bytes after the generator ran. A lone row made from a chance
compared with a guess at its scale, or put into a rock's `sizes[]`; the two rows at 2,000 on Salvage
in the wrong order.

**Report.** What was built, the suite's count and time, the `--check` line, the captures' folder,
what differs from this file and why, and what was not checked.

## Review of 2026-11-29 (T067)

By a second Architect (queue task T067), in the late morning of 2026-11-29 (round 1 ended shortly
before 12:28 PM; an earlier version of this line gave times nobody had read from a clock), on
the design as committed at `2b6189f`, with `main` at `2109eb8`. Its scripts and their output are in
`.claude/scbot/notes/T067/` (`salvage_probe.py`, `probe2.py`, `ores_check.py`, `NOTES.md`).

**Verdict of round 1: buildable after the fixes below.** The block, its marks, its place and its
cut order stood, and so did the new table's place in the generator. Finding 1 changed which rows
the lists hold and had to be settled first. **Round 2** (from 12:28 PM, the clock was read): the
user answered, and the amendment is folded into the body above, which is the design. Nothing in
this section is needed to build.

**What was checked.** Every game fact above was read again from `Game2.dcb` with the generator's
reader, by scripts written for the review, and holds **[game, T067]**: slot 4 at depth 3; 49
presets, 22 with the four salvage groups; the 25 classes and their values; scrap of 3 to 15 at 29
spots and 5 to 15 at 27; 56 spots with salvage, 27 of them with one (18) or two (9) derelict
classes; six presets in no spot; 1,357 of the 1,369 container classes at 1,700; the unmanned
salvage ships with no value. The Wiki API's page for a Stanton mining base lists the same
signatures and cluster sizes **[ref, read 2026-11-29]**. Over `ores.json`: 383 ship rows, no tie,
the gap of 30 at Fairo, and the four look-alike cases of "Done when" 4 **[seen, T067]**. Not
checkable from files: that a cluster reads the sum, and what a derelict looks like
(`SalvageableDebris_890` has a vehicle component, item ports and a default loadout **[game]**, so
it is probably a whole hull).

### Findings

| # | Kind | What | Blocks the build | State |
| --- | --- | --- | --- | --- |
| 1 | Fault | **The chance of clustering was never read, so the lists are not every reading.** `HarvestableClusterPreset.probabilityOfClustering` **[game]** is 25 (Legendary), 40 (Epic), 100 (Rare, Uncommon, Common, both scrap presets) and 0.1 to 0.8 on the nine hull piece presets. The Wiki API prints it as a chance ("Cluster: 2-2 (25%)", "Cluster: 3-3 (50%)") **[ref]**. By the records a lone hull piece (2,000) is at least as common as a pair or a triple, and the Salvage list's only 2,000 is "Derelict · Redeemer"; a lone Epic or Legendary rock reads 3,170 to 3,400, at 31 of the 79 spots. The same hole is in `ores.json` and in today's hero. **[verify]** that a spawn which does not cluster is a single one. | **Yes** | Settled in round 2: the user chose the lone rows, and the body holds them. |
| 2 | Gap | A `salvage.json` of another shape, or any fault while the list or a foot is made, takes the whole view's model with it (`board` replaces a model that raises by an empty frame). | Yes | Fixed here: two rows in "When something fails", a line in "Easy to break". |
| 3 | Gap | The markup the stylesheet expects was only in a git-ignored prototype, which a worktree does not have. | No | Fixed here: written out in "The data". |
| 4 | Gap | The fit outcomes of "Done when" 6 were measured before S1, S2, S3 and C2. Never drawn: Terminus (32 rows in two groups), `more`, the light look, Salvage with a contract, an alert above the view. | No | The note at "Done when" 6 says what is a rule and what is a measurement. Round 2 took every capture again on `main` at `2109eb8`, Terminus and `more` included. |
| 5 | Gap | The brief did not name the rules S1 and S2 set for a later page stage. | No | Fixed here ("Easy to break"); `scan.css` keeps them today. |
| 6 | Nit | `scan_note` with or without "Readings here"; a salvage spot's `src` (`akiro-cluster` is "ref"); values as integers. | No | Fixed here. |
| 7 | Nit | `more`: which rows are kept is not said (the first 40 in order is the plain reading), nor where "and N more" goes when the list has no key (no targets). | No | Settled in round 2 ("The data", Bounds). |
| 8 | Nit | The table's look-alike rule is per setting (`same_spots`), and ten Pyro fields hold both settings in one place. It equals a plain 1% rule at every spot today; a test should hold that, so a patch that parts them is seen. | No | Settled in round 2 ("Done when" 4). |
| 9 | Nit | "Done when" 1: a table already generated that day changes by one line, not two. Salvage rows: say whether `target` and `near` are absent or false. | No | Settled in round 2 ("Done when" 1; the Salvage row of the model table). |
| 10 | Note | With one target at the three spots of 25 or more readings the controls strip drops. It is in "So the list displaces", and was not part of the question the user answered. At Yela and Terminus the Salvage title says "at Yela" for the belt's salvage. | No | For the lead. |

### The question, and how it was settled (round 2)

The review asked, through the lead, whether to show the single-rock and single-piece rows now,
from the game's records, or only after such a reading had been seen in a ship, and recommended
now. The user's answer is row 2 of "The user's decision". Round 2 then:

- folded the amendment into the body: the facts, "Mining", "Salvage", "The data" (both tables),
  the feet, "Done when" 1 to 6 and the brief;
- left the scale of the hull presets' value as [verify] and made the design independent of it;
- settled the nits on `more` and on the look-alike rule;
- rendered the mockup again with the lone rows and took all 48 captures again ("The mockup and
  its captures").

What the new captures showed that the first set did not: with two targets at Terminus with the
terminal on, and at Yela in portrait with the terminal on, the list does not fit and drops, and
the pair comes back (the table in "Mining").

For the lead, outside this design: the hero's chances for an Epic or Legendary target are of
the cluster sizes only ("2 rocks, 100%" for Quantainium), and `ores.json` will hold what a
change there needs.
