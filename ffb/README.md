# Force feedback for Star Citizen on a MOZA AB6

In Star Citizen an AB6 centers the stick with its own spring and does little else. This service
adds the ship: it reads the telemetry the game sends out while you fly, works out what is happening,
and plays it on the stick through MOZA's Flight SDK. Boost rumbles, guns beat, a hit knocks, the gear
thunks home, a jump point slams you in and shakes you through, and the stick stiffens as you pull G.

33 effects, each with its own on / off and strength. Your base's spring and your MOZA Cockpit
settings stay as they are: the service only adds short effects on top, and with it off the stick
feels exactly as it did before.

[![Force feedback in 25 seconds: the stick moves as the ship boosts, fires, makes a quantum jump and touches down](../videos/clips/ffb.gif)](https://www.youtube.com/watch?v=_DNRww_3WU4)

*The stick and the ship are drawings: the movement is enlarged and five times slower. The picture opens the whole video on YouTube (2:49), with sound.*

**All five videos:** 1. [Setup](https://www.youtube.com/watch?v=DOIdTk7hS5g) · 2. [SC Dashboard](https://www.youtube.com/watch?v=Yn58-8DC-t8) · 3. [SC Guide](https://www.youtube.com/watch?v=zcAihwiTEnk) · 4. [The bindings](https://www.youtube.com/watch?v=Z76Kw1O0cKo) · 5. **Force feedback** · [the playlist](https://www.youtube.com/playlist?list=PLBovFVKs1wcY)

**Contents:** [Does it work with my base?](#does-it-work-with-my-base) · [Set it up](#set-it-up) ·
[When you feel nothing](#when-you-feel-nothing) · [On, off and strength](#on-off-and-strength) ·
[How strong, and why it is safe](#how-strong-and-why-it-is-safe) · [All 33 effects](#all-33-effects) ·
[Files, updating, removing](#files-updating-removing) · [Credits](#credits)

## Does it work with my base?

| Your gear | What to expect |
| --- | --- |
| **MOZA AB6** | Tested. One base, mine (firmware 1.1.6.2), flown on it since December 2026. |
| **MOZA AB9** | Reported to work: two players on Reddit told me it plays on theirs. I have no AB9 to test on. It starts at half strength there: see [below](#on-an-ab9), for its buttons too. |
| **Another MOZA flight base** | Not tested. The service opens the first MOZA flight base the SDK lists, so it may well play on one. A stronger base pushes harder: start with `set master 20`. |
| **Another maker's base** | No. The effects go through MOZA's SDK. |
| **Another grip, or your own bindings** | 24 effects come from the game's telemetry and don't care. The other nine follow buttons, because the game does not say when you fire or press a mining module. The service takes yours from the bindings the game saves: on the base's grip, on a MOZA MTQ throttle, and on up to two more sticks or throttles of any make. I have only a MOZA stick and throttle, so any other make is tried with a stand-in alone. `python ffb/scffb.py buttons` [lists them](#which-button-plays-what). |

**You don't need a MOZA MTQ throttle.** Without one, the mining laser's hum keeps one pitch, and in a turret's
view the mining and salvage effects stay silent. In [my binding profile](../README.md#the-binding-profile) the
jettison thump and the hum of the left and right salvage beams follow its buttons, so they never play then.
Everything else plays, and you can plug the throttle in or out at any time.

It works in ships, from a pilot's or a crew seat: not on foot and not in ground vehicles.

### On an AB9

The service is made for the AB6, and its sizes are what feels right to me on that base.

- **It starts at half strength.** Every strength is a percentage of the base's own torque, and the AB9 has more of
  it, so the same setting pushes harder. Both players had to go lower than on an AB6. So on an AB9 the overall strength
  is 50, not 100, until you set one yourself: `python ffb/scffb.py set master N` (0 to 100), or *Overall strength* in
  [the dashboard](#on-off-and-strength). Once you set it, your number counts, 100 too. Deleting `ffb/data/settings.json`
  brings the 50 back, and every other setting to its default. A PC that has ever had an AB9 starts at 50 on an AB6 too.
  **Did you change any force feedback setting before December 29, 2026?** Then set the strength once: the settings file
  of that time may hold 100 without your asking.
- **24 of the 33 effects** come from the game's telemetry and need no button.
- **The other nine follow buttons:** guns, missile launch, radar ping, and the mining and salvage ones. Since
  December 29, 2026 the service reads an AB9's buttons too, and looks up in your own bindings which one fires, launches or
  mines. I could only try that with a stand-in for the base: nobody with an AB9 has reported on it yet.
- **Quit the game once** after you change a binding. That is when the game has saved it for certain, and until it
  has saved your bindings once, those nine stay silent on an AB9.

**You fly it on an AB9, or on another base?** [Tell me about it](https://github.com/bshehram/starcitizen-moza-hotas/issues/new?template=hardware.yml):
which strength felt right, what you felt and what stayed silent, and what `python ffb/scffb.py buttons` prints.

### Which button plays what

`python ffb/scffb.py buttons` prints the base it found, a line for each other stick or throttle it follows, then a
line for each thing the nine effects follow: your button, whether it is your binding or the game's own, and
`followed`, or why it is not. It only reads, sends nothing to the base, and works while the service runs. It shows
device ids and button numbers, nothing about you.

**Buttons on a throttle or a second stick** are followed too: the MOZA MTQ, and up to two more devices, the two with
the lowest joystick numbers in your bindings that have one of these buttons. Each gets a line of its own, with that
number:

| It says | What it means |
| --- | --- |
| `Joystick 2 (...): found, every button read` or `the buttons bound on it read` | The service reads it. |
| `Joystick 2 (...): seen and not read`, and why | It is plugged in, and the service can't read its buttons. |
| `Joystick 2 (...): not found` | It is not plugged in, or reports itself under another id now. The service looks for it again every 10 seconds. |
| `not on this device: buttons 40, 41` | Your bindings name these buttons, and the device says it has none of that number. |

And for each thing the effects follow:

| It says | What it means |
| --- | --- |
| `followed` | The effect plays from this button. |
| `not on a stick` | Nothing on a stick or throttle does this in your bindings. |
| `another device` | It is on a stick or throttle that this service does not follow: a third one, or one your bindings give no id. |
| `device not read` | It is on a stick or throttle that was not found or can't be read: its own line says which. |
| `no such button` | The device is read, and has no button of that number. |
| `not a button` | It is on a hat, an axis, or two inputs together. The service follows plain buttons only. |
| `two devices of one id` | You have two of the same device, and nothing says which of them it is. |

The mining laser, the salvage beams and the jettison also follow how you bound them, as the game does: a beam on
`press` hums from one press to the next, a beam on `hold` while you hold the button.

When you load another profile in the game, the service follows it within seconds. With no saved bindings to
read, an AB6 gets the buttons of [my binding profile](../README.md#the-binding-profile).

### Naming a button yourself

You can tell the service which button an effect follows, one thing at a time. Do it when the printout above says
`followed` and you feel nothing, when you want an effect on another button, or when you want it on none:

```powershell
python ffb/scffb.py set buttons.guns1 base:3            # guns, group 1: button 3 of the base's grip
python ffb/scffb.py set buttons.module js2:14,js2:15    # mining modules: buttons 14 and 15 of joystick 2
python ffb/scffb.py set buttons.ping none               # radar ping: no button
python ffb/scffb.py set buttons.guns1 auto              # back to the game's bindings
```

- **`base`** is the base that is found, **`mtq`** a MOZA MTQ throttle, and **`js2`** joystick 2: the number the game shows,
  and the printout too.
- `base` and `mtq` work with no saved bindings. `js2` needs them, because they say which device joystick 2 is.
- A device you name counts as one of the two more that are followed, and the lowest joystick numbers still come first.
- It changes only what the force feedback follows, never what the button does in the game.

| Name | What it is |
| --- | --- |
| `guns1`, `guns2` | Guns, group 1 and group 2 |
| `missile`, `mode_toggle` | Missile launch, missile mode |
| `laser`, `laser_type` | Mining laser, its type |
| `module`, `jettison` | Mining modules, jettison cargo |
| `focused`, `left`, `right` | The salvage beams |
| `disintegrate`, `fracture`, `structural`, `salvage_modifier` | Salvage: disintegrate, fracture, field type, modifier |
| `tractor` | Tractor beam throw |
| `ping` | Radar ping |

The mining laser, the salvage beams, disintegrate, fracture, the jettison and the ping take one button each; the others up
to eight, joined by commas. The printout then shows `your setting` for that line, and `off by your setting` for `none`. `setting not followed` means that
your setting comes to nothing: there is no joystick of that number in your saved bindings, or the service cannot follow it.

## Set it up

The quick way is `Install.cmd`: [the front page's quick start](../README.md#quick-start). The steps below are the
same thing by hand.

After the quick way, only steps 2 and 3 are still yours. Good to know then:

- The repo's folder, where you type the commands of this guide, is `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`.
- It leaves the strength at its full size (on an AB9, [at half](#on-an-ab9)). To start low:
  `python ffb/scffb.py set master 50`.
- To try it without force first (step 6), stop the running service: `python ffb/scffb.py stop`.
- If you said no to starting it at sign-in, start it yourself: *Start force feedback* in the Start menu, under
  *SC MOZA*.

About half an hour, most of it installers. Commands are for PowerShell.

1. **The repo and Python.** Follow [the first step of the manual way](../README.md#first-the-repo-for-everything-but-the-bare-profile):
   Python 3.12 or newer, and this repo cloned as the game's `mappings` folder. The service itself needs no Python packages. Run every command from the repo's folder.
   If the repo is anywhere else, run `setx SCDASH_LIVE "<your LIVE folder>"` once and open a new PowerShell, or the service can't find the game. (The `live` setting in
   `dashboard/data/config.json` does the same, and is taken within ten seconds, without a restart.)

2. **MOZA Cockpit.** Have it installed and running, with the base connected. On the AB6, set the
   force feedback mode to **Integrated** (*Telemetry* works too, *DirectInput* does not), leave force
   feedback switched on, and keep **Spring** above zero, since that is what centers the stick.
   [My own preset](../cockpit/README.md) is in the repo if you want a starting point.

3. **The game's telemetry.** In Star Citizen (5.0 or newer): *Options → Comms, FOIP, VR & Head
   Tracking → Game Telemetry* → **Yes**. Leave *Game Telemetry Actions* off, nothing here uses it.
   Then close the game.

4. **The telemetry bridge.** A small program on Cloud Imperium Games' own SDK that reads that
   telemetry. You build it once, from source, with the game closed. It needs Rust, Microsoft's C++
   build tools and `protoc`; [how to get them](../scsdk/README.md#build-the-bridge) is three
   commands. Then:

   ```powershell
   python tools/scsdk.py build
   python tools/scsdk.py check     # should end with "bridge: built"
   ```

5. **MOZA's SDK.** Nothing to do: the one file it needs, `MOZA_SDK.dll`, is in `ffb/sdk/`, and the
   service refuses to load it if it is not the exact file the repo pins. To check it yourself:

   ```powershell
   python ffb/scffb.py sdk verify
   ```

6. **Try it without force.** This runs everything but sends nothing to the stick. Leave it running,
   start the game, sit in a ship, and ask it how it is doing from a second PowerShell window:

   ```powershell
   python ffb/scffb.py run --dry
   python ffb/scffb.py status       # in the second window: "Effects would play now" once you sit in a ship
   python ffb/scffb.py stop
   ```

7. **Fly with it.** Hold the stick, and start low if you like:

   ```powershell
   python ffb/scffb.py set master 50
   python ffb/scffb.py run
   ```

   It says in two lines that it runs, then stays quiet. Ctrl+C, or `stop` in another window, ends it. Boost, or lower the
   gear: you should feel it. `set master 100` gives the full size.

8. **Start it by itself.** Once you like it:

   ```powershell
   python ffb/scffb.py install      # start it at every Windows sign-in
   schtasks /Run /TN scffb          # start it now, without signing out
   ```

   It then waits quietly until the game runs, and comes back within five minutes if it ever stops.
   After a `stop` it stays stopped until your next sign-in or that `schtasks` line.

## When you feel nothing

`python ffb/scffb.py status` says in a sentence what the service is doing, and below it what is missing and
what to do. The words in brackets at the end of that sentence are the ones in this table:

| `state` | `why` | What it means | What to do |
| --- | --- | --- | --- |
| *(no service is running)* | | It is not started. | `run`, or `schtasks /Run /TN scffb` once it is installed. |
| `idle` | | The game is not running. | Start the game. |
| `waiting` | `stream` | No telemetry from the game. A third word in the brackets says why: | |
| | with `no bridge` | The bridge is not built, failed its check, or keeps exiting. | Step 4. |
| | with `no game folder` | The game's folder was not found. | Step 1's last line. |
| | with `off in game` | *Game Telemetry* is off. | Step 3. |
| | with `refused` | The game refused the passphrase, or none was found. | Check that *Game Telemetry* is on (step 3), then restart the game. If it stays, set it to No and back to Yes. |
| | with no third word | Nothing is sent yet, which is normal in the menus. | Wait until you are in the game world. |
| `waiting` | `rig` | Windows' game controllers could not be read. | It tries again every ten seconds. If it stays, restart the PC. |
| `waiting` | `cockpit` | MOZA's device service is not running. | Start MOZA Cockpit. |
| `waiting` | `base` | MOZA's SDK lists no flight base, or it could not be opened. | Check the base in MOZA Cockpit, and that no other force feedback program holds it. |
| `waiting` | `base mode` | The base takes no effects in this mode. | Step 2: Integrated, with force feedback on. |
| `waiting` | `sdk file` | `ffb/sdk/MOZA_SDK.dll` is missing. | `python ffb/scffb.py sdk fetch` |
| `ready` | `not seated`, `not pilot`, `not a spaceship` | You are not in a ship's pilot or crew seat. | Take a seat. |
| `ready` | `game not in front` | Another window has the focus. | Click the game. |
| `ready` | `no fresh data` | The telemetry has stopped. | Usually passes. If not, restart the game. |
| `active` | | Effects may play now. | Turn the overall strength up: `python ffb/scffb.py set master 100` (0 to 100; 100 is the full size). Then check that the effect itself is on: [On, off and strength](#on-off-and-strength). |
| `off` | | You switched it off. | `python ffb/scffb.py set enabled true` |
| `off` | the sentence says that the settings file could not be read | Its settings file cannot be read, so it stays off. | Delete `ffb/data/settings.json`: the default settings come back, switched on. |
| `fault` | `base faults`, `sdk file changed` | It stopped itself. | `set enabled false`, wait a few seconds, `set enabled true`. For the file, first `sdk verify` and `sdk fetch`. |

`status --json` prints every reading. When only the guns, the missile launch, the ping or the mining and salvage
effects are missing, `python ffb/scffb.py buttons` says [why](#which-button-plays-what).

With SC Dashboard running, the same answer stands in its ship band, on the `FFB` row. The service's
log is in `ffb/data/log/`.

## On, off and strength

It is on by default. Switch it and set it in either place; a change is taken within two seconds,
also while you fly.

- **In [SC Dashboard](../dashboard/README.md#optional-force-feedback):** the gear, then *Force
  feedback*: Off / On, and *Strength and effects* for the overall strength and each effect.
- **From a terminal:**

  ```powershell
  python ffb/scffb.py set enabled false         # off (true: on)
  python ffb/scffb.py set master 60             # everything at 60 % of its size
  python ffb/scffb.py set boost.strength 40     # one effect
  python ffb/scffb.py set thrust.on false       # one effect off
  ```

Strengths run from 0 to 100 and can only make an effect smaller than its built-in size, never larger.

## How strong, and why it is safe

Every number here is a percentage of the base's full motor torque.

- **30 % is the ceiling.** No single effect, and no sum of effects playing at once on one axis, can
  ask for more. It is checked twice before anything reaches MOZA's DLL, and no setting can raise it.
- **Each effect plays at up to 20 %.** When several play at once, the short ones (a hit, a launch)
  come first at full size and the long hums share what is left.
- **Everything ends by itself.** Each command lasts half a second at most and is sent again only
  while the effect goes on. If the service crashes, the stick is quiet half a second later. I tested
  that by killing it in the middle of a push: the stick was back at center after 0.36 seconds.
- **There is no steady push.** The effects are vibrations around the center. The one added spring,
  which stiffens the stick under G, is centered where the base's own is and goes to about 11 % at most.
- **It writes nothing to the base's settings** or to MOZA Cockpit. The feel you get when you let go
  of the stick is your base's own.
- **It stops when you leave.** Effects play only with fresh telemetry, you in a ship's seat and the
  game's window in front. Anything else stops whatever is playing at once.

I settled on those sizes by flying: at 70 % of the base's torque an effect shook the whole desk, at
10 % I hardly felt it. They are my taste on one base; `master` is there for yours.

## All 33 effects

All are on but `tractor`. **Button** marks the nine that follow [your buttons](#which-button-plays-what)
instead of the game's telemetry.

**Flight and combat**

| Effect | What you feel | |
| --- | --- | --- |
| `thrust` | A fine buzz that grows with the G of hard maneuvering; silent in gentle flight. | |
| `stiffness` | The stick stiffens under G. | |
| `boost` | A kick, then a rumble while you boost; harsher while the game marks the boost critical. | |
| `boost_ready` | A double tick: the boost is full again. | |
| `buffet` | A shake in fast flight through thick air, more with speed and air density. | |
| `gunfire` | A beat while the trigger is held in guns mode; faster on its second stage. | Button |
| `missile_launch` | A kick when you launch a missile. | Button |
| `countermeasure` | A kick at each decoy or noise launch. | |
| `hit` | A knock when the ship's hit warning lights. | |
| `shields` | A short fizz when the shields finish charging; a heavy triple knock if they go down. | |
| `missile_warning` | A repeating beat while the missile warning is lit. | |
| `proximity` | A tick when something comes close, a harder double knock when it is very close. | |
| `ground_rush` | The stick shaking hard: the ground is under two seconds away and coming fast. | |

**Take-off, landing and travel**

| Effect | What you feel | |
| --- | --- | --- |
| `engines` | A shudder as the engines come on, a thunk as they go off. | |
| `power` | A deep slow swell as the power plant comes on. | |
| `liftoff` | A light release as the ship leaves the ground. | |
| `gear` | A thunk as the landing gear moves. | |
| `vtol` | A thunk as the VTOL thrusters turn. | |
| `air_edge` | A soft bump as the ship passes through the edge of a hangar's air. | |
| `autopilot` | A slow swell as Autoland or docking takes over. | |
| `touchdown` | A bump as the ship sets down, firmer for a harder landing. | |
| `master_mode` | A whirr as the ship goes to NAV, a hard snap as it comes to SCM. | |
| `quantum` | A spool as a quantum jump starts, and a thump as a long one ends. | |
| `tunnel` | A slam as a jump point takes the ship, rolling turbulence through the tunnel, a heavy thump as it lets go. | |
| `fuel` | A slow triple lurch as the hydrogen falls through a quarter, and again through a tenth. | |
| `ping` | One slow pulse as the radar ping goes out. | Button |
| `switch` | One light tick when the headlights or the night vision switch. | |

**Mining and salvage**

| Effect | What you feel | |
| --- | --- | --- |
| `laser` | A hum while the mining laser fires; its pitch follows the laser power lever. It ends when you stop the laser, or when the rock breaks close enough to touch your shields. | Button |
| `module` | A zap when a mining module fires. | Button |
| `tool_mode` | A click when you switch the laser between fracture and extraction, or the salvage field's mode. | Button |
| `jettison` | A double thump when the cargo jettison goes through. | Button |
| `beam` | A hum while salvaging: fine while scraping, coarse for a structural tool. | Button |
| `tractor` | A thump when the tractor beam throws. Off by default: not tried in a ship yet. | Button |

**What to expect of them.** Each was played on the real base before I flew with it. They are not
tuned one by one, and not every one is confirmed in play yet. The mining hum goes by the trigger, since
the game does not say when the laser fires, so it can run on after a rock that breaks far away;
pressing the trigger or changing the mode ends it.

## Files, updating, removing

- **Files:** all in `ffb/data/`, which git ignores: your settings, the status, the logs (kept 14
  days), and with the sign-in task a record of each flight in `ffb/data/trace/` (at most 500 MB, the
  oldest go first) that I tune the effects from. Nothing personal is in them, and nothing is sent anywhere.
- **Updating:** set up with `Install.cmd`, download the ZIP again and double-click the new one: it does all of
  this. By hand: `git pull`, then `python tools/scsdk.py check`; if it says the bridge is not built or
  not the recorded one, build it again. Then `python ffb/scffb.py stop` and start it again.
- **After a game patch:** if the status says `no bridge` or stays on `stream`, see
  [after a game patch](../scsdk/README.md#after-a-game-patch).
- **Removing:** set up with `Install.cmd`, open *Setup* in the Start menu, under *SC MOZA*, and choose *Change*
  (this part alone) or *Remove*. By hand: `python ffb/scffb.py uninstall` removes the sign-in task, `stop` ends the
  service. Nothing is left on the base.

## Credits

- **MOZA's Flight SDK 1.0.0.6** (`MOZA_SDK.dll`, by Gudsen Corporation), from
  <https://mozaracing.com/pages/sdk>, committed unchanged. MOZA's package carries no license text;
  what was read of its terms, and where, is in `ffb/sdk/MOZA-TERMS.txt`. `python ffb/scffb.py sdk
  fetch` downloads it from MOZA again and checks it.
- **Cloud Imperium Games' Star Citizen SDK**, which the bridge is built on: [its license and what is
  whose](../scsdk/README.md#whose-files-these-are-and-under-which-license).
- **Measurements published by other projects, used as facts, with no code taken from any of them:**
  [SC FFB](https://github.com/Subs-Curated-Bindings/SC-FFB) (GPL-3.0),
  [starcitizen-moza-ffb](https://github.com/pinadesignjp/starcitizen-moza-ffb) (MIT) and
  [ACE8FFBMozaDirect](https://github.com/torobucks/ACE8FFBMozaDirect) (MIT): the SDK's units and
  scales, the effect slots that work, and the length of a safe effect. The full scale of a force was
  then measured on the base itself. If my service doesn't suit your gear, look at theirs.

Not made by, endorsed by or affiliated with MOZA or Cloud Imperium Games.
