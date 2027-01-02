# `scguide/display*.py` and `boards.py`: what the app shows of each record

The pages of the tables, the custom blocks, the Awards table, the contract boards and the guilds.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

## `scguide/display.py`

- **`scguide/display.py`: what the app shows of each record** (plan T854 stage C3 part A, T888, 2026-12-15; shapes in
  `.claude/scbot/notes/T885/briefs/DATA.md` section 6). `guide.py build` calls it from `compile.compile_game`: the
  census (R-C8: every key path of a declared table's records is shown by a block, consumed, or hidden with a reason of
  five words or more, else the build fails naming the table, the kind and the path), `_cat` (and `_base` where a table
  has `entries`) appended to every rows file's columns, a `page` of blocks in every detail, and `display` in the
  manifest (categories per section, nouns, `facet_labels` naming makers by their code: the choice of C3 step 2).
  Declarations are `DECL` lines per (table, kind) in the module (its docstring has the small language); categories
  `CATEGORY`, `WORDS`, `KIND_WORDS`. **`PENDING`** names the tables not yet declared against the installed build:
  their census is skipped and their page is the generic one, and `build` prints a `DISPLAY` line naming them; the
  stage is done when it is empty. `compile.changes_module()` is part B's hook (`scguide/changes_app.py`; absent,
  `changes` is null). Tests: `python -m unittest discover -s tools -p "test_guide_display.py"` (18) on the compile
  fixture; `test_guide_compile.py`'s small chunk limit is 2,400 since C3 (pages make details larger).

## `display_core.py`, `display_items.py`, and the fix rounds

- **`scguide/display_core.py` and `display_items.py`: the pages of the other 12 tables** (C3 part A, second half, T891 and
  T892, Dec 15): blueprints, ores, ships, contracts, locations (core) and ship_components, ship_weapons, fps_weapons,
  armor, clothing, tools, consumables (items), each declared with `display.decl` and custom blocks registered in
  display's `CUSTOM`; `display.PENDING` is empty, and the R-C8 census passes on the real 4.10.3 tables (82 MB of app
  data). A heading's noun is `display.noun_of` (a contracts contract is a Contract). Tests: `test_guide_display_core.py`
  (14), `test_guide_display_items.py` (13; `RealTables` reads `GUIDE_REAL_GAME` or `guide/data/game/live`, else skips).
- **Since review T897's fix round (T899):** no custom block claims a subtree (`.**`): `display.label_faults` makes
  one a census fault, as it does a blank label or caption and a label repeated in a group; `*` in a path never
  matches a list step. The generic item blocks' keys are listed in `display_items.py` (`*_KEYS`), so a key a patch
  adds fails the build until it is listed. A loadout tree node is `[depth, port, item, size, type]` with a head
  (size from the linked record); the source block carries a `mark` (game, ref, seen or user). `test_guide_display_core.py`
  24 (10 in `FixRoundT899`); `test_guide_compile.py`'s small chunk limit is 2,600.
- **Since T921 (V1's display defects, Dec 15):** a pool's Awards table has six columns (Contract, Giver, Standing,
  Systems, Chance, Terms): the board title shows after the contract link only when it differs from the contract's
  name (`award_contract`), and kind, pays on, illegal, offered once, needs and released are one "Terms" cell
  (`award_terms`, unknown parts left out, "?" when none is known). A weapon's "Rounds in a magazine" comes from its
  own `capacity`, else its stock magazine's record ("Rounds in the stock magazine"), else its card ("... (the game's
  card)"), else the row is left out (`display_items.magazine_rounds`, registered in `display.ADJUST`, a
  (table, kind) hook on a page's blocks). `display.Ctx` carries `records` (the table's records by id,
  `display.records_of`), passed by `compile.py`'s one `display.Ctx(...)` call. `display.kind_nouns` (manifest
  `display.kind_nouns`) names each kind whose tables all name it alike (search shows "Blueprint", not "Bp");
  `facet_labels` also words each table's category column (the list's cells and facet menus read "Ship component,
  size 3", not VehicleComponentS3); `cat_words` capitalizes a value no list words ("power suit" is in ships' words).
  Tests: `test_guide_display_core.py` 25, `test_guide_display_items.py` 18 (`MagazineRounds` 5),
  `test_guide_display.py` 22 (`T921Words` 2).

## The contract boards and the guilds

- **`scguide/boards.py` and `display_boards.py`: the contract boards and the guilds, joined** (T1077, 2026-12-19, for
  5.0's Nyx I). `boards.join()` runs once in `compile.make_nodes_ext`, after every adapter and before the links are
  resolved, and reads four tables that do not name each other: `briefs` (`boards`, `guilds`, each row's `board` and
  `guild`, T1071), `contracts`, `reputation` and `surface_sites` (T1068). It makes a record per contract board (kind
  `board`, table `contracts`, section Missions: four guild boards and the notice board), and adds `taken` to a
  contract (board, reach, whose site, size, target, how many such sites the planet has, guild standing), `work` and
  `class` to a guild's and a company's organization (ranks, what each opens, its contracts under the rank that opens
  them, the companies, the halls), `boards` to a town and to its hall's site, and `at_boards` to a blueprint and a
  pool. Five relations, all hard (`sections.RELATIONS`, 2.3). Nothing is written into a table, so the joins are made
  anew at each build, and without `boards` and `guilds` in `briefs.json` nothing is added. **Counted as briefs counts
  them:** a sub-contract's row is its parent's, and a contract of a guild's board that pays no guild standing is under
  the guild's first rank. **Inferred, and said on the page or in the docstring:** every hall hands out every board's
  contracts (the generators name no hall); the count of sites is by owner and size alone, shown only where a size or
  outlaws are asked for; "Covalex Independent Contractors" is Covalex (a contractor text that begins with the name of
  a company of the guild). `display_boards.add(table, kind, lines, top=)` adds lines to a page another module declares.
  A new reach, size, owner or target word of a patch fails `RealTables.test_every_word_is_known`. Tests: `python -B -m
  unittest discover -s tools -p "test_guide_boards.py"` (20, an invented planet; `RealTables` as in
  `test_guide_display_items.py`); 18 of 19 hand mutations caught, the 19th changes nothing.
