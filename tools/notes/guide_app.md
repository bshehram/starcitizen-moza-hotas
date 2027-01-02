# `guide/app/`: SC Guide's app and its tests

`guide_app_support.py`, `test_guide_app.py` and what the tests hold.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

- **`guide/app/`, SC Guide's app, and its tests: `guide_app_support.py`, `test_guide_app.py`** (plan T854 stage S1,
  T887 and T890, 2026-12-15; the brief is `.claude/scbot/queue/T887.brief.md`, the contract the other stages build on
  is the head comment of `guide/app/js/core/scg.js`). The app is a static page on `file:`; its data are
  `SCG.put(...)` scripts under `guide/data/` (git-ignored), and nothing else loads code. What the tests hold:
  - **Static** (no browser): no markup or network word in any file under `guide/app/` (`innerHTML`, `fetch(`,
    `eval(`, `@import` ...), also `setHTMLUnsafe`, `parseHTMLUnsafe` and `setHTML`; no `className =` in `js/core/` but
    `dom.js` (nor in `js/app/` since T911: `Static` in `test_guide_app_misc.py`); no `http(s):`, no `//` address or
    `url(`; `setAttribute`, `createElement` and `createTextNode` only in `js/core/dom.js`; `index.html` names exactly its 22 scripts in order. The 13 files of
    `js/kb/`, `js/you/` and `js/app/` are S2's, S3's and S4's: only their place in `index.html` is checked.
  - **In a browser**, headless Edge only through `headless.py` (`guide_app_support.Browser`); every browser class
    skips, saying so, while `StarCitizen.exe` runs. `Safety`: R-A6 payloads show as text, and payloads before every
    string of every data file show as text on every route (`every_route`) with the search panel open; `dom.attr`'s
    names, `dom.el`'s tags (`SCG.dom.TAGS`), `dom.script`'s paths and `SCG.load`'s own name check each refuse alone
    with no request; the loader refuses names outside the folder; a file putting another name faults only the Search
    section; R-A7 every request a `file:` URL under the temp tree over every route and up to 150 of the links they show.
    `Frame`: R-A1 and R-A10 measures at the three `SIZES` and rule 8's sizes, the floor notice, the theme and R-A9,
    a `select.fl` at 18 px. `Routes`: R-A2 (ten switches by the rail, four Back steps by history and two by the Back
    button, one Forward: each section's `show` gets its own kept state, mounted once), R-A3 and R-A4 (every route
    form, a record in the second table holding its kind, `#/go/`, `#/search?in=`, not here with the nearest names,
    a rename from `changes.js`, also with the search index held back 1.5 s). `States`: every whole-app state of
    rule 7 by mutating a fresh copy of the fixture's tree, the band order (cannot > fault > ptu > newer > missing >
    other), the rail's signs (word hidden in portrait), the PTU channel, what cannot be read (scg.js's contract, T900
    after review T898: the manifest faults the whole window and a good one clears it; a file the manifest names that
    does not load, or a name it gives that the loader refuses, faults only its sections (box data-state `cannotfile`),
    and the next refresh clears it once the file loads or is no longer named), and R-A1's measures on every state
    screen at the three sizes. `Lists`: R-A5 (a 5,000-row list keeps at most 150 rows, also at a 2 px row height), R-A11
    (figures printed), and no window resize listener per list (one shared, `SCG.list._live()`). `Refresh`: R-A8 through the `SCG.refreshEvery(ms)` seam and a `focus` event (route, filters
    and scroll kept; a file whose hash changed read once again; the search box takes the focus), a status route
    taken once, and the first status written after a start with none taken (T890's fix in `refresh.js`);
    `SCG.onManifest` (for S2, T896) runs before the router's first `handle()` and again at a manifest that differs.
  - **A list's cells lie in one line only under a `--cols` template** (a `cols-*` class on the list or an
    ancestor); without one they stack and are cut (T890, `list.js`'s head comment).
  - **Figures** (2026-12-15, game closed, headless, without the window's creation): first usable view 39 to 52 ms;
    search over 40,000 synthetic names at most 36.8 ms; a keystroke's Event Timing at most 32 ms (two runs).
  - **Since T921:** `.tbl td` wraps with `overflow-wrap: break-word` (a column's least width is its longest word; `anywhere`
    broke "Frame" into "Fram e"), `.tbl th` wraps at spaces, a table wider than its block scrolls sideways in `.tbl-wrap`
    with a thin scrollbar (`scrollbar-width: thin`; the test browser hides scrollbars, so the scrollbar itself is not
    seen in a capture), `.rtext` keeps the data's line breaks (`white-space: pre-line`), a tab's count stands apart
    (`.cattabs a .n`). `list.js` chooses its columns again when the list pane's width changed (`refit`, a record opened
    or closed beside it: the Name column had shrunk to nothing beside a record opened by its route) and words a cell by
    `display.facet_labels`; `search.js` words a result's kind by `display.kind_nouns`. Tests: `test_guide_app_kb.py`
    class `T921` (4; six hand mutations, one per app fix, all caught: `.claude/scbot/notes/T921/HANDOFF.md`).
  - `guide_app_support` gives S2 to S4 `fixture_tree`, `Browser` (`open(route, page=)`, `on_new_document`,
    `forget`, `screenshot`, `eval`, `wait`, `key`, `click`, `set_size`, `requests`, `errors`), `SIZES`, `measure`
    (a form control counts in the 18 px floor), `mutate`, `put_file`, `read_file`, `write_status`. A `wait` on an
    expression that gives a DOM node never succeeds (a node comes back as `{}`): wait on `!!...`.
  - Tests: `python -B -m unittest discover -s tools -p "test_guide_app.py"` (39 tests, about 146 s, 2026-12-15);
    T900's eleven hand mutations caught (`.claude/scbot/notes/T900/` names them; the script was in the T900
    scratchpad), and before them six of the frame (the script is `.claude/scbot/notes/T890/mut.py`, git-ignored). Captures of every state: `.claude/scbot/notes/T890/capture.py`.
