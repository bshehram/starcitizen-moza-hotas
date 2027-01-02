# The fleet: what each ship uses of the rig (root §11)

Root [`AGENTS.md`](../AGENTS.md) §11, moved here word for word on 2027-01-01: a pointer to §11 of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

`dashboard/tests/test_reference.py` reads the first table (`test_fleet_is_claude_md_section_11`): a ship added or removed here is one in `dashboard/reference/` too.

Sections:

- 11. Fleet - what each ship uses
  - 11.1 How the controls line up

---

## 11. Fleet - what each ship uses

The profile is tuned for this fleet. Current lineup **2027-01-01**: seven ships, two bikes and a ground vehicle. The **Drake Clipper**
(3,619,728 aUEC) and a **Mirai Pulse** (the plain one; 175,959) were bought in game that day at New Deal, Lorville, at 1:06 and 1:05 PM
(`Game.log`) **[seen]**. The **RSI Galaxy** and its **Cargo module** are melted (the user's word of that day): too big, too slow and a lot
of unused space for one player; it is in the list of ships that left, at the end of §11.1.
The lineup of **2026-12-31** (seven ships, a bike and a ground vehicle): the **Drake Dragonfly**
(the Black; 325,584 aUEC) and the **RSI Ursa Medivac** (118,503) were bought in game that evening at New Deal, Lorville (`Game.log`)
**[seen]**, to ride aboard the Galaxy (the user's word). The seven ships: the six of
2026-12-13 and the Galaxy with its Cargo module, both pledged with store credit that day (the user's word and their
hangar screenshots **[seen]**), to try in several roles: hauling, and a smaller mothership that carries a vehicle and a small ship.
The lineup of **2026-12-27** (six ships): the six of 2026-12-13 again. The **Aegis Avenger Titan** and the **Crusader Intrepid**, both pledged with store credit on 2026-12-26 to try as
the small ship with a bed and a LAMP for the guild jobs on Nyx I, are melted (the user's word of 2026-12-27); both are in the list
of ships that left, at the end of §11.1. The Titan was the user's first ship and was in the fleet before, until 2026-11-22. The **Origin 135c** of 2026-12-22 is melted (the user's word of 2026-12-26; the day was not said): its
LAMP gave no picture, and otherwise they were fine with it. The **Mirai Pulse**, a one-seat gravlev bike pledged with store credit on 2026-12-24 as the ride to the guild
sites on Nyx I, was tried that day, not liked, and melted by 2026-12-26 (the user's word; one is back since 2027-01-01, bought in game); both are in the list of ships that
left, at the end of §11.1. The lineup of **2026-12-22** (seven ships): the six of 2026-12-13
and the **Origin 135c**, pledged on 2026-12-22 for the guild jobs on Nyx I: chosen for its size (the
landing patches there barely took the C8R Pisces) and for a bed to log out in (the user's word). The lineup of **2026-12-21** (six ships): the six of
2026-12-13 again. The **Crusader C1 Spirit**, pledged with store credit on 2026-12-20 for the CFP supply runs in Pyro that
draw the P8-SC blueprints, was tried that evening and melted on 2026-12-21 (the user's word); it is in the list
of ships that left, at the end of §11.1. The lineup of **2026-12-13** (six ships): the five of 2026-12-10
and the **RSI Salvation**, back in the fleet: bought in game on 2026-12-13 at Teach's Ship Shop,
Levski, for 1,185,030 aUEC (`Game.log`) **[seen]**, and the same day fitted with two Abrade scraper
modules, bought at Platinum Bay, Port Tressler (`Game.log`) **[seen]**, and insured (the user's word).
The lineup of **2026-12-10** (five ships): the five of 2026-12-07,
with the **Drake Golem Teach's Special** as the mining ship again. The **MISC Prospector**, pledged on
2026-12-10 in place of the **Argo MOLE** of 2026-12-09, was tried at Wala the same day and turned down; the
user melted the MOLE and the Prospector on 2026-12-11 (their word, 2026-12-12; the game's ship list went from 12 to 10
that day **[seen]**). Both are in the list of
ships that left, at the end of §11.1. The lineup of **2026-12-07** (five ships), by the user's word
and their hangar screenshots of that day **[seen]**: they melted every pledge but the **Anvil
Liberator** and the **Origin M80**, which stay their pledge ships, and buy the other three in game:
the **Drake Golem Teach's Special** (the Golem's variant sold at Teach's Ship Shop, Levski **[ref]**, in
place of the plain Golem), the **Drake Golem OX** and the **Anvil C8R Pisces Rescue**.

**The three were bought in game on 2026-12-07:** the Golem Teach's Special seen bought in `Game.log` (Teach's Ship Shop, Levski), the Golem OX and the C8R Pisces by the user's report.

Left the fleet on 2026-12-07: the RSI Perseus, Drake Ironclad Assault, Drake Corsair, Gatac Hyūn, RSI
Salvation (back since 2026-12-13, with its own note in §11.1) and RSI Ursa Medivac (back since 2026-12-31) (what the rig did
on the others is at the end of §11.1). Earlier lineups:
2026-11-23 (eleven ships), after a last melt-and-rebuy on the final IAE 2956 sale day: the F8C
Lightning left; the **Gatac Hyūn** and the four 2956 Best in Show ships joined - **Perseus, Ironclad
Assault, M80, Corsair**, bought as the *2956 Best in Show Complete Pack* (the M80 was already in the
fleet). Before that: set 2026-11-20; on 2026-11-22 the Avenger Titan and C2 Hercules left and the C8R
Pisces Rescue joined.

Facts marked **[game]** were read directly from each ship's definition inside `Data.p4k` for build
`4.10.201.48085`. Facts marked **[ref]** come from the Star Citizen Wiki API's `4.10.3-LIVE` extract
(`4.10.3-LIVE.13165946` for the 2026-11-23 additions) or CIG's own Q&A posts and were **not** checked
in-ship - treat them as likely, not proven. The Wiki API's `mounting_positions` field is the quickest
read of a ship's guns, turrets, racks and tool arms; its `propulsion.thrust_capacity.vtol` is non-zero
exactly on the ships known to have VTOL (Liberator, Golem, Golem OX), so it is used as the VTOL test.

| Ship | Role in the fleet | Systems that matter for the rig |
| --- | --- | --- |
| **Anvil Liberator** | Mothership / home base - carries the others. | Pilot + gunner seats and **no pilot guns**: 4x S4 missile racks, one manned S5 turret, two S3 remote turrets **[game]**. 2x **S3** shields, 4 **VTOL** thrusters, a **docking collar**, front + rear ramps, vehicle-bay door, landing-pad doors, elevator doors **[game]**. Shield type *Quadrant* **[ref]**. |
| **Origin M80** | Combat. | Single seat. 2x S5 + 2x S4 guns, 4 missile racks, 2x S2 shields, no VTOL **[game]**. Shield type *Bubble* **[ref]**. |
| **Drake Golem Teach's Special** | Mining - the mining ship (again since 2026-12-10), for profit and crafting materials, flown alone from its one seat. Takes the plain Golem's place. | The Golem's hull and loadout with three parts changed: an Endurance power plant, an Atlas quantum drive and a Guardian shield, where the Golem has a Fortitude, a Goliath and a Bulwark **[game]** (game record `DRAK_Golem_Teach`, read 2026-12-06). So, as on the Golem: single seat, the same Pitman mining arm and ore pods, 2x S1 guns, 2x S1 missile racks, 1x S1 shield, **VTOL** (rotating nacelles), and the same pilot-seat record **[game]**. Laser has **2** module slots **[ref]**. |
| **Drake Golem OX** | Light cargo runs. | Golem airframe with a cargo grid, a deployable turret and a *salvage* controller instead of the mining arm **[game]**; the turret carries a tractor beam **[ref]**. **VTOL**. |
| **Anvil C8R Pisces Rescue** | Medical and courier - the fleet's flying med bed. | Single seat. **T3** med bed, 2x S1 gimballed guns, 2x S1 missile racks, 1x S1 shield (*Bubble*), no VTOL thrusters, no cargo grid (~0.8 SCU internal storage), quantum drive **[ref]**. |
| **RSI Salvation** | Salvage. Back in the fleet since 2026-12-13 (bought in game). | Single seat. Two salvage arms plus a disintegration field, 2x S1 guns, 2x S1 shields, no missile racks, no VTOL **[game]**. Two Abrade scraper modules since 2026-12-13 (bought **[seen]**, fitted by the user's word). |
| **Drake Clipper** | The ship for the guild missions on Nyx I, with the Pulse inside (the user's word of 2027-01-01). Bought in game that day, and first flown from Levski toward Covalex Complex U3QN17 there **[seen]**. | Single seat. 4x S3 guns on gimbals, 8x S3 missile racks (3x S3, 4x S2 and 12x S1 missiles), 2x S1 shields (*Bubble*), no VTOL thrusters, a 12 SCU cargo grid, a **T3** med bed, a bed, and an **item fabricator** aboard; 18 x 26.5 x 21 m **[game, build 5.0.205.51942]**. |
| **Mirai Pulse** | The gravlev bike carried in the Clipper, for the Nyx I missions (the user's word of 2027-01-01). Bought in game that day (pledged once before, 2026-12-24 to 12-26). | One seat, 1x S2 gun on a gimbal, no missiles, no shield, no cargo, no quantum drive; its seat has the guns and scanning modes alone; 1.5 x 3.5 x 2.5 m **[game, build 5.0.205.51942]**. What of the rig reaches it is not checked. |
| **Drake Dragonfly** | A bike for trips on land. Bought in game 2026-12-31, to ride aboard the Galaxy, which has left. | An open gravlev bike the game files as a ship: 2x S1 guns, no missiles, no shield, no cargo; 2.4 x 6.6 x 1.9 m **[game, build 5.0.205.51942]**. Not ridden yet: what of the rig reaches it is not checked. |
| **RSI Ursa Medivac** | A med bed on wheels. A ground vehicle, bought in game 2026-12-31 for the Galaxy, which has left (in the fleet before, until 2026-12-07). | Driver and gunner, a turret with 2x S1 guns, a size 0 shield, 6 x 8.75 x 3.5 m **[game, build 5.0.205.51942]**; a **T3** med bed **[ref]**. Driven on the **Xbox controller**: the rig is deliberately inert in it (§4 *Cleared game defaults and old bindings*). |

### 11.1 How the controls line up

One row per ship (the table was turned on its side on 2026-11-23, when the fleet grew to eleven).
Columns: **VTOL** = the MTQ VTOL switch (`js2` 49 / 50) · **Trigger** = guns on `js1` 1 / 6 ·
**Missiles** = knob detent 2 + `js1` 2 / 4 / 22 / 23 · **Mining** = knob 4, FLAPS axis, right-hat modules ·
**Salvage** = knob 5, SPEEDBRAKE axis, right-hat bank + A2/A3 fire · **Dock** = a docking collar (at a station
a tap of "ALT", *Request Landing*, reserves a tube for it) · **Cargo** = the size of the cargo grid · **S3 faces** = Size 3 *Quadrant* shields, the only
kind `v_shield_raise_level_*` acts on (on the "WPN" hat since 2026-11-26, working in the Corsair by the
user's report of 2026-11-28 - `reference/ISSUES.md` items 14, 22).

| Ship | VTOL | Trigger | Missiles | Mining | Salvage | Dock | Cargo | S3 faces |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Liberator | yes | turrets only | yes | - | - | yes | 400 SCU | yes |
| M80 | - | yes | yes | - | - | - | 2 SCU | - |
| Golem Teach's Special | yes | yes | yes | yes | - | - | - | - |
| Golem OX | yes | yes | yes | - | tractor (trial) | - | 64 SCU | - |
| C8R Pisces | - | yes | yes | - | - | - | - | - |
| Salvation | - | yes | - | - | yes | - | 6 SCU | - |
| Clipper | - | yes | yes | - | - | - | 12 SCU | - |
| Pulse | - | yes | - | - | - | - | - | - |
| Dragonfly | - | yes | - | - | - | - | - | - |

The Ursa Medivac is left out of this table: it is driven on the Xbox controller.

**On every ship** (what of it reaches the two bikes is not checked): the AB6-wing power panel, countermeasures, targeting, doors, lights, gear.
Cargo figures are the Wiki API's `cargo_capacity` **[ref]**.

Per-ship notes:

- **Liberator - doors.** MTQ toggle A up fires *Unlock All Doors* + *Open All Doors* (and, since
  2026-12-01, *Port Unlock All*, `reference/ISSUES.md` item 32). On this ship the doors it opens
  are both ramps, the vehicle-bay door and the pad and elevator doors **[game]**, and CIG's IAE 2956 Q&A
  says opening the front or rear garage doors **vents that space** **[ref]**. Don't flip it in vacuum
  with people or loose vehicles inside.
- **Liberator - services and stowage.** CIG's IAE 2956 Q&A says repair / refuel / rearm is currently
  limited to the **internal garages**, with external pads to follow **[ref]**. Stowage is settled: the
  user confirmed on 2026-11-20 that every ship they carry fits (Golem, Golem OX, Salvation in the
  garage, M80 on the top rear pad), and on 2026-11-21 that the C8R Pisces rides inside too - not an
  open question. The Golem Teach's Special has the Golem's hull **[game]**, so it fits where the
  Golem did **[verify]**.
- **Shield faces.** Only the Liberator in today's fleet carries S3 *Quadrant* shields
  **[ref]**; their faces are on the MTQ "WPN" hat since 2026-11-26. The raises and the reset work in
  the Corsair (the user, 2026-11-28, from a seat taken to be the pilot's), which left the fleet on
  2026-12-07. Whether the pilot seat owns the faces on the crewed Liberator is still open
  (`reference/ISSUES.md` items 14, 22).
- **Clipper - not checked yet.** The telemetry sends no VTOL reading for it **[seen, 2027-01-01]**, which fits the files. It cannot dock at a
  station: it lacks the docking tubes' tag, which only the Liberator has **[game]**. Whether its LAMP gives a picture is for the user to say
  (its cockpit record allows it **[game]**, which shows nothing: the Origin 135c below).
- **M80 - guns.** Split the weapon groups in the MFD (S5 pair = group 1, S4 pair = group 2) so trigger
  stage 1 / stage 2 mean something - see the Weapons note in §4. CIG's DefenseCon 2956 Q&A says the S5
  pair deploys from the hull when powered on **[ref]**, so there is nothing to bind for that.
- **Golem Teach's Special - what was flown in the Golem.** Same laser, pods and pilot-seat record as
  the Golem **[game]**, so what §4 *Mining* records as flown in the Golem (the FLAPS laser power, the
  rocker center's fracture ↔ extraction switch, module slots 1 and 2) should work the same in it **[verify]**: none of it
  has been tried in a Teach's Special.
- **Golem Teach's Special - modules.** Only slots 1 and 2 exist on its laser **[ref]**; right hat ↓
  (slot 3) does nothing. The dashboard's MODULES line is worked out for its Pitman: Rieger-C3 + Focus III
  (again since 2026-12-19, the user's choice), and when a rock reads impossible two Rieger-C3 (the spare in
  the Focus III's place), then two Surge, fired; one Overrun + one Deluge, once crafted, for a trip to the
  four hardest ores (`dashboard/DECISIONS.md`, PG-36).
- **Golem Teach's Special - crafted parts (2026-12-13).** It now carries a crafted Pitman and two crafted GOLEM MC-4 ore pods, made on the New Babbage hangar fabricator and fitted that morning, its insured loadout saved with them (the user's word; the Pitman on the fabricator at 6:59 AM **[seen]**, a Game Bar capture). The laser is a Pitman as before, so the bindings and the two module slots above are unchanged **[inferred]**.
- **Golem OX - tractor.** Trial bindings in Salvage mode (knob 5), all loaded and accepted by the game (§10.3), none known to work: MHG lower hat ↑/↓ = tractor distance (since 2026-11-26; while held since 2026-12-29), and since 2026-12-05 js1 5 = detach, js1 2 = throw, the COM hat press = reset rotation, from the game's on-foot `tractor_beam` map; its stock distance pair on js1 3 / 4 is cleared. The game files put the OX's beam in Salvage mode (a strong inference), and its turret answers only inside its remote camera view **[game]**: since 2026-12-14 knob detent 5 enters that view and detent 4 leaves it (loaded; on 2026-12-14 detent 5 took the user into the view and the beam worked there, by their report, with none of the trial buttons pressed), so turning the knob to Salvage in the cockpit is no longer all there is to it. Whether the on-foot actions reach the beam is not known. The turret deploys with the cockpit interaction *Deploy Turret* (no keybind does it; whether Salvage mode deploys it by itself is not in the records) - `reference/ISSUES.md` items 15, 22, 33, 38.
- **Golem OX - cargo.** *Request Cargo Loading* is off the rig since 2026-12-08: by the game files it
  serves only ships that take cargo on an external cargo deck with their spindles out (the Hull
  series), and the OX's record does not **[game]** (`reference/ISSUES.md` item 35). "ALT" is
  *Request Landing* alone.

- **Salvation - salvage (back since 2026-12-13).** Fully covered and the only ship besides the Golem whose slider axis was confirmed
  in-ship (June 2026, Alpha 4.8). Knob detent 5 (Salvage) applies, with the SPEEDBRAKE axis, the MHG
  right-hat bank and fire left / right on MTQ A2 / A3; the bank and A2 / A3 have not been tried in it
  since they moved there on 2026-11-26 (`reference/ISSUES.md` item 22), nor the rocker center's
  structural-field mode (item 19). Its scraper modules are two Abrade, bought at Platinum Bay, Port
  Tressler, on 2026-12-13 for 21,250 aUEC each (`Game.log`) **[seen]** and fitted the same day (the
  user's word), in place of the stock ones (said to be Hart **[verify]**).

**The ships that left the fleet,** on 2026-12-07, (the MOLE and the Prospector) on 2026-12-10, (the C1
Spirit) on 2026-12-21, (the Pulse and the 135c) by 2026-12-26, (the Titan and the Intrepid) by 2026-12-27 and (the Galaxy) by 2027-01-01, kept for the evidence flown in them and for when one comes back. Their rows of both tables above, with every
**[game]** and **[ref]** fact read for them, are in this file's git history (commit `95989ba`; the MOLE's,
commit `451396d`; the Prospector's, commit `7ea496a`; the C1 Spirit's, commit `03df92f`; the Pulse's, commit `da24764`; the 135c's, commit `b3ce69d`;
the Titan's and the Intrepid's, commit `14274a8`; the Galaxy's, commit `5b054aa`).

- **RSI Galaxy (hauling and a smaller mothership, on trial; pledged 2026-12-31 with its Cargo module, melted by 2027-01-01).** Flown
  twice, 2026-12-31 and 2027-01-01. The verdict (the user's word): too big, too slow, a lot of unused space and seating for one player; the
  Liberator is preferred. Liked: **the pilot fires all six S5 turret guns**, confirmed in the ship. It is given a **Large hangar** (Levski,
  Lorville **[seen, log]**), can land in one but not turn inside it: *Autoland* (MTQ "AP") stuck it sideways at Lorville (their report). It
  cannot dock at a station: the docking tubes ask for the tag `Station_Dock_Large`, which the Liberator has and it does not **[game]**.
  Never settled: whether it answers the VTOL switch (six VTOL thrusters **[game]**, no VTOL reading in the telemetry **[seen]**), and
  whether the pilot's seat owns its shield faces.
- **Argo MOLE (mining, crew of 4; in the fleet 2026-12-09 to 12-10, melted on 2026-12-11).** Its pilot
  cannot fire any of its three lasers: each sits in a turret cab with its own seat **[game]**, and the
  pilot does not fire them, by CIG's Q&A of 2019 **[ref]** and as the user found in play on 2026-12-09
  (their report). The lesson: a mining mode in a seat's record (its pilot seat has one) does not show
  that the seat fires a laser. The Hofstede-S2 bought for its turret 1 (2026-12-09) fits no mining
  mount left in the fleet **[game]** and stays in the New Babbage inventory.
- **MISC Prospector (mining, single seat; pledged 2026-12-10 in the MOLE's place, melted on
  2026-12-11).** By the records its pilot fires the laser: the ship has one seat, and the laser hangs on a
  mining arm on the hull with one mining controller, not in a turret **[game]**. The user took it to Wala
  on 2026-12-10, flew around and tried to mine a little, and turned it down ("its not for me either", their
  report), to stay with the Golem Teach's Special and get better with it. The two size-1 heads bought for it
  that day at Shubin Interstellar in New Babbage, the Helix I and the Hofstede-S1 (`Game.log`) **[seen]**,
  fit no ship left in the fleet: the Golem's Pitman cannot be swapped (the user, 2026-11-22). The user kept
  every part and component they bought (their word, 2026-12-10).
- **Crusader C1 Spirit (combat and boxes; pledged 2026-12-20, melted on 2026-12-21).** Tried on one
  Intercepted Supply Run in Pyro, on the evening of 2026-12-20: three ships came at once, and it was lost
  before the cargo; the user found it too slow and wants the Liberator, the C8R Pisces and the M80 for these
  runs (their report). Whether it answers the VTOL switch, and which seat fires its guns, was not checked.
- **Mirai Pulse (a gravlev bike; pledged 2026-12-24, melted by 2026-12-26; another one bought in game on 2027-01-01, in the tables above).** Tried once, at Levski, and not liked (the
  user's word); it was never ridden at a site, and what of the rig reaches it was not checked.
- **Origin 135c (guild jobs on Nyx I; pledged 2026-12-22, melted by 2026-12-26).** Flown on 2026-12-22 only. Its bed
  log-out held, but its LAMP gave no picture, from MTQ A4 or the Stream Deck (the user's word), though the recording shows
  the switch on **[seen]** and its cockpit record allows LAMP as the M80's does **[game]**. The Star Citizen Wiki's list of
  ships with LAMP names no 100 series ship and no Drake Cutter **[ref, read 2026-12-26]**, and the Cutter's record allows it
  too **[game]**: so a cockpit record does not show that a ship has a working LAMP, and that list is the better guide.
- **Crusader Intrepid (guild jobs on Nyx I; pledged 2026-12-26, melted by 2026-12-27).** Flown once, on 2026-12-26: so-so
  (the user's word). Whether it answers the VTOL switch, and whether its LAMP gives a picture, was not said.
- **Aegis Avenger Titan (guild jobs on Nyx I; pledged 2026-12-26, melted by 2026-12-27).** Flown once this time, on
  2026-12-27, on a server that was failing: it stuck in the sand on Nyx I and had to be left there (the user's word), which says
  nothing about the ship. Whether its LAMP gives a picture was not said.

- **Corsair (crew of 4, 6 pilot guns, S3 *Quadrant* shield).** Where the shield faces were confirmed
  (§4). Its guns were split as on the M80: the S5 pair group 1, the four S4s group 2.
- **Perseus and Ironclad Assault (crewed, no pilot guns, S3 *Quadrant* shields).** From the pilot seat
  the trigger and gun-group stages did nothing. Which seat fires the Perseus's torpedoes and the
  Ironclad Assault's missile racks was never checked in-ship.
- **Hyūn (mining + salvage in one seat).** Knob detents 4 and 5 both applied, with the rocker center
  as the tool-mode press in both (`reference/ISSUES.md` item 19); never flown with the rig. Its stock
  Arbor MH1 laser has one module slot **[ref]**.
- **Ursa Medivac (ground vehicle).** Back in the fleet since 2026-12-31 (the tables above); the ground-vehicle clears in §4
  keep the rig inert in it.
