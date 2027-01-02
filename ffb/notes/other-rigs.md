# `ffb/`: a rig that is not the user's

No MTQ, an AB9, which button does what (from the player's own bindings), other joysticks, a button the player names, how the press works, and an AB9's start at 50.

Moved word for word out of the always-loaded notes of `ffb/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `ffb/`; only the targets of relative links were rewritten for this folder.

Sections:
- A rig or a copy that is not the user's (T1155, Dec 25, 2026)
- Which button does what (T1220, Dec 29, 2026)
- An AB9 starts at 50 (T1220 stage S3, Dec 29, 2026)

## A rig or a copy that is not the user's (T1155, Dec 25, 2026)

The repo was posted publicly that day, and two things stopped a stranger without a word of why. Tests:
`tests/test_stranger.py`.

- **No MTQ is needed.** `Rig.read()`'s `ready` needed the MTQ's knob, from when a detent muted; without
  the throttle the service said `waiting: rig` for good. Now it needs the knob only while
  `limits.MUTED_DETENTS` or `limits.SWITCH` is set (neither is), so if a rig mute comes back a knob that
  cannot be read is again not ready (fail closed). `waiting: rig` is left for a PC whose HID reader cannot
  be made. The seat's mode comes from the ship's own word (T1082), so what follows the AB6's buttons
  plays. What needs the MTQ does not: what the bindings have on it (on the user's rig the jettison thump,
  A1, and the `beam` hum of the left and right salvage heads, A2 and A3); the laser's hum keeps `LASER_PERIOD_UNKNOWN_MS` with no lever to read; and with
  no word from the ship and no knob (a turret's view) no tool is live. Unplugged in flight, a belief that
  came from an MTQ button ends (`beliefs` rule 3) and the rest plays on; plugged in, it is read within
  `RETRY_S`. Which buttons an AB6 without the MHG grip, or with another grip, gives is not known.
- **On an AB9** (two Reddit users told the user, by Dec 29, 2026, that it works on theirs, with the strength turned down further
  than on an AB6) **[told, second-hand]**: `moza.py` opens the first flight base the SDK lists, whatever its model, so the force
  plays. Its buttons are read since T1220 (next section); no AB9 owner has flown that yet. With no master strength set it
  starts at 50 (*An AB9 starts at 50*, below).
- **With both devices there nothing changed.** The six traces of Dec 24 and 25 (396,670 snapshots) through
  the whole service, before and after: every tick's state, every command and every stop the same **[seen,
  Dec 25]**; and with the MTQ taken out of them the same 25,004 sends, where the old code waited throughout.
- **`status` says what is not there and what to do:** `status.json`'s `notes`, a list of the fixed sentences
  of `service.NOTES` (a word for each thing waited for, and `no mtq`, which nothing waits for), empty when
  all is there. The folder and the bridge's file are looked at when the service starts, the game running or
  not (`sources.setup_missing`; again every `RETRY_S` only while one is missing), and `status` prints those
  two when no service runs. `sources.mtq` says whether the MTQ is read. Words only: no gate reads them.
- **`run` and `status` speak to a person** (T1158, the same day). `run` prints two lines before the console
  goes to the null device (`service.RUN_LINES`: it runs, what ends it, where to ask), flushed first, since a
  live run's console ends in `make_service`; with `--background` (the logon task) nothing, as before.
  `status` prints the state in a sentence (`service.SAYS`, one for each pair of the dashboard's `ROWS`, whose
  facts they are: `test_stranger.PlainWords` compares the pairs, so a new state needs both), its raw words in
  brackets (the ones the README's table lists), then that it is switched off when the state stands before that
  one (`idle`, `waiting`), then the `notes`. **`status --json` is the status file as `status` printed it until
  then**: nothing in the repo parsed it but three tests, and anything that will takes `--json`. The dashboard
  reads the file itself. Words only: no strength, gate, effect or timing changed.

## Which button does what (T1220, Dec 29, 2026)

Nine effects follow buttons. Until T1220 their numbers were the user's own, constants in `effects.py`, and only an
AB6 was read, so they were silent on any other rig. Now the service reads the player's bindings, and since stage S2 the
buttons of up to two more joysticks (*The other joysticks* below). Tests:
`test_bindings.py`, `test_effects_buttons.py`, `test_buttons.py`, and `test_riginput_watched.py` in `dashboard/tests/`.

- **The source** is the game's saved profile, `<LIVE>/user/client/0/Profiles/default/actionmaps.xml`, with the
  game's stock joystick inputs where it is silent (`bindings.STOCK`, held to the tracked catalog by a test: a
  patch that moves one fails it) **[game]**. The game writes the file at a profile load and at its quit
  **[seen]**; whether also after a rebind in the Options menu is not known **[verify]**. `sources.Bindings` looks at it
  with one `os.stat` at most every `BINDINGS_EVERY_S` (5 s) and reads it only when its size or time moved.
- **The user's own rig is unchanged:** `MOZA.xml` and their saved profile both give exactly `effects.BUILTIN`, the
  old constants (a test holds the first to it) **[seen, Dec 29]**; and the 11 traces of Dec 27 and 28 (384,347
  snapshot lines) through the whole service give the same decision at every tick and the same base calls as the
  commit before (`5c4fe8e`), with that profile, with none, and with the MTQ taken out **[seen, Dec 29]**. One rule is
  wider on purpose: guns group 2's button held alone plays `gunfire 2`; on the MHG it is the trigger's second stage,
  held without the first in none of those lines.
- **Which map is in force** (`service.button_map`, asked every tick right after the rig's read): the profile's;
  with none ever read, `BUILTIN` on an AB6 or with no base held, and the empty map on an AB9. A profile that reads
  but does not name the AB6 that is held, one that names no known device included, leaves `BUILTIN` on it (the
  lead's ruling; on an AB9 such a map is empty by itself). A file that goes or stops reading leaves the last good map.
- **Two bases in one profile:** both have the slot `ab6`, so the map is derived for the one that is held
  (`Rig.base`) with the other's id left out (`sources.slots_for`), and again when that changes; with none held both
  stay in. An AB6 is always the base when one is there.
- **The AB9** is 346E:1000 **[told, an owner's `Game.log` line]**. Its HID descriptor was never seen here **[verify]**: the
  reader watches the buttons the bindings have on it (`Bindings.ab9_buttons`, riginput's `watched`), so each press of those is
  seen in order even without a run of 128 buttons, and it gives no ages, its report period not being known. When that set
  changes the rig is closed and made again at the next tick. An AB6 and an MTQ are opened and read exactly as before.
- **Said where:** `status.json`'s `base` and `buttons` (words and role names, never an id, a number or a path: a test), the
  notes `no bindings` and `silent buttons`, one log line a change (`bindings read: 17 followed, 0 silent`), and `python
  ffb/scffb.py buttons`, which prints ids and numbers but no path, serial or device name. A role is silent only when none of
  its actions is followed. Under the fence `Bindings` looks at no file.
- **The game's write comes first:** the file is opened sharing read, write and delete (`scdash.winutil.open_shared`; no
  `ctypes` here, R16), and closed before it is parsed, about 0.06 ms in the middle case **[seen, Dec 29]**. While it is open the
  game can write it, or rename or delete it and put another there. What Windows refuses whatever we share is a rename over an
  open file (`MoveFileEx`, `os.replace`) **[seen]**; how the game writes the file is not known **[verify]**.
- **Not read:** a third other joystick, a hat, an axis, two inputs together, two devices of one id.
- **The flight reader judges by the user's profile only:** `flight.py` holds its own copy of the user's button numbers and
  takes gunfire from the trigger alone, and a jettison from a hold of 0.25 s; `replay` runs on `BUILTIN` and `BUILTIN_MODES`; the
  trace does not say which map or modes were in force. So on a trace from another rig the reader would call that player's gunfire,
  launches and laser false, and a replay would leave them out.

### The other joysticks (stage S2, Dec 29, 2026)

A button on another maker's throttle or on a second stick is followed too. **No stick of another maker was ever opened by
this reader:** everything here was run over stand-ins, and what a real one does is not known **[verify]**. Tests:
`test_bindings_extras.py`, `test_effects_more.py`, `test_rig_more.py`, `test_service_more.py`, and `test_riginput_loose.py` in
`dashboard/tests/`; `bindings_fixture/ab9_and_three_others.xml.txt` has the shape of the first tester's profile, its ids invented.

- **The slots** are `x1` and `x2` (`bindings.EXTRA`), beside `ab6` (the base's) and `mtq`. `bindings.extras` gives them to the two
  lowest joystick numbers of the profile that are another joystick: with an id, no base's and not the MTQ's (a base that is not
  held included, so it is asked with the whole of `sources.SLOTS`), that no other instance has, and with a button of a role on
  it as `derive` reads one, a stock button of joystick 1 included. A third is `another device`. Two sticks of one id get none
  and say `two devices of one id` (`bindings.doubled`): such an id never reaches the map, the plan or the reader.
- **The plan** is `Service._rig_plan()` and nothing else says it: (the buttons bound on an AB9, {slot: (id, its buttons in the map in
  force)}), the second half empty with the built-in map. The rig is made with it, and closed and made
  again when it changes, at most once in `RETRY_S`: where the map comes from can turn with a base that comes and goes, and nothing
  may open and close devices tick after tick beside the game.
- **The user's own rig:** `MOZA.xml` and their saved profile name the AB6 and the MTQ alone, so the second half is empty, the reader
  is made with the two tables it had, never hears a slot's name, and `RigNow.more` is None (R-U2, tests). The 12
  traces of Dec 27 to 29 (390,242 snapshot lines) through the whole service give the same decision at every tick and the same base
  calls as the commit before (`351ffb7`), five runs a trace **[seen, Dec 29]**.
- **The read:** each slot is read as the MTQ is, after the base, into `RigNow.more`: `{"x1": (held, pressed, changes, ages)}`, the ages
  always None (rule 6 then times a hold on the tick clock), all four None while the device is not readable. One read looks for
  one slot at most, since a look lists every HID device of the PC, and one not found is looked for again after `RETRY_S`. The
  order of a read's presses is the base's, the MTQ's, `x1`'s, `x2`'s (`effects.DEVICES`).
- **The loose reader:** riginput refuses a device that lacks one of its watched buttons, which cost an AB9 with one odd binding all of
  its buttons. For the names in `HidBackend(loose=)`, the AB9 and the slots, such a button is left out and the device opens with
  the rest: a button no cap declares, one in another report than the most of them, one with no single place in its report;
  with none left the device's lowest button is watched. `unwatched(key)` names them, and `Rig.left` keeps them. The AB6 and the MTQ are
  never loose, and the dashboard gives no `loose`.
- **Two words more** (`service.unread`), while a base is held, for a role the bindings follow of which no button is read:
  `device not read` (one of its buttons is on a joystick not held) and `no such button` (the devices are read and have none of
  them). They stand in `status.json`'s `buttons.silent` in the outcome's place, the role leaves `followed`, and the note `silent
  buttons` is said. `buttons` prints them too, a line for each joystick of the plan, and `not on this device: buttons 40, 41` under
  a device, the base included.
- **The trace** has `rig.more`, `{"x1": {"held": [...], "pressed": [...]}}`, only when the rig follows another joystick, and
  `rig_from_trace` gives it back: slots and button numbers, never an id. A line of a rig with none is the bytes it was.
- **Left out on purpose** (plan T1220 section 5.8): telling two devices of one id apart; two devices of one id of which the profile
  names one (the reader reads the first it finds, until the game's next write names both); a third other joystick (the reader holds
  four devices); and another rig's trace: `scffb.py replay` and `flight.py` stay on the built-in numbers, as the last point above says.
- **Whether the game's button number is the device's own** cannot be known here. If it is not, the wrong button plays, or none, and
  the player can name the right one (next section).

### A button the player names (stage S5, Dec 29, 2026)

For what the bindings cannot say: `set buttons.<role> <value>`. Tests: `test_settings_buttons.py` (the file) and
`test_service_own_buttons.py` (the service). The user's file names none, so his rig, his `settings.json` and what
`status` and `buttons` print are what they were.

- **In the file:** `"buttons": {"guns1": "base:3", "module": "js2:14,js2:15", "ping": "none"}`, a role of `settings.BUTTON_ROLES`
  each, written only when a role is named. A value is `none`, or one to eight pairs joined by commas, `base:N`, `mtq:N` or
  `js<K>:N` (N 1 to 128, K 1 to 64); one pair for a role of `ONE_PAIR_ROLES`. An entry of another shape is left out and
  counted as unknown, and the file stays valid. `set` refuses such a value and writes nothing; `auto` takes the entry out.
- **Over every map** (`service.with_own`, each tick right after `button_map`): a role named there gets exactly what its pairs come
  to, with a map from the bindings, the built-in one and the empty one; every other role keeps its own. The mode of a press stays
  the action's.
- **What a pair comes to** (`service._slot`): `base` is the slot `ab6`, whatever base is held and with none held; `mtq` the MTQ;
  `js<K>` is what the saved bindings say joystick K is (`Bindings.slot_of`): the base while it is the one held, the MTQ, or `x1` or
  `x2`. A joystick named there needs no action on it to get a slot (`Bindings.look`'s `also`), but there are still two, for the
  lowest numbers: naming a low one can push another out. Dropped: a `js<K>` with no bindings read, of no such joystick, with no id,
  of an id that two have, of a base that is not held, or past the two slots.
- **The reader's plan** (`service.rig_plan`): the first half has the buttons named on an AB9 too, as `base:N` or by its joystick
  number; the second half is the other joysticks that have a button in the map in force, whatever that map comes from, so a
  joystick is read for a setting alone and no longer read when a setting took its last button away.
- **The words:** such a role leaves what the bindings said of it. It is followed, or `device not read` / `no such button` as any
  role, or silent with `off by your setting` (given `none`; no note is about it) or `setting not followed` (nothing left of what
  was named; the note `silent buttons`). `buttons` prints one line for it, its source `your setting`, and takes `--data` to
  read another folder's settings; the log line ends in `, 2 by your settings`.
- **Within `RETRY_S` of another change of the plan** the map is the new one and the rig still the old: if the slots moved between two
  joysticks, a button of the wrong one can play for up to 10 s (the guard of stage S2, kept).

### How the press works (stage S3, Dec 29, 2026)

The seven roles of one action each whose effect goes by how the press works (`MODE_ROLES`: the mining laser, the five salvage
toggles, the jettison) follow the activation mode their binding has in the game: `Line.mode`, the rebind's own, else the stock one.
`bindings.modes(lines)` gives them, `effects.set_modes` puts them in force in `State.modes`, beside the map, and the service hands
them over with a map that comes from the bindings, `BUILTIN_MODES` with any other. The user's answer D2 (Dec 29): the salvage hums on
A2 / A3 follow the press. Tests: `test_effects_modes.py`.

| Role | Mode | What it does |
| --- | --- | --- |
| a toggle | `press`, `tap`, `double_tap`, `delayed_press` (`FLIP_MODES`) | each press flips it, and no release ends it |
| a toggle | `hold` | on from its press to its button's release, however short |
| a toggle | `smart_toggle`, none, any other word | rule 6 of `beliefs`, as before: a press flips it, and the release of a hold of 0.25 s or more that turned it on ends it |
| the jettison | `delayed_press` | once a hold, as it reaches 0.25 s, as before |
| the jettison | anything else, none too | at its press |

- **On the user's rig one thing moved:** A2 and A3 are on `press` since Dec 18, and until this stage a hold of one past 0.25 s ended the
  left or right salvage hum at its release; by the game's file the beam goes on there (`press` fires once, at the press) **[game]**, which
  nobody has watched on A2 / A3 yet (root `reference/ISSUES.md` item 40). The other five are as they were. `BUILTIN_MODES` is what
  `MOZA.xml` gives (a test). The 12 traces of Dec 27 to 29 (390,242 snapshot lines) through the whole service give the same decision at
  every tick and the same base calls as the commit before (`74e3823`), five runs a trace; neither key is held in any of them **[seen, Dec 29]**,
  so the change itself is shown by the tests alone and not yet flown.
- **Not modeled:** the 0.25 s of `tap` and `delayed_press`, and the second press of `double_tap`, on a toggle: each flips at its press.
- A changed mode ends that role's hum (why `lost`) and forgets a jettison's hold, as a moved button does. Nothing of the modes is in
  `status.json`, the trace or the `buttons` printout.

## An AB9 starts at 50 (T1220 stage S3, Dec 29, 2026)

The user's answer D1: "a new AB9 starts at 50", however the program was installed. By MOZA's figures the AB9 peaks at 12 N·m and the
AB6 at 6 **[ref, MOZA's support pages, Dec 29]**, and a strength is a percent of the base's own torque. While the settings name no master strength, the
master in force is the base's own start, `settings.BASE_START`: 50 on an AB9, 100 on anything else. A file that names one, 100 too, is
obeyed on every base; an invalid file is off as before. Tests: `test_master_start.py`.

- **"Name no master":** there is no `settings.json`, or its `master` is absent or not a number. `set` writes `"master": null` when it
  changes another key and none was named: it writes the whole file, and the dashboard's page writes through it, so a first
  `set gunfire.on false` would else have named 100 and doubled the force unasked. `set master N` names it. A file that names one is
  written byte for byte as before.
- **In memory only:** the service writes no file for it. `Service.settings` is always the settings in force (`settings.in_force`), made
  again after each look at the file and, before the governor's tick, after each look at the rig, so no tick goes out at 100 with an
  AB9 held. `status.json`'s `master` is the one in force. The log says `master 50: the AB9's start (none is set)`, and
  `master N: the AB9's start ends` when it no longer counts; nothing on a PC that never had an AB9.
- **Which base** (`settings.start_base`): an AB9 when it is held, was last held in this run, or was ever listed by Windows, beside an AB6
  too (review T1236: the reader may call the AB6 the base while the SDK opened the AB9); else the one held, else the one last held.
  `Rig.base` is the HID reader's word and the SDK plays without it, so a reader that refuses the AB9, or loses it for a moment, must
  not put it at 100. `sources.usb_seen` asks the registry for one key (`HKLM\SYSTEM\CurrentControlSet\Enum\USB\VID_346E&PID_1000`, read
  only, the installer's own test), at most every `SETTINGS_S` and only while no master is named; a yes is kept for the run, so a look
  that fails later changes nothing. Under the tests' fence the registry is not opened.
- **The flight reader** takes the master the same way, with no base held (`flight._settings_now`), so its sizes agree with the
  service's. `replay` does not: with no master named it runs at 100.
- **Known limit:** the dashboard's page shows 100 for a master that is not named while this service is not running; it has no
  status to read then.
- On the user's PC nothing moved: their file names master 100, and Windows never listed an AB9 there **[seen, Dec 29]**.
