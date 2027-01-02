# `scguide/kb/`: SC Guide's game tables

One extractor a table: what each reads, its census and its tests.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- What every extractor shares
- The extractors, one by one
- Each stage's tests read only its own fixture

## What every extractor shares

- **SC Guide's game tables, one extractor each in `scguide/kb/`** (plan T854 stages K3 to K10, 2026-12-15;
  each module's docstring is the reference; every run is `python tools/guide.py kb build [--only t]`, and each
  test file below runs with `python -m unittest discover -s tools -p "<file>"`; a test class that reads the
  installed table skips without it). Every table's census adds up per record type (kept + left out by a
  named reason of `common.REASONS`); the counts are for 4.10.201.48085.
  - **What every extractor shares in `common.py`** (T879): one item index per run, `ctx.items()` (an
    `ItemIndex`): every EntityClassDefinition read once at `ITEM_DEPTH` (4), keeping per record its first
    AttachDef (`ad`), `type`, `sub`, the first ammunition container's `ammoParamsRecord` (`ammo`) and its
    `tags`; `all`, `by_type(t)`, `of_types(pred)`, `by_name`. armor, clothing, tools (and so consumables and
    misc_items), fps_weapons, ship_items, ship_specs and loot take their scan from it; the AttachDef dicts are
    shared, never changed. On 4.10.201.48085 the tables are byte for byte what each module's own scan gave
    (only `_meta.generator` moved), and a full `kb build` of the 14 tables went from 450 s to 108 s (the index
    is built by the first table that asks, armor: about 50 s). One placeholder rule: `PLACEHOLDER_KEYS` /
    `placeholder_key`, `PLACEHOLDER_NAME` / `placeholder_name` ("TEST STRING NAME", "<= PLACEHOLDER =>") and
    `name_and_reason(src, key)`; no module carries a copy (`test_guide_kb.Rules.test_one_placeholder_rule`).

## The extractors, one by one

  - `ship_items.py` (K3, T862): `ship_components` and `ship_weapons`, kind `ship_item`; census per AttachDef
    Type.SubType; AmmoParams counted once in `ship_weapons` (joined = kept, FPS ammo = `other_table`, the rest
    `not_joined`). A kept gun or launcher whose `ammoParamsRecord` names no record of the source is kept with
    the figures its ammunition gives absent, and the reference is listed in `_meta.census.AmmoParams.missing`
    ({reference: [record names]}, written only when one exists; T909, 5.0 PTU: BANU_EnergyRepeater_S2).
    Mining figures by the dashboard's rule, ported (scguide may not import `build_reference`).
    Tests `test_guide_kb_ship_items.py` (19; `GUIDE_K3_TABLES` points R-K7 at a real table).
  - `ship_specs.py` (K4, T863): kind `ship` per vehicle class (id from the class key `ships.json` uses; `class`
    keeps it): health, the stock flight controller's figures (IFCSParams), fuel, thrusters, shield controller,
    armor signal multipliers, the stock loadout tree linking K3's items, stock paints; kind `ship_item` for
    flight blades and paints (`fits` from RequiredTags). A ship-bound part is kept when a kept vehicle carries
    it, else `internal_part` (or its vehicle's reason, or `placeholder`). The run fails on a `ships.json` key
    with no vehicle record; when `ships.json`'s `_meta.build` is another build than the one read, the
    failure says first that the input is stale: build the dashboard tables from that build first (on the ptu
    channel they are LIVE's, so the table waits for LIVE; T909). Since K4b (T884, ruling T876 section 7) a loadout item links only when
    `ship_items.left_out_reason` (imported) gives no reason, else it carries `left_out`; a maker is written and
    linked only when `places_extra.maker_reason` (imported) keeps it: a GUID, a paint's logo or a left-out maker
    gives none, the one kept maker of the same English name is linked instead, else the name alone as
    `maker_name`; `_meta.makers` counts each case. `ITEM_TYPES` is `ship_items.TABLE_OF`'s types, and every
    other extractor that writes a maker (armor, clothing, tools, fps_weapons) applies this rule through
    `ship_specs.Makers`, imported (T886). Tests `test_guide_kb_ship_specs.py` (31).
  - `armor.py` (K6, T865): every Char_Armor_* item (2,534 = 2,495 kept + 37 `no_name` + 2 `placeholder`), one
    record per item plus the map `entries` (the fold of DESIGN-CATALOG section 5 rule 3, ported from
    the retired page tool; 203 entries; `PageFold` pins it to the frozen
    `tools/scguide_fixture/armor_page_fold.json`, read through `guide_test_support.frozen`); about 50 s (the first table to ask builds the run's item index). Tests
    `test_guide_kb_armor.py` (22).
  - `clothing.py` (K6b, T869): every Char_Clothing_* item (2,074 = 1,989 kept + 75 `no_name` + 10
    `internal_part`, the Medical subtype's body models [inferred]), one record per item and one entry per
    record (no fold), armor.py's helpers imported; about 4 s once the run's item index is built. Since T879 it also
    reads Char_Accessory_Eyes (class Eyewear, 16 kept) and Char_Head_Piercings (class Piercing, 75 kept, 5
    `no_name`; many share a name, "Ball" several times): SC Guide holds everything a player can wear. `PageItems` pins the clothing items the retired page tool filed
    under armor to the frozen `tools/scguide_fixture/clothing_page_items.json` (through `guide_test_support.frozen`).
    Tests `test_guide_kb_clothing.py` (23).
  - `reputation.py` (K8, T861): ladders (`ladder`), organizations (`org`) and AI factions (`faction`) in
    `records`, with `loose_ranks` (named rank records no kept ladder lists, kept), `contexts` and
    `reward_sizes`; 30 of 46 ladders, 208 of 377 rank slots, 37 of 39 organizations, 42 of 60 factions kept;
    the six ladders of `dashboard/reference/briefs.json` agree (`briefs_problems`). In 5.0 six organizations are
    guilds (`_meta.guilds`, `is_guild`): five `FactionReputation_Guild_*` records share the ladder of scope `Guild`,
    and the Bounty Hunters Guild has its own. Lore the game has not written ("TBD", "WIP Area", a leadership that is
    only a year) is left out and named in `_meta.lore_unwritten` (T1077). Tests `test_guide_kb_reputation.py` (27).
  - `surface.py` (T1068, 2026-12-19): table `surface_sites`, a planet laid out site by site in its own container
    (5.0's Nyx I, `nyx1.socpak`): 8 regions, 99 towns and lone sites, 635 named sites, each with its position, who
    runs it, friend or foe, weapons off or not, pads, freight elevators, guild halls, medical beds, turrets, and what
    missions can use there in the open and indoors; and the planet's own entry with its text. It reads the archive's
    containers through `src.container(pak)` and `src.parse_xml(blob)` (guide_catalog's sources have both; a fixture
    gives `containers`), and gives an empty table without them. Its `places` extend `locations` (sections.EXTENDS,
    `orphans: node`): a site becomes a place of its own until `locations.json` names it, then the two merge. A site's
    parent is its town, else its region, else the planet, and `locations`' own body link gives way. A new group
    preset or pad size stops the run by name. `tools/test_guide_kb_surface.py` (8 tests, an invented planet).
    Since T1081 each town has `map_name`, `map_site` and `map_guess`: its name on the star map
    (`../dashboard/AGENTS.md`, "A town's name on the star map"). `ids.town_name`: a town's page, its links and
    the ground table lead with the map's name, "Burchard's Main Site (Liar's Ford)", so the search finds both.
    The halls' tables have the hall's site first.
  - `mission_extras.py` and `places_extra.py` (K9, T868): what `contracts.json` and `locations.json` lack.
    Givers (kind `giver`), events (kind `event`, named by the scenario record's own `name` field, the
    designers' text), the older mission system's entries (kind `contract`, system `broker`; 2,584 = 1,526 kept
    + 606 `not_released` + 386 `other_table` (rows of `briefs.json`) + 66 `no_name`; nearly all of the kept
    ones name a mission module not in the installed archive, so most likely retired [inferred]); makers (kind
    `maker`, the ids K3 links to; 1,024 paint-logo records `internal_part`; the rule is
    `maker_reason`, the folder `common.PAINT_LOGO_DIR`), the star map's amenities per
    `locations.json` place. Tests `test_guide_kb_mission_extras.py` (16), `test_guide_kb_places_extra.py`
    (13); their fixture adds stand-ins `tools/scguide_fixture/reference/briefs.json` and `locations.json`.
  - `tools.py`, `consumables.py`, `misc_items.py` (K7, T867): `tools` (every WeaponPersonal.Gadget, Gadget.*,
    Misc.Gadget, MobiGlas.*, RemovableChip.*, FPS_Deployable.* and Suit.ThrusterPack record, kind `gear`; a
    gadget's fire actions as `modes`, not its 800-figure weapon component; 147 records), `consumables` (Food.*,
    Drink.*, FPS_Consumable.*, Misc.Consumable, Container.Medical, kind `gear`, each content's effects per
    micro-SCU and a worked-out total; side maps `subtypes`, `consumable_types`, `med_beds`, `drug_efficacy`,
    `medical_config`; 243) and `misc_items` (Misc.Utility and Bottle.Default, kind `item`, shown under Gear;
    77). The item helpers the three share (one scan of EntityClassDefinition, the left-out rule template >
    placeholder > ai_only > no_name, the record basics, the description's Key: value blocks) are the first
    part of `tools.py`, which the other two import and name in GENERATOR_EXTRA: an edit there moves all three
    generators. About 1 s for the three once the index is built. Tests `test_guide_kb_tools.py` (19), `test_guide_kb_consumables.py`
    (12), `test_guide_kb_misc_items.py` (4), on `scguide_fixture/game/tools_consumables.json`.
  - `loot.py` (K10, T870): loot tables, loot archetypes and secondary choices (kind `loot`, under Gear), each
    named from its record's name with the prefix cut (`name_from: "record"`: the files hold no English name
    for them [inferred]); each selector's items joined through the tag tree (an item has a tag when its
    `tags` hold that tag or one below it in `Tag.children` [inferred from the data]: "Clothing" picks 0 items
    exactly and 1,939 through the tree); tags written as their path, since 70 of the 106 tag names the
    selectors use also name another tag. On 4.10.3: 54 tables, 34 archetypes, 24 secondary choices, 5,273
    item links; 31 of 373 selectors pick nothing (mission-item terms and two underbarrel sizes), counted by
    kind in `_meta.selectors`; under 1 s. What uses each loot table (which container or place) is not in
    the records it reads. An empty (null) optional-data entry is read as absent (5.0 PTU; T909). Tests
    `test_guide_kb_loot.py` (32).
  - `fps_weapons.py` (K5, T864): personal weapons, attachments and their ammo, kind `gear`; WeaponPersonal 518
    (its 44 Gadget records `other_table`: they are K7's) and WeaponAttachment 501 per Type.SubType, ammo joined
    to its weapon (`_meta.ammo_joined`, 54), not counted in the census; 582 records, about 1.0 MB, about 3 s.
    Since T886 its stock parts (magazine,
    attachments) are `links.stock_parts` (relation `gear -stock_parts-> gear`, hard). Tests
    `test_guide_kb_fps_weapons.py` (26).

## Each stage's tests read only its own fixture

  - **Each stage's tests read only that stage's own fixture file** (T871): `tools/guide_test_support.py` gives
    `stage_fixture(stage, folder, also=(), edit=None)`, `stage_doc`, `stage_source`, `source_of`, `REFERENCE`,
    and since the cutover `frozen(name)`: a frozen expected value kept at the fixture folder's top level (the
    `.json` files under `scguide_fixture/game/` are all read as stages).
    `guide.py kb build --fixture` merges every `scguide_fixture/game/*.json`, so a total asserted on the whole
    folder moved each time a stage added its file (seen three times on 2026-12-15). Only K1's `test_guide_kb.py`
    runs on the whole folder, and it asserts no stage's totals; `test_guide_kb_support.py` (7) fails when a
    `test_guide_kb_*.py` names the fixture folder in code. A new stage's tests use the helper; the rule is in its
    docstring.
