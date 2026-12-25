# Star Citizen on a MOZA rig: force feedback, a side-screen dashboard, a game guide and the bindings

[![Star Citizen](https://img.shields.io/badge/Star_Citizen-Alpha_5.0-1f6fb2)](https://robertsspaceindustries.com/)
[![Force feedback](https://img.shields.io/badge/force_feedback-33_effects_on_the_AB6-e4572e)](#force-feedback)
[![Dashboard](https://img.shields.io/badge/dashboard-any_stick,_any_ship-brightgreen)](#sc-dashboard)
[![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)](#quick-start)
[![License: MIT](https://img.shields.io/badge/license-MIT-success)](LICENSE)

This started as my binding profile. It is now everything I fly Star Citizen with: **force feedback
that works on a MOZA AB6**, a **dashboard on the second monitor** that follows what I'm doing, a
**guide to the game** built from the game's own files, and the **bindings** for my MOZA stick and
throttle. It is free, my part of it is MIT-licensed, and you can take one piece and leave the rest.

[![SC Dashboard on a second monitor: the Mining view, the ship's readings along the top, and Claude in a panel at the right](dashboard/screenshots/hero-mining-landscape.png)](#sc-dashboard)

## Does it work with my gear?

| Part | What it is | What you need |
| --- | --- | --- |
| 🎮 **[Force feedback](#force-feedback)** | The ship on your stick: boost, guns, hits, gear, touchdown, quantum, jump tunnels, G, the mining laser | A **MOZA AB6** base; the MTQ throttle is optional. Other bases are not tested |
| 🖥️ **[SC Dashboard](#sc-dashboard)** | A second-screen page that changes by itself as you travel, mine, fight, haul or refine | **Any stick, throttle or gamepad.** No MOZA hardware needed, and no second monitor either |
| 📖 **[SC Guide](#sc-guide)** | Ships, weapons, armor, blueprints, missions and places, read from the game you have installed | **Any gear** |
| 🌐 **[The web pages](https://bshehram.github.io/starcitizen-moza-hotas/)** | Daylight, ores, blueprints and contracts, a page each | **A browser,** on a PC or a phone. Nothing to install |
| 🕹️ **[The bindings](#the-binding-profile)** | Every control of my stick and throttle, with printable cards | The same MOZA set as mine: **MHG grip, AB6 base, MTQ throttle** |

All but the web pages runs on Windows with your own copy of Star Citizen. The
[quick start](#quick-start) is further down.

## Force feedback

In Star Citizen an AB6 centers the stick with its own spring and does little else. This service
reads the telemetry the game itself sends out, works out what is happening to the ship, and plays
it on the stick through MOZA's Flight SDK.

| In the ship | On the stick |
| --- | --- |
| You boost | A kick, then a rumble; harsher when the boost runs critical |
| You pull G | A fine buzz that grows with the load, and the stick stiffens |
| Your guns fire | A beat while you hold the trigger |
| You are hit | A knock, and a heavy triple knock when the shields go down |
| A missile is on you | A warning beat until it is gone |
| You fly fast through thick air | The stick shakes, more the faster and the lower you go |
| The gear or the VTOL moves | A thunk |
| You set down | A bump, firmer for a hard landing |
| You jump | The quantum drive's spool and thump; a jump point's slam, its turbulence, and the way out |
| The ground is coming up too fast | The stick shakes hard |
| You mine or salvage | A hum that follows the laser's power, a zap as a module fires, the scrape of the salvage beam |

There are **33 effects**, each with its own on / off and strength, set in the dashboard or from a
command. 24 of them need nothing but the game's telemetry, whatever your bindings are. The other
nine, gunfire among them, follow buttons of my binding profile, because the game does not say when
you fire.

<a href="dashboard/screenshots/ffb-effects.png"><img src="dashboard/screenshots/ffb-effects-top.png" width="560" alt="The Strength and effects window: force feedback is live, and each effect has its own on and off switch and a strength in percent"></a>

*The first ten of the 33, in the dashboard's window, with example settings. The picture opens the whole list.*

**How strong, and is it safe?** No effect, and no pile of effects at once, can ask for more than
30 % of the base's torque. Every command ends by itself within half a second, so a crash can't leave
the stick pushing. The base's own spring and your MOZA Cockpit settings are never changed.

**What it is tested on:** one AB6, mine, flown since December 2026. You don't need my throttle: without
an MTQ only the few effects that follow its controls stay silent.
Set-up, every effect, and what to do when you feel nothing: **[the force feedback guide](ffb/README.md)**.

## SC Dashboard

A page for a second monitor, next to the game. It reads the game's log as you play, works out what
you are doing, and shows the view for it: the rocks to scan for, the contract you are on, your cargo
stops, a refinery order counting down. You don't touch it. Alerts that need you (a missile, low
fuel, a crime, a finished order) run across the top.

<table>
<tr>
<td><a href="dashboard/screenshots/view-travel-portrait.png"><img src="dashboard/screenshots/view-travel-portrait.png" width="240" alt="The Travel view during a quantum jump"></a></td>
<td><a href="dashboard/screenshots/hero-mining-portrait.png"><img src="dashboard/screenshots/hero-mining-portrait.png" width="240" alt="The Mining view with the ship's readings above it and the Claude panel below"></a></td>
<td><a href="dashboard/screenshots/view-combat-portrait.png"><img src="dashboard/screenshots/view-combat-portrait.png" width="240" alt="The Combat view with a bounty contract"></a></td>
<td><a href="dashboard/screenshots/daylight-portrait.png"><img src="dashboard/screenshots/daylight-portrait.png" width="240" alt="The Daylight view on Nyx I: each place in light or in the dark, for how many minutes, and what ground it stands on"></a></td>
</tr>
<tr>
<td>Travel</td>
<td>Mining</td>
<td>Combat</td>
<td>Daylight</td>
</tr>
</table>

*Real sessions and sample logs, with an example plan; the ship's readings and the Claude panel are
staged.*

- **Twelve views that choose themselves:** preflight, travel, mining, salvage, combat, cargo,
  mission, contracts, refinery, selling, now, and idle between sessions.
- **More to open by hand:** ore, contract, goods and blueprint tables, where the ore for a recipe is
  found, day and night on every planet and moon, trade prices, and all 1,096 actions of the game
  with their default keys.
- **With the game's telemetry on:** fuel, speed, shields, hull, gear, power, countermeasures and your
  balance in a band along the top.
- **It only reads.** It sends nothing to the game, it listens on your own PC alone, and nothing goes
  online unless you ask for trade prices.
- **Optional:** your PC's frame rate and temperatures, a recording of each session, and Claude Code
  in a panel beside the views.

It fits a portrait or a landscape screen, in the color you give it. Everything about it:
**[the dashboard guide](dashboard/README.md)**.

**Just one page?** Four parts of it are on the web by themselves, for a phone or a tab beside the game, with
nothing to install:

- **[Daylight](https://bshehram.github.io/starcitizen-moza-hotas/daylight/):** where it is light now on every planet and moon, for how long, and on what ground
- **[Ores](https://bshehram.github.io/starcitizen-moza-hotas/ores/):** where each ore is found and at what odds; type the number on your scanner and it names the ore
- **[Blueprints](https://bshehram.github.io/starcitizen-moza-hotas/blueprints/):** what each takes to craft, and which jobs give it
- **[Contracts](https://bshehram.github.io/starcitizen-moza-hotas/contracts/):** type a title from your mobiGlas and read how hard it is, who is there, and what it asks and gives

They send nothing and open without a connection after the first visit. **[About the pages](docs/README.md)** has
the rest, a download included.

## SC Guide

The whole game in one searchable window: ships and their parts, weapons, armor and clothing,
blueprints and what they need, missions and what they pay out, loot, reputation, ores and places.
It is built on your PC from the game you have installed, so it is right for your patch, and after
the next patch it has a page of what changed. It can also keep your own record: a journal, plans,
your ships and what is stored where.

[![A blueprint in SC Guide: the CF-227 Badger Repeater with its recipe, what the quality of each part changes, and the pool it comes from, beside the list of size 2 ship weapons](guide/screenshots/blueprint.png)](guide/screenshots/blueprint.png)

*One blueprint: what goes into it, what the quality of each part changes, and the reward pool it
comes from, one click away from the jobs. Alpha 5.0's data, from the game's own files.*

None of the game's data is in this repo; you build it with one command and the game closed.
More: **[the SC Guide page](guide/README.md)**.

## The binding profile

[`MOZA.xml`](MOZA.xml) is a complete profile for the **MHG grip on an AB6 base, with the MTQ
throttle**: flight, combat, mining and salvage on one set of controls. The trigger, the rocker and
the hats change their job with the seat's mode, the base's wing buttons are a power panel that is
always live, and the game's stock bindings that would fire along with mine are cleared. It binds
ships only: on foot and in ground vehicles I use an Xbox controller.

Two printable cards (US Letter) show what every button does:

| MHG grip and AB6 base | MTQ throttle |
| --- | --- |
| [![Card of the MHG grip and AB6 base: each button's number and job](cards/MOZA_MHG_AB6_ref.png)](cards/MOZA_MHG_AB6_ref.png) | [![Card of the MTQ throttle: each button's number and job](cards/MOZA_MTQ_ref.png)](cards/MOZA_MTQ_ref.png) |

**On other hardware** the profile does not load cleanly: it names these devices by their ids. Read
it for ideas, or change the ids and the button numbers. What is flown and what is not, and the
notes for changing it: **[the profile's page](reference/README.md)**.

---

## Quick start

### First: the repo (for everything but the bare profile)

You need [Python](https://www.python.org/downloads/) 3.12 or newer (tick **Add python.exe to PATH**)
and [Git](https://git-scm.com/downloads). Clone the repo *as* the game's `mappings` folder: then
every part finds the game by itself. In PowerShell, with your own path if the game is elsewhere:

```powershell
cd "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\user\client\0\controls"
git clone https://github.com/bshehram/starcitizen-moza-hotas.git mappings
cd mappings
python -m pip install -r tools/requirements.txt
```

Git refuses when `mappings` already holds files. Those are your own saved control profiles: move
them out, clone, and move them back in. The clone changes none of your bindings; the game loads a
profile only when you tell it to.

If you would rather keep the repo somewhere else, tell it once where the game is, then open a new PowerShell: `setx SCDASH_LIVE "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE"`

Run every command below from the repo's folder.

### Force feedback

1. In **MOZA Cockpit**, set the AB6's force feedback mode to **Integrated**, with its **Spring** above zero, and leave Cockpit running.
2. In the game: *Options → Comms, FOIP, VR & Head Tracking → Game Telemetry* → **Yes**. Then close the game.
3. Build the small program that reads that telemetry. It is built on Cloud Imperium Games' own SDK and needs
   Rust, Microsoft's C++ build tools and `protoc` ([how to get them](scsdk/README.md#build-the-bridge)):

   ```powershell
   python tools/scsdk.py build
   ```
4. Start the service, and fly:

   ```powershell
   python ffb/scffb.py run        # in this window; Ctrl+C ends it
   python ffb/scffb.py install    # or: start it at every Windows sign-in, from the next one on
   ```

Nothing on the stick? `python ffb/scffb.py status` says what it is waiting for, and
[the guide](ffb/README.md#when-you-feel-nothing) says what to do about each answer.

### SC Dashboard

```powershell
python dashboard/scdash.py open                  # start it and open its window
python dashboard/scdash.py shortcut --desktop    # put its shortcut on your Desktop
python dashboard/scdash.py install               # optional: start it at every Windows sign-in
```

Then play. One setting to change if you don't fly my MOZA pair: its launch check looks for those two
devices and stays red without them. [List your own, or turn it off](dashboard/README.md#the-joystick-check).

### SC Guide

With the game closed:

```powershell
python tools/guide.py kb build      # read the installed game (a few minutes)
python tools/guide.py build         # make the guide from it
python tools/guide_window.py open   # open it in its own window
```

### The bindings

1. Put [`MOZA.xml`](MOZA.xml) in `…\StarCitizen\LIVE\user\client\0\controls\mappings\` (the clone above has done that).
2. Save your present bindings in the game under a name of their own.
3. *Options → Keybindings → Control Profiles → Load*, pick **MOZA**, and set the dialog's GamePad row to `1: N/A`, which is your controller.
4. Check a few settings in MOZA Cockpit: [what the profile expects](cockpit/README.md#what-the-profile-expects).

---

## What to know before you rely on it

- **It is one person's rig.** I fly it and fix what I find. It is not a product, and there is no
  promise of support, but [issues](https://github.com/bshehram/starcitizen-moza-hotas/issues) and
  pull requests are welcome.
- **Patches move things.** It is checked against Alpha 5.0. A new patch can rename an action or
  change what the game sends.
- **Claude Code works in this repo.** [`prompts/`](prompts/README.md) holds the prompts my sessions run
  on, and the `CLAUDE.md` files you will meet in the folders are its working notes: you don't need them.
- **Your data stays on your PC.** The game's log and telemetry are read here and kept in folders git
  ignores. Only three things go online, each when you ask for it: trade lookups (commodity, ship and
  place names, never your balance), downloads, and Claude if you switch its panel on. Never post
  your telemetry passphrase in an issue.

## In the folders

| Folder | What is in it |
| --- | --- |
| [`ffb/`](ffb/README.md) | Force feedback for the AB6 |
| [`dashboard/`](dashboard/README.md) | SC Dashboard |
| [`guide/`](guide/README.md) | SC Guide |
| [`docs/`](docs/README.md) | Single pages that open by themselves, with nothing to install |
| [`cards/`](cards/README.md), [`diagrams/`](diagrams/README.md) | The printable cards, and MOZA's button-number drawings they are made from |
| [`reference/`](reference/README.md) | The profile in detail, and every action of the game with its defaults |
| [`cockpit/`](cockpit/README.md) | The MOZA Cockpit settings: what the profile expects, and my AB6 preset |
| [`tools/`](tools/README.md) | The commands: profile checks, cards, the guide, trade prices |
| [`scsdk/`](scsdk/README.md) | The telemetry bridge, on Cloud Imperium Games' SDK |
| [`prompts/`](prompts/README.md) | How the Claude Code sessions behind this are run |

## License and credits

[MIT](LICENSE), © 2026 Basit Shehram. These parts belong to others and are not covered by it:

- **MOZA's Flight SDK** (`ffb/sdk/MOZA_SDK.dll`) and **MOZA's button diagrams** (`diagrams/`, also
  used in the cards and the dashboard).
- **Cloud Imperium Games' Star Citizen SDK** files in `scsdk/`, under CIG's own license
  ([which files](scsdk/README.md#whose-files-these-are-and-under-which-license)). The names, labels
  and tables read from the game (`reference/`, `dashboard/reference/`) are CIG's too.
- **[UEX](https://uexcorp.space/)'s** player-reported refinery yields, in `dashboard/reference/refineries.json`.

The dashboard uses code from [CSR](https://github.com/archelium/csr) (MIT),
[xterm.js](https://github.com/xtermjs/xterm.js) (MIT) and Björn Ottosson's
[Oklab](https://bottosson.github.io/posts/oklab/) code (public domain); their notices are in
`dashboard/THIRD_PARTY_NOTICES`. The force feedback rests on measurements published by three other
projects, [credited in its guide](ffb/README.md#credits).

Unofficial and fan-made. Not affiliated with, endorsed by or supported by Cloud Imperium Games,
Roberts Space Industries or MOZA. Star Citizen is a trademark of Cloud Imperium Games.
