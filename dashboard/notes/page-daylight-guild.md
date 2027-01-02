# The page: the daylight clock, the Daylight section, the guild jobs, the pages that stand alone

Moved word for word from this folder's old long notes file: lines 3225 to 3388, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The daylight clock on the page (plan T1108, stage P) · The Daylight section (plan T1144, stage C) · The guild jobs on the page (plan T1127, stage P) · The pages that stand alone (plan T1160, 2026-12-25).

### The daylight clock on the page (plan T1108, stage P)

`board.daylight` (`STATE.md`) says whether it is light where the user is, where they are heading and at their jobs: on Nyx I for the
strip's word and the panel, on every other body for the word alone (`panel` false). All in `web/app.js` under "the daylight clock";
the look is DECISIONS PG-39, the drawing the git-ignored `data/design/daylight/`. Every other place is the Daylight section's (next heading).

- **When.** `dayHear(b)` reads each message once, before the strip, into `dayNow`, a clean copy (a part of a wrong type is left out). Null
  without a block, with a `turn_min` that is no turn, and outside the game (`RO_OFF_RULES`, as the ship band): then no word, no
  panel, no room taken, and the page is the one without the key. A job on Nyx I held from Levski gives the panel
  and no word (plan R1).
- **The strip's word** (`dayWord`, `#s-day` in `.si__top`): on the label's line of the place cell, over the name, which does not move;
  only when the first row is where the user is heading or stands.
- **The panel** is a block `day` that `dayPut()` adds to the view's own (after `footHands`, before `freeBlocks`): Travel after `dest`; Now
  after the last of `top`, `health`, `here`, `mats`, `con`; Combat, Mission and Cargo before `ctl` or `hands`, else last. Travel and Now
  draw the rows as they come and three halls (`dayPick`: the first two not dark and the first dark one, in the service's order). A
  job's view with no `model.contract` draws them too (on foot they go for Vitals, the last first: `freeFit`'s `is-given`); with one it
  draws no halls: the large row is the row whose `contracts` holds `model.contract.id`, with that contract's title, then the
  other `job` rows; while a jump is under way, or no row holds the id, the rows as they come; with no row, no panel. A row is never
  known by its `place`: that is null for a spot with no name of its own ("Near Spinebreak Farm"), and two rows may have it so.
- **Time.** `dayLight(place, now, turn)` is pure: each change comes next at `now + ((ms - now) mod turn)`, a whole turn later at its very ms,
  and the first one says the state. So a page that slept, a clock that jumped and a lost service are right at the next tick.
  `dayGap()`: near a pole a place has sunrise and sunset alone (never fully dark) or light and dark alone (never fully light), and
  dusk turns to dawn there with no change to say. So the words ("Twilight, 24 min", with the change that comes), the mark (a half
  sun with no arrow) and the bar (a flat band, no slope) are one for both, in the panel, the strip, "Job site" and the section. The
  words are written each tick (`setText`: a changed length refits the view, as any live text), the bars and the half hours at a
  new minute or state only. No request comes of time.
- **Time rebuilds nothing.** The block's data holds only what stands still (names, towns, jobs, how many halls, the trust, `ask`); the
  rest is written live from `dayNow` and `dayShown`, the halls' names too, and no word changes a row's height (one line, an ellipsis,
  the whole text in the title).
- **What gives way** (`DAY_CUT`): the game's readings first (`freeFit`), the halls' rows 7.6 (their head with the last), the views' own lists
  at 7.5 to 7.3, the places after the large one 6.9 and "+N more", the panel 6.8; halls and places are `data-fresh`. Nothing at 6.7
  or under goes for the panel; the strip's word never goes. In the user's frame, with a time limit and three places, "+N more" comes at
  four objectives in Combat and Mission and at six in Cargo, and one objective later the whole panel goes. A reading that was not
  drawn needs 48 px to spare (`freeFit`): Travel opened with three places shows Flight alone, and Doors stays only when it was there.
- **The two buttons** (`dayAsk`): `POST /api/daylight` through `change()`; the page notes nothing itself, "Noted, 7:47 AM" comes with the next
  message. With the service gone (`body.is-offline`) they are hidden and their room stays. `refusal()` says a 503 whose `error` starts
  with "it could not be saved" in its own words (the other 503s are the log being caught up).
- **"All halls"** (`dayAll`; here, and in "Job site" always) picks the view "Daylight" and sets `ds.want`, so that its next opening is
  Nyx I with "Guild halls" chosen, wherever the user is; a refusal forgets it. Until Dec 25 it was a layer of its own over the view.
- **Tests:** `tests/test_page_daylight.py` (34, about 120 s, Edge), and the two of `Captures`, which run only with
  `DAYLIGHT_CAPTURES=<folder>`: the design's pictures by its names, the light look too, and `measured.jsonl` (45 s). On Dec 23
  every panel in them was within 1 px of the design's height in all four frames, with the same readings left on the page [seen].
  A click by the real pointer waits 0.8 s after a redraw (`MOVED_MS`), and a scene that is to show which readings *stay* is drawn
  without the block first. The page's clock is the test's (`go`), minutes ahead of the last message: so each `go` sends the page a keepalive first
  (`gone` holds it back). Without it a second tick in the same minute took the service for gone, and its banner hid the ship's band
  over the panel, 97 px, in 2 of 60 runs; the page itself was right. On `main` and live since the afternoon of Dec 23. One real dawn was compared with the clock that day, before the page was live:
  it said sunrise 12:23 PM at two sites, and the user saw daybreak there at almost 12:23 [told]. No sunset yet.

### The Daylight section (plan T1144, stage C)

The view "daylight", by hand only (`VIEW_LIST` and `plan.VIEWS`, after Travel; no rule shows it): pick one of 27 planets and moons and
see for each place on it light or dark, for how long, when it changes, the local time and the ground. In `web/app.js` under "the
Daylight section" (`ds*`), `.ds` in the sheet; the look is DECISIONS PG-44, the drawing the git-ignored `data/design/daylight-section/`
(its `list`; `halves` and `board` were not chosen).

- **Data.** `GET /api/catalog/daylight` (`dsModel`), fetched when the view is first drawn, then kept. The view's model
  (`daylight.view`, read by `vDaylight`) brings what moves: the body to open on, every body's clock (`shift_ms`, `trust`) and the
  user's own rows. Time asks for nothing.
- **One block that is never redrawn.** `vDaylight` gives `B("ds", "ds", null, dsBuild)`; a message and a second both go through its one
  live writer, `dsTick()`. Each part (`frame`, `picker`, `head`, `own`, `bar`) has a key of what stands still in it (`dsKeyed`)
  and is built again only when that differs; the lines are kept by `dsStill`. With another view shown nothing of it runs.
- **What is picked is page state** (`ds`): the body, Nyx I's chip, the ground, the local time, the search, an opened region, how many rows. No request,
  nothing saved, and no message changes it. The view opens on `start.body` when its `why` is not null, else on the last body
  picked on this page, else on Nyx I.
- **A place's light** is `dsLight()`: the four times of the body's day in the catalog and the clock's `shift_ms`, equal to `daylight.light` to
  the ms (the test holds 440 of them against it). The mark, the words, the bar and the hours are the panel's functions. `dsLocal`:
  the local time by the place's own sun, down to ten minutes. A search spans bodies with days of 109 to 386 minutes, so all its
  bars are three hours, and `dsSpread` repeats a change on a shorter day.
- **The order** (`dsRank`): in light first (dusk and dawn count): always light, then the ones that never get fully dark, then the most light
  left; always twilight closes them; then the dark ones, the first to get light first. Among the halls that is the
  service's own order (`daylight._order`). Worked out at a new minute, at a moved clock and at each choice, never while the pointer or
  the keyboard's focus is in the list (`dsHeld`): nothing slides away under a click. The texts go on.
- **Lines.** 30 a group, then "Show 30 more". The right column is 20 times the small type for every kind of line, so the bars and
  the minutes stand in one column and nothing in it is cut. Under the name: the ground with its drawing (trees filled,
  open ground in lines), the local time, then the quiet line, whose end is cut first: "scattered trees" (`t` 1: models that
  stand there) or "trees can grow" (`t` 2: a climate where trees live), "mixed ground" (`m`), the job's title, the town. A ground
  that is the whole body's is said once in the head ("Desert everywhere"), and one no place has reads "Ground ?" there.
- **The chips.** Nyx I's four (regions, guild halls, hostile sites, all); then the grounds, where the list has two or more. "No trees"
  keeps the places with a known ground that is neither Forest nor Savanna and has no `t`.
- **A local time wanted** (`ds.hour`, 0 to 23, or null: ask with `=== null`, for 0 is midnight; T1180, the drawing the git-ignored `data/design/daylight-time/`).
  `dsHours()` makes the control (`.dst`) and, while `ds.hours` is true, the 24 hours; both are in the key of the `bar`. `dsWhen()` is `daylight.at_local`'s sum
  and rule, held to the ms against it for every place of three bodies and all 24 hours (`STATE.md`, "When it is a wanted hour there"); an item's `when(now)`
  gives it, `dsSoon()` its words, `dsNear()` its place in the order, `dsOdd()` the mark after the figure where the hour promises another light, and
  `dayBar`'s last argument the frame. With no hour the line, the order and the bar are as they were. The chip, a search and another body keep it; the ground goes with the
  body, as before; `dsBuild` (the section opened anew) starts with none. Time changes a line's words in place and no node, and the order by the same rule as ever.
- **What gives way:** only the list scrolls. In a region under 900 px tall (the terminal shown) go the notes under the bodies, the sentence about
  the day and the own rows after the first ("+1 more"). From 1500 px of width the bodies and the own rows (four at most) stand
  left of the list, 880 px wide.
- **Cost** [seen, Dec 25, Edge headless on this PC, layout included]: a new order of Nyx I's 635 places with 60 lines drawn, once a minute, 31 ms (40
  at most); a second's tick with 60 lines, 0.7 ms (1.4 at most). A place's line is 66 px upright, a region's 71.
- **Tests:** `tests/test_page_section_daylight.py` (37, about 90 s, Edge, by class: `Opens`, `Light`, `Order`, `Picks`, `Hour`, `Words`, `States`, `Room`):
  an invented catalog of four bodies, the real places where it says so. `DAYSECTION_CAPTURES=<folder>` takes the design's scenes
  by their names (`DAYSECTION_ONLY="nyx halls"` some of them), the light look, `measured.jsonl` and the cost. Built and
  tested; not yet used in play.

### The guild jobs on the page (plan T1127, stage P)

`board.guild` and `GET /api/guild` (`STATE.md`) on the page: is the job's site worth it, what shoots there and since when, the plan of
the step; at a guild hall the jobs worth taking; the highlights of the whole strategy. All in `web/app.js` under "the guild jobs on
Nyx I"; the look is DECISIONS PG-40 (way B, one panel "Job site", the user's pick of Dec 23). The drawing is the git-ignored
`data/design/guild-jobs/`. The words are the message's; the page words only its labels, and what is not known reads "?".

- **When.** `gjHear(b)` reads each message into `gjNow`, a clean copy, null outside the game. `gjPut()` stands after `dayPut()` in
  `renderView`. In Combat, Mission and Cargo the job is the one whose `contract` is `model.contract.id`; its panel takes the daylight
  panel's place and Combat's records block is not drawn. With none in the block (a job elsewhere, or more than three guild jobs held)
  the daylight panel stays. Travel: a line a site of the first job, over the daylight panel. The hall's list: only while the strip's
  place is that hall, in those three views, Now and Contracts. The highlights: in the open in Contracts with nothing held and nothing
  carried over, where there is room (*What gives way*), else a layer (kind `guild`, `gjHome`) behind the "Guild jobs" button in the
  view's head, the panel's and the list's. They are fetched once a page, when first drawn (`gjEnsure`); a failure says why and offers "Try again".
- **The clock** (`gjClock`) is one line, as tall in every state, written by the page's own timer from `clock.in_ms`; `fire_s` comes in
  the block whether the clock runs or not. Amber with the seconds before it, red from it, the words alone past 60 s, "No turret here"
  where there is none, "may be shooting" where the turrets are not known. It is not in the block's data: no message or second
  rebuilds the panel. The light of every site is the block's own, turned by `dayNow.turn`.
- **The words** (T1142, DECISIONS PG-43; `GJ_WORD`): "By air", "By air, harder", "On the ground" for a site; "Leave" (`GJ_LEAVE`) for a job alone. A job with `words` has its own three
  (`gjWords`, T1256: Generator Strike's "Take it", "Take it, trees", "Give back"), wherever a site of it is rated. In the panel's large type yellow is the part before the comma with
  the part after it ("harder", "trees") beside it, and red stands on two lines (`gj__big--two`), as tall as one word. A group of names is one text with its reason after it (`gjGroups`, `gj__for`). The turret card whose `do` is the red word is drawn red.
- **A job on foot** (`on_foot`, T1256: Generator Strike) has no clock in its panel, whatever the log says: a man on foot is nothing to a turret, and whether
  they fire at the bike is not known, so nothing on the page says either.
- **The highlights' two blocks** are one drawing (`gjWay`): the way in, which goes as a whole and last (`way`), and the opening by air.
- **What gives way** (`GJ_CUT`): the readings; under a job's panel the hall's list (7.7 to 7.77, the last job first, "+ N more"); the plan's lines 7.2, the other sites 6.95, the panel 6.75. The rating, the rule and the clock go only with
  the panel. In Now and Contracts the list is what the view is for (6.6), and the place's record, its rocks, the daylight panel and the
  tracker's ended contracts go before it.
- **The highlights in Contracts** (the lead's ruling, Dec 23). **In play the tracker's rows come first:** held, ended and picked rows
  are as many as without the highlights, which stand in the open only where they fit whole beside all of that (`fresh`, 9.5). With no
  game running (`gjIdle`: the view's rule is "no_game", also on a view picked by hand), or with no row in the tracker, they come first,
  once they are read: the tracker gives way (7.9, its rows before it), then their own lines, and in a region too short for them they go
  too (7). The head always holds the "Guild jobs" button, hidden by the style sheet while the highlights are drawn. It makes the head no
  taller: it stands on the first line, its height taken back by its margins, and in a narrow region the kinds go on two small lines.
- **Vitals on foot** (`freeFit`): where it does not fit beside the panel, the contract card's record line and then the plan's lines
  (`data-give`), the last first, are hidden (`is-given`) until it does; where that does not help, they all stay. In the user's frame
  Vitals stays with one and two jobs, by the test; with three it goes when the first is a two-site job.
- **A target the server never made** (T1138, DECISIONS PG-41; a job's `missing`): `gjWord`, the first line under the head, in Travel's panel
  too; the view's own job first, another one's with the job's name. It never gives way. The service sends "leave" with the firm one, so the verdict
  and the rows need nothing of their own. The objective's words can name the wrong site: "Rashad Arrieta Located at Lulu's Lab" had its
  marker 231 km away, "Tyler Yamada Located at Battlefall Bunk" 7 km [seen, Dec 23, 2026]; the panel goes by the marker. Two faults of the panel in a
  job with several computers were mended with it: "Located at" ended the work at the site it announces, and a second "Use Computer to
  Get Intel" kept the first one's id and time, so the panel stood at the computer. **A generator job's generators** (T1186) come by the same
  key, the firm word only, 10 s after the arrival: the page has nothing of its own for them. Tests: `tests/test_killtargets.py` (the service, no browser), and
  `ATargetNeverMade` in `tests/test_page_guild.py`.
- **A site rated red** has the rule and the table's `drop` alone: the service sends that for the plan and no note, so the page knows
  nothing of it. The rule there is the step's `red` where it has one. **The first site** is the one the view's large line names, by the service too (`job_sites`), unless one is reached.
- **Tests:** `tests/test_page_guild.py` (54 and two of pictures, Edge, each class under 30 s): every scene's message is made by the real parser, state and
  board from invented lines, stage S's samples and the real table, with the three jobs that are done as they were flown but in the scenes "s-" and "x-" (T1256). `GUILD_CAPTURES=<folder>` writes the design's pictures by its names,
  the light look too. The design's state f (a site not known yet) has no message: the service leaves such a job out. **Not seen on the
  side monitor, nor in play.**

### The pages that stand alone (plan T1160, 2026-12-25)

Some sections are also a page of their own: one HTML file with everything in it, `docs/<name>/index.html`, which opens from
disk, from a web host and at this service's `/<name>`. Which ones there are, how one is made and how one is added:
[`../docs/AGENTS.md`](../../docs/AGENTS.md). What it means for whoever edits this page:

- **The marks.** What stands between `// [alone: <part>]` and `// [alone: end]` in `web/app.js` (in `web/style.css` the same
  words in `/* */`) is also cut into those pages. The code there may use nothing from outside the marks but what
  `web/alone/host.js` gives; the build names each fault with its file and line. A rule for a section goes inside its marks too.
- **After a change inside the marks,** in `web/alone/`, in `tools/alone/`, in the default color or in a table a page shows, run
  `python tools/pages.py build` and commit `docs/`. `tools/test_pages.py` fails until then.
- **Where a page must do otherwise than this one,** `app.js` has a hook outside the marks (`const dsAlone = null;`), the cut code
  asks it (`dsAlone ? dsAlone.x() : ...`), and the page's own script gives it. This page draws what it drew.
- `web/alone/` holds the frame (`page.html`, `host.js`, `alone.css`), the front page (`front.html`), the worker for a day without
  a network (`sw.js`) and each section's own script and style. The service serves none of it, only the finished page.
- **Tests,** in a browser: `test_page_alone.py` goes over every page and the frame, `test_page_alone_<name>.py` holds a section's
  own, `alone_page.py` is their base class; `test_pages_route.py` is the service's side.
