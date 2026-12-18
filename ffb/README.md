# Force feedback for the AB6 (`ffb/`)

A small Python service that adds force feedback effects to a **MOZA AB6** flight base while you
fly in Star Citizen. On its own, in Star Citizen, the base centers the stick with its spring and
does little else. This service reads the game's
local telemetry stream, works out what is happening to the ship (boost, the gear moving, a hit, a
quantum jump, the mining laser firing), and plays a short rumble, thunk or hum on the stick through
MOZA's Flight SDK.

It is optional. The binding profile and the dashboard work without it, and when it is not running
the stick feels exactly as it does without it: the base's own spring does the centering, and the
service only adds short effects on top.

**Where it stands (December 13, 2026):** built, and tested on the real base with nothing touching
the stick. Flown once, in an early form with only a few effects at a small fraction of today's
size. Not yet flown with today's 33 effects at today's sizes, and none of them is tuned yet. Expect
the effects to change as they are tuned.

## What it needs

- **Windows, Python 3.12 or newer**, and this repo. The service uses only Python's standard library
  and the dashboard's own code in this repo (its telemetry stream reader and its joystick reader),
  so nothing needs installing with pip.
- **MOZA Cockpit**, installed and running, so that MOZA's device service runs: the SDK talks to the
  base through it.
- **The AB6 base in a force feedback mode that takes the SDK's effects:** *Integrated* (what the
  author runs) or *Telemetry*, not *DirectInput*, with force feedback switched on. Keep the base's
  own **Spring** above zero: it is what centers the stick.
- **The game's telemetry stream switched on.** It is off unless the RSI Launcher was started with
  one environment variable set, and it comes with caveats worth reading first: see
  [the dashboard's README](../dashboard/README.md#optional-the-telemetry-stream). Without it the
  service waits and sends nothing.
- **Which reader reads the stream** is `stream_source` in `ffb/data/settings.json`, edited by hand:
  `own` (the default, and what a file without the key means) is the dashboard's own reader, as
  before; `sdk` reads the stream through CIG's own client, the bridge in `scsdk/`, which has to be
  built on the PC first (see [its README](../scsdk/README.md)); `both` runs the two side by side and
  logs one line comparing them each time the game exits. Any other value counts as `own`. With
  `sdk` and no working bridge the status says `no bridge` and the service waits: it never falls back
  to the other reader.

## Setup

Nothing to download. MOZA's `MOZA_SDK.dll` (Flight SDK 1.0.0.6) is in `ffb/sdk/`, pinned by size and
SHA-256 in `ffb/sdk_manifest.json`; MOZA's package carries no license text and nothing on its page
forbids passing it on (the record is `ffb/sdk/MOZA-TERMS.txt`). The service refuses to load a file
that does not match the pin.

```sh
python ffb/scffb.py sdk verify     # check the DLL against the pin (exit 4 on a mismatch)
python ffb/scffb.py sdk fetch      # download MOZA's zip again and check it against the pin
```

To have the service start by itself when you sign in to Windows, and come back within five minutes
if it ever stops, install its logon task once (`uninstall` removes it). The task starts it with
`--trace`, so each flight leaves a record in `ffb/data/trace/` for tuning the effects: one file
per game launch, named by the UTC time the game started. Files 14 days old are removed, and the
oldest first while the folder holds more than 500 MB of them. It comes
back by itself only after a sign-in: after `python ffb/scffb.py stop`, start it again with
`schtasks /Run /TN scffb`.

```sh
python ffb/scffb.py install
```

## Start, stop and status

Run every command from the repo root.

| Command | What it does |
| --- | --- |
| `python ffb/scffb.py run` | Runs the service in this window. While the game is closed it only looks for the game every ten seconds; it opens nothing. A second copy exits at once (exit 3). |
| `python ffb/scffb.py run --dry` | The same with a stand-in base: no SDK is loaded and nothing is sent to the stick. |
| `python ffb/scffb.py status` | Prints the service's state: `idle` (no game), `waiting` (and for what: the stream, the rig, the SDK file, MOZA's device service, the base, or the base's mode), `off`, `ready` (and why nothing plays: no fresh data, not seated, not the pilot (neither a pilot's seat nor a crew seat), not a spaceship, the game not in front), `active` (effects may play) or `fault`. |
| `python ffb/scffb.py stop` | Asks the running service to stop. |

Effects play only while all of these hold: the telemetry is fresh, you sit in a ship's pilot seat
or a crew seat, and the game's window is in front. Anything else stops whatever is playing at once.
The crew seat counts since Dec 14: in the Golem OX's tractor view the game reports you as crew, and
the force cut out there until then. You asked to keep it on ("i dont want it disabled via the rig
even if its automatic to help with the tractor beam id ratgher keep it on").

## Switching it on and off

The service is **on by default**. To switch it off or on:

- **In SC Dashboard:** the settings pop-up has a **Force feedback** part with Off / On, the
  service's state, and a **Strength and effects** window with an overall strength and an Off / On
  and a strength for each effect. The ship band shows an `FFB` row under LAMP while the service is
  installed. See [the dashboard's README](../dashboard/README.md#settings).
- **From a terminal:** `python ffb/scffb.py set enabled false` (or `true`).

No control on the rig switches it or mutes it: on and off is the dashboard's, or the command's.

Strengths are percentages, 0 to 100, and can only lower an effect, never raise it past its size:

```sh
python ffb/scffb.py set master 60             # every effect at 60 % of its size
python ffb/scffb.py set boost.strength 40     # one effect
python ffb/scffb.py set thrust.on false       # one effect off
```

## How strong it can get

Every number is a percent of the base's full motor torque.

- **The ceiling is 40 %** (since the evening of Dec 14, your "hard" ceiling; it was 75 %, which you
  found too intense, "it was making my desk shake too much", then 50 % for the rest of that
  afternoon). No single command, and no sum of the effects playing at once on one axis of the
  stick, can ask for more. It is checked before anything reaches MOZA's DLL, on the percent and
  again on the raw number sent (13,107 of the SDK's 32,767), so no setting and no fault in an
  effect can pass it.
- **Each effect plays at up to 30 %** (your "soft" ceiling, "30% across the board": one size for
  all, as before at 70 % and then 46.7 %), with strength and master at 100. When several play at
  once on one axis, short events come first at full size and the longer hums share what is left.
- **The base's own Spring is not touched.** The centering you feel when you let go of the stick,
  and its pull back to center, is the base's own Spring in MOZA Cockpit (75 in your preset); this
  service never changes it ("i think the spring main setting should stay constant"). The spring
  this service adds under G (`stiffness`, below) also kept its size, 16.7 %, when the ceiling went
  to 40 %. While it plays at full on an axis, the other effects on that axis share the 23.3 % left.
- **After a change of the ceiling the service sends nothing** until the bench's force check (its
  `scale` step) has passed again at the new ceiling. It passed at 50 % on Dec 14 at 5:17 PM; at
  40 % it has not run yet, so until then the service stays silent.
- **Every command ends by itself within half a second.** Continuous effects are sent again five
  times a second while they last, so if the service crashes or is killed, the stick is quiet again
  within 0.5 s. Measured on the base: with the sending program killed in the middle of a push, the
  stick was back at center 0.36 s later.
- There is no steady push in any direction: the effects are vibrations around the center, and the
  one added spring (`stiffness`) is centered where the base's own is. The service never changes a
  setting of the base or of MOZA Cockpit.

## The effects

33 effects. Each has an Off / On and a strength. `tractor` is off by default; the rest are on.
Where the game's stream says nothing about a thing (whether you are firing, or pressed a mining
module), the effect follows the rig's own buttons instead, so it assumes this repo's binding
profile.

**Flight and combat (14)**

| Effect | What you feel |
| --- | --- |
| `thrust` | A fine buzz that grows with the G load of hard maneuvering; silent in gentle flight. |
| `boost` | A rumble while you boost (harsher while the game marks the boost critical), with a kick at its start. |
| `gunfire` | A beat while the trigger is held in guns mode; faster on the trigger's second stage. |
| `hit` | A knock when the ship's hit warning lights. |
| `countermeasure` | A kick at each decoy or noise launch. |
| `missile_launch` | A kick when you launch a missile. |
| `missile_warning` | A repeating beat while the missile warning is lit. |
| `gear` | A thunk as the landing gear moves. |
| `vtol` | A thunk as the VTOL thrusters turn. |
| `touchdown` | A bump as the ship sets down, firmer for a harder landing. |
| `buffet` | A shake in fast flight through thick air: it starts near a Golem's top speed at sea level and grows with speed and air density. |
| `quantum` | A spool as a quantum jump starts, and a thump as a long one ends. |
| `stiffness` | The stick stiffens under G. Its added spring's size was measured on the base with your hand on the stick (Dec 14), so it plays now, at most 16.7 % of full torque (two thirds of the quarter it was until Dec 14). First flown on Dec 14 under the 75 % ceiling; **not flown yet at 40 %.** |
| `engines` | A shudder as the engines come on, a thunk as they go off. |

**Mining and salvage (6)**

| Effect | What you feel |
| --- | --- |
| `laser` | A hum while the mining laser fires; its pitch follows the laser power lever. |
| `module` | A zap when a mining module fires. |
| `tool_mode` | A click when you switch the laser between fracture and extraction, or the salvage field's mode. |
| `jettison` | A double thump when the cargo jettison hold goes through. |
| `beam` | A hum while salvaging: fine while scraping, coarse for a structural tool. |
| `tractor` | A thump when the tractor beam throws. Off by default. |

**Cues and the rest (13)**

| Effect | What you feel |
| --- | --- |
| `ping` | One slow pulse outward as the radar ping goes. |
| `tunnel` | A slam as a jump point takes the ship, a rolling turbulence through the tunnel, a heavy thump as it lets go. |
| `proximity` | A tick when something comes close, a harder double knock when it is very close. |
| `ground_rush` | The stick shaking hard: the ground is under two seconds away and coming fast. |
| `autopilot` | A slow swell as Autoland or docking takes over. |
| `shields` | A short fizz when the shields finish charging; a heavy triple knock if they go down. |
| `master_mode` | A whirr as the ship goes to NAV, a hard snap as it comes to SCM. |
| `power` | A deep slow swell as the power plant comes on. |
| `air_edge` | A soft bump as the ship passes through the edge of a hangar's air. |
| `liftoff` | A light release as the ship leaves the ground. |
| `boost_ready` | A double tick: the boost is full again. |
| `switch` | One light tick when the headlights or the night vision switch. |
| `fuel` | A slow triple lurch as the hydrogen falls through a quarter, and again through a tenth. |

## Where it keeps its files

`ffb/data/`, which git ignores: the settings the dashboard and `set` write, the service's status,
its logs (kept 14 days), what it learned about each ship's landing height, and the bench's records.
Nothing personal is written there.

## Credits

- **MOZA's Flight SDK 1.0.0.6** (`MOZA_SDK.dll`, by Gudsen Corporation), from
  <https://mozaracing.com/pages/sdk>, committed unchanged; what was read of its terms, and where, is
  in `ffb/sdk/MOZA-TERMS.txt`.
- **Measurements published by other projects, used as facts, with no code taken from any of them:**
  [SC FFB](https://github.com/Subs-Curated-Bindings/SC-FFB) (GPL-3.0),
  [starcitizen-moza-ffb](https://github.com/pinadesignjp/starcitizen-moza-ffb) (MIT) and
  [ACE8FFBMozaDirect](https://github.com/torobucks/ACE8FFBMozaDirect) (MIT): the SDK's units and
  scales, the effect slots that work, and the length of a safe effect. Where a number here came from
  one of them, the code's comments name it. The full scale of a force was then measured on the base
  itself.
