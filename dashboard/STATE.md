# What the page receives in stage 3

*The contract between the logic (`scdash/board.py` and the modules behind it) and the page
(`web/`). The page builder works from this file alone, so every key is here: its type, when it
is null or empty, and an invented example per view. Written 2026-11-27 with the code; change both
together.*

## Where it comes from

```python
from scdash import board
payload = board.build(state, plans, user, now, game_running, tz=None, readouts=None, rig=None, hints=None)
```

- `state`: the `LogReader`'s `State`.
- `readouts`: the stream's model (`readouts.Readouts.sample()`) or None; see "`readouts`".
- `rig` (stage M2): the operator mode from the rig's own presses,
  `operatormode.Tracker`'s model `{"operator": "GUN" | "MSL" | "SCN" | "MINE" | "SALV" | null,
  "laser": "FRACTURE" | "EXTRACT" | null}` (`laser` stays null while `operatormode.LASER_TRACKING` is
  False, the shipped value), or None when the service does not read the rig's buttons
  (`rig_input.enabled` false, a replay). `rig_input.enabled` is false in the code and in
  `config.example.json`, and on in the live config since 2026-12-02, about 9:20 PM (the user's word,
  6:58 PM, once the HID backend of stage H1 and stage H2 were on `main`; winmm's reader, about 2 to
  4.5 % of one core, is gone), so `rig` is not None in the live service while the game runs. Since stage H2 (the user's "Show
  unknown") a press made while another window is in front (or with no foreground window, or before
  the game's process ids are known) makes `operator` null, as a seat change does, until a knob detent
  made with the game in front. Put in the views' context as `ctx.rig` and nothing more: the band's
  `MODE` cell draws it (stage M3, `mode.operator`). `board.pick` takes the same model (no rule reads it
  yet). How it is made: `dashboard/AGENTS.md`, "The rig's inputs".
- `plans`: a `plan.PlanStore` over `data/plan.json` (or a plan dict, or None).
- `user`: the `user` block of `data/state.json`, where the service keeps quick timers, the view
  picked by hand and the user's picks (the ores and the place, "`picks`").
- `now`: seconds since the epoch, from the service's clock (the replay clock in a replay).
- `game_running`: whether the game process is running. The log alone cannot tell, because a
  crash leaves no line.

The payload is a pure function of those. It reads no clock. It changes with `now` only at the
moment `next_change_ms` names (the next local midnight is always among those moments, because
"10:24 PM" becomes "Nov 26, 10:24 PM" then), so rebuild it when the state changed or when that
moment has passed, never every second. Countdowns and clocks are drawn by the page from the
`*_ms` values and its own one-second timer: no text in the payload counts up or down.

A `now` that is not a finite number from 1971 to 2099 does not raise: the last event's time
stands in for it and `problems` names `"now: not a usable time"`.

Every text has been through the state's scrubber: another player's name reads "another player",
the user's handle "you", and no control or bidirectional character is left. Every text
is at most 300 characters (`board.MAX_TEXT`; longer ones end in "…"). Every list is bounded.

The service sends it as `board`, beside the stage 2 message parts (`service`, `clock`, `flags`,
`state`): the last section, "The message and the endpoints", has the whole message and the four
changes the page can ask for. The page (`web/app.js`, since 2026-11-28) takes its alerts from
`board.alerts` only: they hold the preflight, downed and hangar alerts the stage 2 page built by
itself. `state.alerts`, `state.timers`, `state.plan` and `state.view` stay empty.

## Conventions

| Kind of value | Form |
| --- | --- |
| A time to count from or to | `*_ms`: integer, milliseconds since the epoch (UTC). |
| A time to show | `*_text` or inside a worded string: local time, `"10:24 PM"` on the same local day as `now`, else `"Nov 26, 4:21 PM"`. Dates are month first. |
| A time for the record | `t`, `ready_at`, `cleared_at`, `updated`: ISO 8601 UTC with milliseconds, `"2026-11-27T00:20:00.000Z"`. |
| A figure to show | A string, already worded: `"11,655"`, `"2.66"`, `"+8%"`, `"218,400"`. Never format these again. |
| A fraction for a meter | `fill`: a number from 0 to 1 (set with `style.setProperty("--v", fill)`). |
| Nothing known | `null` for a value or a block, `[]` for a list. A block that is null is not drawn: no empty box, no zero. |
| A tone | `"bad"` (red, octagon), `"warn"` (amber, triangle), `"ok"` (green, check), as the mockup's `alert--bad`, `alert--warn` and the check icon. |
| A checklist state | `"done"`, `"now"`, `"next"`, `"later"`, `"failed"`: `obj--done`, `obj--now`, `obj--next`, the plain `obj`, and a failed row. Legs and steps use `"done"`, `"now"`, `"later"`. |

## Top level

| Key | Type | Notes |
| --- | --- | --- |
| `schema` | int | 1. |
| `view` | object | Which view and why (below). Never null. |
| `model` | object | The view's model; `model.view` names it. Never null. |
| `strip` | object or null | The status strip's words. Null only if it could not be built (see `problems`). |
| `alerts` | list of alert | At most 6, red first, then amber, then green, newest first within each. An alert whose key is in the user block's `dismissed.keys` is left out before the cut to six, so up to six alerts not dismissed are sent. |
| `alerts_dismissed` | list of `{kind, level}` | Since plan DX: the alerts that hold now and that the user dismissed on the page, as their `kind` and `level` and nothing else, in the built order, at most 6; `[]` with none. The page does not read it; the session recording's page line does. Absent from the failed payload's shape. |
| `timers` | list of timer | At most 20: running (soonest first), then ready, then done. The user's quick timers always have room (at most `plan.MAX_QUICK`); the plan's fill the rest. |
| `plan` | object | The plan's state (below). Never null. |
| `unmapped_contracts` | list | Contracts the reference table could not place: `{"contract", "generator", "title"}`, any of them null. For `data/unmapped.json`; the page need not show them. |
| `next_change_ms` | int or null | When the payload next changes without a new event: an alert expiring, a timer coming due, a quick timer dropping out, or the next local midnight. Null only when even midnight cannot be told (the payload that failed to build). |
| `readouts` | object or null | The telemetry stream's readings, worded (below, "`readouts`"). Null with no stream model, and in the payload that failed to build. |
| `picks` | object | The user's picks (PLAN T277 stage P1; below, "`picks`"). Never null: a payload that failed to build carries the empty block. |
| `last` | object or null | Since plan T539 stage K2: the last known state, from the closing state the recorder keeps (below, "`last`"): the balance, the last ship and its fuel, each with its time. The page's strip shows its balance while the game starts, until the live one comes (the hand-over); the idle model's `last_known` is the same object. Null with no hint, when neither a balance nor a ship can be worded, and in the payload that failed to build. |
| `daylight` | object or null | Since plan T1108: is it light where the user is, where they are heading and at their jobs, on Nyx I and since plan T1144 on every planet and moon that turns, and until when (below, "`daylight`"). Null where it has nothing to say. |
| `guild` | object or null | Since plan T1127: the strategy for the Mercenary Guild's jobs held, and at a guild hall the jobs worth taking (below, "`guild`"). Null where it has nothing to say. |
| `problems` | list of strings | Parts that failed and were left empty, such as `"model: KeyError"`, `"now: not a usable time"`, or `"build: KeyError"` when the whole payload fell back to an empty Now view. Empty normally. The service logs them; the page can ignore them. |

### `view`

| Key | Type | Notes |
| --- | --- | --- |
| `name` | string | The view to draw: `now`, `travel`, `daylight` (only by hand), `mining`, `salvage`, `combat`, `cargo`, `mission`, `contracts` (the contract tracker, since stage TR2), `refinery`, `selling`, `preflight`, `idle`, or `reference` (only by hand, below). |
| `rule` | string | The row of the rules table that chose `auto` (`no_game`, `menu`, `downed`, `travel`, `leg`, `sell`, `contracts`, `contract`, `ship`, `operator`, `sold_here`, `refinery_here`, `bought`, `trade_pin`, `kiosk`, `else`; `error` if the payload failed; stage FW6's three, `contracts`, `operator` and `bought`, are described under the rules below). `sold_here` and `refinery_here` (PLAN T277 §4.9, stage PR) stand directly above `else` and carry its context key, `now:<place>`, so they show only where Now would have shown and a hand pick outlives them; both need the game world, no plan run current (`plan.current_run`), the user on foot and a place the log names. **`sold_here`** chooses `selling` while `state.trade` holds a `commodity_sell` at this place (`names.place` of its `at`) whose result is `Success` or not logged, at most `rules.SALE_HOLD_S` (900 s) before the session's last event (each sale renews it), and made in the current stay (not earlier than `stay.t`, with `stay.place` this place), so a sale does not bring Selling back after a jump and back, the menu or a respawn; `why`: "A sale was logged here at 4:12 PM". **`refinery_here`** chooses `refinery` while the location is docked at a place with a refinery (`RefData.has_refinery`), the stay has an arrival (`stay.docked_t`, below) at most `rules.STATION_HOLD_S` (1,200 s) before the session's last event, no such sale here is later than that arrival, a pilot seat was left at or after that arrival (`state.ship_left`'s `t` not earlier than `stay.docked_t`; PLAN T277 NP-R63), and either `mined_t` is earlier than the arrival or `state.refinery` holds an order completed at this station (`names.find_place` of its `station`; any row of the session, whenever it completed); `why`: "On foot at a refinery after mining this session (docked 3:52 PM)" or "A work order completed here at 3:40 PM" (the newest such order). The times are in the build's `tz` (None: the machine's zone): the clock without seconds, with the day before it when the time's local date is not that of the session's last event (`rules._why_time`). Limits count in event time, never the clock. |
| `why` | string | A plain reason, such as `"At leg 2 of Run A: MIC-L2"`. The page shows it only as the tooltip of the desk panel's "auto" tag: the view itself, and the pick bar's "Live would show ...", say what the user acts on; the rule's reason is for a look on demand (T142). |
| `context` | string | The key a hand pick is kept under: the rule and its subject (this jump, this leg, this contract, this ship, this place), at most 120 characters (a longer one keeps its start and a hash). Informational for the page. |
| `auto` | string | The view the rules chose; equals `name` unless a hand pick is shown. Never `reference`. |
| `mode` | string | The mode the reference cards open on: `mining` or `salvage` when the rules chose that view (or, while the game runs, the seated ship has that one job), else `flight`. Present on every view. |
| `picked` | bool | True when `name` is the user's hand pick. |
| `pick_dropped` | bool | True when a hand pick was given but the context has changed: the service should forget it. Never true for a `reference` pick. |

**Picking by hand.** The service saves `board.pick(state, plans, name, game_running, now)` as
the user block's `view` and removes it when `pick_dropped` says so. A pick of a view stays while
the context is the same: walking between zones of one place or opening the storage screen is no
change; a new jump, leg, contract, ship, place or session is. `board.pick(..., "live")` returns
None: save None, and the rules choose again.

**The reference view** is the rig's button-reference cards. No rule chooses it; only a hand pick
does, and a change of context, a restart of the service or the end of the session never drops it.
It stays until the user picks Live. Alerts and timers are built as on any view, and `view.auto`
says what the rules would show, so the page can offer the way back. Its model is
`{"view": "reference", "mode": "mining", "auto": "mining"}`: the cards themselves are a static
file the page loads; `mode` is the tab to open them on. That file (`/rig/rig.json`, schema 2, and
the eight images it names) is described field by field in [`RIG.md`](RIG.md).

The rules, first that fits (`scdash/rules.py`, `RULES`): no game running → `idle`; starting or at
the main menu → `preflight`; downed or dead → `combat` when a combat contract is active (the
mockup's `#downed` screen), else `now`, with the red alert on top either way; a quantum target
chosen and not arrived (and less than 20 minutes old by event time) → `travel`; at a leg of the
plan's current run → that leg's `view`; at a place the plan has a sell list for → `selling`; an
active contract → its view from the contract table (`combat`, `cargo`, `salvage`, `mining`, or
`mission` for any other kind, known or not); in the pilot seat of a ship with one job → that job;
anything else → `now`.

**Stage FW6's three rules and the leading contract** (rulings U18 to U20). `rules.choose`,
`auto` and `pick` also get the rig's model (`rig`, `operatormode.Tracker`'s `{"operator", "laser"}`) and
the pinned mission id (`pin`, read from the user block's `picks.pin.mission` by `rules.pinned`);
`board.build` and `board.pick` hand both the same values, so a hand pick is made and kept in one
context. Neither enters the state. Limits count in event time (`session.last_t`, a contract's
`worked_t`, `bought.t`), never the clock.

- **The leading contract** (`rules.leading(state, pin)`, `Facts.contract`, rule `contract`'s subject): the
  pinned contract while the pin stands (its status is active); else, when an active contract has a
  `worked_t` later than the newest accept among the active ones (a contract's accept is `accepted`,
  else its first-seen `t`, else 0), the one worked last; else the most recently touched. So a marker
  line on another contract no longer takes the lead; a new accept does, until a contract is worked again.
- **`contracts`** (directly above `contract`): view `contracts`, the contract tracker. Fits only while
  `rules.TRACKER_ON` is true, which it is as committed: stage TR2 turned it on, and put `contracts` in
  `plan.VIEWS`, in the commit that draws the page (until then the flag was False and a hand pick of
  `contracts` was refused). Then: two or more
  active contracts whose views differ (`view`, or `mission` when null), no pin standing (a waiting
  pin does not count), and no active contract worked since the newest accept. Context key
  `contracts:<16 hex digits>` (the SHA-1 of the active contracts' mission ids, else titles, sorted
  and joined by a line feed), so a hand pick over it stays until the set of held contracts changes;
  `why`: "2 contracts of different kinds are held, none pinned or worked since the last accept". A
  haul whose objectives the log does not print is never seen worked: beside a contract of another
  view the rule keeps fitting until a pin or the other contract's objective (U20).
- **`operator`** (directly below `ship`): view `mining` or `salvage`. Fits when the user is seated (as
  for `ship`) in their own ship whose table job is null, the stream's model is an object with an
  object `ship` part (stale or not: a stale model keeps its seat, as above), and the rig's model's
  `operator` is `MINE` or `SALV`; never on `?`, another word, or either model missing. Context key
  `ship:<vehicle id, else the ship's name>:<MINE or SALV>`; `why`: "The mode knob says Mining, in the
  Gatac Hyun". It fits with a plan run current, as `ship` does.
- **`bought`** (between `refinery_here` and `else`): view `cargo`. Fits in the game world with no plan
  run current, no active contract, `state.bought` set, and the session's last event at most
  `rules.BOUGHT_HOLD_S` (7,200 s) after `bought.t` (a buy two hours old to the second fits, one
  second older does not). Context key Now's, `now:<place>`, so a hand pick outlives it; `why`:
  "Bought <commodity> at 4:12 PM" ("a commodity" when the table has no name; the time as
  `sold_here`'s).
- **`trade_pin`** (directly below `bought`; plan T943 R-N6, stage TD3): view `cargo`. Fits while the
  trade desk is on (`hints["trade"]` an object with `enabled` true, which `board.build` passes to
  `rules.choose`) and its `pin` has a step still open: `rules.trade_pin`, over `rules.pin_steps` (two
  steps a leg over the pin's first two legs, `done` keys `buy` and `sell`, then `buy2` and `sell2`; a
  step is done only by a time that reads as one). A finished pin, a pin that is no object or has no
  leg, and the desk off choose nothing. Context key Now's, `now:<place>`, so a hand pick outlives it,
  as over every rule; `why`: "A pinned trade run". It stands below `ship` and `bought`: in a cargo
  ship, or after a buy, those choose Cargo first.
- **`kiosk`** (directly below `trade_pin`, above `else`; plan T998 M-R2, stage MG4): view `trade`. Fits in the
  game world, on foot (`Facts.on_foot`), with the trade desk on (`Facts.trade_on`: the hint an object with
  `enabled` true, read as `trade_pin` reads it), no plan run current and no active contract (as `bought`), and the
  session's last event 0 to `rules.KIOSK_VIEW_S` (900 s, the user's 15 minutes) after `state.kiosk_t`, the newest
  commodity-kiosk line of any kind (below, "Additions to the state"): event time, never the clock; a line exactly
  900 s old still fits, 901 s does not. `why`: "Used a commodity kiosk at 4:12 PM" (`_why_time`). Context key
  Now's, `now:<place>`, so a hand pick made before it or under it outlives it, and `pick()` needs no trade hint.
  Every rule above it wins (`sold_here`, `refinery_here`, `bought`, `trade_pin` included); a replay has no trade
  hint, so no replay chooses `trade` by a rule.

### `strip`

```json
{"state": "In game", "tone": "live",
 "session": {"label": "Session", "since_ms": 1795734680067, "text": null},
 "where": {"icon": "pin", "text": "CRU-L1 Ambitious Dream Station"},
 "ship": {"icon": "ship", "text": "Drake Golem"}}
```

| Key | Notes |
| --- | --- |
| `state` | `"In game"`, `"Quantum travel"`, `"Main menu"`, `"Game starting"`, `"Preflight failed"`, `"Downed"`, `"Dead"`, `"No game running"`. |
| `tone` | `live`, `quantum`, `bad`, `off`: the mockup's `state--live`, `state--quantum`, `state--bad`, `state--off`. |
| `session` | `label` "Session" with `since_ms` (count up from it, `h:mm`), or `label` "Last played" with `text` such as `"Thu, Nov 26"`. With no session at all: `text` "none yet". |
| `where` | `icon` `pin` or `jump`; `text`: the place, `"To ARC-L4"` while travelling, `"Main menu"`, `"Left New Babbage"`, `"Near microTech"`, or null when the log has said nothing yet or nothing it said still holds. "Near ..." is the planet or moon the log last placed the user near; since T555 it is forgotten at a respawn when read before the death, and when a place in another star system is reached, so after a respawn in a ship's med bed, which logs no place, the text is null (the page draws "–"). |
| `ship` | `icon` `ship` or `walk`; `text`: the ship's display name, `"On foot"` out of the seat in the game world, or `"No ship"`; with the stream on, also `"Ship"` (a seat in a vehicle neither the reference table nor the log names; "`readouts`" below). |

**The page does not draw `where.icon` or `ship.icon`** (T142, 2026-12-01). The mockup draws a pin or a
ship in front of the two values; the page names its cells with labels ("Location", "Ship") instead, and the
words already say what an icon would ("To ARC-L4" while travelling, "On foot"). Two icons would take about
56 px from a strip that has none to spare at its one-row edge (1554 px, where a long place name already
ends in an ellipsis: since T142's strip fix no strip text paints past its box there, and review T147 found
no fault at 1553 to 1555 px). The fields stay in the message.

### `readouts`

*Added 2026-11-28 with stage 6b-A (`scdash/readouts.py`, `views.readouts`).* The game's
telemetry stream, when it is on, worded for the page. `board.build(..., readouts=model)` takes
the model `readouts.Readouts.sample()` gives once a second: the service samples it once a turn of
its loop and passes it (stage 6b-B), and `board.pick` gets the same model (the one the last turn
left). The model sits beside the state and never in it: no reading is in `state`, `state.json`,
`status`, the service's log or a session summary, and a message that differs only in a reading
does not make the service save `state.json`.

```json
{"stale": false, "verified": false, "balance": "4,321,987",
 "ship": {"fuel": {"text": "99%", "fill": 0.9964, "tone": null},
          "qt_fuel": null,
          "speed": {"text": "187", "unit": "m/s"},
          "gear": {"text": "Up", "tone": null},
          "vtol": null,
          "flight": {"text": "Coupled", "tone": null},
          "lights": {"text": "On", "tone": null},
          "lamp": {"text": "Off", "tone": null},
          "mode": {"text": "SCM", "master": "SCM", "operator": null},
          "power": [{"label": "Main", "on": true}, {"label": "Wpn", "on": true},
                    {"label": "Thr", "on": true}, {"label": "Shd", "on": false}],
          "decoys": "48", "noise": "5"}}
```

| Value | Wording | When it is not known |
| --- | --- | --- |
| `stale` | True while the stream is connected but silent: the last readings, kept for at most 10 s (`readouts.HOLD_S`), then the block goes. Draw them dimmed. The seat they came with holds as long ("The seat" below); Combat's countermeasure figures do not (they need a fresh model). | - |
| `verified` | *Since stage M3 (2026-12-02).* True when every reading behind what the band draws for this block is one the user has compared with the cockpit (`telemetry_readings.VERIFIED`), and, while `mode.operator` is drawn, the user has checked the rig's operator rule in a ship (`operatormode.CHECKED`, true since 2026-12-03). The readings counted (`readouts.shown`): H2, gear, coupled, Lights, LAMP, the five power flags of the four lamps, decoys and noise always while `ship` is an object; the balance while `balance` is not null; QT fuel only while `qt_fuel` is not null; the speed while `jump` is false, and otherwise (in a quantum jump, or while the jump rule cannot tell) the six readings of `readouts.JUMP_RULE` instead (the speed's dash comes from them); VTOL only while `vtol` is not null; while `mode.master` is not null, 5.0's `master_mode` alone for a snapshot that carries it, and otherwise what the master rule reads (`warn_qdrv`, the shield generators and emitters, the engines, the power plant) while the rule is not yet checked in a ship (`readouts.MASTER_RULE_CHECKED`), and nothing since it is (2026-12-03: the rule's word counts as checked, and its readings count only as the Pwr lamps that draw them). Never: the seat, the vehicle and the class readings (`readouts.NEVER_SHOWN`). With `ship` null no reading is counted and it is true. Checked so far: the decoys and noise (the user, 2026-12-01, in the Liberator), and since 2026-12-02 (stage 5, the Golem OX) H2, speed, coupled, gear, VTOL, Lights, LAMP, the Wpn, Thr and Shd lamps and the balance. Since 2026-12-03 (the user's flight in the Golem, the rig's reader on: "when i switched modes the dashboard updated", with the mode knob and the NAV key) the operator rule and the master rule's word are checked in a ship. Not checked: QT fuel, the Main lamp, the jump rule's readings (`readouts.JUMP_RULE`), the quantum drive's light and 5.0's `master_mode` as readings, and the missile toggle's GUN / MSL flip (under the operator rule's check, but not settled: during many combinations of knob and stick-toggle presses, at some point the MODE cell did not reflect the game, by the user's report later that morning, the case not pinned down, task T216); so in a ship today it is false while the band draws Main (always), for Main, not for the MODE cell. The page does not draw it (since T221, 2026-12-03, `DECISIONS.md` VW-10: until then it drew the key's "Not yet checked in a ship" and a ring); it is kept for the docs, the tests and the session recorder. A stale block keeps its last fresh model, so it counts the same readings. | - |
| `balance` | The aUEC balance, thousands separated, no unit (the page's label is "aUEC"). Sent on foot too. | null: the cell is not drawn. |
| `fuel.text` | Hydrogen, whole percent rounded down, never "0%" for a value above 0 (then "1%"). `tone` "warn" under 20% (`views.FUEL_WARN`), "bad" under 10% (`views.FUEL_BAD`). `fill` is the fraction, 0 to 1, for the meter. | `text` null, `fill` 0: an empty meter and a dash. "0%" is an empty tank, which the model gives only while the engines' power is on (T1054); with it off, or not known, a 0 is "not known": 5.0 reads hydrogen at 0 in every frame with the engines off [seen 2026-12-19]. |
| `qt_fuel` | *Added 2026-12-01 (T135).* Quantum fuel, in the same form as `fuel` (text, fill, tone, the same thresholds), sent only with a value: "0%" is an empty tank, which the model gives only while the engines' power is on (T1054; with it off 0 is "not known", for `fuel` too). The page draws it as a row under H2 in the H2 cell. | null: no QT row at all. 4.10 never sent the field; 5.0 sends it while the engines are on, and the band drew the row in both sessions on 5.0, Dec 18 and 19 [seen, the recordings]. |
| `speed.text` | Whole m/s, thousands separated; `unit` is always "m/s". | null in a quantum jump (the stream's speed is frozen then), when the jump rule cannot tell (`jump` null), or when missing: a dash. Since T761 (2026-12-13) a spell of the jump rule is a jump only with the drive's mark at its first snapshot (`readouts.JUMP_MARK`, `JumpMark`): ESP read true at most 2.5 s before with G-safe not on, no ESP read yet in the stay with G-safe off, or the vehicle of the last marked spell with ESP not read true since; without it the speed shows (Arena Commander's NAV, where ESP reads false for a whole flight). |
| `gear.text` | "Up", "Down", "Moving" (`tone` "warn" while moving). | `gear` null: a dash. |
| `vtol` | `{"text": "In" / "Out" / "Moving", "tone": ...}` as gear. Shown only for a vehicle whose VTOL the stream has shown moving (`readouts.SHOW_VTOL`), which since 2026-12-08 is a change of its VTOL word within one stay (`DECISIONS.md` TM-19; before, any word other than deployed): since 2026-12-04 remembered by the vehicle's class for the service's run, so a seat change keeps it (`DECISIONS.md` TM-17; a vehicle with no class, only since its part appeared). | null: no VTOL row under Gear (since M3's rework; before it, no cell at all). |
| `flight.text` | "Coupled"; "Decoupled" with `tone` "warn". | `flight` null: a dash. |
| `lights.text`, `lamp.text` | *Added 2026-12-01 (T135).* "On" or "Off", `tone` always null: the ship's lights (`vehicle.state.lights_enabled`, the MTQ toggle B) and LAMP (`flight_light_amplification`, the MTQ keypad A4; first a reading of the field's name, both compared with the cockpit by the user on 2026-12-02 in the Golem OX). The stream sends no false, so a flag not sent reads "Off". | null (the field not in this build, or not a flag): a dash. |
| `mode` | *Added 2026-12-02 (stage M1; the operator part and the composite words since stage M3).* Always an object, every string one of `views`' own tables (`MASTER_WORDS`, `OPERATOR_WORDS`, `LASER_WORDS`, `MODE_WORDS`), never the stream's or the rig model's text. `text` is what the MODE cell shows: "SCM/GUN", "SCM/MSL", "SCM/SCN", "NAV/GUN", "NAV/MSL", "NAV/SCN" with both parts (a slash, no spaces, as the user wrote them); "MINING" in Mining, or, only while `operatormode.LASER_TRACKING` is true (false until the user reports the laser's start state from a Golem session, Q7), "FRACTURE" or "EXTRACT"; "SALVAGE" in Salvage (Mining and Salvage stand alone, the master left out, as in the user's examples); the master alone, "SCM" or "NAV", before an operator press in this seat (or with the rig not read: `rig_input` off, as it was in the live config until 2026-12-02, about 9:20 PM); the operator alone, "GUN", "MSL" or "SCN", with no master word. Since T218 (fix round T252): "NAV/QTM" (NAV's quantum mode, the user's word; shown only once the rule's open points `LIST` and `KEEP_ON_SWITCH` are settled, until then "NAV/?"); "SCM/?" and "NAV/?" when a press or a master switch followed whose result the game's files do not settle; "?" alone when that happens with no master word. Both unknown forms stay (the user, 2026-12-04): the master alone is nothing pressed since the seat entry, "SCM/?" is known, then not settled. `master` and `operator` are the two parts as `text` draws them, each null when it is not drawn (`operator` may also be "QTM", or "?" where the files do not settle the game's answer): in Mining and Salvage `master` is null. The operator part comes from the rig's own presses (`operatormode`, stage M2: the MTQ knob's detents and the missile toggle, shown only after a press this seat has seen, dropped at every seat change and, since stage H2, at a press made while another window is in front; checked in a ship with the knob on 2026-12-03; the missile toggle not settled, since at some point in many knob and toggle presses the cell did not reflect the game [user], the case not pinned down, task T216). The master part: `master` is "SCM" or "NAV". The stream has no master mode on 4.10, so it is inferred (`readouts._master`): the quantum drive's warning light (`warn_qdrv`) lit with both shield power flags off and the engines or the power plant on is "NAV"; the light OFF with the shield generators, the shield emitters or the engines powered is "SCM". [inferred from one ship's recording: the Golem, 2026-11-27, with CSR's note on NAV mode; in the Golem on 2026-12-03, switching with the NAV key, "the dashboard updated" (the user's report); not checked in other ships, a quantum jump or a ground vehicle.] Two cases no recording has read wrong, accepted (review T169, finding 6): a quantum drive fault in SCM with the shields off (knocked out, or switched off on the AB6 wing) reads "NAV", and NAV with the quantum drive's light dark (no drive, or a dead one) and the engines on reads "SCM". Since stage B2 (2026-12-18, `DECISIONS.md` TM-29) 5.0's own field (`master_mode`) decides whenever it gives NAVIGATION ("NAV"), SCM ("SCM") or STEALTH ("STEALTH"); absent, UNSPECIFIED or a word the table lacks, the rule decides, as on every snapshot of 4.10. The operator part is the game's own word too when the stream sends one: beside the words above, "TURRET", "REFUEL" and "INACTIVE", joined to the master as Guns is ("STEALTH/TURRET" is the longest) [verify on 5.0]. The page draws `text` as the band's first cell, MODE (below). | `text` null with neither part: the band's dimmed dash. `operator` null: no operator press seen in this seat (or the rig not read), or (stage H2) after a press made while another window was in front, with no foreground window, or before the game's process ids were known, until a knob detent made with the game in front (the missile toggle from null stays null). `master` null in Mining and Salvage (not drawn), and when the master is not known: the light not sent or in no known state; the power plant alone on (a ship not flight ready, every light OFF), or nothing powered with the light OFF; the light lit with nothing powered (a fault light, or no power message), or with a shield flag on (a quantum drive warning in SCM; also for about 0.2 s as SCM turns to NAV, the light coming on before the shield power goes off [seen in the recording]); in a vehicle whose class the ships table calls a ground vehicle (`views.GROUND_KIND`: the Ursa Medivac among them), which has no master mode (a class the table does not know keeps the rule). |
| `power` | Always these four, in this order: the master power rocker and the AB6 right wing's three toggles. "Shd" needs both the shield generators and the emitters; it is off in NAV mode, which is normal, never a fault. | A flag that is missing reads off. |
| `decoys`, `noise` | The countermeasures left, thousands separated. | null: a dash. |

**5.0's fields in the band** (stage BM of plan T1009, 2026-12-18; `views._ship_readouts`, `_fight`, `_law_marks`).
The `ship` part of a model from the stream has two more keys, `fight` and `law`, and `mode` one, `spooling`; from a
model without stage B's keys (below) none of the three exists (absent, not null: the block is the one above,
byte for byte, `tests/test_views_fields.py`, `OwnIsTodays`). Drawn since stage B4 (`fightDraw`, `bandLaw`, `bandSpool`). An example (invented):

```json
"fight": {"shields": {"text": "82%", "fill": 0.82, "tone": null,
                      "faces": [{"k": "F", "fill": 1.0, "tone": null}, {"k": "B", "fill": 0.4, "tone": "warn"},
                                {"k": "L", "fill": 0.9, "tone": null}, {"k": "R", "fill": 0.9, "tone": null}],
                      "low": {"text": "B 40%", "tone": "warn"}},
          "hull": {"text": "97%", "fill": 0.97, "tone": null}},
"law": {"armistice": true, "crime": {"text": "CS 2", "tone": "warn"}}
```

- `fight.shields` is null when the ship sends no shields message (no row). `text` is CIG's own formatted percent,
  else the level's whole percent (half up, "0%" only for 0), else null (the page's `?`); `fill` the level, 0 when it
  is not known; `tone` "bad" at 0 while the shields' power is on (the model's `ship.power.shields`) and the master
  mode is not NAV, else null, never toned by a face: in NAV, and with their power off, the game takes them to 0
  itself (T1048). `faces`: null with one face or none, F
  and B with two, F, B, L and R with four, each "warn" under 50% (`views.FACE_WARN`) and "bad" under 25%
  (`views.FACE_BAD`). `low`: the weakest face, the first of the lowest in that order, in its tone; null with no
  `faces` and when the faces are equal (all full, all down).
- `fight.hull`: `text` null and `fill` 0 when it is not sent (`?`); toned at the same two limits.
- `law`: null when nothing is lit. `armistice` is true only for the stream's true; `crime` null for 0 and not sent,
  "warn" for 1 and 2, "bad" for 3 to 5. No text of the game is here: whose law it is is Now's `where.law.name` alone.
- `doors` and `ifcs` (plan T1049 5.3, stage EV) are there only from a model with stage EM's keys. `doors`:
  `{"text": "OPEN", "tone": "warn"}`, or null with no doors message and while closed; `text` is `OPEN` while
  a door is open, null (the page's `?`) when the state is not known (the lock state is never read here: DECISIONS TM-32); `tone` is `warn` only while the
  ship is not landed. `ifcs`: `[{"k": "g_safe", "label": "G-SAFE", "state": "on"}, {"k": "limit", "label": "LIMIT", "state": "off"}]`, the
  lamps of `views.IFCS_BAND`: each is the pilot's switch (the assist's `can`), `on` or `off` (T1083); a lamp whose switch
  the stream does not send is left out; null with none.
- The shield faces (`fight.shields.faces`, and `low`) are toned only while the shields' power is on and outside NAV, as
  the level's red is (T1054).
- `mode.spooling`: true while the game says the drawn master mode is still spooling; false with no master part drawn
  (Mining, Salvage, a ground vehicle).

- **What hides it.** The whole block is null with no model: the stream off (the game was not
  started with it, or `telemetry.enabled` is false in `config.json`, or a `telemetry` value there
  that cannot be used, or a `config.json` that could not be read when the service started), a
  replay (readings are not history), the game process not running, not announced in this
  session's log (an announcement in the log from before the game process appeared does not
  count), no program file beside the log (`Bin64\<game_process>`, which
  the gate looks for before it opens, so a test's log never starts the bridge), no bridge that may run,
  not connected, or silent for more than 10 s. `ship` is null unless the
  stream says the user is in a vehicle's seat: on foot, in the first second after the vehicle
  part appears (its first message is partial), and while seated with no vehicle part yet (the
  climb in).
- **Only its own words.** Every string in the block is one of the table's words or digits the
  code formatted, or CIG's formatted shield percent (`fight.shields.text`, at most 16 printable ASCII characters).
  No name or text the game typed reaches it; the vehicle's class is used only as a key
  into the reference table.
- **Seat entries** (stage M1, for stage M2). The model the service samples, not this block,
  carries `seat_entries`: how many of the stream's `ACTOR_ENTER_SEAT` events the reader has taken
  since the service started (`readouts.Readouts.sample`), so a seat entry shows as the number
  moving. A count only: no event is kept, and the number is in no message, file or log.
- **The vehicle's type and EVA** (T787, plan T781 §4.6, stage K3, for stage K4). The model the
  service samples, not this block, carries `eva` (true while the stream's `locomotion` is EVA, false for
  ON_FOOT and SEATED, null with no such reading; `seat` stays "foot" for both ON_FOOT and EVA) and
  `ship.type` (the stream's `vehicle_type`: "SPACESHIP", "GROUND", "GRAVLEV" or "BOAT"; null for
  UNSPECIFIED, a missing reading or any other value). Neither is in this block or changes the band:
  `vehicle_type` is in `readouts.NEVER_SHOWN`. Only SPACESHIP has been read on this PC [seen 2026-12-14:
  456 changes in 65 recordings]; the other three are the schema's words [game], unverified.
- **The seat.** A model changes the view rules in two cases only: in a seat (`pilot` or
  another seat) of the vehicle that is the log's own ship (by class, or by its name fitting the
  class), which puts the user back in it after the log recorded leaving the seat; and on foot,
  while the log only knows the ship was boarded. A seat in any other vehicle, a model with no
  usable class, or none: the log decides as before. A stale model keeps its seat until the
  block goes (`readouts.HOLD_S`, 10 s), so a pause in the stream turns neither the view nor the
  strip, and drops no view picked by hand (stage 6b-A2; until then a stale model gave the log's
  answer at once). A model counts only in the game world: while the game runs and the log says
  `session.game` is "in_game"; at the main menu, while the game starts, after it ended, or with
  no game process, its seat is not taken and the log decides. The rules never take a ship the log has not seen. `strip.ship` follows the
  model's seat whenever the model counts, in any vehicle: in a seat it is the reference table's
  name for the stream's class, else the log's ship name when its record is that vehicle, else
  "Ship"; on foot, "On foot". The stream's class is never worded. Taking a seat makes no line in
  the event feed.

### The model's stage B keys (5.0's fields)

*Added 2026-12-18 with stage B1 of plan T1009 (`readouts._stage_b`, `telemetry_readings.TABLE`).* The
model `readouts.Readouts.sample()` gives has these keys beside `seat`,
`eva`, `balance`, `stale`, `seat_entries` and `ship`; from `readouts.clean()` called without its argument
`sdk` it has none of them. **The views read them since stage BM** (2026-12-18): the band's
`fight`, `law` and `mode.spooling` ("`readouts`"), Travel's `qt`, `tracked` on Now, Combat and Cargo, and Now's
`where`, each described in its view's section; every one hangs on `views._fx` (the model has the key `game`), so without
them no payload changes. `game` and `debug` reach no view. The page draws the new keys since stages B3 to B7 (2026-12-18).
Stage B2 (the same day, `DECISIONS.md` TM-29) adds four keys to the `ship` part: `master_from` and
`jump_from`, "stream" when the game's own word decided `master` or `jump`, else "rule"; `master_spooling`, True
while the stream's `master_mode_spooled` is False beside its own word; and `operator`, `{"word", "from"}`: the
game's operator mode in the dashboard's words (`operatormode.STREAM_WORDS`), or `{None, "rule"}`. Of these the
operator word is read by `Service._rig_turn`, which hands it to the tracker, so it reaches the MODE cell through the
views' `rig`, as the rule's word does (and, as that, only while the rig's inputs are on); `master_spooling` by the
band's `mode.spooling` (stage BM).
An example (invented):

```python
"qt": {"state": "traveling", "spool": 1.0, "calibration": 1.0, "eta_s": 312.0, "distance_m": 4.12e10,
       "eta_text": "5:12", "distance_text": "41.20 Gm"},
"shields": {"level": 0.82, "faces": [1.0, 0.4, 0.9, 0.9], "text": "82%"},
"hull": 0.97, "crime": 2, "armistice": True,
"game": {"state": "in_game", "menu": False},
"debug": {"fps": 58.0, "frame_ms": 17.2, "main_ms": 11.5, "render_ms": 8.2, "gpu_ms": 9.1,
          "vram_used_mb": 8397, "vram_budget_mb": 10240, "ping_ms": 64.0, "loss_pct": 0.4, "server_fps": 28.0},
"contract": {"revision": 3, "done": 2, "total": 5, "ends_in_s": 872, "waiting": False},
"texts": {"place": "Invented Outpost", "system": "Stanton", "jurisdiction": "Invented Law",
          "destination": "Invented Station", "contract_title": "Invented Contract",
          "contract_giver": "Invented Giver", "contract_objective": "Deliver 3/5 boxes to Invented Place"}
```

| Key | Value | None (or absent) when |
| --- | --- | --- |
| `qt` | The quantum drive: `state` one of "off", "idle", "aligning", "traveling", "cooldown"; `spool` and `calibration` fractions (0 to 1, to 4 places); `eta_s` seconds 0 to 86,400 and `distance_m` meters 0 to 1e13, each to 0.1; `eta_text` and `distance_text` CIG's own formatted text (catalog ids `qt_eta`, `qt_dist`, from `SdkReader.fields()`, R-B6). | The whole block: the ship part is not drawn (`ship` null), or the drive's message is not sent (a ship with no quantum drive). `eta_s`, `distance_m`: not sent (only while traveling, by CIG's comment) or out of range. A text: not a string of 1 to 16 printable ASCII characters. |
| `shields` | `level` a fraction (0.0 is a real zero), `faces` a list of 1, 2 or 4 fractions in CIG's order Front, Back, Left, Right, `text` CIG's text (id `shields`). | The whole block: the ship part not drawn, or no shields message ("if the vehicle has shields"). `faces`: another count (none, 3, more), or a face that is not a fraction. |
| `hull` | A fraction, 1.0 undamaged. | The ship part not drawn; not sent ("Not set when the game has no health source"); out of range. |
| `crime` | The CrimeStat, a whole number 0 to 5 (0 when none). | No actor state; out of 0 to 5. |
| `armistice` | True inside an armistice zone. | No `location` message. |
| `game` | `state` one of "front_end", "loading", "in_game"; `menu` True while the pause menu is open. | Neither reading (the game message's fields absent: a 4.10 layout). |
| `debug` | The game's Debug Info statistics: `fps`, `frame_ms`, `main_ms`, `render_ms`, `gpu_ms`, `ping_ms`, `loss_pct` (0 to 100), `server_fps` floats to 0.1; `vram_used_mb`, `vram_budget_mb` whole MiB. | The whole block: the game's *Game Telemetry Debug Info* option is off (no debug message). A value: not sent (`gpu_ms`, the `vram`, `network` and `server` parts each have their own "Not set" rule) or out of range. |
| `contract` | The tracked contract (`SdkReader.contract()`): `revision`, `done` and `total` (the visible objectives completed, and active or completed; 0 to 999), `ends_in_s` the whole seconds from the frame's `header.game_time_unix_ms` to its `ends_at_unix_ms` (both the server's clock, never the PC's; 0 once past), `waiting` False. Since stage BM also while one is tracked whose details have not arrived (no latched contract, and the frame's own `actor.state.tracked_contract.revision` is a whole number above 0): that `revision`, `done`, `total` and `ends_in_s` None, `waiting` True. | The whole block: nothing tracked. `ends_in_s`: no time limit, no game time in the frame, or past a year. |
| `texts` | The seven texts the game sent, each through `words.clean_text`, its ends stripped and cut (since stage BM a longer text is its first characters and "…", together at most its cut, so the page cuts none): `place` (the last of `actor.state.location.hierarchy`, 48), `system` (its first, 48), `jurisdiction` (48), `destination` (the quantum target, 48, only with `qt`), `contract_title` (60), `contract_giver` (40), `contract_objective` (120). Shown on the page only, with `textContent` (plan T1009 R-B3). | The key is absent when `telemetry.texts` is false (config.json; default true, the user's answer to plan Q1). A value is None when not sent or empty once cleaned; `place` is None with fewer than two levels of hierarchy. |

**What never holds a text** (R-B1 to R-B3, `tests/test_readouts_fields.py` and, for stage EM's three, `tests/test_readouts_all.py`): the trade desk's request (its place and
system stay the log's), `status`, `service.log`, the session records and the recordings (the recorder keeps only its
own named readings and the numbers and flags of `other`). The four private paths (`player_name`, `contract_id`,
`shard_id`, `shard_name`) never reach the model.

**Where a text may be in the payload** (PG-2, `tests/test_views_fields.py`, `TextsOnlyWhereNamed`): Travel's `qt.dest`;
`tracked.giver`, `.title` and `.objective` on Now, Combat and Cargo; Now's `where.name`, `.system` and `.law.name`.
Nowhere else: not in the strip, `readouts`, an alert or a key `service.page_projection` reads, so a recording's
`page` line has the keys it had (`ProjectionUnchanged`).

#### Stage EM's keys (every other field of 5.0's stream)

*Added 2026-12-19 with stage EM of plan T1049 (`readouts._stage_e`, `telemetry_readings.TABLE`).* As stage B's: in
`Readouts.sample()`'s model, never in `clean()`'s without `sdk`. Read by the band (`doors` and `ifcs`, above), the alerts
(`warnings`; "Alert" below), and the models of "The status pages" and of `free` beside them. None has been compared with
the cockpit. A number out of its range, not finite or of the wrong type (a bool is no number) is None, and so is a word
outside its set or a value not sent. A range marked `#` is of a float rounded to one decimal.

| Key | Value |
| --- | --- |
| `flight` | None while the ship part is not drawn or with no flight message. `landed`; `altitude_m`, `radar_altitude_m` (# -100,000 to 10,000,000; None with no body near); `vertical_speed` (# m/s, 100,000 either way); `heading` (# 0 to 360); `g` and `g_peak`, the highest G endured, not a limit (# 1,000 either way); `density` (kg/m³, 0 to 1,000, 3 decimals); `boost` `{"engaged", "output", "reserves", "critical"}` (flags, and fractions 0 to 1 to 4 decimals); `transformation` `"in"`, `"out"`, `"moving"` |
| `assists` | None as `flight`. `coupled`, `esp`, `gravity_compensation`, `g_safe`, `cruise`, `speed_limiter`, `proximity_assist`, `proximity_assist_landing`, `stability`, `ifcs_core`, `wind_compensation`, `command_behaviour`, each `{"can": the stream's enabled (for `g_safe` and `speed_limiter` the pilot's switch, T1083), "on": active now}`; and the flags `spacebrake_boost`, `g_safe_off_by_boost`, `hud_scm`, `hud_nav`, `hud_labels`, `course_prediction` |
| `systems` | None while the ship part is not drawn. `power`: nine flags (`powerplants`, `engines`, `weapons`, `coolers`, `life_support`, `gravity_generators`, `sensors`, `shield_generators`, `shield_emitters`). `lamps`: `pwr`, `wpn`, `thr`, `shld`, `cool`, `qdrv`, `radr`, `prox`, `hit`, `misl`, each `nominal`, `off`, `minor_flashing`, `minor`, `major_flashing` or `major`. `doors`: `{"open": "open" or "closed", "lock": "locked" or "unlocked"}`. Each of the three is None when its message is absent |
| `weapons` | None while the ship part is not drawn or with no `weapons` left in the snapshot's `other` (an unarmed ship's message, whose list is empty, leaves none). `preset` (the index plus 1, 1 to 64); `ready` and `total`, over every weapon; `list`, the first 16, `{"class", "powered", "ready", "in_preset"}`; `more`, how many past them; `settings`: the flags `fallback_convergence`, `magnified_ui`, `precision_lines`, `staggered_fire`, `lag_pips`, `single_pips`, `fading_pips`, `gimbals_locked`. `class` is the weapon's name with its entity id cut (one trailing `_<digits>`), in the shape of a class name, else None, also when it still holds six digits in a row |
| `vitals` | None with no player's part. `health`, `oxygen`, `hunger`, `thirst`: `{"now", "max"}` (# 0 to 100,000; the oxygen, a fraction, to 4 decimals); low is hungry and thirsty; `body_temp_c` (# -273.15 to 10,000); `heart_rate` (# 0 to 1,000); `intoxication` (0 sober to 3 overdosed) |
| `surroundings` | As `vitals`. `gravity_g`, `pressure_atm` (0 to 1,000) and `radiation` (0 to 1,000,000), to 3 decimals; `external_temp_c` (# -273.15 to 10,000); `breathable` |
| `me` | As `vitals`. `locomotion` `"foot"`, `"eva"`, `"seated"`; `role` `"pilot"`, `"gunner"`, `"crew"`, None when not seated; `turret`, a manned turret's message is there; `turret_lamp`, its light amplification, None outside one |
| `stream` | Always. `sequence` and `game_time_ms` (whole, 0 to 2^53); `events`, how many of each kind `sample()` has taken in this run (`spawn`, `dead`, `enter_seat`, `leave_seat`, `respawn`, `downed`) and `last_event`, the last one's word; `force_feedback`, the samples whose snapshot held a force feedback part (CIG fills none yet; a part whose every value is 0 is not seen). All 0 and None from `clean()` |
| `cig` | CIG's own text of each of the 38 catalog fields of `readouts.CIG_IDS` that has one, by its id: 1 to 24 characters, printable ASCII, `°`, `³` or `—` |
| `warnings` | From `sample()` alone (`readouts.Warnings`): the lit ones in `readouts.LIMITS`' order, `{"id", "level": "warn" or "bad"}`: `oxygen`, `health`, `body_temp`, `hunger`, `thirst`, `radiation`, `intoxication`, `fuel_h2`, `fuel_qt`, `missile`. Lit after 3 samples in a row past a limit, up a level at once, down or out after 5 in a row under it (`missile`: 1 and 3). `[]` while stale. `readouts.level(model, limit)` is the same table's word with no memory, for a page's tone. The page's alerts are made from it, the missile first ("Alert" below) |
| in `debug` | `net_in_bps`, `net_out_bps` (0 to 2^40), `server_min_ms`, `server_max_ms` (# 0 to 100,000), `server_hitches` (0 to 2^32), `universe_ms` (0 to 2^53) |
| in `game` | `mode`, the game mode's id, only as 1 to 32 letters, digits and `_` |
| in `texts` | `ship` (48, None when it holds six digits in a row, an entity's id), `maker` (48), both only with the ship part, and `preset` (32) |
| in `ship` | `lamp` is the turret's own while `me.turret` is True |

The whole sets of keys, every range's edges, the words and the privacy canaries: `tests/test_readouts_all.py`. The recorder
writes the new readings by name (`recorder.TEL_*`) but `frame_sequence`, `debug_universe_ms` and `game_mode`.

### How the page draws `readouts` (stage 6b-C)

*Added 2026-11-30.* `web/app.js` (`renderReadouts`) draws the block, guarded, on every message
whose block differs from the last one drawn:

- **Nothing of it outside the game world:** with `view.rule` "no_game" or "menu" (no game, the game
  starting, the main menu) the block is left-over data, and neither the balance nor the band is
  drawn (review T048). Under the "no connection" banner the band is hidden; with the rig reference
  open it stays.
- **The balance:** a cell of the strip labelled "aUEC", whenever `balance` is not null (on foot
  too). One row: between the place and the ship; two rows (portrait, or under 1554 px, or under
  1800 px while it is shown): in row two after the session; three rows (under 1000 px): before the
  ship.
- **The band:** only while `ship` is an object. Its cells, in order: MODE (since stage M3, 2026-12-02:
  `mode.text` as it is, upper case, never toned and never with the triangle; the dimmed dash when it
  is null or not a word), with Flight stacked under it in the same cell and columns (since M3's
  rework, the user's choice AB of the MODE cell's design, 2026-12-02; Flight was a cell of its
  own after VTOL until then: the triangle when its tone is "warn"), H2 (the meter from
  `fuel.fill`, `fuel.text`; since 2026-12-01 with QT stacked under it in the same cell and columns,
  the same form from `qt_fuel`, only when it is not null, its "0%" drawn as H2's is), Speed
  (`speed.text` and `speed.unit`), Gear, with VTOL stacked under it in the same cell and columns
  (since M3's rework; only when `vtol` is not null, and the Gear cell is then Gear alone), Lights and
  LAMP (since 2026-12-01, drawn as Flight is, never with the triangle), with DOORS stacked under Lights
  while `doors` is an object (its `text`, or a dimmed "?" for null, amber with the triangle at "warn"), Pwr
  (the four `power` lamps by their `label`, lit when `on` is true), with IFCS stacked under it while `ifcs`
  has a lamp (the first two entries with a label: lit at "on", unlit at "off", else the label with "?"), Decoy, Noise, and the key. A `tone` of "warn" is amber,
  "bad" red, on the value (and the meter's lit segments); in a cell of two rows each row takes its
  own tone, so Flight's amber never reaches MODE's word, nor Gear's VTOL's. Words are drawn upper
  case by the stylesheet. QT's row appearing or going moves no other cell; VTOL's widens the Gear
  cell when its word is the wider. Either leaves the band's height as it is (the two rows fit one
  line).
- **What the page takes as a value:** a figure is digits in groups of three with commas (at most
  18 digits), a fuel text is one to three digits and "%", a word is a text of 1 to 24 characters;
  `power` must be a list of four objects with such a `label`. Anything else is a dimmed dash, and
  a block or a `ship` that is not an object (an array included) is no block.
- **The key:** "No new readings" with the triangle while `stale` is true; else none, whatever
  `verified` says (since T221, 2026-12-03, `DECISIONS.md` VW-10: until then a fresh block not verified
  drew "Not yet checked in a ship" with a ring; the page no longer reads `verified`). It takes the room
  its line leaves and never a line of its own (since 2026-12-01, review T136): narrow, the icon alone
  (no lone letter); at a full line, nothing. While stale
  the band and the balance are dimmed and keep their values.

### Alert

```json
{"id": "refinery_done:1795738891157", "key": "a3f9c0d2e4b1a7c6d5e8f9012", "level": "ok", "kind": "Done",
 "title": "Work order complete", "text": "At MIC-L2 Long Forest Station", "do": null,
 "t": "2026-11-27T00:21:31.157Z", "t_ms": 1795738891157, "until_ms": 1795739491157}
```

| Key | Notes |
| --- | --- |
| `id` | Stable across rebuilds and rereads: use it as the element's key. The monitored-space alert's `comms:<t>` is the time of the newest "monitored space down" notice the state noted (`state.notable`, kind `monitored_down`), else the zone's `t`; its own `t` stays the zone's. So an armistice or jurisdiction change while monitored space stays down keeps the id (plan DX §5.3; until DX it was the zone's `t`, which every zone event rewrote). A stream warning's is `w:<warning>` (stage EA), with no occurrence in it. |
| `key` | Since plan DX (stage DX-S): the box's key, `"a"` and 24 hex digits (`dismiss.KEY_RE`), a digest of the alert's `id`, `level`, `kind` and `title` (and for the preflight alert the missing devices: the names of `preflight.missing`, then their labels), made before the scrub and the clip. Never of `text` or `do` (worded with the clock), so an alert keeps its key across local midnight and while its wait counts up. A stream warning's level is in it and its reading is not: dismissed at amber, it is a box again at red. `POST /api/dismiss` takes it. |
| `level` | `bad`, `warn` or `ok`. |
| `kind` | The small label above the title: "Preflight failed", "Downed", "Dead", "Attention", "Attacked", "Law", "Contract", "Ship lost", "Server", "Injury", "Done", "Received", "Paid", "Cargo" (stage FW4), and the stream's "Vitals", "Fuel" and "Missile" (stage EA). |
| `title` | The large line. |
| `text` | A second line, or null. |
| `do` | What to do, or null. |
| `t`, `t_ms` | When it happened (the event's own time); null for a stream warning, which sorts after the log's alerts of its level. |
| `until_ms` | When it expires, or null for one that lasts while its condition holds. |
| `since_ms` | On every alert; null except on the hangar alert, where it is when the user joined the queue. The text gives the estimate ("The estimate was 2 min 00 s."); the page counts the wait up from `since_ms`. |

What raises one (`scdash/alerts.py`). While the game runs and the condition holds: a missing
stick base or throttle (red; a different order is not an alert, see Preflight; since T207 any
device of `joysticks.expected`, and none with the check off), downed (red),
dead (red), the hangar queue past twice its estimate (amber), monitored space down (amber). For
a fixed time after the event, counted from the event's time so that a reread raises nothing old:
quantum destination obstructed (amber, 2 min), a crime against the user (red, 5 min), CrimeStat
up (amber, 10 min), a crime committed, a fine (amber, 5 and 3 min), a vehicle impounded (amber,
10 min), a contract failed or withdrawn (amber, 5 min), a severe or critical injury (amber,
5 min), a ship lost (amber, 5 min), a server crash (red) or an inactivity kick (amber, 5 min), a
work order complete (green, 10 min), a blueprint (green, 5 min), pay (green, 2 min).

Stage FW4 adds four, timed the same way, with no `do`, from the game's own
notices [game: `global.ini` of 4.10.3, none seen in a log]: "Cargo Transfer Complete" (green, kind
"Cargo", 2 min), "Cargo Transfer Interrupted: Loading Area Obstruction" (amber, "Cargo", 2 min),
"Cargo Repossessed" (amber, "Cargo", 10 min; the game's text goes on ": Failure to Collect") and
"Entering Hostile Territory" (amber, "Attention", 2 min). Their notable kinds are
`cargo_transfer_complete`, `cargo_obstruction`, `cargo_repossessed` and `hostile_territory`.
"Leaving Hostile Territory", "Assigned Loading Area Revoked" and the other cargo interruptions raise
nothing and stay feed lines.

Stage EA (plan T1049 5.4; `DECISIONS.md` PG-33) adds the stream's: one for each entry of the model's
`warnings` ("Stage EM's keys" above has the limits' ids and the delays), the missile first, then in
`readouts.LIMITS`' order, with no time, no `do`, no `until_ms` and nothing added to `next_change_ms`.
`alerts.STREAM_ALERTS` words them, with CIG's own formatted value from the model's `cig`:

| Warning | Amber; red | Kind, title | Text (example) |
| --- | --- | --- | --- |
| `oxygen` | at or under 50 % of its max; 25 % | Vitals, "Oxygen" | "Blood oxygen 22%" |
| `health` | 50 %; 25 %. None while the log says downed or dead | Vitals, "Health" | "Health 41.5" |
| `body_temp` | 35.5 or under, 38 or over; 35, 39 | Vitals, "Body temperature" | "34.8°, too cold" or ", too hot" |
| `hunger`, `thirst` | 25 %; 10 % | Vitals, "Hunger", "Thirst" | "Hunger 21.0: eat", "Thirst 22.4: drink" |
| `radiation` | 0.3 or over; 0.7 | Vitals, "Radiation" | "Radiation 0.412" |
| `intoxication` | level 2; level 3 | Vitals, "Intoxicated"; "Overdosed" | null |
| `fuel_h2` | 20 % or under; 10 % | Fuel, "Hydrogen fuel" | "Hydrogen 18%" |
| `fuel_qt` | 20 % or under; never red | Fuel, "Quantum fuel" | "Quantum fuel 15%" |
| `missile` | red alone, while the `misl` lamp is lit | Missile, "Missile" | "Incoming missile" |

A value that is missing leaves `text` null: the title alone, never a guess. None while the model is stale or
null, while the game does not run, or with the config's `alerts.stream` off.

### Timer

```json
{"id": "plan:t1", "source": "plan", "kind": "refinery", "label": "Agricium and Tungsten",
 "where": "MIC-L1 Shallow Frontier Station", "where_short": "MIC-L1", "state": "running",
 "text": "Ready 10:24 PM", "ready_at": "2026-11-27T06:24:00.000Z", "ready_ms": 1795760640000,
 "ready_text": "10:24 PM", "started_ms": 1795750800000, "cleared_at": null}
```

| Key | Notes |
| --- | --- |
| `id` | `plan:<id>` or `quick:<id>`. A quick timer is removed through the service by this id. |
| `source` | `plan` (from `plan.json`) or `quick` (added on the page). |
| `kind` | `refinery`, `other` or `quick`. |
| `label` | The timer's name. |
| `where`, `where_short` | The place in full and short, or the plan's own words when the name table does not know it; null for none. |
| `state` | `running` (count down to `ready_ms`), `ready` (its time has passed), `done` (a "work order completed" notice cleared it). |
| `text` | `"Ready 10:24 PM"`, `"Ready since 4:20 PM"`, `"Work order complete at 4:21 PM"`. |
| `ready_ms`, `ready_text`, `ready_at` | When it is due. |
| `started_ms` | When it started, for a meter's fill, or null (no meter then). |
| `cleared_at` | When the notice cleared it, or null. |

A notice clears a refinery timer only when its station matches and the timer's ready time is at
or before the notice plus five minutes; with two at one station it clears the earliest.
The station matches only when the two names are the same place after normalizing (spaces, case,
accents): "MIC-L1" does not match "MIC-L1 Shallow Frontier Station" unless the name table makes
them one place. A quick timer drops out of the list 30 minutes after it is due.

### `last`

Plan T539 §5.8 part 4: the closing state's few figures, worded by `views.last_known` from the service's
hint `hints["last"]` (`closing.glance`'s dict, below "`hints`"). The payload's top-level `last` and the
idle model's `last_known` are this object. The idle model's own `last` is another thing: the hello's
"Last session ..." line, kept as it was (the lead's ruling of Dec 9, when K2 found the name taken).

| Key | Notes |
| --- | --- |
| `when_ms` | The time the state stands for (UTC epoch ms): the recording's "game gone" mark, else its end, else the latest time of its parts. |
| `when_text` | `when_ms` worded as every time on the page is: "1:11 PM" today, "Dec 8, 8:03 PM" on another day. The page writes "As of" itself. |
| `cut_short` | True when the recording that holds the state has neither a "game gone" mark nor an end: the dashboard stopped without closing it. |
| `balance` | `{"text", "as_of"}` or null: the last balance worded as `readouts.balance` is ("250,000"), and its time. Null when there is none, or it is not a whole number from 0 to 10**15. |
| `ship` | `{"name", "as_of", "fuel", "qt_fuel"}` or null: the last ship sat in, by the reference table's name for its class, else "Ship" (the class itself is never shown), and its time. `fuel` and `qt_fuel` are `{"text", "fill", "tone", "as_of"}` as the band words hydrogen and quantum fuel, each null when that fuel was not sent during the ship's last stay (the fuel of an earlier ship is never shown under the last one). |

Null with no hint (the recorder's switch off, a replay, no `last.json` yet, an unreadable one, or after a
live balance was drawn in this run of the game), and when neither a balance nor a ship can be worded.
Nothing of it is in `state.json`, `status`, the service's log or the recording's `page` line (K2-R7).
An invented example:

```json
"last": {"when_ms": 1796850711300, "when_text": "1:11 PM", "cut_short": false,
         "balance": {"text": "250,000", "as_of": "1:11 PM"},
         "ship": {"name": "Drake Golem", "as_of": "1:11 PM",
                  "fuel": {"text": "97%", "fill": 0.974, "tone": null, "as_of": "1:06 PM"},
                  "qt_fuel": null}}
```

### `daylight`

Plans T1108 and T1144 (`scdash/daylight.py`; `reference/daylight.json` has each body's turn, its start angle and, but for Nyx I,
where its places are). A place counts when it has a position on its body's ground: a station, a belt or a Lagrange point over
Hurston is not on Hurston. Null unless the location (not left) or the quantum target under way is on such a body, or an
active contract has its site there; it is one body's, the first of those that holds; null too when anything in it fails (`problems` names `daylight`). All times are absolute, in ms: the page
counts down by itself, and `next_change_ms` never lies past the next change of any row or hall, or a change of `ask`.

| Key | Notes |
| --- | --- |
| `key`, `body`, `turn_min` | "nyx-i", the body's place id; "Nyx I"; 148.8: one day and night |
| `panel` | True on a body with guild halls, so Nyx I; else false: the page then draws the strip's word alone and no panel (missing: true). The guild job's panel has its own clock (`guild.daylight`) |
| `trust` | `{"state", "text", "err_min"}`: `checked` ("Sunrise seen Dec 23: right to about 3 min"), `worked_out` ("Worked out, right to about 8 min"), or `unchecked` ("Not checked on this build: may be up to 30 min off": no sighting on this build, or `checked_change` null, a body nobody has checked) |
| `rows` | At most 8, no place twice, in this order: `why` `heading` (the quantum target), `here`, `job` (the active contracts, the most recently touched first; "A job's site" below) |
| `halls` | The body's guild halls (25 on Nyx I, `[]` elsewhere): those with light first, the most of it left at the top, then the dark ones, the first to get light at the top. Light: any state but `dark`, until the change `dark`. On a body with places near a pole light for good comes first, then what never gets fully dark, and twilight for good ends the light ones (`daylight._order`; the page's lists the same) |
| `ask` | `{"place", "options", "noted"}` or null: the changes the page may ask about, from 15 min before to 15 min after each, or by the clock's `err_min` when that is more (30 on a body not checked); of more than two the two nearest to now, in the order of their times; only where the user is, and not with the region alone known; never in a replay. `noted`: `{"sunset": ms}`, the offered changes already told for this place (pressed or `sun saw`), for 20 min: a press in that time saves nothing new |

A hall is `{"place", "name", "sub", "state", "next", "next_ms", "then", "then_ms", "changes"}`; a row has `why`, `job`,
`contract` and `contracts` too: `contracts` holds the ids of all active contracts whose site the row is, whatever its `why`
(two jobs at one site share a row), and a job view finds its row by it. `state`: `day`, `dusk`, `dark` or `dawn`, null when the place's position is not known. The changes are
`sunrise` and `sunset` (the sun at the horizon), `light` and `dark` (12 degrees under it). `changes` is the next one of each,
`[["sunset", ms], ...]`, in order; one that does not happen at the place is left out. `next` and `then` are its first two. At
the very ms of a change the state is the new one. A place near a pole has two of the four changes (sunrise and sunset, or
light and dark). Between them `state` still goes from `dusk` to `dawn` at the middle, and the page says "Twilight" for both.
`sub` is the place's town, or its region, then the ground there: on Nyx I by the game's word for the place ("Liar's Ford ·
Desert"; Alpine, Arctic, Beach, Desert, Forest, Grass, Mountains, Swamp), elsewhere by `daylight.json`'s `lands` (Acid, Barren,
City, Desert, Forest, Grass, Rock, Savanna, Scrapyard, Snow, Tundra, Volcanic). `here` is the place itself, else
the town the user is in or toward ("Near ...", with or without a name on the star map), else the region; the planet alone
gives no row. A region's middle is up to 6 minutes of sun from its sites, so there nothing is asked and
`sun saw` asks where. `job` is the contract's title
and `contract` its id as the job views send it (`contract.id`: the mission id, else `title:` and the title); both null on the
other rows, also when the user is at the job's site or heading there.

**A job's site** (T1119). The log gives a map marker per objective with a place to go to, first when the job is taken:
`mission_marker` has the `zone` it stands in and its `pos` there. Kept (`State.marker_spot`) when that zone's number is one
the log named as a planet's at sign-in (`planet_seen`); near a town the same place comes again in the town's own frame, which
is passed over. The row is the newest marker's whose objective is not done; else the longest outpost name that stands whole
in the words of an open objective; else the newest marker's (a "Go to ..." is done on arrival, and the work goes on there);
else a name in the words of a done one. A marker within 300 m of a site or town is that place. **Any other is a spot of its
own: `place` is null**, `name` "Near Spinebreak Farm" (the closest site or town), `sub` how far that is and its region ("2.4 km,
Keern Region"), and the light is the spot's. Two jobs with spots within 300 m of each other share a row, as two at one site do.

**The clock.** `data/daylight.jsonl` (git-ignored, append only) has a line a sighting: `{"t": ms, "place", "saw", "by", "change"}`,
`saw` one of the four changes, `by` `claude` (`scdash.py sun saw`) or `page` (the POST), `change` the
build. A `lamp_on` line, from before Dec 24, 2026, when LAMP going on counted, is passed over. Any other line that is not one, or names a place not in the table, is passed over and counted (`status.daylight.skipped`). The
service looks at the file every 5 s. Only the running build's lines count, each for its own body alone, the newest six; each says how many minutes the sun
is late, a sunrise or sunset to 4 min, `light` and `dark` to 6, beside the model itself (0, to 5 min) on the build in
`checked_change`; one more than 37 min off, or more than 12 from the median of three or more, is dropped. The weighted
mean is the shift.

**The Daylight section's model** (`daylight.view`, as `views.MODELS["daylight"]`). The view is picked by hand (`plan.VIEWS`,
after `travel`); no rule shows it. "All halls" in the Daylight panel and in "Job site" picks it too. `{"view": "daylight", "start": {"body", "name", "why"}, "clocks": {key: {"shift_ms", "trust"}}, "rows"}`, or `{"view", "unavailable": true}`
with no table. `start`: the body of the jump under way (`heading`), else where the user is (`here`), else the first active
contract's site (`job`), else the last ground known (`last`), else Nyx I with `why` null. `clocks`: every body's, `trust` as above.
`rows`: as `rows` above (one function makes both), but on every body at once, each also with `body` (its key), `ground` ("Desert", the
second half of `sub`, or null) and `noon_ms`, its next noon. None of it moves `next_change_ms`: the page counts by itself.

`hints["daylight"]` is `{"ask": bool, "clocks": {body: daylight.judge()}, "told": [(place, change, ms)]}` or None; `status.daylight` is
`{"sightings", "skipped", "clocks"}`. The session recording gets a `svc` line "universe clock" once a recording and again when
it moved by more than 60 s: `off_ms`, the game's universe clock less `rate` (6) times the real one, for it runs that fast
[seen, Dec 23, 2026: 6.001 over 8 minutes].

### `guild`

Plan T1127 (`scdash/guildjobs.py`; the words, the ratings and each site's turrets are `reference/guild_jobs.json`'s, made
by `reference/build_reference.py` from the game's files and `guild_jobs.hand.json`): the strategy of the Mercenary Guild's
jobs on Nyx I. Null unless an active contract whose record name starts with `CB_MG_` has a site there, or the user is on
foot at a guild hall; null too with no table that can be used (the service's log says so once, at the start: "the guild
catalog could not be built"), and when anything in it fails (`problems` names `guild`). The private property's clock
never moves `next_change_ms`; the light at the jobs' sites does, as `daylight`'s.

| Key | Notes |
| --- | --- |
| `jobs` | At most 3 of those contracts: the leading one first (the pin, else the one worked last: `rules.leading`), the rest as they were last touched. `[]` at a hall with none held |
| `more` | How many are left out |
| `fire_s` | After how many seconds on private property the first shot came at the earliest, the clock running or not (stage P) |
| `clock` | `{"in_ms", "fire_s", "late_s"}` or null: since when the user is on private property (the time of the game's notice "Entering Private Property"), and between which seconds the first shot came. The page counts by itself |
| `daylight` | `{"key", "body", "turn_min", "trust"}` or null (T1149): the clock of the planet the jobs' sites are on (the first site's), wherever the user is, with the same keys and made by the same function as `board.daylight`'s (`daylight.face`), which may be another planet's at that moment. The page turns the sites' changes round by it alone and shows its `trust`; without it a site reads "Light ?". The buttons on what the user sees and "All halls" are `board.daylight`'s, drawn in the guild job's panel only while its `key` is this one. Null with no job held |
| `hall` | `{"name", "jobs", "leave", "tip"}` or null: on foot at a guild hall (never while on private property, for the log can go on naming the hall the user flew from), the jobs worth taking (`take` "yes") in the table's order, less those held, each `{"id", "name", "prize", "what", "words", "go", "harder", "ground", "why", "leave"}` (`words` as in a job; how the names on offer are gone in for, T1142: `go` and `harder` by air, `ground` on the ground, each a phrase, a list of names or null, `why` the reason of each; `leave` a phrase, only where this hall is not the place for the job, else null); the names of the jobs to leave; what to do with a bad site |

A job is `{"contract", "id", "name", "take", "prize", "why", "step", "words", "on_foot", "rule", "plan", "missing", "sites"}`. `contract` is the id as the job
views send it (`contract.id`); `id`, `name`, `take` ("yes", "ok" for standing, "leave"), `prize` and `why` (on a job to leave)
are the table's row for the contract's record name, never for its title: two jobs are titled "Crash the Party". With no row
`name` is the contract's title and the others are null. `step` is what its first site is for: `terminal`, `target`, `generators`
or `indoors`; `rule` one line, `plan` up to 5; where that first site is rated "red" `rule` is the step's
`red`, if it has one, `plan` the table's one line on dropping a job (`drop`) and the site's `note` null. A step is the job's one that takes the site's size; where two do, `terminal` until
an objective with "Computer" in it is done, then the next. With no row for the job or the site `step` and `rule` are null and
`plan` is `[]`. `words` (T1256): null, or `{"go", "harder", "ground"}`, what this job calls a green, a yellow and a red site in place of the page's own words (Generator
Strike: "Take it", "Take it, trees", "Give back"); `on_foot`: true where the job is gone in for on foot, so that the page draws no clock of the turrets for it.

`lead` (PG-41, Dec 26): null, or `{"level", "say", "why"}` for the largest words of the job's card: `level` "stop", `say` "Drop this job" with `missing` "firm", or for a target on foot (the log's phase at the computer) at a site with an
FOS-M8, whose `take` is then "leave"; "ship", `say` null, for a target in a ship, whose first site's `rate` is "yellow" whatever the table says.
`missing` (T1138): null, or `{"level", "say", "do"}` for a kill target, or since T1186 a job's generators, the server did not make, by the job's own lines in the log
(`scdash/killtargets.py`, fed by the state as `c["_kill"]`, never output): `level` "soft", a computer named the target `SOFT_S` (15 s) ago and its
kill step was not made; "firm", it named it `NEVER_S` (60 s) ago, so before the flight, or the user reached its site `FIRM_S` (10 s) ago, and there is none. For generators there is only "firm", `FIRM_S` after the
arrival with no step of one; `say` is then "The generator never spawned" where the site's row has one, else "The generators never spawned". `say` and `do` are the words. With "firm" `take` is
"leave", `why` and `rule` null, `plan` `[]` and the first site's `note` null, whatever the table says. Null again the moment the step comes, when the job ends,
and wherever the log does not settle it. The end of a wait moves `next_change_ms`, so the word comes with no new line; while the log is not
read to the end (`hints["caught_up"]`) or the game does not run, a wait is judged at the last line's time and moves nothing.

A site is `{"place", "name", "sub", "at", "rate", "turrets", "generators", "open", "note"}` and the light there, `state`, `next`,
`next_ms`, `then`, `then_ms` and `changes`, as a row of `daylight` has them and by the clock in this block's own `daylight` (null, `changes` `[]`, where the
position is not known, or on another planet than that clock's): `place`, `name` and `sub` as in
`daylight` (`place` null for a spot away from every site); `rate` "green", "yellow" or "red" for the site's own step (`build_reference.rate_site`; null with a table that has no such rating); `turrets`
`[["FOS-M3", 1], ["FOS-M1", 1]]`, the largest first, by the name the ship's target display shows, `[]` with none; `generators` how many
there are; `open` how many guard spots are in the open; `note` one line for the step (where the terminal is). `rate` to `note`
are null for a site the table does not have, which is not "none": the page says "?".

**A job's sites:** all its map markers', which the log gives when the job is taken, then those only its objectives' words name
(`daylight.Sites.told`); two in one place are one site, as the newest marker has it. A site is open until its own objective, "Go
to ..." or "<name> Located at ...", is done. Then `at` is true, the work is there, until another objective is done that is none of those and no "Return to": each
of those ends the work at one site, the one reached last before it. First the sites with `at`, the last one reached at the top, then
the open ones in the markers' order, but first the one of the objective in the view's large type (`views.current_objective`: by its
marker, else by its words); at most 4; the ones done are left out, but the last one stays while nothing else is left.

**The clock** is `State.trespass`, in memory only (`to_dict()` does not carry it): the time of "Entering Private Property", the last
one's when they alternate at the edge [seen: in 0.4 s]; None at "Leaving Private Property", a respawn, the menu, another server, the end of
the session, and a place off the planet. "Trespassing on <a player>'s Private Property" is another notice.

The recorder's page line has `guild`: `[the first job's step, its first site's rating, does the clock run]`, or null with no job.

### `picks`

What the user said with the mouse: up to six ores, each with an optional lowest quality, and a
mining spot for when the log names none (PLAN T277 §4.2 to §4.5). Stored in the `user` block of
`data/state.json` as `picks` (below, "The user block's `picks`"); worded here. Built in its own
guard (`picks: <error>` in `problems`, the empty block in its place). An ore or a spot is judged
only by an ore table that was read: with `reference/ores.json` missing, `ores` is `[]`, `place` null,
`left_out` 0 and `place_dropped` false, and the stored picks are kept untouched.

| Key | Notes |
| --- | --- |
| `ores` | `[{"ore": "Laranite", "min_quality": "600", "best_spots": {...}}, {"ore": "Titanium", "min_quality": null, "best_spots": {...}}]`: the picked ores in the order picked, by `ores.json`'s own name; `min_quality` worded, or null for any. A stored ore the table does not have, or one with no spawn record, is left out here (not from the stored list) and counted in `left_out`. `best_spots` (T534): the ore's best spots at the pick's own floor (800 for any), the effective place's system first ("Best spots", under "Blocks the views share"); what the picker's row of a picked ore shows. Made in a guard of its own: a fault leaves it null. `modules` (T544 stage M): the ore's mining modules ("Mining modules", under "Blocks the views share"), in a guard of its own too. |
| `ores_text` | `"Picked 4:05 PM"` (the list's time, worded), or null with no ores. |
| `showing` | What Mining's cards come from, first that fits: `"picks"` (ores listed, and no plan key or the plan key equals the stored `over`), `"plan"` (a plan key), `"place"` (the effective place is a spot with ship ores), else null. The plan key is `"run:<id>"` when a run is current and gives targets, else `"objective:<id>"` when the current objective's materials give them, else none. So picks made over a plan stay shown until that run or objective stops being current; the plan then shows, and the ores stay stored. Reported only: Mining does not read it yet (stage P3). |
| `plan_targets` | The plan's target ore names while there is a plan key, else `[]`. |
| `can_switch` | True when both `ores` and `plan_targets` are not empty (the page may offer `POST /api/picks/show`). |
| `place` | The effective place, or null: `{"spot", "name", "system", "from", "text"}`. `from`, first that gives an `ores.json` spot: `"plan"` (the current leg's `spot`, or its places), `"pick"` (the place picked by hand while it stands), `"log"` (the log's place, a location not left, as a spot or a spot's field by name, or through a spot's `places` list: an asteroid base of a group), `"body"` (the log's place on a planet or moon that is a spot). `text` is `"Picked 4:04 PM"` for a pick, else null. (`views.effective_place`.) |
| `place_dropped` | True when the place pick no longer fits: the ore table has no such spot; or the log's location (left or not) has a place key other than the pick's anchor (a log with no location, as a new session after a bed log-in, keeps it); or the stay's docked arrival (`state.stay.docked_t`, a landing made in play: a log-in at a station, a return from the menu and a respawn are not arrivals, so they keep a pick at its anchor's own place) or the last quantum target is later than the pick's `at_event`. A jump through a jump point is no condition: reaching one takes a quantum target. An ore table whose `spots` is not an object holding something judges no spot: the pick is kept and `place_dropped` is false. The service then removes the place, and nothing else, and not while it catches up on a large log; the next message is built without it. |
| `last_seen` | The place suggestion `{"spot", "name", "text"}` from the service's `hints`, only while `place` is null (stage PR fills the hint; `hints` below says how it is found). `text` is the whole line the page draws, the place's name in it: `"Last seen: Lyria, Nov 30, 7:56 AM"`. It is never used as the place: only a pick made from it is. |
| `left_out` | How many stored ores were left out of `ores`. |
| `catalog_rev` | The catalog's `rev` from the service's `hints` (`GET /api/catalog`, below "The endpoints"), from the first message on; null only when the catalog could not be built. The page fetches the catalog when it has none or its `rev` differs. |
| `max_ores`, `quality_steps` | 6 and `[600, 700, 800, 900, 950]`: the most ores, and the lowest qualities the page offers besides any. |
| `contracts`, `goods`, `crafts` | The pick groups (stage FW1; `scdash/pickgroups.py`), **never null**: `{"items", "text", "left_out", "max"}`, empty as `{"items": [], "text": null, "left_out": 0, "max": n}` (`max` 6, 6, 4). `text` is `"Picked 4:10 PM"` while items show. A key is judged when the board is built, by a table that was read, and shown in the table's own spelling: `contracts` by the brief table's families (`RefData.has_briefs()` and `family(key)`, stage FW3), `goods` by the price table (`prices_available()`, `commodity_name(key)`), `crafts` by the blueprint table (`has_blueprints()`, `blueprint(key)`, stage AC1: `reference/blueprints.json`, "The blueprint catalog" below). A lookup `RefData` lacks counts as a missing table (before FW3 and AC1 those two groups showed nothing). **A missing table judges nothing**: the group is empty with `left_out` 0 and the stored list is kept, not rewritten. A key the table lacks, or a second key that is the same table key, is left out and counted in `left_out`. A `contracts` item is `{"key", "giver", "shape", "up_to", "up_to_word"}` (`shape` the family's `shape_word`; `up_to` one of the seven tiers or null, `up_to_word` `"up to Very hard"` or null; a stored `up_to` the family's `tiers` lacks is dropped from the item and counted, the family staying picked). A `crafts` item is `{"key", "name"}`, a `goods` item `{"key"}`. `goods` also has `showing`, `plan_goods` and `can_switch`, as `showing`, `plan_targets` and `can_switch` above for the ores: the plan key is `"run:<id>"` when the current run has a `trade` block naming a commodity, else none; `showing` is `"picks"` with goods listed and no plan key or the plan key equal to the stored goods `over`, else `"plan"` with a plan key, else null; `plan_goods` is `[<the run's commodity>]` with a plan key (the plan's own text); `can_switch` when both lists hold something (the page may offer `POST /api/picks/group/show`). `goods` also has `here` and `here_name` (stage CG1b, ruling U111), always present: `here` is the user's place key (`facts.here`) when the price table trades there (`RefData.trades_at(here)`), so it is a key of the goods catalog's `at` (the price table's place key, never an ore spot), else null; `here_name` is that place's name (`LocationNames.place_name`), null with `here` or when the name is no text. Both are made in a guard of their own: a lookup that raises makes both null and leaves the rest of the block standing. Empty: both null (`empty_group("goods")`; its keys in order: items, text, left_out, max, showing, plan_goods, can_switch, here, here_name). |
| `pin` | The pinned contract, **null with nothing pinned**: `{"mission", "title", "text", "waiting", "dropped"}`. `title` is the state's own title of that contract while the state holds it; when it does not (a waiting pin, above all), since stage TR2 the title of the ledger's carried row of that mission (`hints.ledger`, through `ledger.carried_now`, the rows `contracts.carried` draws; `pickgroups.carried_title`), never the row's internal name; null when neither knows a title. It is a contract title, scrubbed and cut with the rest of the payload as the carried rows' titles are. `text` `"Pinned 4:20 PM"`. `waiting` and `dropped` are both false while the log is not caught up (the service's `hints.caught_up`), and while `hints.carried_for` is present and is not the state's session id (stage FW5 sets it). Once caught up: the contract active in the state, both false (the pin stands); held as ended, `dropped`; its mission id in `hints.carried_ids` (stage FW5; empty until then) and not active, `waiting` (it leads nothing, and stands again when the log names the id as held); else, neither held nor carried, `dropped`. Judged by the state, not by times, so a pin on a contract that ends in the same second is dropped. The service removes a dropped pin, and nothing else, not while it catches up on a large log. |
| `catalog_revs` | `{"contracts", "goods", "blueprints"}`: the three catalogs' revs from `hints.catalog_revs`, each a text of at most 64 characters or null. Stage FW3 fills `contracts` and `goods`, stage AC1 `blueprints`, once, when their catalogs are built at the service's start (`GET /api/catalog/contracts`, `/api/catalog/goods`, `/api/catalog/blueprints`, below "The endpoints"), null for one that could not be built. The page fetches a catalog when it has none or its rev differs. |

**The user block's `picks`** (`data/state.json`, all times ISO 8601 UTC): `{"ores": [{"ore",
"min_quality": <1 to 1000 or null>}], "ores_at", "over": <plan key or null>, "place": null or {"spot",
"at" (the service's clock at the pick), "at_event" (the log's last event time then, which the drop
rule compares; null before any event, earlier than every event), "anchor" (the place key of the log's
location then, left or not, or "-")}}`. Read with bounds only (`picks.clean`): a wrong type, a seventh
ore, an ore named twice, a quality out of range, a name over 40 characters are left out and counted
in the one log line. A block without `picks` reads as no picks. An older service keeps the key as
one of the block's other keys. A key inside `picks` that this build does not know (a pick group a
later build stores there) is carried through unchanged, by the rule for the user block's other
keys: a name of at most 64 characters, an object nested at most 16 deep, at most 32 such keys and
16 KB of JSON together, taken in the file's order; one that fails is left out and counted in the
same log line. A carried key never reaches the payload.

**The user block's `tracker`** (stage FW5; ruling U17): `{"dismissed": ["<mission id>",
...]}`, the carried contracts the user dismissed, oldest first. `service.user_block_from_file` reads
it with bounds (`tracker_from_file`): an object, else left out; `dismissed` a list, each id as
`ledger.mission_key` takes it, each once, at most 30 (the list's end kept); only the list's last
`TRACKER_TAIL` (120) entries are looked at, so a list of any length reads in the same time, and what
comes before them is counted with the ids over 30; what fails is left out and counted in the load's
log line; other keys under `tracker` are left out. It changes by the operations
`("tracker_dismiss", id)` (the route) and `("tracker_prune", [ids])` (the ids still carried rows,
when the hints are worked out). It is absent until the first dismiss.

**The user block's `dismissed`** (plan DX, stage DX-S): `{"keys": [box key, ...]}`, absent until the
first dismissal; newest last, each once, at most 200 (past it the oldest goes). Changed only by the
operations `("dismiss", key)` (the key moved to the end), `("dismiss_notes", key or None)` (every
alert key kept, and of the note keys only that one) and `("dismiss_over", [box keys])` (the stream's
warnings that are over, forgotten). Read from the file by
`service.dismissed_from_file` through `dismiss.clean`: only the list's last 800 entries are looked
at; entries that are not keys, doubled, before the tail or over the cap are left out and counted in
the one log line; a `dismissed` that is not an object is left out; an unknown key of it is left out
and counted. The log's alerts' keys are never pruned when their alert is absent (only the cap removes them); a stream
warning's keys, both levels', are forgotten once it is over (stage EA, `alerts.stream_over`): a fresh, not
stale model has its reading back on the good side of its limit and the warning is not lit, while a stale or
missing model, or a reading not sent, forgets nothing; note keys are forgotten when the notice changes or goes
(`notice_dropped`).

**The pick groups in the user block's `picks`** (stage FW1), beside P1's four keys,
each an object, absent until the user sets it: `"contracts": {"items": [{"key", "up_to"?}], "at"}`,
`"goods": {"items": [{"key"}], "at", "over": <plan key or null>}`, `"crafts": {"items": [{"key"}],
"at"}`, and `"pin": {"mission", "at" (the service's clock), "at_event" (the log's last event time
then, or null)}`, which is **absent with nothing pinned, never null**. Each key is stored in its
table's own spelling. Read with bounds only (`pickgroups.clean_group`, `clean_pin`, through
`picks.clean`): a wrong type, an item past the most (6, 6, 4), a key named twice (as `names.norm()`
compares), a key over 120 characters or with a control or bidi character, an `up_to` that is not one
of the seven tiers (`Intro`, `VeryEasy`, `Easy`, `Medium`, `Hard`, `VeryHard`, `Super`; the item
stays, its `up_to` goes), a time that cannot be read, a goods `over` that is not a plan key are left
out and counted in the one log line. A block without these keys reads as nothing picked. The
fullest block of the four is at most 4,707 characters of JSON (the measure P1's carry rule uses), and up
to 8,719 bytes in UTF-8 when every key is made of 4-byte characters; tests/test_pickgroups.py
builds it and holds both measures under 16 KB, so P1's carry rule keeps all four in a build that
does not know them. Nothing deletes a list but the user;
the service removes only a dropped pin.

**`hints`**: what the service works out beside the build and hands to `board.build(..., hints=)`:
`{"last_seen": ..., "catalog_rev": ..., "caught_up": ..., "catalog_revs": ..., "carried_ids": ..., "ledger": ..., "carried_for": ..., "last": ..., "stats_limits": ...}`. It is part of the
service's rebuild signature (`Service._board_inputs()`), so a changed hint is in the next message
with no other change. **`stats_limits`** is the stats panel's limits as set in the settings pop-up, by which the
Game page's model tones its figures (`ctx.stats_limits`). **`last`** (plan T539 §5.8, stage K2) is the closing state's glance,
`{"when", "cut_short", "balance", "ship", "fuel", "qt"}` with each part `{"v", "t"}` or null
(`closing.glance`), or null; `Service._last_turn` keeps it, each turn before the board is judged:
null while the recorder's switch is off and in a replay (nothing read); `last.json` read once at the
start and after each switch-on (a problem other than "missing" said once in the log, with no value);
with no game running, the recorder's own closing object once it has a "game gone" mark or an end
(never one of a recording still open); while the game runs, as it stood when the game appeared, until
a build draws a live balance (`readouts.balance` not null under a rule other than `no_game` and
`menu`), after which it is null until the game is gone (`Service._last_after_build`). The board words
it into the payload's `last`. **`caught_up`** (stage FW1) is true when the log is not being caught
up (`_busy_since` none) and was read once; `Service._hints()` sets it each time the signature is
read and a board is built, so both agree. With no game running, the last log is read whole at
the start and the first read is marked done before the first board, so that board is caught up
(a stored pin the log does not hold goes at once). **`catalog_revs`** (`{"contracts", "goods", "blueprints"}`;
stage FW3 sets `contracts` and `goods` once, at the start, in `Service._build_catalogs`, right after the ore
catalog; stage AC1 sets `blueprints` with them), **`carried_ids`** and **`carried_for`** (stage FW5, below)
feed the pick groups' block. **`catalog_rev`** (PLAN T277 §4.4, stage P2) is set once, when the catalog is
built at the service's start (`Service._build_catalog`, before the first board), and stays for the
run; null when it could not be built. **`last_seen`** (PLAN T277 §4.3, stage PR) is worked out by
`service.last_seen` at the service's start and whenever the reader's session is not the one it was
worked out for (a session start), on the loop's thread outside its lock (`Service._refresh_last_seen`;
the turn that changes it returns busy, so the next turn sends it). It walks `data/sessions/*.json`
newest first (by `service.summary_order`, as the pruning does), the current session's own summary
left out, opening at most `service.LAST_SEEN_FILES` (20) files (the current session's own and one that cannot
be read count toward them) and reading none over
`LAST_SEEN_BYTES` (1 MB): the first summary with a place ends the walk with its last place; one
with a jump and no place ends it with null; one with neither is passed over. The place resolves to a
spot by `views.effective_place`'s orders 3 to 5 called on the summary's place (the place as a spot
or a spot's field, the spot whose `places` holds it, the spot of the code's body); no spot, null. The
time in `text` is the summary's `end` (else the place's own `t`, else none) in the machine's zone. A
summary that cannot be read (too large, not JSON or nested too deep to read, not an object, `places` or `jumps` not a list, a
last place that is not an object, a file behind a junction) is passed over and counted in one log
line; the walk never raises.

**The ledger's hints** (stage FW5): **`ledger`**, **`carried_ids`** and
**`carried_for`**, set together, and only after a walk. `ledger` is null before the first walk, then
the object `scdash/ledger.py`'s `build` makes from the earlier sessions' summaries (data, not words:
stage TR1 words it; no rule reads it, and nothing from it is ever put into the state):

```json
{"carried": {"session_end": "2026-12-01T20:14:00.000Z",
             "rows": [{"id": "<mission id>", "title": "Direct Bulk Cargo Haul", "giver": "Covalex Shipping",
                       "kind": "hauling", "view": "cargo", "internal": "Example_Haul_AToB",
                       "accepted": "2026-12-01T19:40:00.000Z", "done": 0, "open": 2, "failed": 0}]},
 "history": {"completed": 14, "failed": 1, "abandoned": 2, "withdrawn": 0,
             "by_giver": [["Covalex Shipping", 8]], "pay": 61000.0, "at_least": false},
 "bought": {"commodity": "Titanium", "scu": 64.0, "price": 454400.0, "place": "Example Mining Outpost",
            "t": "2026-12-01T20:01:00.000Z"},
 "ships": [{"ship": "Drake Golem", "class": "DRAK_Golem", "event": "seat_left", "place": "Example Station",
            "t": "2026-11-30T23:05:00.000Z", "state": "seen"}]}
```

- `carried`: from the newest summary read whose `world_entries` is above 0, when its `end` is less
  than 72 hours before the walk's clock: its contracts with status `active`, a mission id
  (`ledger.mission_key`: a text of 1 to 40 characters, no space, control or bidi character, not all
  zeros) and stage FW4's `objectives` counts, each id once, less the ids in the user block's
  `tracker.dismissed`; at most 30. Null with no row. A summary from before FW4 gives none.
- `history`: over every summary read, each contract with status complete, failed, abandoned or
  withdrawn counted once (by mission id; a row with no id counts each time) when its `ended` (else its
  summary's `end`) is within 7 days before now; `by_giver` the four givers (`giver_name`, else
  `giver`) with the most completed, ties A to Z; `pay` the sum of the counted contracts' `reward`
  figures (finite, not negative), null when none has one; `at_least` false only when the walk passed
  a summary older than 7 days and skipped none. Null when nothing counts.
- `bought`: that same newest world summary's `bought`, its place worded (the place's name), or null.
- `ships`: the user's own ships (`own` true) with a `last`, each once by its newest `last` (by vehicle
  id), `state` `destroyed` (`vehicle_destroyed`), `retrieved` (`ship_retrieved`) or `seen`; at most 6,
  the newest first. Never null.
- `lots` (plan T964 H-L2, stage SW2b): the kiosk-bought lots still open, carried from earlier sessions
  (`hold.carry`): over the summaries whose `world_entries` is above 0 and whose `end` is at most 7 days
  (`hold.HOLD_CARRY_S`) before the walk's clock, oldest first, each summary's `hold.lots` are added, then its
  `sales` and `lost` are taken off the lots of the summaries before it (its own lots met them in their session,
  by vehicle id), by class, in time order (`hold`'s own two steps, H-H3 and H-H4). What is still open with a buy
  at most 7 days old, newest first, at most 12, each in the summary lot's shape plus `"session": "earlier"`
  (the ship `{"class"}` only). `[]` with none (`ledger.empty()` has it). `ledger.digest` keeps each summary's
  `hold` cleaned and bounded (`hold.clean_block`: what cannot be read is left out; not an object: null), and a
  digest's `hold` is the summary's unchanged. Never put into the state (H-L3): the service meets them with this
  session's trades in `hold.build`.

```json
"lots": [{"id": "h5f0c2a9b7d3e4f6a8b9c0d1e", "t": "2026-12-16T02:07:57.000Z", "resource": "93c8b7df-...",
          "commodity": "Beryl", "scu": 62.0, "left": 32.0, "left_sure": true, "paid": 620000.0, "per_scu": 10000.0,
          "place": "Levski", "auto": true, "ship": {"class": "DRAK_Golem_OX"},
          "sales": [{"t": "2026-12-16T03:02:10.000Z", "scu": 30.0, "sure": true}], "session": "earlier"}]
```
- Texts are cleaned (`words.clean_text`) and cut (title 120, giver 80, kind and view 40, internal 120,
  commodity 80, place 120, ship and class 80, event 40); times are written again as ISO 8601 UTC.

`carried_ids` is the carried rows' mission ids. `carried_for` is the session the walk was made for;
it starts as `false`, which no session id is (ids are texts, or null before a log's first line), and
is not set to null before a walk: a state whose session id is null would match it. While it names
another session than the state's, the pin is neither waiting nor dropped (`pickgroups.pin_block`), so
a new session's first boards, built before its walk, never drop a pin against the earlier walk.

**The walk** (`service.ledger_walk`, called by `Service._refresh_ledger`) runs when `last_seen`'s
does (the service's start, and whenever the reader's session is not the one it was last started
for), on the loop's thread outside its lock; the hints are set under it. With no game running the
walk for the last log's session runs before the first board is built, between the read and the build
(changes answer 503 until then), so that board judges a stored pin against the carried rows; with
the game running the first turn builds before its walk. The summaries in `data/sessions/` and those
the service has queued and not yet written (`Service._pending`: a write that failed or waits for
its retry) are taken together, newest first by `summary_order`; the session before a new one is
queued in the very read that starts the new one, so its summary is always in that session's walk. The
current session's own is left out, and so is a file of a session a queued summary already gives.
Each file is read only when it is at most `LEDGER_BYTES` (1 MB); one that is larger, not JSON, nested
too deep, not an object, with a `contracts` or `ships` that is not a list, or behind a junction is
skipped and counted in one log line ("the ledger passed over N session summaries that could not be
read"); a row that is not an object, a time that is not one or a title that is a number is left out
of its summary, never fatal. The walk stops after the first summary whose `end` is more than 7 days
before now, or once `LEDGER_FILES` (200) files have been opened. What it read is kept as small digests
(`ledger.digest`), so the hints are worked out again under the lock, without reading a file or
cleaning a row again (`build(..., digested=True)`), after a dismiss and once the user block is read (`Service._work_ledger`, with the clock then). Whenever they
are worked out, a dismissed id that is not a carried row of the newest world summary is taken out of
`tracker.dismissed`. For stage TR1, `ledger.carried_now(ledger, state)` (the rows less those whose
mission id the current state holds, active or ended) and `ledger.history_now(ledger, state, now)`
(the history with the current session's own ended contracts added by the same rule; `at_least`
kept, true when the ledger has no history; the state's givers are merged into the ledger's four, so a
fifth giver the hint left out can be missed).

### `plan`

| Key | Notes |
| --- | --- |
| `loaded` | Whether a plan is in use (the last good copy counts). |
| `notice` | A short text when something is wrong, such as `"plan.json: left out because they do not fit the shape: current_run (not a run id), 1 text (cut to length), 1 key (not in the plan's shape), 1 entry in legs, 2 numbers (out of range or not a number), 1 time (not readable), 1 value (a status, kind, view or id the shape does not allow)"` (every value left out or changed on the way is counted, by kind; a key the shape does not have, a misspelled one and `run` given beside `runs` count as keys, an empty location code and a `schema` other than 1 count too, and a key that starts with `_` is a comment), `"plan.json is not valid JSON (line 3); showing the last good copy (updated Nov 26, 5:30 PM)"`, `"plan.json cannot be read now (PermissionError)"` (tried again on the next refresh) or `"plan.json is gone; showing the last good copy (updated Nov 26, 5:30 PM)"`; null when all is well, and with no file and none ever read (T1210: a plan is its owner's own file, so none is no fault; the plan store's text for it, `"there is no plan.json yet"`, stays in the service's log and in `status`: `plan.page_notice`). Show it small. Its time is in the computer's zone, not `tz`. |
| `notice_key` | Since plan DX: the note's key, `"n"` and 24 hex digits, a digest of `notice` as the plan store holds it (before the scrub and the clip); null with no notice. Absent from the failed payload's shape (no x is drawn then). |
| `notice_shown` | True when there is a notice and its key is not in the user block's `dismissed.keys`. `notice` stays the fact, dismissed or not; this says whether the page draws it. Absent (an older service, the failed payload) reads as shown. |
| `notice_dropped` | True when the user block holds a dismissed note key other than `notice_key` and the plan store's last look judged the file (`PlanStore.judged`; a plan given as a dict or None counts as judged). The service then forgets every note key but this note's, logs "a dismissed note is forgotten: the plan's notice changed or went", and builds again, so a sent board has it false. |
| `updated`, `updated_text` | The plan's own `updated` time, or null. |
| `run`, `run_kind` | The current run's name and kind, or null. |

## Blocks the views share

**Contract** (`contract`, and the `contract` of other views):

```json
{"id": "e0000005-0000-4000-8000-000000000005", "title": "ENTRY LVL. COURIER NEEDED IN STANTON",
 "giver": "FTL Courier", "kind": "delivery", "kind_name": "Courier", "view": "cargo",
 "setting": null, "status": "active", "reward": null,
 "objectives": [
   {"text": "Collect Data Probe From HUR-L1 Green Glade Station", "state": "done", "optional": false,
    "stop": {"kind": "pickup", "index": 0, "item": "Data Probe", "place": "HUR-L1 Green Glade Station",
             "amount": null, "verified": true}},
   {"text": "Deliver Data Probe To HUR-L3 Thundering Express Station", "state": "now", "optional": false,
    "stop": {"kind": "dropoff", "index": 0, "item": "Data Probe", "place": "HUR-L3 Thundering Express Station",
             "amount": null, "verified": true}}],
 "before": 0, "after": 0, "more": 0, "count": "Objective 2 of 2",
 "current": "Deliver Data Probe To HUR-L3 Thundering Express Station", "unmapped": false}
```

`giver`: from the contract table, else the generator's name in words, else null. `kind_name`:
the game's mission type ("Courier", "Mercenary", "Hauling"), else the kind. `setting`: `foot`,
`ship`, `vehicle` or null (not settled). `status`: `active`, `complete`, `failed`, `withdrawn`,
`abandoned`. `reward`: aUEC, only when the log printed "Awarded <n> aUEC" (legacy contracts
only), else null: show no reward then. An award of 0 reads "0"; one below 0 is no figure and reads
null, as with no award (stage TR1's fix round, review T429; `payout.pay` agrees). `objectives`: pickups before drop-offs, a window of at
most 8 (3 in the Now view's compact block) that always holds the current row, centered on it
where it can be; `before` and `after` count the rows cut above and below it, `more` both
together. `count` ("Objective k of n") counts every objective not withdrawn, cut or not; it is null when there is one
objective or none is open. `current`: the objective for large type, or null. `stop.amount`:
`"0/8 SCU"` for a haul, null for a courier. `stop.verified`: false for the hauling shape, which
no log has shown yet (not drawn since T221).

**Stage TR1 adds nine keys to every contract block** (rulings U64, U65, U73), each as the
contract tracker's row (`views.contract_row`, under `contracts` below) has it; every key above keeps
its name and value, `reward` included (the log's amount as a bare number in words; since the stage's
fix round null for an award below 0, above), and `setting`
stays the raw word: `n` (the contract's place in the tracker's order over every active contract, the
leading one first, so the leading contract is always 1; null when not active), `of` (the number of
active contracts), `pinned`, `leads`, `time`, `payout`, `brief` (the row's object), `line` ("Contract 2
of 3"; "Contract 1 of 3 · pinned": a pin that stands leads; null with fewer than two active) and
`est_from` ("SCMDB, Dec 5" when this block's `payout.pay_from` is "estimate", else null). The block does
not gain the row's `no_objective`. **Stage TR2 adds three more** (T456; `tests/views_baseline.py` strips
them with TR1's nine): `obj_n` and `obj_of`, the two numbers of `count` as integers (`count` is
"Objective `obj_n` of `obj_of`"; both null exactly when `count` is: one objective, or none open), and
`progress`, the row's object `{"done", "open", "failed", "text"}` with `text` "1 of 3 done" (counted over
the objectives not withdrawn, optional and failed ones included, as `count` counts them; `text` null with
no objective seen). Which contract a view's block is: Now and Mission show
`views.leading_contract` (`rules.leading`: the pin while it stands, else the one worked last since
the newest accept, else the most recently touched); Mining, Salvage, Combat and Cargo show
`views.own_contract`, the leading contract when it is of their view, else the most recently touched
of their view (ruling U69). Mission's `others` are the active contracts less the shown one, Combat's
`on_foot` reads the shown contract, Cargo's stops are the shown contract's.

**Controls** (`controls`): `{"mode", "title", "items": [{"where", "what", "status"}]}`, from
`reference/controls.json`. `title` such as `"Mining mode · knob detent 4"`. `status`: null,
`"flown"`, `"unverified"` or `"trial"`, which the page does not draw (since T221, `DECISIONS.md`
VW-10: until then the last two had a ring, dimmer words and a key; kept for the docs and the tests).
Null when the view has none, and (stage K4, KY-M3) while `hands.context` is `ground`, `tool` or `foot`.

Since stage K4 (plan T781 §4.7; `scdash/keys.py`) the block also has `keys`, `items[].parts` and `extra`,
from `data/rig/actions.json` (its `inputs` and `lists`) and each `controls.json` part's `actions`. Every
word is the list's (a game label, a hand-table word, a key's `parts`) or one of the service's own; no
raw binding string is sent. An invented Mining block:

```json
{"mode": "mining", "title": "Mining mode · knob detent 4", "keys": "ok",
 "items": [{"where": "Rocker up / down", "what": "pwr + · pwr -", "status": null,
            "parts": [{"what": "pwr +", "actions": [{"label": "Increase Mining Laser Power", "tag": "",
                        "inputs": [{"dev": "mouse", "parts": ["Mouse wheel up"], "tag": "", "changed": false, "shared": false}]}]},
                      {"what": "pwr -", "actions": []}]},
           {"where": "Trigger", "what": "fire laser", "status": null,
            "parts": [{"what": "fire laser", "actions": [{"label": "Fire Mining Laser (Toggle)", "tag": "tap",
                        "inputs": [{"dev": "mouse", "parts": ["Left mouse button"], "tag": "tap", "changed": true,
                                    "shared": false, "was": [["Right mouse button"]]},
                                   {"dev": "pad", "cleared": true, "changed": true, "was": [["A"]]}]}]}]}],
 "extra": {"title": "Keyboard and mouse only", "total": 1, "items": [
   {"what": "Toggle Laser Beam (High / low)", "tag": "",
    "inputs": [{"dev": "kb", "parts": ["Left Alt", "4"], "tag": "", "changed": false, "shared": false}]}]}}
```

- `keys`: `"ok"`; `"old"` when the list's `_meta.build.version` is not the build the log last named
  (`state.session.version`; not judged while that is unknown), its `_meta.game_read` is false, or the
  saved profile's size and time differ from the start-up step's record (judged only when the record
  holds the saved profile, null included); `"none"` with no usable list: then every item's `parts` and
  `extra` are null and `where`, `what`, `status` are as before (KY-M6). Worked out at the service's
  start, when the step publishes and when a game run ends, never at each payload.
- `items[].parts[]`: one per control of the item (`what` its card words); `actions` in the strip row's
  order, each with the list's `label`, the action's own mode `tag` (`_meta.activation.<act>.tag`) and
  `inputs`; an action the list does not have is left out.
- An input: `dev` (`kb`, `mouse`, `pad`), `parts`, `tag` (its own `mode`'s tag, else the action's),
  `changed` (true exactly for the user's own binding; then `was`, the replaced bindings' words), `shared`
  (another action drawn in the same block holds the same device and raw string), `axis` when set. A
  cleared slot is `{"dev", "cleared": true, "changed": true, "was"}`.
- `extra`: the strip mode's keyboard-only list (`lists.activities.<mode>`), less the entries whose
  actionmap is dead in the strip's operator mode (the list's `groups[].modes.dead`; Travel and Cargo have
  no operator mode, so nothing is left out there), at most 16 items (`keys.KEYS_MAX`), `total` the
  length after that; null when empty. `title` "Keyboard and mouse only".

**Law** (`law`): `{"jurisdiction": "UEE jurisdiction" or null, "marks": [{"on", "icon", "text"}]}`;
`icon` `eye` (monitored space) or `noshield` (armistice). `on` true draws `mark--on`. Combat's law
block alone has one key more, `crime` (stage CB1; "`combat`, in a ship" below); every other view's is
this one.

**Materials** (`materials`, `goal` in Mining): `{"asof": "held as of Nov 26, 4:12 PM", "items":
[{"name", "held", "need", "unit", "fill", "ok", "short", "note", "min_quality"}], "first"}`.
`note` is "Covered" or "1.38 to go". `first` names the material most short, or null. Held figures
are only as fresh as the plan's `updated` time: always print `asof` beside them.

**Best spots** (`best_spots`: the catalog's rows, the picks block's `ores`, Mining's cards; T525, built
by T534, `scdash/bestspots.py`, design option B, DECISIONS PG-21). An ore's top three
places to mine it, made by one function (`bestspots.block`) for all three, so they cannot rank or word
a spot two ways. Null for an ore with no spawn record (or an ore table that judges nothing), and in a
guard of its own: a fault costs the list (null), never the block or the card.

```json
{"floor": 800, "floor_text": "800+", "system": "Stanton", "in_system": true, "grade": "553-1000",
 "count": "3 of 12", "shown": 3, "total": 12,
 "spots": [{"spot": "arc-l5-field", "name": "ARC L5", "body": "ArcCorp", "system": "Stanton", "share": "18%",
            "odds": "3-6%", "grade": "553-1000",
            "refinery": {"place": "pyro-gateway-stanton", "name": "Pyro Gateway (Stanton)", "distance": "13.5 Gm",
                         "bonus": "-6%", "bonus_value": -6, "date": "Oct 24", "source": "uex"}},
           {"spot": "stanton-asteroid-mining-bases", "name": "Asteroid mining bases in Stanton (51)", "body": null,
            "system": "Stanton", "share": "2%", "odds": "9-17%", "grade": "580-1000", "refinery": null}]}
```

(The first spot is Gold's from the committed tables; the second is invented, in the shape of one with no
position.)

| Key | Notes |
| --- | --- |
| `floor`, `floor_text` | The lowest quality the list is ranked for, a whole number, and `"800+"`. A Mining card's is the card's own (`take`: the pick's, or the plan target's `min_quality`), the picks block's the pick's, 800 when either is Any (null); the catalog's is always 800 (the picker's floor for an ore not picked). `bestspots.floor_of` reads a number or its worded digits. |
| `system` | The effective place's system, whose spots come first; null with no place known (then every system's spots are ranked together). |
| `in_system` | True when a listed spot is in `system`, false when none is (the ore has no spot there: the page's "Not in Stanton:"), null with no `system`. |
| `grade` | The range a lot's quality can read in `system` (with none, the ore's own record): the snap values (`quality.bands`) of the bands the draw's `min` and `max` fall in, `"553-1000"`. Null when the ore has no sound quality record. Location overrides are left out here: a spot carries its own. |
| `count`, `shown`, `total` | `"3 of 12"`: how many spots are listed (at most 3) and how many the ore spawns at, anywhere. |
| `spots` | At most 3, best first. **The order (rule A, the user's choice of Dec 9):** the spots in `system` first, then the rest; within each, share times the LOW end of the odds, the higher first; equal weights (to 9 decimals) by the refinery's distance, the nearer first, a spot with no distance after those with one; then the name A to Z, then the key. With no quality record the odds count as 1 (share alone). |
| `spot`, `name`, `body`, `system` | The ore table's key (what `POST /api/picks/place` takes), the spot's name, its body for the line (its `body`, else its `planet`, the first that is not its own name: `"ArcCorp"` for ARC L5, `"Pyro V"` for Ignis, null for Terminus or a group of bases), and its system. Names are cut to 60 characters. |
| `share` | `"18%"`, the catalog's `at[<spot>].text` (`RefData.ore_spots`). What a share counts, rocks or clusters, is not stated [verify, T525]. |
| `odds` | The chance a lot at that spot reaches `floor`, as a range of whole percents, half up: `"3-6%"`, `"13%"` when the two ends word alike, `"<1"` for an end under 0.5%. The two ends are the model's two readings (a draw under `min` clamped to it, or drawn again: not known which the game does, T525 §3). A lot reaches the floor when its snapped value does: the draw from the lowest band whose snap value is at least the floor. The draw at a spot is the ore's record, replaced by an override whose `where` names the spot (`"QV Breaker Station"`), else its system (`"Pyro System"`) [game]. Null with no sound record. |
| `grade` (of a spot) | The spot's own range, as the block's: it differs only where a location override changes the draw's `min` (QV Breaker: Torite `"661-1000"`). |
| `refinery` | The refinery nearest the spot in its own system, by straight-line distance between `locations.json` positions [game]: refineries.json's `places` that have a position, **less the nine Pyro PYAM-FARSTAT stations** (the user, Dec 9: not refineries; the game places none of them in the world, T532). Null when the spot has no position (a group of bases, a belt, a cluster: 8 of 79 spots in 4.10.3; a spot that lists several places is a group) or its system has no refinery with one: unknown, never the system's best bonus in its place. That straight-line distance stands for travel time is a reasoning [verify]. |
| `refinery.place`, `.name`, `.distance` | The place's key; its name, or its short name when another place has the same name (`"Pyro Gateway (Stanton)"`); `"13.5 Gm"`, one decimal (`"0.0 Gm"` within 50,000 km). |
| `refinery.bonus`, `.bonus_value`, `.date`, `.source` | That refinery's newest report for the ore (`RefData.yield_bonus`): `"+5%"`, the number, `"Nov 1"` and `"uex"` (crowd-reported, UEX) or `"terminal"` (read from the user's screenshot). All four null when no report is known, or its date is not a day: unknown, not 0. The game's files hold no bonus (T532). |

The catalog row's `best_spots` is an object of these, one per place the page may know: `""` with no place,
and one under each system of the ore table (`"Stanton"`, `"Pyro"`, `"Nyx"`), that system first, all at 800.
The page takes `best_spots[<picks.place.system>]`, or `best_spots[""]` with no place, for an ore that is not
picked; for a picked ore, the picks block's `ores[i].best_spots` (at the pick's floor). A page from before
T534 ignores the keys; a payload from before T534 has none of them, and the page draws no list.

**Mining modules** (`modules`: the catalog's rows, the picks block's `ores`, Mining's cards, each beside
`best_spots`; T544 stage M, `scdash/modules.py`; the plan is `.claude/scbot/notes/T544/PLAN.md` 6.4). The mining
modules to fit in the laser `reference/mining.hand.json` names as fitted for an ore, one for each of the laser's
slots (since Dec 10, 2026 the Pitman on the Drake Golem Teach's Special, two slots, DECISIONS PG-26, with
Rieger-C3 + Focus III since Dec 19, PG-36, and two Rieger-C3 from Dec 12, PG-28; two Rieger-C3 on Taranite and two
Focus III on Hephaestanite since Dec 21, the rule's `by_ore`, PG-38; the
Prospector's Helix I, two slots, and Hofstede-S1, one, earlier that day, PG-25 and PG-24; the Hofstede-S2 on the
Argo MOLE's turret 1 from Dec 9, two slots, PG-23; the Pitman before), and the sets to change to when a
rock reads impossible, from `reference/mining.json` (T544 stage R) through `RefData.mining_entry`. One function
(`modules.block`) makes it for all three places. It carries no words and no rounding: a module's name is the
table's (cleaned, cut to 40 characters), a figure the table's own number; the page writes the line.

```json
{"mode": "ship", "setup": ["Rieger-C3", "Focus III"], "reach": null,
 "harder": [{"modules": ["Rieger-C3", "Rieger-C3"], "ratio": 1.32, "fire": null},
            {"modules": ["Surge", "Surge"], "ratio": 3.24, "fire": ["Surge", "Surge"]}],
 "gadget": null}
```

(Beryl's, with the Pitman's rule of PG-36, Dec 19, 2026; the table's Overrun + Deluge, x1.88, stands between the two
and is cut. With a laser of one slot each set names one, as the Hofstede-S1's
of PG-24 did: `"setup": ["Rieger-C3"]`, a rung `{"modules": ["Surge"], "ratio": 1.32, "fire": ["Surge"]}`.)

| Key | Notes |
| --- | --- |
| `mode` | `"ship"`. A hand or vehicle ore's block is `{"mode": "hand", "setup": null, "modes": ["hand", "vehicle"], "tool": "ATLS GEO"}` (or `"vehicle"`): no module applies. `modes` is the table entry's list of its rocks' classes (each of the three words, once; Carinite's both), `[mode]` when the table has none or another shape. `tool` is the table's `tools.vehicle.name` (cleaned, cut to 40 characters) when "vehicle" is among the modes, or when the mode is hand and `tools.vehicle` has a `low_power` with a factor (the vehicle's beam turned down for small rocks, listed beside the hand tool: the user's words of Dec 12, DECISIONS PG-28; T657 plan 5.5, stage W, T668); else null, and null for a table with no `tools` or one `modules.py` cannot read: a fault there costs `tool`, never the block. Read through `RefData.mining_tools()` (the table's `tools` when it is an object and the table is in use, else `{}`). With the table of Dec 12 every hand or vehicle ore names the ATLS GEO. |
| `setup` | The default set, one name for each of the laser's slots (one or two): the user's rule, Rieger-C3 + Focus III on every ship ore in the Golem Teach's Special's Pitman since Dec 19, 2026 (DECISIONS PG-36; two Rieger-C3 from Dec 12, PG-28), and Overrun + Deluge (two Overrun until Dec 13, 2026, PG-28's amendment) on the four hardest ores, where the table's entry has `trip` true (the pair the user fits for a trip to them, PG-28); on an ore the rule's `by_ore` names (`mining.json`'s `rule.by_ore`), that ore's own set whatever the trip rule says, `trip` false there: two Rieger-C3 on Taranite and two Focus III on Hephaestanite since Dec 21, 2026 (DECISIONS PG-38); Rieger-C3 + Focus III from Dec 10 (PG-26; the same pair in the Prospector's Helix I earlier that day, PG-25, and one Rieger-C3 in its Hofstede-S1, PG-24; Rieger-C3 + Focus III in the MOLE's Hofstede-S2 from Dec 9, PG-23; two Rieger-C3 before, T544 PLAN 4.2). A set of another size is no block (null). |
| `reach` | The largest rock mass the default set breaks, the table's figure, only when the table's `mass_proven` is exactly true; null until then (the scale of the masses is not confirmed in play, PLAN 4.1). The page shows no mass while it is null. |
| `harder` | The sets to change to when a rock reads impossible, in the table's order, cut to at most two: the first that fires nothing (an always-on set), if there is one, and the last (the most reach); `[]` for none. Each: `modules` (as many names as `setup`; a rung of another size makes the whole block null), `ratio` (how much heavier a rock it breaks than the default set, a number over 1, no mass needed) and `fire` (the active modules to fire for it, one to as many names as `modules`, or null). |
| `gadget` | `{"name": "Sabir", "ratio": 2.87, "with": ["Surge", "Surge"]}` for the hardest ores, else null: since PG-28 the last resort, the rung `with` names (the last, two Surge, fired) with the gadget on the rock, its ratio over the fitted set. `with` is one name to as many as `setup` (cleaned and cut), null in a table from before Dec 12; a `with` of another shape makes the whole block null, as any gadget fault. With the Pitman (PG-26, PG-28): Lindinium, Quantainium, Riccite and Savrilium. |

Null for an ore the table does not have, and for an entry it cannot give whole (a mode not one of the three,
a ship ore with no `setup` or a set not of one or two names, a rung or gadget of another shape, a gadget's
`with` not of one to as many names as `setup`): never a part alone. Null for every ore while `mining.json` is missing, unreadable, or of another build than `ores.json`'s
`_meta.build` (stale); the reason is noted once in `RefData.loaded`, which `status --json` lists as
`reference_tables` ("mining (missing)", "mining (unreadable)", "mining (stale: built for ..., ores.json for
...)"). The catalog row's `modules` is null for an ore that cannot be picked, as its `best_spots` is. In
the picks block and on a card it is made in a guard of its own: a fault leaves it null. How it is known: the
pairs and ratios are worked out by the builder from the game's records with a formula read from the game's
executable, not seen in play [verify, PLAN 3.2]. A page from before T544 ignores the key. Since T552 the
page draws it as the MODULES line (DECISIONS PG-22; option B since T559): on Mining's cards
and under the ore table's open row, the words, the rounding to one decimal and the "×" its own; a null block
is "?", and a model without the key draws no line.

## The views, one model each

Examples are invented or from the sanitized samples; lists are cut where marked `…`.

### Without a plan (plan T277 §4.5, stage P3)

What each view gains from the reference tables, the picks (`picks` above) and the effective place
(`views.effective_place`, plan §4.3). Every new line is worded here, dated where its figure is
crowd-reported (UEX prices, refinery reports: "Nov 26", the date before any place), and absent
(null, no row) when its table has nothing; a price or a bonus from another system is always named
with its place. Each new part is made in a guard of its own. Prices are read only through
`RefData.price` (whose `sell_date` and `buy_date` are each the date of the row its figure came from;
`date` stays the newer of the two), `best_price`, `best_prices` (every place that pays for a good,
the best first; `best_price` is its first entry) and `pays_most` (what a place pays most for), so a
figure always carries its own row's date. With no picks, no place and no plan every model is what it
was, plus these keys null or empty. Lines are at most 160 characters (`MAX_LINE`).

**Mining's and Salvage's spot and head** (plan §4.3, round 5c): the spot is the current plan leg's
own `spot` when the leg names one (even one the tables lack), else the effective place's, else none.
`where` takes §4.3's words only when the spot shown is the effective place's: a place picked by hand
reads `"Lyria · place picked by hand"` on both views (on Salvage also when the salvage table has no
list for that spot: the list's title then reads "Scan readings · any field"); a place through its
body reads `"Near Lyria"` on Mining, and on Salvage `"Near Yela"` only when the salvage table has that
spot's own list. From the plan's leg, the leg's own spot or the log, `where` is what it was.

- **`mining`.** `ores_from` gains `"picks"`: one card per picked ore in the picked order (with picks
  showing, `picks.showing` "picks"), take and skip from its `min_quality`, readings from the ore's
  own rocks with or without a place. With a place and no picks: **all** the place's ores (no cut at
  four), the rarest tier first (Legendary to Common), within one tier by name A to Z (the share plays
  no part), the ores with no tier last, ROC and hand ores among them (`RefData.spot_ores` gives the
  ship ores in this order; `refdata.rarest_key`; the list is `views._place_ores`). The spot and
  `where` follow "Mining's and Salvage's spot and head" above. New keys: `ores_line` (the line over the cards:
  `"Your picks · 4:05 PM"`, `"Nothing picked: the ores of this place, the rarest first"`, `"Plan:
  Run B, leg 2 of 3"`, `"Plan: Run B"` with no current leg, `"Plan: <the objective's title>"` when
  the targets come from an objective; null with no ores). Each card gains `mode` (`"Ship"`, `"ROC"`,
  `"Hand"`, null for an ore the table lacks), `found` (up to 3 `{"name": "Daymar", "share": "80%"}`,
  where else it spawns from `RefData.ore_spots`, the effective place's body first, then its system,
  then the rest, each by share; the share is the catalog's `at[<spot>].text`), sent only when the ore
  is not in the effective place's mix or there is no place (else null), with `found_more` (how many
  more, 0 when none or not sent); `sell` (`{"price": "9,900", "at": "HUR-L2", "date": "Nov 20"}`: the
  best price of its refined good in the effective place's system, else anywhere; null with no dated
  price; its `at` null when the place's names and key all clean to nothing, as the catalog's
  `sell.at`: `catalog.place_text`, review T353 N1, T379) and `crafts` (`RefData.crafts(ore, card=True)` plus `line` `"41 blueprints: ship components
  22, armor 12, ship weapons 7"` or `"1 blueprint: armor 1"`, `quality` `"moves Integrity,
  Cooling"` (`stats` without "Quality ", whole when it does not start so, null with `stats`) and
  `most` (`top` without "Most: ", the same rule); null with no crafting table or no row). Since T534 each
  card also has `best_spots` ("Best spots", under "Blocks the views share"): at the card's own floor
  (its `take`; 800 with none), the effective place's system first, sent whether or not the ore is in
  the place's mix (design option B puts it in FOUND's place; `found` and `found_more` are still sent). Since T544 stage M each
  card also has `modules` ("Mining modules", under "Blocks the views share"), in a guard of its own. A hand or
  ROC ore's card has `tier_text` `"Hand-mined"` or `"ROC-mined"` and one reading, `{"rocks": null,
  "rocks_text": "each deposit", "scan": "3,000", "chance": null, "chance_text": null, "top": true}`,
  never cluster figures. With no place (`spot` null): `scan` null, `scan_note` `"Place not known: pick
  a place for the list of readings there."`, and `alike` the cards' look-alikes anywhere
  (`RefData.ore_alikes`: `"Within 1% anywhere: Torite 11,700 reads like Agricium at 3 rocks."`, or
  `"None within 1% anywhere."`). `scan.target_word`: `"picked"` when the marked rows are the picked
  ores, `"plan target"` when they are the plan's, null when no row is marked. `goal` only with the
  plan's targets showing (null with picks). `refine` rows prefer the effective place's system.
- **`travel`.** With no list from the plan, `arrive` is built from the destination (its spot by §4.3's
  orders 3 to 5, its place for the refinery and prices), at most 5 whole lines: one per picked ore
  (`"Titanium: 10% of rocks here"`, `"Laranite: not in this spot's rock mix"`), else `"Rocks here:
  Quantainium, Bexalite, Taranite, Gold, Borase, Laranite and 9 more"` (the ores Mining shows there
  with nothing picked, in its order, the first 6, `" and N more"` counting every ore not named; a
  name is never cut: past 160 characters names leave from the end and are counted); `"Refinery:
  Laranite +3% (Oct 24), Titanium -2% (Nov 2)"` for the picked ores, else the station's three best
  bonuses headed `"Refinery best: "` (`"Refinery best: Beryl +7% (Nov 17), Corundum +7% (Nov 17), Iron
  +2% (Nov 17)"`); `"Buys Titanium at 9,400 (Nov 26)"` per picked ore's refined good, dated by the
  sell row's own date. A line of several dated figures
  dates each figure when their dates differ, puts one date at the end only when every figure shares
  it and there are at most two (`"Refinery: Laranite +3%, Titanium -2% (Oct 24)"`), and dates three or
  more one by one. New: `arrive_parts`, parallel to `arrive`: null for a line that is one piece, else
  its pieces, which joined give the line exactly (`["Refinery: Laranite +3% (Oct 24)", ", Titanium
  -2% (Nov 2)"]`); past the bound whole pieces are left out. `arrive_from`: `"plan"`, `"place"`, or
  null with no list.
- **`now`.** `here`, when the plan gives none and the effective place is known: `{"place": "Lyria",
  "from": "pick", "lines": [...], "parts": [...]}`, at most 4 lines from Travel's makers (the rocks
  by the place's spot; the refinery and prices by the log's place); null when nothing is known. A
  plan's `here` keeps its own shape (`{"place", "do", "run"}`): the two shapes are told apart by
  `lines`, a list only in the digest. New `picked`: `{"asof": "4:05 PM", "ores": "Laranite 600+,
  Titanium", "place": "Place: Lyria (picked 4:04 PM)"}` (the name cut to 60 characters before the
  time is added, so the time always shows), a part null when there is none, the whole null when no
  ore is picked and no place pick stands.
- **`refinery`.** With no refine list from the plan (its leg's list or its targets): the picked
  ores, else the 8 best bonuses here. A row is `{"ore", "bonus": "+3%", "date": "Oct 24", "positive",
  "better": {"at": "HUR-L2", "bonus": "+7%", "date": "Nov 17"}}`: the bonus here and its report's
  date (both null with no report here), `better` another station in the effective place's system,
  else anywhere, 2 points or more better (null when none); `better.at` the station's short name, else
  its name, else the refinery table's name for the station, else its key, null when all of them clean
  to nothing (`catalog.place_text`, as the catalog's `refine.at`). New `refine_from`: `"plan"`, `"picks"`,
  `"place"`, or null. The page draws `better` only on `"picks"` rows: a `"place"` row's `better` is sent
  and not drawn (T435 ruling 1b, Dec 7).
- **`selling`.** With no plan rows here: the picked ores' refined goods, else the first 8 dated
  goods of `RefData.pays_most` here, the highest first. A row `{"what", "scu": null, "quality": null,
  "price": null, "uex": "9,400", "uex_date": "Nov 26", "value": null, "best": {"price", "at",
  "date"}, "note": "flat price at any quality"}` (`note` on a row a terminal here buys, for a good
  with a quality, an ore or a refined material, never for a good such as a gift: the user's rule for
  low lots, not a game fact). `uex_date` is the date of the sell row `uex` came from (`RefData.price`'s
  `sell_date`), never a buy row's; plan rows gain it too. On every such row, picks' and the place's
  alike, `best` is the first entry of `RefData.best_prices` whose date is a day, as a Mining card's
  `sell`: in the effective place's system when the good has such a price there, else anywhere (null
  when no price of it is dated), its `at` null when the place cleans to nothing, as the card's. With picks and no place known: the same rows with `uex`,
  `uex_date` and `note` null and `best` filled, `where` null. New
  `rows_from`: `"plan"`, `"picks"`, `"place"`, or null. New `prices_note`: `"No price table on this
  PC: prices here and elsewhere are not known."` when the price table is missing, else null (the rows
  are sent as before). `prices_from` as before.
- **`salvage`.** The scan list is asked with the spot of "Mining's and Salvage's spot and head"
  above ("any field" for a spot the salvage table lacks), and `where` follows the same. `sell`, when the
  plan gives none: `{"title": "Sell", "asof": "best in Stanton", "lines": ["Recycled Material
  Composite 7,700 (Nov 26) at Area 18", ...], "rows": [], "foot": null}`, `asof` `"best anywhere"`
  when the system is not known or has no dated price; null with no price table. A line names its
  place as the card does, and has no " at ..." when the place cleans to nothing.
- **`cargo`.** `trade.best`: for the commodity the log saw bought, up to 3 `{"at": "Area 18",
  "price": "1,650", "date": "Nov 26", "gain": "+10,800"}`, the first 3 dated entries of
  `RefData.best_prices` (so its first line and a Mining card's `sell` agree), the best first, `gain` the bought
  quantity times the price less the buy price, null when either was not logged; null with no price.
  Each `at` null when the place cleans to nothing, as the card's; the dated entries are
  `catalog.dated_prices`, the card's rule (review T379 N4, T387).
- **`idle`.** `lists` gains `{"label": "Picked", "text": "Laranite 600+, Titanium · place: Lyria
  (picked Nov 30, 4:04 PM)", "ok": false}`, absent when nothing is picked and no place pick stands.
  Since stage AC2a the entry names the picked blueprints after that (`picks.crafts`'
  item names, each cut to 60 characters, "?" for one with none): "... · craft: Example Drive, Example
  Rifle", and "Craft: Example Drive, Example Rifle" with only blueprints picked. The names give way
  first (whole names, then ", +N more"; "+N more" alone at the last), then the ores, cut as before; the
  place's time always shows; at most 160 characters. With no blueprint picked the entry is the one
  before AC2a, byte for byte.

### `now`

| Key | Notes |
| --- | --- |
| `next` | The plan's next step (its current objective's `next_step`), or null. |
| `steps` | The plan's objectives: `{"text", "state"}` with `done`, `now`, `later`. |
| `timer` | The soonest running timer (a timer object), or null. |
| `materials` | A materials block, or null. |
| `here` | `{"place", "do", "run"}`: what the plan says to do at the current place, or null. |
| `contract` | The most recently active contract, compact, or null. |
| `notes` | The plan's notes. |
| `location` | `{"code", "name", "short", "body"}` of the current place, or null. A parked ship's marker is named "Your parked <ship>" or "Your parked ship" (T215, as `dest` in Travel; the strip's `where` too, and "To your parked ..." in a sentence). |
| `crafts` | Since stage AC2a (ruling U125): the picked blueprints in a line each, `{"lines": [...], "more"}` (`views.now_crafts`, in a guard of its own), or null with no blueprint table or no picked blueprint the table has. At most `MAX_NOW_CRAFTS` = 2 lines, one a picked blueprint in the group's order: the name as the Crafting card words it, ": ", then every need in the recipe's order as "<what> <amount>" (the card's `what` and `amount`), a choice with " (a choice)" after it (`catalogs.CHOICE_WORDS`), joined by ", " in whole pieces within 160 characters, ", +N more" when pieces are left out. `more` counts the other picked blueprints the table has. `picked` is unchanged (U125). Drawn since stage AC3 part L: each line one line of Now's "Picked" block, after the ore and place lines, then "+N more" with `more` alone (above 0); with no ore or place picked the block holds them alone, with no "as of". |
| `health` | Since stage AC2b: while the state holds an injury (`State.health["injuries"]` not empty), the newest one in Combat's words, `"Severe injury: left arm, tier 2"` (`views.injury_words`, which Combat's `health` also calls: the two are the same text). Null otherwise, also while downed or dead with no injury (the strip says that), and after the med bed's line or a respawn, which clear the injuries. At most 125 characters. Made in a guard of its own: a fault costs this line only. Drawn since stage AC3 part L as Combat draws its own ("Health" and the text on up to two lines), a block right after Now's top row. |

**`tracked`, the contract the game tracks, and `where`, the stream's place** (stage BM of plan T1009, 2026-12-18;
`views.tracked_block`, `views._where_now`). Both exist only with a model from the stream; `contract` and `location`
above are the log's as before, whatever these say. `tracked` is drawn since stage B5 (`app.js` `trackedCard`), `where` since stage B7 (`whereBlock`). An example (invented):

```json
"tracked": {"wait": false, "stale": false, "revision": 3, "giver": "Invented Giver", "title": "Invented Contract",
            "objective": "Deliver 3/5 boxes to Invented Place", "progress": "2 of 5 done", "left": "14:32 left",
            "out": false, "same": false, "also": "The log's newest contract: Example Bounty Contract"},
"where": {"name": "Invented Outpost", "system": "Stanton system",
          "law": {"name": "Invented Law", "armistice": true, "crime": {"text": "CrimeStat 2", "tone": "warn"}}}
```

- `tracked` is null with nothing tracked, and with `telemetry.texts` false. `wait`: tracked, the details not here yet
  (the model's `waiting`): the texts, `progress` and `left` are null and the page shows `?`. Otherwise a null
  `giver` is "No giver", a null `objective` "No objective shown in the game", a null `title` `?`. `progress` is null
  at 0 of 0 and when a count is not known. `left` is `m:ss` under an hour, `h:mm:ss` from one; null with no limit
  and once the time is up, when `out` is true. It moves with the stream's frames, not with a clock of the page.
  `same`: the log's leading contract has this title (the log's cut to 60 as the model cuts the game's, then
  compared by `names.norm`); when it has not, `also` names it (null with no contract in the log). `stale`: the
  values are the last ones.
- `where.system` is the game's name for the system, which says "System" itself ("Pyro System"); " system" is put after
  it only when the name lacks the word (T1048). `where` is null while the stream is stale, when it names no place (fewer than two levels of hierarchy) and with
  `telemetry.texts` false: Now's place is then `location`. `law` is null with no jurisdiction and no mark;
  `armistice` and `crime` as the band's `law`, worded "CrimeStat 2".

```json
{"view": "now", "next": "Run B: mine Agricium and Beryl at CRU-L5",
 "steps": [{"text": "High-quality ore for two quantum drives", "state": "now"},
           {"text": "RMC for repairs aboard the carrier", "state": "later"},
           {"text": "Tungsten from ARC-L4", "state": "done"}],
 "timer": {"id": "plan:t1", "label": "Agricium and Tungsten", "where_short": "MIC-L1", "state": "running",
           "text": "Ready 10:24 PM", "ready_ms": 1795760640000, "started_ms": 1795750800000, "…": "…"},
 "materials": {"asof": "held as of 5:30 PM",
               "items": [{"name": "Tungsten", "held": "2.66", "need": "2.22", "unit": "SCU", "fill": 1.0,
                          "ok": true, "short": null, "note": "Covered", "min_quality": "600"},
                         {"name": "Agricium", "held": "1.9", "need": "5.52", "unit": "SCU", "fill": 0.344,
                          "ok": false, "short": "3.62", "note": "3.62 to go", "min_quality": "600"}],
               "first": "Agricium first: it is 3.62 SCU short."},
 "here": null, "contract": null, "notes": ["Free text shown on the Now view"], "location": null, "health": null,
 "crafts": {"lines": ["Example Drive: Agricium 4.28 SCU, Example Gem 3 pieces (a choice)"], "more": 0}}
```

### `travel`

| Key | Notes |
| --- | --- |
| `dest` | `{"short": "ARC-L4", "name", "code", "sub"}` (show `short` large, `name` below); `sub` such as `"ARC-L4 field · leg 1 of 3"`, or null. Null only when no target is known (a hand pick). A parked ship's marker (`UnattendedVehicleMarker_<id>`, T215) has `short` and `name` "Your parked Anvil Liberator" (the ship this session saw at the marker's id less one), else "Your parked ship". The marker's code, with its id, stays only in `code` and `place` fields (here, in the state's `location`, `places`, `quantum` and `jumps`, in the session summary and in `state.json`), which the page never prints. |
| `since_ms`, `since_text` | When the target was set; `clock_label` is the words for that clock ("Since the target was set": the log has no moment the drive spools). |
| `from` | The route's start as the game names it, or null. |
| `fuel` | The route's fuel estimate, worded, or null. |
| `obstructed` | True when the game said the destination is obstructed. |
| `run` | The current run's name, or null. |
| `legs` | `{"place", "why", "state", "gm"}` for every leg of the run; `gm` the distance in Gm, worded, or null. |
| `arrive` | What to do on arrival: the leg's own list, else what its view needs first. |
| `stops_there` | Since stage CG1a (ruling U104): `[{"kind", "text"}]`, at most 3 (`views.MAX_STOPS_THERE`), `[]` with none, made in a guard of its own. Over the open stops of the held cargo contracts whose place (grouped as Cargo's `manifest` groups them, by `names.find_place`) is the destination's place (`names.place` of the target): one line for the drop-offs, "1 drop-off here" or "2 drop-offs here: 20 SCU" (the SCU still to deliver there, each stop's total less its amount, never under 0, summed over the stops that have a figure, "at least" before it when a drop-off there is one `unsized` counts, "2 drop-offs here: at least 10 SCU"; no figure when none has one); one for the pickups, "2 pickups here", or "1 pickup here: Data Probe" for a single pickup with an item. Drop-offs first. A stop whose place text names no known place makes no line. |
| `goods_there` | Since stage CG1b (ruling U109): `[{"kind", "what", "why", "text"}]`, at most 6 (`views.MAX_GOODS_THERE`), `[]` with none, made in a guard of its own. At the destination's place (`names.place` of the target; `[]` when it is not known): for the open buy's commodity (`state.bought`, `why` "bought") a line `kind` "buys" when a terminal there pays for it, "Buys Titanium at 9,400 (Nov 26)" (T277's words); then for each picked good showing (`picks.goods.showing` "picks", in the picked order, `why` "picked", the bought one not again) that line, and `kind` "sells" when a terminal there sells it, "Sells Titanium at 7,100 (Dec 2)". The figures are the place's own in `RefData.goods_prices`' `at` (its highest counted sell, its lowest counted buy), each dated by its own row (`sell_date`, `buy_date`), so a figure counts only as the goods table counts one (finite, above 0, a day "YYYY-MM-DD"); an undated row gives no line. `what` at most 60 characters, `text` at most 160. |
| `run_there` | Plan T943 stage TD3 (R-M6): `{"text": "Pinned run: buy 64 SCU Tin there"}` while the destination's place (`names.place` of the target) is the place of the step of Cargo's `run` whose `state` is "now" (its `place` through `names.find_place`); null otherwise, with no pinned run, and while the trade desk is off. Made in a guard of its own (`views._run_there`). `text` at most 160 characters. |
| `timer` | The soonest running timer, or null (the mockup's timer line). |
| `controls` | The travel controls. |

**`qt`, the quantum drive** (stage BM of plan T1009, 2026-12-18; `views._qt`). It exists only with
a model from the stream; `dest` and the clock above are the log's as before. Drawn since stage B3 (2026-12-18). Null when
not seated or the ship has no quantum drive. An example (invented):

```json
"qt": {"state": "traveling", "word": "Traveling", "busy": true, "stale": false, "dest": "Invented Station",
       "spool": null, "calibration": null, "eta": "5:12", "distance": "41.2 Gm", "note": null}
```

- `state` "off", "idle", "aligning", "traveling", "cooldown" or null; `word` "Off", "Jump starting" (aligning, the
  moment between the key and the jump), "Traveling", "Cooling down" or "?", and while idle "Idle" or, in NAV, the ratios'
  word (T1048; the drive spools and calibrates while idle and cooling down): "Spooling" with the spool between 0 and 1,
  else "Calibrating" with the calibration between, else "Ready" with both at 1, else "Spooled" with the spool at 1.
  `busy` (the page's accent): spooling or calibrating while idle, aligning, traveling. `dest`, the game's name for the
  target (null when it sends none), only while aligning or traveling. `stale`: the values are the last ones.
- `spool` and `calibration`, `{"text": "64%", "fill": 0.64}`, both while either is between 0 and 1 in NAV, never while
  aligning or traveling; else both null (one not known: `text` null and `fill` 0).
- `eta` and `distance` only while traveling: CIG's own texts; "?" when the number came without one; with neither
  number both are null and `note` is "no time or distance for this target". Nothing here formats a time or a distance.

```json
{"view": "travel",
 "dest": {"short": "ARC-L4", "name": "ARC-L4 Faint Glen Station", "code": "LOC_RR_S3_L4",
          "sub": "ARC-L4 field · leg 1 of 3"},
 "since_ms": 1795735144767, "since_text": "since 3:19 PM", "clock_label": "Since the target was set",
 "from": "New Babbage", "fuel": "153,453", "obstructed": false, "run": "Run A",
 "legs": [{"place": "ARC-L4 field", "why": "Mine Tungsten", "state": "now", "gm": null},
          {"place": "MIC-L2", "why": null, "state": "later", "gm": null},
          {"place": "New Babbage", "why": "Haul the lots home", "state": "later", "gm": null}],
 "arrive": ["Turn the mode knob to Mining (knob detent 4).", "Tungsten reads 11,610.", "Take rocks at 600 and up."],
 "timer": {"label": "Tungsten", "where_short": "MIC-L2", "state": "running", "ready_ms": 1795738800000, "…": "…"},
 "controls": {"mode": "travel", "title": "Travel", "items": [{"where": "NAV key", "what": "Master mode SCM / NAV", "status": null}, "…"]}}
```

### `mining`

| Key | Notes |
| --- | --- |
| `where` | `"CRU L5, Crusader · plan: Run B"`, or null. |
| `spot`, `spot_known` | The ore table's spot key and whether it knows it. The page draws neither: what `spot_known` false means for the user reaches the page as `scan_note` (below), which it draws (T142). |
| `ores_from` | `"plan"` (the run's targets), `"picks"` (the picked ores, stage P3), `"spot"` (nothing picked and no plan names targets: every ore of this spot, the rarest tier first, with no take or skip figures; "Without a plan" above), or null (no ores to show). |
| `ores` | One per target ore: `name`, `known` (false: not in the ore table), `tier_text` (`"Uncommon · 28% of rocks here"`, `"Rare · not in this spot's rock mix"`, or null for an ore the table does not know at a spot it does not know), `take` (`"600+"`) and `skip` (`"600"`), either null, and `reads`: `{"rocks", "rocks_text", "scan", "chance", "chance_text", "top"}` per cluster size, the most likely first (`top`). The scan figures are the largest type on the screen. |
| `goal` | A materials block for the target ores, or null. |
| `alike` | One sentence about look-alikes at this spot, or null. The page draws it only when `scan` and `scan_note` are both null (a model from an older service has neither). |
| `scan` | The scan readings list: `{"title", "groups", "more", "foot"}`, or null when the spot is not in the ore table or has no ship rocks. `title` is `"Readings at CRU L5"` (at most 80 characters). `groups`: at most 4 `{"label", "rows"}`; `label` is null, or `"Surface"` and `"Asteroids"` at a spot that is two places (Yela, Terminus). A row is `{"scan": "7,080", "name": "Beryl", "count": "×2", "target", "near"}`, one per ore and cluster size, ascending by number, with a `×1` row for a rock that does not always cluster (`alone` in ores.json); `target`: the view shows plan targets (`ores_from` "plan") and the row's ore is one (in any letter case); `near`: not a target, and a target row of the same group lists this reading as a look-alike here (a target row is never `near`). `pairs`: two plan targets that read within 1% of each other in a group, as `"Gold, Bexalite"` (the lower reading first; at most 3; `[]` on Salvage): both keep the target's mark and the page's key says "Gold, Bexalite within 1%" in place of "none within 1%" (the user's choice, 2026-12-01). At most `MAX_SCAN_ROWS` = 40 rows over all groups, the first in the list's order; `more` counts the rest. `foot`: what else reads here and is not a ship rock (`"Not ship rocks: salvage reads in 2,000s (…), 1,700 a derelict."`, from salvage.json and the spot's hand and ROC rocks), or null; at most 240 characters, cut at a whole part. The list, its foot and `salvage.scan` are each made in a guard of their own: a fault costs that part, not the view. |
| `scan_note` | `"Spot not in the ore table: no list of readings, and look-alikes are unknown."` when the spot is not known and the view has ores to show, or `"The ore table is missing: no list of readings, and look-alikes are unknown."` when ores.json is missing or not JSON (the plan's targets still show); the page writes the caption "Readings here" before it. Else null. |
| `refine` | `{"method", "rows": [{"ore", "at", "bonus", "positive", "date"}]}`, or null. The bonus is crowd-reported: show its date. |
| `contract` | A mining contract, or null. |
| `controls` | Mining mode. |

```json
{"view": "mining", "where": "CRU L5, Crusader · plan: Run B", "spot": "cru-l5-field", "spot_known": true,
 "ores_from": "plan",
 "ores": [{"name": "Agricium", "known": true, "tier_text": "Uncommon · 28% of rocks here", "take": "600+", "skip": "600",
           "reads": [{"rocks": 3, "rocks_text": "3 rocks", "scan": "11,655", "chance": 0.6, "chance_text": "60%", "top": true},
                     {"rocks": 4, "rocks_text": "4 rocks", "scan": "15,540", "chance": 0.3, "chance_text": "30%", "top": false},
                     {"rocks": 5, "rocks_text": "5 rocks", "scan": "19,425", "chance": 0.1, "chance_text": "10%", "top": false}]},
          {"name": "Beryl", "known": true, "tier_text": "Rare · 18% of rocks here", "take": "700+", "skip": "700", "reads": ["…"]}],
 "goal": {"asof": "held as of Nov 26, 5:30 PM", "items": ["…"], "first": "Agricium first: it is 3.62 SCU short."},
 "alike": "None within 1% at CRU L5.",
 "scan": {"title": "Readings at CRU L5",
          "groups": [{"label": null, "rows": [{"scan": "7,080", "name": "Beryl", "count": "×2", "target": true, "near": false},
                                              {"scan": "16,960", "name": "Copper", "count": "×4", "target": false, "near": false}, "…"]}],
          "more": 0, "pairs": [],
          "foot": "Not ship rocks: salvage reads in 2,000s (2,000, 4,000 or 6,000 is 1, 2 or 3 hull pieces, up to 30,000 a scrap field), 1,700 a derelict."},
 "scan_note": null,
 "refine": {"method": "Pyrometric Chromalysis",
            "rows": [{"ore": "Agricium", "at": "MIC-L1 Shallow Frontier Station", "bonus": "+8%", "positive": true, "date": "2026-10-19"},
                     {"ore": "Beryl", "at": "CRU-L1 Ambitious Dream Station", "bonus": "+7%", "positive": true, "date": "2026-11-17"}]},
 "contract": null,
 "controls": {"mode": "mining", "title": "Mining mode · knob detent 4",
              "items": [{"where": "FLAPS lever", "what": "Mining laser power", "status": "flown"}, "…"]}}
```

### `salvage`

| Key | Notes |
| --- | --- |
| `where` | The leg's place or the current place, or null. |
| `goal` | `{"title": "RMC for repairs", "held", "need", "unit", "fill", "sub"}` from the run's salvage goal, or null. The log cannot see what is scraped: held is the plan's. |
| `hold` | `{"title": "RSI Salvation hold", "scu", "sub"}` from the ship's cargo grid, or null (no ship, or no grid figure). The grid figure is `facts.ship_info`'s `cargo_scu` when it is a finite number above 0 (not a bool), as Cargo's `grid` reads it; any other value (a text, NaN, 0, a negative, an infinity) counts as no grid figure, and costs the hold only, not the view (T537, a guard of its own). |
| `next` | The plan's next step for the salvage, or null. |
| `scan` | The salvage readings list, in the Mining list's shape (`{"title", "groups", "more", "foot"}`, one group with a null label; `target` and `near` false on every row), from salvage.json at the spot found as Mining finds its own: `"Scan readings at ARC L4"` (or `"Scan readings here"` when the table gives the spot no name) with what the records place there, or `"Scan readings · any field"` with every preset's (no spot, or one with no salvage placed). Rows: `"Derelict · 890"` with no count; `"Hull piece"` `"×1"`; `"Hull pieces"` `"×2"`; `"6,000+"` `"Scrap field, up to 30,000"` `"×3 to ×15"`. Two rows of one number: the derelict first. `foot`: `"Every hull piece and scrap piece reads 2,000: reading ÷ 2,000 = pieces."` when they share one value, and `"A lone 1,700 can also be a cargo container."` when the table has the containers' value. Null when salvage.json is missing, not JSON, of another shape, or holds no reading. |
| `contract` | A salvage contract, or null. |
| `sell` | `{"title", "rows": [{"what", "note", "price"}], "foot"}`, or null without a sell point. `price` is null without `prices.json`; `foot` names the source and date, null when no price was found. |
| `controls` | Salvage mode. |

```json
{"view": "salvage", "where": "CRU-L4 Shallow Fields Station",
 "goal": {"title": "RMC for repairs", "held": "4.5", "need": "12", "unit": "SCU", "fill": 0.375,
          "sub": "Held as of Nov 26, 5:30 PM · 7.5 SCU to go"},
 "hold": {"title": "RSI Salvation hold", "scu": "6", "sub": "About 2 full holds to go"},
 "next": "Scrape the hull, then use the fracture field.",
 "scan": {"title": "Scan readings at CRU L4",
          "groups": [{"label": null, "rows": [{"scan": "2,000", "name": "Derelict · Redeemer", "count": null, "target": false, "near": false},
                                              {"scan": "2,000", "name": "Hull piece", "count": "×1", "target": false, "near": false}, "…"]}],
          "more": 0, "foot": "Every hull piece and scrap piece reads 2,000: reading ÷ 2,000 = pieces. A lone 1,700 can also be a cargo container."},
 "contract": null,
 "sell": {"title": "Sell at CRU-L1 Ambitious Dream Station",
          "rows": [{"what": "RMC", "note": "keep for repairs", "price": "9,750"},
                   {"what": "Construction Materials", "note": "sell", "price": "2,480"}],
          "foot": "aUEC per SCU · UEX, Nov 26"},
 "controls": {"mode": "salvage", "title": "Salvage mode · knob detent 5", "items": ["…"]}}
```

### `combat`, in a ship

| Key | Notes |
| --- | --- |
| `on_foot` | false here. |
| `downed` | True when downed or dead (the red alert is on top; draw the mockup's `#downed`). |
| `where` | `"Pilot seat · Origin M80"`, or `"No ship · Origin M80 destroyed 8:21 PM"` after a loss. |
| `ship` | `{"name", "note", "fit"}`; `note` from the plan's combat block, such as `"Trigger: S5 pair · stage 2: S4 pair"`, or null. `fit` (stage CB1, ruling U90): the class's stock fit from `ships.json`'s `fit` (`RefData.stock_fit`), worded: `{"guns": "2x S5, 2x S4", "missiles": "4 racks", "shields": "2x S2", "from": "stock, from the game's records"}`, the mounts in the table's order. The class is the one the vehicle's `ship_info` found (by its class, or by a fleet ship's channel name), else the state's `ship.class`. An empty `guns` reads "turrets only" when the class's turrets hold guns or unlisted mounts, else "none"; `missiles` counts the racks together ("1 rack", "4 racks"), and an empty one reads "turrets only" when the turrets hold racks, else "none"; `shields` "none" for none, a size as the record gives it ("1x S0"). Null with no class, a class the table lacks or keeps no fit for, a fit of another shape, or a lookup that raised. What is fitted now is not known. |
| `tally` | `{"destroyed", "crippled", "lost", "downed", "kills_verified", "recent"}`: integers for this session. `kills_verified` is false: the user's kills are read from the killer's id, which no log has shown yet (not drawn since T221; until then a ring after "Destroyed"). `recent` (stage CB1, ruling U90): at most 3 rows `{"what", "ship", "text", "tone"}`, the newest first, from `State.tally_recent(3)`: `what` "Destroyed" or "Crippled" (a vehicle the user destroyed or crippled, at the highest level it reached) or "Lost" (a ship of the user's), `ship` its class in the state's one name rule (`State._class_word`: the log's class, not an encounter's), `text` the time ("4:41 PM", or "Dec 7, 4:41 PM" on another day), `tone` "bad" for "Lost", else null; `[]` with none, null when the lookup raised. |
| `contract` | A combat contract, or null: a fight needs no contract. |
| `brief` | Stage CB1 (rulings U85 to U88): what the game's records hold about the contract the view shows, beside its block (the block's own `brief` is TR1's one-line brief and does not change); null with no contract, no brief row, or a lookup that raised. `{"caption": "From the game's records", "group", "expect", "expect_more", "site", "marks", "harm"}`. **`group`**: `{"text": "Not soloable", "tone": "warn"}` when the block's `brief.group` is not null (its word, read from it), else null. **`expect`**: lines `{"kind", "name", "text", "tone"}` in this order: `waves` ("1 wave", "3 waves"), `escape` ("The target can escape"; no figure: its unit is in no record), one `group` line per kept encounter group in the records' order (`name` the group's name in tag words, `catalogs.tag_words`, the record's own also where it names a ship, null when empty; `text` the parts that exist joined by ", ": "1 ship" / "4 ships" / "2 to 4 ships", up to 3 factions A to Z then "+N more", each by the game's own name where it has one, else in tag words (`catalogs.faction_words`, `FACTION_NAMES`: "XenoThreat", "Headhunters", "Nine Tails"; CB1 fix 2, the user's choice), the classes' span in `pickgroups.TIER_WORDS` ("Very easy to Easy", "Hard"; a class word that table lacks in tag words, "End Game"), "pilot 80" / "pilot 40 to 60"; a group with no part, or whose ships are [0, 0], is left out), `people` ("Up to 18 people: Example Gang"; ", 12 at once" after the count only when `at_once` is below `most`; "Up to 1 person"; "? people" with no `most`, a known `at_once` still after it; no ": ..." without factions), `partial` ("Partial pay for partial work"); at most 10 (`views.MAX_EXPECT`); `tone` null on every line. No ship class and no time figure is ever named. **`expect_more`**: the encounter's `groups_more` (0 with none), plus any group line past the bound (no table of this build makes one). **`site`** (on foot; null where the block's `brief.site` is null): the block's three words, from the same lookup and wording (`views._site_lookup`, `views._site_words`), with `where_tone` ("warn" when the lookup's `where` is in `views.WHERE_WARN`, today "indoors" alone, and since CB1 fix 2 also when `views.SITE_WHERE` does not word it, the word "?": the user's choice of Dec 8, "make site '?' louder", the one "?" line toned, an exception to U87's "no '?' line is toned"; a `where` of "mixed", the word "Partly indoors", is never toned: the user's choice of CB-D's design, Dec 8, stage MIX) and `own_tone` ("warn" when its `own_people` and its `own_not_hostile` are both true, the one pair not worded "?": the own line's "?" is not toned), read from the lookup's answer, never from the words. **`marks`**: `{"text", "tone"}` or null: "Targets are marked from the start", "Targets are marked from the start; enemies when 34% are left", "Targets are not marked from the start", "Enemies are marked when 34% are left" (a percent with no `from_start`, or with it false). **`harm`**: a list: "Allies at the site: do not harm", then "Civilians at the site: do not harm", one `{"text", "tone"}` for each do-not-harm flag that is true; a false or null flag words nothing. **Tones** (`views.COMBAT_WARN`, the user's answer of 2026-12-08 and the lead's rulings, ruling U87): on a contract whose `setting` is "foot", `site.where_tone`, `site.own_tone`, `marks` (its last two forms) and each `harm` line and `group` carry "warn" (`group` on foot only since CB1 fix 2, the user's choice of Dec 8; it was any contract). A contract of another setting sends the same lines with `tone` null. |
| `after`, `after_more` | Stage CB1 (ruling U89): while Combat shows no contract, a card for each picked contract family (`picks.contracts.items`) whose family's `view` is combat, those whose record setting fits the view first ("foot" while `on_foot`, else "ship"), then the rest, each in the picked order; at most 3 (`views.MAX_AFTER`), `after_more` the rest. `[]` and 0 while a contract shows, with no picks block, or with the brief table missing. A card is `catalogs.family_card(ref, key, up_to)` called with the pick's tier key ("The brief table's lookups" below), with five keys added: `up_to`, the pick's `up_to_word` ("up to Hard") or null; and only on a family whose setting is "foot" (the group too since CB1 fix 2, the user's choice of Dec 8), `group_tone` ("warn" when `group` is "all" or "some"), `site_tone` ("warn" when `site.indoors` is "all" or "some", `views.CARD_INDOORS_WARN`, or when `site.mixed` is in `views.CARD_PARTLY_WARN`, which is empty: a family partly indoors at its sites is not toned, the user's choice of Dec 8, stage MIX), `site_own_tone` (`site.own_not_hostile` "all" or "some") and `harm_tone` (a `harm` not null); else null, never on "?". A card that raises or is null is passed over and not counted. |
| `after_est_from` | Stage CB1: "SCMDB, Dec 5", the estimates' source and day (the function the block's `est_from` uses), when a card in `after` has `pay_from` "estimate"; else null, and null when the source cannot be read. |
| `law` | A law block, with one key more on Combat only (stage CB1, ruling U90): `crime`, the newest of the user's own crimes (a `state.law` row of kind "crime"; the list starts again at each game launch and keeps its newest 100 rows): `{"name": "Homicide", "text": "Felony", "felony": true, "when": "4:44 PM"}`. `felony` from `RefData.infraction` (true, false, or null where the record leaves it unset or lacks the crime), `text` "Felony", "Misdemeanor" or null by it. The state's stand-in for a crime its notice did not name reads `name` "A crime", `text` and `felony` null, `when` kept. Null with no crime row, or when the lookup raised. No `lifetime`: its unit is in no record. |
| `health` | `"Severe injury: torso, tier 1"`, `"Downed"`, `"Dead"`, or null. |
| `controls` | Combat (guns) mode. |
| `telemetry` | `{"decoys": "31", "noise": "4"}`: the countermeasures left, from the stream, when its model is fresh and has a ship part (each null when not sent); null otherwise (no stream, a stale model, on foot), and then no countermeasure figures are drawn. |
| `ship_left` | null here. |

**`tracked`** (stage BM of plan T1009, 2026-12-18): the contract the game tracks, the same object as Now's ("`now`"),
only with a model from the stream; `contract` above is unchanged beside it. Drawn since stage B5 (`app.js` `trackedCard`).

```json
{"view": "combat", "on_foot": false, "downed": false, "where": "Pilot seat · Origin M80",
 "ship": {"name": "Origin M80", "note": null,
          "fit": {"guns": "2x S5, 2x S4", "missiles": "4 racks", "shields": "2x S2",
                  "from": "stock, from the game's records"}},
 "tally": {"destroyed": 2, "crippled": 0, "lost": 1, "downed": 0, "kills_verified": false,
           "recent": [{"what": "Lost", "ship": "Origin M80", "text": "4:52 PM", "tone": "bad"},
                      {"what": "Destroyed", "ship": "Example Fighter", "text": "4:41 PM", "tone": null}]},
 "contract": {"title": "Terrorist Rel Hosk to be Neutralized", "giver": "InterSec Defense Solutions",
              "kind": "combat", "kind_name": "Mercenary", "setting": "ship", "status": "active", "reward": null,
              "objectives": [{"text": "Neutralize Rel Hosk", "state": "now", "optional": false, "stop": null}],
              "count": null, "current": "Neutralize Rel Hosk", "…": "…"},
 "brief": {"caption": "From the game's records", "group": {"text": "Not soloable", "tone": "warn"},
           "expect": [{"kind": "waves", "name": null, "text": "3 waves", "tone": null},
                      {"kind": "group", "name": "Target",
                       "text": "1 ship, Criminal, Very easy to Easy, pilot 40 to 60", "tone": null},
                      {"kind": "partial", "name": null, "text": "Partial pay for partial work", "tone": null}],
           "expect_more": 0, "site": null,
           "marks": {"text": "Targets are not marked from the start", "tone": null}, "harm": []},
 "after": [], "after_more": 0, "after_est_from": null,
 "law": {"jurisdiction": "UEE jurisdiction", "marks": [{"on": true, "icon": "eye", "text": "Monitored space"}],
         "crime": {"name": "Homicide", "text": "Felony", "felony": true, "when": "4:44 PM"}},
 "ship_left": null, "health": null,
 "controls": {"mode": "combat", "title": "Combat, guns mode · knob detent 1", "items": ["…"]}, "telemetry": null}
```

### `combat`, on foot

The same model with `on_foot` true: `ship`, `tally` and `controls` are null (the rig is not in
use on foot), and `ship_left` says where the ship was left: `{"name", "where", "when"}`, `where`
null when the log named no place. The log records no kills on foot: show no tally. `brief`, `after`,
`after_more`, `after_est_from`, `law.crime` and (stage BM, with a model from the stream only) `tracked` are as in a
ship. On an on-foot contract `brief.site`
is filled, `expect` holds the people line, and the cautions are toned; with no contract the cards of
on-foot families come first. A card of an on-foot family (invented values):

```json
{"key": "example-security/eliminate-all/foot/lawful", "giver": "Example Security", "shape": "Eliminate all",
 "setting": "On foot", "law": "Lawful", "unlawful": false, "up_to": "up to Hard", "contracts": "41",
 "needs": "Needs Trainee", "solo": "Manageable alone", "group": "some", "group_text": "5 of 41 not soloable",
 "group_tone": "warn", "risk": "Player could die", "rep": "+25 to +250", "pay": "est. 12,000 to 45,000 aUEC",
 "pay_from": "estimate", "blueprints": "2 pools, 25 to 100%", "systems": "Nyx, Stanton",
 "offered": "Nyx; Stanton 1 (Hurston)", "marks": "At 34% left", "encounter": "People: up to 18, Example Gang",
 "site": {"sites": "37", "indoors": "some", "mixed": "some", "open": "?", "own_not_hostile": "some", "no_list": null,
          "text": "Indoors at 5, partly at 3 of 37 sites",
          "own_text": "The site's own people are not hostile by default at 22 of 37 sites"},
 "site_tone": "warn", "site_own_tone": "warn", "harm": "Allies: do not harm on some", "harm_tone": "warn"}
```

```json
{"view": "combat", "on_foot": true, "downed": false, "where": "On foot", "ship": null, "tally": null,
 "contract": {"title": "Defend Ruin Station from Outlaws", "giver": "Citizens for Prosperity", "setting": "foot",
              "objectives": [{"text": "Draw out Kade Ross by eliminating enough hostile forces", "state": "done"},
                             {"text": "Neutralize Kade Ross", "state": "now"}],
              "count": "Objective 2 of 2", "…": "…"},
 "brief": {"caption": "From the game's records", "group": null,
           "expect": [{"kind": "people", "name": null, "text": "Up to 18 people: Example Gang", "tone": null}],
           "expect_more": 0,
           "site": {"where": "Indoors", "where_tone": "warn",
                    "own": "The site's own people are not hostile by default", "own_tone": "warn",
                    "candidates": "12 sites"},
           "marks": {"text": "Enemies are marked when 34% are left", "tone": "warn"},
           "harm": [{"text": "Allies at the site: do not harm", "tone": "warn"}]},
 "after": [], "after_more": 0, "after_est_from": null,
 "law": {"jurisdiction": null, "marks": [{"on": true, "icon": "eye", "text": "Monitored space"}], "crime": null},
 "ship_left": {"name": "Origin M80", "where": null, "when": "8:31 PM"},
 "health": "Moderate injury: left arm, tier 2", "controls": null, "telemetry": null}
```

### `cargo`

| Key | Notes |
| --- | --- |
| `head` | `"Hauling Quartz · 2 stops"`, `"Courier · 2 stops"`, `"Trade run"`, or null. |
| `this_stop` | `{"big", "unit", "kind", "here", "sub", "verified"}`: the current stop, `big` the SCU left to move (`"8"` with `unit` `"SCU off"` or `"SCU on"`) or the item for a courier (`"Data Probe"` with `"to pick up"` or `"to drop off"`); `here` true when the user is at it; null with no stop. `verified` as a stop's (not drawn since T221). |
| `contract_total` | `{"big": "24", "unit": "SCU", "sub": "in 2 stops"}`, or for a courier `{"big": "2", "unit": "stops", "sub": "1 pickup, 1 drop-off"}`, or null. |
| `grid` | `{"title": "Drake Golem OX grid", "big": "64", "unit": "SCU", "sub"}` with `sub` `"room to spare"`, `"exactly full"`, `"8 SCU more than the grid"` or `"cargo grid"`; null without a grid figure. The grid figure is `facts.ship_info`'s `cargo_scu` when it is a finite number above 0 (not a bool); any other value (a text, NaN, 0, a negative, an infinity) counts as no grid figure, and costs `grid` only, not the rest of Cargo (T537, a guard of its own). |
| `next` | The plan's next step: the current leg's `do` (`"Haul the lots home"`), as Salvage sends it, or null (no plan, no current leg, or a leg with no `do`). The page leads with it when no stop is under way. |
| `keys` | A list of one controls item, for landing and loading requests at a stop, or null. |
| `contract` | A cargo contract, or null. |
| `stops` | `{"kind", "index", "place", "item", "scu", "boxes", "delivered", "state", "verified"}`, pickups first. A haul logs no pickups. |
| `trade` | `{"bought", "sell"}`, two sentences or nulls, from this session's last commodity purchase and the plan's trade, or null. |
| `earned` | `{"big": "+46,250", "unit": "aUEC"}`: sales and pay the log shows this session, or null when none. |
| `controls` | Landing and loading. |
| `unverified` | Sentences for a view that leans on a shape no log has shown yet (a haul). Not drawn on Cargo since T221 (`DECISIONS.md` VW-10); Selling's (`selling`, below) is. |
| `manifest` | Since stage CG1a (ruling U100): the stops of every held cargo contract by place, their total, what is still to deliver, the seated ship's grid against it, and the counts the log leaves open. Null when no active contract has the view `cargo`. Described below. |
| `brief` | Since stage CG1a (ruling U101): the shown contract's haul from its record, `{"caption", "lines", "line", "orders", "orders_more", "orders_line"}`, or null. A key of its own beside `contract`: the block's `brief` (stage TR1) is not this one. Described below. |
| `pickup` | Since stage CG1a (ruling U102): `{"text": "Pickup: ?"}` when Cargo shows a contract none of whose logged stops (withdrawn ones apart) is a pickup; null with no contract or a pickup logged. |

**`tracked`** (stage BM of plan T1009, 2026-12-18): the contract the game tracks, the same object as Now's ("`now`"),
only with a model from the stream; `contract`, `stops` and the rest are the log's as before. Drawn since stage B5 (`app.js` `trackedCard`).

No figure for what is aboard: the log cannot see cargo. No key of stage CG1a says what
is aboard, and none of its words is "aboard", "loaded" or "held". Every key before the stage keeps its
value in every state (ruling U98): `grid`, `stops`, `contract_total` and `this_stop` are the shown
contract's, as before; the manifest carries its own `grid`.

**`manifest`** (`views._manifest`, made in a guard of its own: a fault costs this key only):

- `contracts`: the number of held cargo contracts (`_held_order`, those whose `view` is `cargo`).
- `places`: `[{"place", "here", "stops"}]`. A stop is one objective with a stop whose state is not
  withdrawn, never merged: two drop-offs of one haul at one place are two rows. A place is grouped by
  `names.find_place` of the stop's place text, else by the text's `norm`; a stop with no place text is
  in one group whose `place` is null. `place` is the group's first stop's own text (at most 60
  characters); `here` is true exactly when the group is a found place equal to the user's place. Order:
  the place the user is at; the place of the stop `this_stop` is made from; the others as first met
  going through the contracts in order; a place with no open stop goes after every place that has one.
  Inside a place: pickups, then drop-offs, each by contract, then by the objective order.
- A stop row: `{"kind", "what", "scu", "done", "text", "contract", "state"}`. `what` is the stop's
  commodity, else its item, else null. `scu` and `done` are its total and its amount in words when it
  is counted in SCU, else null. `text`: "Titanium 0 of 12 SCU", "0 of 12 boxes" ("0 of 1 box"), or a
  courier's item ("Data Probe"); null with none. `contract` is the contract's place in the tracker's
  order from 1 (its block's `n`). `state` is one of four words: "now" (the stop `this_stop` is made
  from), "open" (any other stop still to do), "done", "failed".
- Bounds: `views.MAX_MANIFEST_STOPS` (16) rows over all places and `views.MAX_MANIFEST_PLACES` (8)
  places. Past either, done stops leave first, the last in the order first; then stops from the end;
  a place left with no stop leaves. `more` counts the stops left out. Every count, `total` and `left`
  are over all stops, cut or not.
- The counts: `no_stops` (held cargo contracts with no stop logged), `short` (those whose record's
  `haul.drops` is above the number of their drop-off stops; 0 with no record, and 0 when the record
  lookup fails), `unsized` (those with an open drop-off whose size in SCU nobody knows: one counted in
  boxes, or one with no unit and no item, whose objective text matched none of the state's stop shapes
  so that only its id says drop-off; a courier's item stop is not one),
  `no_pickup` (those with no pickup stop). `notes`: one line `{"kind", "text"}` for each count above 0,
  in that order, `[]` with none: "1 contract has no stop in the log yet", "2 contracts show fewer drops
  in the log than their records give", "1 contract has a drop-off whose SCU is not known" ("2 contracts
  have drop-offs whose SCU is not known"),
  "2 contracts have no pickup in the log". The page prints these and words no count.
- `total`: the sum over every drop-off stop counted in SCU, the hauls' whole size:
  `{"scu": "58", "at_least": false, "text": "58 SCU"}`. `at_least` is true exactly when `no_stops`,
  `short` or `unsized` is above 0 ("at least 58 SCU"). With no SCU figure at all: `{"scu": null,
  "at_least": true, "text": "?"}` when `at_least`, null otherwise.
- `left` (ruling U115): what is still to deliver, the sum over the drop-off stops counted in SCU whose
  `state` is "now" or "open" of the total less the amount, never under 0: `{"scu": "46", "at_least":
  false, "text": "46 SCU still to deliver"}`, "at least ..." exactly when the total is; `scu` null and
  `text` "?" where the total's are; null where `total` is. At the accept it equals `total`.
- `grid`: null when the seated ship has no grid figure (as the top-level `grid`: a `cargo_scu` that
  is not a finite number above 0 counts as none, and costs `manifest.grid` only, T537). Else
  `{"title": "Drake Golem OX grid", "big": "64", "unit": "SCU", "sub", "fits", "tone"}`, comparing the
  grid `g` with `need`, `left`'s sum (none when `left` is null or has no figure):

  | `need` | `at_least` | `sub` | `fits` |
  | --- | --- | --- | --- |
  | none | false | "cargo grid" | null |
  | none, or not above `g` | true | "?" | null |
  | above `g` | true | "at least N SCU more than the grid" | false |
  | under `g` | false | "room to spare" | true |
  | equal to `g` | false | "exactly full" | true |
  | above `g` | false | "N SCU more than the grid" | false |

  `tone` is "warn" exactly when `fits` is false and `"grid"` is a key of `views.CARGO_WARN`, else null.
- **`views.CARGO_WARN`** (ruling U103; the user's answer of Dec 9, "over the grid only"): Cargo's
  table of tones, shaped as `COMBAT_WARN` (a fact's key and the records' setting words it is toned on,
  None for any setting), read through `views._cargo_warn`. It holds one key, `"grid"` (None): what is
  still to deliver is more than the grid. A key taken out is a fact never toned; "?" never carries a
  tone.

**`brief`** (`views._cargo_brief`, its own guard): for the contract Cargo shows, from its record
(`RefData.brief`'s `contract` row); null with no contract, a contract whose `internal` is not a text,
no row, or a row that gives no line and no order. Nothing is read from a contract's name, and
nothing about time: no `window` key (the block's `time` says "Delivery window: ?"), and neither
`deadline` nor `expected` reaches a text.

- `caption`: `views.BRIEF_CAPTION`.
- `lines`, each `{"kind", "text", "tone": null}`, in this order, each left out when its source is
  null or of another type: `route` (the record's word), `grade` (the record's word, "ExtraSmall" read
  "Extra small", at most 20 characters), `box` ("boxes up to 32 SCU", from `haul.max_box_scu` above
  0), `drops` ("1 drop", "2 drops"), `pickups` ("3 pickups", only from 2), `partial` ("partial pay
  from 26%": the least first figure of the row's `partial_pay` rows).
- `line`: the lines' texts joined by " · ", whole pieces only, at most 160 characters; null with no line.
- `orders`: `[{"what", "text", "box"}]`, one per order of `haul.orders` in the record's order. An SCU
  order reads "48 SCU or more" (no most), "24 SCU" (least and most equal), "8 to 24 SCU", with `box`
  "boxes up to 16 SCU" or null. An item order reads "1 item", "3 items" (least and most equal, or no
  most) or "1 to 3 items", `box` null. An order with a `what` and no usable figure keeps `text` null;
  one with neither is left out. `orders_more`: the record's count of orders it did not keep.
- `orders_line`: "Titanium 48 SCU or more, Hydrogen 8 to 24 SCU" (an order with no `what` gives its
  text alone, one with no `text` its `what` alone), whole pieces, at most 160 characters, then
  ", +N more" counting what was left out and `orders_more`; null with no order.

```json
"manifest": {"contracts": 2,
  "places": [{"place": "Example Station", "here": true,
              "stops": [{"kind": "dropoff", "what": "Titanium", "scu": "12", "done": "0",
                         "text": "Titanium 0 of 12 SCU", "contract": 1, "state": "now"}]},
             {"place": "Example Mining Outpost", "here": false,
              "stops": [{"kind": "pickup", "what": "Data Probe", "scu": null, "done": null,
                         "text": "Data Probe", "contract": 2, "state": "done"}]}],
  "total": {"scu": "12", "at_least": false, "text": "12 SCU"},
  "left": {"scu": "12", "at_least": false, "text": "12 SCU still to deliver"},
  "grid": {"title": "Drake Golem OX grid", "big": "64", "unit": "SCU", "sub": "room to spare", "fits": true, "tone": null},
  "no_stops": 0, "short": 0, "unsized": 0, "no_pickup": 1,
  "notes": [{"kind": "no_pickup", "text": "1 contract has no pickup in the log"}], "more": 0},
"brief": {"caption": "From the game's records",
  "lines": [{"kind": "route", "text": "Interstellar", "tone": null}, {"kind": "drops", "text": "1 drop", "tone": null}],
  "line": "Interstellar · 1 drop",
  "orders": [{"what": "Titanium", "text": "12 SCU", "box": "boxes up to 4 SCU"}], "orders_more": 0,
  "orders_line": "Titanium 12 SCU"},
"pickup": {"text": "Pickup: ?"}
```

```json
{"view": "cargo", "head": "Hauling Quartz · 2 stops",
 "this_stop": {"big": "8", "unit": "SCU off", "kind": "dropoff", "here": false, "sub": "Quartz, at Orison", "verified": false},
 "contract_total": {"big": "24", "unit": "SCU", "sub": "in 2 stops"},
 "grid": {"title": "Drake Golem OX grid", "big": "64", "unit": "SCU", "sub": "room to spare"},
 "next": null,
 "keys": [{"where": "ALT key (tap / hold)", "what": "Landing req / hold: cargo", "status": null}],
 "contract": {"title": "Opportunity for Independent Cargo Hauler", "giver": "Covalex Independent Contractors", "…": "…"},
 "stops": [{"kind": "dropoff", "index": 0, "place": "CRU-L1 Ambitious Dream Station", "item": "Quartz", "scu": 16,
            "boxes": null, "delivered": 16, "state": "done", "verified": false},
           {"kind": "dropoff", "index": 1, "place": "Orison", "item": "Quartz", "scu": 8,
            "boxes": null, "delivered": 0, "state": "active", "verified": false}],
 "trade": {"bought": "Bought 30 SCU of Medical Supplies at New Babbage, 1,830/SCU.",
           "sell": "Sell at Orison: the plan says 2,140/SCU, about +9,300."},
 "earned": null, "controls": {"mode": "cargo", "title": "Landing and loading", "items": ["…"]},
 "unverified": ["Hauling drop-offs are read from the objective text the game has for them; that reading has not yet been checked against a real haul."]}
```

**Trade (stage CG1b, rulings U98, U106 to U108; the addendum's DK1 and DK4).** Five keys more, each
made in a guard of its own (`views._cargo_trade`; a fault costs that key, a card that raises costs
that card only). Every price is a dated crowd report (UEX) through `RefData`'s lookups, dated by its
own row (DECISIONS DP-13); every sum of prices is an estimate and starts "est."; nothing says what is
aboard ("bought, no sale logged"; a sale's bare number "as logged"). "Picked goods showing" means
`picks.goods.showing` is "picks": the group's `items`, in order, at most 6 (`views.MAX_GOODS`); with
`ctx.picks` None (a model made without the board) nothing shows. The grid is the one `grid` reads
(`facts.ship_info`'s `cargo_scu`), a finite number above 0 (not a bool), else none.

| Key | Notes |
| --- | --- |
| `goods` | `[]` unless picked goods show. One card per picked good: `{"key", "buy", "sell", "margin", "for_ship", "at_here"}`. `key`, `buy`, `sell` and `margin` are `catalogs.goods_card`'s (the goods catalog's row, so a card and the table cannot differ; each `buy` and `sell` `{"price", "at", "system", "date", "value", "here"}`, `here` true on the entry whose place is the user's place; `margin` `{"text": "+2,300 a SCU", "value"}` or null); the card's `days` is taken off. `for_ship`: `"est. +147,200 for 64 SCU"`, the margin's value times the grid, signed; null with no grid, no margin, or a margin of 0 or less. `at_here`: what a terminal where the user stands charges and pays, `{"buy", "sell"}`, each `{"price", "date"}` from the place's own entry in `RefData.goods_prices`' `at` (DK2: its lowest counted buy and highest counted sell, each with its own row's day), null where that side counts no figure; null with no place or no counted row there. A picked good with no counted price is `{"key", "buy": null, "sell": null, "margin": null, "for_ship": null, "at_here": null}`. With the plan showing, nothing picked, or no price table (cards without figures), as said. |
| `goods_from` | `"UEX, newest Dec 2"`: `catalogs.prices_from` over the raw days of the figures the cards show (each card's buy and sell, and the `at_here` figures); null with none. |
| `goods_line` | The line over the cards (DK1), as Mining's `ores_line` for picked ores: `"Your picks · 4:11 PM"`, the time words of `picks.goods.text` ("Picked 4:11 PM"); `"Your picks"` when the group has no time; null exactly when `goods` is `[]`. |
| `buy_here` | What the terminal where the user stands sells that pays more elsewhere (U107): null unless the user's place is known, `RefData.sells(here)` has something, no goods card shows and `picks.goods.showing` is not "plan". `{"where", "rows", "more", "from"}`: `where` the place's name (`place_name`, as Selling's `where`); `rows`, at most 8 (`views.MAX_BUY_HERE`), each `{"what", "buy", "date", "sell": {"price", "at", "system", "date"}, "margin": "+2,300 a SCU", "for_ship"}`: the good's lowest dated buy here (`sells`) and the first entry of `RefData.best_prices(what)` whose day is "YYYY-MM-DD" and whose place is not here (`at` as `_place_short` words a place); only rows with a margin above 0, the highest margin first, ties by name; `more` counts the rest; `from` is `prices_from` over the days shown. Null with no such row, and with no price table. |
| `trades` | This session's commodity buys and sales (U108; the state's `trade` rows of kind `commodity_buy` and `commodity_sell` whose `result` is null or "Success": a refused one is no trade). `{"rows", "more", "spent", "earned", "net", "open", "last_session"}`; null with no row and no `last_session`. `rows`, the newest first, at most 6 (`views.MAX_TRADE_ROWS`): `{"did": "Bought" or "Sold", "what" (the commodity, "a commodity" where the log's id names none), "scu" ("64": a buy's quantity, a sale's only when its line gave cSCU), "logged" ("8 as logged": a sale's bare number, else null), "amount": "454,400" (the row's price), "at" (`State.shop_info`'s place name, or null), "text" (`ctx.when`)}`; `more` counts the rest. `spent` (the buys' amounts added), `earned` (the sales'), `net` (`"+147,200"`, signed) are over all such rows, not the six; `spent` null with no buy, `earned` null with no sale, and all three null when the state's trade list is at its cap (`config.MAX_TRADES`, 200: no sum is whole). `open`: per resource, its newest counted buy with no counted sale of that resource after it (`State._bought_now`'s rule for every resource), the newest first, at most 3: `{"what", "text": "Bought 4:12 PM, no sale logged since"}`. `last_session`: the ledger hint's `bought` (`ledger._bought`: `commodity`, `scu`, `price`, `place`, `t`, an ISO time), `{"what", "text"}` with the text naming the commodity (DK4): `"Last session: bought 64 SCU of Titanium at Example Mining Outpost, Dec 7, no sale logged"`, each piece left out where its source is null (`"a commodity"` with no name; the day is the hint's `t` as its local day); null with no hint. No text holds "aboard", "held" or "carrying". |
| `desk` | Plan T943 stage TD3 (R-M1 to R-M4, and the states of its section 4.6): the trade desk, from the service's `hints["trade"]` ("The trade desk" below has its shape), which `board.build` puts on the context as `ctx.trade`. Null while the desk is off (no hint, a hint that is no object, or `enabled` not true; R-M7: then no key of Cargo or Travel moves, a pin made earlier included). Made in a guard of its own (`views._desk`), each row in one of its own (a row that cannot be worded is left out, the others keep their order). `{"state", "can_ask", "ask_word", "asked", "busy", "for", "mismatch", "note", "note_kind", "note_tone", "source", "best", "best_note", "rows", "more", "own", "market"}`. `state`: "never" (no answer in hand), "ok", or "failed" (none in hand and the last run failed); since plan T998 stage MG3 an answer is in hand when its `routes` answered, and also (schema 3, M-V4) when `routes` failed or was not run and it has a `margins` part (`views._held`): then `state`, `asked`, `ask_word`, `mismatch` and `market` follow it, so that the margins block has the desk's age (M-M1), while `best`, `rows`, `own` and `source` stay absent (a schema 1 or 2 answer without `routes` reads "never" as before). `can_ask`: false only while `busy` (plan T998 M-M6, since MG3: never false for want of a ship or a hold; until then also false with no ship known and no load a press would ask about). The ship known is the hint's `ship`, the one a press would send (review T951 F-e; the seated ship only with a hint that has no `ship` key). `ask_word`: "Find routes" before the first answer, then "Ask again". `asked`: `{"text": "Asked 7:01 AM", "age": "3 min ago", "stale"}`, `stale` true from 15 minutes after the answer (`views.DESK_STALE_S`); null with no answer. `busy`: `{"since", "text": "Asking", "when"}` while a run is under way, the answer in hand still drawn under it, else null; `when` is `since` in the clock's words ("7:20 AM"), "?" when `since` is not a time (then `since` is null): the page words no time (plan T943 ruling G7). `for`: `{"ship", "ship_how", "hold", "from", "from_how", "budget", "budget_read", "rule"}`, what the answer in hand was asked for, or with none what a press would ask for now: `ship` ("?" unknown in an answer; with no answer in hand the hint's `ship`, null with none: M-M6), `ship_how` null, "no ship known" (M-M6: with no answer in hand and no ship), or "last flown" (with an answer in hand: when the user is not seated; with none: when the hint's `ship_how` is "last flown", the ship the closing state names), `hold` "64 SCU" or "?", `from` the start's name or null, `from_how` null (the log's place), "the Guide's record" (the reader took the store's place) or "?" (no start), `budget` "3,104,220" (the user's live balance at the press: the user's answer to the plan's Q3) or "none, balance not known", `budget_read` "balance read 7:00 AM" or null, `rule` "auto-load at both ends". `mismatch`: one sentence naming only what differs between the answer's ship and place and the state's now ("Asked for Drake Golem OX at Area18; you are now in the Anvil C8R Pisces Rescue at Levski."), else null. `note`, `note_kind`, `note_tone` (plan T943 R-M1's note table, rulings G2 and G3): the one sentence that matters most, which row of the table it is, and that row's tone, the first row that applies; all three null with none, and no kind without its tone. `failed`, "warn": the last run failed and no answer is newer ("Could not ask at 7:20 AM: <reason>"). `no_ship`, null: "No ship known yet: routes for a ship are not asked. Margins and the market are." (plan T998 M-M6, since MG3; until then "Sit in a ship once: the desk needs to know the hold."), or with a load a press asks about plan T964's two sentences (H-M11, kept: "No ship known yet: a press asks where your load sells.", and with that answer in hand "No ship known yet: routes need one; this answer is where your load sells."). `failed`, "warn", also (M-M6) for a failed `routes` child in the answer in hand: its reason alone ("the trade reader does not know this ship"), after the run's own failure and the no-ship sentences. `never`, null: no answer in hand, "A press asks UEX, sc-trade.tools and SC CargoDeck for this ship's routes; it goes online." `no_cd`, "warn": CargoDeck's route finder did not answer, "CargoDeck's route finder did not answer (network); this is the reader's own ranking.", with no row of the reader's either "CargoDeck's route finder did not answer (network), and the reader found no route." (the reason cut at 40 characters, "?" with none), or it was not asked, "CargoDeck was not asked; this is the reader's own ranking."; and, the lead's ruling after review T951 (F-g), CargoDeck answered with no row while the reader has rows of its own, "CargoDeck found no route for this ship and budget; this is the reader's own ranking." (`views.DESK_CD_NO_ROW`; decided from CargoDeck's rows, and the reader's rows then lead as when CargoDeck does not answer: `source.kind` "own", `best` the reader's first row, `rows` the rest, `own` null, the lead's ruling after T954). `no_route`, null: neither CargoDeck nor the reader has a row, "No route for this ship and budget." `warning`, "warn": the reader's first warning line on its exit 4. `source`: `{"kind": "cd", "text": "CargoDeck's ranking, checked", "sub": "patch 4.10.3 · its data of 6:57 AM"}`, or with CargoDeck not answering, or answering with no row while the reader has rows, `{"kind": "own", "text": "The reader's own ranking", "sub"}`, and then `best` and `rows` are the reader's own rows and `own` is null; null with no answer. `best`: the row CargoDeck's `best_confirmed` names, else its first row with `best_note` "None of these rows passes the check."; `rows`: the others in CargoDeck's order, never moved or hidden for a verdict, at most 4 (`views.MAX_DESK_ROWS`; R-M1's caps 4 / 3 / 6 kept by the lead's ruling after review T951), `more` the rest; `best` null and `rows` empty with no route. A row (R-M2): `{"key", "rank", "commodity", "load", "buy", "sell", "cost", "over_balance", "net", "net_how", "minutes", "per_hour", "start", "jump", "check", "pinned"}`: `key` the row's (`r` and 24 hex digits, else null); an end `{"place", "system", "price", "age", "src", "here"}`, `age` the matching report's age at this build in the reader's short form ("40m", "5h", "2d": from the report's own time, else its age when asked plus the time since, against the context's clock, R-M4), `src` "UEX", "scan" (a CargoDeck scan) or "SCTT" (the bound, the lead's ruling after review T951 F-a: an age never reads fresher than the report by more than 18 s, because the reader rounds a CargoDeck row's `match.age_h` to 0.01 h, `tools/sctrade/cdcheck.py`; it may read older by at most the run's length), `here` true when the end is at the user's place; `cost` load times buy price; `over_balance` that cost above the stream's balance, compared in numbers, null with no balance; `net_how` "CargoDeck's, after its fees and fuel"; `start` "+12 min" or "?"; `check` `{"verdict", "tone", "detail", "notes"}`, `tone` "warn" for `differs`, `no stock`, `unconfirmed` and `unknown`, `detail` the reader's own figure for `differs`; `pinned` true for the row with the pin's key. `own`: `{"title": "From Area18, by the reader", "sub": "minutes assumed, no fee or fuel counted", "rows", "more", "empty"}`, at most 3 rows (`views.MAX_OWN_ROWS`), `empty` null with a row, else "The reader found no route of its own." (ruling G4); an own row has a row's keys with `rank` its place in the reader's table, `net_how` "the reader's, minutes assumed", `check` null, `flags` (the reader's), and `legs`: for a circuit its two `{"commodity", "load", "buy", "sell"}` (its `commodity` "Gold, then Tin"), else null. `market` (R-M3): `{"sub": "Sell price against UEX's average", "rows", "more", "empty"}`, at most 6 rows (`views.MAX_MARKET_ROWS`), a row `{"commodity", "price", "change": "+12.5 %", "dir": "up", "down" or null, "place", "system", "age", "src", "flags"}`, `empty` "No sell price is 2 % or more off its average." with no row; null when the market command failed (an exit other than 0 or 4). Anything the answer lacks or holds in the wrong type reads "?" (a figure or a name) or null, never a default or 0. Names are cut at 60 characters and lines at 160, as the views cut text. The balance itself is in no key, and no key says what is aboard. `desk.hold` (plan T964 H-M1, only when `hints["trade"]` has a `hold` key; null with no open lot, note or undo): `{"lots": [group], "more": n, "notes": [{"kind": "lost"|"unnamed"|"cap", "tone", "text"}] (at most 3), "gone": null | {"id", "text"}, "sub"}`. A group (H-M2): `id`, `commodity`, `amount` ("62 SCU" or "?"), `amount_sure`, `of`, `sold`, `bought`, `earlier`, `paid`, `per_scu` (logged, before fees), `ship`, `ship_note`, `check` (null | {"tone", "text"}), `can_dismiss`, `state` (unnamed, not_asked, ask, failed, none, ok). A press asks about a group only by the service's own rule (`tradedesk.hold_groups`, `asked_holds`); a `not_asked` note says why: "Not asked about: a press asks for the three largest loads.", "Not asked about: the desk cannot send this name to the trade reader." (`tradedesk.safe_commodity`), or "Not asked about: the log does not say how much of this is left." `best` is the answer's `best_confirmed` only when that row is `ok` on two origins or more (review T977 C). With no ship, a press is allowed when the hold has a group the service would ask about (H-M11), `note`, `note_kind`, `note_tone`, `source` ({"kind": "cd"|"own", "text" ending "before fees", "sub"}), `asked`, `best`, `best_note`, `rows` (at most 3), `more`. A sell row (H-M3): `key`, `rank`, `place`, `system`, `here`, `price`, `age`, `age_tone`, `src` (origins joined " + "), `fetch`, `takes`, `gain`, `gain_tone`, `trip`, `jump`, `check` ({"verdict", "tone", "detail", "notes"} on a CargoDeck row, null on an own row, which has `flags`), `yours`, `pinned`. Totals follow the hold now; "?" when an amount is not sure. At most 6 groups (3 asked about). With a group `ok`, Cargo's `trade.best` is [] and no goods card, `buy_here` row or `trade.sell` UEX piece prices that commodity (H-M8). |
| `run` | Plan T943 stage TD3 (R-M5, R-N3): the pinned trade run, from `hints["trade"]["pin"]` (the user block's `trade_pin`, below). Null with no pin with a step, and while the desk is off (the pin shows again when it is on). Made in a guard of its own (`views._run`). `{"title", "pinned", "source", "steps", "cost", "over_balance", "net", "net_how", "check", "changed", "finished"}`: `title` "Tin, Everus Harbor to Port Tressler" (a circuit's two legs joined by "; then "), `pinned` "Pinned 7:03 AM", `source` "CargoDeck's row, checked", "The reader's own row" or (a margin row's pin, `source` "margins", plan T998 M-N3) "The reader's margins". `steps`: two a leg, buy then sell (four for a circuit), each `{"what": "buy" or "sell", "state", "text": "Buy 64 SCU Tin", "place", "system", "price", "age", "src", "here", "done"}`; `state` "done" when the pin's `done` holds a time for the step (the service marks them from logged trades, R-N4; `rules.pin_steps`), "now" for the first open step and "open" for the rest; `done` "Bought 7:25 AM, as logged" or null. While the answer in hand holds a row with the pin's key, the ends, `cost`, `over_balance`, `net`, `net_how` and `check` are that row's (R-N3), and `changed` is "Sell price now 11,000 (was 12,500)." when a price moved by more than 2 % (`views.PRICE_MOVED`) since the pin, else "The check now says differs." when its verdict is no longer `ok`, else null. With no such row they are the pinned copy's (its ages from the copy's report times, "?" for CargoDeck's), and `changed` is "Not in the latest answer (asked 8:10 AM).", null with no answer in hand. `finished`: every step done (the view rule `trade_pin` then no longer fits). No key says what is aboard. A margin pin (M-N2's record: one leg with a null `load`, `net` and `minutes` null, `per_scu` the margin) words its steps with no amount ("Buy Stileron", "Sell Stileron"), `cost` "?", `over_balance` null, `check` null, `net` the margin a SCU ("+4,100 a SCU") with `net_how` "before fees"; its row is looked for in the margins part of the answer in hand (any answer `views._held` reads), its ends and margin then that row's, `changed` as above from its two prices. |
| `margins` | Not attached to any view yet: plan T998's margins block, `views.margins_block(answer, asked_system, system_now, here, failed, now, asked_t=None, pin_key=None, enabled=True)` (stage MG3; the page stage MG4 hangs it in the view `trade`). A pure function: `answer` the trimmed `margins` object of the answer in hand (M-V5) or None, `asked_system` the answer's `for.system`, `system_now` the hint's `system` (what a press now would send), `here` a predicate on a place name (the desk's rule), `failed` the failed margins child's reason, `now` the clock. None with `enabled` false and on a fault (a guard of its own; each division and each row in one of its own). The desk's `asked`, `busy`, `can_ask` and `ask_word` serve it: it has no age of its own. Shape (M-M1, figures invented): `{"state": "ok", "system": {"asked": "Pyro", "now": "Pyro", "text": "In Pyro, by the log's place"}, "moved": null, "source": {"text": "The reader's margins, checked against CargoDeck", "sub": "sell less buy a SCU, before fees · auto-load stations only"}, "fees": "CargoDeck counts about 64 a SCU in kiosk fees; not taken off", "note": null, "note_tone": null, "divisions": [{"key": "within", "head": "In Pyro", "rows": [row], "more": 6, "empty": null, "age_note": null, "above": "CargoDeck ranks higher: Tungsten +4,400 (no stock at the buy kiosk by our data)", "left": "3 unconfirmed and 2 with no stock left out"}, {"key": "out", "head": "From Pyro to another system", "rows": [], "more": 0, "empty": "No margin from Pyro to another system passes the check.", ...}]}`. `state` "never" (no answer: `note` "A press asks UEX, sc-trade.tools and SC CargoDeck for the best margins from Pyro; it goes online.", or "... in every system; ..." with no system now; `source`, `fees`, `moved` and `system.asked` null, `divisions` empty; the Architect's ruling T1005 1), "ok", or "failed" (`note` the child's reason, tone "warn", `divisions` empty). `system.text` always words `system.now` ("In Pyro, by the log's place", or "Current system: ?"; ruling T1005 2). `moved` (M-M3): "Asked in Stanton; you are in Pyro now.", "Asked without a system; you are in Pyro now.", or null; the heads keep the answer's system ("In Pyro", "From Pyro to another system"; anywhere mode "Inside one system", "Between systems"). A division the answer lacks draws its head with no rows and every line null. A row (M-M2): `{"key", "pinned", "commodity": "Stileron", "margin": "+4,100", "margin_pct": "32 %", "buy": {"place": "Checkmate Station", "where": "Pyro II", "system": "Pyro", "here": true, "price": "13,000", "age": "2h", "age_tone": null, "src": "scan", "stock": "220 SCU in stock", "stock_tone": null}, "sell": {"place": "Ruin Station", "where": "Terminus", "system": "Pyro", "here": false, "price": "17,100", "age": "11h", "age_tone": "warn", "src": "UEX + SCTT", "stock": null, "stock_tone": null}, "trip": {"jumps": 0, "text": null}, "check": {"word": "OK", "tone": "warn", "detail": "one scan"}, "more_buyers": "+1 other buyer"}`: `age_tone` "warn" past 6 h (`SELL_OLD_H`); buy `stock` from `qty`, else "<level name> stock then" ("warn" at level 2); sell `stock` "takes 290 SCU" from a demand, else "nearly full then" ("warn", level 6); `trip.text` "1 jump, through the Stanton Gateway", "2 jumps, through the Nyx Gateway, then the Stanton Gateway", "?" with no path; `check` the first that applies (plan T998 ruling 8): the flag `one scan` `{"word": "OK", "tone": "warn", "detail": "one scan"}` (also when `cd.agrees` is false), `cd.agrees` false `{"word": "DIFFERS", "tone": "warn", "detail": "from CargoDeck"}`, `cd.agrees` true "OK" / "CargoDeck agrees", a `cd` whose `agrees` is neither "OK" / "?", no `cd` with CargoDeck answered "OK" / "not in CargoDeck's list", else "OK" / "reader only" (no tone for those four); `word` is "OK" (every row shown passed the reader's check) except where CargoDeck lists the same leg at a price more than 2 % from the reader's. Lines (M-M4): `age_note` "Its sell price was read 11h ago: the kiosk has the last word." (buy likewise; both "Its prices were read up to 11h ago: ..."), from the first row; `above` at most two of the answer's `above`, each "<commodity> +<margin> (<why in words>)", then "+N more" ("CargoDeck ranks higher: Tungsten +4,400 (no stock at the buy kiosk by our data), Stileron +4,150 (#5 by our prices)"): `no stock` "no stock at the buy kiosk by our data" (or "the buyer was full" when the reader's detail says so), `differs` "our price differs", `unconfirmed` "one source only", `unknown` "not in our data", `not station` "an outpost", `manual load` "no auto-load", `illegal` and `legality ?` "not legal everywhere", `no margin` "no margin by our prices", `not ranked` the reader's own rank, "#5 by our prices" from a `detail` that is exactly "ours #5" (one to three digits, no leading zero), and "?" with any other `detail` or `why` (ruling 4); `left` the non-zero `left_out` counts; `more` `totals.trades` less the rows shown. `note` (M-M5) with not every division `ok`: "CargoDeck did not answer: not cross-checked." (warn), "CargoDeck answered in part: Pyro to Stanton not cross-checked." (warn), "CargoDeck was not asked." (no tone); `fees` one figure or "about 60 to 66", null with none. A tone is "warn" exactly there and nowhere else (M-M7). Tests: `tests/test_views_margins.py`. |

### `mission`

| Key | Notes |
| --- | --- |
| `contract` | The leading contract (`views.leading_contract`, stage TR1), full, or null. |
| `go_next` | `{"place", "sub"}`: the current objective's place, else the plan leg's, else `place` null with `sub` "Marker set by the contract"; null without a contract. |
| `others` | `{"count", "items": [{"title", "giver", "objective"}]}`: the other active contracts (all but the shown one, the most recently touched first), at most 4 listed. |

```json
{"view": "mission",
 "contract": {"title": "A Very Unusual Job", "giver": "Example", "kind": "unknown", "kind_name": "Unknown",
              "objectives": [{"text": "Go to the marker", "state": "later"},
                             {"text": "Find the lost data pad and bring it back", "state": "now"}],
              "count": "Objective 2 of 2", "unmapped": true, "…": "…"},
 "go_next": {"place": null, "sub": "Marker set by the contract"},
 "others": {"count": 0, "items": []}}
```

### `contracts` (the model since stage TR1; drawn since stage TR2)

The contract tracker (rulings U64 to U69, U72 to U76). `views.contracts_view` builds it.
Since stage TR2 `contracts` is in `plan.VIEWS` and `rules.TRACKER_ON` is True, and the page draws it: a
payload carries it when rule `contracts` chooses the view, or the user picks it by hand. Every name,
title, id and amount below is invented.

```json
{"view": "contracts",
 "head": {"held": 2, "text": "2 contracts held", "kinds": "1 bounty, 1 delivery", "pinned": true},
 "held": [
   {"id": "0f3a9c1e-0000-4000-8000-00000000c0de", "n": 1, "title": "Verified Bounty: Example Target",
    "giver": "Example Guild", "kind_name": "Bounty", "view": "combat", "setting": "Ship", "status": "active",
    "leads": true, "pinned": true, "pinnable": true, "can_pin": true,
    "accepted": {"text": "Accepted 4:30 PM", "ms": 1795738200000},
    "objective": {"text": "Go to Example Yard", "count": null, "obj_n": null, "obj_of": null}, "no_objective": null,
    "progress": {"done": 0, "open": 1, "failed": 0, "text": "0 of 1 done"},
    "where": {"text": "Example Yard", "from": "objective", "current": true}, "time": null,
    "payout": {"pay": "est. 15,000 aUEC", "pay_from": "estimate", "rep": "+100 with Example Guild",
               "blueprints": "25%: one of 12 in Example Pool", "partial": null},
    "brief": {"law": "Lawful", "unlawful": false, "shape": "Ship bounty", "solo": "Manageable alone", "risk": "Ship could be lost",
              "group": null, "needs": "Journeyman or higher", "marks": "From the start", "site": null},
    "unmapped": false},
   {"id": "7b20e1aa-0000-4000-8000-00000000beef", "n": 2, "title": "Inter-Outpost Delivery at Example Outpost",
    "leads": false, "pinned": false, "objective": null, "no_objective": "No objective in the log yet",
    "progress": {"done": 0, "open": 0, "failed": 0, "text": null}, "…": "…"}],
 "more_held": 0, "est_from": "SCMDB, Dec 5", "note": null,
 "carried": {"text": "Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one.",
             "rows": [{"id": "3c40e1aa-0000-4000-8000-00000000f00d", "title": "Direct Bulk Cargo Haul",
                       "giver": "Example Shipping", "kind_name": "Hauling", "progress": "0 of 2 done",
                       "pinned": false}], "more": 0},
 "last": null,
 "ended": {"rows": [{"title": "Courier Run", "giver": "Example Courier", "end": "Complete", "tone": "ok", "text": "4:52 PM",
                     "pay": "15,250 aUEC"}], "more": 0},
 "history": {"text": "Last 7 days: 14 completed, 1 failed, 2 abandoned", "at_least": false,
             "by_giver": [{"giver": "Example Shipping", "done": 8}], "pay": "61,000 aUEC printed by the log"}}
```

| Key | Notes |
| --- | --- |
| `head` | `held` the number of active contracts; `text` "No contract held", "1 contract held", "3 contracts held"; `kinds` the counts by kind word in lower case, the most first, then A to Z ("other" for none), null with none; `pinned` while a pin stands. With no game running: `{"held": 0, "text": "No game running", "kinds": null, "pinned": false}`. |
| `held` | Every active contract, the leading one first (`views.leading_contract`), then the most recently touched; at most `views.MAX_HELD` (8), `more_held` the rest. Empty with no game running. |
| a row | `id`, `title`, `giver`, `kind_name`, `view`, `status`, `unmapped` as the contract block words them; `setting` "Ship", "On foot", "Vehicle" or null; `n` its place from 1; `leads` true on the first row only; `pinned` on the pin's contract while it stands; `pinnable` false for a contract the pin route can never take, one held without a mission id (its `id` is then "title:<title>"), decided with the route's own test (`pickgroups.contract_of` and `is_active` on `id`; T453 fix round 1), true otherwise: the page draws no Pin on such a row; `can_pin` whether a pin can be asked for now: false while the log is being caught up, true only when `pinnable` is true and `hints["caught_up"]` is true; `accepted` the accept time or null; `objective` the block's `current` and `count`, or null: `{"text", "count", "obj_n", "obj_of"}`, where `obj_n` and `obj_of` (stage TR2, T456) are `count`'s two numbers as integers, null exactly when `count` is (the card draws the number by itself); `no_objective` null beside an objective, else "No objective in the log yet" (none seen) or "No open objective in the log" (all seen are done, failed or withdrawn); `progress` over the objectives not withdrawn, `text` null with none seen; `where` the place the row's own objective names (a parsed stop's place, or the rest of a text that begins "Go to ", "Return to ", "Clear "), with `current` true; else the place the newest objective names (open ones first), `current` false (ruling U78); a withdrawn objective is never asked (review T429); `from` "objective"; the text cut to 60 characters; null when no objective names one; `time` `{"window": true, "text": "Delivery window: ?", "ends_ms": null}` when the brief row has a deadline, else null (no figure: `views.DEADLINE_CHECKED`). |
| `payout` | Never null unless it failed: `pay` the log's award ("15,250 aUEC", `pay_from` "log"; an award of 0 is "0 aUEC", one below 0 counts as no award), else the record's fixed figure above 0 ("record"), else SCMDB's estimate ("est. 15,000 aUEC", "estimate"), else both null; `rep` "+100 with <ladder>" (the figure alone without a ladder name); `blueprints` "25%: one of 12 in Example Pool" or "25 to 100%: 3 pools: Pool One (12), Pool Two (4), +1 more" (no chance: from "one of" or the count; a chance below 0 or above 1 makes the chance "?", as in "?: one of 12 in Example Pool"; a pool with no size or no name reads "?" there); `partial` "Pays 76% at 76 to 99% done, 45% at 51 to 75%, 15% at 26 to 50%". |
| `brief` | Null without a brief row. `law` "Lawful"/"Unlawful", `unlawful` true/false beside it (null exactly when `law` is; ruling U80); `shape` the family's shape word; `solo`, `risk` the scale words of the row's `mental`, `risk`; `group` "Not soloable" when `mental`, `risk` or `skill` is 7; `needs` the rank band on the family's ladder: null for every rank, "Journeyman or higher" (to the top), "Tracker only", "Journeyman to Hunter", null for a step the ladder lacks; `marks` "From the start", "Not from the start", "At 34% left", "From the start; at 34% left"; `site` on an on-foot contract, `RefData.site_for` with the place `where` was read from (before its cut; every site of the contract when that place fits none): `{"where": "Indoors"/"Partly indoors"/"In the open"/"?" (`views.SITE_WHERE`; "Partly indoors" for a `where` of "mixed", stage MIX), "own": one of five lines (below), "candidates": "1 site"/"12 sites"}`, null with no candidate. `own`: "No people of the site's own", "The site's own people are not hostile by default", "...are hostile by default", "The site's own people, if any, are hostile by default", or "?". |
| `est_from` | The estimates' source and day ("SCMDB, Dec 5") when any held row's pay is an estimate, else null; null too when the source cannot be read (made in a guard of its own, here and on the block). |
| `note` | "The contract table is missing: no briefs." while the brief table is missing, else null. |
| `carried` | `ledger.carried_now`'s rows (the ledger hint less the ids the state holds), the pin's row first, at most `views.MAX_CARRIED_ROWS` (6), `more` the rest; each `{"id", "title", "giver", "kind_name", "progress", "pinned"}` (`title` the row's title, else its internal name, else "Untitled contract", as a held row's); `text` with the time that session ended, or without it when the hint has none. Null with no row or no ledger, and with no game running once the state's own session reached the world. |
| `last` | Null while the game is live. With no game running, the state's still-active contracts in the carried row's shape, the pin's first, then the most recently touched, at most 6; `text` "As the last session ended, <time>" (the session's end, else its last event). |
| `ended` | The state's ended contracts, newest end first, at most `views.MAX_ENDED` (6), `more` the rest: `end` "Complete", "Failed", "Abandoned", "Withdrawn" (another status capitalized), `tone` "ok" for complete, "bad" for failed, else null (ruling U80), `text` the end time, `pay` the log's printed amount only ("0 aUEC" for 0; null for one below 0), else null. Null with none. |
| `history` | `ledger.history_now` in words: `text` "Last 7 days: 14 completed, 1 failed, 2 abandoned" ("Last 7 days, at least: ..." when `at_least`; completed always, the others above 0); `by_giver`; `pay` "61,000 aUEC printed by the log" or null. Null with nothing counted. |

`carried`, `last`, `ended`, `history` and each row's `payout`, `brief` and `time` are each made in a
guard of their own: a part that raises is null and the rest stands. No text holds a deadline or
`expected` figure, the word "waiting" (the page takes it from `picks.pin.waiting`), or the user's rank.

### `refinery`

| Key | Notes |
| --- | --- |
| `station` | `{"name", "short"}`, nulls when no place is known. |
| `method` | `{"name": "Pyrometric Chromalysis", "detail"}`: the leg's, else the plan's, else the user's preferred method. The game has no figure for a method's cost or time. |
| `refine` | `{"ore", "bonus", "positive", "date"}` for the ores to refine here (the leg's list, else the run's targets); `bonus` null when no report exists. |
| `leave` | `{"ore", "why"}` for the ores to leave out; `why` such as `"refine at MIC-L1 Shallow Frontier Station (+8%)"`, or null. |
| `timers` | The refinery timers at this station. |
| `done_here` | `{"text", "count"}`: completion notices here this session, at most 5. |
| `sold_ore` | True when ore was sold to this refinery this session (the log does not say what or how much). A request the kiosk refused does not count (T215: its trade row's `result` is the refusal, `InvalidQuantityError` seen). |
| `note` | The leg's `do`, or null. |

```json
{"view": "refinery", "station": {"name": "MIC-L2 Long Forest Station", "short": "MIC-L2"},
 "method": {"name": "Pyrometric Chromalysis", "detail": "High Yield // High Cost // Slightly Fast"},
 "refine": [{"ore": "Tungsten", "bonus": "+9%", "positive": true, "date": "2026-10-16"}], "leave": [],
 "timers": [{"label": "Tungsten", "state": "running", "text": "Ready 4:20 PM", "…": "…"}],
 "done_here": [], "sold_ore": false, "note": null}
```

### `selling`

| Key | Notes |
| --- | --- |
| `where` | The place, or null. |
| `rows` | `{"what", "scu", "quality", "price", "uex", "value", "note"}` for the plan's sell list here: `price` the plan's, `uex` the terminal price from `prices.json` (null without it), `value` scu times the plan's price. |
| `total` | `"222,895 aUEC"`, or null. |
| `sold` | `{"text", "time"}`: sales logged at this place this session, the last 6. A quantity the line gives in cSCU reads `"Sold 8 SCU of Agricium for 75,942 aUEC"`; a sale's bare number is given as logged, in the feed's words without its place: `"Sold Agricium (8 as logged) for 75,942 aUEC"` (T186). |
| `prices_from` | `"UEX, Nov 27"`, or null without prices. |
| `rows_from`, `prices_note` | Stage P3 and its fix round: "Without a plan" above. |
| `goods` | Since stage CG1b (ruling U109): rows in the shape of a row without a plan (`views._sell_row`, its `note` never set) with one key more, `why`: the open buy's commodity first (`state.bought`, "bought"), then the picked goods showing ("picked"), each commodity once (two names are one when `RefData.commodity_name` gives both the same), leaving out a commodity `rows` lists when `rows_from` is "plan" or "picks". At most 7 (`views.MAX_SELL_GOODS`), `[]` with none, made in a guard of its own. With no place, `uex` is null and `best` filled. `rows` and `rows_from` are as before. |
| `unverified` | `["A commodity sale's quantity is given as logged: its unit is not proven."]` only while a line in `sold` gives its number as logged; else empty. |

```json
{"view": "selling", "where": "New Babbage",
 "rows": [{"what": "Taranite", "scu": "7.8", "quality": "310", "price": "28,000", "uex": "27,500", "value": "218,400", "note": null},
          {"what": "Quartz", "scu": "3.1", "quality": null, "price": "1,450", "uex": "1,600", "value": "4,495", "note": "low lots only"}],
 "total": "222,895 aUEC", "sold": [], "prices_from": "UEX, Nov 26", "unverified": []}
```

### `preflight`

| Key | Notes |
| --- | --- |
| `verdict` | `pass`, `fail`, `waiting` (no joystick lines yet) or `off` (T207: the check is off, `joysticks.expected` empty; never a failure). |
| `kicker`, `title`, `why` | The words of the head: `"Preflight failed"`, `"Stick base not detected"`, `"The keyboard took joystick 1. Every stick binding points at it."`; `why` null on a pass. With the check off: `"Preflight"`, `"Joystick check off"`, `"No joysticks are expected: joysticks.expected is empty in config.json."`. |
| `note` | `"Listed in a different order than usual; this has worked."` when both devices are there in another order (a pass: no alert), else null. |
| `devices` | `{"slot", "name", "role", "mark", "mark_text"}`: every listed joystick, then each missing device with `slot` "Not found". `role`: `stick base`, `throttle`, `keyboard`, `other device`. `mark`: `ok` (found), `bad` (missing), `info` (anything else: not wrong, since the order does not matter). |
| `do` | What to do on a failure, or null. |
| `plan_notes` | The plan's "before you fly" lines. |
| `profile` | `"MOZA.xml loaded at 3:12 PM"`, or null. |
| `gamepad` | T630, only when the service has a reading of the Xbox controller (none in a replay, on another platform, after a failed read or under the tests' fence): `{"slot": "Gamepad", "name": "Xbox controller", "link", "detail", "mark", "mark_text"}`. `link` `usb`, `bluetooth`, `connected` (an XInput pad, the link not known) or `absent`; `detail` `"Connected by USB cable"`, `"Connected over Bluetooth"`, `"A gamepad is connected; how is not known"` or `"Not connected. Only needed off the ship"`; `mark` `ok` (`mark_text` "USB", "Bluetooth", "Found") or `info` for absent ("Not found"), never `bad`. A notice: the verdict, head, devices, alerts and strip are the same with any value (DECISIONS VW-57). The service's hint behind it is `board_hints["gamepad"]`, `{"link": ...}` or null. |

```json
{"view": "preflight", "verdict": "fail", "kicker": "Preflight failed", "title": "Stick base not detected",
 "why": "The keyboard took joystick 1. Every stick binding points at it.", "note": null,
 "devices": [{"slot": "Joystick 1", "name": "Joystick (Razer Huntsman V3 Pro)", "role": "keyboard", "mark": "info", "mark_text": ""},
             {"slot": "Joystick 2", "name": "MOZA MTQ Throttle Panel", "role": "throttle", "mark": "ok", "mark_text": "Found"},
             {"slot": "Not found", "name": "MOZA AB6 FFB Base", "role": "stick base", "mark": "bad", "mark_text": "Missing"}],
 "do": "Quit the game. Switch on the AB6 base, wait until MOZA Cockpit shows it, then start the game again",
 "plan_notes": ["Switch on the AB6 base before you start the game"], "profile": null}
```

**The devices checked are a setting** (T207, `joysticks.expected` in `config.json`,
`config.example.json` explains it; read when the service starts). The words above are the default
list's, the MOZA pair (AB6 and MTQ), and stay exactly so for it. Any other list names one missing
device by its label and counts two or more, since the rows name each one (review T210 S1): the
title `"Stick not detected"` or `"2 devices not detected"`, `why` `"The game did not list Stick, so
the bindings on that device do nothing."` or `"The game did not list 2 of your devices, so the
bindings on them do nothing."`, `do` `"Quit the game. Connect Stick, then start the game again"` or
`"Quit the game. Connect the devices marked Missing on the Preflight view, then start the game
again"` (the red alert has the same title, `do`, and the `why` as its text); a pass titled `"Stick
connected"`, `"Both devices connected"` or `"All 3 devices connected"`; the order note `"Listed in a
different order than in your joysticks list."` (the MOZA pair's "this has worked" is its own: review
T210 S2); and a device's `role` its label. Each listed joystick stands for one entry at most, so two
identical sticks need two lines. An empty list is the check turned off: `verdict` `off`, every
listed joystick `info`, no `do`, no alert. A list the service refused at its start (the default
stands in) adds `setting`, `"Your joysticks list in config.json was refused, so the default list is
used. The service's log says why."`, drawn as a quiet line under the head; the key is there only
then (review T210 N1).

### `idle`

| Key | Notes |
| --- | --- |
| `title` | "Nothing running". |
| `last` | `"Last session Thu, Nov 26 · 3:11 PM to 4:37 PM"`, or null with no session. |
| `do` | Since T1210: `"Start Star Citizen. This page fills in as you play."` (`views.START_THE_GAME`), what to do right after the install. The key is there only with no session in the log, no `last_known`, no `fleet` and the game not running; the page draws it in the place of `last`. |
| `facts` | `{"value", "label"}`: played, places, contracts done, aUEC from sales, deaths; empty with no session. |
| `next` | The plan's next step, or null. |
| `notes` | The plan's "before you fly" lines (draw them with the warning icon). |
| `lists` | `{"label", "text", "ok"}`: Places, Ships, and Waiting (ready or done timers, `ok` true). The "Ships" entry stays beside `fleet` (ruling U125); since stage AC3 part L the page leaves it out while it draws the fleet block (the user's answer of Dec 10), and draws it as before when `fleet` is null or missing. |
| `last_known` | Since plan T539 stage K2: the "Last known" block's object, the same as the payload's top-level `last` (above, "`last`"), or null. Named so because `last` is the hello line above. |
| `fleet` | Since stage AC2b (ruling U124): where each ship of the fleet was last seen in the log, `{"rows": [{"ship", "text", "state"}], "more"}`, or null with no row. In Idle's model only, never in another view's (the user's decision, DECISIONS VW-17). Made by `views.fleet_block`, in a guard of its own (a fault costs the block only), from the state's vehicles with `own` true and a `last` (the place as a summary words it, `State.place_word`) and the rows of the ledger hint's `ships` (below, "The ledger's hints"; a row whose `t` is not a time is left out). **Two rules:** only a class the fleet table holds (`RefData.ship(cls)["fleet"]` true: the fleet block of `reference/ships.json`, made from `ships.hand.json`), so a ship melted last week that the log still calls own has no row; and **one row a class** (compared in lower case), by the newest of the state's and the ledger's, the state's on a tie, since the ledger keys by vehicle id and two rows would read as two ships. `ship` is the fleet's name for the class (at most 60 characters). `text` is the event's words, then " at " and the place when there is one (cut to 60 characters, so the time always shows) and it does not name the user's own parked ship (since T582, the lead's word on AC2b's report: the state's marker, `names.is_marker`, or a ledger place starting "your parked" in any case, `views.PARKED_WORDS`; "Seat left at your parked Anvil Liberator" read too close to "aboard"), then the time as `when` gives it ("3:05 PM" on the day of `now`, else "Nov 30, 3:05 PM"); at most 160 characters. The words (`views.FLEET_WORDS`): `seat_left` "Seat left", `ship_retrieved` "Retrieved", `vehicle_destroyed` "Destroyed", `stowed` "Stored", `quantum_target` "Quantum route set", any other event "Seen". `state`: "destroyed" for `vehicle_destroyed`, "retrieved" for `ship_retrieved`, else "seen" (`ledger.SHIP_STATES`). The newest first, at most `MAX_FLEET` = 6 rows; `more` counts the rest (0 when none). No text says a ship is aboard, inside, carried by or parked in another, or asks for a claim: the log does not record one ship inside another. Drawn since stage AC3 part L: Idle's "Fleet" block between "Last known" and the bottom row, a row's mark by `state` (any other word the ship's), no row toned, the text on at most two lines; rows past the third give way first, rows 2 and 3 after "Last session" (the user's choice of Dec 10), counted on "+N more" with `more`. |

```json
{"view": "idle", "title": "Nothing running", "last": "Last session Thu, Nov 26 · 3:11 PM to 4:37 PM", "last_known": null,
 "fleet": {"rows": [{"ship": "Drake Golem OX", "text": "Seat left at Example Station, Nov 30, 3:05 PM", "state": "seen"},
                    {"ship": "Origin M80", "text": "Retrieved at Example City, Nov 29, 6:40 PM", "state": "retrieved"},
                    {"ship": "Anvil C8R Pisces Rescue", "text": "Destroyed, Nov 28, 9:12 PM", "state": "destroyed"}],
           "more": 0},
 "facts": [{"value": "1:26", "label": "played"}, {"value": "3", "label": "places"}, {"value": "0", "label": "contracts done"},
           {"value": "0", "label": "aUEC from sales"}, {"value": "0", "label": "deaths"}],
 "next": "Run A: Tungsten at ARC-L4", "notes": [],
 "lists": [{"label": "Places", "text": "New Babbage, ARC-L4 Faint Glen Station, MIC-L2 Long Forest Station, New Babbage", "ok": false},
           {"label": "Ships", "text": "Drake Golem, Drake Golem OX", "ok": false},
           {"label": "Waiting", "text": "Tungsten at MIC-L2: Work order complete at 4:21 PM", "ok": true}]}
```

### `crafting`

Since stage AC2a (DECISIONS VW-15; rulings U120, U125): the Crafting view's model,
`views.crafting_view`. **Picked by hand only, since stage AC3 part V:** `crafting` is in `views.MODELS`
and `plan.VIEWS`, so the hand-view route takes it, and no rule chooses it; until part V it was
not sent. Nothing in it
comes from the log, and no text says what the user owns or holds. Made from `picks.crafts` (above,
"`picks`") and the reference tables only.

| Key | Notes |
| --- | --- |
| `cards` | One card for each item of `picks.crafts.items`, in the picked order, from `RefData.blueprint(key)`; an item the table lacks is skipped. Each card is made in a guard of its own: a fault (a row whose `needs` holds a number) costs that card alone. At most `MAX_CRAFT_CARDS` = 4. `[]` with the table missing or nothing picked. |
| `more` | The cards past the first four (0 when none). |
| `nothing_picked` | True when the blueprint table was read and the group holds no item. |
| `table_missing` | True when `RefData.has_blueprints()` is false; `nothing_picked` is then false. |
| `picked_text`, `left_out` | The group's `text` ("Picked 4:12 PM", or null) and `left_out` (0 when not a whole number). |

A card:

| Key | Notes |
| --- | --- |
| `key` | The blueprint's key, as the table spells it. |
| `name`, `kind`, `time` | The blueprint catalog's own words for the row (below, "The blueprint catalog"): the same functions `catalogs.blueprint_row` calls, so a card and the table never differ. `name` at most 60 characters; `kind` "Ship component", or the table's word; `time` "28 min", "2 h 05 min", or null. |
| `needs` | The row's needs in the recipe's order, at most `MAX_NEEDS` = 6: `{"what", "amount", "quality", "alt", "found", "refine"}`. `what` the need's ore, else its resource (at most 60 characters; null with neither). `amount` as `refdata._amount_text` words it, as on Mining's "Crafts" line: "4.28 SCU", and for a `count` "3 pieces" or "1 piece"; null with no amount above 0. `quality` "600+" (`catalogs.min_quality_text`'s figure) for a `min_quality` above 0, else null. `alt` the row's (true: the recipe lets the crafter choose; never worded as needed whole), null when the table holds no bool. `found`, for a need with an ore: where it spawns most, Mining's card's first place with no place to start from (`_card_found`: by share, then by name), "Example Moon 5%"; null with none, and for a need with no ore. `refine`: the ore's best refinery bonus in any system (`RefData.best_refinery`), "+7% at Example Station (Nov 17)" (the place as Mining's refine rows name it, the report's day when it has one); null with none. `found` and `refine` each in a guard of its own. |
| `needs_more` | The needs past the first six. |
| `stats` | "Quality moves: fuel use, speed": the row's stat labels, each word that is a capital and lower-case letters put in lower case (an acronym such as "EM" kept), at most `MAX_CARD_STATS` = 4, then ", +N more"; null with none. |
| `from` | The contract families that hand the blueprint out (`RefData.families_awarding`): `{"rows": [{"family", "text", "chance"}], "more"}`, at most `MAX_FROM` = 3 rows, the highest chance first; `{"rows": [], "more": 0}` when no family hands it out; **null** when a table is missing. The two are two facts (U120). `family` the family's key; `text` "giver · shape" ("Bounty Hunters Guild · Ship bounty"), the shape alone with no giver, "?" with neither; `chance` "25%: one of 12 in the pool", "25%" alone when the pool's size is not a whole number (the percent as the contract block's `blueprints` words one). |
| `pick_ores` | What "Pick its ores" would send, in the shape `POST /api/picks/ores` takes for one ore: `[{"ore", "min_quality"}]`. Each ore of the row's needs (all of them, a choice included: the user unpicks what they did not choose) that `RefData.ore_pick` finds and can pick (`pickable`, as the route asks), once, with the highest `min_quality` among its needs when that is a whole number from 1 to 1000, else null; the largest SCU amount first, an ore needed only by count after every SCU one, ties in the recipe's order; at most 6 (`views.CARD_PICK_ORES`, `picks.MAX_PICK_ORES`). `[]` when no need has such an ore. |
| `timer_min` | What "Start a timer" would send as `minutes` to `POST /api/timers/add`: the craft time's minutes rounded up, at least 1 (1710 s: 29); null with no time, or over 1,440 (`views.CARD_TIMER_MAX`, the route's most). |

```json
{"view": "crafting",
 "cards": [{"key": "qdrv-s03-example-drive", "name": "Example Drive", "kind": "Ship component", "time": "28 min",
            "needs": [{"what": "Agricium", "amount": "4.28 SCU", "quality": "600+", "alt": false,
                       "found": "Example Moon 5%", "refine": "+7% at Example Station (Nov 17)"},
                      {"what": "Example Gem", "amount": "3 pieces", "quality": null, "alt": true,
                       "found": null, "refine": null}],
            "needs_more": 0, "stats": "Quality moves: fuel use, speed",
            "from": {"rows": [{"family": "bounty-hunters-guild/ship-bounty/ship/lawful",
                               "text": "Bounty Hunters Guild · Ship bounty", "chance": "25%: one of 12 in the pool"}],
                     "more": 0},
            "pick_ores": [{"ore": "Agricium", "min_quality": 600}], "timer_min": 29}],
 "more": 0, "nothing_picked": false, "table_missing": false, "picked_text": "Picked 4:12 PM", "left_out": 0}
```

### `trade`

Since plan T998 stage MG4 (M-R1, M-R4; placement A, the user's pick of Dec 18): the best margins in a view of
their own, `views.trade_view`. In `plan.VIEWS` directly after `crafting` and in `views.MODELS`; picked by hand,
and chosen by the rule `kiosk` (above). One desk, two views: the head is Cargo's desk's own, the block is the
margins block (`margins` in Cargo's table, the shape there).

```json
{"view": "trade",
 "desk": {"state": "ok", "can_ask": true, "ask_word": "Ask again",
          "asked": {"text": "Asked 10:04 AM", "age": "3 min ago", "stale": false},
          "busy": null, "fail": null},
 "margins": {"state": "ok", "system": {...}, "moved": null, "source": {...}, "fees": "...", "note": null,
             "note_tone": null, "divisions": [...]},
 "off": null}
```

`desk`: exactly six keys, the first five `views._desk`'s own `state`, `can_ask`, `ask_word`, `asked` and `busy`
(`busy` `{"since", "text": "Asking", "when"}` while a run is under way); `fail` the desk's `note` exactly when it
says the desk's own run failed: "Could not ask at 10:04 AM: ...", a run that got no answer, with no answer in hand
or after the one in hand; else null. A failed `routes` child's reason inside a kept answer ("the trade reader does
not know this ship"), which Cargo's desk words as a "failed" note too, never reaches Trade: Trade is about the
margins, and a routes child's failure belongs to Cargo (the lead's ruling on T1025's finding 2, Dec 18). No other
desk note reaches Trade either (the no-ship sentences stay on Cargo's desk). `margins`: `views.margins_block` as stage MG3 built
it, on the answer in hand (`views._held`): its margins part's `obj` when that child answered (exit 0 or 4),
else the failed child's `reason` ("the reason is not known" without one); the answer's `for.system`, the hint's
`system`, the desk's rule for `here`, the clock, the answer's `asked` and the pin's key. With the desk off (the
hint an object whose `enabled` is not true) `desk` and `margins` are null and `off` "The trade desk is off. Turn
it on in Settings, under Trade desk." (`views.TRADE_OFF`); with no hint at all (a replay), the same with "A replay
has no trade desk: it never goes online." (`views.TRADE_NO_HINT`); else `off` null. A fault costs its key only
(each of `desk` and `margins` in a guard of its own): `margins` null, or `desk` null with `off` null. Tests:
`tests/test_views_trade_view.py` (`tests/test_views_trade.py` is Cargo's trade keys, stage CG1b).

### The status pages: `ship`, `me`, `game`

Plan T1049 section 7, stage EV (T1054). In `views.MODELS`, not yet in `plan.VIEWS`: no pick reaches them before their page
stage. The model is `{"view": name, "status": {"page", "title", "sub", "stale", "note", "sections"}}`:

```json
{"page": "ship", "title": "Invented Maker Invented Ship", "sub": "Invented Maker · Spaceship · In flight",
 "stale": false, "note": null,
 "sections": [{"key": "flight", "title": "Flight", "tier": 1, "cells": [
    {"k": "alt", "label": "Altitude", "kind": "figure", "text": "1,250 m", "tone": null, "mark": null},
    {"k": "landed", "label": "Landed", "kind": "lamp", "state": "off", "text": "IN FLIGHT", "tone": null},
    {"k": "boost", "label": "Boost", "kind": "gauge", "text": "74%", "fill": 0.74, "tone": null, "mark": null}]}]}
```

- **Sections**, in order, each left out when its message is absent. Ship: `flight`, `doors`, `ship`, `power`, `lamps`,
  `assists`, `weapons`, `settings`. Me: `vitals`, `surroundings`, `seat`. Game: `client`, `network`, `server`, `stream`. `tier` 1
  to 3: the page's fit drops 3 first, never 1. The cells, their labels and order are the tables in `views.py`.
- **Cells:** `k` (unique in its section, the same in every message), `label`, `kind` and, by kind: `figure` `text`, `tone`,
  `mark`; `gauge` `text`, `fill` (0 to 1, null not known), `tone`, `mark`, and on Video memory `of` ("of 9,285 MB"); `text` `text`,
  `tone`; `lamp` `state` (`on`, `off`, `unknown`), `text`, `tone`; `weapon` `lamps`, three `{"label", "state"}`.
  `text` null is the page's `?`. `tone` null, `warn` or `bad`; `mark` the word beside a toned value (and `ENGAGED` on Boost).
- **Texts** with a catalog id are CIG's own (the model's `cig`), never formatted here. Tones come from
  `readouts.LIMITS` (Me), the stats panel's judging (Game: `Ctx.stats_limits`, None the recommended pairs), CIG's lamp states and the
  band's rules (doors, CrimeStat, `boost.critical`).
- `weapons` has `more`, the weapons beyond the eight cells. A weapon's label is the game's name and size when the
  reference tables have its class (`RefData.ship_weapon`), else the class in words.
- `title` (the ship's name), the maker in `sub` and the preset's cell are texts the game sent, on Ship only; with
  `telemetry.texts` off the ships table's name, no maker, "Preset 1". Me's title is "Seated · Pilot", Game's the game's state.
- `note`: "No readings from the game" (no model, or one without these fields), "No ship: you are on foot", "No ship: you are in
  EVA", "No ship", "No reading of you yet", "The game's Debug Info option is off" (Game, which then keeps State, Mode,
  Pause menu and Stream).

**`free`**, on `now`, `travel`, `combat`, `mining`, `salvage`, `cargo` and `mission` alone, and only from a model with stage EM's
keys: `{"stale", "sections"}`, the very sections of the pages: in a seat `flight`, `doors` (Combat: `weapons`, `lamps`, `flight`,
`doors`), on foot and in EVA `vitals`, `surroundings`; null when none is left. The page draws them at the view's foot while it has room.

### `reference`

| Key | Notes |
| --- | --- |
| `mode` | `flight`, `mining` or `salvage`: the cards' tab to open on (`view.mode`). |
| `auto` | The view the rules would show (`view.auto`), for the way back. |

```json
{"view": "reference", "mode": "salvage", "auto": "salvage"}
```

The strip, alerts and timers are built as on every other view.

A model the rules did not choose (a hand pick of a view with nothing to show) has the same keys
with nulls and empty lists. A model that failed to build is `{"view": "<name>", "unavailable":
true}`: draw the view's frame with nothing in it.

## Limits the log cannot push past

A line is data: whatever it holds, reading it takes a bounded time and the state keeps a bounded
amount.

- A record's text is cut to 2,048 characters before any pattern sees it, and a marker's fields
  (contract names, titles, places) to 200. Every pattern on a line is bounded or linear; a
  60 KB line of any shape is read in a few milliseconds.
- A contract marker line whose fields run past 200 characters records no contract at all: the
  cut takes off the field's closing bracket, so the line no longer reads as a marker. A title
  over 200 characters from a notice is not looked up in the contract table (that contract
  stays unmapped), and a place text over 200 characters is not looked up in the name table.
- At most 30 contracts are kept (`config.MAX_CONTRACTS`): ended ones go first, then inactive
  ones, then the oldest; the newest is never dropped.
- **Other players' names.** A name is cleaned of control and bidi characters before it is
  stored. Up to 1,000 are kept; past that the oldest 500 are forgotten, but only after every
  text the state still holds has had them replaced by "another player", with one pattern of all
  the names, so a handle is replaced whole (names that differ only in case, or in letters the
  pattern takes as equal such as a long s and an s, share the pattern, so a kept "Bob_Q" never
  cuts a kept "bob_q-Smith" in two). The reader's lines lose them too: the lines waiting for
  `take_lines()` at once, its list of every line (`timeline`) when the list is next read. When a
  new session starts in the same file (the game emptied it, or a session line inside it), the
  old session's lines still held by the reader are scrubbed with the old session's names before
  its state is replaced. A forgotten name met later in a text that teaches nothing is still
  hidden in output while it is among the last 50,000 forgotten (kept as 8-byte hashes, 0.8 MB at
  most), when it is made of the characters a handle can have (letters, digits, `_` and `-`, a
  `-` anywhere, leading, trailing or doubled included). That lookup runs only after more than
  1,000 names were met, costs a time linear in the text, and makes at most 8 lookups per `-`
  part plus 64 for a run (`state.HIDE_BUDGET`); a run that would need more is replaced whole from
  that point. A part makes at most one lookup per number of `-` parts the names held have, so
  that happens only when they have more than 8 different numbers of parts, which takes a name of
  9 parts or more. A name met again is learned again.
- **Notices and contracts that can name a player** (the game's shapes are listed in
  `scdash/law.py`: the law, comms, parties and groups, the party and friend toasts, money sent
  between players, service beacons and their contracts, player bounties; none of them but the
  ship channel's is seen in a log). The state words each known shape without the other party's
  name: "Crime committed: Trespassing against someone", "Attacked: another player committed
  Battery (First Degree) against you", "Victim: someone", "Another player has joined the party
  or group", "A party member disconnected", "Another player wants to send you money", "Your
  service provider has arrived", "A rescue beacon from another player", "Another player
  accepted your rescue beacon", "Friend Request: another player". A known shape is never taken
  for a tutorial tip, so it is always a feed line.
  - **Contracts.** A service beacon's objectives name the player who set it, and a player
    bounty's title and objectives name the player hunted. In such a contract (known by its kind,
    its marker names or its title, `law.player_contract()`) an objective of a known shape is
    worded without the name and the name is learned: a beacon's in its own words ("Rescue the
    player who set the beacon", "Escort the player who set the beacon until the contract is
    completed"), a player bounty's as "the target" ("Locate the target", "Neutralize the
    target"). An objective of any other shape reads "An objective the dashboard does not show
    (it may name a player)" and is counted in `withheld`, unless it is one of the game's own
    nameless objectives ("Stay at Current Location."). A player bounty's title reads "Apprehend
    Suspect: another player" or "Escapee Bounty Assignment: another player". The player
    contracts are the service beacons (kind "service beacon", their mission titles, the markers
    ReviveBeacon, BeaconContractGenerator, ServiceBeacon…) and the player bounties of generator
    NorthRock_PVP (template PVP_KillPlayerBounty, their titles, the Bounty Hunters Guild's
    Suspect Apprehension and Fugitive Recovery certifications among them); the Guild's other
    certifications and bounties have NPC targets and are not. In a contract the log has not
    placed (no title, no marker: one accepted in an earlier launch), an objective of a known
    shape whose slot could be a handle reads "… the target" and nothing is learned; when the
    contract is placed later, its objectives are worded again from their text as read: as a
    player contract's, or as written for any other kind. In a contract of another kind nothing
    changes.
  - A crime's name is shown only when it is made of the words of the game's crime names, else
    "a crime".
  - A notice of one of these families in a shape no pattern reads is never shown as written: it
    reads as its family's neutral text, "A law notice the dashboard does not show (it may name a
    player)", "A comms notice …", "A party or group notice …", "A money transfer notice …" or
    "A service beacon notice …", and is counted in the state's `session.withheld` (the
    summary's `withheld`): above zero, the game logs a shape the dashboard should learn. Every
    text under a known toast title is of the title's family. A tip-shaped one ("Topic: a long
    sentence", whose topic carries the family's cue) is never shown, as every tip, and is counted
    apart in `session.withheld_tips` (the summary's `withheld_tips`).
  - A notice whose whole text is one word that can be a handle reads "A one-word notice the
    dashboard does not show (it may be a player's name)" and is counted in `withheld` (the
    game's `hud_law_InfractionWarning` is "%ls", and what it holds is not known).
  - The game's own texts of these families that name nobody ("You have left the party.",
    "Party Disbanded: Leader Disbanded Party", "Your Rescue Beacon has been accepted. Assistance
    is on the way.") are shown as they are and not counted: `law.NAMELESS_TEXTS` holds 81 of
    them under 87 `global.ini` keys.
  - A word is learned as a name only from a name slot of a recognized shape, when it can be a
    handle (letters, digits, `_`, `-`, 3 to 60, at least one letter) and is no word of a place,
    jurisdiction, maker, ship, commodity, shop or contract giver in the reference tables, no
    plural of one ("Drakes"), and not on a short stoplist ("the", "your", "player", "security",
    "officer", "captain", "turret"…): a victim of more than one word is never learned. A word the
    parser can only guess at (a shape it does not read) must also be no word of the game's
    notices (`scdash/notice_words.txt`, 3,189 words read from `global.ini`: "Share",
    "Contract", "Beacon", "Request").

Known limits, not fixed:

- A player whose handle is a common word ("Long", "Forest"), learned from another kind of line
  (a killer, a channel owner), has that word replaced in other texts too: "MIC-L2 Long Forest"
  can read "MIC-L2 another player Forest". The scrubber errs toward hiding. From law and comms
  notices such a word is never learned.
- A one-word NPC victim that is no game word, no plural of one and no role on the stoplist may
  be learned as a name, with the same effect.
- A forgotten name that is not made of handle characters (a killer's name with a space, a dot
  or an accent) is taken out of every text held when it is forgotten, but not out of a text met
  later. Real handles are made of handle characters.
- Two names that overlap in one text ("Bob-Smith" and "Smith-Jones" in "Bob-Smith-Jones") are
  replaced as far as the first goes: "another player-Jones" (the pattern replaces the longest
  name at the leftmost place, as a word would be).
- A notice of a family with no cue the parser knows (an invented "<name> Hurston", "<name>'s
  Hangar") is shown as written: the families are only as complete as the game text read.
- The shapes of the objectives a player bounty uses are not in the game's text: the generic
  bounty objectives ("Locate <target>", "Neutralize <target>", "Locate and neutralize
  <target>") are assumed, and any other objective of such a contract is withheld.
- An alert counted from its event's time shows while `now` is before that time (a clock behind
  the log's); a reread still raises nothing old.

## What is unverified, and how it is marked

None of these line shapes is in the project's record of the user's logs; each is in the game's
own text, or read by other tools. The code marks each where it is defined,
the tests on them say "unverified" in their names, and their samples are `tests/samples/built_*.log`.
Lean on them lightly in the design.

| What | Where it shows | Marked in the payload |
| --- | --- | --- |
| Hauling drop-offs ("Deliver 0/177 SCU of … to …"), and the per-drop index | Cargo `stops`, `this_stop`, `contract_total` | `verified: false` on each stop; `cargo.unverified` |
| The user's kills (killer id on `<Vehicle Destroyed>`; crippled at level 1) | Combat `tally.destroyed`, `tally.crippled` | `tally.kills_verified: false` |
| Contract failed or withdrawn notices, `CompletionType[Fail]` and `[Deactivate]` | Alerts, contract `status` | none; the words are the game's |
| Objective failed or withdrawn | Contract objectives, `state: "failed"` | none |
| The law notices: CrimeStat, crime committed, a crime against the user, fined, impounded, monitored space down | Alerts, Combat `law` | none |
| Pay ("Awarded <n> aUEC") | Contract `reward`, Cargo `earned`, alerts | none |
| A commodity sale's quantity read as SCU (the line prints no unit; other tools read it as SCU [ref: SC-Game-log-Parser]; the box data beside it fitted that reading in neither sale looked at, 2026-11-26 and 2026-12-02, while the price of 2026-12-02 fits it: 75,942 aUEC for 8 is 9,493 a SCU, against 10,000 for Agricium at that terminal [ref: UEX, its row of 2026-11-27]) | A session summary's `trade` rows. The feed and Selling `sold` give the number as logged, not as SCU: "Sold Agricium (8 as logged) for 75,942 aUEC" (T183, T186) | a summary trade row's `scu_verified: false`; `selling.unverified`, while a line shown gives a number as logged |
| A death read from the body item, which starts a burst of its own (gear lost alone is no death), and only when the body is the user's: its id is the id of the body the game last gave the user, or, with no such id in the log, a death marker came before it (thrown out, downed, emergency services, a crash). A burst for another character's body starts with a body too [seen 2026-12-02, T194]; every death seen so far was in a ship, so the rule is unchecked on foot | Deaths, the Dead alert | none |
| The telemetry readouts the user has not compared with the cockpit: QT fuel (below), the Main power lamp (`power.main`, the master power rocker), and the readings the band is chosen by (the seat and the vehicle's class). All were read from two recordings of one ship, the Golem, in the pilot's seat [seen 2026-11-27]. Compared and found right by the user: the Decoy and Noise counts in the Liberator (2026-12-01; the seat is taken to be the pilot's), and in stage 5 in the Golem OX (2026-12-02: "the gauge indicators all seemed to work, except i did not see gauge for QT", "all the switches seemed to work") H2, speed, decoupled, gear, VTOL, Lights, LAMP, the Wpn, Thr and Shd lamps and the balance | `readouts`, Combat `telemetry` | `readouts.verified: false` until the user has checked them all (`telemetry_readings.VERIFIED`: every reading named here as compared) |
| That the quantum fuel is ever sent: never in the recordings, a quantum jump included [seen 2026-11-27], other tools read it as 0 on 4.10 [ref], and no QT row showed in the user's session of 2026-12-02 in the Golem OX (their report), through a quantum jump to New Babbage (8:08 to 8:10:50 AM [seen in `Game.log`]; why is task T164's); the page has no QT row until a patch sends it above 0 | the QT row under H2 | none: no row at all |
| The quantum-jump rule (`speed_limiter` on and `esp` off, both the `.active` parts, with the quantum drive's light lit, the engines powered and both shield flags off; T292, read off the recordings of 2026-11-27, 2026-12-04 and 2026-12-05: 13 jumps in three ships, 23 stretches of the old pair that were no jump); `jump` is null, not known, when the pair holds and one of the other four is not sent | `readouts.ship.speed` blank | none |
| The seat from the stream when leaving a seat: neither recording has it; the vehicle part is said to stop and `locomotion` to read on foot some seconds later [ref] | The view rules, `strip.ship` | none |

Also from the reference tables, each with its own caveats there: a contract's kind when its
contract name is not in the table (generator, title and rules steps), a ship's cargo grid (some
from a cargo-grid record tied by name), refinery bonuses and prices (crowd-reported, dated).

## Additions to the state (`State.to_dict()`)

`State.tally_recent(n=3)` (stage CB1, ruling U83; not in `to_dict()`): copies of the tally's vehicle rows
whose level is crippled or more, `[{"t", "class", "level", "side"}]`, the newest first, at most `n` (a
whole number from 0 up; anything else gives `[]`). A vehicle is one row, at the highest level it reached
and that line's time; `side` "kill" (the user's) or "lost" (a ship of the user's). The rows start again at
each game launch and keep the newest 100 vehicles. Combat's `tally.recent` words them.

The ground of a planet laid out in one file (Nyx I, T1074 and T1075): `surface`: null away from such a planet, else {"planet", "region", "town": place keys or null, "in_town", "site", "t"}. `quantum.target`: the planet's code when the log gave its number. Mining view: `ground` {"title", "rows": [{"ground": "arid", "share": "87%", "ores": [{"name", "picked"}]}]}, only near a town of a ground planet. Now: `site` {"at", "rows": [{"k": "People" | "Weapons" | "Pads" | "Services", "text"}]}, only on such a planet (in no town, Services alone); `location.region` beside `body` in a town. Travel: `go` {"at", "lines"}, only with no destination, in the system of such a planet, with an ore picked that stands there.

The names the star map shows (T1081). Mining `ground.town`, Now `site.town`: the town's own name where the title has the map's; absent otherwise. `picks.place.town` {"key", "name", "map", "guess", "region", "hall", "text"}, only on a picked town. Stored `picks.place.town`: its place key, absent without one. `RefData.boards()` has `sites`.

Places by their number (T1080): `surface` gets `"at"`: the place key of the site the quantum drive brought the user to, or null; its town and region are then `town` and `region`, `in_town` true. `location.docked`: in the place's landing zone, from the number line on. `location.how` "inventory" with `docked` false: inside a place with no landing. Now's `where`: the site's name first, then "town, region, planet".

`ships_lost[]` (state and summary) since T1083: `credited_other`, true when the log names another player as the killer of the
user's own self-destructed ship. The feed, the alert "Ship lost" and the timeline then say "self-destructed, credited to another
player", never the name; not said when the killer is the user, the ship itself, an entity whose name ends in its id, or nobody.

New keys, all scrubbed like the rest: `tally` (`destroyed`, `crippled`, `lost`, `downed`), `law`
(`{"t", "kind", "text", ...}`: `crime`, `crimestat`, `attacked`, `fined`, `impounded`), `rewards`
(`{"t", "amount", "mission_id"}`), `ship_left` (`{"name", "vehicle_id", "class", "t", "code",
"body", "where"}` or null), `unmapped_contracts`. Contracts gain `kind`, `view`, `setting`,
`giver_name`, `type_name`, `lookup` (which step of the table's lookup answered), `unmapped`,
`touched` and `reward`; their objectives gain `done` and `stop`. `ship` gains `info` (`class`,
`name`, `job`, `note`, `fleet`, `cargo_scu`, `kind`, `variant`, or null). The `name` of `ship` is
the ship channel's name; a ship the state knows from its vehicle lines alone (no channel notice) is
named by the reference's name for its class, the fleet's and else the game's table's ("Anvil C8R
Pisces Rescue", "Drake Golem Teach's Special"), and by the class's words only for a class the table
lacks (`State._class_word`; plan T442 R7: until then by the class's words, "Anvil C8R Pisces"). So is
`ship_left.name` and the feed's line for a ship no channel named. A vehicle (`vehicles[...]`) is
never given such a name: only a channel names one. Whether a channel's name is a class's is asked
through the table first (`RefData.ship_fit`: the class's own name, then the words rule, R1), and a
channel-left notice is the record's when the names are equal or the same by `names.norm` and not
empty (R9).
Trade rows gain `at`
(the inventory location before the line), `shop_info` (`kind`, `name`, `place`, `place_name`,
`place_from`), and for commodities `commodity`, `scu`, `per_scu` (purchases) and `scu_verified`.
`zone` gains `monitored_down` and `t`; `monitored_down` is reset on a return to the menu, a
server join and a disconnect. An open quantum target is closed by a return to the menu, a
disconnect, a server join and a respawn, so it no longer brings the Travel view back.
`session` gains `withheld` and `withheld_tips` (the counts under "Limits" above). `stay` (PLAN
T277 §4.9, built in stage P1 for the place pick's drop rule) is `{"place", "t", "docked_t"}` or null:
the unbroken time at one place key (`names.place` of the location's code). It starts at the first
location event with that key (`t`); a walk between zones or a new code of the same place continues
it (and starts one after the menu). A location event is one that sets the location anew (a
docking, a quantum arrival, a place named for the first time) or confirms it from inside (a walk
between zones, a new code of the same place); a storage-screen line at the code the user is
already docked at is not one. The stay ends when the location is left, the key changes, the user
leaves the world (the session's game leaving `in_game`: the menu, a disconnect, a quit), and at
every respawn: when the respawn keeps a location that is not left, a new stay starts there with
`t` the respawn's own event time (its `Spawned!` line, so that nothing logged before a respawn
falls inside the stay after it) and `docked_t` null, else the stay is null. An undocked location (a
quantum arrival) has no line for leaving it, so its stay lasts until one of the other ends.
`docked_t` is the time of the stay's **arrival**, and null while it has none: a location event
that sets a docked location, where the location just before it was not a docked, unleft location
of the same place key, and whose landing was made in play (the `Update Inventory Location` line
that last changed the landing id from zero or none to a non-zero value came while the session was
`in_game` and no incident was open, every later line that changed it straight from one non-zero
value to another came so too, and since the first of those lines there was no respawn and the game
did not leave `in_game`); the landing id is gained when the ship enters the place's landing zone,
in flight, so an arrival is the zone entry and not a touchdown (the arrival event follows the
landing line by at most 12 ms [seen in 53 arrivals, 2026-12-06]). So a log-in at a
station and a re-join after the menu (the
game writes their landing line a few ms before `Spawned!`), a respawn's place (written while the
user is down, or again seconds after `Spawned!`) and a place named with no landing line seen leave it null, and leaving and docking
again at the same code starts a new stay with a new `docked_t`. `mined_t` (PLAN T277 §4.9, stage
PR) is the time of the session's **first** mining evidence, or null: the first event after which the
ship record was the user's own, aboard, with the ship table's job `mining` (`ships.hand.json`: the
fleet entry of the ship's own class, and nothing else), or a `seat_left` line naming a vehicle of a
class with that job. It never moves
once set, is null in a session with neither, and is reset with the session; no value of the
telemetry stream sets it. The `refinery_here` rule compares it with `stay.docked_t`, and asks that
`ship_left.t` is not earlier than `stay.docked_t`: a pilot seat left at or after the arrival
(NP-R63). `stream`
(stage 6b-A) is `{"port", "t"}` when the log's start-up block announced the game's telemetry
stream (`127.0.0.1:2942 [Insecure]` after the service's name, in the start-up block, before
the game's first front-end request and its first `Spawned!`; the first one counts), else null: a log fact, the reader's gate and port. No reading
from the stream is ever in the state. `server` is
`{joined, count}`: when the last server was joined and how many were. The shard names (`shard`,
`shards`), which say which servers the user was on, are in the private form only
(`to_dict(private=True)`); the feed line reads "Joining a server", and the summary's `servers`
(in `data/sessions/`) is the count. `timeline` still prints the shard names (a local console
tool). The summary's fields are listed in `scdash/summary.py`, whose docstring says what three
of them do not prove: `start_local` is the launch time from the log's backup name, not `start`
in local time; a null `profile_loaded` means no load line was seen, not that no profile was
loaded; and a trade row's `scu` is unverified unless its `scu_verified` is true.

**Stage FW4.** Two new events from the game's mission service
[seen: 4.10.3 logs, 2026-12-05]: `objective_upserted` (`mission_id`, `objective_id`, `state` as
printed, `flags`: at most 8 words of at most 40 characters) from `<ObjectiveUpserted>`, and
`mission_ended_push` (`mission_id`, `state`) from `<MissionEnded>`; a line of another shape is
unreadable. Neither, nor `mission_ended` (`<EndMission>`), keeps the handle or player id that line
prints. What they do: **a push never opens a contract** (one for a mission the state does not hold
adds 1 to `session.pushes_unheld`); `MISSION_OBJECTIVE_STATE_INPROGRESS` counts its objective id
and touches nothing; `MISSION_OBJECTIVE_STATE_COMPLETED` counts it and completes the objective of
that id while it is active (its state, its done time, the touch; the contract's current `objective`
is not worked out again, as the "Contract Complete" notice does not: ruling L5; no feed line);
`MISSION_STATE_COMPLETED` ends the contract as complete unless an end line ended it already (its
feed line as `<EndMission>`'s for a completion; a later `<EndMission>` then keeps its `end_reason`
and says nothing again); `mission_left` (`<PlayerLeft>`: the user's own player id, compared and never output) ends an
active contract as abandoned, one dropped (its `<EndMission>` follows and says nothing again) as well as one left behind
with the server, which gets no other line; **any other state word only adds 1 to `unknown_states`** (top level, a word
to a count, at most 20 words, a word cut to 64 characters) and ends nothing. Contracts gain
`pushes` (`{"in_progress", "completed"}`: distinct objective ids, at most 64 each) and `worked_t`:
the event time of the last objective notice on it (new, complete, failed, withdrawn) or completed
push, except one less than `state.ACCEPT_BURST_S` (60 s) after the contract's accept (a contract
with no accept has no burst); null until then. `bought` (top level) is the newest commodity buy
whose `result` is null or "Success" with no such sale of the same resource after it: `{"commodity",
"resource", "scu", "price", "per_scu", "at", "t"}` (`at` the inventory location code), else null;
worked out again at every commodity buy, commodity sale and shop result, and reset with the session.
Each of `vehicles` gains `own` (true once the user's own ship record was tied to its id; it never
goes back) and `last` (`{"event", "t", "at"}`: the kind of the newest of `quantum_target`,
`ship_retrieved`, `seat_left`, `stowed` and `vehicle_destroyed` that named it, its time and the
location code then, or null). The summary gains, per contract, `objectives` (`{"done", "open",
"failed"}` by state; a withdrawn one in none), `pushes` and `worked`; at the top `unknown_states`,
`pushes_unheld` and `bought` (its `at` as `{"code", "name", "place"}`); per ship row `own` and `last`
(`{"event", "t", "place"}`). `schema` stays 1; an older summary without them reads as before.

**`hold`** (plan T964 H-L1, stage SW2b): `scdash/hold.py`'s `summary_block`, from the state alone (no carried lot,
no `gone`). `lots`: this session's lots still open at its end, newest buy first, at most 12: `{"id"` ("h" and 24
hex digits, `hold.lot_id`: a digest of the buy's time to the millisecond, the resource id in lower case and the
logged quantity text, so the summary's `trade` row gives it again), `"t"` (ISO), `"resource"`, `"commodity"`
(the table's name, else "?"), `"scu"`, `"left"`, `"left_sure"`, `"paid"` and `"per_scu"` (the buy line's logged
price, before the kiosk's loading fee, which the line does not include), `"place"` (the trades block's place name,
`State.shop_info`'s `place_name`, or null), `"auto"`, `"ship"` (`{"class"}` or null; no vehicle id),
`"sales"` (`[{"t", "scu", "sure"}]`, what was taken off it, at most 20)`}`. `sales`: the part of each counted
sale that no lot of this session took, oldest first, at most 40 (the newest): `{"t", "resource", "scu"` (null:
an amount that could not be read)`, "sure", "ship": {"class"} | null}`. `lost`: `State.lost` without the ids,
`[{"class", "t"}]`, at most 20. A summary written before SW2b has no `hold`.

```json
"hold": {"lots": [{"id": "h5f0c2a9b7d3e4f6a8b9c0d1e", "t": "2026-12-17T02:07:57.000Z", "resource": "93c8b7df-...",
                   "commodity": "Beryl", "scu": 62.0, "left": 62.0, "left_sure": true, "paid": 620000.0,
                   "per_scu": 10000.0, "place": "Levski", "auto": true, "ship": {"class": "DRAK_Golem_OX"},
                   "sales": []}],
         "sales": [{"t": "2026-12-17T03:02:10.000Z", "resource": "...", "scu": 30.0, "sure": true,
                    "ship": {"class": "DRAK_Golem_OX"}}],
         "lost": [{"class": "DRAK_Golem_OX", "t": "2026-12-17T03:41:00.000Z"}]}
```

**T787 (plan T781 §4.6, stage K3): the item in the user's hand.** Three new events from the
`<AttachmentReceived>` lines that are not the body's [seen 2026-12-14: the user's 101 logs]: `item_drawn`
(`player`, `item_class`, `item_id`) for `Port[weapon_attach_hand_right]`, `item_head` (`player`,
`item_class`) for `Port[module_attach]`, and `item_stowed` (`player`, `item_id`) for any other port. The
parser passes a head's line or another port's line on only while that player has an item drawn, and
another port's only for that item's id: its memory of each player's drawn item (`EventParser._hand`, at most 8 players, the oldest dropped first but never the session's first player on a hand or body line, taken to be the user [verify]: T799) ends with the stow, the player's body line and a new session. So the magazine, optics,
canister and pocket lines of a session (about 125 attachment lines in all) make no event. A line whose
class or port is not `[A-Za-z0-9_]{1,120}`, whose id is not `\d{1,20}`, of another shape, or longer than
1,000 characters (`events.MAX_ATTACH`; the longest real one is 313) makes no event and counts as nothing;
the body's line makes `body_received` as before. New top-level key `held`: `{"class", "t", "head"}` or
null, the item in the user's right hand. A draw sets it (`head` null); a head's line at most 50 ms after
the draw of the item held (`state.HEAD_MS`, in whole milliseconds) sets `head` to the head's class
(`grin_multitool_01_salvage_repair`, `grin_multitool_01_tractorbeam`); the held item's id on any other
port clears it (the stow: `wep_stocked_2` / `_3`, `utility_attach_1` / `_2`, `wep_sidearm`, a pocket,
the left hand); another draw replaces it; the user's new body, a quit and the session's start clear it.
A line naming another player than the user (`State._mine`) changes nothing. **The item's id stays inside
the state:** it is in no `to_dict()` (either form), message, `state.json`, summary, feed line or
recording. Any item counts (a drink, a magazine dragged to the hand, a rifle): which classes are tools is
stage K4's. The message's `state` carries `held`; the page draws nothing from it yet. Known limits: an
item dropped, sold or stored from the hand writes no stow line [verify], so it reads as held until the
next draw, body or quit; a head changed while the tool stays in the hand is not seen (its line comes
later than 50 ms after the draw). Seen in the logs beyond the plan [seen 2026-12-14]: the multi-tool is
drawn under two classes, `grin_multitool_01` (18 draws) and `grin_multitool_01_default_salvage_repair`
(17), each followed by its head's line; and 10 hand lines carry the class `Default` with
`Status[local]`, each followed within 3 s by a real item's draw (an item taken from the inventory screen).
The tests are `tests/test_state_held.py`, over `tests/samples/held/held_tools.log` (a folder of its own,
so that the tests replaying every sample do not take it up).

**Plan T964 stage SW2a (H-E1 to H-E5, H-S1 to H-S4): the commodity kiosk's lines.** Three new events from
lines of `CEntityComponentCommodityUIProvider` the service ignored before [seen: the user's logs to
2026-12-17]: `kiosk_ship` (`vehicle_id`, digits as the state's vehicle ids) from `LoadSelectedShipBindings`'s
`Sending VehicleCargoDataRequest for vehicleEntityId[<id>]`, logged when a ship is chosen on a commodity kiosk
and again after each buy (that tag's "Getting location manager ..." line is no event); `kiosk_item` (`shop`,
`name`, `boxes`) from `AddPlayerCommodityItem`'s `AddingCommodityBox ... shopName[..] commodityName[] Cargo Box
Data:  [boxSize[b] | unitAmount[n]] ...`, one line of the kiosk's list of the boxes in the selected place, one
line a commodity, with no commodity name (`commodityName[]` on all 1,796 lines seen, so `name` is null);
`boxes` is the line's pairs in order as `(size, count)`, at most 8 (`events.KIOSK_MAX_PAIRS`; the most seen is
3), and a line with no pair or a size that is no number is no event (the shop's offer list,
`LoadShopInventoryData ... AddingCommodityBox`, stays `shop_offer`); and `kiosk_location` (`location_id`) from
`ClSetSelectedPlayerLocationInfo`'s `Selecting location with item(s) for LocationId[<id>]`, the place the list
was for: the ship's id after a ship line, and also `0` [seen] (that tag's `[Error]` "was not found in location
data" line is no event). An id is 1 to 20 digits, else no event. `commodity_buy` gains `auto_loading` (true for
`autoLoading[1]`, false for `[0]`, else null) and `boxes_scu` (the total of the line's box pairs, size x count,
null with none or with a pair whose size is no number); `commodity_sell` gains `auto_loading`, `mode`
(`transactionMode`'s text, cleaned, at most 40 characters, null when absent or empty) and `boxes_scu`; its `box`
text is as before. The new fields come last with a default of null, so an older event dict reads as before. No
new event or field keeps the line's `playerId`, `shopId` or `kioskId`; texts are cleaned (`words.clean_text`)
and cut (`events.MAX_FIELD`).

New top-level keys. **`kiosk`**: `{"ship", "ship_t", "items"}`, the kiosk now: `kiosk_ship` sets `ship` and
`ship_t` and empties `items`; each `kiosk_item` appends its line's total (one number a line, the sum of size x
count, at most 40 lines); `kiosk_location` uses `items` up in every case and, when its id is `ship`, records
them as that ship's newest list. Leaving the world (the menu, a disconnect, a quit), a respawn and a new launch
reset `kiosk`. **`kiosk_t`** (plan T998 M-R3, stage MG4; beside `kiosk`): the event time (ISO) of the newest
commodity-kiosk line of any of four kinds, `kiosk_ship`, `kiosk_item`, `kiosk_location` or `shop_offer` (the
kiosk's offer list, `LoadShopInventoryData`, which makes no feed line), or null; null at the start and wherever
`kiosk` is reset. The rule `kiosk` reads it. The offer list counts because a kiosk can open with no ship line:
of 15 openings in the user's logs to Dec 18, 3 had none [seen, counts only]. **`kiosk_lists`**: vehicle id -> `{"t", "stacks"}` (the list's time and its line totals,
sorted), the newest list of each ship, at most 8 ships (`state.MAX_KIOSK_LISTS`), the oldest list dropped first
(a ship listed again moves to the newest place); a list for another place (`LocationId[0]`) is not recorded and
the kiosk's ship stays; reset only with the session. The list can lag a buy by a few seconds (an empty list 2 s
after a buy, the buy's boxes in the next one [seen 2026-12-07]); it is the kiosk's view, a check, not a
record. **`lost`**: `{"vehicle_id", "class", "t"}` of each `vehicle_destroyed` line that the state takes for
the user's own ship (its rule for `ships_lost`) **and** that reaches the destroyed level (`level_to` 2: a
crippling keeps the ship and what it holds), whatever the reason, at most 20 (`state.MAX_LOST`), reset with the
session. Commodity trade rows gain **`auto`** (the line's `auto_loading`) and **`ship`**: the kiosk's ship when
its `kiosk_ship` line was at most 900 s before the trade line (`state.KIOSK_HOLD_S`, event times), else null,
and on a buy only when `auto` is true (a manual buy goes to the local inventory, not the ship); a sale's `ship`
follows the same 900 s rule whatever `auto` is. Sale rows also gain **`mode`** and **`boxes_scu`**. No existing
key of a trade row, `bought` or the feed changes value, and the kiosk's events make no feed line.

What the sale lines show [seen: every logged sale to 2026-12-17]: the 51 sales of refined ore at New Babbage's
TDD have `autoLoading[0]`, `transactionMode[ResourceContainer]` (once `Entities`) and a bare `quantity` that
equals the boxes' total in some lines and not in others (part-filled ore boxes); the one sale of kiosk-bought
cargo out of a ship (2026-12-17) has `autoLoading[1]`, `transactionMode[ResourceContainer]`, a `quantity` equal
to the boxes' total (31 x 2 = 62), the whole load in one line, the kiosk's ship line 11 s before it, the list
before it showing the load and the list after it empty. The plan decides nothing on `auto_loading` or `mode`.
The tests are `tests/test_state_kiosk.py`, over `tests/samples/kiosk/kiosk_hold.log` (invented lines in the
real shapes, in a folder of its own like `held/`).

## The message and the endpoints

*Added 2026-11-28 with the service's wiring (`scdash/service.py`, `scdash/server.py`), and
corrected after its review's fix round the same day. Read from the code and checked by
`tests/test_wiring.py`, `tests/test_server.py` and three real sessions replayed through the
service; every answer quoted in the endpoint table below was also seen from a running instance
(a temporary data folder, a free port, a sample log, 2026-11-28), except the 503s, whose windows
are too short to hit by hand: those are read from the code and checked by `test_wiring`
(`FirstRead`, `StopAndChanges`, `LockAndCatchUp`).*

### The message

One event-stream message (`event: state`, one JSON line) on `GET /api/stream`, and the same text
on `GET /api/state`:

```json
{"service": {"mode": "live", "pid": 4242, "started": "2026-11-26T23:05:00.000Z", "game_running": true,
             "game_since": "2026-11-26T23:11:20.000Z", "log_found": true, "replay": null, "terminal": false,
             "theme": {"base": "0,0,255", "rev": "r0f89c01b895e", "accent": "base", "pale": 0.0,
                       "pale_light": 0.0, "appearance": "dark", "fixed": false},
             "page": {"orientation": "auto", "controls": "hide"},
             "actions": {"state": "ready", "rev": 1, "has_list": true, "build": "4.10.201.48085",
                         "generated": "2026-11-28", "reason": null}},
 "clock": {"rate": 1.0, "real": 0, "virtual": 0, "session_end": null},
 "flags": {"hangar_stuck": false},
 "state": {"schema": 1, "session": {"…": "…"}, "feed": ["…"], "…": "…"},
 "board": {"schema": 1, "view": {"name": "mining", "…": "…"}, "model": {"…": "…"}, "…": "…"},
 "hands": {"context": "rig", "since_s": null, "title": null, "name": null, "head": null, "keys": null,
           "groups": null, "total": null}}
```

**`hands`** (stage K4, plan T781 §4.6, §4.7): what the user's hands are on, at the message's top level
beside `board` (the page reads it there; `board.build` makes it as the payload's `hands`, and the service
lifts it out of `board`). Never null: `{"context": "none", …nulls}` in a board that failed to build.
`context`: `ground` (the stream's pilot seat of a ground vehicle: `ship.type` "GROUND", or a class
`ships.json` calls one), `tool` (the state's `held` is a listed tool by its exact class, matched only
while the game runs, the seat not "pilot" or "seat", drawn at most 1,800 s ago), `foot` (seat "foot",
not EVA, not downed or dead), `rig` (none of these, on a view with a rig strip), `none` (else). With
`rig` or `none` every other key is null. An invented tool block:

```json
{"context": "tool", "since_s": 42, "title": "Tractor beam", "name": "MaxLift Tractor Beam", "head": null, "keys": "ok",
 "groups": [{"title": "On the controller", "items": [{"what": "Tractor Beam - Increase Distance", "tag": "",
               "inputs": [{"dev": "pad", "parts": ["RB"], "tag": "", "changed": false, "shared": false},
                          {"dev": "mouse", "parts": ["Mouse wheel up"], "tag": "", "changed": false, "shared": false}]}]},
            {"title": "Keyboard and mouse only", "items": [{"what": "Rotate the held object", "tag": "tap",
               "inputs": [{"dev": "kb", "parts": ["R"], "tag": "tap", "changed": false, "shared": false}]}]}],
 "total": 2}
```

`title` the context list's (`lists.contexts`: `ground`, `foot`, `tool.<family>`), else "Ground vehicle"
or "On foot"; `name` the tool's game name (a multi-tool's own), or the ground vehicle's as the strip
words the ship (null when not known); `head` a multi-tool's head name (its family then decides the
list; with no head known the tool's own family, `other` for the plain multi-tool); `since_s` seconds
since the draw (`tool` only). `groups`: the context's list, items with a gamepad binding first ("On the
controller", each such item's inputs with the pad's first), the rest under "Keyboard and mouse only",
each in the list's order; an empty group left out; at most 16 items over both; `total` the list's
length. With no list: `keys` "none", `groups` and `total` null. The service sends it whatever
`page.controls` says. A board with a held tool is built again when it stops counting
(`next_change_ms`). The session recording gets one `ctx` line at each change of `context` or the
tool's family, `{"c": "tool", "f": "tractor"}` (no id, no class; `f` null but for `tool`).

| Key | What it is |
| --- | --- |
| `service` | `mode` (`live` or `replay`), `pid` and `started` (which instance sent it: the page reloads itself when they change, because a restarted service has a new token), `game_running`, `game_since`, `log_found` (false: no game log at the path the service follows; the page's feed, when it has no line, then says "No game log yet: the game makes one when it starts", or with the game running "The game is running, but its log has not been found", T142), `replay` (null live; in a replay `{"source", "speed", "from", "to", "done"}`), `terminal` (the terminal region is laid out: since stage S4 the terminal's switch in force, which can change while the service runs; a page served with the other `data-terminal` reloads itself, stage S4-B), `theme` (below), `page` (below), `actions` (below; absent when the service runs no actions step), `ffb` (plan T693 stage B3b-1: null unless the force feedback service has run on this PC; "Force feedback" below). |
| `clock` | The page's "now" is `virtual + (Date.now() - real) * rate`: the system clock live (`rate` 1, `real` and `virtual` 0), the replay's clock in a replay (`rate` 0 once the replay is over). `session_end`: milliseconds, once the game is not running, else null. |
| `flags` | Facts that need the clock and are not in the board: `hangar_stuck`. |
| `state` | `State.to_dict(private=False)`: the stage 2 state, with the stage 3 additions above. The page reads two parts of it, below. |
| `board` | The payload this file describes, **never null**. If `board.build` itself raised (it is documented never to), or returned something JSON cannot hold, it is the failed payload's shape, with the same keys as any other but `alerts_dismissed` and the `plan` block's `notice_key`, `notice_shown` and `notice_dropped` (plan DX §5.3: no x is drawn on it): an empty Now view, `view.rule` `"error"`, `strip` null, `timers` and `alerts` empty, and `problems` `["service: <exception type>"]`; the service builds it again a minute later, not before. |

**What the page reads from `state`** (everything else it draws comes from `board`):

- `state.feed`: the session's last 50 feed lines (`config.FEED_LEN`), oldest first, each
  `{"id", "rev", "t", "session", "offset", "kind", "level", "text"}`. `id` is unique in the
  session and stable across rereads; `rev` goes up when a line already sent changes (a jump's
  line gets its route and fuel a moment later; since T215 a refinery sale's line becomes "Ore not
  sold to the refinery: the sale did not go through (<result>)" when the kiosk refuses it): replace
  the line drawn under that `id`. `t` is
  ISO 8601 UTC with milliseconds; `level` is `alert`, `major` or `minor` (the page leaves minor
  lines out); `kind` is the event's kind, which picks the line's icon; `text` is scrubbed like
  every other text.
- `state.preflight`: `{"ok", "text", "order", "missing"}`. `ok` is true (the AB6 and the MTQ are
  both listed), false (one is missing) or null (no joystick lines yet); `order` is `"usual"`,
  `"differs"` (both there in another order: a pass, shown as a quiet "other order") or null;
  `missing` lists the missing devices' names. The strip's Pass or Fail comes from `ok`; the red
  alert and the Preflight view come from `board`. Since T207 the devices are the setting
  `joysticks.expected` (the AB6 and the MTQ by default; "the devices checked" under `preflight`
  above), and with an empty list the block also holds `"off": true` (the key is there only then):
  `ok` null until the first joystick line and true from it (nothing can be missing), `order` null,
  `text` `"the joystick check is off: joysticks.expected is empty in config.json"`, and the strip's
  Joysticks cell says a quiet `Off` instead of Pass or Fail.

**`service.theme`** (since the base color and the
light look): `{"base", "rev", "accent", "pale", "pale_light", "appearance",
"fixed"}`.
`base` is the canonical `"r,g,b"` of the base color in use; `appearance` is `"dark"`, `"light"` or
`"system"` (the browser chooses, from its own light or dark setting); `rev` names the current
`/theme.css` (`"r"` and 12 hex digits of the SHA-256 of its declarations), and changes with the base
or the appearance; `accent` is `"base"`, or `"look"` when the base has no color and the accent is
the look's own (cyan in the dark look, ink blue in the light one); `pale` and `pale_light` (0 to 1)
are how far the dark and the light look's accent were moved toward their quiet end to keep away
from the status colors (the dark look's fixed colors, the light look's inks). **It carries no
color:** the 13 derived tokens of both looks reach the page only in `/theme.css`. The page compares
`rev` (used only when it matches `^r[0-9a-f]{12}$`) with the `--theme-rev` its applied sheet
carries, and when they differ adds a `<link>` to `/theme.css?v=<rev>` after the current one,
removing the old link once the new one has loaded (on an error it removes the new one and tries
again 5 s later). The base is looked at live, where `plan.json` is: a change of `theme.base` in
`config.json` goes out with the next message, within a second or two while the game runs and
within one loop turn (about 10 s) while it does not; `theme.appearance` the same way. Each key is
judged alone: a refused one takes its default (`0,0,255`, `"dark"`) and leaves the other. With
`--base` the file's `theme.base` is not read, and its `theme.appearance` still is; `fixed` is
true then (since settings stage S3: the pop-up disables its base color field and says why).

**The two looks** come from the same tokens. In `/theme.css` each derived token is
`light-dark(<light>,<dark>)`, and `:root`'s `color-scheme` is the appearance's (`dark`, `light`, or
`light dark` for `"system"`); `style.css` adds the same pairs for `--c-ok`, `--c-warn`, `--c-bad`
(the light look's status inks, `theme.LIGHT.status`), `--c-shadow` and `--c-scrim`. Each element
resolves a pair from its own `color-scheme`. The **signal surfaces** (an alert of any tone, the
"no connection" banner among them, the refused-change toast, the strip's red cell, the failed
preflight's view and feed) are `color-scheme: dark` in `style.css`, so they look the same in both
looks, to the pixel. Under `"system"` the page follows a change of the browser's scheme by itself,
with no message and no new revision.

**`service.page`** (since the frame, stage S2):
`{"orientation", "controls"}`. `controls` (since plan DX §5.7) is `page.controls` in force, `"show"` or
`"hide"`, read live as `orientation` is (a judged file only: a file that cannot be read or is damaged
leaves the word in force; a missing file, group or key, or a wrong word, is the default, `"hide"` since
2026-12-12, the user's choice in DECISIONS ST-11, `"show"` before); it is not a
board input and not a page variable. `orientation` is `page.orientation` of `config.json`: `"auto"` (the default: the layout follows the
shape of its window), `"landscape"` or `"portrait"` (that layout whatever the window's shape). The
page takes it only when it is one of the three words and sets `data-orient` on `<html>`; the
stylesheet does the rest. The page is laid out in a frame, `<div class="stage">` around `.app`, the
query container `page`, and every page-level query asks the frame, never the window. Normally the
frame is the window. With a layout forced on a window of the other shape it is the side monitor's
page that way up, exactly 1920 x 1080 or 1080 x 1920, laid out as on that monitor and drawn with
`transform: scale(s)`, `s = min(window width / frame width, window height / frame height)` (the
window divided by the very large window's zoom), centered; a note beside it (`<aside
class="fitnote">`, outside the frame, at full size) gives the layout and the percentage
(`Math.round(100 * drawnScale() / zoom())`, "56 %" for a forced portrait in a 1920 x 1080 window). Its
type is then drawn under the page's 18-pixel floor, which the user accepted.
The fit is the stylesheet's, so the served page is fitted at its first paint: `index.html` carries
`data-orient="__SCDASH_ORIENT__"`, filled from `page_vars`, which the service replaces whole when
the setting changes, so a page opened later starts right. It is looked at live with the theme (the
same read of `config.json`): within a second or two while the game runs, within one loop turn
(about 10 s) while it does not; a refused value is `"auto"` with a note and leaves the theme, and
the theme's keys leave it. `app.js` divides every box it measures on the screen by `drawnScale()`
(the root's zoom times the frame's scale), so the desk panel and the toast open in their places
inside a frame drawn smaller.

**`service.actions`** (since the actions view's stage B; read
from the code and checked by `tests/test_actions_step.py`): the list of the game's actions
(`GET /rig/actions.json`, schema in [`RIG.md`](RIG.md), "actions.json") as the service's
start-up step left it. The service checks the list once, when it starts, and builds it again only
when something it was made from changed (a game patch, `MOZA.xml`, `rig.json`, the builder) or
the last build could not read the game's files; nothing watches it while the service runs.

| Field | Values |
| --- | --- |
| `state` | `checking` (the start, before the step has decided), `building` (the builder is running), `ready` (the list was kept, or built), `failed` (the build failed or ran out of time; a list on disk is the last good one). |
| `rev` | An integer, 0 at each start, one higher each time the list on disk was replaced by this start's build. Fetch the list again when it differs from the `rev` you fetched under (the page reloads itself when the service restarts, so `rev` needs no meaning across starts). |
| `has_list` | Whether a list is on disk that `GET /rig/actions.json` serves (by its rule: a plain folder, a plain file). After a failure: the last good one. |
| `build`, `generated` | The list's own `_meta.build.version` and `_meta.generated`, as the step read them: texts of at most 40 characters with no control or bidi character, or null (no list, or not read yet: always null while `checking`). |
| `reason` | With `failed`, one of `no-game`, `no-zstd`, `no-rig`, `no-profile`, `no-builder`, `busy`, `timeout`, `error`; else null. The page turns each into a sentence. **No path and no text of the builder reach the message;** its last lines go to the service's log. |

- It is sent the moment it changes, from the step's own thread (each change costs one message, and
  `state.json` is saved at the loop's pace as after any message), except before the log's first
  read and while the service catches up on a large log: then the loop's next message carries it.
- **Absent** when the service runs no step: with `SCDASH_ACTIONS=off` (every test instance), and in
  a replay with no usable list in the default data folder. A replay never builds: with the
  variable unset it serves `dashboard/data/rig/actions.json` read-only and its message carries a
  `ready` block read from that list once, at its start (`rev` 0); with `off` or a script path,
  no block and a 404.
- The game's version the page compares the list's `build` with is `state.session.version`.

When a message is sent:

- Only when its text differs from the last one, and merged to at most two a second per page
  (`push_min_seconds`). `retry: 3000` comes first, at most 4 pages on
  the stream at once (`max_pages`). A fifth gets a 503, which an EventSource does not retry by
  itself: `app.js` tries again every 5 s. Every open tab on the dashboard holds one of the four,
  and a browser allows about six connections to one address across all its tabs.
- **A keepalive event, not a comment** (since 2026-11-28): `event: keepalive` with the interval in
  seconds as its data (`data: 15`, the `keepalive_seconds` setting), right after `retry:` and then
  whenever nothing was written for that long; it adds no write while states flow. A page that
  hears neither a state nor a keepalive for two intervals plus 3 s (33 s) counts the service as
  gone, a hung one with the stream still open included: the offline banner, then a new stream.
- **Liveness follows the main loop** (T141, 2026-12-01). The keepalives come from each page's own
  thread in the server, so they went on while the service's main loop was stuck. The loop stamps a
  heartbeat at each turn and at each piece of a read; a watchdog thread looks at it every second, and
  once the stamp is 30 s old (`service.LOOP_STALE_SECONDS`) and has stayed so for 2 s
  (`LOOP_CONFIRM_SECONDS`; the loop waits in slices of at most 1 s, so after the PC wakes from sleep
  it turns inside that window) the watchdog's one verdict is "stalled": every state stream ends
  within a second, with nothing after the last message, `status`'s `loop.turning` is false at the
  same moment, and a new stream, the first one too, gets **503** `{"error": "the service's main loop is not turning: try again
  in a moment"}` before anything is written: no keepalive and no stale state, the two things that
  take the banner down. The page's own code then shows the banner about 2 s after the stream ends
  and keeps it up, retrying every 5 s, until the loop turns again and a stream is accepted; it does
  not flap [seen in headless Edge, T141's probe]. The terminal's stream is not affected.
- **Side events** (T658 stage S2): the state stream also carries the stats panel's `stats` event
  (the section "The stats event" below), from `Hub.publish_side`. Latest only: the service keeps the
  newest text per name, and each page's thread writes it as `event: stats` / `data: <one line of JSON>`
  once it is newer than the one that page last got, within a few milliseconds of its publish (no
  `push_min_seconds` merging, no queue: a page that falls behind gets the newest). It has **no `id:`
  line**, is **not sent at a connect** (a page waits at most a second for the next), is **not counted**
  in the hub's `sent` (`side_sent` counts it), and **never moves the keepalive's clock**: a keepalive
  comes after `keepalive_seconds` without a state or a keepalive, side events or not, so a page that
  takes only states and keepalives as proof of life still tells a hung service from a quiet one. While
  the loop is stalled a stream ends with no side event after it, as with no state.
- The board is built again only when one of its inputs changed (an event applied to the state, a
  session that ended in the same file, `plan.json`'s plan or notice, the user block, whether the
  game runs) or when the service's clock has reached the last payload's `next_change_ms`. Bytes
  read that make no event change nothing.
- `plan.json` is looked at once a second while the game runs and about every 10 s when it does
  not (one `stat`; it is read only when its size or time changed).
- **Nothing half-read.** While the service catches up on a large log (a restart in the middle of
  a session), no message goes out for the first 2 s, then one every 2 s at most: an alert that
  ended long ago (a downing) must not flash up. A catch-up that long needs a log of a few hundred
  MB, and its messages every 2 s are half-read ones. With the game running, the first message
  comes after the first read (no game: after the last log has been read once), so a page never
  gets an empty state from a restarted service, and every changing route answers 503 until
  then (below), so no change can publish a board built on nothing.
- **Every text encodes and every number parses.** A lone surrogate from a plan, `state.json` or a
  request body (`"\ud800"` is valid JSON) is sent as U+FFFD, and a number that is not finite as
  null, so the browser's `JSON.parse` never fails on a message. The same holds for every answer
  below and every file the service writes.

### The endpoints

Every request needs exactly one `Host` of `127.0.0.1:<port>` or `localhost:<port>`, and a
`Sec-Fetch-Site` other than `same-origin` or `none` is refused on every route. A **changing**
request also needs the `X-SCDash-Token` header (the page has the token in
`<meta name="scdash-token">`; it is never accepted in a URL), an `Origin` of this server, exactly
one `Content-Type: application/json`, a `Content-Length` of ASCII digits, and a body that is a
JSON object with exactly the listed fields (an unknown or a missing one is a 400), in which no
object names a key twice, at any depth (400 `a field is named twice`; stage FW1).

| Method and path | Body | Answer (200) |
| --- | --- | --- |
| `GET /`, `/app.js`, `/style.css` | - | The page; the HTML carries the token and the Content-Security-Policy below. |
| `GET /daylight`, `/daylight/` | - | A page that stands alone (`server.PAGES`, plan T1160): Daylight by itself, one HTML file with everything in it, `docs/daylight/index.html`, made by `tools/pages.py`. The bytes are the file's own: nothing is filled in, so no token is in it. Every check `/` has holds here too, and nothing below the address answers. Its `Content-Security-Policy` is `connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'`; the page's own `<meta>` adds the rest with the hashes of its script and style. Read from disk at each request, in a replay too; a **404** when it is not built, over 2 MiB, or when `docs/`, a folder on the way or the file is a junction, a link or a hard link. `python dashboard/scdash.py page daylight` opens it: this address when the service answers, else the file. |
| `GET /ores`, `/ores/` | - | The same rule for the ores by themselves, `docs/ores/index.html`. |
| `GET /blueprints`, `/blueprints/` | - | The same for the blueprints, `docs/blueprints/index.html`. |
| `GET /contracts`, `/contracts/` | - | The same for the contracts, `docs/contracts/index.html`. |
| `GET /theme.css` | - | The base color's 13 derived tokens of both looks as one rule, `text/css; charset=utf-8`: `:root{--theme-rev:<rev>;color-scheme:<scheme>;--c-bg:light-dark(#EFF4FC,#070A0F);...}` and a line feed (`theme.sheet(dark, light, appearance)`; `<scheme>` is `dark`, `light` or `light dark`). `--theme-rev` equals the message's `service.theme.rev`. A query string changes nothing (`?v=<rev>` is only the page's way to name a new sheet). |
| `GET /rig/rig.json` | - | The rig reference's data (`application/json`), written by `tools/regen_cards.py`. |
| `GET /rig/<name>.png` | - | A diagram, for each view's `image` in `rig.json`. Take the names from `rig.json`; do not write them into the page. |
| `GET /rig/actions.json` | - | The game's actions list (`application/json; charset=utf-8`), from the data folder (`data/rig/actions.json`, git-ignored, written by `tools/gamedata.py actions`), read from disk at each request, so a list built after the start is served with no restart. A 404 when there is none yet, and for a folder or a file that is a junction, a link or a hard link, or a file over 1 MiB: the rules of `rig.json`. In a replay: the default data folder's list, read-only (above). `actions.state.json` beside it has no route. |
| `GET /api/catalog` | - | Every ore and every mining spot, worded for the page's ore table and place chooser (PLAN T277 §4.4, stage P2), `application/json; charset=utf-8`: "The catalog" below. Built once per service run, at its start; a table changed while the service runs counts at the next restart. **503** `{"error": "the catalog could not be built: <type>"}` (the exception's type: `TableError` for a `reference/ores.json` that is missing, not JSON, or whose `ores` or `spots` is not an object holding something, as the views' `RefData` reads it) and the message's `picks.catalog_rev` null; **503** `{"error": "the catalog is not built yet"}` in the moment between the server's start and the build, before the first message. |
| `GET /api/catalog/contracts` | - | One row per contract family, worded for the page's contract table (stage FW3), `application/json; charset=utf-8`: "The contract catalog" below. Built once per service run, at its start, after the ore catalog; a table changed while the service runs counts at the next restart. **503** `{"error": "the catalog could not be built: <type>"}` (`TableError` for a `reference/briefs.json` that is missing, not JSON, or without a `families` object) and `picks.catalog_revs.contracts` null; **503** `{"error": "the catalog is not built yet"}` before the build. |
| `GET /api/catalog/goods` | - | One row per commodity with a price (stage FW3): "The goods catalog" below. Built and refused as the contract catalog; a missing price table is no error (200, no rows, `prices_from` null). |
| `GET /api/catalog/blueprints` | - | One row per player blueprint, built once per run at the start beside the other two (stage AC1; "The blueprint catalog" below). **503** `{"error": "the catalog is not built yet"}` before that, and `{"error": "the catalog could not be built: TableError"}` with no blueprint table (missing, not JSON, or `rows` not a list), `picks.catalog_revs.blueprints` then null; the other two catalogs answer as before. (Until AC1 the route answered 503 "no table" whatever the tables held.) |
| `GET /api/guild` | - | `{"rev", "halls", "way_in", "opening", "standing", "jobs"}` (plan T1127; `halls`, the halls to fly to, the best first, `[{"name", "say"}]`; a job's `board` is for the first, its `at` `{hall: board}` for another, `regional` true where its sites lie in the hall's region, and at a hall that is none of these the board's list says "Not from here: take it at ..."): the guild jobs' whole strategy, with no game running too, built once per run at the start. `way_in` (T1256) and `opening`: `{"title", "lines", "turrets"}`, the way in by ship, bike and on foot (its `turrets` `{}`), and how to open a site by air with `{"do", "reach"}` a turret's size (`"8"`), each or null; `standing`: a line on the jobs for standing, or null; `jobs`: every row of `reference/guild_jobs.json` in its order, `{"id", "name", "take", "prize", "what", "runs", "why", "how": [lines], "board": {"go", "harder", "ground", "why"} (as in `guild`'s `hall`) or null, "words" and "on_foot" (as in `guild`'s jobs), "steps": [{"kind", "sizes", "rule", "red", "plan"}]}`. Of the user's it has the ships and the rifle the way is for, and since when a job's prize is owned. **503** as the catalogs'. |
| `GET /api/health` | - | `{"program": "scdash", "pid", "started"}` and nothing else. |
| `GET /api/status` | - | The instance's figures (what `scdash.py status --json` prints under `status`), with `loop` `{last_turn_s, turning, stale_after_s, streams_refused}` (T141: the main loop's last turn, seconds ago; `turning` false exactly while the state stream is ended and refused, the watchdog's verdict, from about 2 s after `last_turn_s` passed `stale_after_s`, 30; `scdash.py open` opens nothing then; `streams_refused`, the streams ended or refused for it since the start; the text form prints `Warning   main loop not turning for N s` only then; answered by the server without the loop's lock, so it answers while the loop is stuck), `session` `{id, game, last_event, events, unreadable, withheld, withheld_tips}` (`withheld`: notices and objectives of a shape that may name a player, not read; `withheld_tips`: tip-shaped ones, never shown), `board` `{view, auto, rule, why, picked, builds, next_change, problems, problem_list}`, `plan` `{path, loaded, notice, updated, run}`, `user` `{read, quick_timers, pick, dismissed_keys}` (`dismissed_keys`: the number of keys in the user block's `dismissed.keys`, plan DX R18), `reference_tables`, (stage 4) `window` `{with_game, close_after_game_minutes, follows_game, opening, own, own_open, close_due, last, last_at, held, launcher, watch, after_quit}`: the window following the game, where `own` is `{pid, name, opened}` of the browser the service started itself (null when it owns none), `own_open` whether that process is still the one it recorded, `close_due` when it asks it to close, `last` its last decision in words, `held` (stage 4b-C) whether a close that is due waits because the terminal is in use, and `launcher` (stage L1) `{seen, running, exited, watched}` in a live instance with `window.close_with_launcher` true, else null: whether this service has seen the RSI Launcher running, whether the last look at the process list found a process of its name (null before the first look; a process of that name that stays, in the tray or after a quit, keeps it true), and when this service last took its exit (ISO time, null if never), and, since T452 (DECISIONS TL-13), how many of the launcher's processes the service waits on (`window.EndWatch`'s handles, at most 62; 0 with no launcher running, when the wait could not start or has died, and in a test that gives the window no wait), `watch` (T1243) `{restore, state, by, at, left_down}`: whether a window minimized during the game is brought back (`window.restore_during_game`), the last change seen of it while the game ran (`"minimized"`, `"covered"` or `"shown"`; null before any), the program in front or over it (its file name alone, `"another program"` for a name that is not one, else null), since when, and whether it was minimized again within a minute and stays down for this run of the game; and `after_quit` (stage LW) `{watching, last}`: whether a watch on the RSI Launcher's main window after a game quit runs now (it looks for at most 20 s after a quit read live in the log, and asks that window to close once, with `window.close_launcher_after_quit`), and its last line in words, as `data/service.log` has it after `window: after the quit:` (`"nothing yet"`; `"not in a replay"` in a replay); `status`'s text form does not print it, `theme` `{base, rev, accent, pale, pale_light, appearance, fixed, from}` (`from`: `"flag"` with `--base`, `"config.json"` when the file judged last held an accepted `theme.base`, else `"default"`), `page` `{orientation, from, controls}` (`from`: `"config.json"` when the file judged last held an accepted `page.orientation`, else `"default"`; `status`'s text prints it as `Layout    follow the window (default)`) and `actions`: the `service.actions` block with the record's `result` (`built`, `kept-game`, `failed`), `code` (the builder's exit code, null when none ran to its end) and `took_ms` (the last check's time; for a list kept at this start, those of the build it was made by), or null without a step, and (stage 6b-B) `telemetry` `{enabled, why_off, announced, port, condition, detail, stale_turns, lost, reader, source}` (and `game_side` once the game's side is known): the setting (false too when the file's value could not be used or `config.json` could not be read at the start); why no reader was made (`"config"`, `"replay"`, `"no log"`, else null); whether this session's log announced the stream after the game process appeared, and the port it named (null without one; with the gate opened by 5.0's game's side, the gate's port: that side's own, else 2942); `condition`, one of `off`, `idle` (no game), `not announced`, `no program file` (the game's program is not in `Bin64` beside the log), `no bridge` (CIG's bridge cannot run: not built, not the program `build.json` or the pin names, no layout, or three exits in a minute), `streaming` (a model, stale included), `refused` (plan T981 A4: the reader's state `refused`, the game refused the passphrase, wants one and none was found, or asked to slow down), `off in game` (the reader's state `off in game`, or no announcement and the game's side saying Game Telemetry is off), `waiting`, from the gate and the model, not the stream's own state; `detail`, the service's own fixed words on why, else null (a setting that could not be used; an announcement from before this run of the game; no program file; "the game's side says Game Telemetry is off"; "CIG's bridge is not built"); the turns whose model was stale and the times a model went while the gate stayed open; and `reader`, the reader's own status nested whole (its state, reason, counters and its own `port`, with the `SdkReader`'s own again under `bridge`; null with no reader); `source`, always `"sdk"`, and the reader's `telemetry_source` the same (the keys stay from when there were two readers); `game_side` (plan T981 A4) `{enabled, port, external, triggers, debug, profile, built}`, the game's 5.0 switches as fixed words (True, False or null; a port 1024 to 65535 or null; `read`, `missing`, `unreadable` or null) and whether the bridge may run (`built`), as the gate last read them: absent until the game's side is known. The reader's `gap_total` counts frames the game built and did not send: normal sampling, not loss (dashboard/AGENTS.md, "The frames"). Every 5.0 fact behind them is [PTU build 13461600, provisional] until seen on LIVE. No reading value is in it, and no passphrase, nor any other text from the game's files. Then (stage M2) `rig_input` `{enabled, why_off, running, found, condition, detail, outside}`: the setting (false too when the file's value could not be used or `config.json` could not be read at the start); why no reader was made (`"config"`, `"replay"`, else null); whether its thread runs (only while the game does); `found` `{mtq, ab6}`, true or false each (the MTQ throttle and the AB6 base, by their USB ids; both false while the thread is not running); `condition`, one of `off` (no reader), `idle` (no game), `waiting for the game's joystick list` (stage H1: the game runs, but the log session that began after it appeared has not logged its `Connected joystick` lines yet, so the thread is not started: the game opens its devices first), `starting` (the thread has not looked for the devices yet), `devices not found`, `reading` (one or both found); `detail`, fixed words on why, else null (a setting that could not be used; "the tests' fence: no device is read" under the tests' variable); `outside` (stage H2), how many presses since the service started were made while another window was in front (or with no foreground window, or before the game's process ids were known), each of which made the operator part unknown. No button state, no operator mode and no process id is in it. Since stage R3, while the service's reader has the session recorder's sink (`record.enabled` on), `rig_input` also has `record`, the reader's own `status()["record"]` (`{"MTQ ...": {...}, "AB6 ...": {...}, "errors": n}`: what each device records, its counts only); absent with the switch off. Then (stage R3) `record` `{enabled, why_off, open, file, lines, bytes, dropped, errors, refused, wakeups, closing_written}`: `enabled` the switch in force; `why_off` null while on, else fixed words: "record.enabled is false in config.json" (the code's default, or switched off), `config.record_setting`'s refused words, or "a replay"; `open` whether a recording is open; `file` the open recording's path, or the last one's (through `shown_path`); `lines`, `bytes` that recording's; `dropped`, `errors`, `refused`, `wakeups` the recorder's own counts, with the service's marks added: `refused` also counts what the service did not keep from a mark of the window or the terminal (a text outside its fixed words, a value that is not a text: a filter working, as the writer counts its own refusals), `errors` also counts a mark that failed; `closing_written` (T539) the ISO time the closing state was last written to `data/record/last.json` by this instance, null before the first write or with the switch off. No recorded value is in it (`dashboard/AGENTS.md`, "The session recorder in the service"). Every path in it (`data_dir`, `python`, `log.path`, `plan.path`) shows the user's profile folder as `%USERPROFILE%`, which keeps the Windows user name out, and so does `window.last` wherever a folder under it stands in the words (`window.hide_home`). |
| `GET /api/state` | - | The last message, or 503 `{"error": "no state yet"}` before the first one. |
| `GET /api/stream` | - | The event stream above. **503** while the main loop is not turning (T141, "When a message is sent"). |
| `POST /api/view` | `{"view": "<name>"}`, one of `now`, `travel`, `daylight` (since plan T1144: picked by hand only), `mining`, `salvage`, `combat`, `cargo`, `mission`, `contracts` (since stage TR2), `refinery`, `crafting` (since stage AC3 part V: picked by hand only, no rule chooses it), `trade` (since plan T998 stage MG4: picked by hand, or chosen by the rule `kiosk`), `ship`, `me`, `game` (the status pages, since plan T1049 stage EP1: picked by hand only), `selling`, `preflight`, `idle`, `reference` | `{"ok": true, "view": {"name", "auto", "picked"}}`. Any other name is a 400 that lists the eighteen (fifteen until EP1, fourteen until MG4; until part V `crafting` was refused too, and the list held thirteen). **503** `{"error": "still reading the log: pick again in a moment"}` while the service is catching up on a large log: a pick is kept under the context it was made in, and on a half-read state it would be dropped at once. |
| `POST /api/view/live` | `{}` | `{"ok": true, "had_pick": <bool>, "view": {...}}`: the hand pick (the reference cards included) is forgotten and the rules choose again. `had_pick` says whether the user block held now had a pick; while `state.json` is unread, the change is recorded anyway and applies to the file's pick once it is read, so `false` then does not mean nothing will be dropped. |
| `POST /api/timers/add` | `{"label": "<1 to 60 characters>", "minutes": <0.5 to 1440>}` (a number; `true` is not one) | `{"ok": true, "timer": {"id", "label", "ready_at"}, "view": {...}}`. The `id` is `quick:q<ms>`, or `quick:q<ms>-<n>` when that one is taken: keep the one the answer or the payload gives. Lone surrogates are taken out of the label, and control and bidi characters too (the answer's `label` is the cleaned one). 400 `"label must be a text of 1 to 60 characters"` for one longer, empty or only spaces (before or after the surrogates go); 400 `"label must have at least one visible character"` for one with no letter, digit, punctuation or symbol (only zero-width characters, a soft hyphen, tag characters or a combining mark alone, for example). At most 10 quick timers: the oldest goes. |
| `POST /api/timers/remove` | `{"id": "quick:<id>"}`, the `id` the payload's timer carries (`quick:` and 1 to 48 of `A-Z a-z 0-9 _ . : -`, else a 400) | `{"ok": true, "removed": <bool>, "view": {...}}`. Removing one that is not there is no error. `removed` says whether the user block held now had it; while `state.json` is unread, the removal is recorded anyway and applies to the file's timers once it is read. |
| `POST /api/settings` | `{"key": "<name>", "value": "<text>"}`: `key` is `theme.base`, `theme.appearance`, `page.orientation`, (stage S4) `terminal.enabled` (`"on"` or `"off"`, stored as JSON `true` or `false`), (plan DX) `page.controls` (`"show"` or `"hide"`), (T619 F3, T658 S2) `frames.enabled` and `stats.enabled` (as `terminal.enabled`), (plan T943 TD2) `trade.enabled` (as `terminal.enabled`; "The trade desk" below), or (T658 S5) `stats.limits` (`"recommended"` or an object of one or more pairs of the rows in force: "The stats event" below, *The limits' write*); `value` a text of at most 32 characters, but for `stats.limits` (since settings stage S3, the pop-up's one change: "The settings write" below) | `{"ok": true, "value": "0,255,0", "changed": <bool>, "applied": <bool>, "settings": {"theme.base", "theme.appearance", "page.orientation", "terminal.enabled", "page.controls", "frames.enabled", "stats.enabled", "stats.limits", "trade.enabled"}, "theme": {...}, "page": {...}, "view": {...}}`; `settings["stats.limits"]` is the pairs in force (six, or nine in a live instance), `{"fps": {"warn", "bad"}, ...}`; `page` is `{orientation, controls}`. `value` is the text stored (`theme.base` canonical: `"#00ff00"` is stored as `0,255,0`); `settings` what the service runs with now; `theme` and `page` the message's blocks; `changed` false when the file held that value already (compared after parsing), and then nothing was written; `applied` false only when the file was written and could not be read back yet (the loop's next look applies it). |
| `POST /api/picks/ores` | `{"ores": [{"ore": "<name>", "min_quality": <1 to 1000 or null>}, ...]}`, 0 to 6 entries; each entry has `ore` and may have `min_quality`, nothing else | `{"ok": true, "view": {...}}`; the picks are in the next message. Sets the whole list (`[]` clears it), stamps `ores_at`, sets `over` to the current plan key. A name is matched as `names.norm()` matches names and stored as `ores.json`'s own key ("laranite" is stored as "Laranite"). 400s: `ores must be a list of at most 6`; `each entry of ores must be {"ore": <name>, "min_quality": <1 to 1000 or null>}`; `no such ore: <name>` (the name cut to 40 characters, control and bidi characters out; a name over 40 characters or holding such a character matches none); `<name> has no spawn record in this build`; `an ore is listed twice: <name>`; `min_quality must be a whole number from 1 to 1000 or null` (`true` is not one; 600.0 is). |
| `POST /api/picks/place` | `{"spot": "<ores.json spot key>"}` or `{"spot": null}` | `{"ok": true, "view": {...}}`. Sets the place pick (the spot's own key, the service's clock, the log's last event time, the anchor) or clears it. 400 `no such place: <key>` (cut and cleaned as above). **503** `still reading the log: pick again in a moment` while catching up on a large log, as `/api/view`: a pick anchored to a half-read state would be dropped at once. |
| `POST /api/picks/show` | `{"show": "picks"}` or `{"show": "plan"}` | `{"ok": true, "view": {...}}`. `"picks"` sets `over` to the current plan key, `"plan"` sets it to null; the ores are kept either way. 400 `show must be one of: picks, plan`. |
| `POST /api/picks/group` | `{"group": "contracts" or "goods" or "crafts", "items": [{"key": "<key>"}, ...]}`; a `contracts` entry may also have `"up_to": "<tier>"` (or null); nothing else | `{"ok": true, "view": {...}}` (stage FW1). Sets that group's whole list (`[]` clears it) in the table's own spelling (`"titanium"` is stored as `"Titanium"`), stamps `at`, and for goods sets the group's `over` to the current plan key. Refusals in this order: the body's fields; 400 `no such group: <name>`; `items must be a list of at most <6, 6 or 4>`; `each entry of items must be {"key": <key>}` (contracts: `... or {"key": <key>, "up_to": <tier>}`); **409** `the <brief, price or blueprint> table is missing: nothing to pick from`; 400 `<key> is listed twice` (as `names.norm()` compares, or two keys that are one table key); `no such <contract family, commodity or blueprint>: <key>`; `no such tier for <key>: <word>` (not one of the seven tiers, or one the family's `tiers` lacks). Each key in an error is cut to 40 characters, control and bidi characters out. |
| `POST /api/picks/group/show` | `{"group": "goods", "show": "picks" or "plan"}` | `{"ok": true, "view": {...}}`. For goods what `POST /api/picks/show` does for the ores: `"picks"` sets the goods group's `over` to the current plan key, `"plan"` to null; the goods are kept either way. 400 `no such group: <name>` (any group but goods); `show must be one of: picks, plan`. |
| `POST /api/picks/pin` | `{"mission": "<mission id>"}` or `{"mission": null}` | `{"ok": true, "view": {...}}`. Pins a contract whose status is active in the state (stored as `{"mission", "at", "at_event"}`), or clears the pin (the key then absent). 400 `no such contract held`, with no id in it (review T453; any id not active in the state, or not a text of 1 to 120 characters without control or bidi characters). **503** `still reading the log: pick again in a moment` while catching up on a large log, as `/api/view`. |
| `POST /api/contracts/dismiss` | `{"mission": "<mission id>"}`, nothing else | `{"ok": true, "view": {...}}` (stage FW5). Takes a carried contract out of the tracker: adds the id to the user block's `tracker.dismissed` (moved to the end when it is there; past 30 the oldest goes) and works the ledger's hints out again, so the next message has it. 400 `no such carried contract` unless the id is a carried row now (`ledger.carried_now`: a row of the hint the state does not hold); 503 `still reading the log: try again in a moment` while a large log is caught up. A refusal leaves the user block and `state.json` as they were. |
| `POST /api/dismiss` | `{"key": "<box key>"}`, nothing else | Plan DX §5.4. `{"ok": true, "hidden": true, "view": {...}}` when the key is a box now (an alert that holds, before the cut and whatever is dismissed, or the plan's note: `board.held_keys`), dismissed already or not: the operation `("dismiss", key)`, so the next message leaves the alert out (or has `plan.notice_shown` false). `{"ok": true, "hidden": false, "view": {...}}` for a key of the right shape that is no box now: nothing is stored, the user block's version does not move, `state.json` is not written. 400 with `body_fields`' own words for a body whose fields are not exactly `key`; 400 `key must be a box's key as the page was sent it` for a key that is not `[an]` and 24 hex digits; 503 `still reading the log: try again in a moment` while a large log is caught up, and `_locked_change`'s 503s. Behind `CHANGE` (the token and this server's `Host`). The request's key is never echoed. |
| `POST /api/ffb` | `{"key": "<name>", "value": <value>}`: `enabled` or `<effect>.on` with `"on"` or `"off"`, `master` or `<effect>.strength` with a whole number 0 to 100 (plan T693 stage B3b-1) | `{"ok": true, "ffb": {...}, "view": {...}}`: the new `service.ffb`, written by the force feedback service's own `set`; 400, 409 and 503 as "Force feedback" below says. |
| `POST /api/trade/ask` | `{}`, exactly (plan T943 stage TD2) | `{"ok": true, "started": true, "trade": {...}, "view": {...}}` before the trade reader finishes (`trade` is `service.trade`); `"started": false` within 30 s of the last run's end; 409 "a desk run is under way" (since plan T998 M-V2 never for want of a ship: the 409 "no ship known yet" is gone); 503 "the trade desk is off" (the switch off, a replay, the tests' fence). "The trade desk" below. |
| `POST /api/trade/pin` | `{"key": "<a row key>"}` or `{"key": null}`, nothing else (plan T943 stage TD2) | `{"ok": true, "view": {...}}`: the row of the desk's answer in hand copied into the user block as `trade_pin` (null unpins); a sell row's key too (plan T964 H-N2); 409 "that row is not in the desk's answer: ask again"; 400 for a key that is not `r` and 24 hex digits; 503 as the ask. |
| `POST /api/trade/gone` | `{"lot": "h<24 hex>", "gone": true \| false}`, exactly (plan T964 stage SW3, H-V6) | `{"ok": true, "view": {...}}`: `true` puts the ids of every open lot of that lot's resource into the user block's `trade_gone`, `false` takes them out; 409 "that load is not on the desk" (an id no open lot has, or for `false` one not in `trade_gone`), nothing changed; 409 "a replay has no trade desk" in a replay; 503 as the ask; 400 for any other body. "The trade desk" below. |
| `POST /api/daylight` | `{"saw": "sunset"}`, exactly (plan T1108) | `{"ok": true, "had": false, "view": {...}}`: the change was seen here and now; the place and the time are the service's own, a line goes into `data/daylight.jsonl` and the clock follows. `had` true: the same change was told for this place within 20 minutes, nothing new is saved. 400 for any other body and for a change not in `board.daylight.ask.options` (none in a replay); 503 while the log is caught up or when the line cannot be written. |
| `POST /api/shutdown` | `{"reason": "<text>"}` (optional) | `{"ok": true, "pid"}`; the service stops. For the commands, not the page. |

**The changing routes above (the pick routes too) can also answer 503**, each as `{"error": "<reason>"}`, and each means
"nothing was changed: try again in a moment":

| Reason | When |
| --- | --- |
| `still reading the log: try again in a moment` | Before the service's first read of the log has reached its end (with the game running, the first message comes then; after a restart mid-session that can be the whole catch-up). A change made on an empty state would publish a board built on nothing. A first read that fails counts as done (with no game, once its retry on the next turn fails too), and so does one that reached the end in a turn that failed afterwards, so a failing log or a failing later step never locks the page out. |
| `shutting down` | Once a stop has been asked for (`stop`, the shutdown endpoint, a signal). A change already being made then is finished and is in the last save (unless that save's write does not end within 30 s: the stop does not wait longer). |
| `busy reading the log: try again in a moment` | The service's main loop held its lock for more than 5 s: it reads the rest of a log in one turn when the game exits, and the last log at start with no game. Only a log of hundreds of MB takes that long (not measured). |
| `still reading the log: pick again in a moment` | `/api/view` and `/api/picks/place` only, while catching up (the rows above). |

The three pick routes (PLAN T277 stage P1) also answer **409** `{"error": "the ore table is missing:
nothing to pick from"}` while `reference/ores.json` is missing or not JSON; nothing is changed. A
table that is JSON counts as missing for a route when a part the route judges by is not an object
holding something (the loader reads a part that is null, `[]` or absent as `{}`): `spots` for the
place route, `ores` and `spots` for the ores route (an ore's spawn record is read from the spots);
the show route judges no name and answers 409 only for a missing table. The 409 comes after the
request's own 400s.

`view` in an answer is the view the page will be shown after the change: the next message
carries the change already, and normally `state.json` has it on disk before the answer goes
out. The answer waits for that write (and for one already in flight), but the write is made
outside the main loop's lock, so a slow save of `state.json` delays answers and never the loop or
another change's turn under the lock. Rarer writes still run under the lock (`unmapped.json` when
something new is first seen, a session summary): a change can wait behind one (2.7 s behind a
mocked 3 s write, the review's second round), and past 5 s it gets the "busy" 503.

**The settings write** (`POST /api/settings`; read
from the code and checked by `tests/test_wiring.py`, `SettingsEndpoint` and `SettingsOverHTTP`).
`data/config.json` is the user's file, and the service now writes one key of it, only on this
request: refuse, never repair. Under the main lock, after the three 503s above: `theme.base` on a
service started with `--base` is a 409; the file's signature is taken and the file read through
the one reader (`config.read_config`, which also reports a key written twice); it is refused with a
409, its bytes untouched, when it is a link (or a link is on the way to it), over 1 MB, empty, not
UTF-8, not JSON, nested deeper than 32, not an object, holds a key written twice anywhere in it, holds the
key's group as something other than an object (`"theme": "0,255,0"`), or holds a value that would
not come back unchanged (a `NaN`, `1E400`, a lone surrogate: the reason names the key), and also when
the text to be written would be over 1 MB, for the value already in the file too (the indent can make
a compact file several times larger: a one-line array of 400 KB came out at 2.6 MB, which the
service's own reader then refused, review T081). A missing file is made holding only the group. Otherwise the key is set in the object read (a new key or
group goes last; every other key, every `_` comment and their order stay), written as
`json.dumps(indent=2, ensure_ascii=False)` and one line end, with the file's own line ends (CRLF
when it held one), UTF-8 with no byte-order mark, through a temporary file and a rename; the
signature is looked at again before each try of the rename (retried for up to 2 s while another
program holds the file), and if it changed nothing is written. **A known limit, accepted by the user
(2026-11-29):** an editor's save that lands between that last look and the end of the rename, the
rename itself included, is replaced by the older copy with the one key changed, and the editor sees
no error (review T081 measured 38 of 600 saves made 0 to 3 ms after a request started); only a save
within a few milliseconds of a click can be hit, which a person is not expected to do. Blank lines go, a group written on
one line is spread over several, a number may come back spelled another way (`1.50` as `1.5`);
`config.example.json` has no blank lines, so a copy of it comes back byte for byte but for the
key's line. Then the live look runs at once on the file just written (its signature not trusted:
two writes within about 1 ms can share one), so what the service runs with is what the file says,
and the message goes out before the answer. Nothing is set from the request itself. It answers:

| Status | `error` | When |
| --- | --- | --- |
| 400 | `key must be one of: theme.base, theme.appearance, page.orientation, terminal.enabled, page.controls` | another key, or one that is not a text |
| 400 | `three whole numbers from 0 to 255, like 0,0,255` | `theme.base`: a value `theme.parse_base` refuses, one that is not a text, or over 32 characters |
| 400 | `appearance must be one of: dark, light, system` / `orientation must be one of: auto, landscape, portrait` | any other value for those two keys |
| 400 | `unexpected field 'x'` / `missing field 'value'` | a body that is not exactly the two fields |
| 400 | `controls must be one of: show, hide` | `page.controls`: any other value (plan DX §5.7) |
| 400 | `enabled must be one of: on, off` | `terminal.enabled`: any other value, JSON `true` and a text over 32 characters included (stage S4) |
| 409 | `the base color is fixed for this run: the service was started with --base` | `theme.base` on such a service |
| 409 | `a replay has no terminal` | `terminal.enabled` in a replay (its `config.json` is a temporary one), before any write (stage S4) |
| 409 | `data/config.json is not a settings file the service can change (<why>): fix or remove it` | each refusal above; `<why>` says which (`not JSON`, `it is empty`, `written again it would be larger than 1024 KB, the most the service reads`, `it holds the key "theme" twice`, `"theme" is there and is not an object`, `"poll_seconds" holds a number JSON cannot write (NaN or infinity)`, ...) |
| 503 | `data/config.json cannot be read right now: try again in a moment` | the open failed (held without sharing, a folder in its place) |
| 503 | `data/config.json could not be written (<type>): nothing was changed` | the write failed (the rename refused for 2 s while another program has the file open, a full disk) |
| 503 | `data/config.json changed while it was being written: nothing was changed, try again` | its signature was not the one read when the rename was about to be tried |

**`terminal.enabled`** (stage S4): the value on the wire is `"on"` or `"off"`, the file holds
`true` or `false`. The file already holding `true` for `"on"` (or `false` for `"off"`) writes nothing
and answers `changed` false; a file holding `"true"`, `1`, `null` or no such key does not hold the
value and is written (a missing `terminal` group is made, holding only the key). The log line names
the value as the file holds it (`config.json: terminal.enabled set to true from the page`), then the
live look's own (`terminal on (was off)`). `applied` and `settings["terminal.enabled"]` are the switch
in force after the look: `"on"` only in a live instance with it on.

A settings change leaves the `user` block of `state.json` alone, and its answer waits for no
write of `state.json`. The log gets `config.json: <key> set to <value> from the page` and the live
look's own line (`theme appearance light (was dark)`).

**A 200 does not always mean on disk.** It means the change was made: it is kept in memory and
in the next message, and it is written when a save next succeeds. Three cases where it is not on
disk yet when the answer goes out:

- **While the service catches up on a large log**, after its first read: the board is rebuilt,
  the message sent and the file saved once it has caught up (or with the next half-read message
  2 s later), so the answer's `view` can be the one before.
- **When saves of `state.json` fail** (the file held by another program, a full disk), the
  change's own write included: the answer is 200 all the same, and the loop tries the save again
  every 10 s (`state_save_seconds`) until one succeeds; a change made while saves are failing
  does not try a write of its own.
- **While `state.json` cannot be read yet** (held without sharing, a folder in its place, or
  damaged and not yet moved aside): it is never saved over unread. The change is in the next
  message and is recorded (the last 100 changes), then applied, in order, on top of what the file
  holds once it can be read, and saved.

**Errors.** Every error answer is `{"error": "<reason>"}`:

| Status | When |
| --- | --- |
| 400 | A bad target; a body cut short, not JSON, nested too deeply, not an object; a field missing, unknown or out of range (the reason names it); a timer label with no visible character. |
| 409 | `POST /api/settings` and `POST /api/ffb` only: the base fixed by `--base`, `terminal.enabled`, `frames.enabled`, `stats.enabled` or `stats.limits` in a replay, or a `config.json` the service will not change (the table above); for `POST /api/ffb`, "Force feedback" below. |
| 403 | A wrong or doubled `Host`; a `Sec-Fetch-Site` from another site; a wrong, doubled or (on a change) missing `Origin`; the token missing, doubled or wrong. |
| 404 | No such path (a request path is only looked up in a fixed table: no file outside it can be reached). |
| 405 | A method the path does not take (`HEAD` included). |
| 411 | No `Content-Length`, or one that is not ASCII digits. |
| 413 | A body over 64 KB. Answered from the head; the body is then read and dropped (at most 1 MiB, 1 s), so the client reads the 413 (T444). The worker's 403s and its 415 drain a body the same way when there is exactly one valid Content-Length (not the front end's 403 for a wrong Host). |
| 415 | No `Content-Type: application/json`, or two of them. |
| 431 | A request head over 16 KB or 40 header lines. |
| 503 | Busy or not ready: 16 requests at once; 4 pages on the stream; `/api/state` before the first message; on a changing route, the four reasons in the table above (before the first read, shutting down, the lock held over 5 s, a pick while catching up). Try again. |
| 500 | A fault in the handler (logged). |

**From the page.** `window.scdash.post(path, body)` sends a changing request with the token and
resolves to the parsed JSON answer **whatever the status**: check `answer.ok` (or
`answer.error`), not whether the promise was fulfilled. It rejects only when no answer came
within 8 s (`REQUEST_SECONDS` in `app.js`; the service may be gone, and the stream's banner shows
that too) or the answer was not JSON. The page's own changes use `request()`, the call under it,
which resolves to `{status, answer}` so that a refusal can be worded by its status (503, 403,
400).

**The content policy** sent with the page: `default-src 'none'; script-src 'self'; style-src
'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none';
frame-ancestors 'none'`. So the page may load `/theme.css`, load `/rig/*.png` (since the base
color, as CSS masks: `img-src` governs a mask too) and fetch `/rig/rig.json` from the server
itself, and nothing from anywhere else; no inline script or `style` attribute (set a meter with
`element.style.setProperty("--v", fill)`, and a diagram's mask the same way, `--art`). Proved in headless Edge on 2026-11-28: both
images loaded, `rig.json` fetched, and an image and a fetch from another origin were blocked
with a policy violation each.

With the terminal on, in live mode (stage 4b-C), each page served gets a fresh nonce (18 random
bytes as base64, 24 characters): the policy's `style-src` becomes `'self' 'nonce-<value>'`, and the
page carries it in `<meta name="scdash-style-nonce" content="...">`, so stage D can stamp it on the
`<style>` elements xterm.js makes from script. Nothing else changes, and there is no
`'unsafe-inline'`. Otherwise the policy is the string above and the meta line's content is empty.
Proved in headless Edge on 2026-11-29: a `<style>` element with the nonce was applied, one without
was not (`test_window_key.InTheBrowser`).

**The rig files** are the ones in `web/rig/` when the service started: `rig.json`, and each
image named in lower-case ASCII letters, digits and underscores with `.png`, a plain file of at
most 1 MB (64 images at most). A plain file is not a junction, a symbolic link or any other
reparse point, and has a single name: a hard link is not served either, at the start or at a
request. A file changed under the same name is served fresh at once; a new or renamed image is
served only after the service is restarted (`stop`, then `start`).

### The catalog (`GET /api/catalog`)

PLAN T277 §4.4, stage P2, and round 5b, stage P2-fix (`scdash/catalog.py`). Built once per service
run, at the start of the loop's first read (`Service._build_catalog`, called first in
`start_reading`), before the first board is built and with the loop's lock free; kept as bytes and
served as they are. It adds nothing to the event stream but `picks.catalog_rev`. It opens no file of
its own: everything comes through the views' own `RefData`, from the tables it reads once per run, so
the table and the cards cannot show two figures for one thing. Where an ore spawns, its share at each
spot, its mode and one rock's reading come from **the one index** `RefData` makes from the slim ore
table (the spots' rock mixes, turned around: the same 508 (ore, spot) pairs as the table's `found`
lists), read through `ore_names`, `ore_spots`, `ore_reading`, `spot_keys`, `spot_info` and `spot_mix`
(the places' groups also through `system_planets` and `planet_moons`, stage PG);
`ore_pick`'s `pickable` and `RefData.mining`'s share read the same index. The best refinery, the best
price and what an ore crafts come from `best_refinery`, `best_prices` and `crafts`. Places are named
by the service's place table (`LocationNames.place_short`). Measured on 2026-12-05 for the committed
tables (build 4.10.201.48085), in a fresh process with nothing read yet: 45,784 bytes with this PC's
price table (43,539 without one), and 45,295 (43,050) since stage PG grouped the places by planet, 13
groups in place of 31; built in 15 to 18 ms; the process's private bytes 1.6 MB higher
afterwards (2.6 MB when stage P2 read `ores.json` a second time, whole) and its peak working set
about 1.3 MB higher. Under `tracemalloc` (which slows it to about 75 ms) Python's allocations peak at
1.44 MB, of which 1.13 MB stays: the price, crafting, refinery and slim ore tables `RefData` keeps for
the views, and the index (the price and crafting tables are read at the start, not when a view first
asks for them). Every text is cleaned of control, bidi and zero-width characters (`catalog.cut`: the
zero-width ones since review T387) and bounded (a place's name 60
characters, every other text 60); every figure is a worded string; a crowd-reported figure always
carries its date, and one whose date cannot be read is left out (null).

A damaged entry of the ore table is left out, never raised, and `RefData.ore_index_skipped()` counts
it: a spot whose key is not a text of 1 to 60 characters that cleaning and trimming leave as it is,
or whose value is not an object; an ore whose name is not such a text of 1 to 40 characters, or
whose value is not an object (a page sends an ore's name and a spot's key back as they are, so a
longer one is left out, not cut); a rock row (`ship`, `vehicle` or `hand`; any other list is ignored)
whose ore is not such a name, whose share is not a number from 0 to 1, or whose rock is not a text. A
signature, scan reading or count of rocks that is not a whole number from 1 to 10**9 is no reading.

```json
{"schema": 1, "rev": "3f9a1c0d2b4e",
 "prices_from": "UEX, newest Nov 27", "refine_from": "reports, newest Nov 17",
 "ores": [
   {"ore": "Laranite", "pickable": true, "mode": "Ship", "tier": "Rare", "tier_rank": 3,
    "rock": "3,570", "top": "10,710", "top_rocks": "×3", "spots": 2, "systems": "Pyro, Stanton",
    "found_text": "2 spots · Pyro, Stanton",
    "at": {"lyria": {"share": 0.05, "text": "5%"}, "bloom": {"share": 0.1, "text": "10%"}},
    "refine": {"bonus": "+7%", "at": "ARC-L2", "date": "Oct 24", "value": 7},
    "sell": {"price": "33,000", "at": "Area 18", "date": "Nov 26", "value": 33000},
    "crafts": {"count": "41", "kinds": "ship components 22, armor 12, ship weapons 7", "value": 41,
               "cell": "41 · ship components"}},
   {"ore": "Hadanite", "pickable": true, "mode": "Hand", "tier": null, "tier_rank": 0,
    "rock": "3,000", "top": null, "top_rocks": null, "spots": 1, "systems": "Stanton",
    "found_text": "1 spot · Stanton", "at": {"aberdeen": {"share": 0.2, "text": "20%"}},
    "refine": null, "sell": {"price": "600,000", "at": "Area 18", "date": "Nov 26", "value": 600000},
    "crafts": null},
   {"ore": "Jaclium", "pickable": false, "mode": null, "tier": null, "tier_rank": 0,
    "rock": null, "top": null, "top_rocks": null, "spots": 0, "systems": null,
    "found_text": "no spawn record", "at": {}, "refine": null, "sell": null, "crafts": null}],
 "places": [
   {"system": "Stanton", "groups": [
     {"body": "ArcCorp", "spots": [
       {"spot": "lyria", "name": "Lyria", "kind": "moon", "ores": "Iron, Quartz, Laranite +2"},
       {"spot": "arc-l1-field", "name": "ARC L1", "kind": "field", "ores": "Iron, Ice, Titanium +1"}]},
     {"body": null, "spots": [
       {"spot": "stanton-asteroid-mining-bases", "name": "Asteroid mining bases in Stanton (51)",
        "kind": "asteroid bases", "ores": "Iron, Copper, Riccite +4"}]}]}]}
```

(Invented figures in the shapes of the real ones.)

| Key | Notes |
| --- | --- |
| `schema`, `rev` | 1; `rev` is 12 hex characters of the SHA-256 of the answer's own bytes with `rev` empty (`catalog.rev_of`), the same as the message's `picks.catalog_rev`. |
| `prices_from` | `"UEX, newest Nov 27"`: the newest date of the prices shown; null when none is (no price table: `data/reference/prices.json`, git-ignored). |
| `refine_from` | `"reports, newest Nov 17"`: the newest date of the refinery bonuses shown ("reports", not "crowd reports": some bonuses are terminal readings); null when none is. |
| `ores` | Every ore of `ores.json` that counts (`RefData.ore_names`: a name of 1 to 40 characters, unchanged by cleaning), in its order. |
| `ore` | `ores.json`'s own name, as it is, never cut (what `POST /api/picks/ores` takes back). |
| `pickable` | False exactly for an ore with no spawn record in this build (in no spot's rock mix: `RefData.ore_pick`, the pick route's own rule): six in 4.10.3. True exactly when `at` holds a spot: both come from the one index. |
| `mode` | `"Ship"`, `"ROC"` or `"Hand"`, from the modes of the ore's entries in the one index (`RefData.ore_reading`; no ore has two in 4.10.3; were there two, Ship before ROC before Hand); null for an ore that cannot be picked. |
| `tier`, `tier_rank` | `ores.json`'s tier (Common to Legendary, ship ores only) and 1 to 5 for sorting; null and 0 for an ore with none, and for one that cannot be picked. |
| `rock` | One rock's or deposit's reading (its signature), worded: a ship ore's ship rock (as for `top`); for a hand or ROC ore, the signature most of its spawn entries' rocks have, the smallest on a tie, else any rock's of that mode. Null for an ore that cannot be picked. |
| `top`, `top_rocks` | The most likely cluster's reading and its rocks, `"×3"`: the cluster size with the highest chance in the ship rock's own cluster preset (its asteroid rock, else any ship rock), the fewest rocks on a tie. Null for hand and ROC ores (no cluster rule) and for one that cannot be picked. |
| `at` | Each spot where the ore spawns (`RefData.ore_spots`, in the table's spot order) -> `{"share": 0 to 1, "text": "28%"}` (rounded). An ore that two of a spot's rock mixes list (three at Terminus in 4.10.3) has its larger share there, and so has the Mining view's card (`RefData.mining` reads the same index): Titanium at Terminus is 28% in both. The page reads `at[<the effective spot>]` for its Here column. |
| `spots`, `systems` | How many keys `at` has, and their systems A to Z joined by ", " (null with none). |
| `found_text` | The Found cell as drawn: `"5 spots · Pyro, Stanton"`, `"1 spot · Stanton"`, `"no spawn record"` for an ore that cannot be picked. |
| `refine` | The best dated bonus anywhere (`RefData.best_refinery`): `{"bonus": "+7%", "at" (the station's short name), "date", "value" (the number, for sorting)}`, or null. |
| `sell` | The best dated price anywhere for the refined commodity (`ores.json`'s `refined`): the first entry of `RefData.best_prices` whose date is a day, the rule a Mining card's `sell` follows with no place known, so the two agree when the top row has no date or one that is not a day (review T342 F3, T353; before, the row took `best_price` and was null then): `{"price": "33,000", "at" (the place's short name), "date", "value"}`, or null (always null with no price table, or with no dated price). Its `at`, and `refine`'s, is `catalog.place_text`, the rule the views name every price-table place by too (a card's `sell`, Selling's `best`, Salvage's lines, Cargo's `best`): cleaned of control, bidi and zero-width characters before it is cut, and null when the place's names and key all clean to nothing, so no bare "at" is worded (review T353 N1, T379). |
| `crafts` | `RefData.crafts(ore)` (`{"count", "kinds", "value"}`, from `reference/crafting.json`) with `cell`, the Crafts cell as drawn: the count, " · ", and the first kind's name without its count (`"41 · ship components"`), the count alone when no kind is named. Null when the table is missing or has no entry for the ore. |
| `best_spots` | T534: `{"": <best spots with no place>, "Stanton": <that system first>, "Pyro": ..., "Nyx": ...}`, each the block "Best spots" (under "Blocks the views share") describes, at 800, the picker's floor for an ore not picked (a picked ore's row takes `picks.ores[i].best_spots`, at its own floor). One entry under each system of the ore table's spots, so a known place always finds its own. Null for an ore that cannot be picked. The positions come from `reference/locations.json`, read once through `RefData` (`place_pos`, `spot_pos`, `refinery_places`). Measured on 2026-12-09 (committed tables, this PC's prices): the catalog 163,826 bytes (161,613 with no price table), of which these lists are 117,779; built in about 80 ms with the positions table's first read. |
| `modules` | T544 stage M: the ore's mining modules, the block "Mining modules" (under "Blocks the views share") describes; null for an ore that cannot be picked, as `best_spots` is, and for every ore while `reference/mining.json` is missing or stale. |
| `places` | The spots that count by system (Stanton, Pyro, Nyx, then any other A to Z), then by group (`body`). Since stage PG a group is a planet with its moons and its L-point fields: a spot's group is its `planet` in `ores.json` (`RefData.spot_info`: the planet it is or orbits, from the game's star map), null when it has none (belts, clusters, asteroid base groups, a station in a belt). In a system the groups stand in orbit order (`RefData.system_planets`, `ores.json`'s `systems.<system>.planets`), then any planet that list lacks, A to Z, then the null group, last; in a group the planet's own spot first, then its moons in orbit order (`RefData.planet_moons`, `systems.<system>.moons.<planet>`: by the letter of the moon's star-map record, Pyro5a to Pyro5f being Ignis, Vatra, Adir, Fairo, Fuego, Vuur; a moon that list lacks after them, A to Z), then the other spots by name. In 4.10.3: Stanton Hurston (10 spots), Crusader (8), ArcCorp (7), microTech (9), null (2); Pyro Pyro I (6), Monox (6), Bloom (6), Pyro IV (1), Pyro V (11: five fields and six moons), Terminus (6), null (2); Nyx one null group (5). An ore table from before stage PG (no spot names a `planet` and there is no `systems`) groups by the table's `body`, A to Z, null (last) for a spot whose `body` is null or is the name of a belt, each group's planet or moon first, then by name. |
| `spot`, `name`, `kind` | The spot's key (what `POST /api/picks/place` takes back), its name and its kind as `ores.json` gives them. |
| `ores` (of a spot) | Its three most common ship ores by share, and how many more: `"Iron, Quartz, Laranite +2"`; a spot with no ship ore names its other ores by the same rule, each with its mode word (`"Sadaryx (Hand)"`, the QV Breaker Stations; T661); null only for a spot with no ore at all. |

### The brief table's lookups (`RefData`, stage FW3)

Stage FW3. `RefData` reads `reference/briefs.json` once, at the first lookup that needs
it (the contract catalog's build at the service's start is that first use), through an object hook that
keeps each object as one tuple (its keys, shared, then its values; `refdata._Obj`): every row and family
whole, a site row cut to `name`, `where` and `own.not_hostile`, `_meta` to `build`, `change` and
`units`, and no encounter's `classes` or `classes_src`. `data/reference/pay.json` (git-ignored,
beside `prices.json`) and `reference/law.json` are each read at their own first use. A file missing, not
JSON or of the wrong shape gives an empty table; nothing raises. A table built before stage FW2b
or FW2c (no `sites`, `encounters` empty, null keys) is normal: those answers are None.

| Lookup | Answer |
| --- | --- |
| `has_briefs()` | True when briefs.json was read and holds a `families` object. |
| `family(key)` | The family's row with `key` (the table's own spelling; compared through `names.norm()`, a normalized form two keys share answering to neither but its own spelling), `shape_word` and `ladder_name`; None. |
| `family_span(key, up_to)` | `family(key)` with every span and three-word flag, `contracts`, `tiers`, `systems`, `pay_kind` and `blueprints` worked out again (the builder's rules) over exactly its rows, sub rows included, at or below `up_to` in `tiers`' order (the rows with no tier word then left out), and `up_to`; `up_to` None is the whole family (on the committed table this equals the builder's figures for every family). `ladder`, `offered`, `site` and the family's words stay the whole family's. None for a family the table lacks or an `up_to` its `tiers` lack. |
| `family_group(key, up_to)` | How many of the family's rows the record rates not soloable (ruling U38), over exactly the rows `family_span(key, up_to)` covers (one selection, `_span_rows`): `{"of", "at", "unrated", "tiers": {tier: {"of", "at", "unrated"}}}`, by the three scales `mental`, `risk` and `skill` (stage FW3b; a rating is an int from 1 to 7, and null, a bool, a text, 7.0, a 0 and an 8 are none): `at` the rows with any of the three at the rating 7, whatever the other two hold, `unrated` the rows with none at 7 and any of the three no rating; `knowledge` is not read; `tiers` one entry per tier word the rows carry, in tier order (rows with no tier word count in the top figures only). None exactly where `family_span` is. Stage CB1's cards read the same figures. |
| `brief(internal)` | `{"contract": the row, "family": family(row's family)}`, the row's `encounter` the object `encounters` holds under its key (no `classes`), None with no key or one that names nothing; a sub row is its parent's row with `sub_of`. None for a contract the table lacks: nothing is inferred from a name. `brief_row(internal)` is the row alone, its `encounter` still the key. |
| `ladder(key)` | `{"name", "scope", "ranks"}`; None. |
| `site_for(internal, text)` | `{"candidates", "where", "own_people", "own_not_hostile"}` over the contract's `sites` whose `name` fits `text` (through `norm()`; each `~mission(...)` filler fits any text), all of them while `text` is None; each fact only when every candidate has the same non-null value: `where` "indoors", "open" or "mixed" (`site_facts` passes those three words, `refdata.SITE_WORDS`, and answers None for any other, stage MIX), so candidates "open" and "mixed" read None. A site whose `own` is null (no own people) counts as `own_not_hostile` false, a faction not read as None (`site_facts(site)`). `own_people` (stage TR1): true for a site whose `own` is an object, false for one whose `own` is null, None for a row without `own` (or with one of another type); agreed over the candidates the same way. None for a contract whose `sites` is null and for a table with no `sites` object. |
| `pay_estimate(internal)`, `pay_source()` | SCMDB's figure (a number above 0; a sub row without one takes its parent's) and `{"source", "fetched"}`, only when pay.json was read, is well formed (`_meta` with `change`, `source` and a `fetched` day, `pay` an object) and its `_meta.change` equals contracts.json's (read from the head of contracts.json); else None. Whoever words a figure writes "est." and names the source and day. |
| `infraction(name)` | `{"name", "felony", "fine_x", "lifetime"}` from law.json by the name the log prints (through `norm()`); None. `lifetime` is the record's figure, in a unit neither the records nor the game's text name. |
| `stock_fit(cls)` | Stage CB1 (ruling U83): the class's `fit` as `ships.json` has it, `{"guns": [{"size", "n"}], "racks": [...], "shields": [...], "turrets": {"guns": [...], "racks": [...], "unlisted": n}}`, a copy; found as `ship()` finds a class (exact, then without regard to case). None for a class the table lacks, a row with no `fit`, or a `cls` that is not a text. `ship()`'s own dict has no `fit`. |
| `ship_weapon(name)` | Stage EN (T1053): `{"class", "name", "size", "kind"}` of a ship weapon from `reference/ship_weapons.json`, by the name the telemetry stream gives it: the class as it is, else the class with one entity id (`_` and six digits or more) taken off; None for any other name (nothing is guessed from its parts) and without the table, and the caller then shows the class. `name` is the name the game shows, `size` a whole number or None, `kind` one of gun, rocket pod, missile rack, bomb rack, mining laser, salvage head, tractor beam, towing beam, EMP, quantum interdiction. |
| `family_contracts(key, up_to)` | With `up_to` (stage CB1): the internal names of exactly the rows `family_span(key, up_to)` covers, in the table's order; `()` where that answers None. Without it, as below. |
| `family_keys()`, `family_contracts(key)`, `scale_word(scale, step)`, `price_commodities()`, `goods_prices(name)` | What the two catalogs read: the families in the table's order, a family's rows, a scale's word (steps from 1), the price table's names A to Z, and a commodity's lowest dated buy, highest dated sell and each place's own prices over the rows that count (a place, a day, a figure above 0). Since stage CG1b (the addendum's DK2) each place's entry is `{"buy", "sell", "buy_date", "sell_date"}`, all four always there: the raw day of the row the place's lowest buy and highest sell came from (among rows with the same figure, the newer day), None where the figure is None. |
| `sells(place)`, `trades_at(place)` | Stage CG1b (rulings U107, U111): what a terminal at `place` sells, a tuple of `{"commodity", "buy", "date"}`, one per commodity with a row there that counts on the buy side as `goods_prices` counts one: that place's lowest buy (a tie: the newer day) with its own row's raw day, by name A to Z; `()` for a place that is no text or is empty, no table, nothing sold. `trades_at`: true when at least one row at `place` counts on either side, else false. Neither raises on a damaged table, and neither keeps anything. |

Measured on 2026-12-06 for the committed table (build 4.10.201.48085, 2,343 rows, 170 families) [seen]:
- **The running service** (FW3's confirming review, `scdash.py run` from copies of main 33c9531 and of
  this stage, two runs each, with this PC's prices.json and pay.json, scratch data, no game followed):
  main holds a private working set of 31.8 to 33.8 MB (private bytes 34.3 to 36.3); with this stage 35.9
  to 37.5 MB (private bytes 38.9 to 40.7): **3.5 to 4.1 MB more**, the brief table being read at the start
  for the contract catalog. Main was already above the first build's 30 MB; ruling U40 accepts the cost
  and sets the line at 45 MB (DECISIONS SV-13), each service stage reporting
  its before and after.
- **The brief table alone** (tracemalloc, in a process that read nothing else of it): the slim table holds
  2.13 MB where a plain `json.load` of briefs.json holds 5.22 MB; reading it takes about 80 ms.

**The catalog's wording for one family (stage CB1, rulings U86, U89; `scdash/catalogs.py`).** Each is
used by the catalog's row and by Combat's cards alike, so a card and the table never differ in a word:

- `family_card(ref, key, up_to=None)`: one family's card over the part `family_span(key, up_to)` covers
  (`up_to` a tier's key, "Hard"); None where that answers None. The keys of the catalog's row (`giver`,
  `shape`, `setting`, `law`, `contracts`, `systems`, `rep`, `blueprints`, `marks`, `group`, `group_text`,
  `pay`, `pay_from`, `site`, `harm`) worded by the same functions, and `key`, `unlawful` (true, false or
  null), `contracts_text` (after `contracts`: "41 contracts", "1 contract", null where `contracts` is; CB1 fix 2), `needs` ("Needs " and the ladder's word for the part's lowest step from 1; null at step 0),
  `solo` and `risk` (the scale cells' `text`), `offered` (`offered_text`, the whole family's) and
  `encounter` ("Ships: Criminal, Very easy to Hard"; "People: up to 18, Example Gang", the largest count
  of the part, with ", some ?" after it when another count of the part is unknown, "People: up to 20,
  some ?, Pirates", and "People: ?" when none is known; both joined by "; "; never a count of ships or a
  class code; a group whose ships are [0, 0] is no ship). No tone and no `up_to`: Combat adds them.
  `site` is the whole family's cell. A held contract's own people line keeps its own count (`brief`).
- `site_text(indoors, mixed, open_, n)`, `own_text(flag, has, n)`, `harm_text(fam)`: the site cell's `text`
  and `own_text`, and the row's `harm` (below).
- `offered_text(fam)`: where a family is offered, whole pieces in the table's order joined by "; ", the
  longest run of the first pieces that fits `CARD_CHARS` with its tail "; +N more"; None with none.
- `tag_words(text)`: a group's name or a faction in words ("PrivateSecurity" "Private Security",
  "UEE_Navy" "UEE Navy", "Wave1" as it is), cut to 40; None for a non-text or an empty one.
- `pay_cell(fam, ref, up_to=None)`: with `up_to`, over `family_contracts(fam["key"], up_to)`.
- `CARD_CHARS = 160`: the bound of a card's `needs`, `encounter`, `offered`, `harm` and `own_text`; equal
  to `views.MAX_LINE` (a test of Combat's).

### The contract catalog (`GET /api/catalog/contracts`)

Stage FW3 (`scdash/catalogs.py`, `build_contracts`). Built once per service run in
`Service._build_catalogs`, called in `start_reading` right after the ore catalog, with the loop's lock
free; kept as bytes and served as they are; it adds nothing to the message but `picks.catalog_revs.contracts`.
Everything comes through the views' `RefData`. `{"schema": 1, "rev", "est_from", "families_text", "rows", "filters"}`
(`families_text`: "170 families in this build's table", "1 family ..." for one; CB1 fix 2):
`rev` is 12 hex characters of the SHA-256 of the answer with `rev` empty; `est_from` is `"SCMDB, Dec 5"`
(the estimates' source and fetched day) only when some row's `pay_from` is "estimate", else null;
`filters` lists the views (combat, cargo, mission, mining, salvage, any other A to Z), settings (Ship, On
foot, Vehicle), sides of the law and systems the rows carry. One row per family whose key a page can send
back (`pickgroups.valid_key`), A to Z by giver (none last), then shape word. **A family is group content
exactly when its `group` is "all"** (every row at step 7 of its mental, risk or skill scale, "not
soloable"; ruling U38, the three scales since stage FW3b): those rows are listed last and every
other row keeps its place. The page's "Solo" filter (stage CB2) hides exactly the rows whose `group` is
"all"; a "some" row is never hidden or moved: the page marks it with `group_text`, and marks the tier
choices whose `group` is "all" or "some". On build 4.10.201.48085 2 families are "all" (each of one
contract, the last two rows), 22 "some", 133 "none" and 13 "?"; 133 rows are not soloable (FW3 read
`mental` alone: 0, 20, 137, 13 and 116 rows) **[game]**. Every figure is worded; the only numbers are
`rank_min`, `solo.worst` and `risk.worst`. Measured on 2026-12-06: 106,105 bytes without a pay.json and
110,561 with this PC's (FW3), 106,165 and 110,621 with FW3b's three scales and site cells, 170 rows,
about 55 ms once the table is read (about 110 ms with the read); the test's bound is the measured figure plus
15 %, rounded up to the next 10,000: 130,000 from FW3b on 4.10, and 160,000 since 5.0, whose 198 rows measure
131,393 bytes (2026-12-18, build 5.0.205.33738).

`group` and a tier's `group` use the catalog's one rule for a three-word flag over rows
the record may not rate (`catalogs.group_word(of, at, unrated)`): over `of` rows, `at` of them not
soloable (`mental`, `risk` or `skill` the rating 7, whatever the other two hold) and `unrated` of them
unrated (none of the three at 7 and any of them no rating; a rating is an int from 1 to 7, so null, a
bool, a text, 7.0, a 0 and an 8, the scales' eighth word "No content like this yet", are none;
`knowledge` is not read, its step 7 naming no group; `RefData.family_group`, stage FW3b):

| Word | When |
| --- | --- |
| `"all"` | `of > 0` and `at == of` (one unrated row makes it "some") |
| `"some"` | `0 < at < of` |
| `"none"` | `at == 0`, `of > 0` and `unrated == 0` |
| `"?"` | `at == 0` and (`unrated > 0` or `of == 0`) |

| Field | What it holds |
| --- | --- |
| `key`, `pickable` | The family's key as the table spells it; `pickable` true when `family(key)` answers that key. |
| `giver`, `shape`, `view`, `setting`, `law`, `contracts`, `systems` | The giver (null for none), the shape's word, the view, "Ship", "On foot" or "Vehicle" (null), "Lawful" or "Unlawful" (null), the count as a text, the systems A to Z. |
| `rank`, `rank_min` | The band in the ladder's words ("Applicant to Hunter", one word when both ends are one step) and its lowest step: the record's requirement only, nothing about the user's rank; both null with no ladder or band. |
| `tiers` | `[{"tier", "word", "contracts", "group"}]` in tier order, `word` from `pickgroups.TIER_WORDS`, `group` the flag word over that tier's own rows (`family_group(key)["tiers"][tier]`); empty with none. |
| `solo`, `risk` | `{"text": the scale's word for the family's highest step, "worst": that step}`; null. `solo` is the worst step only: a family with one contract at step 7 has `worst` 7 and may be mostly soloable (`group`). |
| `group`, `group_text`, `group_tone` | Always present. `group_tone` (CB1 fix 2, the user's choice of Dec 8): "warn" where `group` is "all" or "some" and the family's record setting is in `catalogs.GROUP_WARN` (on foot; `views.COMBAT_WARN["card.group"]` is the same constant), else null; on build 4.10.201.48085 no on-foot family is group content, so no row is toned [seen 2026-12-08]. `group`: the flag word above over the whole family (`RefData.family_group(key)`'s top figures); `solo.worst` decides nothing (on build 4.10.201.48085 the 9 rows whose `solo` is null are "?", the three scales being null together). `group_text`: `catalogs.group_text(of, at, unrated)`, "5 of 41 not soloable" ("12 of 12 not soloable" for "all"), and with unrated rows among them "1 of 12 not soloable, 3 not rated", every figure worded; null when `group` is "none" or "?". |
| `site` | For a family whose `site` is not null: `{"sites", "indoors", "mixed", "open", "own_not_hostile", "no_list", "text", "own_text"}` (stage FW3b; `mixed`, the sites whose `where` is "mixed", "Partly indoors", since stage MIX). Each fact's members are the different sites its rows' lists name and the family's on-foot contracts whose search found no site, its own `site.no_list` (read from the family's record, never counted from the rows: a contract that is not on foot has a null list too; a `no_list` missing or not a whole number from 0 up counts as one), each of those an unknown member; each fact "all" (every member has it), "some", "none" (every member's fact known and none has it) or "?" (otherwise, which includes no member at all), the flag table's rule. `no_list` that count in words, "?" for a missing or malformed one, null for 0. `sites` and `text` count the listed sites only (`catalogs.site_text`): `text` names the counts that are not 0, in the order indoors, mixed, open, joined by ", ", the first with a capital, then " of N sites": "Indoors at 5 of 37 sites", "Partly indoors at 3 of 37 sites", "Open at 4 of 37 sites", "Indoors at 5, partly at 3 of 37 sites", "Indoors at 5, open at 12 of 37 sites", "Partly indoors at 3, open at 12 of 37 sites", "Indoors at 6, partly at 13, open at 33 of 54 sites" (the mixed part "partly at N" after "Indoors at N"); "Site: ? (37 sites)" with no such count, or "Site: ?" with no listed site, when the cell is `{"sites": "0"`, the four facts "?", ...`}`. Null only for a family whose `site` is null (no on-foot contract). On build 4.10.201.48085, 23 families have a cell and no site reads "mixed" [seen 2026-12-08]. |
| `marks` | "From the start", "From the start on some", "Not from the start", with "at 34% left" / "at 34 to 50% left" where the record gives it; null when it gives neither. |
| `window` | "Delivery window" (every row has a deadline), "Delivery window on some", null. No figure. |
| `rep` | The span on the family's own ladder, signed: "+25 to +250"; null. |
| `pay`, `pay_from` | Per row by DECISIONS VW-54's order without the log (the record's `pay`, else `RefData.pay_estimate`), the span over the figures: "33,250 to 711,750 aUEC" (`pay_from` "record"), "est. 12,000 to 45,000 aUEC" when any figure in it is an estimate (`pay_from` "estimate"); both null with no figure. |
| `blueprints` | "2 pools, 25 to 100%", "1 pool, 100%"; null. |
| `harm` | Stage CB1 (`catalogs.harm_text`): the family's do-not-harm flags in words: "Allies: do not harm" ("all"), "Allies: do not harm on some" ("some"), the same with "Civilians", allies first, joined by "; "; null with neither, with "none", or with no flags. |
| `site.own_text` | Stage CB1 (`catalogs.own_text`), in every site cell: who stands at the listed sites, in words: "The site's own people are not hostile by default at all 37 sites" ("at its 1 site" for one), "... at 22 of 43 sites" ("some"), "The site's own people: ?" ("?"), null for "none". Cut at `CARD_CHARS`, not 60. |

**Where a contract is taken (T1076, Dec 19):**

- Contract catalog, a row's new keys: `taken` (null for the mobiGlas, else {`text` 'Guild hall: Mercenary Guild board' / 'Guild hall: notice board' / 'Guild hall board, some in the mobiGlas', `hall` the card's sentence, `job` 'job: same town, same region, Nyx I', `where` 'indoors', 'indoors on 3, partly indoors on 4', 'indoors or open: ?' on foot with no word, or null}), `taken_at` (the filter's words that fit: "mobiGlas", "Guild board", "Notice board"; [] with a table that knows no boards), `guild` ({`name`, `rank` 'none to Contractor (1,550)' or null, `rank_min`, `rep` '+100 to +200 Mercenary Guild'} or null). `filters.taken`: the words some row has, [] with fewer than two.
- A card (`after`): `taken` and `guild`, over the pick's part.
- `picks.contracts.items[]`: `taken`, the row's `text` over the pick's part, or null.
- A contract block's `brief.taken` ('Guild hall: ...' or null); `brief.needs` adds ' and Mercenary Guild Contractor (1,550)'; `payout.rep` adds ', +100 with Mercenary Guild'. `brief.site` of a board contract: `where` from the template's hand word, `own` whose site the job picks ('An outlaws' site', 'Not an outlaws' site', 'A neutral site', else "?"), `candidates` null. On foot an unknown `where` reads "?" (toned on Combat as any "?" there); off foot a contract with no word has no `site`.
- The giver of a notice board's contract: 'Notice board' (`state._generator_words`).

### The daylight catalog (`GET /api/catalog/daylight`)

Plan T1144 (`daylight.catalog`; built once a run, 185 KB; 503 with why like the others). Public game data only: `{"rev", "still": [{"name", "system",
"say"}], "bodies": [{"key", "name", "system", "turn_ms", "g"?, "places"}]}`, Nyx I first, then Stanton's and Pyro's planets by the game's numbering,
each before its moons. A place: `p` its id, `n` its name, `k` `region`, `hall`, `site` or `city`, `s` the town (or, for a name its body has twice, the
position "69° N, 179° E"), `g` its ground as the page says it ("Desert"), `t` its trees: 1 "trees stand scattered there", 2 "trees can grow there, by
the plants' ranges of rain and warmth" (Nyx I alone; whether they stand there is not known), `m` 1 "mixed ground", `r` its region, `h` 1 at a hostile
site of Nyx I (each of these six only where there is one); `c` light, sunrise, sunset, dark: the ms in [0, turn_ms) each comes at, null where it never
does, `z` noon; `a`, only with all four null: `day`, `dusk` or `dark` for good. A change comes at every `t = c + shift_ms` (mod `turn_ms`), t in ms
since 1970, so its next one is `now + ((c + shift_ms - now) mod turn_ms)`; shift and trust come with the view's model. The towns are not in it (each
site says its own). `g`, `t` and `m` beyond Nyx I, and Nyx I's `t`, are `daylight.json`'s `lands`, `trees`, `trees_fit` and `mixed` (plan T1150): a
body's own `g` is the word all its places have, a forest has no `t`, and Crusader's four have none of the three. `still` names the two places with
people and no day. Local time: `12 + 24 * ((now - z - shift_ms) mod turn_ms) / turn_ms` hours, shown down to 10 minutes (`daylight.local_time`).
**When it is a wanted hour there** (`daylight.at_local`, `scdash.py sun --local`), in one sentence: the next time a place's own clock reads `hour` (22.5 for 22:30) is
`now + ((z + shift_ms + (hour - 12) / 24 * turn_ms - now) mod turn_ms)`, and where that moment, or the one a turn before it, is no more than the clock's
`trust.err_min` minutes from now, it is about now. The list has those first, the nearest to now at the top, then the soonest first; the light beside each is the
light at that moment, and the minute shown is the full one after it, so that at that minute it is that time there.
The page asks for whole hours (`dsWhen` in `web/app.js`), equal to `at_local` to the ms. A place with no local time (`z` null; none today) stands last there. A place about
now whose moment is 5 minutes off or more, as happens on a body not checked, says its count too: "22:00 in about 24 min", "22:00 about 24 min ago".

### The shop catalog (`GET /api/catalog/shops`)

**The shop catalog** (`GET /api/catalog/shops`; `picks.catalog_revs.shops`): {"schema", "rev", "shops_text", "prices_from", "old_text": "before 5.0", "days": [["Dec 19", false]] (true: before the patch), "shops": [{"key", "name", "at", "place": our id or null, "system", "deck", "sells", "n": goods reported, "day": index or null}], "things": [{"key", "name", "kind", "value", "rows": [[shop index, "1,400", day index]] cheapest first}]}. Built once a run; with no `stock.json` `things` is [] and the shops are those whose range `shops.json` knows.
Now's `site` at a place with services: {"at", "src", "rows": [{"k", "text", "shop": true on a shop row}], "shops": the place's key, only when shops are known there}. Desk rows and `run`: `fee`, only when known. Trade view: `fee_own`, only with a row.

### The goods catalog (`GET /api/catalog/goods`)

Stage FW3 (`catalogs.build_goods`). Built with the contract catalog.
`{"schema": 1, "rev", "prices_from", "rows"}`: `prices_from` is "UEX, newest Nov 27" (the newest day
among the figures shown, as the ore catalog words it), null with no row. One row per commodity of
`data/reference/prices.json` with a price that counts (a place, a day "YYYY-MM-DD", a figure above 0), A to
Z: `{"key", "pickable", "legal", "buy", "sell", "margin", "at"}`. `buy` is the lowest dated buy price
anywhere and `sell` the highest dated sell price anywhere (ties: the newer day, then the place key), each
`{"price": "7,100", "at" (`catalog.place_text`, as the ore catalog's: the short name, else the name,
else the key, null when all clean to nothing; review T379 N4, T387), "system", "date": "Dec 2", "value"}`
or null; `margin`
`{"text": "+2,300 a SCU", "value"}` is absent when either is null; `at` maps each place key to its
own `{"buy", "sell"}`, worded, with the day of each figure's own row in words beside it (stage CG1b, the
addendum's DK2; DECISIONS DP-13): `buy_date` ("Dec 1") present exactly where `buy` is not null, `sell_date`
exactly where `sell` is not null, `{"buy": "7,300", "sell": null, "buy_date": "Dec 1"}` (the place's lowest
buy and highest sell, among rows with the same figure the newer day). `legal` is null on every row: the price table's builder (`build_prices` in
`reference/build_reference.py`) keeps only each row's terminal, place, buy, sell and day, and each
terminal's name, kind, place, system and shop, so there is neither stock nor a legal flag to read.
With no price table: 200, no rows, `prices_from` null. Measured on 2026-12-06 with this PC's
prices.json of 2026-11-27: 145,795 bytes, 124 rows, about 27 ms (before stage CG1b's day keys). Measured again
on 2026-12-09 with that day's prices.json, with the day keys: 196,970 bytes, 124 rows, 50 to 90 ms; the same
file gives 145,697 bytes without them (`test_catalogs.RealTable` bounds it at 240,000).

Since stage CG1b: `{"schema": 1, "rev", "prices_from", "goods_text", "rows"}`. `prices_from` is over the
days of every figure the catalog holds, the `at` entries' with the rows' buy and sell (DK2), so it names
the newest day a reader of the table can meet. `goods_text` (DK3) words how many rows it sends, as the
contract catalog's `families_text`: "124 goods with a price", "1 good with a price", null with no row.
The row maker is one (`catalogs._goods_row`), read by three functions Cargo's model uses too:
`goods_row(ref, names, key)` (one commodity's row exactly as the catalog makes it, or None: a key that is
not a table name, compared exactly with no alias, one `pickgroups.valid_key` refuses, no price that
counts), `goods_card(ref, names, key, here=None)` (`{"key", "buy", "sell", "margin", "days"}` or None:
the row's entries each with `here`, true only on the entry whose own place key is the text `here`; the
row's margin or null; `days` the raw days of the buy and the sell entry, buy first, which the model takes
off) and `prices_from(days)` ("UEX, newest Dec 3" over the days that are "YYYY-MM-DD", None with none).

### The blueprint catalog (`GET /api/catalog/blueprints`)

Stage AC1 (rulings U119 to U121). **The table** is `reference/blueprints.json`
(tracked), written by `python tools/guide_catalog.py blueprints` from the game's records alone (never
the SCMDB extract, nothing private; `--check` answers 1 when it would change). Not SC Guide's git-ignored
`guide/data/game/live/blueprints.json` (`python tools/guide.py kb build`, the whole catalog). One row per blueprint of
class player, sorted by key (lower case first), each `{"key", "name", "name_src", "kind", "slot", "size",
"time_s", "needs", "stats", "pools", "start"}` (`start` true for the ones every player has from the start; the
dashboard does not read it, the page `/blueprints` does); a need is `{"resource", "ore", "amount", "unit", "min_quality",
"slot", "alt"}`, `alt` true where the recipe lets the crafter choose (never worded as needed whole). Its
`_meta.lookup` says every field. Build 4.10.201.48085: 1,627 rows, about 1.0 MB.

**The lookups** (`RefData`, read at the first of them; every row checked by `_blueprints_hook`: a row
that is not an object, has no key of 1 to 120 characters, or names a key twice is left out; a field of
a wrong type reads as null or []; at most 20 needs, 16 stats and 32 pools a row; nothing raises; noted
as `blueprints` in `loaded`):

| Lookup | Answers |
| --- | --- |
| `has_blueprints()` | True when blueprints.json was read and `rows` is a list. |
| `blueprint(key)` | The row as a new dict with every field (`needs` a list of dicts), `key` in the table's own spelling: compared exactly, then through `names.norm()` where that form is one row's alone. None for a key the table lacks, a non-text, a text over 200 characters, or no table. |
| `blueprint_keys()` | The keys in the table's order; `()` with no table. |
| `families_awarding(key)` | The contract families whose contracts hand out a pool that holds the blueprint: `[{"family", "giver", "shape", "chance", "pool_size"}]`, one row a family from its entry with the highest chance (a tie: the smaller `size`, then the pool's name), the highest chance first, then the smaller pool, then the family key. A chance counts when it is a finite number above 0 and at most 1; a sub row reads its parent's row; `giver` and `shape` are the family's `giver` and `shape_word`; `pool_size` null when not a whole number. `[]` when the tables were read and no family hands it out; **None** when either table is missing or the blueprint table lacks the key. The pools index is made at the first call. |

**The answer** (`catalogs.build_blueprints(ref)`; `catalog.TableError` with no blueprint table), the rows
in the table's order, each text cut and cleaned as the goods catalog's are (an invented example):

```json
{"schema": 1, "rev": "c9d310a4b2e1", "blueprints_text": "1,627 blueprints in this build's table",
 "rows": [{"key": "qdrv-s03-example-drive", "name": "Example Drive", "kind": "Ship component",
           "slot": "Quantum drive", "size": "S3", "time": "28 min", "value_time": 1710,
           "needs": "Agricium 4.28, Example Gem 3 (a choice)", "min_quality": "600",
           "stats": "Fuel use, Speed", "from": "3 contract families", "from_n": 3}]}
```

- `kind`: "Armor", "Personal weapon", "Ship weapon", "Ship component"; any other stored word as it is.
  `slot`: the stored type in plain words (`slot_text`: a dot and an underscore a space, "QuantumDrive"
  "Quantum drive"), null with none. `size`: "S3", null with none.
- `time`: under an hour whole minutes, rounded down, at least "1 min"; from an hour hours and minutes,
  the minutes in two digits ("2 h 05 min"; never "2:05", which beside a clock reads as a time of day).
  `value_time`: `time_s`, for the sort. Both null with no time.
- `needs`: each need's ore (else its resource) and amount, the SCU ones first by the largest amount, then
  the others (a count, such as a hand-mined gem) in the recipe's order, " (a choice)" after a need whose
  `alt` is true; whole pieces within 160 characters, ", +N more" after them. `min_quality`: the highest
  among the needs ("600", "1,000"), null with none. `stats`: the labels joined, null with none.
- `from`, `from_n`: `families_awarding`'s count: "3 contract families", "1 contract family", "No contract
  family" with 0; "?" and null when it answers None (the brief table missing).
- `blueprints_text`: "1 blueprint in this build's table" for one row.

### The frame capture: `service.frames`, `status.frames`, `frames.enabled`

T619 stage F3 (dashboard/AGENTS.md, "The frame capture"). The message's `service` block carries
`frames`: `{"on", "state", "text"}`. `on` is the switch in force (false in a replay). `state` is one of
`off`, `waiting`, `starting`, `capturing`, `unavailable`, `failed`; `text` the pop-up's words for it
("Waiting for the game", "Starting: waiting for the game's display line in Game.log", "Starting: the
last run is still being written" (T626), "Capturing since 7:30 PM", the source's words such as
"PresentMon is not installed (its SDK was not found)", or
"Stopped: ..."), null when off; at most 200 characters. It changes only with the state, never with the
rows, so it sends no message a second. The settings pop-up's *Frame rate capture* row draws `on` as its
choice and, while on, `text` after its help sentence. `POST /api/settings` takes `frames.enabled`, "on" or
"off" (anything else 400; 409 in a replay), and its answer's `settings` holds it. `status.frames` is
`{"enabled", "why_off", "state", "text", "since", "run", "rows"}`: `since` the run's start (ISO), `run`
the current or last run file's name, `rows` its `s` rows so far.

The files, under `data/frames/` (git-ignored): `run-<UTC>.jsonl`, one per run of the game (the design's
run file: `head`, `place`, `s` and `end` lines; `frames.py`'s docstring has the fields), `readings.jsonl`,
one line per place a run spent 60 s of rows in (`frames.reading_line`), and `runs-read.txt`, the names of
the run files read, one a line.

### The stats event: `stats`, `service.stats`, `status.stats`, `stats.enabled`

T658 (the plan is `.claude/scbot/notes/T658/PLAN.md`, git-ignored; the sampler is `scdash/sysstats.py`,
its wiring `Service._setup_stats` and the `_st_` methods). The PC's load, temperatures, power and memory,
the game's frame rate and its graphics settings, once a second, beside the Events feed.

**The switch** `stats.enabled`: false in the code (`config.DEFAULTS`) and in `config.example.json`, so a
clone, a replay and every test instance sample nothing; `config.stats_setting` judges the `stats` block
alone and fails closed (a `stats` that is not an object, a key other than `enabled`, `limits` and `_...`,
an `enabled` that is not true or false: off, with the words why). It is read live, as `frames.enabled`:
a hand edit of `config.json` is followed at the service's next look at the file, and so are the limits.
`POST /api/settings` takes `stats.enabled`, "on" or "off" (anything else 400; 409 in a replay, "a replay
samples no stats"), writes true or false, and its answer's `settings` holds it. The message's `service`
block carries `stats`: `{"on": <bool>, "custom": <bool>, "limits": [...]}`, the switch in force (false
in a replay) and, since T658 stage S5, the limits' rows (*The limits in the message* below).

**The game's own numbers** (plan T1009 stage B6a, its key K7; checked by `tests/test_sysstats_server.py`).
With the game's stream read (Star Citizen 5.0's, through CIG's SDK) and the game's *Game Telemetry
Debug Info* option on, the stream's model has a `debug` block, and then, and only then, the event has the
key `server` and `gpu.vram` can be the game's own (both below). Without that block both keys are absent,
not null, and the event is what it was before that stage, byte for byte: with no stream, with
the option off, and in a replay, which samples nothing. The sampler asks the service for the model once a
sample (`Service._st_stream`: `_ro_model`, one reference the loop replaces whole), reads it and keeps
nothing of it; one sample whose read raised has no `server`. No text the game sent is in the event.

**The sampler** (`sysstats.Sampler`, one thread `scdash-stats`): only a live instance with the switch on
has one. Each turn of the loop, under the main lock and with no I/O, hands it a new snapshot of the game
(`_st_turn`, replaced whole); after the turn, outside the lock, the loop starts or stops its thread to
match the switch (`_st_apply`). The loop waits on it only in `stop`, at most 1.9 s (`sysstats.STOP_S`),
at a switch-off and at the service's stop, and once per start: a source call that never returns (a GPU
driver reset) leaves that thread behind, a new start is refused while it is held and tried again each
turn, and the event goes stale on the page. The sampler takes no lock the loop holds. Every second it
asks for the pages on the state stream (`hub.clients`): with none it calls no source at all; with one or
more it reads its four sources, builds the event and publishes it as the side event `stats`. A test
instance given no sources (`Service(stats_sources=...)` gives them) gets `FencedStatsSource`s under the
tests' fence, which cannot be opened ("not in a test"), so no test reaches NVML or the performance
counters. Nothing is written under `data/`, and nothing is logged per sample: one line when a source
changes state, one when the switch changes, and the limits' problem lines once each time they change.

**The game's state word** (the event's `game.state`), from the service: `off` while the game is not
running; `capture_off` while it runs with `frames.enabled` false; then the frame capture's own state
(`service.frames.state`): `waiting` or `starting` as `starting`, `capturing`, `unavailable`, `failed`.
While capturing the sampler gets the capture's `recent` rows (`FrameCapture.recent()`) and the run's
head (its picture gives the renderer and the refresh rate); `no_frames` is the sampler's own, when the
newest row's second ended more than 10 s ago. The page draws `–` for `off` and `capture_off`, `?` for the
rest but `capturing`.

**The event's data**, one line of ASCII JSON (invented values; shown wrapped):

```json
{"v": 1, "t": 1797103445,
 "game": {"state": "capturing", "word": null},
 "fps": {"text": "57", "level": "ok", "word": null, "low": "33", "ms": "17.5", "limit": "GPU-bound"},
 "graph": {"step_s": 5, "top": 60, "fps": [58, 57, null, 44, 43, 57]},
 "gpu": {"load": {"text": "92", "fill": 0.92},
         "temp": {"text": "71", "level": "ok", "word": null},
         "power": {"text": "298", "of": "320", "fill": 0.93, "level": "ok", "word": null},
         "vram": {"text": "7.9", "of": "10.0", "fill": 0.79, "level": "ok", "word": null}},
 "cpu": {"load": {"text": "31", "fill": 0.31, "level": "ok", "word": null},
         "power": {"text": "112"}, "temp": null},
 "mem": {"text": "26.3", "of": "63.9", "fill": 0.41, "level": "ok", "word": null},
 "settings": {"text": "Vulkan · 3840x2160 · DLSS Performance · Medium · VSync on · 120 Hz",
              "parts": ["Vulkan", "3840x2160", "DLSS Performance", "Medium", "VSync on", "120 Hz"]}}
```

- Every number is worded by the service (a string); the page adds only fixed labels and units. A value
  that cannot be read has `"text": null` (with `"fill"`, `"level"` and `"word"` null, `"of"` kept when
  known): the page draws `?`. `settings` unreadable is `{"text": null, "parts": []}`. `cpu.temp` is
  always null: there is no CPU temperature (the user's answer of 2026-12-12), and the page ignores it.
- `game.word` is the state's words ("Game not running", "Capture off", "Starting", "No frames",
  "Capture unavailable", "Capture failed"), null while capturing. Outside `capturing` every `fps` field
  and `graph` are null.
- `fps.text` is the frame rate of the last 3 rows (`frames.figures`), taken only when the newest row's
  second ended at most 10 s ago; `low` the 1 % low over the last 60 rows (null under 10); `limit` what
  held the frame over the last 10 rows: `GPU-bound`, `CPU-bound`, `Capped`, `Mixed`, or null.
- `graph.fps`: 60 whole numbers or nulls, oldest first, one per 5 s on Unix seconds divisible by 5.
- `server`, only with the stream's `debug` block, the event's last key (invented values):

  ```json
  "server": {"state": "ok",
             "fps": {"text": "28", "level": "ok", "word": null},
             "ping": {"text": "64", "level": "ok", "word": null},
             "loss": {"text": "0.4", "level": "ok", "word": null}}
  ```

  The server's frame rate (whole), the ping in ms (whole, "1,240") and the packet loss in percent (one
  decimal under 10, whole from 10, "0" for none). `state` `stale`: the model is stale, every text `?` and
  every level null; else `none`: the model's `game.state` is `front_end` or `loading`, so no server is
  joined, every text the en dash `–` and every level null; else `ok`, where a number the stream did not
  send is `?` with a null level. Each is judged on the number shown, as the frame rate is.
- `gpu.vram` is the game's own figures (`debug.vram_used_mb` of `vram_budget_mb`, in GiB to one decimal,
  the percent judged by `vram_pct`) when the model has both numbers, a budget above 0, and is not stale;
  the row then has a last key `"from": "game"`. Otherwise it is the card's and has no `from` key.
- `level` is `ok`, `warn` or `bad` (null without a value); `word` the level's word at warn and bad
  (the frame rate `LOW` / `VERY LOW`, the GPU's temperature `WARM` / `HOT`, its power `NEAR LIMIT` /
  `AT LIMIT`, its memory and the PC's `NEAR FULL` / `FULL`, the CPU load `HIGH` / `MAXED`, the server's
  frame rate `LOW` / `VERY LOW`, the ping and the packet loss `HIGH` / `VERY HIGH`). A level is entered at
  its number and left for a better one only once the value is back past it by 2, the packet loss by 0.5
  (`sysstats.MARGINS`); a value of 0 always clears a level that is high. `gpu.load`, `cpu.power` and the plain `fps` fields have no level.

**The limits** (`stats.limits` in `config.json`; each a `warn` and a `bad` number): the recommended ones
are `fps` 45 / 30 (low is bad), `gpu_power_pct` 95 / 100, `vram_pct` 90 / 97, `cpu_load` 85 / 95,
`mem_pct` 85 / 95, and `gpu_temp` from the card itself (10 under its "GPU max" threshold, and that
threshold; 83 / 93 when the card gives none); and, for the server's numbers (plan T1009 stage B6a),
`server_fps` 10 / 5 (low is bad; 20 / 10 until T1048), `ping` 150 / 300 ms and `loss` 2 / 10 percent, read from the file
with or without the game's stream. `config.stats_limits` is their one reader: a pair that is
not two whole numbers within its range in the right order (`config.stats_pair_fault`, the write's rule
since T658 stage S5) takes its recommended one, with a problem line in the log. They are in force from
the next sample after a write or a hand edit (*In force at once* below).

**The limits in the message** (T658 stage S5, plan section 9): `service.stats` is (invented values)

```json
{"on": true, "custom": true,
 "limits": [{"key": "fps", "label": "Frame rate", "unit": "fps", "low": true,
             "warn": 50, "bad": 35, "rec": {"warn": 45, "bad": 30}, "min": 1, "max": 1000},
            {"key": "gpu_temp", "label": "GPU temperature", "unit": "°C", "low": false,
             "warn": 83, "bad": 93, "rec": {"warn": 83, "bad": 93}, "min": 30, "max": 120}, ...]}
```

- Six entries in this order (`config.STATS_LIMIT_ROWS`, the one table of labels, units and
  ranges): `fps` "Frame rate", "fps", 1 to 1000, low is bad; `gpu_temp` "GPU temperature", "°C", 30 to
  120; `gpu_power_pct` "GPU power", "% of limit", 10 to 110; `vram_pct` "GPU memory", `cpu_load` "CPU
  load" and `mem_pct` "Memory", each "%", 1 to 100. Every number is a whole number. In a live instance,
  and nowhere else, three more follow (`config.STATS_SERVER_ROWS`, joined by
  `Service._st_rows`; there whether or not the game's Debug Info option is on): `server_fps` "Server frame
  rate", "fps", 1 to 1000, low is bad; `ping` "Ping", "ms", 1 to 9999; `loss` "Packet loss", "%", 1 to
  100. "The rows in force" below are these six or nine.
- `warn` and `bad` are the numbers in force (the file's usable pair, else the recommended one); `rec` the
  recommended pair, by the levels' own rule (`sysstats.limit_pair` with no limits, rounded half up):
  `config.DEFAULTS`', but for `gpu_temp`'s, from the card's threshold once the GPU source has read it
  (83 / 93 before and without one). `custom` is true exactly when a pair in force differs from its
  recommended one, so a pair the file holds equal to it, or one the reader refused, does not count.
- The same block in a replay, with `on` false. The message is sent again when the switch, the limits in
  force or `gpu_temp`'s recommended pair change (`_st_take_switch`, `_st_turn`), and at no other time
  because of this block.

**The limits' write** (T658 stage S5): `POST /api/settings` with `{"key": "stats.limits", "value": ...}`,
the value the word `"recommended"` (exactly) or an object of one or more pairs of the rows in force,
`{"fps": {"warn": 50, "bad": 35}}`. It is judged before the lock (`service.stats_limits_value`), the pairs
in the rows' order, and the first fault answers 400 with nothing written. The `error`'s exact words (with
nine rows in force the first says "one to 9 pairs", and the second names the nine):

| What | `error` |
| --- | --- |
| Another word or type (`"Recommended"`, `5`, `null`, a list), `{}`, more entries than rows in force | `limits must be "recommended" or an object of one to 6 pairs, like {"fps": {"warn": 45, "bad": 30}}` |
| A name not among the rows in force | `a pair's name must be one of: fps, gpu_temp, gpu_power_pct, vram_pct, cpu_load, mem_pct` |
| A pair that is not an object of exactly `warn` and `bad` | `Frame rate: give warn and bad, and nothing else` (the pair's label) |
| A number that is not a whole number within the range: a bool, a text, `45.5`, `45.0`, `1e3` (JSON floats), past `min` or `max` | `GPU memory: whole numbers from 1 to 100` (the label, `min`, `max`) |
| Amber not above red for a frame rate, or not below it for the rest (equal included) | `Frame rate: amber must be above red`, `GPU memory: amber must be below red` |

409 in a replay ("a replay samples no stats"). The write goes through the settings' own path (the lock,
the signature, every refusal of "The settings write" above): the pairs named replace theirs in place
and a new one goes last; then every pair equal to its recommended numbers is taken out of the file (so
it follows them if they change); with none left, or with `"recommended"`, the key `stats.limits` is taken
out, and `stats.enabled` and every other key stay as they were (an empty `stats` group too). An entry
the pop-up does not write (a `_` comment, a pair a hand edit left unusable, one of the server's three
while they are not in force) is kept. A `stats.limits`
that is not an object is a 409 for a write of pairs ("is there and is not an object"), and taken out by
`"recommended"`. `changed` is false when the file held that already, and then nothing is written. The
answer's `value` is the word or the pairs given, in the rows' order; `settings["stats.limits"]` the
pairs in force; `applied` true when each pair named (every pair, for the word) is in force. The log line
and the recorder's `setting` mark carry the value as names and numbers ("fps 50/35, cpu_load 70/90").

**In force at once** (R27): the live look after the write, and after a hand edit, hands the sampler the
new limits; at its next sample `sysstats.Sampler` sees other limits than at its last one and drops the
levels' memory first, so no level is held by an old number's margin. Checked by
`tests/test_stats_limits.py` (R24 to R28).

**`status.stats`**: `{"enabled", "why_off", "sampling", "pages", "samples", "last_ms", "sources"}`:
`sampling` true while the thread runs and a page was open at its last sample, `pages` the pages on the
state stream, `samples` the samples since the sampler was made, `last_ms` the mean CPU time of the last
60 samples (null before the first), `sources` each of `cpu`, `mem`, `gpu`, `cpu_power` as `ok`,
`unavailable: <words>` or `not read yet`. `scdash.py status` prints it as one line:
`Stats     on: sampling for 1 page, 0.9 ms a sample (gpu ok, cpu power ok)` (CPU load and memory added
when they are not read), `Stats     on: no page open, not sampling`, or `Stats     off (<why>)`.

### Force feedback: `service.ffb`, `status.ffb`, `POST /api/ffb`

Plan T693 stage B3b-1 (the plan is `.claude/scbot/notes/T693/PLAN.md`, git-ignored; the code is
`scdash/ffb.py`, its wiring `Service._refresh_ffb`, `_ffb_read`, `_ffb_set` and `_api_ffb`). The force
feedback service (`ffb/`, a process of its own) keeps its files in `ffb/data/`; the dashboard reads
`status.json` and `settings.json` there and writes nothing there itself. The page's side is stage B3b-2.

**Installed** means `ffb/data/lock` exists: the service makes it at its first run and leaves it. The
dashboard stats it and never opens it. In a replay nothing is installed, and in a test instance under
the tests' fence (`SCDASH_TEST_NO_GAME`) neither, unless `SCDASH_TEST_FFB` names a folder (a test may
also give `Service(ffb=(folder, script))`). While installed the loop looks every 2 s
(`ffb.LOOK_SECONDS`, the loop woken for it), while not with one stat every `process_check_seconds`; the
files are read outside the lock. The block carries no time, so a message goes out only when a word or
a value changes. A look begun before a change from the page is dropped (that change set a newer block).

**`service.ffb`**: null when not installed; else (invented values):

```json
{"known": true, "word": "Not seated", "kind": "rest",
 "text": "Plays once you sit in the pilot's seat of a ship.",
 "enabled": true, "settings": "ok", "master": 80, "cap": 60,
 "effects": [{"name": "boost", "label": "Boost", "text": "A rumble while you boost", "on": true, "strength": 70},
             {"name": "hull_groan", "label": "Hull groan", "text": "", "on": false, "strength": 100}]}
```

- `known`, `word`, `kind` (`live`, `dry`, `rest`, `fault` or `unknown`) and `text` come from `status.json`
  alone, through the table `ffb.ROWS`, with `active` (`Live`, or `Dry run` when `dry` is true) and `off`
  with why `settings` (`Off`, or `Bad settings` when `settings` below is `invalid`). A status that is
  missing, unreadable, more than 10 s older than the dashboard's clock by its `written` or more than 5 s
  ahead of it, or a `(state, why)` pair the table lacks (`muted`, `off` with `switch`, a why it does not
  know): `known` false, `?`, `unknown`, "The service's status is not known.", never the raw words. One
  failed open is tried again after 50 ms, and the last good parse covers one unlucky read (an open or
  read that fails twice, or bytes that are not JSON) while its own `written` is within 10 s; a missing
  file is never covered (the service removes it when it ends), nor a whole file that breaks a rule,
  which is not known at once.
- `enabled` comes from `settings.json` alone: its value (one that is not a bool is false), true when the
  file or the key is absent, null when the file is invalid. `settings` is the dashboard's own reading of
  the file: `ok`, `default` (no file) or `invalid`, by `scffb.settings.load`'s rules (`test_ffb.py`
  holds the two together on a table of files).
- `master`: the file's when it names it (a finite number, clamped to 0..100), else a fresh status's,
  else 100; with an invalid file, a fresh status's or null.
- `cap`: a fresh status's `cap` when it is a finite number over 0 and at most 100, else null. The
  dashboard holds no number for it.
- `effects`, at most 64 rows `{"name", "label", "text", "on", "strength"}`. With a fresh status: each
  name it lists that matches `[a-z][a-z0-9_]{0,31}`, in its order; `on` and `strength` the file's where
  it names them, else the status's (a status value that is not a bool, or not a number from 0 to 100, is
  null). With no fresh status: the file's entries that hold both keys, in the file's order. With an
  invalid file: the status's values. `label` and `text` are the status entry's own (`label` 1 to 24
  characters, `text` up to 60, letters, digits, spaces and `,.'()/%-` only), else `ffb.EFFECT_WORDS`,
  else the name with `_` as a space and a capital first letter, and "". No list in the dashboard decides
  which effects exist.

**`status.ffb`**: `{"installed", "status", "state", "why", "settings"}`: `status` is `fresh`, `stale`,
`missing` or `unreadable`; `state` and `why` the status's when they are words of the service's shape,
else null; all null but `installed` when not installed.

**`POST /api/ffb`**, guard CHANGE, `{"key": "<name>", "value": <value>}`, exactly those two fields:

| key | value | the argument to `set` |
| --- | --- | --- |
| `enabled` | `"on"` or `"off"` | `true` / `false` |
| `master` | a whole number 0 to 100, a JSON integer (not a bool, not `80.5`, not `80.0`, not `"80"`) | its digits |
| `<effect>.on` | `"on"` or `"off"` | `true` / `false` |
| `<effect>.strength` | a whole number 0 to 100 | its digits |

`<effect>` matches the name rule and is a name of the block in force. The change runs `python
ffb/scffb.py set --data <folder> <key> <value>` (`ffb.Writer`: the script and the folder fixed when the
service is made, `cwd` the repo root, every stream at the null device, no window, at most 3 s; about
65 ms), under the main lock (`_locked_change`). Its key and value are built from fixed words and the
checked values only (`ffb.parse_change`), so no argument begins with `-`. On exit 0 both files are read
again at once and the answer is `{"ok": true, "ffb": <the block>, "view": {...}}`; the message that
follows carries the block. Nothing is set from the request itself. One line in `service.log` per run:
`force feedback: <key> set to <value>: <ok|invalid|refused|failed>`.

| Status | `error` | When |
| --- | --- | --- |
| 400 | `key must be enabled, master, <effect>.on or <effect>.strength`, `value must be on or off`, `value must be a whole number from 0 to 100`, `unexpected field ...` | a body, key or value outside the table (nothing run) |
| 400 | `the force feedback service lists no effect '<name>'` | an effect the block in force does not list (nothing run) |
| 409 | `a replay has no force feedback` | a replay |
| 409 | `the force feedback service has never run here: nothing was changed` | not installed |
| 409 | `the force feedback settings file is not valid: nothing was changed; fix it or delete it` | the file invalid before the run (nothing run), or exit 1 with the file invalid after it |
| 409 | `the force feedback service does not take that setting` | exit 2: a key or value the service's code on disk does not take |
| 503 | `the force feedback settings could not be written: nothing was changed` | any other exit, a time-out or an OSError; and exit 1 on a file that still reads valid (the script itself failed, such as an import error) |

An invalid settings file is never replaced: the dashboard never writes there, and `set` refuses it.

## The terminal

*Added 2026-11-29 with stage 4b-B (`scdash/server.py` `ByteStream`, `scdash/terminal.py`
`Terminal` and `key_bytes`, `scdash/service.py`), read from the code and checked by
`tests/test_terminal_service.py` and `tests/test_terminal.py` (`KeyBytes`, `TheStuckWriter`). It
replaces the copy in the stage briefs' CONTRACT.md. Since stage 4b-C (`scdash/windowkey.py`, the
guard's `window_ok`; `tests/test_window_key.py`) every endpoint below also needs the window's own
key, which only the dashboard's window gets ("The window's key" below).*

**The switch (stage S4; checked by
`tests/test_terminal_switch.py`).** `terminal.enabled` is live: the settings pop-up writes it
(`POST /api/settings`, "The settings write" above), and the service's look at `config.json` takes a
hand edit as it takes the theme (within a second or two while the game runs, one loop turn, about
10 s, while it does not). Every live instance makes the terminal's parts at its start, and the switch
is a gate in front of them:

| Part | On | Off |
| --- | --- | --- |
| The terminal, its stream, the window's key | made at the start in every live instance | the same objects, made at the start |
| `POST /api/terminal/in`, `size`, `start`, `stop` | as below | after the guard (no key: 403 first), 503 `{"error": "the terminal is off"}` |
| `GET /api/terminal/out` | as below | after the guard, 503 `{"error": "the terminal is off"}` before any header; readers attached at the switch are ended, with no closing event of their own (the off's `status`, `idle`, and the new run's `reset` can reach them first) |
| `POST /api/terminal/enter` | as below | as below: the window's key, whatever the switch |
| `/vendor/xterm/*` | served | 404 |
| The page's policy | a fresh style nonce in each page | no nonce (today's string) |
| `data-terminal` on a page served now | `on` | `off` |
| `service.terminal` in the message | true | false |
| The window with the game: ticket, drop, hold | given | given; the hold (`busy()`) says no |
| `status`'s `terminal` | `enabled` true and the run's figures | `enabled` false and the figures of the last run (its processes falling to 0) |

- **Off ends Claude at once**, with no confirmation (the user's answer, 2026-11-30): the gate is
  closed inside the terminal's lock (a start, a key or an attach that got past a route's check a
  moment earlier is refused there), the state is `idle` with "The terminal was switched off."
  whatever it was (`exited`, `failed` and `missing` too, the exit code cleared, `interrupted`
  dropped), the stream starts a new run (nothing of the ended screen is kept or replayed), and on a
  thread of its own `terminal.json` is written with `running` false, then the tree ended (at most
  5 s). So the next start does not ask "continue or start new". The service's stop joins that
  thread, so the terminal is still ended first at a stop that comes during an off.
- **On** opens the gate, drops `interrupted` (a cut-off run the service found is let go, as after the
  120 s, and `terminal.json` says `running` false) and makes an autostart due: the window's page,
  reloaded, attaches and Claude starts with a **new conversation** (the user's answer, 2026-11-30).
  Nothing starts while no window's page is attached.
- **Judged by the start's rule:** only `true` is on; `false`, no key and no `terminal` are off; any
  other value (`"true"`, `1`, `null`, a `terminal` that is not an object) is off, with a note in the
  log and `status`'s `from` `"refused"`. A damaged or unreadable file changes nothing; **a missing
  file changes nothing either** (one log line), so a tool that deletes and writes the file again
  cannot end a conversation; the next start reads a missing file as off.
- **Only `enabled` is live.** The other eleven keys are the ones the service started with; a change
  of them still logs "a restart is needed", and flipping `enabled` logs none.
- **A replay** makes none of it: every terminal route is a 404, `data-terminal` comes from
  `--terminal` (layout only), and the replay's own `terminal.enabled` is not read while it runs.

The message on `/api/stream` carries `service.terminal` as the switch in force (it changes while
the service runs), and nothing else about the terminal goes on it.

### The trade desk: `service.trade`, `status.trade`, `trade.enabled`, `POST /api/trade/ask`, `POST /api/trade/pin`, `POST /api/trade/gone`

Plan T943 stage TD2 (the plan is `.claude/scbot/notes/T943/PLAN.md`, git-ignored; the code is
`scdash/tradedesk.py`, its wiring `Service._setup_trade`, `_td_turn`, `_td_hold_turn`, `_td_hint`, `_td_ship`,
`_api_trade_ask`, `_api_trade_pin` and `_api_trade_gone`; `dashboard/AGENTS.md`, "The trade desk", has the
rules), with "sell what you carry" since plan T964 stage SW3 (`.claude/scbot/notes/T964/PLAN.md`, sections 5.5
and 5.6). The views' half (Cargo's `desk` and `run`, Travel's `run_there`) is stage TD3's (and T964's SW4), from
`hints["trade"]` below.

**The switch** `trade.enabled`: false in the code (`config.DEFAULTS`) and in `config.example.json`; judged by
`config.trade_setting` (failing closed as `frames.enabled`) and read live; `POST /api/settings` takes it, "on"
or "off" (anything else 400; 409 in a replay, "a replay has no trade desk", and nothing written: R-S1, review
T951 F-f). Off: `service.trade` is `{"enabled": false}`, both routes answer 503, no child starts.

**`service.trade`** in every message, and `status.trade`, the same: `{"enabled": true, "state": "idle" |
"asking", "since": <ISO or null>, "last": {"when", "ok", "took_s", "requests", "sell_exit", "groups",
"ship_how", "children", "margins_exit", "system"} | null}`: since plan T998 (M-V7) `margins_exit` the last
margins child's exit and `system` the system it was sent (null for none); since T964 (H-V7) `sell_exit` the sell child's exit code (null when none ran
or it timed out), `groups` how many groups the press asked about, `ship_how` how the ship was known ("aboard",
"on the kiosk", "last aboard", "last flown" or "none"), `children` the children that ran, in order (`["routes",
"sell", "market"]`). Never the balance, and never a commodity's name, an amount or a price.

**A desk run** (`POST /api/trade/ask`, exactly `{}`): `<python> -B <repo>/tools/trade.py routes --ship <ship>
<start> [--budget <N>] --auto-load --stations-only --systems all --top 10 --json`, `<start>` tried in order while the reader
exits 2: `--from <the log's place>`, none (the Guide's store), `--no-start`; then `market --auto-load --stations-only --systems all
--top 12 --json --offline` (`--stations-only` on both since Dec 17: the user's standing rule, no outposts). `<ship>`: the reference table's name of the ship the user is aboard, else the last
ship sat in (the closing state's class); `Service._td_ship` gives it with where it came from, "aboard" or "last
flown", and is the one source of the ship for a press and for `hints["trade"]` (review T951 F-e). `<N>`: the newest balance a fresh reading of the game's stream gave this
run (the user's answer to the plan's Q3, Dec 17), left out when none was read.

**Since T964 (H-V2, H-V3, H-V9)** the ship is the first of four that gives a name (`Service._td_ship`, with its
`ship_how`): the ship the user is aboard ("aboard"); the ship selected on a commodity kiosk within 15 minutes
(`State.kiosk`'s `ship` and `ship_t` against the service's clock, `tradedesk.KIOSK_SHIP_S`, its class from
`State.vehicles`: "on the kiosk"); the ship this session's state last had the user aboard (`State.ship` not
aboard: "last aboard"); the closing state's last ship ("last flown"); steps 2 to 4 only by a name of the
reference table. A press also asks where the hold's load sells: `tradedesk.hold_groups` groups the hold's open
lots with a named commodity by resource (amount the sum of `left`; ordered by what was paid for what is left,
largest first), and `tradedesk.asked_holds` takes the first 3, each only with a name `safe_name` passes (and no
"=") and an amount `scu_arg` writes as text matching `^[0-9]{1,6}(\.[0-9]{1,2})?$` above 0. With one, a third
child runs after `routes` and before `market`: `<python> -B <repo>/tools/trade.py sell [--ship <ship>] <start>
--hold <name>=<scu> [...] --auto-load --stations-only --systems all --top 6 --json`, `<ship>` and `<start>`
exactly what `routes` ended up with (since plan T998 M-V9, after a `routes` that ended on exit 2 the ship-less
sell, below), 60 s limit a try. Its end never fails the run: exit 0 or 4 with a readable object
is the answer, else `sell` holds the reason ("the trade reader did not finish in 1 minute", exit 2 the reader's
own first line or "the trade reader failed (exit 2)", and R-S7's others). **With no ship** and a group the run
is `sell` without `--ship` (start `--from <the log's place>`, else `--no-start`) and `market`, no `routes`; such
a run fails when `sell` gives no answer. **Since plan T998 stage MG2 (M-V1 to M-V4)** a run needs no ship, and
its children are, by what the press knows: a ship: `routes`, `sell` when the hold has a group (without
`--ship` after `routes` ended on exit 2: M-V9), `margins`, `market`; no ship and a group: `sell` (no `--ship`;
it walks its starts, M-V9), `margins`, `market`; no ship and no group: `margins`, `market` (the 409 "no ship
known yet" is gone). **The ship-less sell (M-V9, ruling 5):** `tradedesk.commands` returns `sell_no_ship`, the
`(start_how, argv)` lists in the order tried, `"log"` (`--from <the log's place>`, by `safe_name`) then `None`
(`--no-start`), `[]` with no group, never `--ship`, a budget or `--system` (`sell` keeps its shape; with no
ship its one list is `sell_no_ship[0][1]`). `Desk._run` sends it with no ship and after a `routes` whose last
try (`--no-start`) ended on exit 2, the ship refused; in every other case with a ship the one `sell` with
`--ship` and `routes`' start, as before. It moves to the next start only after an exit 2 with no timeout and
no start error; each try's exit is among the log line's exits and its request lines counted, `sell` is named
once in the children, and the last try is the answer's `sell`. `for.ship` and `for.ship_how` stay what the
desk knew at the press; `for.start_how` and `for.place`, and the log line's start, are the last sell try's
start. The margins child, after `sell` and before `market`:
`<python> -B <repo>/tools/trade.py margins [--system <S>] --sort scu --auto-load --stations-only --top 3
[--no-cd] --json`, from `tradedesk.MARGIN_SORT`, `MARGIN_TOP` and `MARGIN_CD` (the user's answers of Dec 18:
"scu" and a CargoDeck cross-check, so no `--no-cd`), 90 s limit (`MARGINS_TIMEOUT`); `<S>` the system of the
log's newest place by the location table (`Service._td_system`, left or not), only by `safe_name`, else no
`--system` (anywhere mode); on the reader's exit 2 once more without it. Never the balance. **When a run fails
(M-V4):** each of `routes`, `sell` and `margins` ends as an answer (exit 0 or 4 with an object its trim reads)
or a reason; the run fails, and leaves the answer in hand and desk.json alone, only when none of the three
answered, with the first failed child's reason (in that order); `market` runs only in a run that is kept.
(Before MG2 a failed `routes` failed the run.) Every name only by
`tradedesk.safe_name`. No shell, no window, below normal priority, stdout at most 2 MB, 180 s and 30 s limits;
the child is ended at its limit by the one `proc.kill()` in `tradedesk.run_child`, which
`test_service.NothingEndsAProcess` pins by function and count (review T951 F-b). The run's one line in
`service.log` names the ship, the start step, the exits, the seconds and the request count, never the budget
(P9; `test_tradedesk_service.Ask.test_p9_the_budget_is_in_no_log`), and since T964 (H-V7) "; ship <how>, <n>
group(s), children routes+sell+market, sell exit <code>" ("none" where there is none), and since plan T998
(M-V7) ", margins exit <code>, system <S>" (a retry as "2>0" and "Pyro>-", `-` for none sent), never a
commodity's name, an amount or a price.

**`data/trade/desk.json`** (git-ignored), written whole after a good run and read once at the start.
**Schema 3 since plan T998 stage MG2 (M-V6):** schema 2 below plus `for.system` (the `--system` of the margins
child that ran last: null after the retry or with none known) and `"margins": {"exit", "obj"} | {"exit",
"reason"} | null`, and `routes` may be a failed child's `{"exit", "reason"}`; a file is read when at least one of
`routes.obj`, `sell.obj` and `margins.obj` is an answer; schema 1 and 2 files are still read (`margins` and
`for.system` null). `margins.obj` is the reader's `margins --json` (plan T998 M-T8) kept by name
(`tradedesk.trim_margins`, M-V5): `command`, `generated_utc`, `system`, `options.sort` and `.top`, 2
`warnings`, and exactly two `divisions` keyed `within` then `out` (else the child is "unreadable"), each with
`key`, `from` and `to` (4 names), `totals` (`trades`, `legs`), the six `left_out` counts, `cargodeck`
(`state`, 4 `asks`, 3 `above`, `above_more` the reader's count plus what the trim cut, or null) and at most 3
`rows`: `commodity`, `margin`, `margin_pct`, `buy` and `sell` (`terminal`, `place`, `body`, `system`, `price`,
`qty`, `demand`, `ts_utc`, `age_h`, `age_mark`, `src`, 4 `flags`, 3 `origins`, `stock` as a sell row's;
`others` dropped), `jumps`, `via` (3 gateway names, null kept null), 4 `flags`, `more_buyers`, `cd` (`rank`,
`agrees`, `fee_per_scu`) and `key` ("r" and 24 hex digits of the kind "margin", the commodity and the two
ends' `terminal` (the terminal's name in the reader's answer), else place, each with its system: `tradedesk.margin_key`, M-N1). A pin of a margin row
(`tradedesk.margin_pin`, M-N2) is the user block's `trade_pin` with `source` "margins", one leg whose `load`
is null, `net`, `minutes`, `per_hour`, `cost` and `check` null, and `per_scu` the margin; `mark_done` marks its
buy and sell steps as any pin's. Schema 2:
`{"schema": 2, "asked": <ISO with offset>, "took_s", "requests", "for": {"ship", "place", "start_how": "log" |
"store" | null, "budget": <int or null>, "budget_read": <ISO or null>, "ship_how": "aboard" | "on the kiosk" |
"last aboard" | "last flown" | null, "holds": [{"resource", "commodity", "scu"}]}, "routes": {"exit", "obj"} |
null, "sell": {"exit", "obj"} | {"exit", "obj": null, "reason"} | null, "market": {"exit", "obj" | null}}`
(schema 2 since T964, H-V5): `holds` what the press asked about, `sell` null when no group was asked, `routes`
null for a run with no ship (`ship` and `ship_how` null then). A schema 1 file is still read, as an answer with
`holds` empty, `sell` null and `ship_how` null. `sell.obj` is the reader's `sell --json` kept by name
(`tradedesk.trim_sell`, H-V4): at most 3 holds; a hold's `commodity`, `key`, `scu`, `illegal`, `passed`,
`left_out`, `cargodeck` (`state`, `reason`, `note`, `asked_utc`, `age_min`, `patch`, `total`, `best_confirmed`,
`best_single`, `passed`, `left_out`, and 6 `rows` plus the best confirmed and the best single row when either
falls past them) and 6 own `rows`; a row its keys of the plan's H-T5 with at most 4 `notes`, 4 `flags` and 3
`origins`, `stock` exactly `{"level": 1 to 7, "name", "src", "age_h"}` or null (null too from a reader older
than stage SW1b), and `key` ("r" and 24 hex digits of the kind "sell", the commodity and the terminal key, else
the place and system: `tradedesk.sell_key`, H-N1). `obj` keeps the reader's own key names, only those `tradedesk`'s specs name (strings
scrubbed and cut to 60, non-finite numbers null), at most 10 CargoDeck rows (and the best confirmed one past
them, so 11 possible: the lead's ruling after review T951 F-c), the 10 own rows with the highest `profit_per_hour` of both kinds (ruling G9; a stable sort, a row with
no finite figure last), 12 market rows; every route row has `key` ("r" and 24 hex digits, R-N1). A failed run keeps
the file and sets `failed`: "no price data could be read (is the PC online?)" (exit 3), "the trade reader did
not finish in 3 minutes", on exit 2 at every start the reader's own reason (the first line of its stdout with a
printable character, where tools/trade.py says it, scrubbed and cut to 120 characters: `tradedesk.reader_reason`,
such as 'no ship matches "<name>"' or "The cargo size of <name> is not known [game]: give it with --scu N.") and
"the trade reader does not know this ship" only when there is none, "the trade reader failed (exit N)", "the
trade reader could not be started" (an `OSError`; R-S7 words it "failed (exit N)", and the lead ruled after
review T951 F-d to keep this wording), "the trade reader's answer could not be read".

**`hints["trade"]`** (what TD3 reads; absent with no desk: a replay, the tests' fence): `{"enabled", "state",
"since", "answer": <desk.json's object or null>, "failed": {"when", "reason"} | null, "pin": <trade_pin or null>,
"budget": <the int a press now would send, or null>, "budget_read": <ISO or null>, "ship": <the name a press now
would send (`Service._td_ship`, by `tradedesk.safe_name`), or null>, "ship_how": "aboard" | "on the kiosk" |
"last aboard" | "last flown" | null, "hold": <the hold now or null>, "system": <the star system a press now
would send (`Service._td_system`, plan T998 M-V1), or null: anywhere mode>}` ("last flown" exactly when the ship is
the closing state's; review T951 F-e). `hold` (T964 H-V1) is `hold.build(state.trade, state.kiosk_lists,
state.lost, state.vehicles, <the ledger hint's lots>, <the user block's trade_gone>, now)` worked out in each
turn under a guard of its own (`Service._td_hold_turn`: a fault makes it null for the turn and costs nothing
else), the shape "The hold" in `scdash/hold.py` gives (`lots`, `more`, `gone`, `lost`, `notes`, `whole`); a
change of it moves the hint's count as any other key does.

**The user block's `trade_gone`** (T964 H-V6, `POST /api/trade/gone`): lot ids (`h` and 24 hex digits), each
once, at most 30, the oldest dropped (`service.trade_gone_of`, which also reads it back from `state.json`); absent
when empty. `true` on an open lot appends the ids of every open lot of its resource; `false` on an id in the list
takes out it and every other id of the same resource among the hold's `gone` lots. The hold ends those lots
"gone" (they take no sale and no loss) and shows them in its `gone` list; out of the list, they come back,
worked out again from the log.

**The user block's `trade_pin`** (`tradedesk.pin_record`, read back by `clean_pin`): `{"key", "at", "source":
"cd" | "own" | "sell", "asked", "legs": [{"commodity", "load", "buy": {"place", "system", "terminal", "price", "ts",
"src"}, "sell": {...}}], "net", "minutes", "per_hour", "cost", "check": {"verdict", "detail", "notes"} | null,
"done": {"buy", "sell"}}` (a circuit: `buy2`, `sell2` too). `done` holds the logged trade's ISO time, written by
`tradedesk.mark_done` in the loop's turn: the first counted `commodity_buy` of the leg's commodity after `at`, then
its first counted `commodity_sell` after that buy; a trade row with no commodity name marks nothing. **A sell
row pinned** (T964 H-N2, `tradedesk.sell_pin`): `source` "sell", one leg: `commodity` the group's, `load` the
group's amount at the pin, `buy` `{"place": <the group's newest lot's place>, "system": null, "terminal": null,
"price": <paid for what is left / the amount>, "ts": <that lot's buy time>, "src": "log"}`, `sell` the row's end;
`net` what the row takes (the amount, or a smaller known demand) at its price less what was paid for it, `cost`
what was paid for what is left, both by the log's price before the kiosk's fees; `per_hour` null; `done.buy`
that lot's buy time from the start, so the run opens on its sell step and `mark_done` marks the sell step at
the first counted sale of the commodity after it. A group no longer in the hold gives no pin (409).

### The settings (`config.json`, the `terminal` block)

Read once, when the service starts, but for `enabled` (live since stage S4, above); a change of
another key needs a restart, and the service's look at `config.json` logs that `terminal`
changed. A key that is wrong takes its own default with a note
in the log and the block's other keys are kept. They are trusted as the user's own (the user's
decision, 2026-11-28): `terminal.command()`'s refusal of some arguments is a best-effort guard
against a mistake, not a boundary.

| Key | Default | Bounds | Meaning |
| --- | --- | --- | --- |
| `enabled` | `false` | true or false | The switch, live (stage S4): off, no terminal region, the endpoints refusing and no Claude; any value but `true` is off. Written by the settings pop-up. |
| `program` | `null` | a text or null | `null`: `claude.exe` in the PATH's full-path folders, looked for at each start (never the working folder). Otherwise the full path of a `.exe`. |
| `arguments` | `[]` | at most 16 texts of at most 200 characters | Put before the dashboard's own. |
| `brief` | `"prompts/SCBOT-DASHBOARD.md"` (since stage S4; was `"SCBOT.md"`) | a non-empty text or null | Relative to the repo root, inside it. `null`: no brief. |
| `brief_note` | `terminal.DEFAULT_NOTE` ("This session was started by the dashboard's terminal panel, not typed by the user. Its brief is prompts/SCBOT-DASHBOARD.md, below, and it applies to every message in this conversation.", since stage S4) | at most 600 characters | Put in front of the brief, with an empty line. |
| `autostart` | `true` | true or false | Start Claude when a reader attaches (below). |
| `linger_seconds` | `60` | 10 to 3600 (a whole number) | End Claude this long after its last reader is gone. |
| `priority` | `"below_normal"` | or `"normal"` | Claude's priority class. |
| `scrollback` | `5000` | 500 to 20000 | Lines the page keeps (passed on in the status). |
| `replay_kb` | `256` | 16 to 2048 | The tail of the output the service keeps, beside the first 16 KB. |
| `caution` | `true` | true or false | The page's "Keyboard is here, not in the game" line (passed on in the status). |
| `non_ascii_keys` | `"utf8"` | or `"key_records"` | How a typed character outside ASCII is written (below). |

### The endpoints

| Endpoint | Guard | Body | Answers |
| --- | --- | --- | --- |
| `POST /api/terminal/enter` (stage 4b-C) | change | `{"ticket": "<text>"}` | 200 `{"ok": true}` with the key as a cookie; 403 `{"error": "ticket not valid"}`; 503 `{"error": "the window's key could not be kept"}` (below). |
| `GET /api/terminal/out` | private (the token header, `Sec-Fetch-Site: same-origin` present) and the window's key | - | The stream below. 503 once the service is stopping, or with 4 connections held. |
| `POST /api/terminal/in` | change and the window's key | `{"seq": n, "d": "<text>"}` | 200 `{"ok": true, "seq": n}`. 400: `seq` not a whole number of 0 or more (`true` is not one); `d` not a text of 1 to 8,192 characters (code points), or holding a lone surrogate; a field missing or unknown (`b` included). 409 `{"error": "out of order", "expected": m}`. 503 `{"error": "not running"}` (no program runs: also while one is being started, before its `Session` runs), `{"error": "input is backed up"}` (the `Session`'s queue holds 1 MB), `{"error": "shutting down"}`. |
| `POST /api/terminal/size` | change and the window's key | `{"cols": 20..400, "rows": 5..200}` (whole numbers) | 200 `{"ok": true}`: kept for the next start, applied now when a program runs. 400 out of range. |
| `POST /api/terminal/start` | change and the window's key | `{"resume": true or false}` | 200 `{"ok": true}`; 409 `{"error": "already running"}` while `starting` or `running`. What happened next is in the stream's status. |
| `POST /api/terminal/stop` | change and the window's key | `{}` | 200 `{"ok": true}`, answered once the program and everything it started are gone (at most 5 s). With nothing running (`idle`, `exited`, `failed`, `missing`) at once, and nothing changes: the state, its `why` and `interrupted` stay. |

**While the switch is off** (stage S4): `in`, `size`, `start`, `stop` and the stream answer 503
`{"error": "the terminal is off"}`, each after its guard (without the window's key, the 403 comes
first), and `enter` answers as above.

Every body is checked exactly (`body_fields`): an unknown or missing field is a 400. No field,
header or query of any request is ever read as a program, a path, an argument, a folder or an
environment variable. The four `POST` routes do not take the main loop's lock (a long log read
holds it for seconds): each answers 503 `shutting down` from the moment a stop is asked for, on
its own check.

**`seq`.** The service keeps the last number it took (`in_seq`), 0 at each start of the program,
**so the first key of a run is 1**. `seq` one above it is written; the same number again is
answered 200 and not written (a retry after a lost answer); anything else is the 409. A key that
the `Session` refuses ("input is backed up") does not move `in_seq`.

**Keys outside ASCII.** `"utf8"`: `d`'s UTF-8. `"key_records"`: ASCII unchanged, and each UTF-16
unit of `d` at or above 0x80 as `ESC[0;0;<unit>;1;0;1_` (an emoji is two). Both deliver "é ☃ 😀"
to the stand-in as those three characters [seen 2026-11-29, test 18]; whether Claude Code reads
them in either form is stage D's check by a person.

### The window's key (stage 4b-C)

Only the dashboard's own window may reach the terminal (the user's decision): the page's
token keeps other web pages out, but anything that can load the page gets the token. So every
terminal route but `enter` also needs a cookie that only the window's own browser profile holds.

**What a page must do to enter.** The window is started at `http://127.0.0.1:<port>/#t=<ticket>`
(`open` when the instance's terminal is on, or the service when it opens the window with the game;
a plain tab never has a ticket). The fragment is never sent to the server. The page (stage D builds
its part) reads it and posts `{"ticket": "<ticket>"}` to `POST /api/terminal/enter` as every change
is posted (the token header, the origin, a JSON body). A good ticket gives 200 `{"ok": true}`
and one header:

```
Set-Cookie: scdash_term_<port>=<key>; Path=/api/terminal; HttpOnly; SameSite=Strict
```

No `Max-Age`, `Expires`, `Domain` or `Secure` (the page is plain http on 127.0.0.1): a cookie for
the browser's session, which script cannot read (`document.cookie` never shows it) and which the
browser sends only to `/api/terminal/...` of this host. From then on the page's terminal requests
carry it by themselves (`fetch` sends it to the same origin). A reload keeps it; a closed and
reopened window starts with a new ticket.

**A ticket** is 32 random bytes as text (43 characters, `secrets.token_urlsafe(32)`), good once and
for 120 seconds from when it was made, and never when dated in the future. `open` writes its SHA-256
and the time to `ticket.json` in the instance's private folder just before the launch, and only
for a launch ("already open", "busy", a refused placement or a cancelled wait make none; a launch
that fails has its file removed); the service keeps the hash and the time of one it makes for a
window it opens itself in memory, the newest only, and forgets it at once when that window's launch
fails or is refused (it is on no command line started). The ticket itself goes only into the browser's
command line: not into what the opener returns, a log line, `status`, a message box, or any file.
(The window's own browser history may keep the address; by then the ticket is used up or too old.)

**The key** is 32 random bytes as text, made at each good `enter`. Its SHA-256 and the time go into
`window.json` in the private folder and to the server's guard; the key itself only into that one
`Set-Cookie`. The key exists in three places only: that header, the browser's cookie store, and the
`Cookie` header of terminal requests. A new key replaces the old one at once: the old cookie gets
403 from then on, and a reader of the stream let in with it is ended within the moment (its stream
closes with no last event; the page reconnects and meets the 403). The stream also looks at the key
again when a reader attaches, so a request let in with the old key a moment before cannot become a
reader. When the service starts it reads `window.json` (4 KB at most, never through a link), so a
window that is still open keeps its terminal across a restart of the service; none, or one that
cannot be read or used (not JSON, not such a record, over 4 KB, a link, a time that is not a
finite number or is too large for one), is no key, and every terminal request is refused until a
window enters.

**A key replaced never comes back.** When `window.json` cannot be written at an `enter`, the old
file is removed instead: the new key works until the service stops, and after a restart no window
has a key until one enters again (the window's terminal requests get the 403 below until it is
opened again with a new ticket). When the old file cannot be removed either, the `enter` is refused with
the 503 below: the window gets no key, and the key it would have replaced stays, both now and
after a restart. Saying so in the window's terminal region is stage 4b-D's job: 4b-C draws no
region. Each case is logged once. The ticket is used up either way.

**What each refusal means.**

| Answer | When |
| --- | --- |
| 403 `{"error": "not the dashboard window"}` | A terminal route without the key: no cookie `scdash_term_<port>`, one whose value is not the key, the name twice (in one `Cookie` header or over several; a pair with no `=` counts), no key yet (no window has entered since `window.json` was last usable), or a fault while checking. The key anywhere else (another header, the address, the body) is not looked at. A plain browser tab always gets this: it means "open the dashboard's window". |
| 403 `{"error": "ticket not valid"}` | `enter` with a ticket that is wrong, used, older than 120 s, dated ahead, not text, or one whose `ticket.json` is missing, a link, over 4 KB, not such a record (a time too large for a number included), or cannot be removed (a ticket that cannot be used up is not good). After five in a row, both tickets waiting are dropped (the service's own and `ticket.json`); a good one counts again from 0. |
| 503 `{"error": "the window's key could not be kept"}` | `enter` with a good ticket, but `window.json` could be neither written nor removed (above): no key is given and the old one stays. The ticket is used up, so the window must be opened again; it does not count toward the five in a row. |
| 403 `{"error": "token missing, doubled or wrong"}`, `"wrong origin"`, ... | The page's own guard, in front of the key, as for every change and private read. |
| 400 | `enter`'s body is not exactly `{"ticket": ...}`. |
| 404 | The terminal is off, or a replay: no `enter` and no terminal route. |

Of two posts of one ticket at once, exactly one gets the key: one lock is held from the read of a
ticket to its use (`windowkey.WindowKey`).

**What it does not stop** [verify: reasoned, not tried]:

- A cookie belongs to a host, not to a port. Another page served from 127.0.0.1 in the same
  browser could set a cookie of this name. That can only lock the terminal out in that browser (a
  wrong or doubled cookie is refused); it cannot get in. The window's own profile loads nothing but
  the dashboard.
- A program running as the user can read the window's browser profile (the cookie) and the
  private folder. No option stops that.
- Whoever holds the page's token can post tickets that are wrong: five in a row drop the tickets
  waiting, so a window opened in that moment starts locked and is opened again. It cannot get a key.

### The stream (`GET /api/terminal/out`)

The event-stream format of the state stream: `retry: 3000` and `event: keepalive` first, then
these events; a keepalive after `keepalive_seconds` with nothing written.

| Event | Data | When |
| --- | --- | --- |
| `status` | The status object below, one line of JSON. | First on every connection; then at every change, after the bytes fed before it. |
| `reset` | `{"cut": true or false}` | After the first `status` of a connection; at a new start of the program (a new run: the offsets begin at 0 again); and when this reader fell behind what is kept (the tail starts past the head and past the reader's place: output it has not had was dropped). The kept output follows, then `live`. |
| `out` | Base64 of at most 48 KB of output bytes; `id:` the byte offset after them. | In order, every byte once per connection (between two `reset`s). |
| `live` | `{}` | After the kept output that follows a `reset`. |
| `taken` | `{}` | A reader's last event, when a newer reader took the stream. |

- **What is kept** (`ByteStream`): the first 16 KB of the run (the head) and its last `replay_kb`
  in whole pieces of at most 48 KB (the tail; the oldest piece goes once the rest still holds
  `replay_kb`). When nothing was dropped between them, `cut` is false and what is sent is the
  whole run; otherwise the head, then the tail, and `cut` true. So the service holds at most
  16 KB + `replay_kb` + 48 KB of output. A piece under 4 KB takes the next bytes fed, so every
  piece but the newest holds at least 4 KB and the bound holds in memory too, whatever size the
  output comes in: 300,000 one-byte pieces at 256 KB, and 60,000 of 37 bytes at 2048 KB, stay
  within 1.25 times the bytes kept plus 64 KB (`StreamAlone`; the review found 25.8 MB for
  262,144 one-byte pieces before the join [seen 2026-11-29, T065]). The 5 MB bound holds at
  every `replay_kb`.
- **One reader.** A new connection takes the stream at once; the one it displaces sends `taken`
  on its next turn and ends. The cap on connections is 4 (so a reloading page is never refused
  while its old connection is noticed). A displaced reader is not counted as attached. The
  stream tells the deciding object of a reader's attaching and of the last one's going from the
  readers' own threads, outside its lock, so a reloaded page's attach can be told before the old
  page's going: a going told while the stream holds a reader is dropped, the linger never
  ends a run while the stream holds one (its attach not told yet), and an attach told when
  the stream holds none (that reader and any newer one gone) counts no reader and starts
  nothing. An exception in either
  callback is passed over, and logged by its type once per callback.
- **A slow page.** Each reader writes in its own request thread, outside the stream's lock; the
  feed never waits for it. A write that does not go through within 5 s (the request timeout)
  ends that reader only. One that falls behind the tail's start while the tail still starts
  inside the head is sent what it lacks from the head, with no `reset` (every byte once); one
  that falls behind what is kept gets a `reset` with `cut` true, the kept output and `live`
  again.

### The status object

```json
{"state": "running", "since_ms": 1795959051932, "exit_code": null, "why": "", "resumable": true,
 "interrupted": false, "cols": 80, "rows": 24, "in_seq": 12, "program": "claude.exe",
 "scrollback": 5000, "caution": true}
```

| Field | Values |
| --- | --- |
| `state` | `idle` (nothing runs), `starting`, `running`, `exited` (ended by itself; `exit_code` says how), `failed` (could not be started, or ended within 3 s of its start with a code other than 0; `why` says why), `missing` (no program found). |
| `since_ms` | When the state was entered (Unix ms). |
| `why` | Plain words, at most 200 characters, control and bidi characters taken out; a file by its name, never a path. The fixed ones: `Stopped.`, `Ended after the dashboard window was closed.`, `The last conversation could not be continued, so this is a new one.` (kept through `starting` and `running` of the new one), `Claude ended at once (code N).`, `The program could not be started (<the error's type>).` (a fault nobody foresaw, logged by its type); otherwise stage A's reasons (`claude.exe was not found on the PATH`, `the brief X was not found`, `the argument --settings is not passed from the settings`, ...). |
| `resumable` | A conversation id is kept (from a run that started) that `start {"resume": true}` would continue. |
| `interrupted` | Only with `idle`: the service found at its start that its last run was cut off by its own end (`terminal.json` said `running`). |
| `cols`, `rows` | The last size posted (80 by 24 until one is). |
| `in_seq` | The last `seq` taken. |
| `program` | The program's file name (`claude.exe` until one is found), cleaned and bounded as `why` is. |
| `scrollback`, `caution` | The settings, for the page. |

**`running` at once.** The state is `running` at the run's first output, or two seconds after its
start without any. This PC's console host writes `ESC[?9001h ESC[?1004h` before the program's own
first byte [seen 2026-11-29], so in practice `running` comes within milliseconds even for a
program that prints nothing.

### When the program starts and ends

| When | What happens |
| --- | --- |
| A reader attaches, `autostart` true, state `idle`, not `interrupted`, and no program was started since the service's start or since the last one was ended for lack of a reader | A new conversation is started. Once per visit: after a stop, an exit or a failure a reload starts nothing. It is decided and the program started in the attach callback, before the reader's first turn, on purpose: the page's first status already says `starting` (it never shows `idle` for a moment) and the replay after it is the new run's, empty. The cost is the start's own time before that first status. |
| The service starts and `terminal.json` says `running` true | `idle`, `interrupted`. If no reader has attached 120 s after the start, `interrupted` is dropped and `terminal.json` says `running` false (the id is kept); the next reader then gets an autostart. A reader that attached within the 120 s keeps it until the user chooses. |
| A reader attaches while `interrupted` | Nothing: the page asks the user (stage D), then posts `start`. |
| `start` | The program found (`missing` if none), the brief written to `brief.md`, the command made (`failed` with its reason), the `Session` started in the repo root with the filtered environment, the last size and the priority: `starting`. `terminal.json` gets the id and `running` true once the program runs. With `resume` and an id kept: `--resume <id>`; with none kept: a new conversation. |
| The program ends within 3 s with a code other than 0, the start was a resume, nobody stopped it | A new conversation, once, with the `why` above. |
| The same, otherwise | `failed`, `Claude ended at once (code N).`; its output stays in the stream. |
| The program ends otherwise, by itself | `exited` with the code; `running` false. |
| `stop` | `idle`, `Stopped.`; `terminal.json` says `running` false, then the tree is ended (the file first: a service killed during the stop's wait must not find `running` true at its next start). With nothing running, nothing changes. |
| No reader for `linger_seconds` while `starting` or `running` (counted from the last reader's going, or the start when it came later) | `idle`, `Ended after the dashboard window was closed.`; `running` false, then the tree ended; the next reader gets an autostart. A reader back in time keeps the run. |
| A start meets an exception nobody foresaw (not one of the reasons above) | `failed`, `The program could not be started (<type>).`, logged by its type; a `Session` it made is stopped. Never left in `starting`. |
| The service stops | The tree ended first, before the server stops (at most 5 s); `terminal.json` keeps `running` true on purpose. Killed: the job ends the tree (stage A); the same. |
| The switch turned off (stage S4) | Refused from that moment: `start`, `stop`, keys, size and the autostart. `idle`, `The terminal was switched off.`, whatever the state; `running` false, then the tree ended on a thread of its own (the service's stop waits for it); the stream's readers ended. |
| The switch turned on (stage S4) | `interrupted` dropped (`running` false), the autostart due: the next reader starts a new conversation. |

`busy()`: a key within 30 minutes, or output within 60 seconds; no while the switch is off (stage
S4), so a switched-off terminal never holds the window open. Since stage 4b-C it holds the
close of the window the service opened with the game: a close that is due while `busy()` says yes
is not made, and is looked at again a minute later, with one note in the log when the hold begins
("the game has exited, but the terminal is in use: the window stays open") and `window.held` true
in `status`; the first look that finds the terminal free closes the window as usual. The game
coming back drops the close. A `busy()` that raises counts as yes (logged once). The close the RSI
Launcher's exit makes is not held (T447, DECISIONS TL-12): it is made with `busy()` saying yes too,
and its line ends ", with the terminal in use"; `window.held` stays false for it, found or own (since
T452 that close goes to the dashboard's window found by its profile folder, else the one the service
opened: DECISIONS TL-13).

### The private folder

`service.private_folder(data_dir)`, the one function the service and `open` use:
`Service(private_dir=...)` when given; else `<SCDASH_PRIVATE>\instances\<hex>`; else
`%LOCALAPPDATA%\scdash\instances\<hex>`, where `<hex>` is the 24 hex digits of
`service.lock_name(data folder)`; off Windows or with no `LOCALAPPDATA`, `~/.scdash` in place of
`%LOCALAPPDATA%\scdash`. There is no command-line option; `tests/scdash_testlib.py` sets
`SCDASH_PRIVATE` to a temporary folder for every test run. Made on first write; each part from
the base down is looked at with lstat, and a junction or a link there refuses the write. Files:
`brief.md` (the note, an empty line and the brief, written at each start) and `terminal.json`
(`{"session": "<uuid>", "running": true or false}`, read at the start with a 4 KB bound, written
through a temporary file and a rename); since stage 4b-C `ticket.json` (`{"sha256": "<hex>",
"made": <unix time>}`, written by `open`, read once and removed by `enter`) and `window.json`
(`{"key_sha256": "<hex>", "issued": <unix time>}`, written at each `enter`, read at the start),
both with the same bound and the same writing, and never a ticket or a key, only their hashes. A
`window.json` or `ticket.json` in `dashboard/data/` is never read: every account can write there.
Nothing typed into the terminal and nothing it shows is written to any file, at any log level.

### `status`

`/api/status` (and `status --json`) has a `terminal` block: `{"enabled": false}` in a replay (the
terminal does not exist); in a live instance (stage S4) `{"enabled" (the switch in force), "from"
("config.json", "default", or "refused" with "refused" beside it: fixed words that name no value from
the file), "window_key" (true), "state", "seconds" (in the state, whole), "reader" (a reader
attached), "program" (file name), "since_key_s", "since_output_s" (whole seconds, null before the
first), "processes", "cpu_seconds", "peak_memory"}` (the newest run's job, its last figures once it
has ended), the switch on or off. No conversation id, no path. The text form has one line, made by
one formatter (`scdash.py`'s `_terminal_words`):

```
  Terminal  on (config.json); Claude running for 12 min 00 s, the window attached
  Terminal  off (default)
  Terminal  off (config.json); Claude is being ended (3 processes)
  Terminal  off (config.json holds a value the switch cannot use)
  Terminal  none in a replay
```

### Where this leaves CONTRACT.md

- `reset` is also sent at a new start of the program on an open connection (CONTRACT names only
  the connection's start and a reader that fell behind).
- `in_seq` starts at 0 with each start, so the first key is `seq` 1 (CONTRACT says the number
  starts at 0 without saying whether that is the first key or the last one taken).
- `terminal.json` is written once the program runs, not before the `Session` starts, so an id is
  kept only for a conversation that started.
- The 503 `not running` also covers the moment between `start` and the `Session` running.
- Stage 4b-C: a stream reader dropped because a new key was issued ends with no last event (CONTRACT
  names `taken` only for a reader displaced by a newer one); the page meets the 403 when it comes
  back. The stream also looks at the key again when a reader attaches.
- Stage 4b-C: a ticket whose `ticket.json` cannot be removed is refused (it could not be used up).
  A `window.json` that cannot be written at an `enter` is removed, and the key then lasts until the
  service stops; one that can be neither written nor removed refuses the `enter` with a 503 `{"error":
  "the window's key could not be kept"}`, an answer CONTRACT does not have (it names 200 and 403
  only). Each logged once. (The lead's decision after review T083: fail closed.)

### The page's side (stage 4b-D)

*Added 2026-11-30 with stage 4b-D (`web/app.js`'s terminal block; `tests/test_page_terminal.py`).*
What the page does with the above, and what each answer looks like in the terminal region:

| The page meets | It shows | Choices (each a button and a key) |
| --- | --- | --- |
| the files loading | Loading the terminal… | - |
| a file that did not load | The terminal's files could not be loaded. | Enter: try again |
| `data-mode` replay | No terminal in a replay. (no file, no request) | - |
| `out` 403 | The Claude terminal runs only in the dashboard's own window. Open it with the SC Dashboard shortcut. If this is that window, close it and open it again. Asked again every 30 s. | - |
| `out` 403 after `enter` gave 503 | This window's key to the Claude terminal could not be kept. Close the window and open it again with the SC Dashboard shortcut. Asked again every 30 s. | - |
| `taken` | The Claude terminal is open in another dashboard window. No request until a choice. | Enter: use it here |
| `idle` | Claude is not running. | Enter: start Claude (`start {"resume": false}`) |
| `idle` with `interrupted` | The dashboard service restarted, so the Claude session ended. | Enter: continue it (`resume` true). N: start a new one |
| `starting` | Starting Claude… | - |
| `running` | the terminal; the bar's mark a green check, and End (`stop`, mouse only) | - |
| `exited` | Claude ended (code N). | Enter: start again. R: continue the last conversation (only when `resumable`) |
| `failed` | Claude could not be started. Then `why`, as text. | Enter: try again |
| `missing` | Claude Code was not found on this PC. Then `why`, and the winget line. | Enter: look again |
| the state stream gone | the page's banner; the region dims with the rest; the terminal's stream comes back by itself | - |

- **The order:** the ticket (`#t=`) off the address, `enter`; the files; the terminal; `size`; the
  stream. The size posted is the running layout's (the fit is measured without the strip of words),
  and later fits post a size only while the state is `running`.
- **`in`:** `seq` = the last number + 1. The number is the status's `in_seq` when a new run is seen (a
  `running` status with another `since_ms`), and within a run only a higher `in_seq` (taken while no
  key request is in flight) replaces it, or a 200's own `seq`: a status comes behind the program's
  output, so it can be older than the last answer (review T103, F1). One request at a time, at most
  8,192 UTF-16 units, a 409's `expected` taken and the piece sent again; five failures in a row drop
  what waits (the toast says so). An answer that comes after a new run began sets nothing, and its
  piece is not sent into the new run. Keys typed while nothing runs or starts are dropped, and so is
  what waits when the program is gone; while `starting` they wait for `running`.
- **`reset`** is written into the terminal as `ESC c` in the output's own order (it calls
  `term.reset()` when it is read), so bytes that came before it are drawn before it.
- **After `taken`,** Enter posts the size again, then opens the stream.
- **A replay types nothing:** from a `reset` until `term.write` has drawn up to the next `live`,
  nothing the terminal emits is sent. After a `reset` with `cut` true, one 0x0C goes once the replay
  is drawn and a program runs.
- **Not drawn by the page:** `since_ms` (read only to tell one run from the next), `program`, `cols`
  and `rows` (the page has its own), and a `why` outside `failed` and `missing`.
