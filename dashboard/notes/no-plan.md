# The dashboard without a game plan: the picks, the catalog, the two rules

Moved word for word from this folder's old long notes file: lines 1877 to 2059, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The dashboard without a game plan (plan T277, 2026-12-05 to 12-07) · The picks · The place suggestion · The stay, the arrival and `mined_t` · The two rules · The catalog · Each ore's best spots · Each ore's mining modules · What each view says with no plan · Measured (the dashboard without a game plan, the service, 2026-12-05) [seen].

## The dashboard without a game plan (plan T277, 2026-12-05 to 12-07)

The user, on 2026-12-04, seated in a mining ship with no plan run, found Mining saying "No ores to
show" and asked for every known ore in a table, a pick of one or several shown as the normal large
cards, the same for the other views, so that the dashboard is "not beholden to our game plan" [user].
Plan T277 (git-ignored notes) answered it in nine building stages and one of docs: P1, PC, PR, P2,
PG and P3 here in the service, P4a, P4b and P5 on the page (its part of "The page" below), and P6,
these docs. Each was built in a worktree and reviewed before it landed; PG and P3 were built side by
side on Dec 5, and P6 was written while P5 was in its confirming review. The design the user chose is
[`DECISIONS.md`](../DECISIONS.md) PG-10 to PG-14; the user's answers to the plan are VW-21 to VW-25,
and the plan's own choices that shape what the user sees VW-26 to VW-31, DP-12, DP-13 and PG-16 to
PG-18. Every
shape below is in [`STATE.md`](../STATE.md) ("`picks`", "The endpoints", each view's keys); this
section says what exists and why. Built and tested; not yet seen on the side monitor.

**The picks** (stage P1, `scdash/picks.py`). One list for the whole dashboard, not one per view, in
the user block's `picks` beside the quick timers: up to six ores (`MAX_PICK_ORES`), each with a lowest
quality to take or none (the page offers Any, 600, 700, 800, 900 and 950; a stored one is a whole
number from 1 to 1000), and a place picked by hand. Three changing routes set them, each through
`_locked_change()` like the older ones: `POST /api/picks/ores` (the whole list in one request: the
page keeps a draft and sends it once, so six ores are not six waits), `POST /api/picks/place` (a
spot's key, or null to clear it) and `POST /api/picks/show` (the switch). A refused change changes
nothing, and no pick touches `data/config.json`. Whether a name is an ore or a spot is judged only
by an ore table that was read: with none, nothing is refused or dropped for it, and nothing but the
user ever deletes the ore list.

- **The switch** (DECISIONS VW-21). With a plan run current that gives targets and ores picked,
  Mining shows the plan's targets, and a switch over the cards shows the picks instead; `over` keeps
  the plan key (`run:<id>`, else `objective:<id>`, `plan_key`) the picks were shown over, so a new
  run starts on the plan again.
- **The place pick** stands above the log's place and is recorded with its anchor, the log's place
  key when it was made (`place_record`). It goes (`place_dropped`) when the log's location has a
  place key other than the anchor, when the stay's arrival (below) or a quantum target selected is
  later than the pick, or when the ore table has no such spot. A log-in at a station, a return from
  the menu and a respawn are no arrival, so they keep it at the anchor's own place; a jump point is
  no condition of its own (reaching one takes a quantum target). The strip never shows a hand-picked
  place as the location: the strip says what the log says (a choice of the plan's Architect, open to
  change).
- **The effective place** (`views.effective_place`, stages P1 and P3): the place every view looks
  things up by, the first of five that gives a spot of `reference/ores.json`: the current plan leg's
  spot, the place picked by hand, the log's place as a spot or a spot's field, the spot whose
  `places` list holds the log's place (asteroid bases), and the log's body when that planet or moon
  is a spot (so New Babbage gives microTech). One rule names it at the head of Mining and Salvage
  (round 5c): a pick is always named, a body only when it changes what the view shows.

**The place suggestion** (stage PR, option O1, DECISIONS VW-24: `service.last_seen`). At the
service's start and at each session start (`_refresh_last_seen`), the service walks the session
summaries in `data/sessions/` newest first, the current session's own left out, at most 20 files of
at most 1 MiB each. The first summary with a place ends the walk with its last place; one with a jump
and no place ends it with nothing (the user moved, nobody knows where). A last place that gives no
spot gives no suggestion, never an earlier spot (round 5a). The hint (`board_hints["last_seen"]`)
reads "Last seen: <place>, <date>, <time>" in the build's zone, and the page shows it, with a Use
button, only while no place is known: it is never the place itself, only a pick made from it is.

**The stay, the arrival and `mined_t`** (`scdash/state.py`; stages P1 and PR, with the fix rounds
T321, T373 and T377). `state.stay` is the unbroken time at one place key, `{"place", "t",
"docked_t"}`. Its `docked_t` is the stay's **arrival**: a docked location reached by a landing made in
play (`_arrive`, DECISIONS VW-27). A log-in at a station, a re-join after the menu and a respawn
write a docked location too, and none of them is an arrival, so `docked_t` stays None after them.
The stay ends when the location is left and when the user leaves the world, and every respawn starts
a new one at the respawn's own `Spawned!` time with no arrival; a landing id changed straight from one
landing to another keeps the standing of the one before it. `state.mined_t` is the event time of the
session's first mining evidence (the user's own ship aboard with the ship table's job "mining", or a
seat left in a vehicle of a class with that job: log facts only, the stream's seat never sets it), and
it never moves once set. Mining in the Hyūn is no evidence while its table job is null.

**The two rules** (stage PR, option O3, DECISIONS VW-24, VW-25, VW-28; `scdash/rules.py`). `sold_here`
brings up Selling and `refinery_here` Refinery, in that order (a sale just made is the newer
evidence), below every older rule and above stage FW6's `bought` and `else`. Five limits hold them to the
place of Now: they stand below every older rule; they carry Now's own context key (`now:<here>`), so
a view picked by hand outlives them; each needs evidence, not a location, and no plan run current (the
user's answer, Q7); each needs the user in the game world, on foot, at a known place; and each ends by
itself. A missing fact never makes one fit.

- `sold_here`: a commodity sale logged at this place that went through, or whose result the log did not
  give, at most `SALE_HOLD_S` (900 s, 15 minutes) before the session's last event, and **in the stay it
  was made in** (round 5a): so Selling does not come back after a jump and back, the menu or a respawn.
- `refinery_here`: docked at a place with a refinery, the stay's arrival at most `STATION_HOLD_S` (1,200
  s, 20 minutes) before the session's last event, a pilot seat left at or after that arrival
  (`state.ship_left`, round 5f, NP-R63: a flight through a gateway to its jump point, or into any
  station's zone, never brings it up, and at a real stop it comes up as the seat is left), no sale here
  since the arrival, and evidence: mining earlier in the session than the arrival (`mined_t`), else a
  refinery order the log saw complete at this station. **A completed order counts at any time in the
  session** (round 5a), so a later arrival at that station in the same session shows Refinery again for
  its 20 minutes.
- Their limits are counted in the log's event time (`session["last_t"]`), never the wall clock, so a
  replay chooses the same views. The times in `view.why` ("A sale was logged here at 4:05 PM") are in
  the build's `tz` (`_why_time`, round 5a, NP-R50), with the day before the clock when its date is not
  the last event's.

**The catalog** (stages P2, P2-fix and PG; `scdash/catalog.py`, `GET /api/catalog`; DECISIONS DP-12).
Every ore (39)
and every mining spot (79), worded by the service once, built at the start (`_build_catalog`, outside
the lock) and served whole as bytes, never inside the message: the message carries only its short
hash, `catalog_rev` (`board_hints`), and the page fetches the catalog the first time the ore table
or the chooser is on screen, never at page load, and again when the hash changes, once per hash the message names (T533: an answer
of another hash is held as it is; before, every draw fetched again, so a hash the fetch never returned was asked back to back while
the table was on screen). One build per service run, like the tables it
reads (`RefData` reads each once), so the table and the cards cannot disagree. Each ore's row carries
its modes, tier, where it is found, one rock's cluster reading, its best price and refinery, and what
it crafts; an ore listed twice at one spot counts with the larger share (round 5b). The places are
grouped as the chosen capture draws them: a planet with its moons in orbit order, then "Belts and
bases" last, per system (Stanton, Pyro, Nyx; DECISIONS PG-18), from each spot's `planet` and each
system's planets and moons that `reference/build_reference.py` writes into `ores.json` from the game's
star map (stage PG; no new command after a patch). A failure answers 503 with why; the hint stays null.

**Each ore's best spots** (T525; the model by T534, `scdash/bestspots.py`; DECISIONS PG-21, VW-42, VW-43).
One function, `bestspots.block(ref, ore, floor, system)`, gives an ore's top three spots, ranked by rule A
(share times the low end of the odds at the floor; ties by the nearest refinery's distance, then the name),
the place's system first; each spot with its share, odds (a range), grade, and nearest refinery in its system
with distance and bonus. Three places carry it, all named `best_spots`: the catalog's rows (at 800, under
`""` and each system), the picks block's `ores` (at the pick's floor) and Mining's cards (at the card's
floor). Shapes: STATE.md, "Best spots". Tests: `tests/test_bestspots.py` (34 tests, invented tables, and the
committed tables against T525's worked examples). The page draws it (T536, "The page", the ore table's and
the cards' best spots).

**Each ore's mining modules** (T544 stage M; `scdash/modules.py`; the plan is `.claude/scbot/notes/T544/PLAN.md`
6.4). One function, `modules.block(ref, ore)`, gives an ore's `modules`: the set to fit in the laser the table
is worked out for (`setup`, the table's fitted set, one or two names: Rieger-C3 + Focus III in the Golem Teach's
Special's Pitman by the user's rule since Dec 19, DECISIONS PG-36 (two Rieger-C3 from Dec 12, PG-28), and Overrun + Deluge on the four hardest ores (two Overrun until Dec 13), PG-28 and its amendment; two Rieger-C3 on Taranite and two Focus III on Hephaestanite since Dec 21, the rule's `by_ore`, PG-38; one name in a laser of one slot, as the
Hofstede-S1 of PG-24), the harder
sets for a rock that reads
impossible cut to at most two (the first that fires nothing, if any, and the last: two Rieger-C3 and two Surge
since Dec 19, so the Overrun + Deluge the table has between them on seven ores is not shown; on Taranite the Overrun + Deluge
and two Surge, on Hephaestanite two Rieger-C3 and two Surge, since Dec 21), the mass the default
breaks (`reach`, null while the table's `mass_proven` is not true) and a gadget (with the set its `with`
names, the last resort since PG-28); `{"mode": "hand", "setup": null, "modes": [...], "tool": "ATLS GEO"}`
(or "vehicle") for an ore no module applies to, `tool` the table's `tools.vehicle.name` or null (T657 stage
W, T668); null for an ore the table does not have or cannot
give whole. It carries no words: the page writes the line. It reads `reference/mining.json` (stage R)
through `RefData.mining_entry` and `RefData.mining_tools`, once per run; a table that is missing, unreadable or of another build than

`ores.json` (`_meta.build`, read from the head of `ores.json`) gives null for every ore, and the reason is
noted once in `RefData.loaded` ("mining (stale: built for ..., ores.json for ...)"), which `status --json`
lists under `reference_tables`; nothing is written to `service.log`. The same three places carry it as
`best_spots`, each as `modules` beside it: the catalog's rows (null for a row that cannot be picked), the
picks block's `ores` and Mining's cards (each in a guard of its own). Shapes: STATE.md, "Mining modules".
Tests: `tests/test_modules.py` (invented table `tests/mining_fixture.json`; `RealTable` reads the committed
table and skips while it is absent). `tests/views_baseline.py` takes each card's key out before hashing
(`ores.*.modules`). Drawn since T544's stage P (T552, Dec 9; DECISIONS PG-22).

**What each view says with no plan** (stage P3 and its fix round; `scdash/views.py`; the page's part is
stage P5's, below). The views read the price table only through `RefData`'s lookups, and a price is
dated by its own row (DECISIONS DP-13); a view names its spot by one rule (VW-29).

- **Idle, and every view's bottom row, for a person who has only just installed it** (T1210): no plan note, because most
  people never make a plan (`plan.page_notice`; the log and `status` still say "there is no plan.json yet"), and with no
  session known either, "Start Star Citizen. This page fills in as you play." under "Nothing running" (the idle model's
  `do`). Tests: `tests/test_first_look.py` (7, about 12 s; one of them in Edge, both layouts, then a session played).
- **Mining**: the picked ores as cards, or with a place known and nothing picked, the place's ores the
  rarest first, by name within a tier (Q3, DECISIONS VW-23); each card gains where else it is found,
  its sell price, what it crafts and the most-used item (`crafts`, `found`, `sell`); "Rocks here" in
  Mining's order, six names and a count of the rest; "Refinery best: " over the three best bonuses;
  and with no place known, the states the readings list draws without one.
- **Travel**: `arrive_from` "place": what the destination holds of the picks.
- **Refinery**: `refine_from` "picks" (the picked ores' bonuses here, and a station better by two
  points or more: `better`) or "place" (with nothing picked, the eight best bonuses here; their rows carry `better` too,
  which the page does not draw).
- **Selling**: `rows_from` "picks" or "place" (what, this place's price and the best price elsewhere,
  `best`, on every row; with no place known, `best` alone), and `prices_note`, one line when there is
  no price table.
- **Salvage**: its scan readings list by the effective place (NP-R43),
  and `sell.lines`.
- **Cargo**: `trade.best`, the three best dated prices for the commodity the log saw bought, with the
  gain. **Now**: the digest `here` (at most four lines on the effective place: its rocks, its refinery
  and prices) and `picked`. **Idle**: the picks in one line.

### Measured (the dashboard without a game plan, the service, 2026-12-05) [seen]

- **The crafting table** (stage PC's fix round): `reference/crafting.json` 18,433 bytes (36 ores,
  4,341 uses by player blueprints); the run that writes it 23.8 s, peak working set 737 MB, the game
  closed.
- **The catalog** (stage P2): the answer 45,850 bytes with the price table of the checkout it was
  measured in, 43,612 without one (the plan had guessed 55 to 60 KB); built in 26 to 34 ms over three
  runs; under `tracemalloc` a peak of 2.56 MB, 1.05 MB kept; the process's private bytes 2.6 MB higher.
- **The catalog from the one index** (stage P2-fix, the same day): built in 15 to 18 ms (P2's code 17 to
  18 ms in the same runs); private bytes 1.6 MB higher; under `tracemalloc` a peak of 1.44 MB, 1.13 MB
  kept. After its first two steps (the one index as the source) the answer, parsed, was equal to P2's
  (45,850 bytes, 43,612 without prices), `rev` aside; its last two steps changed Nyx's groups,
  `refine_from` and `prices_from`, and left it at 45,784 bytes (43,539 without prices).
- **The catalog grouped by planet** (stage PG): 45,295 bytes, 43,050 without prices; 13 groups in
  place of 31. `tests/test_catalog.py` pins the size measured, with a quarter more as its bound.
