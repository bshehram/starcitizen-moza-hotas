# Star Citizen on a MOZA rig: force feedback, a side-screen dashboard, a player's guide and the bindings

[![Star Citizen](https://img.shields.io/badge/Star_Citizen-Alpha_5.0-1f6fb2)](https://robertsspaceindustries.com/)
[![Force feedback](https://img.shields.io/badge/force_feedback-33_effects_on_the_AB6-e4572e)](ffb/README.md)
[![Dashboard](https://img.shields.io/badge/dashboard-any_Star_Citizen_player-brightgreen)](dashboard/README.md)
[![Bindings](https://img.shields.io/badge/bindings-124_%2B_16_clears_%2B_4_pad-informational)](MOZA.xml)
[![Devices](https://img.shields.io/badge/devices-MHG_%C2%B7_AB6_%C2%B7_MTQ-orange)](#requirements)
[![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)](#requirements)
[![License: MIT](https://img.shields.io/badge/license-MIT-success)](LICENSE)

This started as my binding profile. It is now everything I fly Star Citizen with: **working force
feedback on a MOZA AB6**, a **dashboard for the second monitor** that follows what I'm doing, a
**guide to the game built from the game's own files**, and the documented profile for my MOZA
stick and throttle. Take the parts you want: each one works without the others, except where the
table says so.

| | What it is | What you need |
| --- | --- | --- |
| 🎮 **[Force feedback](#force-feedback)** | 33 effects on the stick: boost, gunfire, hits, gear, touchdown, quantum, jump tunnels, G load, the mining laser and more | A MOZA AB6 base (the only one it is tested on) and, for now, a MOZA MTQ throttle beside it (a fix is on the way), Windows, Python, MOZA Cockpit, the game's telemetry switched on, and a small [bridge program](scsdk/README.md) you build once |
| 🖥️ **[SC Dashboard](#sc-dashboard)** | A second-monitor page that switches views by itself as you travel, mine, fight, haul or refine | Windows and Python. **No MOZA hardware** |
| 📖 **[SC Guide](#sc-guide)** | Ships, weapons, armor, blueprints, missions and places, read from your own installed game | Windows, Python and the game. **No MOZA hardware** |
| 🕹️ **[The binding profile](#requirements)** | Every control of an MHG grip, AB6 base and MTQ throttle, for flight, combat, mining and salvage, with printable [reference cards](#reference-cards) | That exact MOZA rig. All you need for it is [`MOZA.xml`](MOZA.xml): see [Installing](#installing) |

## Force feedback

On its own, in Star Citizen, the AB6 centers the stick with its spring and does little else. This
service reads the game's own telemetry while you fly, works out what is happening to the ship, and
plays it on the stick through MOZA's Flight SDK.

- **Flight:** a buzz that builds with G, a rumble in boost, the stick stiffening in hard turns, a
  shake in fast flight through thick air, a thunk as the gear moves, a bump at touchdown.
- **Combat:** a beat while the guns fire, a knock when you are hit, a kick at each missile and
  countermeasure, a warning beat while a missile is on you, a heavy knock when the shields go down.
- **Travel:** the quantum drive's spool and thump, and a jump point's slam, turbulence and exit.
- **Mining and salvage:** a hum that follows the laser's power, a zap as a module fires, the scraping beam.

Every effect has its own on / off and strength, in the dashboard or from a command. No effect, and
no sum of effects, can ask for more than 30 % of the base's torque, and each command ends by itself
within half a second, so a crash can't leave the stick pushing. Your base's own spring and MOZA
Cockpit settings are never changed.

It is tested on one base, the AB6, and flown on mine. A few effects follow the rig's own buttons
(gunfire is one), so those assume the binding profile here. **Set-up, all 33 effects and the
limits: [`ffb/`](ffb/README.md).**

## SC Guide

A guide to the whole game, built on your PC from the game you have installed, so it matches your
patch: ships and components, weapons, armor, blueprints and what they need, missions and what they
give, loot, reputation and places. It opens in a window of its own and also keeps a player's
record: journal, plans, ships and what is stored where. None of the game's data is in this repo;
you build it with the game closed, and what changed after a patch gets a page of its own. The
commands are in [`tools/`](tools/README.md).

**Folder docs:** [`ffb/`](ffb/README.md) · [`dashboard/`](dashboard/README.md) ·
[`tools/`](tools/README.md) · [`cards/`](cards/README.md) · [`diagrams/`](diagrams/README.md) ·
[`reference/`](reference/README.md) · [`cockpit/`](cockpit/README.md) ·
[`scsdk/`](scsdk/README.md) · [`prompts/`](prompts/README.md)

---

## Requirements

The binding profile is tuned to one specific rig. To **use it as-is** you need:

| | Requirement | Why |
| --- | --- | --- |
| 🪟 | **Windows** | Star Citizen is Windows-only, and the profile binds devices by their **DirectInput GUIDs**. No macOS/Linux. |
| 🕹️ | **MOZA MHG grip + MOZA AB6 FFB base + MOZA MTQ Throttle Panel** | Every binding maps to these exact devices. On different hardware the device GUIDs won't match and the bindings land nowhere. |
| 🚀 | **Star Citizen** (validated against **Alpha 5.0**, build `5.0.205.51942`) | Action names (`v_*`) are CIG's; a major patch can rename or remove some. |
| ⚙️ | **MOZA Cockpit** configurator | A few device-side settings are assumed: the MTQ's throttle lever calibrated **between its two detents** with the throttle detent mode set to **Disabled** (so the forward throttle reads zero with the lever resting in the idle detent and full at the forward detent; nothing is bound outside them), the MTQ **Flaps and Speedbrake levers set to output their axis**, and the MHG's top **mini-stick in Button Mapping mode** with *Press stick to switch mode* off (so it emits buttons 25–29). The MHG and MTQ have no presets in current MOZA Cockpit, so re-check these after a MOZA update. |

> **Don't have this exact rig?** You can still read the bindings as a starting point and rebind
> to your own devices, but the GUIDs in [`MOZA.xml`](MOZA.xml) are MOZA-specific, so it won't
> load cleanly onto other hardware without editing.

Regenerating the docs and cards (not needed just to *use* the profile) takes Python 3 on
Windows, macOS or Linux (`python -m pip install -r tools/requirements.txt`), plus Chrome, Edge
or Chromium for the cards. The action catalog and the game-data check also need the game
installed. No internet access is needed. See [`tools/`](tools/README.md).

SC Dashboard has requirements of its own (Windows and Python 3.12 or newer; no MOZA hardware):
see [its section](#sc-dashboard).

---

## Installing

Star Citizen loads control profiles from:

```
…\StarCitizen\LIVE\user\client\0\controls\mappings\
```

The game does **not** load profiles automatically — you apply them yourself (see below).

**Option A — just the file (minimal).** Copy [`MOZA.xml`](MOZA.xml) into that folder. That's it.

**Option B — the whole repo as your mappings folder (what I do).** Clone this repo *into* the
mappings folder. The diagrams, cards, and tools come along harmlessly, because the game only
picks up control-profile `.xml` files, and I get the reference material right where I fly. One
caution: the game lists profile files it finds in **subfolders too**, so keep `MOZA.xml` the only
profile in the tree. A backup copy named `something.xml` in any subfolder shows up in the game's
profile menu as a second "MOZA (1)":

```powershell
cd "…\StarCitizen\LIVE\user\client\0\controls\mappings\"
git clone https://github.com/bshehram/starcitizen-moza-hotas.git
# then copy starcitizen-moza-hotas\MOZA.xml up one level, or clone with the repo contents at the mappings root
```

**Then load it in-game**, either way:

- **Options → Keybindings → Control Profiles → Load**: in the dialog, set the GamePad row to the
  controller, listed as `1: N/A`. It starts on None, which leaves the controller's tractor-beam
  bindings out. Or
- open the console (`` ` ``) and run `pp_rebindkeys MOZA.xml` (the file name, no path).

> **Tip:** save your profile under a custom name before loading it, so a game patch that resets
> defaults can't overwrite your work.

---

## Hardware

| Game device | Physical hardware | Buttons | Axes |
| --- | --- | --- | --- |
| `js1` | **MOZA MHG** grip on **MOZA AB6 FFB** base (one DirectInput device) | grip 1–29, base 49–62 | roll / pitch / yaw twist + 2 lever axes |
| `js2` | **MOZA MTQ** Throttle Panel | 1–65 | throttle + camera mini-stick + 2 side sliders |

The MHG grip and the AB6 base report as **one** DirectInput device (`js1`): grip buttons are
1–29, the base's buttons continue at 49–62 (there's a 30–48 gap with no physical buttons). The
MTQ throttle is a **separate** device (`js2`). The full physical-control → button-number maps
live in [`diagrams/`](diagrams/README.md).

Product GUIDs as written in the profile:

- `js1` → `MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}`
- `js2` → `MOZA MTQ Throttle Panel  {1101346E-0000-0000-0000-504944564944}`

> **⚑ Ships only, by design.** On foot and in ground vehicles I play on an Xbox controller, so
> this profile binds only ship/seat contexts on the rig — there are no on-foot (`player` /
> `spectator`) or ground-vehicle bindings on the rig. The few entries in those maps are *clears*: they remove stock joystick
> defaults that the game would otherwise leave live on the stick underneath this profile. One
> exception, a trial since December 5: three of the game's on-foot tractor-beam actions are bound
> for the Golem OX's vehicle tractor beam, on buttons that do nothing else in salvage mode.
> The Xbox controller runs on the game's stock layout, with one exception, a trial since
> December 14: a small block of controller bindings for the hand-held tractor beam (the MaxLift,
> the multi-tool's tractor head), in the same tractor-beam map of `MOZA.xml`, and since
> December 15 Interaction Mode moved from RB to Y, so that RB carries the beam's push alone. Since
> December 24 there is a second small block, for the hand mining tool: the gather beam on LT
> (loaded that evening, working on foot).

> **⚠ Device-instance fragility.** `js1`/`js2` are assigned by the order the game enumerates USB
> devices. If Windows re-enumerates them (port change, hub, reconnect order) the two sticks can
> **swap**, and every binding points at the wrong device. If that happens, re-plug in the
> original order, or swap the `instance="1"`/`instance="2"` Product lines in the XML.

---

## Reference cards

Printable US-Letter cheat sheets (one per device), generated from the manufacturer diagrams.
Full detail and how to print in [`cards/`](cards/README.md).

| `js1` — MHG grip + AB6 base | `js2` — MTQ throttle |
| --- | --- |
| ![MHG + AB6 card](cards/MOZA_MHG_AB6_ref.png) | ![MTQ card](cards/MOZA_MTQ_ref.png) |

---

## SC Dashboard

**SC Dashboard** is a page for a second monitor that keeps up with Star Citizen while you play. It
follows the game's own log file, works out what you are doing (at the main menu, in quantum
travel, mining, at a refinery, in a fight, on a contract) and shows the view that fits the moment,
with the alerts that need you, your timers, and the numbers for the job in hand. It only reads:
it sends nothing to the game and changes nothing in it, it listens on your own PC alone
(127.0.0.1), and nothing goes online. The game's log is all it needs; the ship band, the rig
reader and the Claude terminal are optional extras. It runs on Windows with Python, MOZA rig or not.

<table>
<tr>
<td><a href="dashboard/screenshots/hero-mining-portrait.png"><img src="dashboard/screenshots/hero-mining-portrait.png" width="360" alt="SC Dashboard in portrait: the Mining view with the ship band and the Claude panel"></a></td>
<td><a href="dashboard/screenshots/hero-mining-landscape.png"><img src="dashboard/screenshots/hero-mining-landscape.png" width="560" alt="SC Dashboard in landscape: the Mining view with the Claude panel in a column at the right"></a></td>
</tr>
</table>

*Mining, from a real session with an example plan. The ship band (optional telemetry), its MODE
word and the Claude panel are staged.*

<table>
<tr>
<td><a href="dashboard/screenshots/view-travel-portrait.png"><img src="dashboard/screenshots/view-travel-portrait.png" width="240" alt="The Travel view during a quantum jump"></a></td>
<td><a href="dashboard/screenshots/view-now-portrait.png"><img src="dashboard/screenshots/view-now-portrait.png" width="240" alt="The Now view: the plan's next step and a timer"></a></td>
<td><a href="dashboard/screenshots/view-combat-portrait.png"><img src="dashboard/screenshots/view-combat-portrait.png" width="240" alt="The Combat view with a contract"></a></td>
<td><a href="dashboard/screenshots/rig-reference-portrait.png"><img src="dashboard/screenshots/rig-reference-portrait.png" width="240" alt="The rig reference: the MOZA grip's diagram beside its list of controls"></a></td>
</tr>
<tr>
<td>Travel</td>
<td>Now</td>
<td>Combat</td>
<td>Rig reference</td>
</tr>
</table>

### What it shows

One view at a time, under a status strip (the time, the game's state, the joystick check, where
you are, your ship) and the alerts. These twelve views choose themselves from what the log says,
and each can also be picked by hand:

- **Preflight**, at the main menu: the joystick check, PASS or FAIL, with the devices the game found.
- **Travel**, during a quantum jump: the destination, the time since the target was set, and the
  legs of your plan's run.
- **Mining**, at a mining spot or in a mining ship: the ores you picked (or the place's rarest),
  each with its best spots and the mining modules to fit, and the scan readings to look for.
- **Salvage**, at a salvage spot or in a salvage ship: the scan readings for hull pieces, scrap
  fields and derelicts.
- **Combat**, on a combat contract: the objective, what the game's records say to expect there
  (waves, people, whether the site is indoors), the tally of the fight, and your ship's stock
  weapons.
- **Cargo**, on a hauling or courier contract, or after a commodity buy: the stop in hand, every
  stop by place against your ship's cargo grid, and the prices of the goods you picked.
- **Mission**, on any other contract: its objectives, and where the current one sends you.
- **Contracts**, when you hold two or more contracts of different kinds: every contract, the one
  the dashboard follows, and what each wants next. Pin one to have the dashboard follow it.
- **Refinery**, at a station with a refinery, after you mined: your refinery orders and their
  countdowns.
- **Selling**, after a sale, or where your plan sells: what you sold there, and the prices.
- **Now**, everywhere else: your plan's next step or where you are, your latest contract, the
  soonest timer, and a line each for the blueprints you picked and an injury.
- **Idle**, with no game running: your last session, the last balance and ship the dashboard
  knew (with the session recorder), and where each ship of my fleet was last seen.

Two more are picked by hand only, from the menu button or the strip:

- **Crafting**: a card for each blueprint you picked, with what it needs, where its ores are found,
  which contracts hand it out, and two buttons, *Pick its ores* and *Start a timer*.
- **The rig reference and Find**: my MOZA rig, control by control, beside the manufacturer's
  diagrams; and every action the installed game lists, bound or not, with its default binding.

Around the views:

- **Alerts and timers.** Alerts run across the top: a missing joystick, downed or dead, a crime, a
  contract failed, a finished refinery order, a blueprint or pay received, low oxygen, health or
  fuel and an incoming missile (with the game's telemetry on), and others. Each has a small x
  that hides it until it changes. Timers are your plan's, and quick timers you add from the menu
  (5 to 120 minutes).
- **Your picks.** No plan file is needed: you pick what you are after, and the views follow it.
  Ores (up to six, each with a lowest quality) and a place, in the ore table: Mining shows them as
  cards with their best spots and a MODULES line (the mining modules to fit, and what to change to
  when a rock reads impossible). Contract families (up to six, each with a hardest tier) in the
  contract table, with each family's pay ("est." where it is an estimate) and a *Solo* filter:
  Combat shows them as cards while you hold no contract. Goods in the goods table: Cargo shows
  their buy and sell prices. Blueprints (up to four) in the blueprint table: the Crafting view
  shows them. The menu button's desk panel lists every pick, with the way to its table.
- **The ship band (optional):** fuel, speed, gear, power, countermeasures and your aUEC balance,
  from the game's local telemetry stream, with a MODE cell for the ship's mode.
- **The Claude terminal (optional):** Claude Code in a panel beside the views.

### What you need

- **Windows 11** (Windows 10 has not been tried) and **Star Citizen**, started once so that its
  `LIVE` folder holds a `Game.log`.
- **Python 3.12 or newer**, from python.org, and the two packages in `tools/requirements.txt`.
- **Microsoft Edge** (it comes with Windows) or **Google Chrome**: the dashboard's window is one of
  them in app mode, and any browser tab can show the page too.
- No MOZA hardware and no second monitor: without one, the window opens on your main screen.

### Install

From a fresh clone (the full steps, with a check for each, are in
[the dashboard's README](dashboard/README.md#install)):

1. Install Python 3.12 or newer from [python.org](https://www.python.org/downloads/), with
   **Add python.exe to PATH** ticked.
2. Clone the repo anywhere:
   `git clone https://github.com/bshehram/starcitizen-moza-hotas.git`
3. From the repo's root folder: `python -m pip install -r tools/requirements.txt`
4. Unless the repo *is* the game's `controls\mappings` folder (Option B above, cloned with its
   contents at the mappings root), tell the dashboard where the game is: make the folder
   `dashboard/data` (a fresh clone has none: `New-Item -ItemType Directory -Force dashboard\data`),
   copy `dashboard/config.example.json` into it as `config.json`, and set `"live"` there to the
   game's `LIVE` folder, for example `"C:/Program Files/Roberts Space Industries/StarCitizen/LIVE"`.
5. `python dashboard/scdash.py shortcut --desktop`, then open the **SC Dashboard** shortcut on your
   Desktop: it starts the dashboard and opens its window.
6. Optional: `python dashboard/scdash.py install` starts it each time you sign in to Windows, and
   `"with_game": "side"` in the `"window"` block of `dashboard/data/config.json` (made as in step
   4) opens the window
   on your side monitor when the game starts (change the value inside the block the file already
   has; a second `"window"` block makes the settings pop-up refuse to save), then
   `python dashboard/scdash.py stop` and `start`.

### Use it

- **Start it** with the **SC Dashboard** shortcut, or with `python dashboard/scdash.py start` and
  then http://127.0.0.1:47826/ in any browser. With no game running it shows Idle; start the game,
  and it follows you from the main menu on. Then look, don't touch: it changes the view as you play.
- **The window** is Edge (or Chrome) in app mode: no tabs or address bar. With a second display
  connected it fills that display, in whichever way it stands; with one screen it opens in the
  middle of it. The page has a portrait and a landscape layout and takes the one that fits its
  window: I run it full screen in portrait on a 1080 x 1920 side monitor at 100 % scale.
- **The status strip's controls**, at its right end: **Live** gives the choice of view back to the
  dashboard, the **menu** button opens the desk panel (every view by hand, quick timers, your
  picks), **Rig reference** opens the rig's pages, and the **gear** opens the settings pop-up.
- **The settings pop-up** holds five settings, each taken at once with no restart: the base color
  (red, green and blue, as MOZA Cockpit writes an LED color, so the page can match your rig's
  lights), Dark, Light or System, the layout (Follow the window, Landscape or Portrait), Rig
  controls (Hide leaves my MOZA controls off the activity views), and the Claude terminal, Off or On.

### Settings and your data

- **Settings** live in `dashboard/data/config.json`. `dashboard/config.example.json` lists every
  setting with its default and what it does; copy it there (Install, step 4) and change only what
  you need: a key you leave out takes its default. The settings pop-up writes to the same file.
  Every setting the pop-up does not hold is read when the service starts, so after an edit run
  `python dashboard/scdash.py stop` and then `start`.
- **Your data** is all in `dashboard/data/`: your settings, the saved state (quick timers, picks,
  dismissed alerts), the session summaries, the recordings, your plan file, the list of the game's
  actions and the service's own log, `dashboard/data/service.log`, the first place to look when
  something seems wrong. Git ignores the folder, so nothing in it is ever committed.
- **Outside the repo** the dashboard keeps only the logon task (from `install`), its window's
  browser profile in `%LOCALAPPDATA%\scdash\browser`, the terminal's folder under
  `%LOCALAPPDATA%\scdash\instances\`, and the Desktop shortcut.
- **Moving to a new PC:** stop the service and back up the whole `dashboard\data\` folder; on the
  new PC, follow Install and copy the folder back before the service first starts.
  `git status --ignored --short` lists everything in the repo that is not on GitHub.

### Commands

Run from the repo's root folder; `python dashboard/scdash.py <command> --help` gives each one's
options.

| Command | What it does |
| --- | --- |
| `start` | Starts the service in the background (no window) and waits until it answers. |
| `stop` | Stops it; it stays stopped until the next `start`. |
| `status` | Says whether it runs, on which port, whether the game is seen, and what each part is doing. |
| `run` | Runs the service in the foreground until Ctrl+C. |
| `open` | Opens the dashboard's window, starting the service first if it is not running. |
| `shortcut` | Writes `dashboard/SC Dashboard.lnk`, which runs `open` with no console; `--desktop` also puts it on your Desktop. |
| `install` | Registers the logon task: the service starts when you sign in, and again within five minutes if it stopped. |
| `uninstall` | Removes the logon task (or the Startup shortcut) that `install` made. |
| `timeline` | Prints a short account of a session from the game's log, or lists the sessions (`--list`). |
| `replay` | Serves the dashboard from a past session's log, at speed, on a port of its own (47827). |
| `record` | Reads the session recordings: what happened in a run of the game, or every recording (`--list`). |
| `last` | Prints the game's state as it was last known, each value with its time: your balance, ship and fuel. |

### Optional parts

The game's log is all the dashboard needs. Each of these takes a step of its own, in
[the dashboard's README](dashboard/README.md#install):

- **The telemetry stream** (the ship band and your balance): one switch in the game's options, and one
  small program to build on Cloud Imperium Games' SDK (`python tools/scsdk.py build`).
  Since Star Citizen 5.0 it is an official, documented service; the README says what it shares.
- **The rig reader** (the band's MODE cell): reads the MOZA throttle's and stick's mode buttons;
  MOZA hardware only. Off until `rig_input.enabled` is `true`.
- **The session recorder:** keeps a recording of each run of the game on your PC, for `record` and
  `last` to read afterwards. Off until `record.enabled` is `true`.
- **The Claude terminal:** Claude Code in a panel beside the views, switched on in the settings
  pop-up. Its default brief is my own session brief, so set `"brief": null` in the `"terminal"`
  block of `dashboard/data/config.json` (or name a brief of your own) before you turn it on.
- **A plan file**, `dashboard/data/plan.json`: your runs, legs, sell lists and timers, which the
  views then follow. `dashboard/plan.example.json` shows the format.

### Not on a MOZA rig?

The joystick check at launch expects my MOZA stick base and throttle by default, so on other
hardware its Preflight screen stays red until you change one setting: list your own devices in it,
or empty the list to turn the check off
([the dashboard's README](dashboard/README.md#the-joystick-check) has both). The controls that
Travel, Mining, Salvage, Combat and Cargo list are my MOZA bindings; *Rig controls: Hide* in the
settings pop-up leaves them off.

### The full guide

[The dashboard's README](dashboard/README.md) has the rest, step by step:
[Install](dashboard/README.md#install) ·
[The views](dashboard/README.md#the-views-and-when-each-shows) ·
[Alerts and timers](dashboard/README.md#alerts-and-timers) ·
[Hand picks](dashboard/README.md#the-desk-panel-and-hand-picks) ·
[Settings](dashboard/README.md#settings) ·
[Troubleshooting](dashboard/README.md#troubleshooting) ·
[Moving to a new PC](dashboard/README.md#moving-to-a-new-pc-or-reinstalling-windows) ·
[Uninstalling](dashboard/README.md#uninstalling).

---

## Repo layout

```
MOZA.xml            the profile the game loads — THE ONLY FILE YOU NEED (keep in root)
README.md           this file
LICENSE             MIT license
diagrams/           manufacturer button-number maps (source art) + button-index tables
cards/              generated printable cheat sheets (PNG + editable SVG)
reference/          action catalog read from the game files (v5.0) + an HTML binding sheet + the issue log
tools/              regeneration and validation scripts (run from the project root)
dashboard/          SC Dashboard: a side-screen companion that reads the game's log (Windows, Python 3)
prompts/            the role prompts and settings behind the Claude crew setup
cockpit/            the AB6 base's "Star Citizen" preset from MOZA Cockpit, and how to check and install it
scsdk/              Cloud Imperium Games' Star Citizen SDK, pinned, and the bridge that reads the game's telemetry with it
```

Each folder above has its own README with the details:
[`diagrams/`](diagrams/README.md) · [`cards/`](cards/README.md) ·
[`reference/`](reference/README.md) · [`tools/`](tools/README.md) ·
[`dashboard/`](dashboard/README.md) · [`prompts/`](prompts/README.md) ·
[`cockpit/`](cockpit/README.md) · [`scsdk/`](scsdk/README.md). (You'll also see `CLAUDE.md`
files scattered through the repo, and a `SCBOT.md` at the root — those are working notes
and my session brief for the Claude AI assistant, and aren't needed by human readers.)

---

## Tooling

All run from the project root. Full usage, requirements, and gotchas are in
[`tools/`](tools/README.md).

```sh
python -m pip install -r tools/requirements.txt   # one-time setup (Pillow, plus zstandard on Python < 3.14)
python tools/gamedata.py check                    # pre-flight MOZA.xml against the installed game build
python tools/gamedata.py catalog                # regenerate the action catalog for a new SC patch
python tools/validate_actionmaps.py               # after loading in-game: did the game keep every binding?
python tools/regen_cards.py                       # rebuild the reference cards after a binding change
```

The first four need the game installed. The card rebuild works anywhere, including a clone
on a Mac. SC Dashboard's own commands (`python dashboard/scdash.py ...`) are in
[its README](dashboard/README.md).

---

## Status

- **XML parsing — passing.** `MOZA.xml` is well-formed (`xmllint --noout MOZA.xml` is clean):
  145 actions across 24 action maps — on the rig, 124 bindings plus 16 clears (12 of game
  defaults, and 4 that empty slots an earlier version of the profile filled), and on the Xbox
  controller 3 bindings and 5 clears for the hand-held tractor beam (a trial since December 14;
  its fourth layout, loaded December 15 and working on foot) and 1 binding for the hand mining
  tool (loaded December 24). The game keeps a single input per action for each kind of device, so no action
  carries two joystick inputs; four actions carry one joystick and one controller line (the
  tractor beam's push, pull and rotation reset, and Interaction Mode).
  Buttons that appear in several maps (the trigger, rocker and stick hats) are intentional
  **operator-mode reuse** — only one of those maps is live at a time, depending on whether the
  seat is in flight, mining, or salvage mode. The AB6 base wings are a power panel that works the
  same in every mode.
- **Validated against the Alpha 5.0 game data.** Every action name and actionmap in the
  profile was checked against the game's own `defaultProfile.xml` for build `5.0.205.51942` on
  December 24 (`python tools/gamedata.py check`): no unknown actions, none in a wrong actionmap. The action
  catalog in [`reference/`](reference/README.md) is generated from the same file.
- **In-game testing.** A binding is only *confirmed* once it has worked in a ship, by my own
  report or by the dashboard's session recording showing the press and the game's reading change
  together. Loading the profile shows less: that the game accepted the entry. The dated history of
  every change, with what was tried and why, is in the issue log, `reference/ISSUES.md`.

  **Confirmed in a ship:**

  - The core layout, flown since Alpha 4.8 (June 2026): the stick's axes, the trigger's two
    stages, the hats and rocker, and the two side levers, mining-laser power on FLAPS and salvage
    beam spacing on SPEEDBRAKE (in a Golem and a Salvation).
  - Reverse on the stick's top mini-stick press, held for full reverse, with the throttle lever
    resting in its idle detent; and the four strafe directions on the same mini-stick.
  - The AB6 wings as a power panel (in their first arrangement), and master power off on the MTQ's
    rocker.
  - The landing-gear lever both ways, headlights on, LAMP night vision both ways (a quick tap again
    since December 19), the VTOL switch, and boost.
  - The MTQ's toggle A: up unlocks and opens all doors and unlocks the ports, down closes and locks
    them (in Star Citizen 4.10 and, in its new map, on 5.0).
  - Shield faces on the MTQ's WPN hat: the four raises and the reset, in a Corsair.
  - Mining: laser power on FLAPS, the fracture and extraction switch on the rocker's center, and
    module slots 1 and 2 on the stick's right hat, in a Golem.
  - The scan angle on the stick's lower hat: up narrows the scan cone and down widens it, the
    opposite of what the game's labels suggest.
  - The MTQ keypad's right-hand keys, each firing the moment it is pressed: NAV switches the master
    mode both ways, a quick tap of SPD engages the quantum drive (and a press during a jump drops
    out of it), FD requests an inter-system jump, ALT requests landing (at a station that also
    reserves a docking tube, which is how the Liberator docks), and AP starts Autoland.
  - Look behind, held on the stick's pinky button.
  - The Golem OX's tractor view on the MTQ mode knob (December 14): turning the knob to 5 also
    enters the view of the OX's rear tractor turret, the only place its beam answers, and I could
    grab and move things with the beam there. In the other ships the knob only sets the mode.

  **Loaded and accepted by the game, not yet confirmed in a ship:**

  - Eleven more buttons firing the moment they are pressed (December 18, ahead of Star Citizen
    5.0, where the missile-mode toggle is a quick tap by default): the missile-mode toggle on the
    stick's upper thumb button, the left and right salvage beams on MTQ A2 and A3
    (each press toggles), the speed limiter and G-safe presses of the two encoders, all five
    inputs of the COM hat, and the camera-view press of the left module's mini-stick. The cargo
    jettison on A1 stays a hold.
  - The hand mining tool on the Xbox controller (loaded December 24, working on foot): RT mines, LT gathers. LT also
    takes over the other hand tools' second function (repair, aim at self, detach). The laser power
    stays on Left Alt + mouse wheel: the game refused a controller binding for it.
  - The hand-held tractor beam on the Xbox controller, a trial: on the stock layout the beam has no way to turn a box, and pulling or pushing on RB
    jerks. The third layout (loaded the morning of December 15) put the pull back on LB, held,
    and took rotation off the controller again (the profile clears the lines the earlier layouts
    added); the LB pull is smooth now, and so is the push on a held Y. The fourth layout, loaded
    December 15 and working on foot by the user's word: hold RB to push the box away and LB to pull it closer, each
    a stream of small steps (10 cm each), and Interaction Mode moves from RB to Y, so that RB
    carries the push alone: in the stock layout a held RB is also Interaction Mode, the likely
    cause of the jerk. Turning the box is on the keyboard and mouse, as in stock. X is the game's
    own, reload and putting the tool away; detach and throw stay on the keyboard and mouse. LB + Y
    is the game's third-person toggle, so pressing Y while pulling switches the view. The earlier
    layouts (December 14): steps on Y and X, then a held Y and RB with turning and rolling under
    LB; a press of X cancelled the beam, and the RB pull jerked.
  - Leaving the OX's tractor view by turning the knob off 5 onto 4.
  - The AB6 wings' present arrangement: the power-assignment taps and the reset together on the
    left wing, the power toggles and shields-to-max on the right.
  - Target acquisition on the MTQ's COM hat, and pinning a target with its press.
  - The salvage bank on the stick's right hat, firing the left and right beams on MTQ A2 and A3, the
    structural field's mode on the rocker's center, and the cargo jettison held on MTQ A1.
  - A trial for the Golem OX's tractor beam in salvage mode: the beam's distance on the stick's
    lower hat, and detach, throw and reset rotation on three buttons that do nothing else there.
    Whether these actions reach a ship's tractor beam at all is untried; the beam answers only
    inside its turret's view, which the knob reaches since December 14 (I used the beam there that
    day, but pressed none of these buttons).
  - The game's stock joystick defaults this profile clears (twelve of them): accepted, not checked
    in flight one by one.
  - Flight / Systems Ready on the MTQ's rocker: seen powering a ship up, not yet seen spinning one
    down. Headlights off: one press once left the lights on, not yet explained.
  - Holding the missile-launch button with missiles fitted, and a press of FD or ALT held past a
    quarter second (what firing on the press adds over the old tap).

> Badges are self-reported — this is my personal config repo, not a CI'd codebase. The XML
> "passing" claim is reproducible locally with the `xmllint` command above, and the game-data
> validation with the `gamedata.py` command, on any machine with the game installed.

---

## Privacy, limits and support

This project is unofficial and independent. It is neither endorsed nor supported by Roberts Space
Industries or Cloud Imperium Games.

- **Game data stays on your PC.** The tools here read the game's own files, its log and (when you
  switch it on) its local telemetry stream, on this PC only. Telemetry never leaves the PC: the
  dashboard and the force-feedback service use it where they run, and what they keep (settings,
  session summaries, recordings) stays in git-ignored folders such as `dashboard/data/` and
  `ffb/data/`. Nothing here presses game actions through the telemetry service.
- **What goes online, and only when you ask for it:** trade lookups (`tools/trade.py` and the
  dashboard's trade desk) send commodity names, your ship, a place and a star system to the
  community trade sites they read (sc-trade.tools, UEX and SC CargoDeck), and never your balance:
  a budget is applied on this PC. Downloads (MOZA's SDK, Cloud Imperium Games' SDK releases from
  GitHub, SCMDB's pay estimates) send nothing of yours beyond the request itself. The optional
  Claude terminal is Claude Code, under Anthropic's terms.
- **Limits:** the tools show only what the game writes to its log and sends on its stream, and
  Cloud Imperium Games say the telemetry service may change between game releases. The dashboard
  and the force-feedback service run on Windows, and the profile and the cards are made for a MOZA
  MHG grip, AB6 base and MTQ throttle.
- **Support and privacy:** report problems and ask privacy questions in the repo's
  [issue tracker](https://github.com/bshehram/starcitizen-moza-hotas/issues). Don't post your
  telemetry passphrase or other private details in an issue.

## Contributing

I maintain this solo, but **PRs are welcome and I'll review them** — corrections, bindings for
other MOZA layouts, newer-patch updates, or improvements to the docs and cards. Please:

- keep [`MOZA.xml`](MOZA.xml) loading cleanly (run `xmllint --noout MOZA.xml`), and
- if you change a binding, update its inline comment in the XML and the card tables in
  `tools/regen_cards.py` (the cards aren't auto-derived from the XML — see
  [`tools/`](tools/README.md)).

Open an issue first if it's a big change, so we don't duplicate effort.

---

## License & provenance

Released under the [MIT License](LICENSE) — © 2026 Basit Shehram.

I built the `MOZA.xml` profile, the reference cards, the regeneration scripts, the HTML binding
sheet, SC Dashboard and all the documentation for this repo. **No third-party profile generator
is used anywhere** — the cards are built solely by the in-repo `tools/regen_cards.py`.

SC Dashboard holds some code from other open-source projects, each credited with its license in
`dashboard/THIRD_PARTY_NOTICES`: parts of its log reader adapted from
[CSR](https://github.com/archelium/csr) (MIT), the terminal panel's
[xterm.js](https://github.com/xtermjs/xterm.js) and its fit add-on, kept unchanged (MIT), and the
color-conversion matrices of Björn Ottosson's [Oklab](https://bottosson.github.io/posts/oklab/)
reference code (public domain).

These third-party *inputs* are **not** covered by the MIT license and remain their owners' property:

- the **manufacturer diagrams** (`diagrams/*.png`) — MOZA's own button-number art, used as the
  source layer for the cards and the dashboard's rig reference;
- the **action catalog** in `reference/` — a listing of action names, labels and default
  bindings read from Star Citizen's own game data, which belongs to Cloud Imperium Games;
- the dashboard's **reference tables** in `dashboard/reference/` (places, ores, ships, contracts,
  shops and more), read from the same game data; and
- the **refinery yield rows** in `dashboard/reference/refineries.json`, from
  [UEX](https://uexcorp.space/)'s player-reported data.
- **Cloud Imperium Games' SDK files** in `scsdk/`. Files under `scsdk/proto/`, `scsdk/fields.toml` and `scsdk/bridge/src/profile.rs` are Cloud Imperium Games' or adapted from theirs, under the Star Citizen Developer Terms and Licence in `scsdk/LICENSE-CIG.txt`; the MIT licence does not cover them (CIG's notice is beside it, in
  `scsdk/NOTICE-CIG.txt`).

Star Citizen is a trademark of Cloud Imperium Games. This is an unofficial, fan-made config and
is not affiliated with or endorsed by CIG or MOZA.
