# MOZA HOTAS — Star Citizen Binding Profile

[![XML parsing](https://img.shields.io/badge/XML_parsing-passing-brightgreen)](MOZA.xml)
[![Validated](https://img.shields.io/badge/validated-against_4.10_game_data-brightgreen)](#status)
[![Star Citizen](https://img.shields.io/badge/Star_Citizen-Alpha_4.10.3-1f6fb2)](https://robertsspaceindustries.com/)
[![Bindings](https://img.shields.io/badge/bindings-122_%2B_16_clears-informational)](MOZA.xml)
[![Devices](https://img.shields.io/badge/devices-MHG_%C2%B7_AB6_%C2%B7_MTQ-orange)](#requirements)
[![Platform](https://img.shields.io/badge/platform-Windows_%7C_DirectInput-lightgrey)](#requirements)
[![License: MIT](https://img.shields.io/badge/license-MIT-success)](LICENSE)

This is my hand-tuned Star Citizen control-mapping profile for a **MOZA flight setup**: an MHG
grip on an AB6 FFB base, plus an MTQ throttle quadrant. The whole rig drives flight, combat,
mining, and salvage from physical controls, and I've documented and verified every binding
in-game.

> **All you actually need from this repo is [`MOZA.xml`](MOZA.xml).** Everything else is
> documentation, reference art, and the scripts that regenerate it. Jump to
> [Installing](#installing) for the two ways to put it in place.

**Folder docs** — each subfolder has its own README with the detail for what lives there:
[`diagrams/`](diagrams/README.md) · [`cards/`](cards/README.md) ·
[`reference/`](reference/README.md) · [`tools/`](tools/README.md) ·
[`prompts/`](prompts/README.md) · [`dashboard/`](dashboard/README.md).

The repo also holds **SC Dashboard**, a side-screen companion for any Star Citizen player on
Windows, MOZA rig or not: see [SC Dashboard](#sc-dashboard) below. It is not needed to use the profile.

---

## Requirements

This profile is tuned to one specific rig. To **use it as-is** you need:

| | Requirement | Why |
| --- | --- | --- |
| 🪟 | **Windows** | Star Citizen is Windows-only, and the profile binds devices by their **DirectInput GUIDs**. No macOS/Linux. |
| 🕹️ | **MOZA MHG grip + MOZA AB6 FFB base + MOZA MTQ Throttle Panel** | Every binding maps to these exact devices. On different hardware the device GUIDs won't match and the bindings land nowhere. |
| 🚀 | **Star Citizen** (validated against **Alpha 4.10.3**, build `4.10.201.48085`) | Action names (`v_*`) are CIG's; a major patch can rename or remove some. |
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

- **Options → Keybindings → Control Profiles → Load**, or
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
> this profile binds only ship/seat contexts — there are no on-foot (`player` / `spectator`) or
> ground-vehicle bindings. The few entries in those maps are *clears*: they remove stock joystick
> defaults that the game would otherwise leave live on the stick underneath this profile. One
> exception, a trial since December 5: three of the game's on-foot tractor-beam actions are bound
> for the Golem OX's vehicle tractor beam, on buttons that do nothing else in salvage mode.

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
<td><a href="dashboard/screenshots/rig-reference-portrait.png"><img src="dashboard/screenshots/rig-reference-portrait.png" width="240" alt="The rig reference: the MOZA grip's diagram beside its list of controls"></a></td>
</tr>
<tr>
<td>Travel</td>
<td>Now</td>
<td>Rig reference</td>
</tr>
</table>

- **Views that choose themselves:** Preflight, Travel, Mining, Salvage, Combat, Cargo, Mission,
  Refinery, Selling, Now and Idle, each picked from what the log says; any of them by hand too.
- **Alerts and timers:** a missing joystick, downed, a crime, a finished refinery order; your
  plan's timers and quick timers you add with a click.
- **The rig reference and Find:** this repo's MOZA rig, control by control, and every action the
  installed game lists, bound or not.
- **The ship band (optional):** fuel, speed, gear, power, countermeasures and your aUEC balance,
  from the game's local telemetry stream.
- **The Claude terminal (optional):** Claude Code in a panel beside the views.

**Quick install**, from a fresh clone (the full steps, with a check for each, are in
[the dashboard's README](dashboard/README.md)):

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

**Everyday use.** Start the game: the window opens by itself (with `with_game` set) or from the
shortcut. Then look, don't touch: the dashboard changes the view as you play. The menu button in
the status strip picks a view by hand and adds a quick timer, and *Rig reference* shows the MOZA
rig's controls.

The optional parts each need a step of their own: the telemetry stream for the ship band is
undocumented by the game's publisher, so read the dashboard README's note on it before you switch
it on; the Claude terminal needs Claude Code, and its default brief is my own session brief, so set
`"brief": null` in the `"terminal"` block of `dashboard/data/config.json` (or name a brief of your
own) before you turn it on; the rig reader needs the MOZA throttle and stick.

**Not on a MOZA rig?** The joystick check at launch expects my MOZA stick base and throttle by
default, so on other hardware its Preflight screen stays red until you change one setting: list
your own devices in it, or empty the list to turn the check off
([the dashboard's README](dashboard/README.md#the-joystick-check) has both).

---

## Repo layout

```
MOZA.xml            the profile the game loads — THE ONLY FILE YOU NEED (keep in root)
README.md           this file
LICENSE             MIT license
diagrams/           manufacturer button-number maps (source art) + button-index tables
cards/              generated printable cheat sheets (PNG + editable SVG)
reference/          action catalog read from the game files (v4.10) + an HTML binding sheet + the issue log
tools/              regeneration and validation scripts (run from the project root)
dashboard/          SC Dashboard: a side-screen companion that reads the game's log (Windows, Python 3)
prompts/            the role prompts and settings behind the Claude crew setup
```

Each folder above has its own README with the details:
[`diagrams/`](diagrams/README.md) · [`cards/`](cards/README.md) ·
[`reference/`](reference/README.md) · [`tools/`](tools/README.md) ·
[`dashboard/`](dashboard/README.md) · [`prompts/`](prompts/README.md). (You'll also see `CLAUDE.md`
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
  138 actions, each with one `<rebind>`, across 22 action maps — 122 bindings plus 16 clears
  (12 of game defaults, and 4 that empty slots an earlier version of the profile filled). The
  game keeps a single joystick input per action, so no action carries two.
  Buttons that appear in several maps (the trigger, rocker and stick hats) are intentional
  **operator-mode reuse** — only one of those maps is live at a time, depending on whether the
  seat is in flight, mining, or salvage mode. The AB6 base wings are a power panel that works the
  same in every mode.
- **Validated against the Alpha 4.10.3 game data.** Every action name and actionmap in the
  profile was checked against the game's own `defaultProfile.xml` for build `4.10.201.48085`
  (`python tools/gamedata.py check`): no unknown actions, none in a wrong actionmap. The action
  catalog in [`reference/`](reference/README.md) is generated from the same file.
- **In-game testing.** The core layout was flown and verified in Alpha 4.8 (June 2026),
  including the mining-laser and salvage-spacing slider axes, confirmed in a Golem and a
  Salvation. The November 2026 changes — the 10 cleared defaults, *Docking* on the AP key,
  *Request Cargo Loading* on the ALT key and proportional reverse — were loaded in Alpha 4.10.3 and
  the game accepted every entry; proportional reverse was flown in an Avenger Titan. Docking and
  cargo loading were never exercised on those keys, and came off the rig on December 8. On November 26 the decoupled toggle moved back to the
  MTQ's COM hat press (a hold there pins the target), the AB6 wings became the power panel, the
  mining and salvage banks moved to the stick's right hat, and shield faces went on the MTQ's WPN
  hat as a trial. That version was loaded the same day and the wing power panel worked. The load
  also showed that the game keeps only one joystick input per action: a stick-press "full
  reverse" added beside the throttle's reverse axis had replaced it. The throttle axis was
  restored and the stick press was tried on a separate action. Flown that afternoon, the
  throttle's reverse worked and the press did nothing, because that action takes no button. That
  evening reverse moved to the stick press alone, held for full reverse, and the throttle's
  reverse axis was left unbound so the lever can rest in its idle detent. That last change was
  loaded the same evening, the game accepted every entry, and the press reversed as intended in
  flight. On November 27 the throttle was recalibrated on the device so that the forward detent is
  full power; the profile itself did not change. Since then the shield faces (raises and reset)
  have been confirmed in a Corsair, and the right hat's mining module slots 1 and 2 in a Golem;
  module slot 3 and the right hat's salvage bank have not been tried in a ship yet. On November
  28 the top three buttons of the two AB6 wings swapped places, so the power-assignment taps sit
  together with the reset on the left wing and the power toggles above shields-to-max on the
  right. The same day the decoupled toggle came off the rig (it was too easy to hit while pinning
  a target), and the COM hat press went back to pinning the target with a quick tap. Both changes
  were loaded that afternoon and the game accepted every entry; neither has been reported from a
  flight yet. The same day the scan-angle buttons were tried in a ship: the stick's lower hat up
  narrows the scan cone and down widens it, the opposite of what the game's labels suggest.
  On December 1 the MTQ's toggle A gained the ports: up now also unlocks all ports, and down
  also locks them, beside the doors it already unlocked and opened, or closed and locked. That
  change was loaded and the game accepted it, and on December 2 it worked in a ship, doors and
  ports both. On December 5 three tractor-beam actions went on, as a trial for the Golem OX: in
  salvage mode the stick's lower-center face button detaches, its top-left face button throws
  and the MTQ's COM hat press resets the held object's rotation. The game's stock tractor-beam
  distance defaults on the stick's pinky and upper thumb buttons were cleared at the same time.
  This change was loaded that afternoon and the game accepted it; whether these actions reach a
  ship's tractor beam at all is untried. On December 8 the MTQ's NAV and SPD keys were set to fire
  the moment they are pressed: the NAV key's master-mode switch no longer waits for a release
  within a quarter second, which a normal press often missed, and a quick tap of SPD now engages
  the quantum drive, which used to need a hold. That change was loaded the same afternoon and the
  game accepted it, and both keys were confirmed in a ship that evening by the dashboard's
  recording: NAV switched the master mode both ways, and quick taps of SPD engaged the quantum
  drive; a press of SPD during a jump drops out of it, as the user confirmed on December 9.
  That evening the FD, ALT and AP keys were set to fire on the press as well, one function each:
  FD requests an inter-system jump, ALT requests landing (at a station that also reserves a
  docking tube, which is how the Liberator docks) and AP starts Autoland. The two functions that
  shared those keys left the rig: requesting cargo loading, which serves only the Hull series'
  cargo spindles, and requesting ship-to-ship docking; both stay on the keyboard. That change is
  loaded in the game (2026-12-08). ALT and AP were confirmed in flight the same evening (ALT only on
  presses short enough that they may have worked before the change), and FD on the morning of
  December 9, when a press took the Golem OX through a jump point (again a press short enough that
  it may have worked before the change). A longer press firing on FD or ALT is still to be seen.

> Badges are self-reported — this is my personal config repo, not a CI'd codebase. The XML
> "passing" claim is reproducible locally with the `xmllint` command above, and the game-data
> validation with the `gamedata.py` command, on any machine with the game installed.

---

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

Star Citizen is a trademark of Cloud Imperium Games. This is an unofficial, fan-made config and
is not affiliated with or endorsed by CIG or MOZA.
