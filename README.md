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
| 🎮 **[Force feedback](#force-feedback)** | The ship on your stick: boost, guns, hits, gear, touchdown, quantum, jump tunnels, G, the mining laser | A **MOZA AB6** base, which it is made for, or an **AB9**: two players report it works on theirs, and it [starts at half strength there](ffb/README.md#does-it-work-with-my-base). Other bases are not tested. The MTQ throttle is optional |
| 🖥️ **[SC Dashboard](#sc-dashboard)** | A second-screen page that changes by itself as you travel, mine, fight, haul or refine | **Any stick, throttle or gamepad.** No MOZA hardware needed, and no second monitor either |
| 📖 **[SC Guide](#sc-guide)** | Ships, weapons, armor, blueprints, missions and places, read from the game you have installed | **Any gear** |
| 🌐 **[The web pages](https://bshehram.github.io/starcitizen-moza-hotas/)** | Daylight, ores, blueprints and contracts, a page each | **A browser,** on a PC or a phone. Nothing to install |
| 🕹️ **[The bindings](#the-binding-profile)** | Every control of my stick and throttle, with printable cards | The same MOZA set as mine: **MHG grip, AB6 base, MTQ throttle** |

All but the web pages runs on Windows with your own copy of Star Citizen. To set it up,
**[download one ZIP and double-click one file](#quick-start)**.

### You have other hardware?

I only own the MOZA gear in this table, so I can't add or test anything else by myself. But I can do it with you:
**[ask for your hardware](https://github.com/bshehram/starcitizen-moza-hotas/issues/new?template=hardware.yml)**. The form tells you what I need (what the game calls your
device, your button numbers, what works and what doesn't) and how to find it in a few minutes. I write it, you try it
on your gear, and what works goes in for everyone. It is my spare time, so I can't promise every request, and
force feedback on another maker's base is a long shot: it goes through MOZA's own SDK.

## The videos

Five short videos: one sets it all up, and one shows each part. They are on YouTube, also as [one playlist](https://www.youtube.com/playlist?list=PLBovFVKs1wcY).

| | Video | What you see | Length | On this page |
| --- | --- | --- | --- | --- |
| 1 | **[Setup](https://www.youtube.com/watch?v=DOIdTk7hS5g)** | From the ZIP to the dashboard on your screen, filmed on a clean Windows 11 | 3:20 | [Quick start](#quick-start) |
| 2 | **[SC Dashboard](https://www.youtube.com/watch?v=Yn58-8DC-t8)** | What it shows while you travel, mine, fight and haul, and the few things you can press | 2:45 | [SC Dashboard](#sc-dashboard) |
| 3 | **[SC Guide](https://www.youtube.com/watch?v=zcAihwiTEnk)** | One question followed to its answer: how do I get my own Karna rifle? | 2:35 | [SC Guide](#sc-guide) |
| 4 | **[The bindings](https://www.youtube.com/watch?v=Z76Kw1O0cKo)** | What is on the stick and the throttle, the cards to print, and loading the profile in the game | 2:58 | [The bindings](#the-binding-profile) |
| 5 | **[Force feedback](https://www.youtube.com/watch?v=_DNRww_3WU4)** | What you feel in a short flight, switching it on, how strong it is, and what to check when you feel nothing | 2:49 | [Force feedback](#force-feedback) |

## Force feedback

In Star Citizen an AB6 centers the stick with its own spring and does little else. This service
reads the telemetry the game itself sends out, works out what is happening to the ship, and plays
it on the stick through MOZA's Flight SDK.

[![Force feedback in 25 seconds: the stick moves as the ship boosts, fires, makes a quantum jump and touches down](videos/clips/ffb.gif)](https://www.youtube.com/watch?v=_DNRww_3WU4)

*The stick and the ship are drawings: the movement is enlarged and five times slower. The picture opens the whole video on YouTube (2:49), with sound.*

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
nine, gunfire among them, follow your buttons, looked up in the bindings the game saves, because the
game does not say when you fire.

<a href="dashboard/screenshots/ffb-effects.png"><img src="dashboard/screenshots/ffb-effects-top.png" width="560" alt="The Strength and effects window: force feedback is live, and each effect has its own on and off switch and a strength in percent"></a>

*The first ten of the 33, in the dashboard's window, with example settings. The picture opens the whole list.*

**How strong, and is it safe?** No effect, and no pile of effects at once, can ask for more than
30 % of the base's torque. Every command ends by itself within half a second, so a crash can't leave
the stick pushing. The base's own spring and your MOZA Cockpit settings are never changed.

**What it is tested on:** one AB6, mine, flown since December 2026. It is made for that base.

**On an AB9:** two players on Reddit told me it works on theirs. The AB9 is the stronger base and both had to turn
the strength down, so there it starts at half. [What to set, and what to expect](ffb/README.md#does-it-work-with-my-base).

You don't need my grip or my throttle: an effect that follows a button follows yours, on whatever stick you bound it to.
Set-up, every effect, and what to do when you feel nothing: **[the force feedback guide](ffb/README.md)**.

## SC Dashboard

A page for a second monitor, next to the game. It reads the game's log as you play, works out what
you are doing, and shows the view for it: the rocks to scan for, the contract you are on, your cargo
stops, a refinery order counting down. You don't touch it. Alerts that need you (a missile, low
fuel, a crime, a finished order) run across the top.

[![SC Dashboard in 24 seconds: the page beside the game changes by itself from travel to mining, a job, a fight and hauling](videos/clips/dashboard.gif)](https://www.youtube.com/watch?v=Yn58-8DC-t8)

*Example data. The picture opens the whole video on YouTube (2:45), with sound.*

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

[![SC Guide in 24 seconds: from a rifle to its recipe, the jobs that pay out the blueprint, and where the ores are](videos/clips/guide.gif)](https://www.youtube.com/watch?v=zcAihwiTEnk)

*The picture opens the whole video on YouTube (2:35), with sound.*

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

[![The bindings in 26 seconds: the grip, the base and the throttle, one hand with a new job for mining and for salvage, and the cards to print](videos/clips/bindings.gif)](https://www.youtube.com/watch?v=Z76Kw1O0cKo)

*The picture opens the whole video on YouTube (2:58), with sound.*

Two printable cards (US Letter) show what every button does:

| MHG grip and AB6 base | MTQ throttle |
| --- | --- |
| [![Card of the MHG grip and AB6 base: each button's number and job](cards/MOZA_MHG_AB6_ref.png)](cards/MOZA_MHG_AB6_ref.png) | [![Card of the MTQ throttle: each button's number and job](cards/MOZA_MTQ_ref.png)](cards/MOZA_MTQ_ref.png) |

**On other hardware** the profile does not load cleanly: it names these devices by their ids. Read
it for ideas, or change the ids and the button numbers. What is flown and what is not, and the
notes for changing it: **[the profile's page](reference/README.md)**.

---

## Quick start

### The quick way

[![The setup in 26 seconds: download the ZIP, extract it, double-click Install, answer a few questions, and the dashboard opens](videos/clips/setup.gif)](https://www.youtube.com/watch?v=DOIdTk7hS5g)

*The picture opens the whole video on YouTube (3:20), with sound.*

1. **Download** [the ZIP](https://github.com/bshehram/starcitizen-moza-hotas/archive/refs/heads/main.zip). It is about 14 MB, and all four parts are in it.
2. **Unpack it:** right-click the ZIP in your Downloads folder and choose *Extract All*.
3. **Double-click `Install.cmd`** (not *Run as administrator*). It is in the folder that opens, one folder further in. Windows may show it as just `Install`.

A text window opens and asks a few questions; Enter takes the answer it suggests. Then it sets up what you
chose, checks it, and tells you what is left for you to do. You need Windows 11 and Star Citizen, started at
least once. You don't need to know Git, Python or a terminal. (64-bit Windows 10 22H2 should do too, but I have
not tried it.)

**What Windows shows.** `Install.cmd` comes from the internet and is not signed, so Windows asks first: "The
publisher could not be verified. Are you sure you want to run this software?" Press **Run**. (Some PCs may show a
blue "Windows protected your PC" box instead: *More info*, then *Run anyway*.) The file is plain text, so you can open it in Notepad and read it first.

**Three things only you can do.** The installer lists the ones you need again at its end.

1. **Switch on the game's telemetry,** for force feedback and the ship's readings. In the game: *Options → Comms,
   FOIP, VR & Head Tracking → Game Telemetry* → **Yes**. Leave *Game Telemetry Actions* off. Then quit the game.
2. **Set MOZA Cockpit,** for force feedback. On the AB6 or AB9: force feedback mode **Integrated**, force feedback on, and
   **Spring** above zero. Leave Cockpit running when you fly.
3. **Load the profile,** for the bindings: steps 2 to 4 of [The bindings](#the-bindings).

Each part has a guide of its own: [force feedback](ffb/README.md), [the dashboard](dashboard/README.md),
[SC Guide](guide/README.md) and [the profile](reference/README.md). Where a guide gives you a command to type:
paste `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas` into File Explorer's address bar, right-click an empty spot
in that folder, and choose *Open in Terminal*.

**More about it** (click to open):

<details>
<summary><b>What it asks you</b></summary>

- **May it install Python?** Only when you have none that fits. Python is the free language the parts are
  written in: about 150 MB and 2 minutes, with no administrator rights.
- **Which parts do you want?** One, some or all four. It suggests the ones your PC and your gear can use.
- **Build the telemetry bridge?** The bridge is a small program that brings in the ship's readings, such as its
  speed, fuel and shields. Force feedback can't work without it. The dashboard can, but then it shows no ship
  readings. The guide and the bindings don't use it. There is no ready-made download: it is built on your PC
  from its source, with three free tools (Rust, Protobuf and Microsoft's C++ build tools). With none of them
  there yet, that takes about 6 GB of disk and 5 to 40 minutes, depending on your internet; most of it is
  Microsoft's download, and Windows asks for an administrator's OK for Microsoft's part. By going on you accept
  each maker's license terms ([Microsoft's](https://visualstudio.microsoft.com/license-terms/)). You can say no
  and add it later.
- **Start at sign-in?** The dashboard and the force feedback can each start by themselves when you sign in to
  Windows. They wait quietly until the game runs.
- **Shortcuts on your Desktop?** They are in the Start menu either way.

Then it lists everything it is about to do, and begins only when you say yes. Two steps need the game closed;
it tells you when.

</details>

<details>
<summary><b>More on what Windows shows</b></summary>

To see no warning at all, do this before you unpack the ZIP: right-click it, *Properties*, tick **Unblock**, *OK*.
Two kinds of PC are different:

- **Smart App Control is on** (a protection some Windows 11 PCs have). Windows should then block `Install.cmd`
  with no way past it, unless you ticked *Unblock* before you unpacked the ZIP. The bridge and MOZA's SDK
  file are not signed either, so force feedback and the ship's readings will most likely not run there. The
  rest should.
- **A PC your work or school manages** may say that running scripts is disabled. Then the installer can't run
  there, and [the manual way](#the-manual-way) is the one left.

Nothing here asks you to switch a protection off.

</details>

<details>
<summary><b>What it never does</b></summary>

It never changes your bindings, the game's own files, MOZA Cockpit or a Windows
protection. It never asks for a password (Windows itself may, for that administrator's OK). It sends nothing
anywhere. It downloads only from python.org, Microsoft, the Rust project and GitHub, and for a Python older than
3.14 also from pypi.org, Python's own package site. If you take the bindings, it puts one file, `MOZA.xml`, in the
game's folder for saved profiles, and never over one of yours. The game uses it only when you load it.

</details>

<details>
<summary><b>Where it goes, and how to update, change or remove it</b></summary>

The parts go in a folder of their own,
`%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`, so you can delete what you downloaded. In the Start menu,
**SC MOZA** has shortcuts to what you chose, and **Setup**. *Setup* is the same window again, with four choices:

- **Check** that everything works. It says what is missing.
- **Change** what you have: add or take away a part, the bridge, the start at sign-in or the shortcuts.
- **Repair** what is there. Do this after a game patch too: it builds the guide again.
- **Remove** it. It asks whether to keep your settings and recordings. Python and the build tools stay, since
  other programs may use them; Windows' *Settings → Apps → Installed apps* removes those.

To **update**, download the ZIP again and double-click the new `Install.cmd`. Your settings stay, and so does any
file you changed.

When a step fails, it says why in one sentence and lets you try again. If it was cut off, by a restart for
example, double-click `Install.cmd` again and it goes on from there. If you are stuck, open an
[issue](https://github.com/bshehram/starcitizen-moza-hotas/issues) and attach the newest log from
`%LOCALAPPDATA%\starcitizen-moza-hotas\setup\logs`: your Windows name and your PC's name are taken out of it.

</details>

<details>
<summary><b>Putting it on another drive</b></summary>

In the folder you unpacked, right-click an empty spot, choose *Open in Terminal*, and type
`.\Install.cmd -Home "D:\SC MOZA"`, with a folder of your choice. Everything goes there instead.

</details>

### Only the profile?

It is one file, and it needs none of this: start at step 1 of [The bindings](#the-bindings).

### The manual way

The same parts, set up by hand, for people who like to do it themselves.

#### First: the repo (for everything but the bare profile)

You need [Python](https://www.python.org/downloads/) 3.12 or newer (tick **Add python.exe to PATH**)
and [Git](https://git-scm.com/downloads). The way with the fewest commands is to clone the repo *as* the game's
`mappings` folder: then every part finds the game by itself. In PowerShell, with your own path if the game is
elsewhere:

```powershell
cd "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\user\client\0\controls"
git clone https://github.com/bshehram/starcitizen-moza-hotas.git mappings
cd mappings
python -m pip install -r tools/requirements.txt    # not needed on Python 3.14 or newer
```

The last line is for Python 3.12 and 3.13, which need one small package, `zstandard`, to read the game's files. On
Python 3.14 or newer no part needs a package. The other one it installs, Pillow, is only for
[drawing the button cards again](cards/README.md).

This way has two costs:

- **Your own saved profiles are in that folder.** Git refuses when `mappings` already holds files: move them
  out, clone, and move them back in. The clone changes none of your bindings; the game loads a profile only
  when you tell it to.
- **It sits inside the game's `USER` folder.** Deleting that folder is a common fix for trouble with the game, and
  the repo goes with it, with everything the parts have saved.

To avoid both, clone it anywhere else, tell it once where the game is, and open a new PowerShell:

```powershell
setx SCDASH_LIVE "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE"
```

Run every command below from the repo's folder.

#### Force feedback

1. In **MOZA Cockpit**, set the base's (AB6 or AB9) force feedback mode to **Integrated**, with its **Spring** above zero, and leave Cockpit running.
2. In the game: *Options → Comms, FOIP, VR & Head Tracking → Game Telemetry* → **Yes**. Then close the game.
3. Build the telemetry bridge, the small program that reads that telemetry. It is built on Cloud Imperium Games' own SDK and needs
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

#### SC Dashboard

```powershell
python dashboard/scdash.py open                  # start it and open its window
python dashboard/scdash.py shortcut --desktop    # put its shortcut on your Desktop
python dashboard/scdash.py install               # optional: start it at every Windows sign-in
```

Then play. One setting to change if you don't fly my MOZA pair: its launch check looks for those two
devices and stays red without them. [List your own, or turn it off](dashboard/README.md#the-joystick-check).

#### SC Guide

With the game closed:

```powershell
python tools/guide.py kb build      # read the installed game (a few minutes)
python tools/guide.py build         # make the guide from it
python tools/guide_window.py open   # open it in its own window
```

### The bindings

1. Put [`MOZA.xml`](MOZA.xml) in `…\StarCitizen\LIVE\user\client\0\controls\mappings\`. The installer has done that, and so has a clone made as that folder. To get the file alone, open it here on GitHub and press the download button above its text; if there is no `mappings` folder yet, make it.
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
| [`videos/`](videos/README.md) | The how-to videos, and how they are made |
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
