# SC Dashboard

A page for a second monitor that keeps up with Star Citizen while you play. It follows the game's own
log file, works out what you are doing, and shows the view that fits: the place you are traveling to,
the rocks you are scanning for, the refinery order you are waiting on, the contract you are flying. The
alerts that need you and your timers stand above it. You don't operate it; you look at it.

[![SC Dashboard in 24 seconds: the page beside the game changes by itself from travel to mining, a job, a fight and hauling](../videos/clips/dashboard.gif)](https://www.youtube.com/watch?v=Yn58-8DC-t8)

*Example data. The picture opens the whole video on YouTube (2:45), with sound.*

**All five videos:** 1. [Setup](https://www.youtube.com/watch?v=DOIdTk7hS5g) · 2. **SC Dashboard** · 3. [SC Guide](https://www.youtube.com/watch?v=zcAihwiTEnk) · 4. [The bindings](https://www.youtube.com/watch?v=Z76Kw1O0cKo) · 5. [Force feedback](https://www.youtube.com/watch?v=_DNRww_3WU4) · [the playlist](https://www.youtube.com/playlist?list=PLBovFVKs1wcY)

**It works with any stick, throttle or gamepad.** You need Windows, Python and the game. MOZA hardware, a
second monitor, the game's telemetry and Claude Code are all optional.

<a href="screenshots/hero-mining-portrait.png"><img src="screenshots/hero-mining-portrait.png" width="400" alt="SC Dashboard in portrait: the Mining view, the ship band under the status strip, and the Claude panel at the bottom"></a>

*Mining, from a real session with an example plan. The ship band (optional telemetry), its MODE
word and the Claude panel are staged.*

- **It only reads.** It reads the game's log and, when you switch it on, the game's own local data
  stream. It presses nothing in the game and changes nothing in it.
- **It stays on your PC.** It listens on 127.0.0.1 alone, so only programs on your own PC can reach
  the page. Its trade desk goes online, and only when you press its button.
- **The log is enough.** Everything else is an extra: the ship band (the game's telemetry stream),
  the rig reader (the MOZA throttle and stick), the session recorder, the frame rate and system stats,
  the [force feedback](../ffb/README.md) switch, the Claude terminal, and a plan file.

I run it full screen in portrait on a 1080 x 1920 side monitor, with a MOZA stick and throttle; that
setup is the worked example below.

**In a hurry?** Download one ZIP and double-click one file: [the front page's quick start](../README.md#quick-start).
By hand, with [steps 1 to 4](#install) done: `python dashboard/scdash.py open`.

**Just one page?** Four of its sections are also [on the web](https://bshehram.github.io/starcitizen-moza-hotas/) by themselves (Daylight, ores,
blueprints, contracts), with no Python and no dashboard behind them, on a phone too. With the repo here, `python dashboard/scdash.py page` lists them and
`python dashboard/scdash.py page daylight` opens one. [The pages](../docs/README.md) says how to get only the file.

**Contents:**
[What you need](#what-you-need) ·
[Install](#install) ·
[The screen at a glance](#the-screen-at-a-glance) ·
[The views](#the-views-and-when-each-shows) ·
[Alerts and timers](#alerts-and-timers) ·
[The desk panel](#the-desk-panel-and-hand-picks) ·
[The rig reference](#the-rig-reference-and-find) ·
[The ship band](#the-ship-band-and-its-mode-cell-optional) ·
[Settings](#settings) ·
[The joystick check](#the-joystick-check) ·
[The service](#the-service-and-starting-at-sign-in) ·
[The window](#the-window) ·
[With the game and the launcher](#with-the-game-and-the-launcher) ·
[Telemetry](#optional-the-telemetry-stream) ·
[Rig reader](#optional-the-rig-reader-moza-only) ·
[Session recorder](#optional-the-session-recorder) ·
[Claude terminal](#optional-the-claude-terminal) ·
[Plan file](#optional-a-plan-file) ·
[Looking back](#looking-back-timeline-and-replay) ·
[Troubleshooting](#troubleshooting) ·
[New PC](#moving-to-a-new-pc-or-reinstalling-windows) ·
[Uninstalling](#uninstalling) ·
[For developers](#for-developers)

## What you need

- **Windows 11.** The dashboard is built and used on Windows 11; Windows 10 has not been tried.
- **Star Citizen**, installed with the RSI Launcher and started once, so that its `LIVE` folder
  (usually `C:\Program Files\Roberts Space Industries\StarCitizen\LIVE`) holds a `Game.log`.
  If the game will not start after a fresh Windows install, see [Troubleshooting](#troubleshooting).
- **Python 3.12 or newer** from python.org (the dashboard is built and tested on 3.12). Python 3.12 and
  3.13 also need one small package, `zstandard` ([step 3](#3-the-packages)); 3.14 and newer need none.
- **Microsoft Edge**, which comes with Windows, or Google Chrome: the dashboard's window is one of
  them in app mode. Any browser tab can show the page too.

Nothing else is required. Optional:

- **A second monitor**, standing in portrait (1080 x 1920) or lying flat (1920 x 1080). Without one
  the window opens on your main screen.
- **The game's telemetry stream**, for the ship band and your aUEC balance: one switch in the
  game's options, and one small program to build on Cloud Imperium Games' own SDK
  ([Optional: the telemetry stream](#optional-the-telemetry-stream)).
- **The MOZA rig** (AB6 base with the MHG grip, and the MTQ throttle), for the rig reference's
  pages and the rig reader. The joystick check at launch expects it by default; with other hardware
  you list your own devices or turn the check off ([The joystick check](#the-joystick-check)).
- **Claude Code**, for the terminal panel.

## Install

The quick way is `Install.cmd`: [the front page's quick start](../README.md#quick-start). The steps below are the
same thing by hand.

After the quick way, two of them are still yours: pinning the shortcut to the taskbar (in step 6), and the side
monitor (step 8). The repo's root folder is then `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`. Unless
`Install.cmd` saw both of my MOZA devices, it has turned the joystick check off; to have it check your own stick,
see [The joystick check](#the-joystick-check).

Every step below says how to check that it worked (*Check*) and what running it a second time
does (*Again*): every step is safe to repeat. Run the `python` commands in PowerShell from the
repo's root folder, with plain `python` (not `python -I`, which hides packages installed for your
user).

### 1. Python

Install Python 3.12 or newer with the python.org installer, for your user, with **Add python.exe to
PATH** ticked. It brings `pythonw.exe`, which the dashboard's shortcut and its logon task run (no
console window).

*Check:* `python --version` says 3.12 or newer. *Again:* nothing to do once it does.

### 2. The repo

Clone it anywhere. A public repo needs no sign-in:

```powershell
cd <the folder you want it in>
git clone https://github.com/bshehram/starcitizen-moza-hotas.git
cd starcitizen-moza-hotas
```

(`gh repo clone bshehram/starcitizen-moza-hotas` does the same if you use the GitHub CLI. Use the
HTTPS address: an SSH one needs a key set up with GitHub.)

**The way with the fewest steps** is to clone it *as* the game's mappings folder: the dashboard, the
force feedback and SC Guide then find the game by themselves, and with the same MOZA rig as mine the
game can load the profile `MOZA.xml` from it. It changes none of your bindings:

```powershell
cd "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\user\client\0\controls"
git clone https://github.com/bshehram/starcitizen-moza-hotas.git mappings
```

The clone refuses a `mappings` folder that already holds files, such as your own saved control
profiles: move them out first, and back in afterwards. The folder is inside the game's `USER` folder: if
you ever delete that one to fix trouble with the game, the repo goes with it, and everything the dashboard has
saved. Only never put a second copy of `MOZA.xml` in it: the game lists every profile file it finds in the
mappings folder, subfolders included, and shows a copy as a second "MOZA (1)".

*Check:* `git status` in the repo says "On branch main". *Again:* the clone refuses the folder once
it exists; update it with `git pull` instead.

### 3. The packages

Only on Python 3.12 or 3.13; with 3.14 or newer, skip this step. From the repo's root folder:

```powershell
python -m pip install -r tools/requirements.txt
```

The dashboard itself uses Python's standard library only. When it starts, it builds the list of the
game's actions for the rig reference's Find page from the game's own archive (again only when the
game or the profile has changed), which needs the `zstandard` package on a Python older than 3.14
(without it, Find's *Actions* list says why it could not be built). Pillow, the other package,
is only for drawing the repo's reference cards again.

*Check:* `python -m pip show zstandard` names a version (on Python 3.14 or newer it is not
needed). *Again:* pip says "Requirement already satisfied".

### 4. Tell it where the game is

Skip this step when the repo *is* the game's `controls\mappings` folder (step 2's second way): the
dashboard then finds the `LIVE` folder from its own place. Anywhere else, name the folder once, with
your own path, and open a new PowerShell:

```powershell
setx SCDASH_LIVE "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE"
```

Or give it in the dashboard's settings file, which wins over that variable:

```powershell
New-Item -ItemType Directory -Force dashboard\data | Out-Null
Copy-Item dashboard\config.example.json dashboard\data\config.json
notepad dashboard\data\config.json
```

and change `"live": null` to your `LIVE` folder, with forward slashes (or doubled backslashes):

```json
"live": "C:/Program Files/Roberts Space Industries/StarCitizen/LIVE",
```

[`config.example.json`](config.example.json) explains every setting; a key you leave out of
`config.json` takes the value shown there. `dashboard\data\` is git-ignored: your settings and play
data never leave your PC through the repo.

*Check:* after step 5, `status`'s `Log` line names the `Game.log` in that folder. *Again:* copying
the example again replaces your settings with the defaults: edit the file instead.

### 5. Start it, and look

```powershell
python dashboard/scdash.py start
python dashboard/scdash.py status
```

`start` runs the dashboard's service in the background (no window) and waits until it answers.
Open http://127.0.0.1:47826/ in any browser to see the page; with no game running it shows Idle.

*Check:* `status` begins `Running:` with the page's address. *Again:* a second `start` finds the
running one; a second `stop` says it is not running.

### 6. The window's shortcut

```powershell
python dashboard/scdash.py open
python dashboard/scdash.py shortcut --desktop
```

The first opens the dashboard's window; the second, with that window open, writes
`dashboard\SC Dashboard.lnk` and a copy on your Desktop, each carrying the window's taskbar identity
(it prints `Taskbar identity: ...`). Both run `open` through `pythonw`, which starts the service if
needed and opens the dashboard's own window. Then pin the Desktop copy to the taskbar: right-click
it, **Show more options**, **Pin to taskbar** (the same menu has **Pin to Start**; dragging it onto
the taskbar works too). Pinned this way, the button and the open window are one taskbar button with
the dashboard's icon. Run without the window open, `shortcut` still writes the files, without the
identity, says so and exits with code 3: open the window and run it again before pinning.

*Check:* the shortcut opens the dashboard's window (with a second monitor connected, full screen on
it), on the pinned button; `python dashboard/scdash.py status` reads `Taskbar   one button`. *Again:*
both files are written again; a taskbar pin made before a reinstall has to be made again.

### 7. Start at sign-in (recommended)

```powershell
python dashboard/scdash.py install --print   # the task it would register; changes nothing
python dashboard/scdash.py install
python dashboard/scdash.py start
```

`install` registers one task in the Windows Task Scheduler, **SC Dashboard**: at each sign-in, and
every five minutes after it, it runs `pythonw.exe dashboard\scdash.py run --background` in the
repo's folder, as you and with your ordinary rights; a copy that finds the service running exits at
once. If the scheduler will not take the task without administrator rights, `install` puts
`SC Dashboard service.lnk` in your Startup folder
(`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`) instead and says so: that starts the
service at sign-in, but nothing restarts it. It never asks for administrator rights. More in
[The service, and starting at sign-in](#the-service-and-starting-at-sign-in).

*Check:* `status`'s `Autostart` line reads `the logon task "SC Dashboard" (registered; installed
...)`. The five-minute look begins at your next sign-in: sign out and in once, and the service runs
without a `start`. *Again:* `install` replaces the task with the same one. `uninstall` takes it
away (a running service keeps running).

### 8. The side monitor

In Windows' display settings, give the side monitor a scale of 100 % and the orientation it stands
in (portrait for 1080 x 1920). The page is laid out for 1080 x 1920 or 1920 x 1080 at 100 %; other
scales have not been tried. To have the window open on it by itself when the game starts, set
`with_game` in the `"window"` block of `dashboard\data\config.json` (step 4 shows how to make the
file), then run `stop` and `start`:

```json
"with_game": "side",
```

Change the value inside the `"window"` block the file already has (the copy of
`config.example.json` holds one); do not add a second `"window"` block: with a key written twice,
the settings pop-up refuses to save.

`"side"` opens the window only on a second display of 1920 x 1080 or 1080 x 1920, never over the
game ([With the game and the launcher](#with-the-game-and-the-launcher)).

*Check:* `status`'s `Window` line begins `with the game side`. *Again:* nothing changes.

### 9. A first look with the game running

Start the game from the launcher. The window opens on the side monitor (with step 8), or open it
with the shortcut. At the main menu the dashboard shows Preflight, with the joystick check; once
you are in the game world it follows you. With hardware other than my MOZA pair, set up
[the joystick check](#the-joystick-check) first, or Preflight stays red. `status` shows every part
at work:

```text
Running: pid 9120, http://127.0.0.1:47826/, up 41 min (live mode)
  Game      running since 7:02 PM
  Window    with the game side; ...
  Telemetry streaming on port 2942
  Source    sdk (CIG's bridge feeds the page)
  Bridge    connected; sdk sc-5.0.4; frames 8210; exits 0
  Terminal  on (config.json); Claude running for 3 min 10 s, the window attached
  Autostart the logon task "SC Dashboard" (registered; installed ...)
  ...       (and about ten more lines: Log, Session, Memory and others)
```

The `Telemetry` and `Terminal` lines show those parts only once you have set them up (the optional
sections below); without them, they say why they are idle or off.

**Optional, after the install:** [the telemetry stream](#optional-the-telemetry-stream) (the ship
band), [the Claude terminal](#optional-the-claude-terminal), [the rig reader](#optional-the-rig-reader-moza-only)
(MOZA only), [the session recorder](#optional-the-session-recorder) and [a plan file](#optional-a-plan-file).

## The screen at a glance

<a href="screenshots/view-now-portrait.png"><img src="screenshots/view-now-portrait.png" width="380" alt="The Now view in portrait, with the status strip at the top, the view in the middle and the event feed at the bottom"></a>

*Now, from a real session with an example plan.*

From the top:

1. **The status strip.** The time and date; the game's state ("In game", "Quantum travel", "Main
   menu", "Game starting", "Preflight failed", "Downed", "Dead", "No game running"); the joystick
   check, PASS or FAIL (a quiet "other order" when the joysticks are listed in an unusual order,
   and a gray "Off" when you have turned the check off);
   the session's length, or "Last played" with a date when no game runs; where you are ("To ARC-L4"
   while traveling); your aUEC balance (with the telemetry stream); and your ship, or "On foot". At
   its right end, the controls you click: **Live**, the **menu** button, **Rig reference**, and the
   **gear** for settings. In portrait, and in narrower windows, the strip takes two rows.
2. **The ship band** (with the telemetry stream, while you sit in a seat): the ship's
   readings, on one row in landscape and two in portrait ([The ship band](#the-ship-band-and-its-mode-cell-optional)).
3. **The alerts.** At most three, the most severe first: the first in full, the next ones a line
   each, and past three a single "+N more" line naming their kinds.
4. **The view**, one at a time, chosen by the dashboard ([The views](#the-views-and-when-each-shows)).
5. **The feed**: the latest events from the log, newest at the bottom (three to six lines, by the
   view and the window).
6. **The terminal region**, with the Claude terminal on: a band across the bottom in portrait (a
   quarter of the height), a column at the right in landscape.

When the page loses its connection to the service for 2 seconds, a red "no connection" banner takes
the strip's place and the rest is dimmed, since its figures are then stale.

The page never takes the keyboard's focus by itself, and nothing on it needs the keyboard.

## The views, and when each shows

The dashboard decides by a fixed order of rules, the first that fits winning:

1. no game running: **Idle**;
2. the game starting, or at the main menu: **Preflight**;
3. downed or dead: **Combat** when a combat contract is active, otherwise **Now**, with a red alert
   on top either way;
4. a quantum target chosen and not yet reached: **Travel**;
5. at a leg of your plan's current run: the view the leg names (plan file only);
6. at a place your plan has a sell list for: **Selling** (plan file only);
7. two or more active contracts of different kinds, none pinned and none worked since the newest
   accept: the **Contracts** screen, the contract tracker (every contract held, the one the
   dashboard follows, what each wants next);
8. on an active contract: its kind's view (**Combat**, **Cargo**, **Salvage**, **Mining**, or
   **Mission** for any other kind);
9. in the pilot seat of a ship with one job (a mining ship, a salvage ship): that job's view;
10. seated in your own ship with no single job (the Gatac Hyūn), with the ship band's stream and the
    rig reader on: the view the throttle's mode knob says, **Mining** or **Salvage**;
11. with no plan run current, on foot at a station: **Selling** for 15 minutes after a sale logged
   there, in the same stay; **Refinery** for 20 minutes after you land at a station with a refinery,
   once you have left the pilot seat, when you mined earlier in the session or the log saw an order
   complete there;
12. with no plan run current and no active contract, for two hours after a commodity buy: **Cargo**;
13. anything else: **Now**.

**Without a plan.** The dashboard does not need a plan file. Pick up to six ores in the ore table
(**Ores** in Mining's head, or from the desk panel), each with a lowest quality if you want one, and
pick a place in the place chooser when the log does not say where you are; after a log-in it offers
the place you were last seen at, which one click takes. Mining then shows your picked ores as cards
(half cards from four picks on), or with nothing picked the place's rarest ores first, each with
where else it is found, its best price, what it crafts and the refinery bonus. A picked ore's card
(and its row in the ore table, opened) also has its **best spots**, its top three places to mine it
with the share of rocks there and a refinery with its distance, and its **MODULES** line: the mining
modules to fit for that ore, and the sets to change to when a rock reads impossible, with how much
harder a rock each can break ("?" where it cannot be worked out). The MODULES line is worked out
for the Drake Golem's Pitman laser. Travel says what the
destination holds of them, Refinery and Selling list them with this station's bonus and price, Now
gives a digest of the place, and Idle lists your picks. While a plan run gives Mining its targets, a
switch over the cards shows your picks instead.

**The control blocks are my MOZA bindings, and hidden at first.** With **Rig controls** on Show in
the settings pop-up, Travel, Mining, Salvage, Combat and Cargo list the controls for the job in hand,
Travel's arrival steps can say "Turn the mode knob to Mining (knob detent 4)", and Cargo names the key that
requests a landing. Those controls are this repo's MOZA profile (`MOZA.xml`), so leave them hidden on other
hardware.

You can always pick a view by hand ([The desk panel](#the-desk-panel-and-hand-picks)), and one
view, **Crafting**, is never chosen by a rule, nor are **Daylight** and the three status pages, **Ship**, **Me** and **Game**:
you pick them yourself. Each view
fits itself to its window: when room runs out it drops its least important blocks first, and a list
it shortens says how many rows it left out ("+ 3 more"). Only a very small window makes a view
scroll.

**Preflight**, at the main menu: the joystick check, with the devices the game listed. Red, with
an alert, when a device it expects is missing. Which devices it expects is a setting
([The joystick check](#the-joystick-check)). Below the list, a row says whether an Xbox controller
is connected, by USB cable or over Bluetooth, as Windows sees it now. It is only a note: a
controller not found never turns Preflight red.

<a href="screenshots/view-preflight-portrait.png"><img src="screenshots/view-preflight-portrait.png" width="360" alt="The Preflight view passing, with the list of joysticks"></a>
<a href="screenshots/view-preflight-fail-portrait.png"><img src="screenshots/view-preflight-fail-portrait.png" width="360" alt="The Preflight view failing, red, with its alert"></a>

*Left: passing, from a real session. Right: failing, staged from one of the repo's test logs.*

**Travel**, during a quantum jump: the destination, a count-up "Since the target was set", and
your plan's run legs.

<a href="screenshots/view-travel-portrait.png"><img src="screenshots/view-travel-portrait.png" width="360" alt="The Travel view"></a>

*From a real session with an example plan.*

**Daylight**, by hand only: where it is light. Pick one of 27 planets and moons in Nyx, Stanton and Pyro, and every known place
on it says whether it is light or dark there, for how many minutes, at what time that changes, the local time by its sun, and what
kind of ground it stands on, where the game's files say so (desert, forest, snow and so on), with a word about trees. The places in light come first, the ones with the most
light left at the top, then the dark ones, the first to get light at the top. The bar beside each place is one day there from now
on: high is light, a slope is dusk or dawn, the line at the foot is dark. Your own places, where you are, where you are heading and your
job sites, stand over the list. On Nyx I you choose between its eight regions (press one for its places), the guild halls,
the hostile sites and all of them; elsewhere the list holds every place. **No trees** keeps only open ground, and the search
field finds a place or a town on any of the bodies.

**Local time** turns the question around: "I want 22:00 where I land." Pick one of the 24 hours, and each place says how long until it
is that hour there and when that is by your own clock, the soonest first. A place that is there about now stands on top, with the
stretch of minutes it may be, as wide as the times may be off. The hour is framed on each bar, so you see whether it is light then;
where the sun never sets, a small sun beside the time says so. The hour goes together with everything else you pick.

<a href="screenshots/daylight-portrait.png"><img src="screenshots/daylight-portrait.png" width="380" alt="The Daylight view on Nyx I: its guild halls, the ones in light first, each with its ground, its local time and the minutes until that changes"></a>

*Over a sample log, the view opened by hand.*

The times are worked out from the game's own files and are not shown by the game, so they can be a few minutes off. The line beside the
planet's name says how far to trust them: "Not checked" is a planet nobody has compared with the sky yet, up to 30 minutes off. When
the sun rises or sets where you stand, buttons such as **Sun is up** set that planet's clock right. In play the same light is said
over the place's name at the top of the page, and on Nyx I in a **Daylight** panel in Travel, Now and the views of a job, whose button
**All halls** opens this view on the guild halls.

The same list in a terminal, or from a shortcut of your own, with no service needed:

```powershell
python dashboard/scdash.py sun "Nyx I"                                          # its places: light or dark, until when, the local time
python dashboard/scdash.py sun "Nyx I" --region "Planters Claim"                # one region's; a part of the name will do
python dashboard/scdash.py sun "Nyx I" --halls                                  # the guild halls; --hostile for the hostile sites
python dashboard/scdash.py sun Hurston --ground desert                          # one kind of ground, or no-trees
python dashboard/scdash.py sun "Nyx I" --region "Planters Claim" --local 22:00  # when it is 22:00 there next, and how light it is then
python dashboard/scdash.py sun "Nam's Hub" --time "9:00 PM"                     # one place, at 9 PM by your PC's clock
```

`--local` goes by the place's own clock, on which the sun is highest at noon; `22`, `10pm` and `"10:30 pm"` work too. `--time` goes by your PC's. The filters go
together. A long list stops at 60 places, taken from every region in turn; `--all` prints every one.

**Mining**, at a mining spot or in a mining ship: your plan's targets, or your picked ores as cards
with their best spots and MODULES line (*Without a plan*, above), and the scan readings the
place can give, from the game's own records, sorted so that a number on your ship's scanner can be
looked up at a glance: each ore's rocks at each cluster size, with your targets and anything within
1 % of them marked. The dashboard cannot read the scanner itself: you read the number off the
cockpit and find it in the list. The rig's mining controls are listed beside it.

<a href="screenshots/view-mining-portrait.png"><img src="screenshots/view-mining-portrait.png" width="360" alt="The Mining view in portrait with its scan readings"></a>
<a href="screenshots/view-mining-landscape.png"><img src="screenshots/view-mining-landscape.png" width="640" alt="The Mining view in landscape: the ore's readings, its best spots, and every reading the place can give"></a>

*From a real session with an example plan, in portrait and in landscape.*

**Salvage**, at a salvage leg or in a salvage ship: the scan readings for salvage (hull pieces,
scrap fields and derelicts) and the rig's salvage controls. No real log of a salvage session
exists yet, so this view has been seen only staged.

<a href="screenshots/view-salvage-portrait.png"><img src="screenshots/view-salvage-portrait.png" width="360" alt="The Salvage view"></a>

*Staged from one of the repo's test logs, with an example plan.*

**Combat**, on a combat contract: the contract's current objective first, with its pay, marked
"est." when it is a community estimate rather than the game's own figure (the line under it names
the estimate's source and date). Beside it, what the game's records hold about the contract: whether
it can be flown alone ("Not soloable" when not), what to expect (waves, the groups you will meet,
how many people), when the targets are marked, and on foot the site, read "In the open", "Partly
indoors", "Indoors" or "?" (not known), and whether its own people are hostile. In a ship it shows
the tally of the fight (destroyed, crippled, lost, the newest three by name), your ship's stock
guns, missiles and shields from the game's records, and, with the ship band, the countermeasures
left; on foot, where you left your ship. Your newest crime shows with its weight, felony or
misdemeanor. With no contract held, it shows a card for each contract family you picked in the
contract table ([The desk panel](#the-desk-panel-and-hand-picks)), so you can see what each would
bring before you accept one. Downed
or dead on a combat contract, it turns to the downed screen under the red alert; with no combat
contract the dashboard shows Now under that alert instead.

<a href="screenshots/view-combat-portrait.png"><img src="screenshots/view-combat-portrait.png" width="360" alt="The Combat view with a contract"></a>
<a href="screenshots/view-combat-downed-portrait.png"><img src="screenshots/view-combat-downed-portrait.png" width="360" alt="The dashboard after a death: the red alert, and the ship that was lost"></a>

*Both staged from the repo's test logs.*

**Cargo**, on a hauling or courier contract, or for two hours after a commodity buy: the current
stop (what to load or unload there), the stops of every cargo contract you hold, grouped by place,
with what is still to deliver against your ship's cargo grid, the haul the game's records give the
contract shown, its pay ("est." as on Combat), and what you earned this session. For trading: a
card for each good you picked in the goods table, with its buy and sell prices, the margin and an
estimate for your ship's grid; with no good picked, what the terminal where you stand sells that
pays more elsewhere; and this session's commodity buys and sales. Travel, in turn, says which
drop-offs and pickups wait at the destination, and what its terminals buy and sell of your goods.

<a href="screenshots/view-cargo-portrait.png"><img src="screenshots/view-cargo-portrait.png" width="360" alt="The Cargo view"></a>

*Staged from one of the repo's test logs.*

**Mission**, on any other contract: the contract and its objectives with the current one marked,
"Go next" (where the current objective sends you), and your other active contracts.

**Contracts**, when you hold two or more contracts of different kinds and have worked none since
the newest accept: the contract tracker. Every contract you hold, a row each: its objective, its
progress, where it sends you, its pay and reputation, and the game's records on it (lawful or not,
whether it can be flown alone), and for a job from a guild hall's board, which the mobiGlas does not show, the hall's board. The one the dashboard follows is marked. **Pin** on a row makes the
dashboard follow that contract, and its kind's view comes back; **Unpin** gives the choice back.

<a href="screenshots/view-mission-portrait.png"><img src="screenshots/view-mission-portrait.png" width="360" alt="The Mission view"></a>

*Staged from one of the repo's test logs.*

**Refinery**, at a plan leg at a refinery, or at a station with a refinery after you mined (rule
11): your refinery orders and their countdowns.

<a href="screenshots/view-refinery-portrait.png"><img src="screenshots/view-refinery-portrait.png" width="360" alt="The Refinery view"></a>

*From a real session with an example plan.*

**Crafting**, by hand only (the desk panel): a card for each blueprint you picked in the blueprint
table, up to four. Each card gives the blueprint's kind and craft time, what it needs (each ore or
part with its amount and lowest quality, where the ore is found and its refinery bonus, and the
needs the recipe lets you choose between marked "A choice"), which qualities move which of the
item's figures, and the contract families that hand the blueprint out, with the chance. Two
buttons act on it: **Pick its ores** picks the card's ores for Mining and the ore table (in place of
yours when that would pass six), and **Start a timer** adds a quick timer for the craft time. A
contract family's row opens the contract table on it. With nothing picked, the view shows the
blueprint table itself.

**Trade**, by hand (the desk panel), and by itself for 15 minutes after you use a commodity kiosk on foot, while the
trade desk is on and nothing more important claims the screen: the best margins for one SCU, the best three trades
inside the star system you are in and the best three from it to another. Each row gives the margin a SCU, the largest
figure, with the percent; where to buy and where to sell, each price with its age and source; the buy kiosk's stock; and
whether SC CargoDeck agrees. The trade desk's one button asks for Cargo's routes and these margins together, and **Pin**
makes a trade Cargo's pinned run. With the trade desk off, the view says so.

**Selling**, at a place your plan has a sell list for, or after a sale (rule 11): the list, and what you sold there this
session. The log gives a commodity sale's quantity as a bare number with no unit, so the view
shows it "as logged" ("Sold Quantanium (12 as logged) for 104,300 aUEC").

<a href="screenshots/view-selling-portrait.png"><img src="screenshots/view-selling-portrait.png" width="360" alt="The Selling view"></a>

*From a real session with an example plan.*

**Ship**, **Me** and **Game**, by hand only, with [the telemetry stream](#optional-the-telemetry-stream) on: everything else the
game's telemetry sends. Ship has the flight figures, the doors, the power, the warning lamps, the flight assists, each
weapon and the ship's settings; Me your vitals, the air and gravity around you, and your seat; Game the frame times, the network
and the server. They show what the game says once a second, and "?" for a reading it does not send. A window too small for
all of it drops the least important sections and names them at the foot. Where a live view leaves its lower part empty, the same
readings stand there: flight and doors in a ship (weapons and warning lamps first on Combat), vitals and surroundings on foot.

**Now**, everywhere else: your plan's next step, the materials it needs, what the plan says to do
here, and the soonest timer. Without a plan it shows where you are, your latest contract and your
timers. While you are injured, a line under its top row names the newest injury ("Severe injury:
left arm, tier 2") until a med bed or a respawn clears it; and in its "Picked" block, the
blueprints you picked get a line each with what they need ("+N more" past two).

**Idle**, with no game running: a summary of your last session (how long you played, the places,
contracts done, aUEC from sales, deaths). With [the session recorder](#optional-the-session-recorder)
on, a **Last known** block gives your balance and the ship you last sat in, with its fuel, each
with the time it was last read. A fleet block says where each ship of the fleet was last seen in
the log: retrieved, destroyed, or the place you left its seat, with the time. The fleet is
mine, the `fleet` list in `dashboard/reference/ships.hand.json`; there is no setting for yours yet.

<a href="screenshots/view-idle-portrait.png"><img src="screenshots/view-idle-portrait.png" width="360" alt="The Idle view with the last session's summary"></a>

*From a real session's log, after the game had closed.*

## Alerts and timers

<a href="screenshots/alerts-strip.png"><img src="screenshots/alerts-strip.png" width="640" alt="The alerts row: one alert in full and the next ones a line each"></a>

*Staged from one of the repo's test logs.*

**Alerts** run across the top of the view. Some stay while their cause lasts, with the game
running: a missing joystick at launch (red), downed (red), dead (red), the hangar queue past twice
its estimate (amber), monitored space down (amber). The others stay for a fixed time, counted from
the moment in the log, so a restart of the dashboard raises nothing old: quantum destination
obstructed (amber, 2 min), a crime against you (red, 5 min), CrimeStat up (amber, 10 min), a crime
committed or a fine (amber, 5 and 3 min), a vehicle impounded (amber, 10 min), a contract failed or
withdrawn (amber, 5 min), a severe or critical injury (amber, 5 min), a ship lost (amber, 5 min),
a server crash (red) or an inactivity kick (amber, 5 min), a refinery work order complete (green,
10 min), a blueprint received (green, 5 min), and pay received (green, 2 min).

With [the telemetry stream](#optional-the-telemetry-stream) on, the game's own readings raise alerts
too, for as long as they last: low blood oxygen, low health, hunger, thirst, a body too cold or too hot,
radiation, intoxication, and low hydrogen fuel (each amber, then red), low quantum fuel (amber), and an
incoming missile (red). Each waits three seconds before it shows. The missile does not wait, and stands
first among them, but it can still light up to a second after the game's own warning.
`"alerts": {"stream": false}` in `data/config.json` (then `stop` and `start`) leaves them out.

**The x.** An alert, the plan's note and a pop-up message each carry a small gray **x**: a click
hides the box while the same thing still holds. It shows again when it changes or comes back later,
and nothing new is ever hidden. The dashboard keeps
what you dismissed in its saved state, so a reload, a restart and a second window all agree. The
"+N more" line, the red "no connection" banner and the notes that belong to one screen have no x.

**Timers** are of two kinds. Your plan's timers (a refinery order's ready time, for example) come
from the plan file. **Quick timers** you add yourself from the desk panel, with a name if you like
and a duration of 5, 10, 15, 30, 60 or 120 minutes; at most ten at once, each dropping out of the
list 30 minutes after it is due. A "work order completed" notice in the log marks a refinery timer
at that station done only when the timer was due by then (within about five minutes), the
earliest such first; a timer still counting down stays as it is.

## The desk panel and hand picks

<a href="screenshots/desk-panel-portrait.png"><img src="screenshots/desk-panel-portrait.png" width="380" alt="The desk panel open, with the views to choose from, a quick timer and what is picked"></a>

*From a real session; the quick timer was added for the picture.*

The **menu** button in the status strip opens the desk panel:

- **The views**, to pick one by hand. The one shown is marked, and the one the rules would
  choose is tagged "auto". A view you pick stays until the situation changes (a new jump, leg,
  contract, ship, place or session) or until you click **Back to Live**. While it is shown, a quiet
  bar above the alerts says what Live would show, with the way back.
- **Quick timers**: type a name (or leave it as "Timer"), then click a duration. Each timer in the
  list has a remove button.
- **Picked**: what you picked by hand. The ores, each with its lowest quality, and the place share
  one way to the ore table and one **Clear**. Below them come the contract families, the goods and
  the blueprints you picked in their own tables, each with the way to its table and its own
  **Clear**, and the contract you pinned, if any, with the way to the Contracts view and a **Clear**.

**What each pick does.** You pick in four tables, each opened from **Picked**:

- **The ore table** (also **Ores** in Mining's head): every ore, with where it is found, its best
  price, what it crafts and its refinery bonus. Tick up to six, each with a lowest quality (600 to
  950, or any), and pick a place in the place chooser when the log does not say where you are. An
  opened row shows the ore's best spots and its MODULES line. Mining shows your ores as cards, and
  Travel, Refinery, Selling, Now and Idle say what they mean there
  ([Without a plan](#the-views-and-when-each-shows), above).
- **The contract table**: every contract family in the game's records, with who gives it, what it
  needs, whether it can be flown alone, its risk and its pay ("est." where it is a community
  estimate, with the source and date in the table's head). Tick up to six, each with a hardest tier
  if you want one. The **Solo** filter, on when the table opens, hides the families that cannot be
  flown alone at all. Combat shows the families you picked as cards while you hold no contract.
- **The goods table** (also from Cargo's head when it has nothing else to show): every commodity,
  with its buy and sell prices and their dates, and the filters **Sold here** and **Bought here**.
  Cargo shows a card for each good you picked, and Travel and Selling say what the destination's
  and this place's terminals pay for them.
- **The blueprint table**: every player blueprint, with its kind and craft time, a name search, and
  the filters by kind and **Has a contract family**. Pick up to four: the Crafting view shows them.

And on the Contracts view, **Pin** on a contract makes the dashboard follow it.

**Live**, in the strip, gives the choice back to the dashboard. A click the service could not
take is said at the bottom right of the page for a few seconds, and the controls are free again.
Nothing needs the keyboard, and the page never takes the focus by itself. A click on it does give
its window the focus, as with any window: click back into the game (or Alt+Tab) for the game's
keyboard and mouse.

## The rig reference and Find

<a href="screenshots/rig-reference-portrait.png"><img src="screenshots/rig-reference-portrait.png" width="380" alt="The rig reference: the grip's front diagram beside its list of controls, one row opened"></a>

*Rig reference: the MOZA grip's front, one row opened.*

**Rig reference**, in the strip, shows the controls of this repo's MOZA rig: eight pages (grip
front, grip side, base; keypad, dials, levers, right module, left module) and **Find**. Each page is
the manufacturer's diagram, its buttons numbered, beside the list of what each control does. Point
at a row to see its button ringed on the diagram, or the other way round; click either to see the
control's job in every mode. The mode filter (All, Flight, Mining, Salvage) opens on the mode the
dashboard thinks you are in: under Mining or Salvage the controls that change their job are drawn
in the accent color (blue by default; it follows the base color) and the ones that do nothing there are gray. The reference stays open until you click **Live**.

It shows my MOZA rig and profile. With other hardware, leave it closed: nothing else
depends on it.

<a href="screenshots/rig-find-portrait.png"><img src="screenshots/rig-find-portrait.png" width="360" alt="Find with a search typed, listing the matching controls"></a>
<a href="screenshots/rig-actions-portrait.png"><img src="screenshots/rig-actions-portrait.png" width="360" alt="Find's Actions list: the game's actions with their labels, defaults and the rig's bindings"></a>

**Find** lists every control; type a button number or a word to narrow it. Its second list,
**Actions**, has every action the installed game lists, bound on the rig or not, with the game's
own label, its default binding and, when the rig binds it, the control that carries it. The service
builds that list from the installed game's own files: at each start it checks whether the game or
the profile has changed since the list was built, and builds it again if so. On a Python older than
3.14 that needs the `zstandard` package (step 3). This works for any player: the game's actions and defaults are the game's, only the "bound" marks
are the MOZA profile's.

## The ship band and its MODE cell (optional)

<a href="screenshots/band-portrait.png"><img src="screenshots/band-portrait.png" width="640" alt="The status strip and the ship band with every cell"></a>

*The strip and the ship band; the readings are staged.*

With [the telemetry stream](#optional-the-telemetry-stream) on, a band under the status strip shows
your ship's readings while you sit in a seat, and the strip shows your aUEC balance. Its cells, in
order:

- **MODE**, with **Flight** under it: the ship's mode (below), and Coupled or Decoupled (amber when
  decoupled).
- **Shld** and **Hull**: the shields and the hull, each a meter and a percentage. On a ship with two or
  four shield faces, a small mark shows each face and the weakest is named beside it.
- **H2**: hydrogen fuel, a meter and a percentage (amber under 20 %, red under 10 %), with a **QT**
  row for quantum fuel under it. 0 % is an empty tank; with the engines off, hydrogen is a dash and the QT
  row goes, since the game does not say then what is left.
- **Speed**, in m/s (a dash during a quantum jump, when the game's figure is frozen), with a row under it
  while you are in an armistice zone or have a CrimeStat.
- **Gear**: Up, Down or Moving, with a **VTOL** row under it on a ship whose VTOL the stream has
  shown moving. A ship you sit in with its VTOL already in gets the row once its VTOL moves, unless
  a ship of its kind moved its VTOL earlier while the dashboard was running.
- **Lights** and **LAMP** (light amplification): On or Off. A **Doors** row comes under Lights while a
  door is open: OPEN, amber unless the ship is landed. The locks are not shown: what the game sends about
  them never changes, whatever they do. No row means
  closed.
- **Pwr**: four lamps, the master power and the weapons, thrusters and shields power. Shields read
  off in NAV mode, which is normal. The master power lamp has not been compared with the cockpit
  yet. Under them, **G-SAFE** is lit while G-force safety is limiting the ship: it goes dark during a boost
  and a quantum jump, with the engines off, and when you switch it off.
- **Decoy** and **Noise**: the countermeasures left.
- **No new readings**, with a triangle, at the end when the stream has gone quiet (the band then
  dims, and goes after 10 seconds).

**The MODE cell** shows the ship's master mode and, with [the rig reader](#optional-the-rig-reader-moza-only),
the seat's operator mode: "SCM" or "NAV" alone until a mode control is pressed after you take the
seat; "SCM/GUN", "SCM/MSL", "SCM/SCN", "NAV/GUN" and so on with both; "MINING" or "SALVAGE" in
those modes. A question mark stands where the dashboard cannot tell what the game did: "SCM/?" or
"NAV/?" after a press, or a switch between SCM and NAV, whose result the game's files do not
settle, and "?" alone when the master mode is not known either. NAV's quantum mode reads
"NAV/QTM". Since Star Citizen 5.0 the game's stream says both parts itself, and the cell shows the game's
word; its master part is amber while the ship is still switching over. Where the game sends no word, the
dashboard works it out: "SCM" and "NAV" from the quantum drive's warning light and the power flags, the
operator part from the rig's own button presses, read
against the modes each ship's pilot seat has in the game's files. Before 5.0 both parts were
compared with the cockpit in one ship, the operator part with the MTQ's mode knob and the master
part with switches between SCM and NAV. The stick's missile toggle has not been compared yet, and
in one long run of many knob and toggle presses the cell at some point did not match the game, a
case not yet pinned down: treat the cell as a guide, not a certainty.

Long values make the band wrap onto a second line rather than cut a reading. The band is not
drawn at the main menu, on foot, or with no game running.

## Settings

### The settings pop-up

<a href="screenshots/settings-portrait.png"><img src="screenshots/settings-portrait.png" width="380" alt="The settings pop-up"></a>

The **gear** at the end of the status strip (and the Settings button of the note beside a layout
drawn smaller) opens a pop-up with these settings:

| Setting | What it does |
| --- | --- |
| **Force feedback** | Switches the AB6 force feedback, and opens its *Strength and effects* window. Shown only once [that service](#optional-force-feedback) has run here. |
| **Base color** | The page's color: type it and press Apply or Enter ([below](#the-base-color)). |
| **Appearance** | Dark, Light or System. |
| **Layout** | Follow the window, Landscape or Portrait. |
| **Rig controls** | Hide (the default) or Show my stick and throttle controls on Travel, Mining, Salvage, Combat and Cargo. The rig reference keeps them all. |
| **Claude terminal** | [Off or On](#optional-the-claude-terminal). |
| **Frame rate capture** | [Off or On](#optional-the-frame-rate-capture). |
| **System stats** | [Off or On](#optional-the-stats-panel), with the numbers that turn a value amber or red under **Stats colors**. |
| **Trade desk** | On (the default): Cargo and Trade have a button that asks open community price sites for the best trades. Nothing is asked until you press it. |

Each choice goes to the dashboard's service, which writes that one key into
`data/config.json` (making the file if there is none) and reads it back; every open dashboard
window then follows. Nothing on the page changes until the service has it, and a choice it refuses
is put back, with the reason under it. These are taken while the service runs; every other setting is
read when it starts, so run `stop` and `start` after changing one by hand.

### The base color

The page takes its colors from one setting, `theme.base`: red, green and blue, each 0 to 255,
written the way MOZA Cockpit shows an LED color, so the screen can match your rig's lights.
`"0,0,255"`, the default, is blue; `"0,255,0"` is green. Only the color's hue and saturation are
used: how light each part of the page is stays as designed, so every text keeps its contrast, and
red, amber and green keep their meanings under every base. A base with no color (white, any gray,
black) gives a gray page with the look's own accent. `"rgb(0, 255, 0)"`, `"#00FF00"` and
`[0, 255, 0]` are accepted too; anything else is refused with a note in `data/service.log`, and the
page takes the default.

```json
"theme": { "base": "0,255,0" }
```

### Dark, light or system

<a href="screenshots/look-light-portrait.png"><img src="screenshots/look-light-portrait.png" width="360" alt="The Now view in the light look"></a>

*The light look, from a real session with an example plan.*

A second key beside it, `theme.appearance`, picks the look: `"dark"` (the default), `"light"` (a
light page: the same layout and the same contrast between every pair of colors, the ground light
and the text dark), or `"system"`, which follows the browser's light or dark setting, and so
Windows' app mode in the dashboard's own window. Alerts, the failed preflight and the "no
connection" banner look the same in every look: red, amber and green on their own dark fills. On
the light page the small status marks (the joystick check's PASS, a red line in the feed, a gain or
a loss) take a deeper shade of the same color, so they can be read on a light ground. A word other
than these three is refused with a note, and the page takes the dark look; a refused `base` leaves
the appearance as it is, and the other way round.

```json
"theme": { "base": "0,255,0", "appearance": "light" }
```

The light look needs Microsoft Edge or Google Chrome 123 or later (Firefox 120, Safari 17.5): an
older browser cannot read the stylesheet's two-look colors (current versions are far newer).

These two are picked up while the service runs: an open page recolors itself, with no reload,
within a second or two while the game runs and within about ten seconds when it does not.
`start --base 0,255,0` (and `run`, `replay`) uses a color for that run alone, and the file's base
color is then not read (its appearance still is). While the service already runs, `start --base`
starts nothing and says the color was not applied: stop the service first. `status` shows the base
in use, where it came from, and the appearance.

### Landscape or portrait

The page has a landscape and a portrait layout. By default it takes the one that fits the shape of
its window. `page.orientation` can choose one instead: `"auto"` (the default, follow the window),
`"landscape"` or `"portrait"`.

```json
"page": { "orientation": "portrait" }
```

<a href="screenshots/layout-note-landscape.png"><img src="screenshots/layout-note-landscape.png" width="640" alt="A portrait page drawn smaller in a landscape window, with its note"></a>

*Portrait forced in a landscape window: drawn at 56 %, with its note.*

In a window of that shape the page fills it as usual. In a window of the other shape (portrait in a
landscape window) the page is drawn as it would be on the side monitor turned that way, 1080 x 1920
or 1920 x 1080, made smaller to fit and centered, with a note beside it giving the layout and the
size: a portrait page in a 1920 x 1080 window is drawn at 56 %. Its text is then smaller than the
page's usual 18-pixel minimum. The picture is never turned on its side: for a monitor stood on end,
turn the display in Windows' display settings, and the page follows the window by itself. A word
other than these three is refused with a note in `data/service.log`, and the page follows the
window. Like the theme, it is picked up while the service runs, and `status` prints it on its
`Layout` line.

### The joystick check

When the game starts, it lists the joysticks it found (the `Connected joystick` lines near the top
of `Game.log`). The dashboard checks that list against the devices you expect: PASS or FAIL in the
strip's joystick cell and on Preflight, and a red alert when one is missing. A device that was
switched off, or still starting, when the game started is not listed, and the game will not see it
until you restart the game, so the check catches it before you fly. A different order in the list
is only a quiet note.

The devices it expects are a setting, `joysticks.expected` in `data/config.json`. Its default is
my MOZA pair, the AB6 stick base and the MTQ throttle (leaving the key out keeps it), so
with any other hardware Preflight stays red until you change it. You can:

- **List your own devices.** To see their names, run `python dashboard/scdash.py timeline` after
  a launch and read its `Sticks` line (with the repo outside the game's mappings folder, set
  `live` first, step 4, or add `--live "<your LIVE folder>"`), or find the `Connected joystick0: <name>  {<GUID>}` lines
  near the top of `Game.log`. Then list each device you want checked, in the order the game
  usually lists them, for example:

  ```json
  "joysticks": { "expected": [
    { "label": "Stick",    "name": "Example Flight Stick", "guid_prefix": null },
    { "label": "Throttle", "name": "Example Throttle",     "guid_prefix": null }
  ] }
  ```

  with your devices' own names in place of the examples. `label` is the short name the page uses
  (in the alert too: "Throttle not detected" when one device is missing; two or more are counted,
  "2 devices not detected"); 1 to 24 characters, no two the same, ignoring case. `name` is the
  device's name as the game lists it, 1 to 128 characters, matched ignoring case. `guid_prefix` is
  the first 8 hex digits of the GUID in braces on that line (any case), or `null` (or left out) to
  match by the name alone; a device matches by its name or by its GUID prefix, either one
  is enough. Keys that start with `_` are comments. At most 8 entries, and one joystick in the
  game's list stands for one entry only, so two identical sticks need two entries. The list's order
  is the usual order: another order still passes, with the quiet "other order" note.
- **Or turn the check off** with an empty list, `"joysticks": { "expected": [] }`: Preflight then
  never fails on joysticks, no alert is raised, the strip's joystick cell shows a gray "Off", the
  Preflight view's head reads "Joystick check off", and `timeline` prints "OFF:".

A list that breaks any of these rules is refused whole: the MOZA pair stands, the Preflight view
says so in a quiet line under its head, and `data/service.log` gets one note saying why. The service reads the setting when it starts, so run
`python dashboard/scdash.py stop` and then `start` after a change. `timeline` reads the same list
from `dashboard/data/config.json`, and says on its error output when it refused one.

### The settings you may want

Every setting, with its default and a full explanation, is in
[`config.example.json`](config.example.json). To change one by hand, copy that file to
`data/config.json` (step 4) and edit the copy; a key you leave out takes its default. The settings
on this page are shown with their block, such as `"theme": { ... }`: in a copy of the example, which
has every block already, change the value inside the block that is there, and never add the block a
second time (a key written twice makes the settings pop-up refuse to save). These are the ones a
player usually changes:

| Setting | Default | What it does |
| --- | --- | --- |
| `live` | `null` (the `SCDASH_LIVE` variable, else found from the repo's place) | The game's `LIVE` folder, when the repo is not the game's mappings folder (step 4). |
| `port` | `47826` | The page's port on 127.0.0.1 (1,024 to 65,535). |
| `joysticks.expected` | the MOZA AB6 and MTQ | The joysticks the launch check expects; an empty list turns it off ([The joystick check](#the-joystick-check)). |
| `window.with_game` | `"off"` | `"side"` or `"always"` opens the window when the game starts ([With the game](#with-the-game-and-the-launcher)). |
| `window.close_after_game_minutes` | `5` | Closes the window the service opened this long after the game exits; 0 never. |
| `window.close_with_launcher` | `false` | Also closes it when the RSI Launcher exits, whoever opened it. |
| `window.close_launcher_after_quit` | `false` | Asks the launcher's window to close after you quit the game. |
| `window.restore_during_game` | `true` | Brings the dashboard's window back when it was minimized while the game runs. |
| `window.browser`, `window.profile` | `null` | The window's browser and its profile folder ([The window](#the-window)). |
| `theme.base`, `theme.appearance` | `"0,0,255"`, `"dark"` | The colors (above; also in the pop-up). |
| `page.orientation` | `"auto"` | The layout (above; also in the pop-up). |
| `page.controls` | `"show"` | `"hide"` leaves the controls off the activity views (also in the pop-up). |
| `telemetry.enabled` | `true` | `false` leaves the game's telemetry stream alone ([Telemetry](#optional-the-telemetry-stream)). |
| `telemetry.capture` | `false` | `true` records the stream to files on this PC ([Telemetry](#optional-the-telemetry-stream)). |
| `alerts.stream` | `true` | `false` raises no alerts from the game's telemetry stream (oxygen, hunger, fuel, a missile); the log's alerts stay ([Alerts and timers](#alerts-and-timers)). |
| `rig_input.enabled` | `false` | `true` reads the MOZA rig's mode buttons ([Rig reader](#optional-the-rig-reader-moza-only)). |
| `record.enabled` | `false` | `true` keeps a recording of each run of the game ([Session recorder](#optional-the-session-recorder)). |
| `terminal.enabled` | `false` | The Claude terminal (also in the pop-up). `terminal.program`, `terminal.brief` and the rest are in [Claude terminal](#optional-the-claude-terminal). |

The other keys of `config.example.json` are for tuning, and its own text explains each: the game's
program name (`game_process`), how often the log is read, the game looked for and the state saved,
the size of `data/service.log`, how many session summaries are kept (`sessions_keep`), and the
Claude terminal's other settings. Only the pop-up's settings and `record.enabled` are
taken while the service runs; for every other one, run `stop` and `start`
after the change.

### Settings file details

The service reads `config.json` with or without a byte-order mark (Windows PowerShell 5.1 saves
one). A value outside its allowed range, or of the wrong kind, takes the default, with a note in
`data/service.log`.

When the pop-up saves a choice, the service writes the whole file again: every value, every comment
key and the order of the keys stay, but blank lines go, a group written on one line is spread over
several, and a number may come back spelled another way (`1.50` as `1.5`). A file it cannot write
back exactly is left alone, and the pop-up says why: one that is empty or not JSON, holds a key
written twice or a `NaN`, has `"theme"` as something other than a group, or is over 1 MB, or would
be once written out again (the indent makes a file written on one line larger). Fix or remove it,
then try again. A service started with `--base` keeps its base color fixed, and the pop-up says so;
the others still change.

One choice goes out at a time: a click on another setting while one is on its way is not sent, and
the pop-up says so under it. A refusal that arrives after the pop-up was closed is said at the
bottom right of the page. If you save `config.json` in an editor in the same few milliseconds as a
click in the pop-up, your save can be replaced by the service's copy with the one setting changed;
a save made a moment apart from a click is never lost.

## The service, and starting at sign-in

```powershell
python dashboard/scdash.py install           # the service starts when you sign in to Windows
python dashboard/scdash.py install --print   # shows what it would register, and changes nothing
python dashboard/scdash.py uninstall         # takes it away again
```

`install` registers one task in the Windows Task Scheduler, called **SC Dashboard**. It runs the
service (with `pythonw`, so no window) each time you sign in, as you and with your ordinary rights,
and looks again every five minutes: if the service has stopped or crashed, it starts it again; if it
is running, the extra start exits at once. The five-minute look begins at your next sign-in. A
`stop` stays stopped: the five-minute look sees the stop marker and does nothing, until you `start`
again. With the task installed, `start` and `open` ask the scheduler to start the service, so the
scheduler always knows the copy that runs.

`install` reads the task back from the scheduler and checks every setting. If the scheduler will not
take the task without administrator rights, `install` puts a shortcut in your Startup folder instead
and says so: that starts the service at sign-in, but has no five-minute look. It never asks for
administrator rights. Running `install` again replaces the task (a task of the same name that is not
this dashboard's is left alone, and `install` says so); `uninstall` removes the task (or the
shortcut) and the record of it in `data/task.json`, and leaves a running service running (`stop`
stops it). `status` has an `Autostart` line, which says when the task points at a Python that is no
longer there (after a Python upgrade that moved it): run `install` again then.

**The service's commands:**

```powershell
python dashboard/scdash.py start      # starts it in the background (no window) and waits until it answers
python dashboard/scdash.py status     # is it running, is the game seen, its memory and CPU, the view and the plan
python dashboard/scdash.py stop       # stops it; it stays stopped until the next `start`
python dashboard/scdash.py run        # the same in the foreground, until Ctrl+C
```

Repeating a command is safe: a second `start` finds the running one, a second `stop` says it is not
running. With no game running the service only looks for the game every 10 seconds. It reads the
game's files and never writes them, and reads the game's own telemetry stream, through Cloud Imperium
Games' client on 127.0.0.1, only as [Telemetry](#optional-the-telemetry-stream) says. It listens on your PC alone (127.0.0.1),
and runs below normal priority, so it gives way to the game. Each command's options are in its
help: `python dashboard/scdash.py <command> --help`.

## The window

```powershell
python dashboard/scdash.py open              # starts the service if needed, then opens the window
python dashboard/scdash.py open --portrait   # the same, shaped for a monitor stood on its end
python dashboard/scdash.py open --landscape  # the same, shaped for a monitor lying flat
python dashboard/scdash.py open --main       # on the main screen even with a second display
python dashboard/scdash.py close             # asks the window to close; Setup runs it before it takes the dashboard away
python dashboard/scdash.py shortcut          # writes dashboard/SC Dashboard.lnk, which runs `open`
python dashboard/scdash.py shortcut --desktop   # ... and puts a copy on your Desktop
```

`open` shows the page in Microsoft Edge's app mode (Google Chrome if Edge is missing): a window
with no tabs, address bar or toolbar, and its own button on the taskbar. If the service is not
running, `open` starts it first, as `start` does (it also clears a stop marker). If the window is
already open, it says so and opens nothing; a page open in an ordinary browser tab does not count,
so the window still opens beside it.

- **With one screen**, the window opens in the middle of the main screen, sized so the page gets
  1920 x 1080, or as much as the screen has room for. Move it and resize it as you like. With the
  layout set to Landscape or Portrait ([Landscape or portrait](#landscape-or-portrait), or the
  settings pop-up), the window takes that shape, so the page fills it at full size: 1080 x 1920 for
  Portrait. `--portrait` (1080 x 1920) and `--landscape` (1920 x 1080) shape the window whatever the
  layout says; when that is the other shape, `open` says the page is drawn smaller in it, and how
  much (in a message box when it runs without a console, as from a shortcut you gave the flag; the
  usual shortcut passes none). On a screen with no room for the layout's shape (Portrait on a
  1920 x 1080 screen) the window is as large as fits, the page is drawn smaller in it, and `open`
  prints that with no message box: the page shows its own note. With "Follow the window" the window
  is 1920 x 1080 unless `--portrait` is given.
- **With a second screen connected**, it fills that screen, in whichever way the screen stands
  (F11 leaves full screen, Alt+F4 closes the window), whatever the layout says: the layout only
  picks how the page is drawn there, and "Follow the window" is the one that fits the screen.
  `--portrait` and `--landscape` mean nothing there. `--main` keeps it a window on the main screen
  instead, shaped as with one screen. It has been used on a side monitor standing in portrait,
  where the page got the whole 1080 x 1920; full screen in landscape, and turning the monitor while
  the window is open, have not been tried. If the dashboard's browser was already running, the new
  window opens where that browser puts it, and `open` says so: close the dashboard window and open
  it again to move it.
- **Another browser:** `--browser chrome.exe` (or the full path to the program), or set it once as
  `window.browser` in `data/config.json`; `--browser` wins over the setting. It has to be a Chromium
  browser. A name without a folder is looked up where Windows records installed programs and then in
  the folders of your PATH, never in the current folder, and a drive letter with no folder after it
  (`C:chrome.exe`) is not taken either; a batch file (`.bat`, `.cmd`) is refused when one of its
  arguments holds a character the command prompt would read as a command (`& | < > ^ %` or `"`).
- **Two `open` at once** (a double click on the shortcut) open one window: the second waits for the
  first and then finds the window open. If the window's browser is running but its page is not
  connected yet (it is still loading, or the service has just restarted), `open` waits about ten
  seconds for the page before it opens another.

**The shortcut, for the taskbar.** `shortcut` writes `dashboard/SC Dashboard.lnk`. It runs `open`
through `pythonw`, so no console window appears; if something goes wrong (no browser, the service
will not start) you get a message box, and the problem is also written to `data/service.log`. A
pinned shortcut and the window share one taskbar button only when both carry the same taskbar
identity (Windows' AppUserModelID). The browser gives the window its identity; `shortcut` reads it
from the open window and writes the same on the shortcut, so the order is: open the window, run
`shortcut --desktop`, then pin the Desktop copy (step 6). Without the window open it writes no
identity and exits with code 3. `status` says how it stands, in one line: `Taskbar   one button`,
`not pinned yet`, `two buttons` (a shortcut, or the pinned button, carries another identity or none:
run `shortcut --desktop` with the window open, unpin the old button and pin again), `the window is not
open`, or `not known` with the reason. The identity can change if you set another `window.profile`
folder or the dashboard falls back to Chrome; `status` then says `two buttons`. A shortcut holds the
full paths of Python and of this folder, so it is never committed (`*.lnk` is in the repo's
`.gitignore`): make it again with `shortcut` after Python or the repo moves. Its icon is
`scdash.ico`, made by `make_icon.py` (needs Pillow), which also writes the same art into the page as
its icon line, so the window shows it too (a small 16 pixel version, a little soft on an unpinned
button).

**The window's browser profile.** The window runs from a browser profile of its own, in
`%LOCALAPPDATA%\scdash\browser`, outside this repo and the game folder: it holds the window's own
cache and remembers where you put the window, and nothing in it is shared with your everyday
browser. It is started with the options that stop a new profile from going online by itself
(updates, sync, first-run pages). To remove it, close the dashboard window and delete the folder,
for example in PowerShell:

```powershell
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\scdash\browser"
```

The next `open` makes a fresh one.

Before each start of the window's browser, when no browser is running from the profile, `open` and
the service write two entries into the profile's `Local State` file, and an empty `First Run` file
when there is none. They record, as the browser itself would, that your Windows password is not
blank, dated 2100 so that the answer is never older than your password. Without them the browser
finds out by trying a Windows sign-in with an empty password: a Chromium browser does that on a
new profile, and again after a password change, and each try counts as a failed sign-in. Nothing else in the profile is touched: the window's place and the page's own
settings stay as they are. If the file cannot be prepared (it is not valid JSON, say), nothing is
started and the message says why.

A `window.profile` setting must be a full path outside this repo
and the game folder, and not your browser's own profile (the `User Data` folder of Edge, Chrome,
Brave, Vivaldi or Chromium, or any `User Data` folder a Chromium browser has used): anything else is
refused with a message that names the setting. The window's browser starts below normal priority,
so it gives way to the game, as the service does (the browser sets the priority of the helper
processes it starts itself).

## With the game and the launcher

Settings under `"window"` in `data/config.json` make the service follow the game. The service
reads them when it starts, so run `stop` and `start` after a change. `status` shows a `Window` line
with what it decided last.

- `"with_game"`: `"off"` (the default: only `open` and the shortcut open the window), `"side"`
  (open it when the game starts, but only on a second screen of the side monitor's size, 1920 x 1080
  either way up, beside the main one; with any other screens it opens nothing, so it never goes full
  screen over the game) or `"always"` (with one screen too, on the main screen, shaped by the layout
  setting as `open` shapes it). The service never brings the window to the front: the game keeps the
  foreground. Whether the stick and throttle still reach the game while another window has the
  keyboard has not been tried.
- Only a game start the service sees opens the window. A service that starts while the game is
  already running (after a restart) opens nothing by itself: open the window with the shortcut
  then.
- `"close_after_game_minutes"`: how long after the game exits the service asks the window to close,
  as Alt+F4 would (default 5; 0 never). If the game starts again in the meantime, the window stays.
  Only a window the service opened itself is closed then: one you opened with `open` or the
  shortcut, or one the service found already open, is left alone (the RSI Launcher's exit is
  different: see `close_with_launcher`). Nothing is ever forced shut.
- `"close_with_launcher"`: `true` also asks the dashboard's window to close when the RSI Launcher
  exits, whoever opened it: the service, `open`, the shortcut or you. The window is told from every
  other window by the browser profile folder it runs from (see "The window's browser profile"), never
  by its title, so no other Edge window is touched, and a dashboard tab in your everyday browser is
  left alone. The close is asked as the launcher's last process ends, within about a second, once
  per exit: the service waits on the launcher's processes with handles that can only wait (they
  read and change nothing), and looks for the launcher every 5 seconds or so as well. Two things
  follow. The launcher closes and comes back by itself while it starts (once seen back 3.4 seconds
  later): that closes a window you opened before play, and the window comes back with the game.
  And a window stays open when the service started after the launcher had already gone (that run
  never saw a launcher exit), until a launcher is started and quits. A launcher that comes back
  undoes its exit while the game runs. If the game is still running when it exits, nothing happens
  until the game exits, and the window closes at once instead of after the delay above. A launcher that only hides in the tray is still running. `false` (the
  default) never looks for it. `"launcher_process"` names its program (`"RSI Launcher.exe"`).
- `"close_launcher_after_quit"`: `true` asks the RSI Launcher's main window to close, as a click on
  its X does, after you quit the game: once per quit the service read in the log as it happened
  (never in a replay, and never a quit read later, after a restart), within 20 seconds of the quit,
  once no game process is running and only while the launcher's window is in front and not
  minimized. A game started again in those 20 seconds ends the wait with nothing sent. With the
  launcher's Window Behavior set to quit when its window is closed, the launcher then exits (and
  `close_with_launcher` closes the dashboard's window); with the launcher's default it hides to the
  tray. Every quit closes it, a quit meant to relaunch too. It is the one message the service ever
  sends to a window that is not the dashboard's. `false` (the default) sends nothing.
- `"restore_during_game"`: `true` (the default) brings the dashboard's window back to its screen about 5
  seconds after it was minimized while the game runs, without taking the keyboard or mouse from the game,
  unless you minimize it again within a minute or its screen is the one the game is on; `false` leaves it.

## Optional: the telemetry stream

Since Star Citizen 5.0 the game has an official, documented telemetry service: a data stream on your
own PC with your aUEC balance, your health and surroundings, and, in a ship's seat, its fuel, speed, gear,
shields, doors, power and much more. The dashboard shows it in the ship band, the alerts, the quantum part
of Travel, the place and law on Now, the contract you track in the game, and three pages of their own
(Ship, Me and Game). It reads the stream through one small program, the *bridge*, built on Cloud
Imperium Games' (CIG's) own Star Citizen SDK. I run with it on. To switch it on:

1. Build the bridge, once, with the game closed. It needs Rust, Microsoft's C++ build tools and
   `protoc`: [three installs](../scsdk/README.md#build-the-bridge). Then:

   ```powershell
   python tools/scsdk.py build
   ```

   *Check:* `python tools/scsdk.py check` ends with `bridge: built`. *Again:* after a `git pull` that
   brings a newer SDK; `check` says so.
2. In the game, open *Options*, then *Comms, FOIP, VR & Head Tracking*, and set *Game Telemetry* to
   *Yes*. *Game Telemetry Debug Info* adds the server's figures. Leave *Game Telemetry Actions* off:
   nothing here needs it.
3. That is all. The game makes a passphrase for it, which the bridge reads from the game's own
   settings file and gives to CIG's client, never keeping or showing it. The dashboard itself never
   sees it.

Know what it means: while the game runs, a program on your PC that has the passphrase can read the
stream, not only the dashboard, and CIG say the service may change between releases.
The dashboard works fully without it.

`"telemetry": {"enabled": false}` in `data/config.json` (then `stop` and `start`) makes the
dashboard leave the stream alone whatever the game does; a `telemetry` value there that cannot be
used, or a `config.json` that cannot be read when the service starts, leaves it alone too. The
bridge connects only on 127.0.0.1, to the port the game announces (2942 unless you changed it),
runs only while the game runs, and only reads. A replay never starts it.

*Check:* with the game running, `status`'s `Telemetry` line says `waiting` in the menu and `streaming
on port 2942` once you are in the world, and the `Bridge` line under it `connected`. `refused ... wants a
passphrase and none was found` means *Game Telemetry* is still off in the game's options; `no bridge:
... not built` means step 1 is still to do; `off: ...` names the setting that turned it off here.

**A recording of the stream.** `"telemetry": {"capture": true}` has the bridge record what the game sends to
`data/telemetry/capture/`, in CIG's capture format: a file of its own for each start of the bridge, so
usually one for each launch of the game, at most 512 MB each. A file holds everything the stream sends,
your handle and balance too, and stays on this PC: delete the files you no longer need. An older
`config.json` may still say which of two readers to use (`"source"`): there is one now, and the word is
not read.

## Optional: the rig reader (MOZA only)

With the MOZA rig, the dashboard can read which operator mode your seat is in from the rig's own
buttons, for the band's MODE cell: the MTQ throttle's mode knob and the stick's missile and laser
toggles. It reads the two devices as USB devices, found by their USB ids alone, opened shared and
read only: nothing is ever sent to a device, and Windows, MOZA Cockpit and the game are left as they
are. It runs only while the game runs, after the game has found its joysticks, and costs about
0.2 % of one processor core.

It is a guess with a stated rule, not something the game sends: a mode shows only after a press in
the current seat, and is dropped at every seat change. A press made while another window is in front
makes the operator part unknown until the next knob detent made with the game in front. No button or
process id is stored or logged, unless you turn on the [session recorder](#optional-the-session-recorder),
which keeps the presses (never a process id).

It is off by default. To turn it on, set this in `data/config.json`, then `stop` and `start`:

```json
"rig_input": { "enabled": true }
```

A value that cannot be used leaves the devices alone, and `data/service.log` says why, as does
`status --json` (its `rig_input` block's `detail`); plain `status` prints no rig line then.
`status --json`'s `rig_input` block also has what it reads. A replay never reads it.

## Optional: the session recorder

The dashboard can keep a recording of each run of the game, to look back on afterwards with Claude:
the rig's presses and releases and coarse axis movement (with the rig reader on), what the dashboard
showed (the view, the MODE word, the band, the alerts' kinds), the game's telemetry readings as they
change (with the telemetry stream on), and the service's own marks (the game starting and stopping,
the window opening and closing, how many keys you typed in the Claude panel, never what). One file
per run goes in `dashboard/data/record/`, which git ignores, and nothing is sent anywhere. A
recording never holds the wallet balance, the stream's text fields (vehicle, seat, manufacturer,
weapon names), process ids, window titles or anything you type.

A recording starts when the game starts and ends about five and a half minutes after it exits. One
holds at most 64 MB or a million lines, and the folder keeps at most 200 recordings, 512 MB in all,
none older than 30 days. In a test with a stand-in for the game it added under 0.1 % of one
processor core, within the measurement's noise.

It is off by default. To turn it on, set this in `data/config.json`:

```json
"record": { "enabled": true }
```

Unlike most settings, this one is also read while the service runs: `false` ends a recording at
once, and `true` starts one when the game is running. It is not in the settings pop-up. A value that
cannot be used leaves it off, and `data/service.log` says why, as does `status --json` (its `record`
block's `why_off`). `status --json`'s `record` block also shows the newest recording and its counts.
A replay never records. To read the recordings, run `python dashboard/scdash.py record`
([Looking back](#looking-back-timeline-and-replay)).

## Optional: the frame rate capture

Settings has a **Frame rate capture** row, Off or On. On, the dashboard measures the game's frame rate
while you play, through PresentMon (installed with its service; nothing to start by hand), and when you
quit it reads the run per place: how fast the game ran at each place you stayed a minute or more, and
whether the graphics card or the processor held it back. Everything stays in `dashboard/data/frames/` on
this PC. The row's help line says what it is doing: "Waiting for the game", "Capturing since 7:30 PM",
or why it cannot ("PresentMon is not installed ..."). `python dashboard/scdash.py frames last` prints
the newest readings, and `status` has a `Frames` line. It is off in a fresh copy; `"frames": {"enabled":
true}` in `data/config.json` turns it on, as the row does.

## Optional: the stats panel

Settings has a **System stats** row, Off or On, after Frame rate capture. On, the bottom row splits in
two: the Events feed on the left, and on the right a panel that tells at a glance how the game runs and
how hard the PC works, sampled once a second while a dashboard window is open. It shows the frame rate
(largest), the graphics card's temperature and load and the processor's load, then what holds the frame
rate back (GPU-bound or CPU-bound), the 1 % low and the frame time, the card's power against its limit,
its memory, the PC's memory, the processor's power, a graph of the frame rate over the last five
minutes, and the game's graphics settings (renderer, resolution, upscaler, preset, VSync, refresh rate).
The frame rate needs the frame rate capture on and the game running; until then it shows "–" and why.

A value is green while healthy, amber with a triangle and a word near its limit, and red with an octagon
and a word at it. The amber and red numbers are changed in Settings, under **Stats colors**: type a number
and press Enter, or leave the row, and it is saved; **Reset to recommended** puts every one back to the
recommended numbers. The settings box is drawn smaller when it would not fit the window (never under 12 px);
only in a short window does it still scroll. A value that cannot be read shows "?", and if the panel hears nothing for a few
seconds every value turns to "?" rather than show an old number. There is no processor temperature:
Windows does not offer one without a driver.

In portrait the bottom row is taller with the panel on (the views above it give up 120 px) and the feed
shows ten lines. In landscape the panel fits the feed's own height: the frame rate and the three main
values, and without the Claude terminal's column also the rest as one line of items. Under the rig
reference it is a single line. Nothing is written to disk. It is off in a fresh copy; `"stats":
{"enabled": true}` in `data/config.json` is the same as On.

## Optional: force feedback

When the force feedback service for the MOZA AB6 base is installed ([its README](../ffb/README.md)),
the dashboard shows it and switches it. Nothing of it shows while the service is not installed.

- **The ship band** has an **FFB** row under LAMP: a filled square and "Live" while effects play, an
  empty square and the reason while they do not (not in front, not seated, switched off, and so on), a
  red mark on a fault, "Dry run" when the service runs without sending force, and "?" when its state
  is not known.
- **Settings** opens with a **Force feedback** part: Off / On, a line that says what the service is
  doing, a line when its settings file is not valid, and **Strength and effects**, which opens a window
  of its own: the switch, the overall strength, and one row per effect with its own Off / On and
  strength. The cap line under them says how much of the base's force the service may ever send,
  whatever is set here.

<a href="screenshots/ffb-effects.png"><img src="screenshots/ffb-effects-top.png" width="560" alt="The top of the Strength and effects window: the switch, the overall strength, and the first ten effects, each with its Off / On and its strength"></a>

*The first ten of the 33 effects, with example settings. The picture opens the whole window.*

A change is written to the service's own settings file, and the service follows it within two seconds.
No control on the rig switches force feedback; the dashboard and the service's `set` command do.

## Optional: the Claude terminal

The terminal region beside the views (below them in portrait) can run Claude Code in the repo's
folder. It is **off** until you turn it on: **Claude terminal** in the settings pop-up, Off or On.

**Install Claude Code.** First see whether it is already there: `claude --version` in a new
PowerShell window. If not:

```powershell
winget install --id Anthropic.ClaudeCode -e --source winget --scope user
```

This installs one `claude.exe` and a link to it in a folder on your PATH
(`%LOCALAPPDATA%\Microsoft\WinGet\Links`). It does not update itself:
`winget upgrade Anthropic.ClaudeCode` does. Then sign in once, in an ordinary terminal, where its
sign-in link can open your browser: open a new PowerShell window in the repo's root folder, run
`claude`, follow its sign-in, answer its question about trusting the folder, and type `/exit`.
(Whether the sign-in also works inside the dashboard's panel has not been tried: a link there does
not open on a click.)

The service looks for `claude.exe` in the folders of its own PATH each time it starts Claude, never
in the current folder. A service that was started before the install does not have the new PATH
entry: sign out of Windows and in again, so that the logon task starts it afresh (whether a `stop`
and `start` through the task is enough has not been tried). If `claude.exe` is somewhere else
(Anthropic's own install script puts it in `%USERPROFILE%\.local\bin`, which is not on PATH), give
its full path as `"terminal": {"program": "<full path>"}` in `data/config.json`, then `stop` and
`start`.

*Check:* `claude --version` prints a version; after you turn the panel on, Claude starts in it, and
`status`'s `Terminal` line says `on (config.json); Claude running for ..., the window attached`.
`Claude Code was not found` there means the service's PATH does not have it (above). *Again:* a
second `winget install` finds the package installed (and upgrades it when a newer one is out); the
sign-in is kept; choosing On again changes nothing.

**Using it:**

- **Turning it on or off** works at once, with no restart and nothing asked first, from the
  dashboard's window or from any browser tab showing the dashboard. Every open dashboard page then
  reloads itself (the pop-up closes with it). On: Claude starts in the dashboard's window with a new
  conversation. Off: Claude ends at once, and the views take the terminal's room. Its conversation
  is expected to stay in Claude Code's own `/resume` list, as after closing the window (not yet
  seen in use). The help
  line under the switch says this before you click.
- **By hand**, the switch is `"terminal": {"enabled": true}` (or `false`) in `data/config.json`,
  taken while the service runs (within about ten seconds, or a second or two while the game runs).
  Only `true` turns it on: any other value is off, and the service's log says why. The terminal's
  other settings (the program, its arguments, the brief) are read when the service starts, so change
  those with `stop` and `start`.
- **The brief.** Claude starts with a session brief: by default `prompts/SCBOT-DASHBOARD.md`, the
  one my own sessions use. `"brief": null` gives none, or name a file of your own inside
  the repo (a path relative to the repo's root). **Set `"brief": null`
  (or your own file) in the `"terminal"` block of `data/config.json` before you turn the panel
  on:** the default brief points Claude at my own SC Guide record and memory files, which your
  copy does not have.
- **Only in the dashboard's own window** (the one the shortcut opens, or the one that opens with the
  game). A plain browser tab still shows every view, and its terminal region says where the
  terminal runs. If the window itself says that, close it and open it again with the shortcut.
- **The keyboard.** The bar says where your keys go: "Typing here", "Click to type", or "Alt+Tab
  here to type". The dashboard never takes the focus by itself. While the window has the keyboard,
  the game is running and you are in a ship, the bar also says "Keyboard is here, not in the game".
  Whether the game still reads the stick and throttle then has not been tried; if it does,
  `"caution": false` in the same `terminal` block hides that line.
- **Keys** work as in a normal terminal, with a few exceptions. Shift+Enter makes a new line, Ctrl+C
  copies when text is selected (otherwise it interrupts), Ctrl+V pastes, and F11 is the window's full
  screen. Ctrl+W, Ctrl+N and Ctrl+T belong to the browser, not to Claude: Ctrl+W (deleting a word in
  many terminals) closes the window, and Claude ends a minute later. Links in Claude's output are
  not opened by a click. Selecting with the mouse works when the page is shown at full size. In a
  layout forced on a window of the other shape, or in a 4K browser tab, it is switched off, because
  it would select the wrong text there.
- **When Claude is not running** the last screen stays, dimmed, with what happened and what you can
  do, each choice a button and a key: start it, continue the last conversation, or start a new one
  after the service restarted. The small "End" button in the bar ends a Claude that no longer
  answers its own keys.
- The panel is drawn by **xterm.js** 6.0.0 and its fit add-on 0.11.0, kept unchanged in
  `web/vendor/xterm/` with their MIT licenses ([`THIRD_PARTY_NOTICES`](THIRD_PARTY_NOTICES)).
  Nothing is fetched from the internet.

## Optional: a plan file

A plan file, `data/plan.json`, makes the dashboard follow what you mean to do: the Now view's next
step and the materials it needs, a run's legs (each leg's place chooses a view), the sell lists
that open Selling at their places, your plan's timers (a refinery order's ready time), and the
targets Mining marks. [`plan.example.json`](plan.example.json) is an invented plan with one run of
each kind, and shows the whole format; its `_about` explains it.

The dashboard only reads the file, and reads it again whenever it changes, with no restart. A file
that is not valid keeps the last good copy, and a short notice on the page (and `status`'s `Notice`
line) says what was wrong or left out. Your plan is your own play data: it stays in `data/`, which
is never committed. Write yours by hand, starting from a copy of the example.

## Looking back: `timeline` and `replay`

`timeline` prints a short, readable account of a session in your local time: the joystick check,
where you went, ships, quantum jumps, contracts, refinery orders, trades, deaths, and how the
session ended.

```powershell
python dashboard/scdash.py timeline                           # the current Game.log
python dashboard/scdash.py timeline "03 Dec 26 (18 05 42)"    # a session, by part of its backup's name
python dashboard/scdash.py timeline --list --since 2026-12-01 # the sessions since a date
python dashboard/scdash.py timeline --json                    # the same as data
python dashboard/scdash.py timeline --all                     # with the minor events too
```

A session's name is its log backup's, such as `Build(13220821) 03 Dec 26 (18 05 42)`: the game's
build, then the day and the time it started. `timeline --list` shows them. Any part of one will do;
a part that more than one session's name holds is refused, with the matches listed.

Printed from the repo's sanitized test log (`python dashboard/scdash.py timeline
dashboard/tests/samples/run_a.log`), shortened:

```text
Session   Build(13220821) 26 Nov 26 (15 11 12)
Started   Thu Nov 26, 2026 3:11:20 PM (Pacific Standard Time)    game 4.10.201.48085
Server    pub_example_00000000_001
Sticks    1 MOZA AB6 FFB Base  2 MOZA MTQ Throttle Panel  3 Joystick (Razer Huntsman V3 Pro)
          PASS: AB6 is joystick 1 and MTQ joystick 2, as usual

   3:11:20 PM  Game started (build 13220821)
   3:13:32 PM  In the game world
   3:14:18 PM  At New Babbage
   3:16:55 PM  Boarded the Drake Golem
   3:19:04 PM  Quantum target: ARC-L4 Faint Glen Station, from New Babbage, fuel estimate 153,453
   3:22:51 PM  Arrived at ARC-L4 Faint Glen Station
   ...
   4:21:31 PM  Refinery order completed at MIC-L2 Long Forest Station
   ...
   4:37:29 PM  Left the server and quit the game

Summary
  Duration    1 h 26 min (in the game world 1 h 23 min)
  Ended       quit at 4:37:29 PM
```

`timeline` is a console tool for you alone: run on a real log, it prints the game server's name,
so don't paste its output anywhere public as it is.

`replay` serves the dashboard from a past session, at speed, on a port of its own (47827, so it
never meets the live one), in a temporary folder removed afterwards:

```powershell
python dashboard/scdash.py replay "03 Dec 26 (18 05 42)"                 # 1.5 minutes for the whole log
python dashboard/scdash.py replay "03 Dec 26 (18 05 42)" --speed 20      # 20 times faster than played
python dashboard/scdash.py replay "03 Dec 26 (18 05 42)" --plan dashboard/plan.example.json
```

Open http://127.0.0.1:47827/ to watch it. A replay never reads your own plan: it has none unless
`--plan` names a file, which it copies into its own temporary folder. It never reads the telemetry
stream or the rig.

`record` reads the session recordings the dashboard keeps in `dashboard/data/record/` (when
[the session recorder](#optional-the-session-recorder) is on) and prints what happened in a run of
the game: every press, the dashboard's mode word, the game's readings, the log's main events and
your Game Bar captures, in time order. It reads only; it prints to the console and writes nothing.
With `--checks` it also runs `tools/validate_actionmaps.py` for one item and keeps only its counts
line (`--no-validator` skips it).

```powershell
python dashboard/scdash.py record                 # the newest recording: the merged timeline (LOG, RIG, RULE, PAGE, TEL, SVC, CAP)
python dashboard/scdash.py record --list          # every recording: start, length, lines, dropped, how it ended, its log, captures
python dashboard/scdash.py record --checks        # 69 checks of the rig and the dashboard against the game, over every recording, each with its verdict and evidence
python dashboard/scdash.py record --checks --no-validator   # the same without running tools/validate_actionmaps.py
python dashboard/scdash.py last                   # the game's state when it was last known: balance, ship, fuel, place, each with its time
python dashboard/scdash.py last --all             # the same with every other value the recording kept
python dashboard/scdash.py last --list            # every recording, newest first, with the balance at its close
python dashboard/scdash.py last 2026-12-09 --json # one recording's own closing state (a piece of its name) as data
python dashboard/scdash.py record 2026-12-03 --json   # one recording (a piece of its name) as data
```

`last` reads only what the recorder kept on this PC (`dashboard/data/record/`), so it answers with the game closed; it prints nothing anywhere else.

`timeline`, `replay` and `record` find the game folder the way the service does: `--live` when you give
it, else the `live` setting of `config.json` (step 4), else the `SCDASH_LIVE` variable, else
from where the repo sits inside the game folder. So in a copy of the repo anywhere else, set
`live` once and every command above works as written. `--live "<your LIVE folder>"` on one
command, or a log file's path, still wins:

```powershell
python dashboard/scdash.py timeline --live "C:/Program Files/Roberts Space Industries/StarCitizen/LIVE"
python dashboard/scdash.py replay "03 Dec 26 (18 05 42)" --live "C:/Program Files/Roberts Space Industries/StarCitizen/LIVE"
```

A `live` value that is not a text (a number, say) is ignored with the line
`config: setting 'live' has the wrong type or is out of range; using None`, the same line the
service writes in its log.

## Troubleshooting

<a href="screenshots/offline-banner.png"><img src="screenshots/offline-banner.png" width="640" alt="The red no-connection banner in place of the status strip"></a>

*The "no connection" banner, staged by stopping the service for the picture.*

| What you see | Why | What to do |
| --- | --- | --- |
| A red "no connection" banner across the top of the page | The page has lost the service (stopped, restarting, or busy) | `python dashboard/scdash.py status`; if it is not running, `start` it, or open the shortcut. The page reconnects by itself and reloads after a restart. |
| Preflight red, "Preflight failed" | A joystick the check expects was not connected when the game started (a force-feedback base that is powered off or still starting is not listed), or your devices are not the ones the check expects (by default my MOZA pair) | Power the device and let it finish starting, then restart the game. With other hardware, list your devices or empty the list ([The joystick check](#the-joystick-check)). |
| The window opens on the wrong screen | The dashboard's browser was already running, so the window opened where that browser put it | Close the dashboard window and open it again with the shortcut. `--main` keeps it on the main screen. |
| `status`'s `Autostart` line says the task points at a Python that is no longer there | Python was upgraded or moved | `python dashboard/scdash.py install` again. Make the shortcut again too (`shortcut --desktop`). |
| Find's *Actions* list says it could not be built | No `zstandard` package (Python older than 3.14), or the game's folder was not found | `python -m pip install -r tools/requirements.txt`; set `live` (step 4); then `stop` and `start`. |
| The ship band never shows | *Game Telemetry* is off in the game's options, the bridge is not built, or `telemetry.enabled` is false | `status`'s `Telemetry` line says which ([Telemetry](#optional-the-telemetry-stream)). The band shows only in a seat. |
| The terminal says `Claude Code was not found` | The service's PATH does not have `claude.exe` | Sign out of Windows and in again, or set `terminal.program` ([Claude terminal](#optional-the-claude-terminal)). |
| The game will not start after a fresh Windows install | Its anti-cheat is not installed | In PowerShell opened as administrator, run the game's own `EasyAntiCheat_EOS_Setup.exe install <productid>` from `<your LIVE folder>\EasyAntiCheat\`, the id being the `productid` in the `Settings.json` beside it. This is the game's, not the dashboard's. |
| Your quick timers or hand pick are gone after a crash | The saved state was damaged | The dashboard renamed it to `data/state.damaged.json` and started afresh: your timers can be recovered from that copy. A later damaged file goes to `state.damaged-2.json` and so on; the first copy is never replaced. |
| `start` says the port is taken | Another program uses port 47826 | Set another `port` in `data/config.json` (1,024 to 65,535), then `start`. |

`data/service.log` has the service's own account of what it did and why; it is the first place to
look when something else is wrong.

## Moving to a new PC, or reinstalling Windows

Everything git tracks is on GitHub. These are not, and need a backup:

- **`dashboard\data\`**, the whole folder: your settings (`config.json`), the saved state with your
  quick timers, picks and dismissed alerts, the session records and recordings, your plan (`plan.json`), the service's log and the record of
  what `install` did.
- Anything else of your own you keep in the repo's git-ignored folders.

`git status --ignored --short` lists everything in the repo that is not on GitHub. Stop the service
first (`python dashboard\scdash.py stop`), so no file is copied half written. The
`SC Dashboard.lnk` shortcut need not be kept: step 6 makes it again.

If the repo sits inside the game's folder (step 2's second way), deleting the game's `USER` folder,
which a game patch sometimes asks for, deletes the repo with it: back up first.

If you use Claude Code in this repo, put the repo back at the same path: Claude Code keeps a
project's memory in a folder named after the project's path, so a repo at a new path starts with
none.

On the new install, follow [Install](#install), and copy the backed-up `dashboard\data\` into the
repo after step 2, before the service first starts. What in it refers to the old install sorts
itself out: `task.json` names a logon task this Windows does not have (`status` says so until step
7), a `stopped.json` left by the `stop` before the backup keeps automatic starts off until `start`
(step 7 runs it), and an old `run.json` is ignored, since its process is gone. With no backup the
dashboard starts with its defaults and makes the folder itself.

*Check:* `dashboard\data\` holds your `config.json`, if you had changed a setting. *Again:* the same
files are copied over themselves; stop the service first if it runs.

## Uninstalling

**Set up with `Install.cmd`?** Start menu, *SC MOZA*, *Setup*, *Remove*. It does all of this, and asks whether to
keep your settings and recordings. By hand:

```powershell
python dashboard/scdash.py stop
python dashboard/scdash.py uninstall
```

Then delete the repo's folder, and the items in the table below that you want gone. The dashboard
writes everything else in `dashboard\data\`. Outside the repo there are only these, all under your
own user (nothing needs administrator rights):

| What | Where | Made by | To remove it |
| --- | --- | --- | --- |
| The logon task | the Task Scheduler's **SC Dashboard** (or `SC Dashboard service.lnk` in your Startup folder) | `install` | `uninstall`, which also removes `data\task.json` |
| The window's browser profile: its cache, and where you put the window | `%LOCALAPPDATA%\scdash\browser`, or the folder the `window.profile` setting names | the first window | delete the folder with the dashboard window closed; the next window makes a fresh one, which has forgotten where you put it |
| The terminal's own folder: the last conversation's id, the brief as handed to Claude, and the keys that let only the dashboard's window reach the terminal | `%LOCALAPPDATA%\scdash\instances\<24 hex digits>` | the first window opened (by `open`, the shortcut or the game), and the terminal | delete the folder with the service stopped; it is made again when needed. The window then has to be closed and opened again with the shortcut before it reaches the terminal, and "continue the last conversation" no longer knows the last one (Claude Code's own `/resume` list still has it) |
| The shortcut's Desktop copy | your Desktop | `shortcut --desktop` | delete it; `shortcut --desktop` makes it again |
| Temporary files | `%TEMP%`: the task's definition while `install` runs; the test runner's `scdash-tests` folder (its timings, and each run's logs) | `install`; the tests | `install` removes its file at once; the runner removes run logs older than 7 days; delete `scdash-tests` whenever you like |

`Install.cmd` has these places of its own. *Remove* clears them, but for the logs and any
file you changed yourself:

| What | Where | To remove it by hand |
| --- | --- | --- |
| The parts, and what they saved | `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`, or the folder you chose | stop the services first (the two commands above, and `python ffb/scffb.py stop`), then delete the folder |
| Its record and its logs | `%LOCALAPPDATA%\starcitizen-moza-hotas\setup` | delete the folder |
| Where the game is | the variable `SCDASH_LIVE` of your Windows user | `reg delete HKCU\Environment /v SCDASH_LIVE` |
| The shortcuts | the Start menu's folder *SC MOZA* (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\SC MOZA`), and your Desktop if you said yes | delete them |
| The force feedback's logon task | the Task Scheduler's **scffb** | `python ffb/scffb.py uninstall` |
| The binding profile | `MOZA.xml` in the game's `user\client\0\controls\mappings` folder | delete the file; what the game has loaded from it stays until you load another profile |

Python, Rust, Protobuf and Microsoft's build tools stay, since other programs may use them. Windows' *Settings →
Apps → Installed apps* removes them.

Not the dashboard's own, but set up for it: the bridge in `scsdk/bin/` (delete the folder; its build
makes it again), the launcher variable from before 5.0
([Telemetry](#optional-the-telemetry-stream); `reg delete` undoes it), and Claude Code with its
sign-in, which live in Claude Code's own folders.

## For developers

```powershell
python dashboard/tests/run_parallel.py                 # the tests, several at once: a few minutes
python -m unittest discover -s dashboard/tests         # the same, one at a time: over half an hour
```

Every test should pass. Some are skipped, each with its reason: for example three of the privacy
tests when they find no game log, and the browser tests without Microsoft Edge. The privacy tests
look for the logs from where the repo sits inside the game folder, or in the folder the
`SCDASH_LIVE` variable names, not in `config.json`'s `live`: in a copy of the repo anywhere else,
set it first (`$env:SCDASH_LIVE = "<your LIVE folder>"` in PowerShell), or those three skip. The tests never touch
`dashboard\data`, the dashboard's port or the real game log.

Your own play data (settings, saved state with your quick timers, session records, the service's
log, the list of the game's actions, and your plan) lives in `dashboard/data/`, which is never
committed: this repo is public. The saved state is never overwritten before it has been read: if
another program holds it, the dashboard waits.

The code that came from other open-source projects (CSR; xterm.js for the terminal; the Oklab color
matrices behind the base color) is credited, with each license, in
[`THIRD_PARTY_NOTICES`](THIRD_PARTY_NOTICES). What was decided while the dashboard was built, and
why, is in `DECISIONS.md` in this folder, and the working notes for changing the code are in this
folder's `AGENTS.md`. The plans and designs it was built from are in the repo's history, at the tag
`dashboard-build-plans`. How the screenshots in this guide are made, and checked for anything
personal before they are committed, is in [the screenshots' README](screenshots/README.md).

Back to the [project README](../README.md).
