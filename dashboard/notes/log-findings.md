# What the game's logs showed, and making test samples

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 8354-8540. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- Measured (stage 1)
- What the logs showed that the plan did not say
- Each number is a place of the star map; a quantum target given as a number (5.0)
- Line shapes not yet seen in the user's logs
- Making test samples

## Measured (stage 1, game not running, 2026-11-27)

- All 409 files in `logbackups` plus `Game.log` parsed with no exception; the 404 files under
  10 MB (669 MB) took 3.4 s together.
- The largest log (377 MB, an error flood from March 2026): 1.04 s (about 360 MB/s), peak private
  memory 21.5 MB against 16.5 MB before reading. The same peak for every large file from 10 MB to
  377 MB: memory does not grow with the log.
- Importing the package costs about 4.8 MB; loading `locations.json` (3,415 codes then) about
  2.4 MB more. Bare Python was 8.6 MB.
- Random-piece reading equals one pass on all 69 logs of 2026-11 (pieces from 1 to 200,000
  bytes).
- The name scrubber, by the stage 3 fix rounds' builders (2026-11-28, game running, PC loaded by
  other agents): after a forgetting pass, scrubbing a 2,048-character text of hyphen parts costs
  at most about 4 ms with crafted names of 49 part counts, and 0.12 s at 65,536 characters
  (1.6 s for 2,000 characters before the fixes); `timeline` of a log of 20,000 names takes as
  long as the service's read of it (about 1.2 s, 3.8 s before in the same conditions).

## What the logs showed that the plan did not say

Counts are from the 69 logs of 2026-11 (2026-11-05 to Game.log of 2026-11-27), marked [seen];
my own readings are marked as such. Those logs, and every log from before the evening of 2026-11-27,
were lost with the Windows reinstall of that day [seen]: the counts drawn from them stand as a record
and cannot be checked again, and a new line shape can only be learned from a session played since,
from the game's own files, or second-hand from other tools' parsers.

- **Notice counts read off the log are physical lines.** Each notice is logged up to three times, so
  "272 Contract Accepted" is 39 notices; Contract Complete 13, New Objective 85, Objective Complete
  33, refinery notices 8 single and 1 plural.
- **`Spawned!` also marks the main menu**, at every launch and after every return to the menu. The
  game world is the `Spawned!` after `<Join PU>` (or `ConnectCmd`, for Arena Commander); one while
  already in the world is a respawn, and all 44 of those followed a downing or a death.
- **`SetVehicleSpawningInformations` is split over two lines** too (78 of 80): the second line
  is the hangar size, the first ends with the owner's handle. The continuation rule covers it.
- **A continuation piece is not always the very next line:** once in 2,086 notices a
  `<Vehicle Destroyed>` line sat between the two pieces, and 12 of 191 pieces are 1 ms later.
- **Plotting a route logs route lines too.** "Player Requested Fuel to Quantum Target" (plotting
  only) is followed by `<Calculate Route>` lines, so a route line is never a jump: only "Player
  Selected Quantum Target" is, and route lines fill in the jump they name.
- **A carrier logs its passenger ship's selection.** At 8:11:25 PM on 2026-11-20 the M80 and
  the Liberator carrying it logged the same target in the same millisecond, with route lines for
  both. The state folds them into one jump that belongs to the ship whose channel the user
  joined: the class that fits its name best (`RefData.ship_fit`, the class's own name in
  `ships.json` first, the words after it).
- **The ship boarded after a retrieval is not always the one retrieved** (T145, 2026-12-01). A
  retrieval line has the vehicle's id and no class, and a ship channel notice has the name and no
  id, so `State._on_channel_joined` gave the channel's name to the last retrieval. In 4 logs of
  2026-11-29 to 12-01 [seen] the user retrieved the Liberator, then boarded the Pisces (already out
  and known by its id) to fly it in: the Liberator took the Pisces's name, so its seat exits, its
  self-destruct ("Your Anvil C8R Pisces Rescue was self-destructed", 2026-11-29 6:46 AM), the
  summary's ships and `ship_left` named the Pisces. Now a ship already known by the channel's name
  (not stowed or destroyed; the newest of them) is the one boarded; one whose class no line has
  given yet counts only within 10 minutes of its retrieval, as long as the retrieval guess holds
  (its name may be that guess: review T159, N1). A name a later line's class
  shows to be another ship's is dropped from the vehicle (`_vehicle`, `_ship_word`) and from the
  ship record tied to it (`_ship_seen`), by `_other_ships_name`: only on evidence, because
  `words.fit` rejects the right names of many player ships (review T155: about 80 of about 240 in
  `ships.json`, the Super Hornet Mk II, 890 Jump, Nomad, Constellation Mk IV...; T442: the game's
  own name of 920 of 1,099 classes, the Drake Golem Teach's Special among them). A name fits its
  class as the class's own name in `ships.json`, else by its words: one rule,
  `RefData.ship_fit`, which every place the state asks goes through (`_name_fits`, `_fit`), as do
  `rules.same_ship` and `views._seat_ship_name` (plan T442, `DECISIONS.md` VW-32); it is another
  ship's when it fits the class of another vehicle seen in the session or is a fleet ship's name of
  another class. A ship record no channel named is named by the reference's name for its class
  (`State._class_word`: the fleet's, else the game table's, else the class's words), and so are
  the feed's lines and `ship_left.name` for it ("Anvil C8R Pisces Rescue", once "Anvil C8R
  Pisces"; VW-34); a vehicle never carries such a name. The channel-left notice is the record's
  when the names are equal or the same by `names.norm` and not empty (VW-35), so a record named
  from the table ("RSI Aurora Mk I  LX", two spaces) still matches the channel's spelling. Over the 34 logs on this PC (2026-11-27 to 12-01) the id given at a join now
  matches the next seat exit whose class fits it 40 times of 40 (before: 21 right, 4 wrong, 23 with
  no id; 8 now), by review T155's rule. Not seen: a ship lost with no line in the log and claimed
  under a new id; it is boarded by its old id until a line with its class comes from the new one,
  a ship the user retrieved, and the record and its name then move to it. Not handled (review
  T159, N2): a second ship of one model, not retrieved this session and boarded more than 10
  minutes after the first, is tied to the first, so its lines read by its class's name and its
  "Left the ..." line is lost (`main` named it). Tests:
  `test_state.CarriedShipTest` (`samples/carried_ship.log`), `test_state_rules.ShipTest`,
  `test_timeline.CarriedShipTimelineTest`, and for the one name rule `test_fleet.VariantTest` and
  `test_fleet.ShipFitTest`.
- **Downed is not dead.** Of 36 "Incapacitated" notices, 26 were followed by a respawn, 8 by
  normal activity with no respawn, 1 by a quit and 1 by a disconnect. The emergency-services
  notice preceded a respawn 23 times of 23. One item-recovery burst was not the user's (no
  respawn, a jump 2 minutes later). The state closes an incident as a death on respawn, as a
  recovery on activity.
- **"Medical Bed: ... restored" repeats every 120 s** once a bed has been used (34 gaps). After
  a downing it came 7 times; 6 of those had no respawn after it, and once a respawn came 9 s
  later anyway. My reading: the bed ends the downing, but the incident stays open, so a respawn
  soon after is still a death.
- **The place is the landing id.** `Update Inventory Location ... Landing [a] -> [b]`: `b` is the
  place the user is landed at, 0 in flight; walking between New Babbage's city and a
  sub-location changes only the `Location` part. `RequestLocationInventory` names the place and
  also fires when the storage screen opens. Before a respawn, the respawn place is logged a few
  ms before `Spawned!`. Of 44 respawns, 4 logged no place within a minute (my guess: a respawn in
  a ship's medical bed in space) and 2 came less than a minute before the log ended.
- **The storage "Item Count" follows the screen's filter**: 156, 34, 42, 156 within 70 s with
  nothing moved. It is not the stock.
- **`<SystemQuit>` reasons:** "Quit via console command" and "User closed the application" (12
  logs). 68 of 69 logs have one; the other is a 243-line launch that died at once.
- **A disconnect cause seen once:** 41058 "Player Query failed".
- **Quantum codes** come in more families than two: `NewBabbage_LOC`, `NavPoint_Dynamic_<n>`
  and `MISSION_QT_Quantum_Beacon_LongRange_<n>` (made per mission, never "unmapped"),
  `ObjectContainer_RestStop`, and `rs_ext_...` (gateways and stations). 4 of 83 arrival lines
  named a ship other than the one that chose the target.
- **`UnattendedVehicleMarker_<id>` is a parked ship's marker** (T215): the game offers it as a
  quantum target for a ship left parked. Of the 41 logs on this PC on 2026-12-03, 25 hold a marker
  (23 markers): as a quantum target in 5 of them (3 markers), and in the other 20 only in
  `CEntity::OnOwnerRemoved` lines, which scdash does not read (review T224). Its id is one above the
  ship's entity id: of 38 log-and-marker pairs, 37 name a ship of the user's fleet at exactly that
  id in the same log, one names no vehicle there, and none names one at another id within three
  **[seen]**. Shown as "your parked <ship>" or "your parked ship", with a capital where it stands
  alone (`views.alone`), never the id (`names.marker_vehicle`, `State.place_word`).
- **Since 5.0 a destination can be a bare entity id** (`route to destination 990520733884`, Dec 18 **[seen]**), in
  Stanton, Pyro and Nyx: 84 selections of 64 numbers from Dec 18 to 23 **[seen]**. Shown by the name learned for the number (T1109,
  below), else as "an unnamed place" (`names.UNNAMED`), never the number.
- **A refinery kiosk's refusal is logged; its acceptance is not** (T215, 2026-12-03 at MIC-L1):
  `[Error] <CEntityComponentMiningShopUIProvider::RmToken_RefineryTransactionResponse> Commodity
  Refinery Response Error - playerId[..] result[InvalidQuantityError] type[Selling]`, 0.46 s after
  the second of two `OnRefineryRequest` lines; the first request went through and logged no answer
  **[seen]**. It names no shop, so it is tied to the newest request, and only while that has no
  answer yet.
- **`PlayerPilot: 1` on a `<FatalCollision>` line** makes it the user's crash: all 4 of 2026-11
  were the user's own ship. Whether the game ever logs it for someone else's ship with a player
  at the controls is unverified.
- **The game writes U+FFFD itself** in some text ("Jurisdiction:�Hurston Dynamics"); strict
  decoding never failed.
- **A self-destruct's "killer" can be another player's name** (the user's own Pisces, 2026-11-23).
- **Player names appear in at least 28 contexts** (`tests/sanitize.py` `NAME_CONTEXTS`), for
  example `<Actor Position Divergence> [<name>]` and `User: <name>, Client: <name>`.
- **The preflight check fails on 12 logs in `logbackups`**, each with the AB6 missing from the list:
  2026-02-02, 02-04, 03-08, 03-15 (twice), 04-03, 06-24, 06-25 (twice), 08-22, 08-23, 11-24. In
  February to April the keyboard did not enumerate at all, so the MTQ became joystick 1.
- **`LOC_RR_*` quantum codes are the station's marker.** A mining run to "ARC-L4" arrives at the
  marker named for the station; the field is thousands of km further.

**Each number is a place of the star map (T1080).** Both numbers of `Update Inventory Location` are the CRC-32C of the place's star-map record id [seen: every number of 121 logs but Nyx I's ground; 2,134 records, no two on one number]. The generator puts it in `locations.json` as `log_id` (`log_numbers`, `put_log_numbers`: 1,522 places), on the star map's own code and its lower-case twin, never on a `LOC_` entity name. `names.place_at(number)` names the kinds a user is AT (`AT_KINDS`), never a planet, a field or a system. So the state names a place by that line alone: at sign-in up to 30 s before `RequestLocationInventory`, and where that line came minutes later or never (Levski, Dec 19: 6 min 26 s). A code the log itself gave for the id stands before the table's; a number the table does not know names nothing.
The landing id comes on ENTERING the place's zone, in flight, 1 to 4 min before the seat is left [seen]: `docked` means "in its landing zone". A rule that needs the user on the ground asks for a seat left since (`ship_left`), as Refinery does.
`Landing [0]` with such a place as the Location (`_inside_changed`): an asteroid base, Security Post Kareah, an outpost with no landing: at it, not docked. Its zone is small: leaving it brings back the quantum arrival beside it (`location["by"]`), and a place the quantum drive ended at does not end with its zone.
A "Quantum Drive Arrived" line can be false (Dec 19, 6:16:25 AM: after 1 s of travel, by the recording); the number line after it stands.
**A quantum target given as a number (5.0).** `state.entities` learns number -> name for this session from the three line forms that print both: `Planet '<name>' (entity N)`, `Harvestable Slot Host [<name>][N]`, `zone host id = N name = <name>` (events `planet_seen`, `site_loaded`, `town_zone`, `entity_named`); only names in the table, and a number with two names names neither. Every numeric target of 5.0's logs was named by one of them [seen]. The name may come after the target or the arrival: both, the place and their feed lines then change (`_named_late`). `destination (Levski)[N]` is a lift's stop: never learned.
**What a number's place is, and that it is kept (T1109).** Those pairs name planets and the sites of a planet's ground, not a station, a gateway or an outpost (they name 22 of the 64 numbers of Dec 18 to 23) [seen]. Each shard has its own number for a place, the same one again days later (W9IG05 on `_060` on Dec 22 and 23, another on `_190`) [seen]. So `names.KeptPlaces` (number -> the table's code, the stream's name, when) holds what was told, and `data/places.json` keeps it from session to session: at most 4,000 numbers, the newest, written by `service._save_places` at most every 30 s (what the file holds is taken in first; never over an unread file). The newer word wins, by the time it was told. `State._numbered` has the order: the log's own pair of this session, what was told in it, what earlier sessions kept. Who tells:
- *The log's pairs* (`_learn_entity`).
- *A sure arrival* (`_place_told`): the first place entered within 60 s of the arrival line, or the one the user stands in at it, never the place the route started from, nor one after a downing. A jump to a gateway mostly logs no arrival line [seen, 9 of 11]: then the first place entered since the target was set counts when it is a gateway and the route started at a known place that is none.
- *The stream* (`stream_destination`, from `service._places_turn` once a turn, never while the log is being caught up): `texts.destination` while the drive aligns or travels, for the jump open in the log. A name that stood already when the target was set is the last target's and waits until it goes or changes. The "To ..." line and Travel's heading show it at once (`jump_word`); it is the number's, in the feed and the file, after 2 s.
- *A route with a stop first* (`<Calculate Route!> ... New final index 1`, or `<Found Obstruction while Routing - Routing Around>`: event `route_stops`): every jump to a site on Nyx I goes to the planet first, in two spells of TRAVELING [seen, the recordings]. The name on the way may be the stop's, so it is only shown there; the number takes the name that stood in the last 10 s before the arrival line with 5 s or less left.
`python dashboard/scdash.py places` reads every session log once and writes the same file (it may run beside the service): 153 logs on Dec 23, 6 s, 51 of the 64 numbers named, 1,351 numbers in all [seen]. `replay` takes a copy of the file. Tests: `test_known_places.py`.

### Line shapes not yet seen in the user's logs

`scdash/events.py` reads these, but each rests on the game's text or another tool's parser, not on a
log of the user's (as of 2026-11-27; a later session may have shown one: check `NOTICE_KINDS` and
the samples before relying on it).

- **Contracts:** `Contract Failed:`, `Contract Withdrawn:` (two spaces after the colon),
  `Objective Failed:` and `Objective Withdrawn:` are the game's own notice texts [game]; other tools
  parse them [ref: CSR, QuantumWake, sc-log-tracker]. `<EndMission>` with `CompletionType[Fail]` or
  `[Deactivate]` [ref: QuantumWake, star-citizen-live]; the second end signal `<MissionEnded> ...
  mission_state MISSION_STATE_...` and `<ObjectiveUpserted>` [ref: QuantumWake]. Each new notice
  kind must be an entry of `NOTICE_KINDS`: the catch-all would take a long one for a tutorial tip.
- **The marker's names:** `generator name [X]` is a `ContractGenerator` record's short name [game];
  twelve are a giver's catch-all with mixed kinds, so the kind comes from the `contract [...]` name,
  whose trailing `_<digits>` is a sub-contract index [seen once; game].
- **Hauling:** a drop-off reads `New Objective: Deliver 0/<N> SCU of <commodity> to <place>:`
  [game], logged on only about half the hauls, and a haul's pickup has no notice at all [ref:
  QuantumWake]; a courier's pickup and drop-off both have one [seen]. `"Awarded <n> aUEC: "` is
  logged for legacy contracts only [game; ref: QuantumWake].
- **Law:** `CrimeStat Rating Increased:`, `Crime Committed:` (the victim on a second line),
  `<name> committed <crime> against you:`, `Fined <n> UEC:`, `Vehicle Impounded:`, `Monitored Space
  Down:` / `Restored:` [game; ref: sc-log-tracker, CSR].
- **Ship combat:** a kill is a `<Vehicle Destroyed>` line whose killer id is the user's player id
  and whose owner is not [seen in samples; ref]; level 1 is crippled, 2 destroyed [seen].
- **On foot:** a death's item burst starts with the body (`body_01_noMagicPocket_<id>`), and whose
  body is read from the id the user's last `<AttachmentReceived> ... Port[Body_ItemPort]` gave
  [seen 2026-12-02]; a burst for another character can also start with a body [seen 2026-12-02].
- **Not in the log at all** [ref: QuantumWake, CSR, sc-log-tracker]: salvage amounts, cargo aboard,
  damage, missile warnings and nearby hostiles, kills on foot since 4.3, kill counts inside a
  contract, the pay of a generator contract, reputation, and which contract is tracked. The
  dashboard shows a gap for each (DECISIONS VW-5).

## Making test samples

Samples are real lines with every personal value and every id replaced. Use
`tests/sanitize.py` (learns names from every context in `NAME_CONTEXTS` and ids from the whole
log, replaces them consistently, refuses to print if a learned value is left), then **read every
line yourself** before committing: a new kind of line can carry a new kind of value, and a new
context goes into `NAME_CONTEXTS`, which the privacy test uses too. Keep samples small. After a
game patch, regenerate the samples from fresh logs and run the suite: markers do vanish or change
between patches.
