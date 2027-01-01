# MOZA HOTAS - Star Citizen Binding Profile (`MOZA.xml`)

This folder holds a custom Star Citizen control-mapping profile for a **MOZA** flight setup.
This document explains, in detail, **what every bound control does**, **how the XML profile format works**, and **how to keep the keybind reference database up to date**.

- **Profile file:** [`MOZA.xml`](MOZA.xml) - the actual bindings loaded by the game.
- **Master action catalog:** [`reference/SC_KEYBINDS_DATABASE_v5.0.md`](reference/SC_KEYBINDS_DATABASE_v5.0.md) - every action the installed game build defines (1,096 entries across 50 actionmaps), grouped by its **true actionmap**, with the in-game label, description and the game's default keyboard/joystick/gamepad bindings. Read straight out of the game's own `Data.p4k`. Versioned to the SC patch it was read from (**5.0** - build `5.0.205.51942`, change 13486822, a hotfix on LIVE since 2026-12-23; 5.0 itself since 2026-12-18).
- **Game-data tool:** [`tools/gamedata.py`](tools/gamedata.py) - `check` pre-flights `MOZA.xml` against the installed build (unknown actions, wrong actionmaps, un-overridden game defaults); `catalog` regenerates the catalog above. `actions` writes the dashboard's list of the game's actions (every one with a menu name, and those without one that touch the stick: 764 of 1,096 in 5.0), each marked bound or not (`dashboard/data/rig/actions.json`, git-ignored; the dashboard's service rebuilds it at start-up when its inputs changed). See [Refreshing the keybind database](#7-refreshing-the-keybind-database) and [§10](#10-authoritative-actionmaps---local-sources--validation).
- **Fleet:** the ships this profile is tuned for, and which controls matter on each, are in [§11](#11-fleet---what-each-ship-uses).
- **Issue log:** [`reference/ISSUES.md`](reference/ISSUES.md) - every finding and change to the profile, dated and numbered, with its reason; the ones still open are listed in [§6](#6-issues--recommendations-found-in-mozaxml).
- **Device diagrams:** `diagrams/MOZA_AB6.png`, `diagrams/MOZA_MHG.png`, `diagrams/MOZA_MTQ.png` - the manufacturer button-number maps these bindings are based on. **Do not delete these** - they're the source art for the reference cards below.
- **Button-reference cards:** [`cards/MOZA_MHG_AB6_ref.png`](cards/MOZA_MHG_AB6_ref.png) (js1: grip 1-29 **+** base 49-62, combined) and [`cards/MOZA_MTQ_ref.png`](cards/MOZA_MTQ_ref.png) (js2 throttle 1-65) - printable **US-Letter landscape (11×8.5)** "cheat sheets": each manufacturer diagram is split into its sub-views and stacked large in the left ~60%, beside a **button# → function** lookup table in the right ~40%. The `.svg` next to each PNG is its editable source. See [Regenerating the button-reference cards](#8-regenerating-the-button-reference-cards) (§8).
- **Card generator:** [`tools/regen_cards.py`](tools/regen_cards.py) - rebuilds both cards from the manufacturer diagrams + the binding tables embedded in it. Re-run after any binding change.
- **Cockpit preset:** [`cockpit/`](cockpit/CLAUDE.md) - the AB6 base's "Star Citizen" force-feedback preset from MOZA Cockpit, byte for byte as Cockpit saved it (since 2026-12-13), with [`tools/cockpit_preset.py`](tools/cockpit_preset.py): `check` compares it with Cockpit's preset, Cockpit's device file and (`--base`) the base itself and writes nothing, `pull` brings Cockpit's preset into the repo, and `install` puts the repo's back (a trial, not yet run). See [§1.1](#11-device-side-settings-moza-cockpit).
- **Force feedback:** [`ffb/`](ffb/CLAUDE.md) - `scffb`, a Python service of its own (since 2026-12-13) that reads the game's telemetry stream and the rig, and adds short-lived effects to the AB6 through MOZA's Flight SDK (`ffb/sdk/MOZA_SDK.dll` 1.0.0.6, committed and pinned by checksum): 33 effects at 20 % of the base's full torque under a 30 % ceiling since about 11:35 AM on 2026-12-19 (the user's "soft cap" and "hard cap"; 30 % under 40 % from the evening of 2026-12-14, and 10 % under 20 %, too weak, for four minutes that morning), live on the service and flown at that twice on 2026-12-19 and kept there by the user's word that evening ("30/ 20 is good lets leave it at that"), the base's own Spring still the centering and never written (the user wants its strong pull to center kept); they play from a pilot or crew seat. On and off is the dashboard's settings, or `python ffb/scffb.py set enabled ...`; no rig control mutes it. The logon task `scffb` starts it at sign-in. Benched hands off on the base, and flown at 30 % from the evening of 2026-12-14 (7:36 to 8:09 PM, 914 plays; the user: it feels "right now" [told]) to 2026-12-18; its force check (the bench's `scale` step) passed at 40 % at 6:32 PM on 2026-12-14, which covers the lower ceiling (`reference/ISSUES.md` item 37); the bench's units and results are [`ffb/BENCH.md`](ffb/BENCH.md), and the base's settings it needs are in [§1.1](#11-device-side-settings-moza-cockpit).
- **All tooling is Python 3** and runs on Windows, macOS or Linux; one-time setup is `python -m pip install -r tools/requirements.txt`. The tools were PowerShell until 2026-11-23. Only the game-data tools (`gamedata.py`, `validate_actionmaps.py`) need the game installed (§10); the cards and the XML can be worked on from any machine.
- **Session brief:** [`SCBOT.md`](SCBOT.md) - the user's standing brief for starting a new Claude session here (they type `@SCBOT.md`). It covers how to ramp up, their working preferences, what needs approval, and the recurring asks, including the gameplay work (logs, screenshots, mining and crafting plans, SC Guide) that this document doesn't cover. It holds standing preferences and routines only; current state lives in memory and in SC Guide's store (`guide/data/user/`, git-ignored), which `python tools/guide.py build` compiles for the app in `guide/app/`; `python tools/guide_window.py open`, which the Desktop shortcut `SC Guide.lnk` runs, opens it in an Edge window of its own (the retired plan page until 2026-12-15; a claude.ai artifact until 2026-11-28). Its icon is the old page's compass, and a second Desktop shortcut, `SC Guide (side screen).lnk`, opens it on the side monitor (`open --side`).
- **Dashboard:** [`dashboard/`](dashboard/CLAUDE.md) - the side-screen dashboard: a local service that follows `Game.log` (and the game's telemetry stream, when on, through Cloud Imperium Games' own SDK alone since 2026-12-19: `scsdk/`) and a page for the side monitor, with the rig reference and a Claude terminal. Where the build stands, and what is still open, is at the top of [`dashboard/CLAUDE.md`](dashboard/CLAUDE.md); what was decided and why is in [`dashboard/DECISIONS.md`](dashboard/DECISIONS.md); the setup for a fresh Windows install is in [`dashboard/README.md`](dashboard/README.md).
- **Stream Deck:** [`deck/`](deck/CLAUDE.md) (since 2027-01-01) - two pages of our own, PIPS and CAM, for the user's Stream Deck + XL, beside the pages of CIG's StarDeck: the power pips and the outside camera, which StarDeck has no key for. `deck/layout.py` writes them into the deck's profile and takes them out, and `deck/plugin/` is the plugin that presses their keyboard keys. Where it stands is at the top of [`deck/CLAUDE.md`](deck/CLAUDE.md); nothing of it is in `MOZA.xml`.
- **Pages that stand alone:** [`docs/`](docs/CLAUDE.md) - sections of the dashboard as one HTML file each (Daylight, Ores, Blueprints, Contracts; which are built: its README), for a phone, a second screen or a download, with no service and no game behind them. Made by [`tools/pages.py`](tools/pages.py) (`build`, `check`) out of `dashboard/web/` and one file a section in `tools/alone/`; never edited by hand.
- **SC Guide:** `guide/` - the knowledge base of the whole game built from the installed build's files, with the user's own record (journal, plans, holdings), as an app of sections: the app's frame in `guide/app/` (tracked), every piece of data in `guide/data/` (git-ignored). One command line, `tools/guide.py` (`build` after a session, `patch` after a game patch); the working notes are in [`tools/CLAUDE.md`](tools/CLAUDE.md).
- **Installer for strangers:** `Install.cmd` (since 2026-12-28): one download, one double-click, the four parts to choose from (force feedback, the dashboard, SC Guide, the bindings), everything built on their PC and nothing precompiled (the user's word). It copies the program to `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas` and checks, repairs, updates and removes it; the code is `tools/install.py` and `tools/scinstall/`, the working notes are in [`tools/CLAUDE.md`](tools/CLAUDE.md). A Git clone, such as the user's own, is used in place. After a change to it, run its tests and the Windows Sandbox runs (`tools/install_fixture/sandbox/RUN.md`).
- **How-to videos:** [`videos/`](videos/CLAUDE.md) (since 2026-12-28): `python videos/make.py setup` films and makes one again from its storyboard, so a changed installer means a new video in about 12 minutes. All five are on YouTube (@bshehram, the user's uploads) since 2026-12-29, linked on the front page and in each part's README.
- **Trade reader:** [`tools/trade.py`](tools/trade.py) with the package `tools/sctrade/` (since 2026-12-16) - trade prices at a place (`prices`), the best buyers or sellers of a commodity (`find`) and routes for a ship (`routes`), worked out from open community data: sc-trade.tools' open player reports, UEX's open API and SC CargoDeck's player reports, fetched politely into a git-ignored cache (`guide/data/ref/trade/`), each figure printed with its source and age. Standard library only, no browser; it never calls sc-trade.tools' licensed token endpoints. The test data in `tools/trade_fixture/` is invented, because the sites' terms forbid reproducing their data. Commands, rules and tests are in [`tools/CLAUDE.md`](tools/CLAUDE.md). Since 2026-12-17 SC CargoDeck's own MCP server is the primary trade source (the user's word): Claude's sessions call it as `sc-cargodeck`, registered for this folder ([`prompts/CLAUDE.md`](prompts/CLAUDE.md)), and `routes` prints its route finder's ranking first, checked row by row against the reader's own figures, which stay the fallback (plan T938).
- **Crew prompts:** [`prompts/`](prompts/CLAUDE.md) - the four role prompts a session's sub-agents run on ([`SCBOT-ARCHITECT.md`](prompts/SCBOT-ARCHITECT.md) on Fable 5.2 since 2026-12-25, and [`SCBOT-DESIGNER.md`](prompts/SCBOT-DESIGNER.md), [`SCBOT-WORKER.md`](prompts/SCBOT-WORKER.md) and [`SCBOT-REVIEWER.md`](prompts/SCBOT-REVIEWER.md) on Opus 5.6 since 2026-12-21, all at xhigh (the earlier models are in [`prompts/CLAUDE.md`](prompts/CLAUDE.md), *The crew model*), with another model for a role only when the user asks for it for a task; and [`SCBOT-DASHBOARD.md`](prompts/SCBOT-DASHBOARD.md), the brief the dashboard's terminal session starts with), the sources of their sub-agent definitions and of the Claude Code settings behind the context limits, and the user's own guide to the setup. [`tools/scbot.py`](tools/scbot.py) is the guard the hooks run, the work queue and the installer; nothing is live until it is installed.

> Every action name, actionmap and in-game label below was re-checked against the game's own `defaultProfile.xml` / `global.ini` for build `5.0.205.33738` (2026-12-18, `gamedata.py check` and the catalog compared with 4.10's: every label the same) and again for `5.0.205.51942` (2026-12-24: the catalog the same but for its build line); the "what it does" text is from earlier starbinder-era descriptions plus community references. Where the inline comments in `MOZA.xml` are imprecise or wrong, this file says so in a **⚠ Note**.

### Folder layout

The root holds the files the workflow needs front-and-center — the profile, plus the public-repo `README.md`/`LICENSE`, this doc and the session brief `SCBOT.md`; everything else is filed by role. **`MOZA.xml` must stay in this folder** - it's the path Star Citizen loads control profiles from. **It must also be the only control-profile `.xml` anywhere under this folder.** The game lists profile files from subfolders too: on 2026-11-28 a before-copy of the profile five folders down showed up in the Control Profiles menu as a second "MOZA (1)" (`reference/ISSUES.md` item 27). Our own files are safe in subfolders because they are other file types; a copy of the profile is not, wherever it sits and whether or not git ignores it. `gamedata.py check` reports one as `STRAY-PROFILE`. (An earlier version of this line said the game ignores subfolders. Nobody had tested that with a profile file in one.)

```
mappings/
├─ MOZA.xml                  ← the profile the game loads (keep in root)
├─ README.md                 ← human-facing entry point (links only to other README.md files)
├─ CLAUDE.md                 ← this document - the full Claude-facing reference (keep in root)
├─ SCBOT.md                  ← the user's session brief for Claude: ramp-up, preferences, recurring asks
├─ LICENSE                   ← MIT
├─ Install.cmd               ← the double-click installer for strangers (its code: tools/install.py, tools/scinstall/)
├─ .gitattributes · .gitignore · .github/workflows/installer.yml (tests the installer on GitHub's Windows; uploads nothing) · .github/ISSUE_TEMPLATE/hardware.yml (the form for people who ask for their own hardware)
├─ dashboard/                ← side-screen dashboard: every feature built (where the build stands is at the top of CLAUDE.md; setup in README.md)
│   └─ CLAUDE.md (starts with where the build stands) · README.md · DECISIONS.md · STATE.md · RIG.md · scdash.py (`timeline`, `run`, `start`, `stop`, `status`, `replay`, `record`, `last`) · scdash/ · web/ · reference/ · screenshots/ (the READMEs' images and `capture.py`) · tests/
├─ guide/                    ← SC Guide: the game's knowledge base and the user's own record, as an app
│   └─ app/ the frame (tracked) · data/ game tables, the user's store, compiled app data (git-ignored) · README.md · CLAUDE.md
├─ prompts/                  ← the crew's role prompts, and the sources of what `tools/scbot.py install` puts under .claude/
│   └─ SCBOT-ARCHITECT.md · SCBOT-DESIGNER.md · SCBOT-WORKER.md · SCBOT-REVIEWER.md · SCBOT-DASHBOARD.md · SCBOT-README.md · agents/ · settings/ · README.md · CLAUDE.md
├─ cockpit/                  ← MOZA Cockpit's side of the rig: the AB6's "Star Citizen" preset, tracked byte for byte
│   └─ MOZA_AB6_Star_Citizen.preset · .gitattributes (keeps it LF) · README.md · CLAUDE.md
├─ ffb/                      ← the AB6 force-feedback service: effects from the game's telemetry stream through MOZA's Flight SDK
│   └─ scffb.py · scffb/ · tests/ · sdk/ (MOZA_SDK.dll, MOZA-TERMS.txt) · sdk_manifest.json · BENCH.md · README.md · CLAUDE.md · data/ (git-ignored)
├─ scsdk/                    ← Cloud Imperium Games' Star Citizen SDK, pinned: their protos, field catalog, licence and notice (under their licence), the pin, and the bridge, the only way the dashboard and `ffb/` read the game's telemetry
│   └─ sdk_manifest.json · proto/ · fields.toml · LICENSE-CIG.txt · NOTICE-CIG.txt · .gitattributes · README.md · CLAUDE.md · bridge/ · bin/ (built by `tools/scsdk.py build`, git-ignored)
├─ deck/                     ← two pages of our own for the Stream Deck + XL beside CIG's StarDeck (power pips, outside camera): our plugin SC Keys (Rust) and the tool that writes the pages into the deck's profile
│   └─ layout.py (`check`, `apply`, `undo`) · layout.json · test_layout.py · fixture/ · imgs/ · plugin/ (package.py, src/, tests/, sdPlugin/; target/ and dist/ git-ignored) · README.md · CLAUDE.md · data/ (git-ignored: backups)
├─ videos/                   ← the how-to videos: a storyboard a video, and the kit that films (Windows Sandbox, a hidden browser), draws, speaks (Kokoro, offline) and cuts them
│   └─ make.py · kit/ · setup/ · dashboard/ · guide/ · bindings/ · ffb/ · clips/ · test_videos.py · README.md · CLAUDE.md · out/ (git-ignored: takes, videos, the voice)
├─ docs/                     ← the pages that stand alone, written by `tools/pages.py build` (a web host can serve the folder as it is; no .xml here)
│   └─ index.html · <name>/ (index.html, manifest.webmanifest) · sw.js · icon-192.png · icon-512.png · README.md · CLAUDE.md
├─ diagrams/                 ← manufacturer button-number maps (source art - do not delete)
│   └─ MOZA_AB6.png · MOZA_MHG.png · MOZA_MTQ.png · README.md · CLAUDE.md
├─ cards/                    ← generated button-reference cheat sheets (PNG + editable SVG)
│   └─ MOZA_MHG_AB6_ref.{png,svg} · MOZA_MTQ_ref.{png,svg} · README.md · CLAUDE.md
├─ reference/                ← bulk reference material
│   └─ SC_KEYBINDS_DATABASE_v5.0.md · MOZA_BINDINGS.html · ISSUES.md (the dated issue log) · PERFORMANCE.md (frame-rate tools) · README.md · CLAUDE.md
└─ tools/                    ← regeneration + validation scripts (run from the project root)
    └─ gamedata.py · validate_actionmaps.py · test_validate_actionmaps.py · cockpit_preset.py · test_cockpit_preset.py · cockpit_preset_fixture/ · regen_cards.py · headless.py · test_headless.py · test_headless_scan.py · scbot.py · test_scbot.py · guide.py · scguide/ · scguide_fixture/ · guide_catalog.py · test_guide_catalog.py · guide_catalog_fixture/ · guide_window.py · test_guide_window.py · test_guide_*.py · trade.py · sctrade/ · test_trade_*.py · trade_fixture/ · scsdk.py · test_scsdk.py · scsdk_fixture/ · pages.py · alone/ (a page a file) · test_pages*.py · install.py · scinstall/ · install_fixture/ · install_test_support.py · test_install_*.py · requirements.txt · README.md · CLAUDE.md
```

> **Docs convention.** Every folder has a `README.md` (human-facing) and a `CLAUDE.md` (working
> notes for whoever Claude is editing that folder). The rule for both: **`README.md` files link
> only to other `README.md` files** (so the human docs stay self-contained and never send a
> reader into a Claude doc), while **`CLAUDE.md` files may link to each other and to README
> files.** Keep that rule when editing either. The root `SCBOT.md`, the issue log
> `reference/ISSUES.md` and the four role prompts in `prompts/` (`SCBOT-ARCHITECT.md`,
> `SCBOT-DESIGNER.md`, `SCBOT-WORKER.md`, `SCBOT-REVIEWER.md`) count as Claude docs:
> they may link to `CLAUDE.md`, and README files mention them without linking to them.
> `prompts/SCBOT-README.md` is a human doc and follows the README rule.

---

## 1. Hardware setup

| Game device | Physical hardware | Button range | Axes used |
| --- | --- | --- | --- |
| **`js1`** (joystick instance 1) | **MOZA MHG** flight-stick grip mounted on the **MOZA AB6 FFB** base | Grip = **1–29**, Base = **49–62** | `js1_x` (roll), `js1_y` (pitch), `js1_rotz` (yaw / twist), plus `js1_slider1`/`js1_slider2` (the AB6 "Slider"/"Dial" lever analog halves - present but **unbound**) |
| **`js2`** (joystick instance 2) | **MOZA MTQ** Throttle Panel (Mission Throttle Quadrant) | **1–65** (44–48 unused/absent) | `js2_roty` (throttle forward), `js2_slider2` / `js2_slider1` (FLAPS / SPEEDBRAKE levers), `js2_x` / `js2_y` (mini-stick); unbound: `js2_rotx` (the forward axis's twin) and the reverse-thrust pair `js2_rotz` / `js2_z` (reverse is the MHG stick press since 2026-11-26, and since 2026-11-27 the device no longer outputs that pair: §1.1) |

The MHG grip and the AB6 base report as **one** DirectInput device (`js1`): grip buttons are numbered 1–29, the base's own buttons continue at 49–62 (there is a 30–48 gap with no physical buttons). The MTQ throttle is a **separate** device (`js2`).

> **⚑ Scope - ships only:** This MOZA rig is used **only when piloting a ship**. On foot / first-person / interaction **and when driving ground vehicles** the user plays on an **Xbox controller** instead - never the MOZA gear. So this profile deliberately binds **only ship/seat contexts** on the rig; there are **no `player` / `spectator` / `player_choice` (on-foot) or `vehicle_*` (ground) bindings on the rig**, and none should be added. The only rig entries in those maps are **clears** of game defaults that would otherwise stay live on the stick (see *Cleared game defaults* in §4). One map the game files as *On Foot - All*, `tractor_beam`, does carry bindings since 2026-12-05: three trial ones for the Golem OX's vehicle tractor beam, on buttons that carry nothing else in Salvage mode, beside two clears (§4 *Tractor beam*, `reference/ISSUES.md` item 33). The Xbox controller runs on the game's **stock gamepad layout**, with one exception since 2026-12-14: a block of controller lines for the **hand-held tractor beam** (the MaxLift, the multi-tool's tractor head), in the same `tractor_beam` map of `MOZA.xml`, a trial at the user's choice, in its fourth layout since 2026-12-15 (**loaded and accepted that evening, and working on foot by the user's word**): push on a held RB and pull on a held LB, as in stock, *Interaction Mode* moved from RB to Y so that RB pushes alone (in `player_choice`: the one gamepad binding outside `tractor_beam`, beside the rig's clear there), and rotation off the pad again through five gamepad clears; 3 rebinds and 5 clears. The user tried it on foot that evening: "all good", RB pushes smoothly, LB pulls smoothly and *Interaction Mode* on Y works **[told]**. Its third layout (pull back on LB, push on a held Y, the same clears) was loaded on 2026-12-15 and the user found the LB pull smooth (§4 *Hand-held tractor beam on the Xbox controller*, `reference/ISSUES.md` item 39). **A second controller block since 2026-12-24, at the user's word: the hand mining tool** (loaded and accepted that evening, and working on foot by the user's word): the gather beam on LT; the laser power stays on Left Alt + the mouse wheel, because the game refused a controller line for it (§4 *Hand mining tool on the Xbox controller*, `reference/ISSUES.md` item 44). There is no gamepad file of its own: those two blocks are the controller's custom parts, and nothing else on the controller should be added to the profile without the user's word.

Product GUIDs as written in the profile:
- `js1` → `MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}`
- `js2` → `MOZA MTQ Throttle Panel  {1101346E-0000-0000-0000-504944564944}`

> **Why instance numbers matter:** `js1`/`js2` are assigned by the order the game enumerates USB devices. If Windows re-enumerates them (USB port change, hub, reconnect order), `js1` and `js2` can **swap**, and every binding in this file will point at the wrong stick. If your bindings suddenly land on the wrong device, that's the cause - re-plug in the original order, or swap the `instance="1"`/`instance="2"` Product lines. *(Qualified on 2026-11-27: the order of the `Connected joystickN` lines in `Game.log` is not by itself the instance order. See the note below.)*
>
> **⚠ There is a third "joystick" on this PC - the keyboard.** The **Razer Huntsman V3 Pro** (an analog keyboard) exposes a DirectInput game controller, `Joystick (Razer Huntsman V3 Pro)  {02A61532-…}`. Normally the game enumerates AB6 = joystick 1, MTQ = joystick 2, Razer = joystick 3 and it is harmless. But in fourteen logged launches (2026-02-02, 02-04, 03-08, 03-15 twice, 04-03, 06-24, 06-25 twice, 08-22, 08-23 and 11-24 at 11:34 AM, counted by the dashboard's log reader over all 409 logs on 2026-11-27, where this note used to know only the two August ones; and 12-01 at 7:52 PM, the first since the Windows reinstall, a launch quit after 18 seconds; and 12-09 at 2:38 PM, when the log listed the MTQ alone, with no AB6 and no keyboard, and the user quit after 17 seconds with the dashboard's Preflight failed showing [seen]) the **AB6 was not detected at launch** (an FFB base that is powered off or still booting does not enumerate) and the **Razer keyboard took slot 1** - every `js1_` binding then pointed at the keyboard and the stick was dead. Check with `Connected joystick0/1/2` near the top of `…\LIVE\Game.log`, or run `python dashboard/scdash.py timeline`, whose header lists the joysticks in order with a PASS or FAIL. **The order of those lines is not the whole story (2026-11-27, 12:57 PM launch):** the log listed the keyboard first, the throttle second and the AB6 **third** (`joystick0` = Razer, `joystick1` = MTQ, `joystick2` = AB6), and the user, sitting in the Golem that session, reported that **the AB6 and the MTQ both worked fine**. So with all three devices present, a different order in the log did not move the stick off `js1`. **Why, seen on 2026-11-28:** the game's saved profile keeps each instance on its device by its `Product` GUID, whatever the order of the log lines. `MOZA.xml` was loaded in a session whose log listed the devices in that other order: the 12:28 PM and 1:25 PM logs both list the Razer keyboard as `joystick0`, the MTQ as `joystick1` and the AB6 as `joystick2`, and the profile was loaded in one of the two (the log does not show which). The export the game wrote at the 2:09 PM quit (`…\Profiles\default\actionmaps.xml`) still gives instance 1 = AB6, 2 = MTQ, 3 = Razer **[seen]** (§10.3), and the stick's buttons worked in the 12:28 PM session by the user's report (the scan-angle buttons, `reference/ISSUES.md` item 26). On 2026-11-27 this was only the likely reason: that session loaded no profile, so the file (last written at 7:27 AM, with the same three) could not show it. What is still a real failure is the AB6 **missing** from the list. An earlier version of this note, written an hour before the user's report, stated as fact that `js1_` pointed at the keyboard in that session: that was an inference from the log and it was wrong. Fix: make sure the AB6 is powered and seen by MOZA Cockpit **before** starting the game, then restart the game; turning off the keyboard's controller/gamepad mode in Razer Synapse would remove the risk entirely. **As of 2026-12-14 the risk is off:** Windows holds the keyboard's game-controller interface (`HID-compliant game controller`, `VID_1532&PID_02A6`) disabled, problem code 22, and an old `Xbox 360 Controller for Windows` entry disabled the same way **[seen, Device Manager's data, 7:53 PM]**. Who disabled them and when is not shown; it is most likely why no log since the 4:51 PM session of 2026-12-05 lists the keyboard as a joystick **[inferred]**. If the keyboard ever shows up as a joystick again, look here first. Device IDs were re-verified after the Nov-2026 MOZA Cockpit update: AB6 = `VID_346E PID_1002`, MTQ = `VID_346E PID_1101`, DirectInput names unchanged - the Product GUIDs above still match.

**Frame-rate work:** the measuring tools (PresentMon, HWiNFO, Process Explorer), how to use each, and how to compare captures are in [`reference/PERFORMANCE.md`](reference/PERFORMANCE.md), written 2026-12-11. The PC's own parts and settings stay out of this public repo.

### 1.1 Device-side settings (MOZA Cockpit)

The profile depends on a few settings that live **on the devices**, not in `MOZA.xml`. As of MOZA Cockpit **1.5.48** only the **AB6 base has presets** - the MHG grip and the MTQ throttle have none - so their settings can't be restored from a preset, and a Cockpit or firmware update can change them without warning. **Check this table after every MOZA update.** *Seen* = what the user's Cockpit screenshots showed on 2026-11-20 (firmware AB6 1.1.6.2 · MHG 1.1.1.11 · MTQ 1.1.1.30). On 2026-11-26 a screenshot showed Cockpit updated to **2.0.0.111**. MTQ firmware was still 1.1.1.30, and the MTQ settings below were unchanged: Reverse Thrust, Throttle Input Sync on, Speedbrake Split Mapping, Flaps Axis Mode. **After the Windows reinstall of 2026-11-27** (MOZA Cockpit installed fresh; its title bar reads **1.1.5.48**, an older release than the 2.0.0.111 of the day before and probably the one this document calls 1.5.48; MTQ firmware still 1.1.1.30), the user's screenshot of the *Throttle Detent Setup* dialog that evening showed: Limit Output Mode on **Reverse Thrust**, "the extra reverse-thrust axes Z and RZ have been Enabled", Speedbrake on Split Mapping, Flaps on Axis Mode, and the dialog's neutral band at about 11 % to 15 % of lever travel, the same Rev idle and Idle marks as on 2026-11-26. The user had set the detent mode and done the Idle calibration themselves just before. In the shot the levers stood at 29.6 % of travel and read X = Y = 11227 with Z = RZ = 0, which is what that position should give (about 17 % forward throttle). The user then confirmed the detent rests at 13 % and that they calibrated with a 2 % buffer on each side of it (Idle about 15 %, Rev idle about 11 %), and that they adjusted the MHG settings as well (their report; the mini-stick mode was not seen in a screenshot). Not shown: the reading with the levers resting in the detent, which should be 0 on all four. The AB6 centers itself fine in flight, by the user's report at the end of that night (the Spring value, and whether the "Star Citizen (Green)" preset was made again, were not stated). **On 2026-12-11 the installed MOZA Cockpit was a 2.0.0 build** (its program dated 2026-12-10, its settings under `Documents\MOZA Cockpit 2.0\`) [seen, by the FS2024 research T633]; the settings in the table below were not checked again against it. **On 2026-12-13 at 2:02 PM** the force feedback service's probe (`python ffb/scffb.py probe`, its stage M1) read the installed versions from the files: MOZA Cockpit **2.0.0.132**, and MOZA's device service (`MOZADeviceService.exe`) 2.0.0.15 [seen]. The AB6's force feedback mode and Spring rows below were read through MOZA's SDK that day; the other rows were not checked against that build. Only the AB6 keeps presets per game; the MHG and MTQ settings are shared by every game (the user, Dec 11, and T633 [ref]). The AB6's preset for Star Citizen is tracked in the repo since 2026-12-13, as Cockpit saved it: [`cockpit/CLAUDE.md`](cockpit/CLAUDE.md) has the file, the three places that must agree (the base, Cockpit's device file, Cockpit's preset), and the routines to check, pull and install it.

| Device → page | Setting | Needed | Why | Seen 2026-11-20 |
| --- | --- | --- | --- | --- |
| MHG → Basic Settings → Grip Settings | **Mode 1** (the mini-stick's active mode) | **Button Mapping** | The top mini-stick must emit **buttons 25-29** - the four strafe directions and, on the press, **reverse** are bound to them (strafe since 2026-11-23, reverse since 2026-11-26; the press was the decoupled toggle in between, and before that the stick held the target-acquisition cluster). In **Axis Mode** it emits the RX/RY axes (`js1_rotx` / `js1_roty`, unbound) and **no buttons**, so those five bindings go dead. | Found on **Axis Mode**; **fixed the same day** - now Button Mapping (both modes) ✔ |
| MHG → Grip Settings | **Press stick to switch mode** | **Off** | Otherwise pressing the mini-stick (button 29 = reverse) flips it between the two modes in flight. | Found **On**; **fixed the same day** - now Off ✔ |
| MHG → Yaw Axis Settings | Enable Yaw Axis Output | On | Twist = `js1_rotz` = yaw. | On ✔ |
| MTQ → Settings → Throttle Detent Settings → *Axis Detent Settings* | **Limit Output Mode** | **Disabled** (since 2026-11-27) | With the lever's range calibrated between the two detents (next row), *Disabled* gives one forward axis that is 0 at the idle detent and full at the forward detent, which is what the user wanted once reverse had moved to the MHG stick press: no need to push past the forward detent for full power. The other modes: *Reverse Thrust* (the rig's setting from 2026-11-20 to 2026-11-27: the ~13 % of travel behind the idle detent became its own axis pair, **Z** / **RZ**, which held a proportional reverse until 2026-11-26 and nothing after) and *Button* (detent buttons 32–35 / 41 / 42 - the pre-2026-11 setup, reverse on button 34, all-or-nothing). An earlier version of this row warned against *Disabled* because it puts the forward axis's zero at the bottom of the calibrated range: with the range ending at the rear stop that meant thrust at the idle detent, and with the range starting at the idle detent it is exactly right. | 2026-11-20: found on Button, switched to Reverse Thrust ✔. **2026-11-27: set to Disabled by the user** (their report: "for throttle detent settings i just chose the disable option"; not seen in a screenshot) |
| MTQ → Settings → **Panel Axis Calibration** (the *Dual Throttle Calibration* dialog) | Lever range | Swept **only between the idle detent and the forward detent** during the countdown | The calibration records the lowest and highest positions the levers pass through. Kept between the two detents, it makes the idle detent 0 % and the forward detent 100 %, so the whole power band sits between them and travel outside them adds nothing. Swept through the full travel (rear stop to front stop, the factory way) the forward detent is only about 75 % throttle. **If the ship ever creeps forward with the lever resting in the idle detent** (the detent has slack; it crept once before, when zero was calibrated exactly on it), redo the calibration starting a few mm forward of the idle detent. SC can't fix that itself: its axis options are center-symmetric (see the throttle comment in `MOZA.xml`). | **2026-11-27: done by the user** ✔ (their report: "i just swept it back and forth during calibration within the detent space so it would think that is the entire 0-100 range"; they said it did the trick, and a 7-minute session followed at 6:13 PM, which I take to be the test flight). The readings at the two detents were not seen. |
| MTQ → Throttle Detent Settings | **Idle** / **Rev idle** marks | Not used since 2026-11-27 | They exist only in *Reverse Thrust* mode. History, in case that mode comes back: "Idle" is where forward throttle starts and "Rev idle" is where reverse starts (calibrated at the rear stop, the reverse zone has zero size and Z / RZ stay 0). The detent rests at 13 % of full travel; the working marks were Idle at ~15 % and Rev idle at ~11 %, a 2 % buffer each side, which stopped the forward creep seen with Idle exactly on the detent. | 2026-11-20: first calibrated ✔. 2026-11-26: redone at ~15 % / ~11 % ✔ (in Cockpit 2.0.0.111, resting in the detent, X, Y, Z and RZ all read 0). 2026-11-27: redone the same way after the Windows reinstall, then retired the same evening. |
| MTQ → Settings | Throttle Input Sync | On | The two throttle bodies report as one synced pair; only `js2_roty` is bound. | On ✔ |
| MTQ → Settings | Flaps | **Axis Mode** (or any mode that outputs the axis) | Its axis (`js2_slider2`) is mining laser power. Axis Mode drops the detent buttons 36-40, which are unbound anyway. | Axis Mode ✔ |
| MTQ → Settings | Speedbrake | **Split Mapping** (or any mode that outputs the axis) | Its axis (`js2_slider1`) is salvage beam spacing; the DOWN / ARMED clicks (43 / 31) are unbound. | Split Mapping ✔ |
| MTQ → Settings | Signal Hold Time | 20 ms is fine unless clicks get lost | Length of the pulse an encoder click sends (speed limiter, accel limiter, zoom dial). Cockpit's own hint says to raise it if the game misses signals. | 20 ms |
| AB6 → Panel Settings | Slider Axis Mode (Left / Right) | either | Both base levers are unbound. In **Button Mapping** they emit only buttons 57-62 and no axis. | Button Mapping / Button Mapping ✔ |
| AB6 → Basic Settings | Spring | above zero | The base's own Spring is what centers the stick in a game that sends no force-feedback effects. | Integrated FFB · Spring 75 % ✔ (preset "Star Citizen (Green)", 2026-11-20). **Since about 2:42 PM on 2026-12-13: the preset "Star Citizen", the user's chosen set** [told], tracked as `cockpit/MOZA_AB6_Star_Citizen.preset` ([`cockpit/CLAUDE.md`](cockpit/CLAUDE.md) has the fourteen watched values): Integrated FFB, Temperature Control Aggressive, Maximum Torque Output 100, **Overall Force Feedback Intensity 100, Spring 75, Damper 40, Inertia 10, Friction 10**, Game Force Feedback Gain 100, Adaptive Centering on at 40 with a range of 20 (since about 10:35 AM on 2026-12-15, the user's choice after flying 60 / 30: in that flight the stick returned to center no faster and a released stick overshot center more on the bench, `reference/ISSUES.md` item 37; 60 / 30 from about 8:13 PM on 2026-12-14, flown 8:34 to 10:03 AM on 2026-12-15; 40 / 20 from 7:12 PM on 2026-12-14, flown 7:36 to 8:09 PM, "better, want more"; 20 with a range of 10 before; the four forces kept throughout), Hands-off Detection on. The base holds them: a read through MOZA's SDK at 2:43 PM, the user's screenshots for Friction, Temperature Control, Hands-off Detection and a 1 % deadzone, and `python tools/cockpit_preset.py check --base` at 2:49 PM (every one of the preset's 200 device settings but two, `cockpit/CLAUDE.md`) [seen]. Before that day's changes the base held overall strength 100 with Spring, Damper, Inertia and Friction 75, the feel flown since November; from 2:15 PM to about 2:42 PM overall strength was 75 [seen, Cockpit's journal and SDK reads] |
| AB6 → force feedback mode (Cockpit 2.0's `Main_CtrlModeSet`) | Mode | **Integrated** (综合力反馈, value 2), or Telemetry (0) | The force-feedback service in `ffb/` (plan T693) adds its effects through MOZA's SDK, and SDK effects play in the Telemetry and Integrated modes, not in DirectInput (1) [ref: SC FFB's findings, firmware 1.1.6.2, SDK 1.0.0.6]. Cockpit 2.0's other base setting, `Main_BaseWorkMode`, is 0 = force feedback (1 = force induction, by Cockpit's own code). | **Integrated (2), work mode 0 = force feedback, FFB switch on** (2:02 PM on 2026-12-13, read through MOZA's SDK with `python ffb/scffb.py probe`, the game closed [seen]); still Integrated at the SDK read of 2:43 PM, and `Main_CtrlModeSet` is 2 in the tracked preset, `cockpit/MOZA_AB6_Star_Citizen.preset` [seen]; the base equal to that preset at 8:20 PM, before the bench's K5 run (`python tools/cockpit_preset.py check --base`, 0 differences; `ffb/BENCH.md`) [seen] |

> **What the force feedback service needs here** ([`ffb/CLAUDE.md`](ffb/CLAUDE.md)), all of it MOZA's side, none of it in `MOZA.xml`: (1) **MOZA's device service running** (`MOZADeviceService.exe`, which runs with MOZA Cockpit), without which the SDK reaches no device and the service reports `waiting: cockpit`; (2) **the AB6's force feedback mode Integrated (2) or Telemetry (0), its work mode 0 (force feedback) and its force feedback switch on** (the row above), read again every 10 s while the base is open, else `waiting: base mode`; (3) **the Spring above zero** (the Spring row): the service only adds short-lived effects, and the centering stays the base's. Last seen: (1) at 2:02 PM on 2026-12-13 (the probe) [seen], and running at 8:20 PM, when `check --base` and the bench's K5 run reached the base through the SDK [inferred: the SDK reaches no device without it]; (2) at 2:02 PM and 2:43 PM through the SDK, and the base equal to the tracked preset at 8:20 PM; (3) Spring 75 in that preset, on the base at 2:49 PM and 8:20 PM (`check --base`) [seen, `ffb/BENCH.md` and the rows above]. No rig control carries the service, so the *Slider Axis Mode* row and the levers stay as they are.

> **How the MHG finding was read:** the repo's own `diagrams/MOZA_MHG.png` (captured June 2026) shows buttons **25-29** as a hat around the top-center thumb control. The 2026-11-20 screenshot of the same page shows that control as an analog stick with live RX / RY values and **no 25-29 at all** - the signature of Axis Mode. To fix: set Mode 1 to **Button Mapping** (the swap button between the two mode boxes exchanges them), then switch **Press stick to switch mode** off. The Button Number diagram should then show 25-29 around the top stick again. *(Done 2026-11-20: a follow-up screenshot shows both modes on Button Mapping, the switch off, and 25-29 back on the diagram.)*

---

## 2. How the `.xml` profile format works

Star Citizen control profiles are XML files placed in:

```
…\StarCitizen\LIVE\user\client\0\controls\mappings\
```

(`LIVE` is the live client; PTU/EPTU have their own parallel folders.) The game does **not** load them automatically. You either:

1. **Export/Import from the game UI:** *Options → Keybindings → Control Profiles → Save control settings* writes a file here; *Load* applies one. **Save it under a different name first** so a game patch resetting defaults doesn't overwrite your work, then load it.
2. **Console command:** open the console (`` ` `` / `~`) and run `pp_rebindkeys MOZA.xml` (the file name, no path) to apply this profile immediately.

### 2.1 Document structure

```xml
<ActionMaps version="1" optionsVersion="2" rebindVersion="2" profileName="MOZA">
  <CustomisationUIHeader label="MOZA" description="MOZA MHG AB6 MTQ" image="">
    <devices>
      <joystick instance="1"/>
      <joystick instance="2"/>
    </devices>
    <categories />
  </CustomisationUIHeader>

  <options type="joystick" instance="1" Product="MOZA AB6 FFB Base  {…GUID…}">
    <flight_move_pitch invert="0"/>
  </options>
  <options type="joystick" instance="2" Product="MOZA MTQ Throttle Panel  {…GUID…}"/>

  <modifiers />

  <actionmap name="spaceship_movement">
    <action name="v_pitch">
      <rebind input="js1_y"/>
    </action>
    …
  </actionmap>
  …
</ActionMaps>
```

| Element | Purpose |
| --- | --- |
| `<ActionMaps>` | Root. `profileName` is the name shown in-game. The `version`/`optionsVersion`/`rebindVersion` attributes are CIG's schema version stamps - leave them as the game wrote them. |
| `<CustomisationUIHeader>` | Metadata for the profile picker (`label`, `description`) and the `<devices>` list declaring which joystick instances this profile expects. |
| `<options>` | Per-device options. The `Product="…GUID…"` string binds an instance number to a specific physical device. Child tags hold per-axis options such as **axis inversion** (e.g. `<flight_move_pitch invert="0"/>` - set `invert="1"` to flip pitch). |
| `<modifiers>` | Optional custom input modifiers; empty here. |
| `<actionmap>` | A group of related actions (a "context"). `name` must match a CIG-defined action map (e.g. `spaceship_movement`, `spaceship_weapons`). |
| `<action>` | A single bindable game action. `name` must be a real CIG action (e.g. `v_pitch`). See the master catalog for valid names. |
| `<rebind>` | The actual binding. `input="…"` is the physical control. Optional `activationMode="…"` changes press behavior. |

### 2.2 The `input=` naming convention

Format: **`<device><axis|button>`**

- **Device prefix:** `js1_`, `js2_`, … (joysticks), `kb1_` (keyboard), `mo1_` (mouse), `gp1_` (gamepad).
- **Buttons:** `js1_button5` → button index 5 on `js1` (indices match the manufacturer diagrams). Hat directions and 3-position slider/lever positions each register as their **own** button index.
- **Axes:** `js1_x`, `js1_y`, `js1_z`, `js1_rotx`, `js1_roty`, `js1_rotz`, `js1_slider1`. On a typical stick `x`=roll, `y`=pitch, `rotz`=twist/yaw. On the MTQ the levers expose as `roty`/etc. (the configurator labels them Dial / RX / RY / Slider).
- **Gamepad (Xbox controller) inputs**, used only by the hand-held tractor beam's block (§4, a trial since 2026-12-14): the names after `gp1_` are the ones the game's `defaultProfile.xml` uses for its stock gamepad layout **[game]**: `a`, `b`, `x`, `y`, `shoulderl` (LB), `shoulderr` (RB), `triggerl_btn` / `triggerr_btn` (LT / RT as buttons), `dpad_up` / `_down` / `_left` / `_right`, `thumbrx` / `thumbry` (the right stick's axes), `thumbr_up` / `thumbr_down` (the right stick pushed up / down, read as buttons; stock only under LB, in `spectator`), `thumbl` (the left stick's click), `back` (View). A `+` joins LB to another input, written with no spaces: `gp1_shoulderl+thumbrx` is "hold LB and move the right stick left or right"; LB is the stock layout's one gamepad modifier **[game]**. The block's lines since 2026-12-15 (its fourth layout, loaded and accepted that evening): `gp1_shoulderr`, `gp1_shoulderl` and `gp1_y`, and five gamepad clears, `gp1_ ` (the clear form of §2.5, which a load of the third layout showed working). The second layout's seven, loaded and accepted at 7:37 PM on 2026-12-14: `gp1_y`, `gp1_shoulderr`, `gp1_shoulderl`, `gp1_shoulderl+a`, `gp1_shoulderl+thumbrx`, `gp1_shoulderl+thumbr_up` and `gp1_shoulderl+thumbr_down`. The game reads these strings in a profile and writes them back in the same form: after the load of 2026-12-14 at 4:13 PM its saved profile held the first layout's `gp1_y`, `gp1_x`, `gp1_shoulderl`, `gp1_shoulderl+a`, `gp1_shoulderl+thumbrx` and `gp1_shoulderl+shoulderr` as the profile wrote them **[seen]**, and after the load at 7:37 PM the second layout's seven, the same way **[seen]**, and the saved profile of 6:24 PM on 2026-12-15 the fourth layout's three **[seen]** (`reference/ISSUES.md` item 39). `python tools/gamedata.py check` reports a part no stock gamepad binding uses as `PAD-INPUT` (§10.3).
- **Keyboard inputs:** none in the profile. Two lines stood in it for a few hours on 2026-12-19 (`kb1_ralt+l`, `kb1_lalt+n`, `reference/ISSUES.md` item 42): the names after `kb1_` are the ones the game's `defaultProfile.xml` writes, and the game took both **[seen]**. Every key is stock.
- To **clear** a binding, bind the action to the device prefix followed by a single space: **`input="js1_ "`** for a joystick default (CIG's own `layout_all_blank.xml` clears joystick binds in exactly this form). A clear is how you remove a **game default** you don't want - see §2.5.

### 2.3 `activationMode` (and other `<rebind>` options)

`activationMode` controls how the press is interpreted. Used in this profile:

- **`hold`** - the action is active only while the control is held. **No binding sets it explicitly** - `v_view_look_behind` (MHG pinky button) already behaves this way natively (rear view while held, snaps back on release), so its binding is left bare. Add `activationMode="hold"` only if a control's default ever proves wrong.
- **`delayed_press`** - fires once the control has been held ~0.25 s. **One binding sets it explicitly:** since 2026-11-26, `v_jettison_volatile_cargo` on MTQ A1 (`js2_button1`), where the user wanted a hold so a brush of the key can't dump cargo. (LAMP on A4 carried one briefly on 2026-11-26 and was put back. *Request Cargo Loading* carried one as a hold on the MTQ "ALT" key (`js2_button8`) beside the request-landing tap until 2026-12-08, when it came off the rig: `reference/ISSUES.md` item 35.)
  Two keyboard lines set it for an afternoon (2026-12-19, LAMP's Right Alt + L and *Request Landing*'s Left Alt + N) as a fix for the Stream Deck's LAMP key; it did not help, and they are back on the stock `tap` (`reference/ISSUES.md` item 42).
- **`tap`** - fires on a release within 0.25 s of the press, and on nothing else **[game]**. No binding names it. **LAMP on MTQ A4 (`js2_button4`) is on it as its stock mode, with no attribute,** since the evening of 2026-12-19, the user's choice (`reference/ISSUES.md` item 42): from 2026-12-18 until then A4 was on `press`, and one press of the Stream Deck's LAMP key, which runs the action by name, left the lamp as it was. The 6:50 PM load that day named the mode in the file, to take the old one off what the game held (§2.5), and the game's saved profile then held the key with no mode: **it does not write back a mode equal to the stock one [seen]**, so a file that names a stock mode reads `INPUT-DIFF` in the validator after a load that worked.
- **`press`** - fires once, at once, on the press: no hold, no release and no time limit **[game]**. **Seventeen bindings set it explicitly, by the user's choice:** five since 2026-12-08, eleven since 2026-12-18, and the gimbal toggle (`js1_button16`) since 2026-12-24 under the same rule (`reference/ISSUES.md` item 43). **The five** (`reference/ISSUES.md` items 34 and 35): the user wants each key of the MTQ keypad's right block to do one thing and fire on a quick click, whatever the server lag.
  - `v_master_mode_cycle` on the MTQ "NAV" key (`js2_button5`). Its stock mode is `tap`, which fires only on a release within 0.25 s, and the user's usual press of the key is about that long: in the dashboard's recordings of 2026-12-04 to 12-07, presses of 0.20 to 0.27 s flipped the master mode 73 times in 111, against 11 in 11 for presses of 0.10 to 0.14 s.
  - `v_toggle_qdrive_engagement` on the MTQ "SPD" key (`js2_button7`). Its stock mode is `delayed_press`, a ~0.25 s hold, and the user wanted a quick tap to engage the quantum drive too.
  - `v_toggle_jump_request` on the MTQ "FD" key (`js2_button9`). Its stock mode is `tap`, as on the NAV key.
  - `v_atc_request` on the MTQ "ALT" key (`js2_button8`). Its stock mode is `tap`; the hold beside it, *Request Cargo Loading*, is off the rig.
  - `v_autoland` on the MTQ "AP" key (`js2_button10`). Its stock mode is `delayed_press`; the tap beside it, *Docking (Initiate)*, is off the rig.

  Nothing else is on any of the five keys in any actionmap (HDG, the sixth key of the block, is *Map*, alone and `press` by stock). All five are loaded and accepted by the game (2026-12-08; FD, ALT and AP at 6:33 and 6:37 PM). Four are confirmed working in a ship that evening, by the dashboard's recording and the user's reports of 2026-12-09: NAV changed the master mode both ways, SPD engaged the drive on quick taps and drops out of a jump on a press, ALT requested landing, though only on presses short enough that the old `tap` may also have fired, and AP docked the Liberator (`reference/ISSUES.md` items 34 and 35). FD is confirmed working in a ship on the morning of 2026-12-09, by the dashboard's recording and the log: a press of 237 ms took the Golem OX through the jump point at the Pyro Gateway, also short enough that the old `tap` may have fired (`reference/ISSUES.md` item 35). The two later sessions of 2026-12-09 (11:26 AM and 2:40 PM) did not change that: in the dashboard's recordings and the log **[seen]**, every FD and ALT press followed by its action was 250 ms or shorter, and the ALT presses past 0.25 s fell in bursts in which no press got an answer, short ones included, which shows nothing either way **[inferred]** (`reference/ISSUES.md` item 35). The sessions of the evening of 2026-12-09 and of 2026-12-10 did not either: two ALT presses of 254 ms and one of 250 ms got their answer, and the FD press that made its jump was 236 ms **[seen, the recordings and the log]**; 254 ms is past 0.25 s by the dashboard's measure, but too near it to show how the game judged the press **[inferred]** (`reference/ISSUES.md` item 35). The NAV key does not settle it for them: since the change it has changed the master mode on every press the dashboard measured at 250 to 269 ms (7 of 7), but under the old `tap` 16 of 28 such presses did too **[seen, the recordings; each change paired with its press by timing]**, so a length that near 0.25 s does not say how the game judged the press **[inferred]** (`reference/ISSUES.md` item 34). So on FD and ALT a press clearly past 0.25 s firing, what the press mode adds, is still to be seen.

  **The eleven, since 2026-12-18** (`reference/ISSUES.md` item 40; twelve until the evening of 2026-12-19, when LAMP went back to its stock `tap`, item 42): the user's words, "update the other MTQ buttons as well so they work on just press ... it works better on my rig", and then all of the one-shot buttons still on a stock mode that waits for a release or a hold. Each keeps its action and input and gains the mode:
  - *Toggle Missile Operator Mode* on the MHG upper thumb button (`js1_button4`). Its stock mode was `press` in 4.10 and is `tap` in 5.0 **[game]**; named, it keeps the press.
  - The speed limiter's and G-safe's encoder presses (`js2_button13`, `js2_button16`), the COM hat's five inputs (`js2_button57` pin, `58` closest hostile, `59` cycle pinned, `60` and `61` cycle all back and forward) and the camera-cycle press of the left module's mini-stick (`js2_button62`): stock `tap`, which fires only on a release within 0.25 s **[game]**.
  - *Toggle Fire Left* / *Right* on A2 / A3 (`js2_button2`, `js2_button3`): stock `smart_toggle`, which fires on the press and again on a release after 0.25 s **[game]**, so a hold fired the beam only while held **[inferred from its flags]**; on the press each press toggles.

  A1's jettison stays a hold (`delayed_press`, below; the user: "keep one of them as hold"), and boost and the zoom dial keep their stock modes. No other action shares any of the eleven inputs in a ship map: the COM hat press is the tractor beam's reset rotation in Salvage mode only (§4 *Tractor beam*), and js1 4's one ghost is a menu key (`default`), not live in flight (`gamedata.py check`, 144 OK, the ghost list unchanged). Loaded and accepted by the game on 5.0 (2026-12-18, §10.3); three of the eleven (the missile toggle, the speed limiter's and G-safe's presses) are confirmed in a ship both ways by the recordings of 2026-12-19, the camera-cycle press and the COM hat's five inputs by the user's word (2026-12-27), A2 / A3 not yet (`reference/ISSUES.md` item 40).

- **`all`** - fires on the press, on every frame while the control is held, and on the release (`onPress`, `onHold` and `onRelease` all set) **[game]**: of the game's named activation modes, the only one that fires while a button is held (`hold` is the press and the release only) **[game]**. **On the rig two bindings set it since 2026-12-29:** the Golem OX's tractor distance on the MHG lower hat (`tractor_beam_vehicle_increase_distance` / `_decrease_distance`, js1 17 / 19), so that a held hat keeps moving the box (the user's word, `reference/ISSUES.md` item 15). **Two set it on the Xbox controller** (a trial since 2026-12-14; §4 *Hand-held tractor beam on the Xbox controller*, `reference/ISSUES.md` item 39): the hand-held tractor beam's push, `tractor_beam_increase_distance`, and pull, `tractor_beam_decrease_distance`, so that a held button keeps pushing or pulling, as the user asked. A hold is then a stream of 0.1 m steps, up to ten times faster when they come within 0.1 s **[game]**: the same stream the stock bumpers sent with their hold flag `onHold="1"` **[game]**. Since 2026-12-15 (the fourth layout, loaded and accepted that evening) the two sit on the stock buttons, the push on RB and the pull on LB. What was felt **[told]**: the push on a held Y was smooth (the second and third layouts), the pull on a held LB was smooth (the third), and the pull on a held RB was jerky (the second); a held RB is also *Interaction Mode* on foot in stock **[game]**, the likely cause **[inferred]**, so the fourth layout moves Interaction Mode to Y. Under it the push on a held RB is smooth too, and the pull on a held LB still (the user, the evening of 2026-12-15) **[told]**: so the Interaction Mode share was most likely the jerk **[inferred]**. No named mode paces a hold. **The pacing trial is over:** the second layout also gave each of the two `holdTriggerDelay="0.15" holdRepeatDelay="0.12"`, attributes the game uses on its own actions (19 lines of its file, every one an `<action>` element, `ui_up` among them), never on a mode or a per-device line **[game]**; after the load of 2026-12-14 at 7:37 PM its saved profile held both lines with `all` and neither attribute **[seen]**, and the unpaced stream proved smooth on a button with no other hold **[told]**, so the fourth layout has none. From the load of 2026-12-14 at 4:13 PM until the one at 7:37 PM the two set `press`, one step a press (the first layout), and the game held both with it **[seen]**. A rebind loaded without a mode keeps the mode the game already holds (one case seen, §2.5), so the new mode is named rather than left out.

Most actions have a **stock activation mode** (the *Activation* column of the catalog). The game's file spells the attribute three ways (`activationMode`, `ActivationMode` on 21 actions, `activationmode` on one) and `gamedata.py` reads all three (`reference/ISSUES.md` item 31). 106 actions have neither a mode nor a trigger flag in any spelling (59 of them have a menu name, `v_strafe_longitudinal` among them, `reference/ISSUES.md` item 24); their *Activation* cell is empty. Two actions can share one key with no attributes at all when their stock modes differ - `tap` fires only on a release inside 0.25 s, `delayed_press` only after a 0.25 s hold - which is how the "AP" key carried *dock* (tap) and *autoland* (hold) until 2026-12-08 (`reference/ISSUES.md` item 35). No key of this profile uses such a pair now.

Other modes the game supports (not all used here): `tap`, `double_tap`, `hold_toggle`, `smart_toggle`. A `<rebind>` can also carry `multiTap="2"` (require N taps) and other attributes - only add these if you know you need them.

### 2.4 Same button in multiple action maps

A physical button can appear in several action maps because **only one action map is active for a given context/operator mode at a time**. For example `js1_button1` is the trigger for *Fire Guns* (`spaceship_weapons`), *Fire Mining Laser* (`spaceship_mining`), and *Fire Focused Salvage Beam* (`spaceship_salvage`) - the trigger does the right thing depending on which operator mode the seat is in. This is intentional and is how a small number of physical controls drive flight, mining, and salvage. See [Operator-mode reuse](#5-operator-mode-reuse-mining--salvage).

### 2.5 Game defaults stay live under a custom profile ("ghost" bindings)

Loading `MOZA.xml` does **not** start from a blank slate. The game first applies its own stock layout (`defaultProfile.xml`) and then lays this file's `<rebind>`s on top. Stock **joystick** bindings are written as bare `button12` / `x` / `slider1` and land on **joystick 1 (`js1`)**. So any action this file does not mention keeps its stock `js1` binding - and if that button is one this profile uses for something else, **one press fires both**.

- **An action holds exactly one joystick input, across all joystick instances.** Rebinding an action (to `js1` *or* `js2`) replaces its stock joystick binding. If a profile gives one action two joystick `<rebind>` lines, the game keeps the **last** and silently loses the other. **Proven by the game's export after the 2026-11-26 load:**
  - `v_strafe_back` listed `js2_rotz` then `js1_button29`. The game kept only the button, and the throttle's reverse axis went dead.
  - `v_autoland` listed `js2_button10` then a `js1_ ` clear. The game kept only the clear, and Autoland went dead.
  - An earlier note here claimed a slot per joystick instance, on the strength of CIG's `layout_all_blank.xml` clearing `js1_ `, `js2_ ` and `js3_ ` in turn on every action. That reading was wrong: the three clears just overwrite one slot one after another.
  - So a clear next to a rebind is never needed, and is harmful if it comes second. `gamedata.py check` reports any action with more than one rebind of one device type as `MULTI-BIND`.
  - Each **device type** has its own slot (keyboard, mouse, gamepad, joystick). The stock keyboard binding of an action (`S` on `v_strafe_back`) stays live beside the joystick one.
  - **A profile can fill two slots of one action:** since 2026-12-14 actions of the controller block hold a joystick `<rebind>` and a gamepad one in one `<action>` element, the joystick line first; under its fourth layout (2026-12-15, loaded and accepted that evening) the distance pair's `js1_ ` clears beside `gp1_shoulderr` and `gp1_shoulderl`, *Interaction Mode*'s `js1_ ` clear beside `gp1_y` (`player_choice`), and reset rotation's `js2_button57` beside a `gp1_ ` clear (§4, `reference/ISSUES.md` item 39). Until then reset rotation held `gp1_shoulderl+a`, and the pair `gp1_y` with `gp1_x` (2026-12-14, afternoon), `gp1_y` with `gp1_shoulderr` (from that evening) and `gp1_y` with `gp1_shoulderl` (the third layout, 2026-12-15). One element with a rebind per device is CIG's own shape (`layout_all_blank.xml`) **[game]**, and the two lines are not a `MULTI-BIND`, which `gamedata.py check` counts per device type. The game keeps both side by side **[seen]**: after each load of 2026-12-14 (4:13 PM, and 7:37 PM with the second layout) its saved profile holds each of the three actions with its joystick line and its gamepad line, both as written, and `validate_actionmaps.py`, which compares the two slots apart (§10.3), lists all three `OK`. The saved profile of the 6:24 PM quit on 2026-12-15 holds the fourth layout the same way, *Interaction Mode*'s `js1_ ` clear beside `gp1_y` among them **[seen]**. So an action holds one input per device type, seen for the joystick and the gamepad.
  - **A gamepad clear, `gp1_ `, empties the gamepad slot as `js1_ ` empties the joystick one [seen, 2026-12-15].** The controller block's third layout turned five gamepad rebinds of 2026-12-14 (the four rotate actions and reset rotation's `gp1_shoulderl+a`) into `gp1_ ` clears. It was loaded at 9:25 AM on 2026-12-15 (the log's `MOZA.xml loaded` line), and the saved profile the game wrote at the 10:03 AM quit lists no rotate action and holds `tractor_beam_reset_rotation` with `js2_button57` alone **[seen]**: the clears emptied the slots the game held. None of the five actions has a stock gamepad input **[game]**, so an emptied slot equals stock and the export leaves it out, as it does the joystick clears of `reference/ISSUES.md` item 30. Where the export still lists the action for its other slot, as reset rotation for its joystick input, `validate_actionmaps.py` counts the emptied slot as the clear and lists it apart (§10.3).
- **Loading a profile is an overlay on what the game already holds, not a reset.** An action the file does not mention keeps its current binding, and that includes bindings from an *earlier version of this profile*. After the 2026-11-26 rework was loaded, the export still held nine bindings the new file had dropped: the old tap *Pin Selected Target* on `js2_button57` and the eight wing target-cycle actions on `js1_button49–56`, each double-firing with a new binding. `validate_actionmaps.py` lists these as `LEFTOVER`. To remove one, clear it in the game's Keybindings menu, or delete its `<action>` block from `…\Profiles\default\actionmaps.xml` with the game closed (how the nine were removed on 2026-11-26; a backup sits next to the file).
- **The overlay reaches a rebind's `activationMode` too [seen, one case].** The load of 2026-12-08 put in the clear of *Request Cargo Loading* (`v_atc_loading_area_request`, until then `js2_button8` with `delayed_press`), and the game then held `<rebind input="js1_ " activationMode="delayed_press"/>`: the clear went in, and the old mode stayed, though the file's `<rebind>` has no mode (`reference/ISSUES.md` item 35). A clear has no input to press, so the mode left on it is taken to change nothing **[verify]**. `validate_actionmaps.py` counts such a clear as the clear and lists it apart (§10.3). The load of 2026-12-14 emptied the slot: the game's saved profile no longer lists the action, which equals stock (the action has no stock joystick input), so the validator lists it `NOT-IN-EXPORT`, as it has the docking clear since 2026-12-08 **[seen]**. What made that load drop the mode when the two loads of 2026-12-08 kept it is not shown **[verify]**.
- **A load from the Options menu asks which device each part of the profile goes to [seen, a capture of 2026-12-14 at 7:37 PM].** *Keybindings > Control Profiles > Load* lists the profile's devices under *Device Profiles* (JoyStick, JoyStick, GamePad) and beside each a *Select Device to Load To* list: `1: MOZA AB6 FFB Base` and `2: MOZA MTQ Throttle P…` for the two joysticks, and for the GamePad a list that **starts on None**, with `1: N/A` below it. `1: N/A` is the connected Xbox controller: the dialog names it N/A, where the game's saved profile names it `Controller (Gamepad)`. Pick `1: N/A` before *Load*, or the controller's rebinds are not loaded (`reference/ISSUES.md` item 39): on None the GamePad part goes to no device **[inferred from the dialog; a load on None was not tried]**. At 7:37 PM the controller's seven rebinds reached the saved profile **[seen]**, so it was picked. That load left no line in `Game.log`, where a load from the console leaves `MOZA.xml loaded` **[seen]** (§10.3). The load of 9:25 AM on 2026-12-15 (the controller block's third layout) left `MOZA.xml loaded. Enjoy!` and no `pp_RebindKeys` line **[seen]**; it was made from the Options menu, after `bd07f02` was committed at 9:20:06 AM (the user's word, relayed by the lead) **[told]**. So a menu load leaves that line at least sometimes, and the one at 7:37 PM on 2026-12-14 left none **[seen]**; what decides it is not known **[verify]**. The load of the fourth layout left neither line: the log of the session that started at 5:35 PM on 2026-12-15 has no `MOZA.xml loaded` and no `pp_RebindKeys`, though the saved profile of its 6:24 PM quit holds that layout, the one of 10:03 AM held the third, and no session ran between them **[seen]**; most likely a menu load **[inferred]**. The dialog warns "Importing changes will overwrite your existing profile" **[seen]**; whether a menu load replaces what the game holds rather than overlaying it is not known **[verify]**.
- An action this file never mentions keeps the stock one. The export in `Profiles\default\actionmaps.xml` can't show you these: it lists only what *differs* from stock, which is also why a binding identical to stock (`v_pitch` = `js1_y`, the trigger = mining-laser fire) is missing from it.
- `python tools/gamedata.py check` lists every un-overridden stock joystick binding as a `GHOST` and flags the ones sitting on an input this profile also binds.

Per the game data, this is how the stock *Landing System (Toggle)* came to share a button with the sub-target hat (found 2026-11-20; the overlap was read from the files, not observed in flight). The ghosts that mattered are cleared in §4 (*Cleared game defaults*); the ones deliberately left alone are listed there too.

---

## 3. Physical control reference

Button indices come directly from the MOZA configurator diagrams (`diagrams/MOZA_AB6.png`, `diagrams/MOZA_MHG.png`, `diagrams/MOZA_MTQ.png`).

### 3.1 `js1` - MHG grip (1–29)

| # | Physical control | # | Physical control |
| --- | --- | --- | --- |
| 1 | Main index **trigger** (blade) | 16 | Right hat - **center press** |
| 2 | Top-left face thumb button | 17 | Lower/front thumb hat - **up** |
| 3 | Lower side button (pinky side) | 18 | Lower hat - **right** |
| 4 | Upper thumb button | 19 | Lower hat - **down** |
| 5 | Lower-center face thumb button | 20 | Lower hat - **left** |
| 6 | Trigger **second stage** (front of trigger) | 21 | Lower hat - **center press** |
| 7 | Left thumb hat - **up** | 22 | Upper thumb **rocker - up** |
| 8 | Left thumb hat - **right** (near knurled wheel press) | 23 | Upper rocker - **down** |
| 9 | Left thumb hat - **down** | 24 | Upper rocker - **center** |
| 10 | Left thumb hat - **left** | 25 | Top coolie/POV hat - **up** |
| 11 | Left thumb hat - **center press** | 26 | Top coolie hat - **right** |
| 12 | Right hat - **up** | 27 | Top coolie hat - **down** |
| 13 | Right hat - **right** | 28 | Top coolie hat - **left** |
| 14 | Right hat - **down** | 29 | Top coolie hat - **center press** |
| 15 | Right hat - **left** | | |

### 3.2 `js1` - AB6 base (49–62)

| # | Physical control | # | Physical control |
| --- | --- | --- | --- |
| 49 | Left wing button 1 (top) | 56 | Right wing button 4 (bottom) |
| 50 | Left wing button 2 | 57 | Left **"Slider"** lever - top |
| 51 | Left wing button 3 | 58 | Left "Slider" lever - middle |
| 52 | Left wing button 4 (bottom) | 59 | Left "Slider" lever - bottom |
| 53 | Right wing button 1 (top) | 60 | Right **"Dial"** lever - top |
| 54 | Right wing button 2 | 61 | Right "Dial" lever - middle |
| 55 | Right wing button 3 | 62 | Right "Dial" lever - bottom |

> **Buttons 25–29 are the MHG's top mini-stick, not a fixed hat.** The "top coolie hat" in these tables is the round thumb control at the top-center of the grip head. It only reports as buttons 25–29 (4 directions + press) while MOZA Cockpit has it in **Button Mapping** mode; in **Axis Mode** it reports two analog axes and no buttons. See §1.1.

> **Wing buttons (49–56)** are plain **momentary pushbuttons** (physically labeled 1–4 per wing): 49–52 = **left** wing, 53–56 = **right** wing. Since 2026-11-26 they are the always-live **power panel** (§4 *Power management*): since 2026-11-28 the left wing holds the power-assignment taps and the reset, and the right wing the power toggles and shields to max (`reference/ISSUES.md` item 29).
>
> ⚠ **Note (corrected):** The left **"Slider"** (57/58/59) and right **"Dial"** (60/61/62) are **mixed-mode levers**, *not* button-only as an earlier version of this doc claimed. Each emits **both** its 3 detent buttons (57 = top/100 … 59 = bottom/0; 60 = top/full … 62 = bottom/0) **and** a continuous **analog axis** - the js1 slider-family `js1_slider1` / `js1_slider2` (which lever maps to which needs `joy.cpl` confirmation, the same counter-intuitive name↔number mapping seen on the MTQ). Both are **maintained** (stay where you leave them), so they suit set-and-hold analog values, not momentary actions. They are currently **UNBOUND** in this combat profile (see `reference/ISSUES.md` item 7 for why). **Which of the two they emit is a MOZA Cockpit setting** (AB6 → Panel Settings → *Slider Axis Mode*, one dropdown per lever): on 2026-11-20 both were set to **Button Mapping** - buttons 57–62 only, no axis (§1.1). Switch a lever to an axis mode before giving it an analog job.

### 3.3 `js2` - MTQ throttle (1–65)

| # | Physical control | # | Physical control |
| --- | --- | --- | --- |
| 1 | Keypad **A1** | 25 | Lower-strip **toggle A** (metal 2-pos) - up |
| 2 | Keypad **A2** | 26 | Lower-strip **toggle A** (metal 2-pos) - down |
| 3 | Keypad **A3** | 27 | Lower-strip **toggle B** (metal 2-pos) - up |
| 4 | Keypad **A4** | 28 | Lower-strip **toggle B** (metal 2-pos) - down |
| 5 | Keypad **"NAV"** (mid-col top) | 29 | Lower-strip **toggle C** (gear-style plastic lever) - up |
| 6 | Keypad **"HDG"** (right-col top) | 30 | Lower-strip **toggle C** (gear-style plastic lever) - down |
| 7 | Keypad **"SPD"** (mid-col middle) | 36–40 | **FLAPS slider** (right, mixed buttons+axis): 40 rest "0" … 36 "FULL" - see slider note |
| 8 | Keypad **"ALT"** (right-col middle) | 31 / 43 | **SPEEDBRAKE slider** (far-left, mixed buttons+axis): 43 rest "DOWN", 31 "ARMED" - see slider note. *(32–35 / 41 / 42 = main-throttle detent buttons, sent only in MOZA's Button detent mode - see §1.1)* |
| 9 | Keypad **"FD"** (mid-col bottom) | 49/50/51 | Right Module **3-position switch** - 49 rest, 50 latched-forward, 51 momentary-back |
| 10 | Keypad **"AP"** (right-col bottom) | | |
| 11 | Upper round encoder - CCW/left | 52–56 | Right Module **"WPN" hat** (smaller, 4-way + press): 56↑ 55↓ 53→ 54← 52=press |
| 12 | Upper encoder - CW/right | 57–61 | Right Module **"COM" hat** (larger, 4-way + press): 61↑ 60↓ 58→ 59← 57=press |
| 13 | Upper encoder - center press | 62 | Left Module **analog mini-stick press** (stick axes `js2_x`/`js2_y`, center 32767) |
| 14 | Lower encoder - CCW/left | 63 | **Throttle-lever dial** - forward/CW click (incremental encoder; pairs with 64) |
| 15 | Lower encoder - CW/right | 64 | **Throttle-lever dial** - back/CCW click (incremental encoder; pairs with 63) |
| 16 | Lower encoder - center press | 65 | Left Module face button |
| 17–21 | **Rotary mode-selector knob** - 5 detents physically engraved **1–5** (17 = pos 1/full CCW … 21 = pos 5/full CW); rests on one | | |
| 22/23/24 | 3-position rocker (23 L / 22 C / 24 R) | | |

**Axes** (confirmed in `joy.cpl`): the **throttle is a synced pair of bodies** reporting as **X Rotation + Y Rotation** = `js2_rotx` + `js2_roty`; the throttle is bound on `js2_roty` (`v_strafe_forward`) and its twin `js2_rotx` is left alone. With MOZA's **Reverse Thrust** detent mode on (§1.1) the lever travel behind the idle detent reports as a second pair, **Z + Z Rotation** = `js2_z` + `js2_rotz` (MOZA's names). Both are unbound since the evening of 2026-11-26: reverse is the MHG stick press (`js1_button29` on `v_strafe_back`, `reference/ISSUES.md` item 24). From 2026-11-20 until then `js2_rotz` was a proportional reverse. Raw readings seen in MOZA Cockpit on 2026-11-20, before the idle calibration: rear stop 0, lower (idle) detent ≈ 8400, forward detent ≈ 51600, front stop 65535 - so with the lever's range calibrated over its full travel the forward detent sat at roughly 75 % throttle. **Since 2026-11-27 the range is calibrated between the two detents and the detent mode is *Disabled* (§1.1, `reference/ISSUES.md` item 25):** `js2_roty` runs from 0 at the idle detent to full at the forward detent, and the Z / RZ pair is not output. The **Left Module mini-stick** = `js2_x` (camera yaw) / `js2_y` (camera pitch) drives **camera look**. The two side sliders are the slider-family axes: **FLAPS** (far right) = joy.cpl's **"Slider"** axis = `js2_slider2`, and **SPEEDBRAKE** (far left) = joy.cpl's **"Dial"** axis = `js2_slider1` - both set in MOZA Cockpit to output their axis (§1.1), now bound to mining-power / salvage-spacing (see slider note). *(The joy.cpl name↔SC number is counter-intuitive - "Slider"→slider2, "Dial"→slider1 - confirmed via SC's in-game binder, not guessable from joy.cpl.)*

> **Throttle-lever dial (buttons 63/64):** a **detented thumb dial on the throttle lever**, *not* two Left-Module face buttons as an earlier version of this doc claimed. It is an **incremental rotary encoder** - each forward/CW click pulses button **63**, each back/CCW click pulses button **64** (a momentary pulse per click, no held/latched state). It is therefore only suited to **increment/decrement** pairs - it can't cleanly hold or toggle. It is **buttons-only** (no axis); the configurator's analog **"Dial"** axis is a *different* control - `joy.cpl` confirmed that axis is the **SPEEDBRAKE slider**, not this wheel (an earlier version of this doc guessed the Dial axis was this wheel - wrong). Note the "increment/decrement only" caveat is soft - a single deliberate click *does* fire a toggle once (ESP worked fine on it); it's just that *rolling* the wheel flips a toggle repeatedly, which is why ESP was moved off to A4. 63/64 drive `v_view_dynamic_zoom_rel_*`, which works in the **cockpit**; the 3rd-person `v_view_zoom_*` pair that once rode along on the same clicks was removed as dead. The other three zoom pairs (`zoom_*` / `spectate_*` / `pc_*`) are on-foot/spectator/interaction and can't fire from a pilot seat (rig is **vehicle-only**, see §1). The `view_fov`+camview experiment was **removed** - 3rd-person FoV zoom needs a *held* modifier (kb F4), and a momentary dial click can't hold anything (confirmed: stacking `view_fov` + `view_enable_camview_mode` on one click did nothing). So the dial does **cockpit zoom only**; 3rd-person FoV zoom stays on the keyboard (or a MOZA Pithouse macro that emits "hold F4 + tap NumPad±" per click). Buttons 63/64 firing is **confirmed in joy.cpl**. *(Buttons 62 and 65 are still believed to be the Left-Module mini-stick press and a face button respectively - re-verify if you find otherwise.)*

> **Side sliders - FLAPS (right) & SPEEDBRAKE (left):** two smooth-action levers. What each emits is a MOZA Cockpit setting (MTQ → Settings → *Flaps* / *Speedbrake*, §1.1); the profile only needs their **analog axes** (joy.cpl's **"Slider"** and **"Dial"**). In the June 2026 software both ran in a buttons-**and**-axis "mixed mode", which is what the detent numbers below describe. On 2026-11-20 FLAPS was set to **Axis Mode** (axis only - the detent buttons 36–40 are not emitted) and SPEEDBRAKE to **Split Mapping** (the 43 / 31 clicks plus the axis).
> - **FLAPS** (right): 5 engraved detents - **"0"** = button **40** (rest) · **"1"** = 39 · **"2"** = 38 · **"3"** = 37 · **"FULL"** = 36 - plus a smooth axis across the full throw.
> - **SPEEDBRAKE** (far left): rests at button **43** (engraved **"DOWN"**); a gentle nudge to the single click hits button **31** (**"ARMED"**); past that it slides smoothly to the bottom with **no further buttons** - just the axis down to 0.
>
> Both levers stay where you leave them (**maintained**, not self-centering), so they suit **set-and-hold analog values**, *not* momentary actions. **Now bound and confirmed in-ship (Golem + Salvation):** **FLAPS ("Slider" axis = `js2_slider2`) → mining laser power** (`v_mining_throttle`; rest ≈ 20% laser floor → FULL = 100%, no invert) and **SPEEDBRAKE ("Dial" axis = `js2_slider1`) → salvage beam spacing** (`v_salvage_beam_spacing_abs`; auto-mapped, no range to set) - both **modal** (active only in Mining / Salvage operator mode, so no flight/combat conflict). The **X/Y-Rotation** axes are the synced throttle pair, *not* these sliders. *(Buttons 32–35 and 41 / 42 are the main-throttle **detent buttons**, sent only while MOZA's Limit Output Mode is *Button*: observed on 2026-11-20 in that mode, the levers at rest lit **33 + 35**, pulled fully back they lit **32 + 34**, and 41 / 42 sit at the forward detent; 32 / 33 / 41 belong to the left body and 34 / 35 / 42 to the right, lighting in pairs because the bodies are synced. Until 2026-11 reverse was bound to button 34. The rig now runs in *Reverse Thrust* mode, where none of these are sent and reverse is the `js2_rotz` axis - §1.1.)*

> **Keypad labels (physical):** All keypad soft buttons (1–10) are **momentary press**. Left column = **A1–A4** (buttons 1–4). The mid+right 2×3 grid is engraved with MCP-style autopilot labels - **NAV** (5) · **HDG** (6) / **SPD** (7) · **ALT** (8) / **FD** (9) · **AP** (10) - repurposed to SC functions (see §4). The rotary knob's detents are engraved **1–5**.

> ⚠ **Note:** Buttons **44–48** are not present/labeled on the MTQ diagram - don't bind to them. The **rotary mode-selector knob does emit numbered buttons**: its five detents are **17–21** (see the row above). *(An earlier version of this doc wrongly described 17–21 as a "thumb directional hat" and claimed the rotary emits no buttons - both were incorrect; the diagram shows the knob's detents numbered 17–21.)*

---

## 4. Complete binding reference

Every binding currently in `MOZA.xml`, grouped by action map, with the official in-game label and what it does. **Input** = the XML `input=` value; **Control** = where that is on the hardware. The file holds **124 bindings + 16 clears across 23 actionmaps** (12 clears of game defaults, and 4 that empty slots an earlier version of this profile filled), one joystick `<rebind>` per action (the clears have their own tables at the end of this section). Beside the rig's, it holds **1 Xbox controller rebind for the hand mining tool** since 2026-12-24 (map `player`, loaded and accepted that evening, in a table of its own) and **3 Xbox controller rebinds and 5 controller clears** since 2026-12-15, for the hand-held tractor beam on foot: a trial in its fourth layout, loaded and accepted on 2026-12-15 and working on foot by the user's word, in its own table, *Hand-held tractor beam on the Xbox controller*, and counted apart from the rig's. Of the controller's, two rebinds are in `tractor_beam` and one, *Interaction Mode* on Y, in `player_choice`; the clears are all in `tractor_beam`. The three rebinds and one clear sit beside a joystick line in the same `<action>`, one per device type (§2.5).

> **Labels are the exact strings the 5.0 Keybindings menu shows** (from `global.ini`), so you can find an action in-game by searching for it. Two are worth knowing because the game's wording is unhelpful: `v_starmap` is listed simply as *Map*, and the game labels **both** `v_lights_on` and `v_lights_off` *Headlights (Enable)* - a CIG label slip; the tables below keep "Off" for the second one.

### Power management - `spaceship_power`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button49` | AB6 left wing 1 (top) | `v_engineering_assignment_weapons_increase` → *Weapons - Increase (Tap)* | Tap power toward **weapons**. Mirrors the weapons toggle on the right wing. |
| `js1_button50` | AB6 left wing 2 | `v_engineering_assignment_engine_increase` → *Engines - Increase (Tap)* | Tap power toward **engines** (thrusters). |
| `js1_button51` | AB6 left wing 3 | `v_engineering_assignment_shields_increase` → *Shields - Increase (Tap)* | Tap power toward **shields**. |
| `js1_button52` | AB6 left wing 4 (bottom) | `v_engineering_assignment_reset` → *Reset Assignments* | **Reset** the power assignment to balanced/even. **Confirmed in a ship by the user's report of 2026-12-15:** pressed at 5:42:53 PM in the Golem OX (the dashboard's recording), the power triangle reset **[told]** (`reference/ISSUES.md` item 36). |
| `js1_button53` | AB6 right wing 1 (top) | `v_power_toggle_weapons` → *Toggle Power - Weapons* | Cuts/restores weapon power. Only meaningful in SCM (weapons are stowed in NAV). |
| `js1_button54` | AB6 right wing 2 | `v_power_toggle_thrusters` → *Toggle Power - Thrusters* | Cuts/restores power to propulsion. Off = can't maneuver, lower engine signature (cold running). |
| `js1_button55` | AB6 right wing 3 | `v_power_toggle_shields` → *Toggle Power - Shields* | Cuts/restores shields. Re-enabling incurs a boot delay; shields are offline in NAV mode regardless. |
| `js1_button56` | AB6 right wing 4 (bottom) | `v_engineering_assignment_shields_max` → *Shields - Set to Max (Hold)* | **Hold** to put all power into shields (burst-tank; returns on release). Stock mode `hold`. |
| `js2_button23` | MTQ 3-pos rocker **left** | `v_power_set_off` → *Set Power Off* | Dedicated master power **OFF** (always off, not a toggle). **Confirmed in a ship by the dashboard's recordings of 2026-12-09 and 12-10:** 9 presses `agreed`, the power plants off 0.7 to 1.7 s later, none `differed` (`reference/ISSUES.md` item 36). |

> **Power panel (AB6 wings `js1_button49–56`, since 2026-11-26):** the user's layout. The **left wing** holds the assignment **taps** (weapons + / engines + / shields +, top to bottom) and the assignment **reset**; the **right wing** mirrors it with the power **toggles** (weapons / thrusters / shields) and **hold = shields to max**. The two wings' top three buttons were **swapped on 2026-11-28** (`reference/ISSUES.md` item 29), because the user taps the assignment far more often than they toggle power, and wanted every assignment button together on one wing; that version is loaded and accepted by the game (2026-11-28, §10.3), not yet reported flown. `spaceship_power` is always live, so the eight wing buttons carry **nothing else** in any mode: the combat target-cycle bank that sat there was deleted (the user never used it; general cycling is on the COM hat and the MHG hats), and the Mining / Salvage banks moved to the MHG right hat (`reference/ISSUES.md` item 22). Before this, the toggles were on MTQ keypad A1–A3 and the pips on the "WPN" hat, which now carries shield faces. No decrease binds - reset rebalances. **⚠ Action-map note:** `v_engineering_assignment_*` are placed in **`spaceship_power`** (the catalog confirms); if a button does nothing in-game, the action map is the suspect.

> **Master power rocker (`js2_button22/23/24`, bottom-center 3-position):** **left (23)** = master power **OFF** (`v_power_set_off`); **right (24)** = Flight Ready / power **ON** (`v_flightready`, in `spaceship_general`); **center (22)** = resting position, intentionally unbound. Keypad A1 is the mining **jettison** (hold), A2 / A3 fire the salvage beams left / right, and A4 toggles LAMP night-vision (see Mining, Salvage and Mode switching & LAMP).

### Ship systems & utilities - `spaceship_general`, `seat_general`

Flight Ready is in `spaceship_general`. MTQ toggle A's six door and port actions are in `seat_general` since 2026-12-18, for Star Citizen 5.0, which defines them there and no longer in `spaceship_general` **[game, build 5.0.205.33738]**; until then they sat in `spaceship_general`, where 4.10 defined them (`reference/ISSUES.md` item 41).

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js2_button24` | MTQ 3-pos rocker (right) | `v_flightready` → *Flight / Systems Ready* | One-press full startup: power + avionics + engines + shields to flight-ready. It powers up only: powering down is the rocker's left side, *Set Power Off* (`js2_button23`). The Flight Ready press is confirmed in a ship as a power-up by the dashboard's recordings up to 2026-12-26 (224 presses from the pilot's seat with the engines off, the engines on within 8 s after 203 of them). Seven presses with the engines already on, in five ships, turned nothing off **[seen]**, so it is no toggle, as this row said until 2026-12-27 (`reference/ISSUES.md` item 36). |
| `js2_button25` | MTQ **toggle A** up | `v_unlock_all_doors` + `v_open_all_doors` + `v_unlock_all_ports` → *Port Unlock All* | **All three** share this throw: unlocks **and** opens all doors/ramps, and unlocks all ports - "open up the ship". The ports were added on 2026-12-01 at the user's request (`reference/ISSUES.md` item 32). **Confirmed in flight by the user on 2026-12-02: toggle A worked both ways, doors and ports.** That was with the three in `spaceship_general`, on 4.10. **In `seat_general` since 2026-12-18**, the user's choice for 5.0 (`reference/ISSUES.md` item 41): same switch, same jobs, only the map changes. Toggle A is confirmed in `seat_general` on 5.0 by the dashboard's recording of 2026-12-19 (M80, 4:58 PM): the doors opened 1 s after the throw up and closed 1 s after the throw down. |
| `js2_button26` | MTQ **toggle A** down | `v_lock_all_doors` + `v_close_all_doors` + `v_lock_all_ports` → *Port Lock All* | **All three** share this throw: closes **and** locks every door, and locks all ports - "seal the ship". Ports added with the unlock (item 32), and confirmed with it (2026-12-02, above); the stock *Port Lock Toggle All* (Right Alt + K, in `seat_general` too in 5.0) stays on the keyboard. In `seat_general` since 2026-12-18 with the unlock, for 5.0, and confirmed there with it (item 41). |

### Lights - `lights_controller`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js2_button27` | MTQ **toggle B** up | `v_lights_on` → *Headlights (Enable)* | Forces exterior/interior lights **on** (discrete). **Confirmed in a ship by the dashboard's recordings of 2026-12-09 and 12-10** (7 presses `agreed`, none `differed`; `reference/ISSUES.md` item 36). |
| `js2_button28` | MTQ **toggle B** down | `v_lights_off` → *Headlights Off* | Forces lights **off** (run dark - visual only, not EM/IR stealth). Not confirmed yet: in the dashboard's recordings of 2026-12-09 four presses `agreed`, and one, at 12:52 PM in the Golem OX, left the lights on, which neither the check nor the page explains (`reference/ISSUES.md` item 36). One more press `agreed` on 2026-12-15 at 9:35:49 AM in the Golem OX, the lights off 1.0 s later **[seen]**; the 12:52 PM press stays unexplained, so the line stays open. |

### Flight & movement - `spaceship_movement`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_y` | MHG pitch axis | `v_pitch` → *Pitch* | Nose up/down. Pull back = nose up (the non-inverted default; no `invert` is set now - add `<flight_move_pitch invert="1"/>` in the js1 `<options>` to flip). Usually the fastest rotation axis. |
| `js1_x` | MHG roll axis | `v_roll` → *Roll* | Bank left/right. Roll-onto-target + pitch is the core aiming technique. |
| `js1_rotz` | MHG twist | `v_yaw` → *Yaw* | Nose left/right via grip twist. Usually the slowest axis. |
| `js1_button25` | MHG top mini-stick ↑ | `v_strafe_up` → *Strafe up (abs.)* | Translate straight up (no rotation). Digital thrust. **Moved here from the MTQ "COM" hat on 2026-11-23** (swapped with the target-acquisition cluster - see `reference/ISSUES.md` item 20). Needs the mini-stick in Button Mapping mode (§1.1). **All four strafe directions are confirmed in a ship by the dashboard's recordings of 2026-12-09 and 12-10:** each press moved the ship's speed (the check does not read the direction; `reference/ISSUES.md` item 36). |
| `js1_button27` | MHG top mini-stick ↓ | `v_strafe_down` → *Strafe down (abs.)* | Translate straight down. Confirmed, as strafe up. |
| `js1_button26` | MHG top mini-stick → | `v_strafe_right` → *Strafe right (abs.)* | Translate right without yawing. Confirmed, as strafe up. |
| `js1_button28` | MHG top mini-stick ← | `v_strafe_left` → *Strafe left (abs.)* | Translate left without yawing. Confirmed, as strafe up. |
| `js2_roty` | MTQ throttle lever (RY) | `v_strafe_forward` → *Throttle - Increase* | Main forward throttle axis. Behavior (absolute vs relative) depends on the cruise/throttle-mode toggle below. |
| `js1_button29` | MHG top mini-stick - **press** | `v_strafe_back` → *Throttle - Decrease* | **Hold for full reverse.** The user's choice on the evening of 2026-11-26: the throttle lever rests in its idle detent and the press reverses when needed, so the lever never has to be pulled through the detent lock. A button on this action is all-or-nothing. It reversed fine in this form on the first 2026-11-26 load (`reference/ISSUES.md` item 23); loaded again that evening and **confirmed in flight by the user** (`reference/ISSUES.md` item 24). **Must stay the only rebind on this action:** the game keeps one joystick input per action (§2.5), so the MTQ's reverse axis `js2_rotz`, which made reverse proportional from 2026-11-20, is unbound (`reference/ISSUES.md` item 24). Clicking the stick in while strafing (25–28) also fires it - push the directions without pressing. Needs the mini-stick in Button Mapping mode (§1.1). |
| `js2_button51` | MTQ Right Module switch - **momentary back** | `v_space_brake` → *Spacebrake* | Active full-stop on all axes (the "handbrake"). Hold to brake; springs back to rest (49) = `v_vtol_off`, an idempotent SET that's harmless to re-fire on every brake release. Rest (49) = VTOL off, forward-latch (50) = VTOL on (see VTOL rows below). |
| `js2_button65` | MTQ Left Module face button | `v_afterburner` → *Boost* | Boost - burst of extra acceleration from a depletable pool; also overrides proximity assist while held. **Confirmed in a ship by the dashboard's recordings of 2026-12-09 and 12-10** (33 presses `agreed`, none `differed`; `reference/ISSUES.md` item 36). |
| `js2_button9` | MTQ keypad **"FD"** (mid-bottom) | `v_toggle_jump_request` → *Jump Drive - Request Jump* | Engages **inter-system jump-point** travel (e.g. Stanton↔Pyro) - distinct from in-system quantum. Sits **directly below the quantum key** (7) → travel column. Moved off `js1_button56` (AB6 right wing 4, now free). **Fires on the press since 2026-12-08** (`activationMode="press"`, the user's choice, §2.3): the stock `tap` fires only on a release within 0.25 s (`reference/ISSUES.md` item 35). The FD key's press mode is loaded and accepted by the game (2026-12-08), and confirmed in a ship by the dashboard's recording and the log of the morning of 2026-12-09. There a press of 237 ms, at 8:31 AM in the Golem OX at the Pyro Gateway, was followed by the jump: the log puts the ship at the Stanton Gateway, on the Pyro side, at 8:32 AM. That press was short enough that the old `tap` may also have fired, so a press of 0.25 s or longer firing is still to be seen. Two more presses that day were each followed by a jump, and were as short: 236 ms at 12:38 PM (the Golem OX, Pyro to Stanton) and 235 ms at 3:00 PM (the C8R Pisces, the Nyx Gateway to Nyx) **[seen, the recordings and the log; the press as the cause inferred]** (`reference/ISSUES.md` item 35). A fourth followed on 2026-12-10: 236 ms at 4:27 PM, the Liberator from the Nyx Gateway to the Stanton Gateway in Nyx (same item). Under the old `tap` the key worked too: the user's report, and presses before trips through a jump point on 2026-12-04 and 2026-12-07 in the dashboard's recordings (`reference/ISSUES.md` item 35). |
| `js2_button5` | MTQ keypad **"NAV"** (mid-top) | `v_master_mode_cycle` → *Cycle Master Mode (Short Press)* | Toggles **SCM** (combat: weapons/shields) ↔ **NAV** (travel: quantum, higher speed, weapons offline). Physical "NAV" label matches. **Fires on the press since 2026-12-08** (`activationMode="press"`, the user's choice, §2.3): the stock `tap` fires only on a release within 0.25 s, and the user's usual press often ran past that and did nothing (`reference/ISSUES.md` item 34). The NAV key's press mode is loaded and accepted by the game (2026-12-08), and confirmed in a ship by the dashboard's recording of that evening. There the recording checks agree both ways, from NAV to SCM and from SCM to NAV, in the Liberator and the Golem OX, and 16 of the session's 17 presses changed the mode (the 17th fell in a break of the telemetry). In the C8R Pisces on 2026-12-09 (2:40 PM) all 8 presses changed it, both ways, the longest 252 ms **[seen, the recording]**; a press that near 0.25 s would often have worked under the old `tap` too, so what the press mode changed shows in the rate, not in one press (`reference/ISSUES.md` item 34). The game also has *Set Master Mode to Nav* / *to SCM* (`v_master_mode_set_nav` / `_set_scm`, stock mode `press`, unbound), which set one mode instead of flipping. |
| `js2_button12` | MTQ upper encoder CW | `v_ifcs_speed_limiter_increment` → *Speed Limiter - Step Up (tap)* | Raises the SCM speed cap. |
| `js2_button11` | MTQ upper encoder CCW | `v_ifcs_speed_limiter_decrement` → *Speed Limiter - Step Down (tap)* | Lowers the speed cap - fly slow/precise; tighter turns. |
| `js2_button13` | MTQ upper encoder **center press** | `v_ifcs_speed_limiter_toggle` → *Speed Limiter - Enable / Disable* | Switches the speed cap on/off. Self-contained dial: turn 11/12 to set the cap, push 13 to engage/release it (instant full-speed sprint or back to capped). **Fires on the press since 2026-12-18** (`activationMode="press"`, the user's choice, §2.3; stock `tap`, `reference/ISSUES.md` item 40). The speed limiter press is confirmed in a ship both ways by the dashboard's recording of 2026-12-19 (three presses inside a quantum jump: its switch off, on and off, each within a second). |
| `js2_button15` | MTQ lower encoder CW | `v_accel_range_increment` → *Acceleration Limiter - Step Up (tap)* | Raises the acceleration (G-force) cap - snappier, harsher Gs. |
| `js2_button14` | MTQ lower encoder CCW | `v_accel_range_decrement` → *Acceleration Limiter - Step Down (tap)* | Lowers the G-force cap - smoother, safer from blackout. |
| `js2_button16` | MTQ lower encoder **center press** | `v_ifcs_toggle_gforce_safety` → *G-Force Safety On/Off (Toggle / Hold)* | G-Safe - caps maneuvers to stop the pilot blacking out; off = full performance, blackout risk. Self-contained dial: turn 14/15 to set the accel/G cap, push 16 to toggle the safety that governs it. **Moved here from `js1_button51`.** **Fires on the press since 2026-12-18** (`activationMode="press"`, the user's choice, §2.3; stock `tap`, `reference/ISSUES.md` item 40). The G-safe press is confirmed in a ship both ways by the dashboard's recording of 2026-12-19 (three presses inside a quantum jump: its switch off, on and off, each within a second). |
| `js2_button8` | MTQ keypad **"ALT"** (right-mid) | `v_atc_request` → *Request Landing* | Hails ATC for a pad/hangar; opens doors/forcefields when in range. At a station it also reserves a docking tube for the Liberator's collar: the Liberator docked and undocked on this request alone on 2026-12-07 (`reference/ISSUES.md` item 35). **Swapped onto "ALT" from "AP"/10.** Moved off `js1_button53` (now free). **Fires on the press since 2026-12-08** (`activationMode="press"`, the user's choice, §2.3): the stock `tap` fires only on a release within 0.25 s. **Alone on the key since then:** the hold beside it, *Request Cargo Loading*, is off the rig (see *Cleared game defaults and old bindings*). The ALT key's press mode is loaded and accepted by the game (2026-12-08), and the key is confirmed working in a ship by the dashboard's recording and the log of that evening. It reserved a docking tube and started the undock for the Liberator, and got the Golem OX a hangar twice. Every press that worked was short enough that the old `tap` may also have fired, so a longer press firing is still to be seen. Two later sessions on 2026-12-09 did not change that **[seen, the recordings and the log]**: the presses that got a hangar were 250 ms or shorter (the last two, in the C8R Pisces at 2:50 and 3:10 PM, 150 and 127 ms), and the presses past 0.25 s (two at Orison at 1:05 PM, eight at the Stanton Gateway in Nyx at 3:11 PM, one held 2,268 ms) went unanswered along with shorter presses in the same bursts, which shows nothing either way **[inferred]** (`reference/ISSUES.md` item 35). The sessions of the evening of 2026-12-09 and of 2026-12-10 added two presses of 254 ms and one of 250 ms that got their answer (a hangar, or a place in the hangar queue) **[seen, the recordings and the log]**: past 0.25 s by the dashboard's measure, but too near it to show how the game judged them **[inferred]**, so a press clearly past 0.25 s firing is still to be seen (`reference/ISSUES.md` item 35). |
| `js2_button29` | MTQ **toggle C** up (gear lever) | `v_retract_landing_system` → *Landing System (Retract)* | Gear **up**. Gear-shaped plastic lever - its position mirrors gear state. **Both gear actions are confirmed in a ship by the dashboard's recordings of 2026-12-09 and 12-10** (up 12 presses `agreed`, down 10, none `differed`; `reference/ISSUES.md` item 36). |
| `js2_button30` | MTQ **toggle C** down (gear lever) | `v_deploy_landing_system` → *Landing System (Deploy)* | Gear **down**. Lever down = gear down (aircraft convention). Confirmed, as gear up. |
| `js2_button10` | MTQ keypad **"AP"** (right-bottom) | `v_autoland` → *Autoland* | Autopilot lands on an ATC-assigned pad when gear is down and you're close. **Swapped onto "AP" from "ALT"/8.** **Fires on the press since 2026-12-08** (`activationMode="press"`, the user's choice, §2.3): the stock `delayed_press` fires only after a ~0.25 s hold. **Alone on the key since then:** the tap beside it, *Docking (Initiate)*, is off the rig (see *Cleared game defaults and old bindings*). The AP key's press mode is loaded and accepted by the game (2026-12-08), and confirmed in a ship by the user's report of 2026-12-09. That evening at the Stanton Gateway in Nyx, after 45 presses of the key, the log's auto-dock checks stop short of the tube and the telemetry shows the Liberator's engines off and its fuel topping up, the seen part; the log has no Autoland or docking line (`reference/ISSUES.md` item 35). In the C8R Pisces at the Stanton Gateway in Nyx on 2026-12-09, three presses of about 365 ms at 3:10:53 to 3:10:54 PM were followed, half a second after the third, by ESP and G-safe going off, as before that docking, and 8.5 s after it by the landed reading, with the log silent on Autoland **[seen, the recording and the log]**; Autoland most likely landed it **[inferred]**. Presses that long would have fired the old hold too, so they show nothing about the press mode. On 2026-12-10 at about 4:07 PM four shorter presses in the C8R Pisces, of 213 to 238 ms, were each followed within 1 s by ESP and G-safe going off and 1 to 2 s later by the landed reading **[seen, the recording]**: Autoland most likely, on presses the old hold would not have fired by the dashboard's measure, though a length that near 0.25 s does not say how the game judged them **[inferred]** (`reference/ISSUES.md` item 35). Gear toggle is now **only** on the gear lever (29/30); the stock `js1_button12` gear toggle is cleared (see *Cleared game defaults*). This one rebind also replaces the stock Autoland on `js1_button12` (the right hat UP), because an action has a single joystick binding. A `js1_ ` clear added beside it on 2026-11-26 wiped the binding (the last rebind wins) and was removed the same day (§2.5). Autoland as a hold on this key was confirmed in flight by the user (2026-11-28, after the Golem runs of 2026-11-27). |
| `js2_button50` | MTQ Right Module switch - **forward-latch** | `v_vtol_on` → *Enable VTOL* | Engages VTOL thrust mode (rotates/redirects thrusters for vertical lift) on VTOL-capable ships. Flick the switch forward; it stays latched. **Confirmed in a ship by the dashboard's recordings of 2026-12-09** (7 presses `agreed`, in the Golem OX and the Argo MOLE, none `differed`), and in the Golem Teach's Special on 2026-12-12 (1 press `agreed` at 3:57 PM; `reference/ISSUES.md` item 36). |
| `js2_button49` | MTQ Right Module switch - **rest/default** | `v_vtol_off` → *Disable VTOL* | Disengages VTOL. As a discrete idempotent SET it re-fires on every space-brake release (51 springs back through 49) with no ill effect, so the switch position always reflects true VTOL state. Moved here off the COM-hat press (`js2_button57`; since 2026-11-28 a **tap** there is *Pin Selected Target*). **Confirmed in a ship by the dashboard's recordings:** in the Argo MOLE on 2026-12-09 (2 presses `agreed`, none `differed`; the MOLE left the fleet on 2026-12-10), and in a kept ship, the Golem Teach's Special, on 2026-12-12 (1 press `agreed` at 4:01 PM, none `differed`; `reference/ISSUES.md` item 36). |

### Quantum travel, navigation & docking - `spaceship_quantum`, `spaceship_hud`, `spaceship_docking`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js2_button7` | MTQ keypad **"SPD"** (mid-middle) - **tap or hold** | `v_toggle_qdrive_engagement` → *Engage Quantum Drive (Hold)* | Spools & engages the quantum drive for **in-system** travel (needs NAV mode + an aligned marker). **Fires on the press since 2026-12-08** (`activationMode="press"`, the user's choice, §2.3), so a quick tap engages as a hold does; the stock mode, `delayed_press`, fires only after a ~0.25 s hold, as the game's label says (`reference/ISSUES.md` item 34). Press again to drop out, so a brush of the key in a jump now drops out too: the user confirmed the drop-out on 2026-12-09, and the recording shows two presses ending a jump (6:53:24 and 7:26:14 PM, `reference/ISSUES.md` item 34). The SPD key's press mode is loaded and accepted by the game (2026-12-08), and confirmed in a ship by the dashboard's recording of that evening. There quick taps of the key, of 125 and 132 ms, each started a quantum jump, in the Liberator and the Golem OX. (Physical "SPD"/speed label - loose quantum match.) |
| `js2_button6` | MTQ keypad **"HDG"** (right-top) | `v_starmap` → *Map* | Opens the 3D star map (mobiGlas) to pick a quantum destination. (Physical "HDG"/heading label - loose nav match.) |

> **Docking is off the rig since 2026-12-08.** *Docking (Initiate)* (`v_toggle_docking_request`, `spaceship_docking`) was a tap of "AP" from 2026-11 and was never tried in a ship. By the game files it is the request for docking with another ship, a refueling ship or a carrier **[game]**; at a station the Liberator docked and undocked on *Request Landing* ("ALT") alone (`reference/ISSUES.md` item 35). Its map now holds only its clear (*Cleared game defaults and old bindings* below); the keyboard keeps the stock Right Alt + N.

### Mode switching & LAMP - `seat_general`, `turret_movement`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button4` | MHG upper thumb button | `v_toggle_missile_mode` → *Toggle Missile Operator Mode* | Switches the seat between **gun** and **missile** operator interfaces. **Fires on the press since 2026-12-18** (`activationMode="press"`, the user's choice, §2.3; stock `press` in 4.10, `tap` in 5.0 **[game]**, `reference/ISSUES.md` item 40). The missile-mode button is confirmed in a ship both ways by the dashboard's recordings of 2026-12-19 (into missile mode at 10:36 AM and 2:23 PM, out of it at 2:23 PM, each 0.1 s or less after the press). |
| `js2_button17` | MTQ mode knob - detent 1 (full CCW) | `v_set_guns_mode` → *Set Guns Operator Mode* | Sets the seat to **Guns** operator mode. **Default park position** for the knob (combat-ready). |
| `js2_button18` | MTQ mode knob - detent 2 | `v_set_missile_mode` → *Set Missile Operator Mode* | Sets **Missile** operator mode. Overlaps the quick gun↔missile toggle on `js1_button4` (deliberate set vs fast flip). |
| `js2_button19` | MTQ mode knob - detent 3 (center) | `v_set_scan_mode` → *Set Scanning Operator Mode* | Selects the **Scanning** operator mode (radar/ping). |
| `js2_button20` | MTQ mode knob - detent 4 | `v_set_mining_mode` → *Set Mining Operator Mode* | Selects the **Mining** operator mode (mining-capable ships only). |
| `js2_button21` | MTQ mode knob - detent 5 (full CW) | `v_set_salvage_mode` → *Set Salvage Operator Mode* | Selects the **Salvage** operator mode (salvage-capable ships only). |
| `js2_button21` | MTQ mode knob - detent 5 (full CW) | `v_enter_remote_turret_1` → *Enter Remote Turret 1* | Enters the **Golem OX's tractor view**, the rear turret's own camera, the only place its tractor beam answers: the turret's record makes it usable only in its remote camera, and entering the view puts the seat in Salvage mode by itself **[game]**. Shares the detent on purpose with *Set Salvage Operator Mode*: knob to 5 = the beam's view, the user's choice of 2026-12-14. No stock input on any device; stock mode `press`, so it fires once as the knob lands on 5 and not again while the detent stays held (no attribute). Of the fleet's pilot seats only the OX's dashboard has a remote camera **[game]**, so elsewhere detent 5 should only set Salvage mode **[inferred: how the action finds a turret is in code]**. **The knob's way into the OX's tractor view is confirmed in a ship by the user's report of 2026-12-14** (`reference/ISSUES.md` item 38). Loaded and accepted by the game that afternoon, detent 5 took them into the Golem OX's tractor view and the beam worked there; the dashboard's recording shows the knob on 5 and the operator mode reading Salvage **[seen]**. |
| `js2_button20` | MTQ mode knob - detent 4 | `turret_remote_exit` → *Exit Remote Turret* (`turret_movement`) | Leaves the OX's tractor view: knob off 5 = back in the cockpit, and 4 is the first detent the knob reaches on the way off 5. The seat goes back to the operator mode it had before the view **[game]**; the OX's pilot seat has no Mining mode **[game]**, so *Set Mining Operator Mode* on the same detent should do nothing there **[inferred]**. `turret_movement` is taken to be live only inside a turret **[inferred: which maps a seat state enables is in code]**, so outside one detent 4 stays plain Mining mode. Stock keyboard Y, no stock joystick input, and no attribute: the stock trigger flags are press, hold and release, so a knob held on 4 gives the press as it lands and the holds while it stays, and the exit fires whether the game acts on the press or on a hold **[game: the flags]**. On a turn from 4 to 5 the release of 4 reaches the game in the same report as the press of 5 **[seen: 12 of 12 such turns in the dashboard's recordings]**; whether the game could take it as an exit once the view is open is not known **[verify]**. **The knob's way out of the OX's tractor view is loaded and accepted by the game (2026-12-14), not yet reported working in a ship** (`reference/ISSUES.md` item 38). In the view that afternoon the user turned the knob from 5 to 4 and back once **[seen, the dashboard's recording]** and did not say whether the view closed. The recording cannot show it: the operator mode read Salvage throughout, and the mode the exit puts back may itself be Salvage, since detent 5 also sets Salvage mode on the same press **[inferred]**. |
| `js2_button4` | MTQ keypad **"A4"** | `v_light_amplification_toggle` → *Light Amplification Toggle* | Toggles canopy night-vision (Light Amplification). LAMP-equipped ships only. Used often, so A4 is LAMP alone (a tap/hold share with decoupling was tried and dropped on 2026-11-26). Back on A4 after **ESP was unbound** - ESP and proximity assist are left **enabled-by-default** (in settings) and never toggled. The earlier LAMP-on/off pairing with the lights switch (27/28) was dropped - 27/28 are lights-only. **Back on the game's own `tap` since the evening of 2026-12-19** (no mode named, the user's choice, §2.3, `reference/ISSUES.md` item 42): a quick tap switches it, and a press held past about 0.25 s does nothing. LAMP on A4 is confirmed in a ship both ways on its stock tap by the dashboard's recording of 2026-12-20 (seven presses `agreed`, on and off, in the M80, none `differed`), and the Stream Deck's key works with it. From 2026-12-18 it fired on the press, which worked from A4 both ways and left the Stream Deck's LAMP key without effect. Under the stock `tap` it was confirmed in a ship both ways by the dashboard's recordings: off to on twice on 2026-12-09 (the Golem OX), on to off twice on 2026-12-10 (the MISC Prospector), none `differed` (`reference/ISSUES.md` item 36). |
| `js1_button3` | MHG lower side button (pinky) | `v_view_look_behind` → *Look behind* | **Hold** for a rear-view camera (check your six); keeps full stick/flight control (only the camera swings rear) and snaps back on release. **⚠ Lives in `seat_general`, not `spaceship_view`** - despite the `v_view_` prefix, CIG files look-behind under "seats & operator modes" (the catalog confirms; a first attempt in `spaceship_view` silently did nothing). **Confirmed working in cockpit view.** Replaced `v_view_freelook_mode` (a genuine `spaceship_view` action), which detached the view and felt like losing control when this pinky button was held unconsciously. *Cockpit-only:* SC has no 3rd-person look-behind action - in external view, orbit the camera with the MTQ mini-stick instead. |

> ⚠ **Note:** These five sit on the **rotary mode-selector knob** (detents 17–21), each directly **setting** one operator mode (`v_set_*_mode` are discrete activators, not "sub-modes" of a cycle). Operator modes are separate from Master Modes (SCM/NAV, cycled on `js2_button5`). Because the knob is a **maintained selector**, its physical position may not match the actual operator mode after seat entry or another mode change - turn off-and-back onto a detent to re-assert it. Since 2026-12-14 detent 5 also enters the Golem OX's tractor view and detent 4 leaves it (the last two rows of the table above, `reference/ISSUES.md` item 38). **Flight** and **Quantum** operator modes are intentionally *not* on the knob: Guns mode covers combat-flight, and quantum travel is handled by NAV master mode + QD-engage (`js2_button7`), so dedicated detents for them were redundant.

### Targeting - `spaceship_targeting`, `spaceship_targeting_advanced`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button11` | MHG left hat center press | `v_target_lock_selected` → *Lock Selected Target* | Hard-**locks** the selected contact (enables lead pips + missile lock). |
| `js1_button5` | MHG lower-center face button | `v_target_under_reticle` → *Lock Target Under Reticle* | Locks whatever is under the crosshair - "target what I'm aiming at". **Salvage:** the tractor beam's detach (see *Tractor beam*). |
| `js1_button8` | MHG left hat → | `v_target_cycle_hostile_fwd` → *Cycle Lock - Hostiles - Forward* | Cycles forward through hostiles only. |
| `js1_button10` | MHG left hat ← | `v_target_cycle_hostile_back` → *Cycle Lock - Hostiles - Back* | Cycles backward through hostiles only. |
| `js1_button12` | MHG right hat ↑ | `v_target_cycle_subitem_fwd` → *Cycle Lock - Sub-Target - Forward* | Cycles **sub-targets** (components) of the locked ship - focus-fire thrusters/weapons/power plant to disable. Moved to the stick (off MTQ keypad 9). **Mining:** module slot 1. **Salvage:** focus all heads (since 2026-11-26). |
| `js1_button14` | MHG right hat ↓ | `v_target_cycle_subitem_back` → *Cycle Lock - Sub-Target - Back* | Sub-target **back** - completes the ↑/↓ pair with button 12. **Mining:** module slot 3. **Salvage:** flip the beam axis. |
| `js1_button13` | MHG right hat → | `v_target_cycle_attacker_fwd` → *Cycle Lock - Attackers - Forward* | Locks whoever is **currently attacking you** - snap to the active threat in a furball. Moved to the stick (off MTQ keypad 10). **Mining:** module slot 2. **Salvage:** focus the right head. |
| `js1_button15` | MHG right hat ← | `v_target_cycle_attacker_back` → *Cycle Lock - Attackers - Back* | Attacker **back** - completes the →/← pair with button 13. **Mining:** nothing. **Salvage:** focus the left head. |
| `js2_button61` | MTQ "COM" hat ↑ | `v_target_cycle_all_fwd` → *Cycle Lock - All - Forward* | Cycles **all** contacts in scanner range (not just hostiles) forward. **Moved here from the MHG top mini-stick on 2026-11-23** (swapped with strafe - see `reference/ISSUES.md` item 20). |
| `js2_button60` | MTQ "COM" hat ↓ | `v_target_cycle_all_back` → *Cycle Lock - All - Back* | Cycles all contacts back. |
| `js2_button58` | MTQ "COM" hat → | `v_target_cycle_hostile_reset` → *Cycle Lock - Hostiles - Reset to Closest* | **Snap-lock the closest hostile** - the best panic-target button in a furball. |
| `js2_button59` | MTQ "COM" hat ← | `v_target_cycle_pinned_fwd` → *Cycle Lock - Pinned - Forward* | Cycles through **pinned** targets. |
| `js2_button57` | MTQ "COM" hat - **press** | `v_target_pin_selected` → *Pin Selected Target* | **Pins** the current target so you can cycle back to it (COM hat ←). On the press since 2026-12-18 (`activationMode="press"`, the user's choice, §2.3; stock `tap`, `reference/ISSUES.md` item 40), and nothing else on this press in combat (in Salvage mode it is the tractor beam's reset rotation, see *Tractor beam*). **This action, not its hold version, since 2026-11-28** (`reference/ISSUES.md` item 30; a tap until 2026-12-18): from 2026-11-26 it was the hold version and a tap here was the decoupled toggle, which is now off the rig. In `spaceship_targeting`, not `_advanced` (see the note below). |

> **The MHG right hat is a multi-mode bank (since 2026-11-26):** sub-target / attacker cycling in combat; in **Mining** / **Salvage** operator mode the same five inputs become those modes' banks (see *Mining* / *Salvage*). Safe because targeting maps go inactive in mining/salvage - the same gating the left hat relies on (hostile cycle in combat, salvage beams in salvage). The AB6 wings that used to do this job are now the always-live power panel, and their combat target-cycle set was deleted.

> **Targeting layout:** the **left hat** (lock + hostile cycle) and **right hat** (sub-target/attacker cycle ↑↓/→← + gimbal press) carry the core combat targeting; the MTQ **"COM" hat** adds an **acquisition cluster** - cycle-all, closest-hostile snap, and pin/cycle-pinned - complementing rather than duplicating the hats. (That cluster sat on the MHG top mini-stick until 2026-11-23, when it swapped places with strafe because it was rarely used.) Since 2026-11-28 the hat **press** pins and does nothing else in combat (a tap until 2026-12-18) (in Salvage mode, the tractor beam's reset rotation); from 2026-11-26 it was a tap for the decoupled toggle and a hold to pin (`reference/ISSUES.md` item 30). **✅ Action-map (resolved):** pin (`v_target_pin_selected`; its hold twin `v_target_pin_selected_hold` was used from 2026-11-26 to 11-28) lives in `spaceship_targeting` (alongside `v_target_lock_selected`), **not** `spaceship_targeting_advanced` - the game's own exported `actionmaps.xml` *drops* pin from the *advanced* map (so pinning did nothing there), confirming it belongs with the basic lock action (see §10). **Since 2026-12-18 all five of the hat's inputs fire on the press** (`activationMode="press"`, the user's choice, §2.3; stock `tap`, `reference/ISSUES.md` item 40). The COM hat's five press modes are confirmed in a ship by the user's word of 2026-12-27.

### Radar & scanning - `spaceship_radar`, `spaceship_scanning`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button20` | MHG lower hat ← | `v_invoke_ping` → *Activate Ping (Hold & Release)* | Active radar ping - reveals/marks contacts by their cross-section (also gives away your position). |
| `js1_button18` | MHG lower hat → | `v_scanning_trigger_scan` → *Activate Scanning* | **Hold** to scan the target under the reticle for detailed info (requires Scan operator mode). |
| `js1_button17` | MHG lower hat ↑ | `v_inc_scan_focus_level` → *Increase Scanning Angle* | **Narrows the scan cone, confirmed by the user on 2026-11-28 (`reference/ISSUES.md` item 26).** The game's label and its description (*Increase the angle of the Scanning Cone*) read the other way. **Salvage:** vehicle tractor distance + (trial, see *Salvage*). |
| `js1_button19` | MHG lower hat ↓ | `v_dec_scan_focus_level` → *Decrease Scanning Angle* | **Widens the scan cone, confirmed by the user on 2026-11-28 (`reference/ISSUES.md` item 26).** The game's label and its description (*Decrease the angle of the Scanning Cone*) read the other way, as above. **Salvage:** vehicle tractor distance − (trial). |

### Weapons - `spaceship_weapons`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button1` | MHG main trigger | `v_weapon_preset_fire_guns0` → *Weapon Presets - Fire Guns Group 1* | Fires **weapon group 1** - and the **selected preset** too, through the stock *Weapon Preset - Fire* left on this trigger (see the note below). |
| `js1_button6` | MHG trigger stage 2 | `v_weapon_preset_fire_guns1` → *Weapon Presets - Fire Guns Group 2* | Fires **weapon group 2**. |
| `js1_button22` | MHG upper rocker ↑ | `v_weapon_preset_next` → *Weapon Presets - Next* | Cycles weapon grouping/preset forward. |
| `js1_button23` | MHG upper rocker ↓ | `v_weapon_preset_prev` → *Weapon Presets - Previous* | Cycles weapon grouping/preset backward. |
| `js1_button24` | MHG upper rocker center | `v_weapon_aim_type_cycle` → *Aim Mode - Cycle* | Swaps the aim type between PIP aiming and automatic, **in a turret seat only**: CIG's notes for Alpha 4.3.2 say it does nothing from a pilot seat **[ref]**, so in combat the press is idle in every ship flown alone. |
| `js1_button16` | MHG right hat center press | `v_weapon_gimbals_state_toggle` → *Gimbal State - Toggle Locked / Unlocked* | Gimbals locked (the HUD's **FXD**: the guns point ahead, the full fire rate) or unlocked (**MAN**: gimballed guns turn onto the crosshair, which follows the look direction or the VJoy) **[ref: CIG's notes for 3.23.0 and 4.3.2; the HUD's words game]**. MAN fires at 85 % of the rate **[game]**. All four of the M80's guns are on gimbals, 15° each way **[game]**, and on MAN the user's shots seem to meet on one point, which is what they want (2026-12-24 **[told]**; `reference/ISSUES.md` item 43). There is no automatic aim for a pilot since 3.23; *Precision Targeting* (`js1_button21`) is the nearest thing: the ship leads the gimbals to the spot under the crosshair **[ref]**. **Fires on the press since 2026-12-24** (`activationMode="press"`, §2.3; stock `tap`). The gimbal toggle's press mode is confirmed in a ship both ways by the dashboard's recording of 2026-12-24 (locked at 6:49 PM and unlocked at 6:51 PM, each less than a second after the press). Not live in missile mode. **Salvage:** reset the salvage gimbal (since 2026-11-26). |

> ⚠ **Note:** `fire_guns0` / `fire_guns1` are **weapon group 1 / group 2**, *not* "trigger stage 1 / stage 2" (the XML comments previously implied the latter and have been corrected). The `0`/`1` suffix is the weapon group, independent of which physical trigger stage you put it on. (Here group 2 is conveniently on the trigger's 2nd stage, `js1_button6`.) Until you actually split your guns into two groups in the MFD, group 2 may have nothing to fire.

> **The trigger also fires the *selected* weapon preset (a stock default left in place on purpose).** The game's stock layout binds `v_weapon_preset_attack` → *Weapon Preset - Fire* to joystick button 1, and this file doesn't override it, so `js1_button1` fires **the currently selected preset *and* guns group 1**. With the default selection (group 1) the two are the same thing. It is what gives the rocker's *Weapon Presets - Next / Previous* (22/23) something to act on: step the selection to group 2 and a half-pull fires everything; on a ship with EMP / quantum-jammer presets it lets the trigger fire those. For strict "stage 1 = group 1 only, stage 2 = group 2 only", clear it with `<action name="v_weapon_preset_attack"><rebind input="js1_ "/></action>` in `spaceship_weapons` - but then 22/23 do nothing in gun mode. **M80 setup:** in the weapons MFD put the 2x S5 in group 1 and the 2x S4 in group 2 (or split by weapon type) so the two trigger stages mean something.

### Missiles - `spaceship_missiles`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button2` | MHG top-left face button | `v_weapon_toggle_launch_missile` → *Launch Missiles (Tap)* | Launches the selected missile (stock mode `press`). The game also has *Launch Missiles (Hold)* (`v_weapon_launch_missile`, stock mode `delayed_press`), which this profile does not bind. Whether holding this button does anything more than a tap is still open: the one try, on 2026-11-28 in a Golem with no missiles fitted, could not show it (`reference/ISSUES.md` item 28). **Salvage:** the tractor beam's throw (see *Tractor beam*). |
| `js1_button22` | MHG upper rocker ↑ | `v_weapon_cycle_missile_fwd` → *Cycle Next Missile Type* | Next missile type (in missile mode). Shares the button with *Weapon Preset Next*. |
| `js1_button23` | MHG upper rocker ↓ | `v_weapon_cycle_missile_back` → *Cycle Previous Missile Type* | Previous missile type. Shares the button with *Weapon Preset Prev*. |

> The rocker (22/23) does double duty: **weapon presets** in gun mode, **missile types** in missile mode - the active operator mode decides which.

### Countermeasures & shield faces - `spaceship_defensive`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button7` | MHG left hat ↑ | `v_weapon_countermeasure_decoy_launch` → *Decoy - Launch Burst (tap), Set and Launch Burst (hold)* | Flares - lure **seeker-guided** (IR/cross-section) missiles. Burst them as a missile closes. **Confirmed in a ship by the dashboard's recordings of 2026-12-08, 12-13 and 12-14** (3 presses `agreed`, the decoy count down by one after each, none `differed`; `reference/ISSUES.md` item 36). **In SCM only, most likely:** in NAV six presses of decoy and 19 of noise left both counts as they were on 2026-12-23 **[seen]** (item 36). |
| `js1_button9` | MHG left hat ↓ | `v_weapon_countermeasure_noise_launch` → *Noise - Deploy (Tap)* | Chaff - a sensor-interference cloud that breaks **radar/scan locks**. **Confirmed in a ship by the dashboard's recordings of 2026-12-13 and 12-14** (3 presses `agreed`, the noise count down by one after each, none `differed`; `reference/ISSUES.md` item 36). |
| `js2_button56` | MTQ "WPN" hat ↑ | `v_shield_raise_level_forward` → *Shield raise level front* | Raise the **front** shield face. **Works in the Corsair** (the user, 2026-11-28), see the note below. |
| `js2_button55` | MTQ "WPN" hat ↓ | `v_shield_raise_level_back` → *Shield raise level back* | Raise the **rear** face. |
| `js2_button54` | MTQ "WPN" hat ← | `v_shield_raise_level_left` → *Shield raise level left* | Raise the **left** face. |
| `js2_button53` | MTQ "WPN" hat → | `v_shield_raise_level_right` → *Shield raise level right* | Raise the **right** face. |
| `js2_button52` | MTQ "WPN" hat - **press** | `v_shield_reset_level` → *Shield reset levels* | Reset the faces to even. |

> **Shield faces on the "WPN" hat (since 2026-11-26).** `v_shield_raise_level_*` only does anything on ships with **Size 3 *Quadrant* shields** - in the fleet of 2026-12-07 only the Liberator **[ref]** (the Perseus, Ironclad Assault and Corsair have them too, and left the fleet that day, §11). On bubble-shield ships (M80, Golem, Pisces, Salvation) the hat is a no-op. The hat was freed when the power pips moved to the AB6 wings. History: shield faceting sat here once before and was removed because every fighter flown at the time had bubble shields, so it looked broken (`reference/ISSUES.md` item 14). All stock mode `press`, no attributes. **Confirmed in flight by the user (2026-11-28): the four raises and the reset all work in the Corsair.** They did not say which seat they flew it from; it is taken to be the pilot's. Still open: whether the pilot seat owns the faces on the crewed Liberator (the same question on the Perseus and Ironclad Assault waits for one of them to come back). Top / bottom faces (`v_shield_raise_level_up` / `_down`) are not bound - a quadrant shield has four faces.

### View & camera - `spaceship_view`

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js2_button62` | MTQ Left Module mini-stick - **press** | `v_view_cycle_fwd` → *Cycle camera view* | Cycle cockpit ↔ external/chase views. **⚠ Cleanup:** the `view_restore_defaults` that used to be shotgunned on this press was **removed** - the game *drops* it from `spaceship_view` (it did nothing), and the cockpit recenter-on-cycle is `v_view_cycle_fwd`'s own behavior. (It's only accepted in `view_director_mode` = the cinematic/Director camera, unused in this combat profile.) Moved off the MHG coolie press (`js1_button29`). **Fires on the press since 2026-12-18** (`activationMode="press"`, the user's choice, §2.3; stock `tap`, `reference/ISSUES.md` item 40). The camera-cycle press's press mode is confirmed in a ship by the user's word of 2026-12-27: they cycle the camera with it all the time. |
| `js2_x` | MTQ Left Module mini-stick - **X axis** | `v_view_yaw` → *Look left / right* | Analog camera yaw. Stick centers at 32767 = neutral (no off-center calibration needed). |
| `js2_y` | MTQ Left Module mini-stick - **Y axis** | `v_view_pitch` → *Look up / down* | Analog camera pitch. Add `invert` in `<options>` if it feels reversed. Both moved off the MHG top coolie hat (25/26/27/28, now strafe). |
| `js1_button21` | MHG lower hat center press | `v_ads_toggle` → *Precision Targeting - Toggle On / Off* | Cockpit zoom/"ADS" view (in-ship binoculars-style zoom) - the reliable in-cockpit zoom. |
| `js2_button63` | MTQ throttle dial - fwd/CW click | `v_view_dynamic_zoom_rel_in` → *Dynamic Zoom In (rel.)* | Zoom **in** - dynamic FOV zoom, works in the **cockpit**. (Dropped the dead 3rd-person `v_view_zoom_in` that used to fire alongside it.) No 3rd-person FoV zoom here - that needs a *held* modifier (kb F4) a dial click can't do; use the keyboard or a Pithouse macro. |
| `js2_button64` | MTQ throttle dial - back/CCW click | `v_view_dynamic_zoom_rel_out` → *Dynamic Zoom Out (rel.)* | Zoom **out** - same; dropped the dead 3rd-person `v_view_zoom_out`. For 3rd-person FoV zoom, use the keyboard (F4 + NumPad±) or a Pithouse macro. |

### Mining - `spaceship_mining`

These reuse MHG controls; active only in **Mining** operator mode.

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button1` | MHG trigger | `v_toggle_mining_laser_fire` → *Fire Mining Laser (Toggle)* | Fire/extract with the mining laser (reuses the gun trigger). |
| `js1_button22` | MHG rocker ↑ | `v_increase_mining_throttle` → *Increase Mining Laser Power* | Raise laser power toward the fracture window. |
| `js1_button23` | MHG rocker ↓ | `v_decrease_mining_throttle` → *Decrease Mining Laser Power* | Lower laser power. |
| `js2_slider2` *(FLAPS)* | MTQ FLAPS slider - **axis** ("Slider") | `v_mining_throttle` → *Increase / Decrease Mining Laser Power* | **Absolute** laser power on the maintained FLAPS lever - hold it in the green fracture window. Supersedes the ± rocker above. **Confirmed in Golem:** rest (up) = ~20% charge (the laser's minimum floor), FULL (down) = 100% - direction correct, **no invert needed**. |
| `js1_button24` | MHG upper rocker **center** | `v_toggle_mining_laser_type` → *Switch Mining Laser (Toggle)* | Switches the laser between **fracture** and **extraction** (the in-game hint reads *Laser Type (Fracture)* / *Laser Type (Extract)*). Puts every mining-laser control on the one rocker: ↑/↓ = power, push = mode. **Moved off `js1_button4` on 2026-11-21:** that button is also *Toggle Missile Operator Mode* in `seat_general`, which stays live in Mining mode, and the user could not get the laser mode to switch there (`reference/ISSUES.md` item 18). **Works here, by the user's report** (2026-11-28: used on all three ARC-L4 runs of 2026-11-27 in the Golem). |
| `js1_button12` | MHG right hat ↑ | `v_mining_use_consumable1` → *Activate Mining Module (Slot 1)* | Activate fitted mining module, slot 1 (e.g. Surge/OptiMax). Since 2026-11-26 (was AB6 left wing 1). **Works in the Golem** (user, 2026-11-28). |
| `js1_button13` | MHG right hat → | `v_mining_use_consumable2` → *Activate Mining Module (Slot 2)* | Module slot 2. **Works in the Golem** (user, 2026-11-28). |
| `js1_button14` | MHG right hat ↓ | `v_mining_use_consumable3` → *Activate Mining Module (Slot 3)* | Module slot 3. |
| `js2_button1` | MTQ keypad **A1** - **hold** (~0.25 s) | `v_jettison_volatile_cargo` → *Jettison Cargo* | Emergency dump of unstable cargo (e.g. Quantanium about to detonate). **Alone on A1** in every actionmap since 2026-11-26 (it used to share an AB6 wing with the salvage axis flip, so a wrong-mode press on the Hyūn could dump ore). Stock mode `press`; `activationMode="delayed_press"` is the user's choice, so a brush of the key can't dump the load. Never tried in-ship. |

> **Golem note:** reference data (the Star Citizen Wiki API extract for 4.10.3 and CIG's Golem Q&A) gives the Golem's bespoke laser **2 module slots**, so *Slot 3* (right hat ↓, `js1_button14`) has nothing to fire on it - harmless, and still correct for 3-slot heads on other mining ships. Slots 1 and 2 both fire on the Golem (user, 2026-11-28); that slot 3 does nothing there was not checked in-ship.
>
> **Mining bank on the MHG right hat (since 2026-11-26):** ↑ / → / ↓ = module slots 1 / 2 / 3, so the throttle hand can stay on the FLAPS lever holding laser power. **Slots 1 and 2 are confirmed in flight:** the user used them on all three ARC-L4 runs of 2026-11-27 in the Golem (their report, 2026-11-28). The same hat is sub-target / attacker cycling in combat and head focus in salvage. A stray right-hat flick in Mining mode spends a charge of an active module. Jettison is a hold on MTQ A1. The MHG rocker (22/23) doubles as mining-power ± here, and its center press (24) switches fracture ↔ extraction. *Toggle Laser Beam (High / low)* (`v_mining_use_permanent_modifier`) is unbound and unknown; right hat ← is free in Mining mode if it proves useful. **Removed earlier:** the old `v_toggle_mining_mode` placeholder (was on `js1_button18`) - it was in the wrong action map (`seat_general`, not `spaceship_mining`), shared the scan trigger, and duplicated the mode knob's `v_set_mining_mode`.

### Salvage - `spaceship_salvage`

These reuse MHG controls; active only in **Salvage** operator mode.

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button1` | MHG trigger | `v_salvage_toggle_fire_focused` → *Toggle Fire Focused* | Toggle the focused salvage beam(s) on/off. |
| `js1_button6` | MHG trigger stage 2 | `v_salvage_toggle_gimbal_mode` → *Salvage Mode Gimbal (Toggle)* | Toggle salvage beam gimbal mode. |
| `js1_button10` | MHG left hat ← | `v_salvage_toggle_fire_disintegrate` → *Toggle Fire Disintegrate* | Fire the disintegrate beam (break down material). |
| `js1_button8` | MHG left hat → | `v_salvage_toggle_fire_fracture` → *Toggle Fire Fracture* | Fire the fracture beam (crack structures into salvageable pieces). |
| `js1_button11` | MHG left hat center press | `v_salvage_cycle_modifiers_focused` → *Cycle Focused Salvage Modifiers* | Cycle the mode/modifier of focused beam(s) (e.g. scraper vs tractor). |
| `js2_slider1` *(SPEEDBRAKE)* | MTQ SPEEDBRAKE slider - **axis** ("Dial") | `v_salvage_beam_spacing_abs` → *Absolute Beam Spacing* | **Absolute** beam gap on the maintained SPEEDBRAKE lever - set to match the panel and leave it. **Confirmed in Salvation:** sweeping the lever opens/closes the gap across full travel (auto-mapped, no range to set). |
| `js1_button22` | MHG rocker ↑ | `v_salvage_increase_beam_spacing` → *Increase Beam Spacing* | Step the gap **wider** (fine-trim on top of the SPEEDBRAKE axis). |
| `js1_button23` | MHG rocker ↓ | `v_salvage_decrease_beam_spacing` → *Decrease Beam Spacing* | Step the gap **narrower**. |
| `js1_button24` | MHG upper rocker **center** | `v_salvage_cycle_modifiers_structural` → *Cycle Structural Salvage Modes* | Cycles the **structural salvage field** between its modes - the game's HUD names them *Fracture Field*, *Disintegration Field* and *Suction*. The same press is the mining laser's fracture ↔ extraction switch, so the rocker center is the "tool mode" button in both modes. **Moved off AB6 right wing 4 (`js1_button56`) on 2026-11-22** for the Gatac Hyun (`reference/ISSUES.md` item 19). Hull **scraping** is not one of these modes: it is the salvage heads, fired with the trigger. |
| `js1_button12` | MHG right hat ↑ | `v_salvage_focus_all_heads` → *Focus all salvage heads* | Focus **all** heads. Since 2026-11-26 (the bank was on the AB6 wings). |
| `js1_button15` | MHG right hat ← | `v_salvage_focus_left` → *Focus left salvage head* | Focus **left** head only. |
| `js1_button13` | MHG right hat → | `v_salvage_focus_right` → *Focus right salvage head* | Focus **right** head only. |
| `js1_button14` | MHG right hat ↓ | `v_salvage_toggle_beam_spacing_axis` → *Salvage Beam Axis (Toggle)* | Toggle beams parallel **horizontal ↔ vertical**. |
| `js1_button16` | MHG right hat - **press** | `v_salvage_reset_gimbal` → *Salvage Mode Gimbal Reset* | Reset the salvage gimbal to center. |
| `js2_button2` | MTQ keypad **A2** | `v_salvage_toggle_fire_left` → *Toggle Fire Left* | Toggle-fire the **left** beam (regardless of focus). On the press since 2026-12-18 (`activationMode="press"`, the user's choice, §2.3; `reference/ISSUES.md` item 40): each press toggles. Its stock mode, `smart_toggle`, fires on the press and again on a release after 0.25 s **[game]**, so a hold fired the beam only while held **[inferred from its flags]**. Alone on A2. |
| `js2_button3` | MTQ keypad **A3** | `v_salvage_toggle_fire_right` → *Toggle Fire Right* | Toggle-fire the **right** beam. On the press since 2026-12-18, as A2. Alone on A3. |
| `js1_button17` | MHG lower hat ↑ | `tractor_beam_vehicle_increase_distance` → *Tractor Beam Vehicle- Increase Distance* | **Trial (2026-11-26):** push an object held by the vehicle tractor beam further out - for the Golem OX, whose tractor turret hangs off a *salvage* controller in the game files. Scan mode keeps scan angle + on this input. Unverified in-ship (`reference/ISSUES.md` item 15). **Moves while the hat is held since 2026-12-29** (`activationMode="all"`, the user's word; stock `press`, one 0.1 m step a push **[game]**): loaded and accepted that afternoon, not tried yet. |
| `js1_button19` | MHG lower hat ↓ | `tractor_beam_vehicle_decrease_distance` → *Tractor Beam Vehicle - Decrease Distance* | **Trial:** pull the held object closer. Scan mode keeps scan angle −. While held, as the push. |

> **Salvage bank on the MHG right hat (since 2026-11-26):** ↑ focus all · ← / → focus left / right · ↓ flip the beam axis · press = gimbal reset, with fire left / right on MTQ A2 / A3. Head focus now sits on the same hand as the left hat's fracture / disintegrate fire and modifier cycle. The bank used to be on the AB6 wings, which are now the always-live power panel. The MHG rocker is the salvage tool cluster: ↑/↓ (22/23) step the beam spacing, complementing the SPEEDBRAKE absolute axis, and the center press (24) cycles the structural field's mode. None of the bank's functions has been confirmed in-ship in its new place (nor was it on the wings).

### Tractor beam (Golem OX trial) - `tractor_beam`

The game files this map as *On Foot - All*: it is the hand-held tractor beam's. These three are bound as a trial for the Golem OX's rear tractor turret, at the user's choice on 2026-12-05 (`reference/ISSUES.md` item 33).

| Input | Control | Action → In-game label | What it does |
| --- | --- | --- | --- |
| `js1_button5` | MHG lower-center face button | `tractor_beam_detach` → *(no menu name)* | **Trial:** the tractor beam's detach. Stock key B, mode `press`. In combat the button is *Lock Target Under Reticle*. |
| `js1_button2` | MHG top-left face button | `tractor_beam_throw` → *(no menu name)* | **Trial:** throw the held object. Stock right mouse button, mode `all`. In missile mode the button is *Launch Missiles (Tap)*. |
| `js2_button57` | MTQ "COM" hat - **press** | `tractor_beam_reset_rotation` → *(no menu name)* | **Trial:** reset the held object's rotation. Stock middle mouse button, mode `press`. In combat the press is *Pin Selected Target*. |

> In the OX's pilot seat a vehicle tractor beam runs only in Salvage operator mode, by the game files (a strong inference, `reference/ISSUES.md` item 33), so these three can act only there. The beam also answers only inside its turret's remote camera view, and entering that view puts the seat in Salvage mode by itself **[game]** (research T780, 2026-12-14): Salvage mode in the cockpit alone is not enough. Since 2026-12-14 knob detent 5 enters the view and detent 4 leaves it (*Mode switching & LAMP*, `reference/ISSUES.md` item 38); before that only the cockpit interaction *Enter Remote Turret* did, so none of the trials could have reached the beam from the rig alone. On 2026-12-14 the user went into the view by the knob and the beam worked there (their report), but none of these three buttons, nor the lower hat's distance pair, was pressed while the knob sat on 5 **[seen, the dashboard's recording]**: the trials are still untried. Each of the three buttons otherwise carries only an operator-gated action that is not live in Salvage mode, and no salvage action (§5). Trial, untried in a ship: whether these actions reach a vehicle tractor beam at all is not known, and the game's control hints for Salvage mode name none of them. All three are loaded (2026-12-05, 4:58 PM) and the game accepted them: the export it wrote at the 8:32 PM quit that day holds each on its button (§10.3) **[seen]**. None of the three has a menu name in 4.10, so the game's Keybindings menu does not list them. The beam's distance in a vehicle is the separate trial on the MHG lower hat (see *Salvage*); rotating the held object stays on R and the mouse. The turret's camera is on knob detent 5 since 2026-12-14, and on the cockpit interaction *Enter Remote Turret*. The same map's stock distance pair on js1 3 / 4 is cleared (next table).

### Hand-held tractor beam on the Xbox controller (trial) - `tractor_beam`, `player_choice`

Not the rig: these are the **Xbox controller's**, for the hand-held tractor beam on foot (the MaxLift, the multi-tool's tractor head), the one exception to §1's rule that the controller stays stock. The user's words on 2026-12-14: the beam on the controller has "no rotational method", and pushing and pulling on the two bumpers is "jerky" (`reference/ISSUES.md` item 39). Four layouts so far, each the user's pick:

- **Layout 1** (2026-12-14, loaded 4:13 PM): push on Y and pull on X, one step a press; turn with LB held and the right stick; roll one way on LB + RB; reset on LB + A. Tried on foot that evening: a press of X cancelled the beam instead of pulling, and the roll went one way only **[told]**. The tip (`tractor_beam_rotate_y`) came out the same day: the action has no gamepad slot in the game's file, and the game did not take it **[seen]**.
- **Layout 2** (loaded and accepted at 7:37 PM on 2026-12-14, from the Options menu, §2.5): push on a held Y and pull on a held RB, both mode `all` with a pacing trial the game did not keep (§2.3); turn and roll both ways with LB and the right stick; reset on LB + A; X stock again. Tried on foot on 2026-12-15: the Y push "works fine", smoothly, and the RB pull was jerky; they wanted the stock LB pull back, and picked rotation off the pad **[told]**.
- **Layout 3** (`bd07f02`, committed 9:20 AM on 2026-12-15): pull on a held LB, mode `all`; push still on a held Y; the five rotation lines became `gp1_ ` clears. Loaded at 9:25 AM (the log's `MOZA.xml loaded. Enjoy!` at 9:25:35 AM, no `pp_RebindKeys` line) **[seen]**; the user: "LB pulls smooth now" **[told]**. The game's saved profile, written at the 10:03 AM quit, held the pull and the push as written, no rotation action, and the reset with its joystick input alone **[seen]**: the gamepad clears emptied the slots the game held (§2.5).
- **Layout 4, the table below** (`9b20bf9`, about 10:05 AM on 2026-12-15, committed 10:08 AM): the user asked why RB could not push as smoothly as Y and LB. In stock a held RB on foot is also *Interaction Mode* (`pc_interaction_mode`, mode `hold`), while on foot LB's only hold is the beam's pull and Y has none **[game]**, so that share is the likely cause of the jerk on RB, both layout 2's RB pull and the stock RB push of the first complaint **[inferred]**. The lead advised against moving Interaction Mode, which changes the stock on-foot layout; the user first answered "thats fine keep it on y", then asked for Interaction Mode on Y after all, with "RB was smooth push and LB stays as smooth pull" **[told]**. Written and checked (`gamedata.py check` exit 0); **loaded and accepted on the evening of 2026-12-15** (the saved profile of the 6:24 PM quit; `validate_actionmaps.py` exit 0) **[seen]**, and **working on foot by the user's word**: they tried it that evening, "all good": RB pushes smoothly, LB pulls smoothly, and *Interaction Mode* on Y works **[told]**.

| Input | Control | Action → In-game label | What it does | What the input does on foot in stock **[game]** |
| --- | --- | --- | --- | --- |
| `gp1_shoulderr` (`all`) | **RB**, held | `tractor_beam_increase_distance` → *Tractor Beam - Increase Distance* | **Trial:** push the held object away while RB is held: a stream of 0.1 m steps (mode `all`, §2.3), the stock button, now carrying the push alone. From 7:37 PM on 2026-12-14 to layout 4 the push was on a held Y, smooth by the user's word, and on a held RB under layout 4 it is smooth too **[told]**. | this push, held, and *Interaction Mode* (hold), which moves to Y |
| `gp1_shoulderl` (`all`) | **LB**, held | `tractor_beam_decrease_distance` → *Tractor Beam - Decrease Distance* | **Trial:** pull it closer while LB is held, as the push: the stock button, smooth under layouts 3 and 4 by the user's word **[told]**. | this pull, held, and the pad's shift button, which it stays |
| `gp1_y` (no mode) | **Y**, held | `pc_interaction_mode` → *Interaction Mode* (`player_choice`) | **Trial:** Interaction Mode, moved off RB so that RB pushes alone. No mode is named, so the action keeps its stock trigger flags, hold and release **[inferred]**. It works on Y by the user's word (the evening of 2026-12-15) **[told]**. | nothing on foot or in a ground vehicle; **LB + Y** is the third-person toggle, so a Y pressed while LB is held to pull toggles third person |

**Five clears** (`gp1_ `), each emptying a gamepad slot layouts 1 and 2 filled: `tractor_beam_rotate` (LB held), `tractor_beam_rotate_x` (LB + right stick left / right), `tractor_beam_rotate_z_up` and `_z_down` (LB + right stick up / down) and the gamepad line of `tractor_beam_reset_rotation` (LB + A). None of the five has a stock gamepad input **[game]**, so an emptied slot equals stock: rotation is on the keyboard's R and the mouse again, as in stock, and on the pad the held object does not turn.

**X is stock:** it carries no tractor action. On foot it is reload on a tap, and on a half-second hold it puts the weapon or tool away (while incapacitated a long hold respawns) **[game]**; with a box on the beam a press of X cancelled the beam for the user under layout 1 **[told]**, most likely the hold putting the tool away **[verify]**.

> **How it is written:** the push and the pull sit in the same `<action>` elements as the two joystick clears of the Golem OX trial (*Cleared game defaults and old bindings* below), each the second `<rebind>`, after the joystick one (one slot per device type, §2.5); Interaction Mode's `gp1_y` sits after its own `js1_ ` clear in `player_choice` the same way. The reset's clear is the second line beside its joystick rebind (`js2_button57`); the four rotate clears are elements of their own. The push and the pull set `all` and nothing else (layout 2's pacing attributes came out with layout 4). The header names the gamepad (`<gamepad instance="1"/>` in `<devices>`, and `<options type="gamepad" instance="1" Product="Controller (Gamepad)"/>`, the name the game's own saved profile gives it **[seen, 2026-12-14]**). Detach and throw stay on B and the right mouse button, and RT lets go of the box as in stock. `gamedata.py check` lists the eight gamepad lines, the five clears among them, under *Gamepad rebinds in this profile: 8*, with no `shares on foot:` line (§10.3) **[seen, 2026-12-15]**.
>
> **What the loads showed** **[seen, the game's saved profile each time]:** at 4:13 PM on 2026-12-14 (layout 1) the game took a gamepad rebind on an action whose stock gamepad slot is blank, kept a joystick and a gamepad rebind side by side on one action, held the pair's `press`, and did not take the tip; at 7:37 PM (layout 2) it held the seven as written with `all` on the pair and dropped the pacing attributes; at the 10:03 AM quit on 2026-12-15 (layout 3, loaded at 9:25 AM) it held the pull on `gp1_shoulderl` and the push on `gp1_y`, both `all`, listed no rotation action, and held the reset with `js2_button57` alone: the first proof that a `gp1_ ` clear empties a gamepad slot; and at the 6:24 PM quit on 2026-12-15 (layout 4, loaded in that session) it held the push on `gp1_shoulderr` and the pull on `gp1_shoulderl`, both `all`, *Interaction Mode* with `js1_ ` and `gp1_y` and no mode, no rotation action, and the reset with `js2_button57` alone. `validate_actionmaps.py` counts such a slot as the clear (§10.3).
>
> **What waits:** nothing the user asked for. Layout 4 is loaded and accepted (`validate_actionmaps.py` exit 0 against the saved profile of the 6:24 PM quit on 2026-12-15, the reset under *Clears held as an empty slot*, the usual 11 `NOT-IN-EXPORT`) **[seen]**, and the user's word on foot that evening was "all good" **[told]**. Their word did not mention whether the third-person toggle on LB + Y gets in the way while pulling; that waits only if it ever does. The way back: taking a line out of `MOZA.xml` does not take it out of the game (loading is an overlay, §2.5); a `gp1_ ` clear in its place does, as layout 3 showed. Stock for Interaction Mode comes back with `gp1_shoulderr` on `pc_interaction_mode`, or by removing the gamepad lines from the game's saved profile with the game closed, which needs the user's OK.

### Hand mining tool on the Xbox controller - `player`

Not the rig: the **Xbox controller's**, for the hand mining tool on foot (the multi-tool's OreBit head), at the user's word of 2026-12-24 (`reference/ISSUES.md` item 44). **Loaded and accepted by the game on 2026-12-24, and working on foot:** the user mined with RT and gathered with LT that evening **[told, 2026-12-25]**. The tool has two beams, *Fire (Mine)* and *Fire (Gather)*, which the game's stock layout puts both on RT, and on the left and right mouse button **[game]**.

| Input | Control | Action → In-game label | What it does | Stock **[game]** |
| --- | --- | --- | --- | --- |
| `gp1_triggerr_btn` (stock, no line) | **RT** | `attack1` → *Firearm - Attack* | The mining beam | the same |
| `gp1_triggerl_btn` | **LT** | `attackSecondary` → *Tool - Secondary Fire* (`player`) | The gather beam. LT is also aim / scan, as the right mouse button is both. The action is **every hand tool's second function**, so these move from RT to LT too: repair on the salvage tool, aim at self on the medical tools, and **the hand-held tractor beam's hold-to-use beam** (the note below) | RT |

**The hand-held tractor beam since this change: LT is the beam that lets go when released, RT the one that stays on.** Both of its tools (the MaxLift, the multi-tool's tractor head) have two beams: `attack1` fires *Detach*, a toggle, and `attackSecondary` fires *Traversal*, which is not one **[game: `Game2.dcb`, 5.0.205.51942; that RT and LT fire these two follows from the mining tool, whose records are laid out the same]**. In stock both sit on RT and the beam ends with the trigger **[told]**; with LT split off, RT alone stays on **[told, 2026-12-29]**. Asked which they wanted, stock again or LT for both tools, the user kept LT (2026-12-29); LT on the tractor beam is not reported tried yet. The game's own hint on screen names the two the other way round (*Traverse* on `attack1`, *Detach* on `attackSecondary`) **[game]**.

The laser power, `weapon_change_mining_throttle` (`mining`), stays on **Left Alt + the mouse wheel**. A line for LB + the right stick was tried on 2026-12-24 and taken out the same evening: the game did not take it **[seen, its saved profile]** and it did nothing in play **[told]**. The game's file gives the action no gamepad slot, and the game has now refused both actions of that kind tried here (the other is `tractor_beam_rotate_y`, item 39), so don't try another.

### Cleared game defaults and old bindings - `spaceship_movement`, `spaceship_targeting`, `spaceship_docking`, `player_choice`, `vehicle_general`, `vehicle_driver`, `tractor_beam`

These twelve entries bind **nothing** on the rig. Each is `<rebind input="js1_ "/>`, which removes a stock joystick binding that would otherwise stay live on `js1` underneath this profile (the mechanism is in §2.5). The first ten were identified from the 4.10 `defaultProfile.xml` with `tools/gamedata.py check` on 2026-11-20; the game accepted all ten on the first 4.10.3 load (each is listed as `js1_ ` in its export, §10.3). The last two, the tractor beam's distance pair, were cleared on 2026-12-05 (`reference/ISSUES.md` item 33), loaded that afternoon and accepted by the game (its export lists both as `js1_ `, §10.3). Their in-flight effect has not been checked one by one. A clear only belongs on an action the profile does **not** bind: another, placed beside the *Autoland* binding on 2026-11-26, replaced that binding and was removed (§2.5). Three of the twelve also carry an **Xbox controller** rebind, in the same `<action>` after the clear, a trial (*Hand-held tractor beam on the Xbox controller* above): the two tractor-beam distance actions since 2026-12-14 (under the fourth layout, 2026-12-15, loaded and accepted that evening, the push on `gp1_shoulderr` and the pull on `gp1_shoulderl`), and *Interaction Mode* since 2026-12-15 (`gp1_y`, loaded and accepted that evening). That fills the gamepad slot, not the joystick one the clear empties, and after each load of 2026-12-14 and 2026-12-15 the game's saved profile held both on the distance pair, and since the evening's load on *Interaction Mode* too **[seen]**.

| Cleared action → In-game label | Actionmap | Stock `js1` input | What that input is on this rig | Why it is cleared |
| --- | --- | --- | --- | --- |
| `v_toggle_landing_system` → *Landing System (Toggle)* | `spaceship_movement` | `js1_button12` (tap) | MHG right hat ↑ = sub-target forward | Every sub-target tap also toggled the landing gear and left the gear lever (29/30) out of sync. |
| `pc_interaction_mode` → *Interaction Mode* | `player_choice` | `js1_button6` (hold) | MHG trigger stage 2 = fire group 2 / salvage gimbal | A full trigger pull also held interaction mode. Interaction is done on the Xbox controller / keyboard: on the controller on Y since 2026-12-15 (`gp1_y` after this clear, a trial, loaded and accepted that evening and working by the user's word; stock RB), so that RB carries the tractor beam's push alone (*Hand-held tractor beam on the Xbox controller* above). |
| `v_horn` → *Horn* | `vehicle_general` | `js1_button8` | MHG left hat → | Ground vehicles are driven on the Xbox controller. |
| `v_view_yaw` → *Look left / right* | `vehicle_general` | `js1_x` | stick X (roll) | Same - stops the stick swinging the camera in a ground vehicle. |
| `v_view_pitch` → *Look up / down* | `vehicle_general` | `js1_y` | stick Y (pitch) | Same. |
| `v_move` → *Drive Forward / Backward* | `vehicle_driver` | `js1_slider1` | an AB6 base lever axis (maintained) | Whatever that axis reports is a constant drive input. With the levers in Button Mapping mode (as on 2026-11-20, §1.1) the axis is idle, so this was a latent risk rather than a live one - it would bite the moment a lever is switched to an axis mode. |
| `v_yaw` → *Yaw Left / Right (Axis / HOTAS)* | `vehicle_driver` | `js1_x` | stick X | Stops the stick steering the rover. The ship's `v_yaw` in `spaceship_movement` is a separate entry and untouched. |
| `v_pitch` → *Pitch Up / Down (Axis / HOTAS)* | `vehicle_driver` | `js1_y` | stick Y | Same. The ship's `v_pitch` is untouched. |
| `v_brake` → *Brake* | `vehicle_driver` | `js1_button7` (hold) | MHG left hat ↑ | Same. |
| `v_boost` → *Boost* | `vehicle_driver` | `js1_button8` | MHG left hat → | Same. |
| `tractor_beam_increase_distance` → *Tractor Beam - Increase Distance* | `tractor_beam` | `js1_button3` | MHG pinky = *Look behind* (`seat_general`, live in every mode) | If the map is live in the seat, a look behind would also push out whatever the Golem OX's tractor beam holds. On foot the Xbox controller is used. Cleared 2026-12-05 (`reference/ISSUES.md` item 33). |
| `tractor_beam_decrease_distance` → *Tractor Beam - Decrease Distance* | `tractor_beam` | `js1_button4` | MHG upper thumb = *Toggle Missile Operator Mode* (`seat_general`) | Same, pulling the held object in. |

**Four more clears empty slots this profile filled before** (two since 2026-11-28, `reference/ISSUES.md` item 30, and two since 2026-12-08, item 35). None of the four actions has a stock joystick binding **[game]**, so nothing stock comes back: each clear only empties the one joystick slot, which the game still held from an earlier load (loading is an overlay, §2.5). They stay in the file so that any load leaves the slot empty.

| Cleared action → In-game label | Actionmap | What the game held | Why it is cleared |
| --- | --- | --- | --- |
| `v_ifcs_vector_decoupling_toggle` → *Enable / Disable decoupled mode* | `spaceship_movement` | `js2_button57` (COM hat press, tap) | Off the rig at the user's request: on the press it could be hit by mistake while pinning a target in combat. The keyboard's stock key (`C`) still toggles it. |
| `v_atc_loading_area_request` → *Request Cargo Loading* | `spaceship_movement` | `js2_button8` ("ALT" key, hold, `delayed_press`) | Off the rig at the user's request (2026-12-08): the "ALT" key does one thing, *Request Landing*, on the press. By the game files the cargo request serves only ships that take cargo on an external cargo deck with their spindles out (the Hull series); the Liberator's and the Golem OX's records do not **[game]**. The keyboard keeps the stock Right Alt + N. |
| `v_toggle_docking_request` → *Docking (Initiate)* | `spaceship_docking` | `js2_button10` ("AP" key, tap) | Off the rig at the user's request (2026-12-08): the "AP" key does one thing, *Autoland*, on the press. Docking with another ship is all it adds; station docking runs on *Request Landing* (above, *Quantum travel, navigation & docking*). The keyboard keeps the stock Right Alt + N. |
| `v_target_pin_selected_hold` → *Pin Selected Target (Hold)* | `spaceship_targeting` | `js2_button57` (COM hat press, hold) | Pin is back on its own action (`v_target_pin_selected`, on the press since 2026-12-18); the hold version would otherwise stay live on the same press. |

**Stock joystick defaults deliberately left in place** (still reported as `GHOST` by the check - that is expected):

| Stock default | `js1` input | Why it stays |
| --- | --- | --- |
| `turret_movement` / `turret_pitch`, `turret_yaw` | `js1_y`, `js1_x` | Wanted - the stick aims a turret when you sit in one. |
| `spaceship_weapons` / `v_weapon_preset_attack` | `js1_button1` | Lets the trigger fire the selected weapon preset - see the Weapons note. |
| `player_choice` / `pc_select`, `pc_focus` | `js1_button1`, `js1_button7` | Only act once interaction mode is already open, which the stick can no longer do. |
| `default`, `spectator`, `mining` (UI navigation, respawn/ready, spectator camera, on-foot mining tool) | `js1_button1-7`, `js1_x/y`, `js1_hat1_*` | Menu / spectator / on-foot contexts - not live while flying. |

---

## 5. Operator-mode reuse (mining & salvage)

The MHG trigger and hats are deliberately **shared** across flight, mining, and salvage. Which action fires depends on the seat's **operator mode** (set via the `v_set_*_mode` detents on the MTQ rotary mode-selector knob, or `v_toggle_missile_mode`):

| Physical control | Flight/SCM | Mining mode | Salvage mode |
| --- | --- | --- | --- |
| `js1_button1` (trigger) | Fire Guns Group 1 + the selected preset | Fire Mining Laser | Fire Focused Salvage Beam |
| `js1_button2` (top-left face) | Launch missiles (missile mode) | - | Tractor beam throw (trial) |
| `js1_button5` (lower-center face) | Lock target under reticle | - | Tractor beam detach (trial) |
| `js1_button6` (trigger 2) | Fire Guns Group 2 | - | Toggle Salvage Gimbal |
| `js1_button22/23` (rocker) | Weapon/missile cycle | Mining power ± | Beam spacing ± |
| `js1_button24` (rocker center) | Aim-type cycle | Fracture ↔ extraction | Structural field mode (fracture / disintegration / suction) |
| `js1_button8/10` (left hat ←/→) | Cycle hostiles | - | Fire Fracture / Disintegrate |
| `js1_button11` (left hat press) | Lock target | - | Cycle salvage modifiers |
| `js1_button12–15` (right hat directions) | Sub-target / attacker cycle | Modules 1–3 (↑ → ↓) | Focus all / right / left, beam axis |
| `js1_button16` (right hat press) | Gimbal lock toggle | - | Gimbal reset |
| `js1_button17/19` (lower hat ↑/↓) | Scan angle ± (Scan mode) | - | Vehicle tractor distance ± (trial) |
| `js2_button57` (MTQ COM hat press) | Pin selected target | - | Tractor beam reset rotation (trial) |
| `js2_button1–3` (MTQ A1–A3) | - | Jettison (A1, hold) | Fire left / right (A2 / A3) |

This is normal and intended - only one of these action maps is "live" at a time. **The reuse is safe only because these maps are operator-gated** (weapons/missiles/mining/salvage/targeting are never simultaneously live). The tractor-beam trial's map is the game's on-foot `tractor_beam`, not an operator mode's map; in the OX's seat its beam works only in Salvage mode, so its three buttons are ones whose other actions are dead there (§4 *Tractor beam*). Always-active maps (power, defensive, movement, view, **and `seat_general`**) are deliberately **not** reused this way - that's why the AB6-wing power panel, the WPN-hat shield faces and the left-hat countermeasures are single-purpose. `seat_general` (missile-mode toggle, look-behind, the mode knob) is live in *every* operator mode; the one past breach of this rule was the mining-laser switch sharing `js1_button4` with the missile-mode toggle (`reference/ISSUES.md` item 18). The knob's detents 4 and 5 also carry the Golem OX's tractor view since 2026-12-14 (out on 4, in on 5): each shares its detent on purpose with the mode it sets, like the door pairs, and the exit sits in `turret_movement`, the turret's own map (§4 *Mode switching & LAMP*). Since 2026-12-18 `seat_general` also holds MTQ toggle A's six door and port actions, which Star Citizen 5.0 files there **[game]**: they share their two throws with each other on purpose, as in `spaceship_general` before, and with nothing in any other map (§4 *Ship systems & utilities*, `reference/ISSUES.md` item 41).

---

## 6. Issues & recommendations found in `MOZA.xml`

The dated issue log, items 1 to 39 (every finding and change to the profile since June 2026, with
its reason, what was tried and dropped, and how each thing is known), is
[`reference/ISSUES.md`](reference/ISSUES.md); items 1 to 31 were this section until 2026-11-30.
"`reference/ISSUES.md` item N" in this file is item N there. **New items go there, numbered on**,
and an item that leaves something open or waiting on the user also gets a line here.

Open or waiting on the user (the item has the detail):

- **Item 11:** the ten cleared game defaults are accepted by the game, not checked in flight one by
  one.
- **Item 14:** shield faces work in the Corsair; whether the pilot seat owns them on the crewed
  Liberator, Perseus and Ironclad Assault is open. Also asked, not answered: which seat the Corsair
  test was flown from (the docs take it to be the pilot's). The Corsair, Perseus and Ironclad
  Assault left the fleet on 2026-12-07, and the Galaxy (S3 *Quadrant* too) came and went with the faces untried (2026-12-31 to
  2027-01-01): the Liberator is left to settle the pilot-seat question on, and the others wait for a ship that uses them.
- **Item 15:** the Golem OX tractor distance on the MHG lower hat in Salvage mode is a trial. Since
  2026-12-29 the box moves while the hat is held (`activationMode="all"`, the user's word): loaded and
  accepted that day, not tried. Open: whether it moves the box at all, and how fast.
- **Item 19:** the structural-field mode on the rocker center has not been tried on the Hyūn. The
  Hyūn left the fleet on 2026-12-07. The Salvation, which left with it, is back since 2026-12-13
  and has a disintegration field too (§11 **[game]**), so the trial can be run in it; that its field
  is the tool this mode cycles is not checked **[verify]**.
- **Item 22:** the salvage bank on the MHG right hat (Salvation, Hyūn), fire left / right on MTQ A2 /
  A3 and the jettison hold on A1 have not been tried in a ship. The Hyūn left the fleet on
  2026-12-07; the Salvation, which left with it, is back since 2026-12-13, so the salvage bank and
  A2 / A3 can be tried in it (its first flight, that day, used no Salvage-mode control, by the
  dashboard's recording); the jettison hold is for the Golem Teach's Special (§11).
- **Item 27:** that the game skips profile copies under dot-folders (which `gamedata.py check`'s
  `STRAY-PROFILE` relies on) is an inference from one look at the menu.
- **Item 28:** whether holding the missile-launch button does more than a tap, with missiles fitted.
- **Item 29:** the swapped AB6 wing buttons (js1 49 to 51, 53 to 55): loaded, not reported flown.
  Asked on 2026-11-28, not answered, with no recommendation recorded: should *Shields - Set to Max*
  (js1 56, a hold) move to the left wing with the other assignment buttons? The left wing is full
  (49 to 51 the increases, 52 the reset), so 56 would trade places with one of them, most likely the
  reset; a yes is a binding change like item 29, with the cards and the rig data.
- **Item 33:** the Golem OX's tractor beam on the rig, all a trial: detach, throw and reset rotation on js1 5, js1 2 and the
  COM hat press in Salvage mode, and the stock tractor distance pair on js1 3 / 4 cleared. Loaded and
  accepted by the game (2026-12-05), not tried in a ship; whether the on-foot `tractor_beam` map
  reaches a vehicle beam at all is untried. On 2026-12-14 the user reached the OX's tractor view by
  the knob and used the beam there (item 38), but pressed none of the three buttons in it.
- **Item 38:** the Golem OX's tractor view on the MTQ mode knob (2026-12-14): detent 5 also enters it
  (`v_enter_remote_turret_1`), detent 4 also leaves it (`turret_remote_exit`). Loaded and accepted
  by the game on 2026-12-14. Detent 5 is flown: it took the user into the view in the OX that
  afternoon, and the beam worked there (their report). Open: whether detent 4 leaves the view (one
  turn from 5 to 4 and back in the view, not reported on, and the recording cannot show it). The
  trials of items 15 and 33 can now be tried in the view; none of their buttons was pressed there
  that day.
- **Item 32:** MTQ toggle A's doors and ports worked in flight (the user, 2026-12-02). Its LIVE-day
  check for 5.0 is answered by item 41: the six actions move to `seat_general`.
- **Item 35:** the "FD", "ALT" and "AP" keys (`js2_button9` *Jump Drive - Request Jump*,
  `js2_button8` *Request Landing*, `js2_button10` *Autoland*) fire on the press
  (`activationMode="press"`, 2026-12-08), one action each: *Request Cargo Loading* (the ALT hold)
  and *Docking (Initiate)* (the AP tap) are off the rig, each with a clear. Loaded and accepted by the
  game (2026-12-08, 6:33 and 6:37 PM): `validate_actionmaps.py` lists
  the three bindings `OK`, the docking clear `NOT-IN-EXPORT`, and the cargo clear `OK` (the game
  kept the old hold's `delayed_press` on it, §2.5). This also ends item
  12's open question (docking was never tried on the AP tap). All three keys are confirmed working
  in a ship: ALT that evening by the dashboard's recording and the log, AP by the user's report of
  2026-12-09, and FD on the morning of 2026-12-09 by the recording and the log (a press of 237 ms
  in the Golem OX at the Pyro Gateway, followed by the jump). Open: a press clearly past 0.25 s
  firing on FD or ALT, what the press mode adds over the old tap. Every FD press seen working so far
  was under 0.25 s (237, 236 and 235 ms on 2026-12-09, 236 ms on 2026-12-10), and every ALT press
  at most 254 ms (twice exactly 250 ms and twice 254 ms on 2026-12-09, once 250 ms on 2026-12-10,
  the rest shorter): too near 0.25 s to show how the game judged them, short enough that the old
  tap may also have fired. The longer ALT presses seen so far (two at Orison at 1:05 PM and eight
  at the Stanton Gateway in Nyx at 3:11 PM on 2026-12-09, one of them held 2,268 ms) all fell in
  bursts in which no press got an answer, short ones included, so they show nothing either way
  **[inferred]**. The NAV key's record does not settle it: its presses measured at 250 to 269 ms
  worked 7 of 7 since the change, but 16 of 28 under the old tap too (item 34).
- **Item 36:** the dashboard's recordings of 2026-12-09 and 12-10 confirm Set Power Off, the gear
  lever, headlights on, LAMP both ways, the VTOL switch (off in the Argo MOLE; in a kept ship, the
  Golem Teach's Special, by the recording of 2026-12-12), boost and the mini-stick strafes; and, read
  on 2026-12-15, decoy and noise on the MHG left hat (recordings of 2026-12-08 to 12-14, the last in
  the M80 on Gilly's Flight School Combat Gauntlet). *Flight / Systems Ready* powers
  up and never down (settled on 2026-12-27 from all the recordings); the power-down is the rocker's left
  side. Open: one press of *Headlights Off* (2026-12-09, 12:52 PM,
  the Golem OX) left the lights on, unexplained (two more presses agreed on 2026-12-15, at 9:35 AM
  and 6:03 PM). One LAMP press
  `differed` that evening, in quantum travel; on 5.0 the game takes the toggle there (four presses on
  the morning of 2026-12-19) **[seen]**, and two more in a jump that afternoon did nothing (item 40), so why
  some fail is not known. The speed limiter and G-safe presses `agreed` both ways that afternoon. By the user's word, *Reset Assignments* on the AB6's left wing 4 reset the power triangle on
  2026-12-15 (5:42 PM) **[told]**.
- **Item 37:** the force feedback service (`ffb/`, 2026-12-13): built with 33 effects and benched hands
  off on the base. **Since 2026-12-19, about 11:35 AM, the ceiling is 30 % and every effect 20 %**, the user's
  word ("lets adjust the force feel to 30 / 20 instead of 40 / 30 percents") **[told]**, with our added
  spring's cap five ninths of the size (11.11 %) and the base's own Spring (75) and Adaptive Centering
  (40 / 20) unchanged: live on the service and flown twice that day (2:07 to 3:04 PM and 4:44 to 6:09 PM, 1,147
  plays, none missing **[seen]**), and kept: "30/ 20 is good lets leave it at that" (6:20 PM) **[told]**. That morning 20 / 10 was flown from 10:32 to 10:36 AM ("too weak now") and 40 / 30 from 10:36 to 11:28 AM
  **[told]**. Before that, flown at 30 % under 40 % from the evening of 2026-12-14 (7:36 to 8:09 PM, a
  combat mission, 914 plays, 6 missing and 1 false, read by T842 **[seen]**; the user: it feels "right
  now" **[told]**); no
  effect tuned one by one. `stiffness`
  plays since 2026-12-14 (stage G-B, `8f40f7a`): the spring's unit, 32767, was measured with the user's
  hand on the stick (`grip`, 2:13 PM) **[seen]**. The hands-off `offset` cross-check of
  that unit was closed on the user's word (Dec 14, about 3:50 PM) after three safe stops. The
  bench's `scale` step passed on the real base at Adaptive Centering 60 / 30 (Dec 15, 7:26 AM,
  `bench-20261215-072655.json`) **[seen]**, and still passes under R44 in four parts (review T844,
  ruling T846, built as T847, `a7354dd`); 60 / 30 is about as far as the step will pass on a
  released stick **[inferred, T846]**; `UNITS_CONFIRMED` unchanged, the service not held (`ffb/BENCH.md`).
  Flown at 60 / 30 on Dec 15 (8:34 to 10:03 AM, the Golem OX; T850): 592 plays, 4 missing, 0 false,
  none a fault of the service; a released stick not faster home than at 40 / 20, and on the bench it overshoots
  center more **[seen]**; the user's word on 60 / 30: back to 40 / 20 (about 10:35 AM on Dec 15, after flying it) **[told]**. Back at 40 / 20 since about 10:35 AM on Dec 15 (the user's choice); flown so that evening (5:35 to 6:24 PM, the Golem OX; T925): 307 plays, 0 missing, 0 false; the held pull and the returns with no effect of ours the same as at 60 / 30 and at 40 / 20 on Dec 14 **[seen]**; the user: "Feels right, keep 40/20" **[told]**. **Since 2026-12-22 the mining hum ends as the rock breaks** (it ran on until a mode change on
  2026-12-21), read from the small fall of the shields; on the recordings only, not flown.
- **Item 39:** the hand-held tractor beam on the Xbox controller (2026-12-14), the controller's one
  custom block (§4), a trial in four layouts, each the user's pick. Layout 1 (loaded 4:13 PM on
  2026-12-14, the tip refused and taken out) and layout 2 (a held Y pushes and a held RB pulls,
  rotation under LB; loaded and accepted at 7:37 PM, the pacing attributes not kept) were tried on
  foot. Layout 3 (2026-12-15, `bd07f02`): pull back on a held LB, push on a held Y, rotation off the
  pad through five `gp1_ ` clears; loaded at 9:25 AM, the user: "LB pulls smooth now" **[told]**,
  and the saved profile of the 10:03 AM quit shows the clears emptied the gamepad slots **[seen]**
  (§2.5). **Layout 4 (`9b20bf9`, about 10:05 AM):** push on a held RB and pull on a held LB (both
  `all`), *Interaction Mode* moved from RB to Y (`player_choice`), so that RB carries the push
  alone, the same five clears; 3 rebinds and 5 clears. Loaded and accepted on the evening of
  2026-12-15 (the saved profile of the 6:24 PM quit) **[seen]**, and working on foot by the user's
  word that evening: "all good", RB pushes and LB pulls smoothly, Interaction Mode on Y works
  **[told]**. Left open: only whether the third-person toggle on LB + Y gets in the way while
  pulling, which the user did not mention.
- **Item 40:** eleven one-shot buttons fire on the press (`activationMode="press"`, 2026-12-18, the
  user's choice, ahead of 5.0): the missile-mode toggle (js1 4), fire left / right salvage beam (js2
  2 / 3), the speed limiter and G-safe presses (js2 13 / 16), the COM hat's five inputs (js2 57 to
  61) and the camera-cycle press (js2 62); A1's jettison stays a hold. LAMP (js2 4) was the twelfth
  until item 42. Loaded and accepted by the game on 5.0 (2026-12-18). The missile toggle, the speed
  limiter and G-safe are confirmed in a ship both ways (the two recordings of 2026-12-19) **[seen]**,
  and the camera-cycle press and the COM hat's five inputs by the user's word (2026-12-27) **[told]**.
  Open: A2 / A3, the salvage beams, which no reading of the recorder shows: they need the user's word.
- **Item 43:** the gimbal toggle on the MHG right hat press (js1 16) fires on the press (2026-12-24):
  loaded, and confirmed both ways that evening. Open: whether MAN beats FXD against turrets (won
  twice on MAN and once on FXD so far).
- **Item 42:** the Stream Deck's LAMP key works both ways since LAMP on MTQ A4 is back on the game's own
  `tap` (2026-12-19, 7:30 and 7:35 PM) **[seen, told]**. Open, the user's to raise: the deck's keys for
  other actions on `press` here (*Request Landing*, the speed limiter, G-safe) most likely fail the same way
  **[inferred]**; none was tried.

---

## 7. Refreshing the keybind database

The master catalog is **patch-specific**. When a new Star Citizen version ships, regenerate it and
re-check the profile - both come from the same tool, read the installed game's own files, and need no
internet.

### Easy way (two commands)

`python tools/guide.py patch` runs both, and everything below, in order; the two commands are its first steps.

From the project root:

```sh
python tools/gamedata.py check        # every binding still a real action in the right actionmap? any new ghost defaults?
python tools/gamedata.py catalog    # rewrite reference/SC_KEYBINDS_DATABASE_v<major.minor>.md, remove the old snapshot
```

`python tools/gamedata.py actions` writes the dashboard's list of the game's actions
(`dashboard/data/rig/actions.json`; its schema is in `dashboard/RIG.md`) from the same two
entries, `MOZA.xml` and `dashboard/web/rig/rig.json`; `--check` only says whether it is current.
The dashboard's service runs it by itself at each start when its inputs changed
(`dashboard/CLAUDE.md`, "The actions list's start-up step"). All three commands open
`Data.p4k` with read, write and delete sharing (on Windows) and read its directory in 8 MiB pieces
(about 80 MB of memory, under a second).

`catalog` names the file after the build's branch version (`sc-alpha-5.0.0` → `v5.0`), so hotfixes
inside one patch line overwrite the same file. **After it runs, update the version referenced at the
top of this `CLAUDE.md`, in the folder-layout block, in §9, in `README.md` and in the two `reference/`
docs** if the name changed.

Requires Python 3 and a zstd decoder - built into Python 3.14+, otherwise `python -m pip install zstandard` (it's in `tools/requirements.txt`). Run from a clone outside the game folder (e.g. on a Mac), the tool can't find `Data.p4k` by itself; set `SCDASH_LIVE` to the game's LIVE folder (one rule for every tool in `tools/`, `gamedata.live_folder`, since 2026-12-25) or pass `--p4k <path>`.

**The dashboard's game tables follow the same patch**, with the game closed:
`python dashboard/reference/build_reference.py` first (its `--check` says whether a table is stale),
then `python tools/guide_catalog.py dashboard`, which writes the dashboard's crafting table
(`dashboard/reference/crafting.json`) from the new build and names each ore as the new `ores.json`
does, and `python tools/guide_catalog.py blueprints`, which writes its blueprint table
(`dashboard/reference/blueprints.json`, one row per player blueprint; about 20 s). Each has `--check`.
An edit to `tools/guide_catalog.py` moves both tables' `_meta.generator` (the tool's own hash), so
after one, run both commands and commit both tables. Then, online,
`python dashboard/reference/build_reference.py --fetch-pay` fetches SCMDB's pay estimates for the new
build into `dashboard/data/reference/pay.json`, which git ignores (nothing of SCMDB's goes into the
repo). It needs `build_reference.py`'s `contracts.json` and `briefs.json` rebuilt first, reads no
archive, and writes nothing while SCMDB
has no dataset for the new build: run it again later. Until then no pay estimate shows, since one
for another build is never used. Last of all, `python tools/pages.py build` makes the pages in `docs/`
from the new tables (commit `docs/`). `python tools/guide.py patch` runs all of the offline steps in this
order, and `patch --online` the fetches ([`tools/CLAUDE.md`](tools/CLAUDE.md), `tools/scguide/patch.py`).

### How it works (for future Claude)

1. **Where the data is.** `…\StarCitizen\LIVE\Data.p4k` is a ZIP64 archive (~160 GB, ~1.4 million
   entries) whose entries use CIG's compression method 100 = zstd. The tool reads only the central
   directory at the end of the file (in pieces of at most 8 MiB, stopping once both entries are
   found; no entry over 64 MiB is read), finds two entries by name, and decompresses just those:
   - `Data\Libs\Config\defaultProfile.xml` - every action, its actionmap, its default
     keyboard / mouse / joystick / gamepad bindings and activation mode. Stored as **CryXmlB** (CIG's
     binary XML), which the tool decodes.
   - `Data\Localization\english\global.ini` - `key=value` text; resolves the `@ui_…` label and
     description references.
2. **Version.** Read from `…\LIVE\build_manifest.id` (JSON: `Branch`, `Version`,
   `RequestedP4ChangeNum`, `BuildDateStamp`). The manifest does **not** contain the marketing patch
   number - build `4.10.201.48085` on branch `sc-alpha-4.10.0` was what the launcher called Alpha 4.10.3;
   builds `5.0.205.33738` and `5.0.205.51942` are on branch `sc-alpha-5.0.0`.
3. **Render.** One Markdown table per actionmap, in the game's own order.
4. **Other useful entries in the same archive** (not used by the tool, handy for research):
   `Data\Libs\Config\Mappings\layout_*.xml` are CIG's stock device layouts in the same format as
   `MOZA.xml` (`layout_all_blank.xml` shows the clear syntax), and
   `Data\Scripts\Entities\Vehicles\Implementations\Xml\<ship>.xml` lists each ship's hardpoints - how
   the **[game]** facts in §11 were read.

### Why not starbinder any more

Up to Alpha 4.8 the catalog was downloaded from <https://starbinder.space/>. On 2026-11-20 that
domain was serving a registrar "registration has expired" page, and the author's repository
(<https://github.com/ZOMGbies/starbinder>) had not been pushed to since 2026-05-13. The game files are
the better source anyway: starbinder gave a curated label list grouped by *keyword category*, never the
actionmap or the default bindings - which is exactly the information the stock-default overlaps in §2.5
were hiding in.

---

## 8. Regenerating the button-reference cards

The two cards - `MOZA_MHG_AB6_ref.png` (js1) and `MOZA_MTQ_ref.png` (js2) - are **printable cheat sheets** sized to fill a **US-Letter sheet in landscape** (11×8.5, ratio 1.294). Each is a **60 / 40 split**: the left ~60% holds the manufacturer diagram **split into its sub-views and stacked** (the two small views side by side on top, the one big view below); the right ~40% holds a **button# → function** lookup table in two columns. They're rebuilt by one committed script - [`tools/regen_cards.py`](tools/regen_cards.py) - with **no hand-placement of numbers** anywhere (the numbers ride along inside the manufacturer art; see §8.2).

| Card | Device | Top-left band (two views side by side) | Bottom-left band (one big view) |
| --- | --- | --- | --- |
| `MOZA_MHG_AB6_ref` | js1 - grip 1-29 + base 49-62 + stick axes | MHG grip front (head + hats) · MHG grip side | AB6 base (smaller - far fewer buttons) |
| `MOZA_MTQ_ref` | js2 - throttle 1-65 + axes | Right Module · Left Module | Throttle panel (the button-dense view) |

### 8.1 Rebuild them (one command)

From the project root:

```sh
python tools/regen_cards.py
```

It writes the four card files into `cards/` - `MOZA_MHG_AB6_ref.png/.svg` and `MOZA_MTQ_ref.png/.svg` - overwriting the previous versions. The `.svg` is the editable source (self-contained: each recolored sub-view is embedded as a base64 PNG, so the SVG needs no sidecar files). **Print at "Fit to page" / 100%, landscape** - the image is already the page aspect, so it fills the sheet. **Requirements:** Python 3.8+ with **Pillow**, and **Chrome, Edge or Chromium** (used headless to rasterize SVG → PNG at 2×, ≈330 DPI). The script finds the browser on Windows, macOS and Linux; set `CARD_BROWSER=<path>` to choose one.

### 8.2 How a card is built (split diagrams + table, composited in SVG)

1. **Diagram layer - comes straight from the manufacturer PNG, never edited by hand.** `diagrams/MOZA_AB6.png` / `MOZA_MHG.png` / `MOZA_MTQ.png` already show every button numbered with a leader line. The script does **not** move, add, or relabel a single number - they're the manufacturer's own numbers riding along inside the image. Three helpers process them:
   - **`get_sub_diagram`** crops a **sub-rectangle** out of a source PNG so each packed view - throttle panel, Right/Left Module, grip head, grip side, base - is shown big on its own. The crop boxes (`x0, y0, x1, y1` in source pixels) are in the script's `CARD_ART` list (the dashboard's rig reference has its own eight in `VIEWS`, §8.5); re-verify only if MOZA ships new device art.
   - It then recolors the crop to white-background line work. Recolor math = **grayscale → invert → levels stretch** (Pillow `point`): `out = -k·luma + k·(1−black)`, `k = 1/(white−black)`, tuned `black=0.45`, `white=0.85` (navy bg → white, faint line-art → crisp dark).
   - **`add_diagram_stack`** lays the sub-views into the left ~60% as a column of **bands**: each band gets a height share (`HFrac`, equal by default) and holds one or more images placed **side by side**, each owning a cell = `Frac` of the zone width, fit/centered (optional caption under it). Resize a view by changing its `Frac` - e.g. the AB6 base's `Frac` is kept below the grips' so it reads smaller.
2. **Table layer - the part you edit.** Five Python lists - `AB6`, `MHG_L`/`MHG_R`, `MTQ_L`/`MTQ_R` - hold one dict per row. `add_row` / `new_card` draw each as a dark number badge + function text with alternating row shading, and `render_png` rasterizes via headless Chrome. The combined card's right column is `MHG_R + AB6`.

> **Source of truth is `MOZA.xml`, not these lists.** The lists are a hand-maintained *view* of the bindings, so when you change a binding you must edit both (see §8.3). Since 2026-11-28 two things check them against the XML: the rig generator writes nothing (neither `dashboard/web/rig/` nor the cards) when a bound input has no row, a row's input is bound nowhere, a row's `Actions` are not the actions bound on its input, a variant has no action in its mode, or one press would fire two jobs in one mode; and `dashboard/tests/test_rig.py` fails on the same, and when `cards/*.svg` no longer say what the tables say (§8.5). Neither can tell whether the wording describes its action well, only that it is about that action.

### 8.3 Updating after you change a binding

1. Edit [`MOZA.xml`](MOZA.xml) as usual (and its inline comment / §4 of this doc).
2. Open `tools/regen_cards.py`, find the row whose `Label` is that **button number**, and edit its fields:

| Field | Meaning | Example |
| --- | --- | --- |
| `'Label'` | The number printed on the diagram (or an axis name / a range like `57-59`). **Must match the diagram.** | `'52'`, `'Slider'`, `'31-43'` |
| `'Primary'` | The main (combat / default) function - what the button does in flight. | `'Target: lock closest attacker'` |
| `'Hint'` | *(optional)* grayed parenthetical naming **where** the control is. Used heavily on the MTQ. | `'WPN hat up'`, `'keypad A1'` |
| `'Variants'` | *(optional)* the operator-mode alternates for that **same physical button**, built with `V('<tag>', '<text>', color)`. Keep `<text>` short (see note below). | `[V('Mine:', 'module 1', C_MINE), V('Salv:', 'focus all', C_SALV)]` |
| `'Unbound': True` | *(optional)* renders the row grayed (rest positions, reserved levers, absent axes). | rocker center `22`, levers `57-62` |
| `'Header'` | A row that is actually a section header inside a column (no badge). | `{'Header': 'AXES'}` |
| `'Screen'` | The primary function in whole words, for the dashboard (never printed). No status word in it, nor in any other wording of the row or a column header: the generator refuses trial, unverified and flown in `Screen`, `Where`, `ScreenVariants`, a job's `Screen`, `Primary`, `Hint`, a variant's text and `Header` (the card's wording since T221, 2026-12-03). | `'Cycle sub-targets forward'` |
| `'Where'` | Where the control is, in words, for the dashboard. Every row has one. | `'Right hat up'` |
| `'Group'` | The physical control the row belongs to, as §3 names it; a hat's five rows share one. | `'right hat'` |
| `'ScreenVariants'` | *(with Variants)* the screen wording of each variant, keyed by mode. | `{'mining': 'Activate mining module, slot 1'}` |
| `'Actions'` | The `MOZA.xml` actions the primary wording describes (`[]` when unbound). The run stops when the profile binds others on the row's input. | `['v_view_dynamic_zoom_rel_in']` |
| `'VariantActions'` | *(with Variants)* the same per card variant, keyed by mode. | `{'mining': ['v_mining_use_consumable1']}` |
| `'Inputs'` | *(axis rows only)* the profile inputs the row is. | `['js2_roty']` |
| `'Jobs'` | *(only where a tap and a hold do different things)* one entry per press, naming its `MOZA.xml` actions. | none since 2026-12-08 (until then the AP key: dock / autoland, and the ALT key) |

3. If the docs say something new about whether the binding works (flown, not yet tried, a trial), change its entry in `STATUS` in the same script, quoting the whole sentences of this file or of the issue log it rests on with the place each sits (`{'In': '§4 Mining', 'Text': '...'}`, or `'In': 'reference/ISSUES.md item 24'` for an item of the issue log); and `dashboard/reference/controls.hand.json` if the activity strips show that control (the test makes the two agree). A status change there also moves the dashboard's view baselines (Travel's and Cargo's `controls` blocks carry it): after `python dashboard/reference/build_reference.py`, run `python dashboard/tests/views_baseline.py --write` in a tree whose `dashboard/scdash/` is `main`'s, and commit `dashboard/tests/views_baseline.json` with them (`test_views_tracker.py` fails until then; T602). The same change moves the pinned `travel` or `cargo` digests (`PINNED`) in `dashboard/tests/test_views_fields.py` and `test_views_status.py`: check that with the mark taken off the old digests come back, then put the new ones in (seen 2026-12-27). A sentence a status or `MAPS` quotes must stay unique in this file and `reference/ISSUES.md` together.
4. Re-run the rebuild command (§8.1; the full one, so the cards follow), then `python -m unittest discover -s dashboard/tests -p "test_rig.py"`, and commit `dashboard/web/rig/` with the cards. When a row's `Label`, `Primary`, `Hint` or `Unbound`, or a variant's tag or text, changed (what the dashboard's `reference/controls.json` is made from), also run `python dashboard/reference/build_reference.py` and then its `--check` (about a minute; it reads `Data.p4k`), and commit `dashboard/reference/` with them: `dashboard/tests/test_reference.py` fails until then. It also runs when a strip row's actions in `MOZA.xml` changed, since `controls.json` names each strip row's actions from `dashboard/web/rig/rig.json` (plan T781 stage K2); `test_reference.py` fails until then too.
5. **A row added or taken out** (or a label changed, which changes the row's id): change the pinned `ROW_IDS` in `dashboard/tests/test_rig.py` to the new list, on purpose. The test fails until you do.
6. **After changing `RIG_ART` or `DISC_FINDER`** (or new art in `diagrams/`) the run refuses until the disc names are read again: `python tools/regen_cards.py --sheets <a folder outside the repo>`, read every tile, then paste the output of `python tools/regen_cards.py --fingerprints` over `FINGERPRINTS` (§8.5, *Number discs*).

The mode-tag colors are fixed: **`Mine:`** = amber `C_MINE`, **`Salv:`** = teal `C_SALV`, **`Msl:`/notes** = gray `C_NOTE`. These encode the [operator-mode reuse](#5-operator-mode-reuse-mining--salvage) - one physical control doing a different job per mode.

> **Labels here are abbreviated.** Because the 40% columns are narrow, primary/variant/header text is deliberately **terser than `MOZA.xml`** (headers are just `PANEL BUTTONS 1-30`; variants are `Salv: gap +`, not `Salvage Beam Spacing Increase`). Same bindings, shorter wording - keep new lines short or they overflow the column.

> **You rarely touch anything else.** Button numbers and leader lines are baked into the diagram art, so adding/removing a binding is a one-row text edit. You only touch `get_sub_diagram`'s crop boxes / levels or swap the `MOZA_<device>.png` source if **MOZA ships a new device diagram** with a different layout.

### 8.4 Layout knobs & gotchas (for whoever maintains the script)

- **Per-card layout** lives in each `new_card({...})` call: `F` (global font scale - the narrow 40% table forces **1.18 / 1.15**), `CanvasW`/`CanvasH` (held at the 1.294 page ratio, rendered 2×), `Stack` (`X`, `W`, `Gap`, and `Rows` - the diagram bands, each `{'Imgs': [{'D', 'Frac', 'VA', 'Caption'}]}`), and `Cols` (the two table columns, each `{'X', 'W', 'Rows'}`). Want bigger diagrams? widen `Stack['W']` and shrink the columns / `F`.
- **Rendering.** `render_png` starts the browser through [`tools/headless.py`](tools/headless.py) (`headless.run`, T350): the helper seeds the run's profile folder so the browser tries no Windows sign-in (on 2026-12-05 the tests' fresh-profile browsers locked the user's account), builds the shared part of the command line (headless, the profile, the GPU off) and guards the launch; `render_png` hands it only its own switches. It runs the browser with an argument list (no shell quoting), passes the SVG as a `file://` URI (`Path.as_uri()` percent-encodes the spaces in `…\Program Files\…`), renders from a copy of the SVG in a temp folder and screenshots there; the SVG and PNG reach `cards/` only after every card and the rig files are made, each through a temporary file (every generated file is written that way, so a reader never sees half of one). A run a check refuses writes nothing; a write that still fails can leave a mixed set, which `test_rig.py` catches and a rerun repairs (§8.5). An isolated temp profile folder keeps the headless run from colliding with a Chrome that's already open. Chrome writes "NNN bytes written…" to stderr even on success, so stderr is discarded and success is judged by the PNG existing.
- **Fonts.** The SVG asks for *Segoe UI*, then *Arial*. On a Mac it renders in Arial, which runs slightly wider - look at the PNG for clipped table text after regenerating there.
- **Rounding.** `rnd` / `r1` round half-to-even, the rule the original PowerShell (.NET `Math.Round`) used, so the port reproduces its geometry exactly. Verified 2026-11-23: the SVG markup matched the PowerShell output byte for byte apart from the embedded images, and the PNGs differed by at most 2/255 per pixel.
- SVGs are written UTF-8 **without BOM**.

### 8.5 The dashboard's rig reference (written by the same run)

Since 2026-11-27 `python tools/regen_cards.py` also writes `dashboard/web/rig/`: the data and
diagram images for the dashboard's "Rig reference" section (the user asked for the cards inside
the dashboard). Rebuilt on 2026-11-28 (schema 2)
so the page can be built from fields alone. Every field is described in
[`dashboard/RIG.md`](dashboard/RIG.md).

- **Made from:** the card tables and the literals after them in the script; the art in `diagrams/`;
  `MOZA.xml` (which actions sit on each input, in which actionmap); the action catalog in
  `reference/` (labels, stock activation modes, the stock joystick bindings left in place); and the
  script's own rig code, as Python parses it (a comment, a blank line or a docstring does not count).
  A hash of each is in `rig.json`'s `_meta`; its `generated` date moves only when one of them does.
- **Made in memory, then written.** The run makes every rig file and both cards and checks them all
  first: a run a check refuses writes nothing. Then each file goes through a temporary file in its
  folder, retried for about two seconds while a reader holds the old one; a file that already holds
  the same thing is left alone (a PNG judged by its pixels, palette and chunk list, so a Pillow on
  another zlib build does not rewrite unchanged images), and `rig.json` goes last. A write that still
  fails (a file held for longer) can leave a mixed set: the test catches it, and a rerun repairs it.
  Temporary files a killed run left behind are swept at the next start.
- **`rig.json`:** 96 rows in card order, each with a stable id (`js1-12`), its buttons as numbers,
  its inputs, the one view it is on, the screen wording (`Screen`, `Where`, `Group`, variants), the
  card wording, its status, what it does in each operator mode, the `MOZA.xml` actions behind it,
  and its marks on the drawing (each number disc, found by code, round or box; each axis word).
- **The wording is tied to the actions.** Each card row names the actions its wording describes
  (`Actions`, and `VariantActions` per card variant). The run stops when `MOZA.xml` binds other
  actions on that input in that mode, so two actions swapped in the profile cannot pass under
  unchanged wording.
- **Operator modes** (combat = guns, missile, scan, mining, salvage, with their knob detents) come
  from `MAPS`: for each actionmap of `MOZA.xml`, the modes where it is live, dead, or not known, with
  the whole sentences of this file (or of `reference/ISSUES.md`, or of `MOZA.xml`'s comments) it
  rests on, and a `Note` for every
  unknown cell. Unknown today: `spaceship_hud`, `spaceship_docking`, `spaceship_radar`, `turret_movement` (taken
  to be live only inside a turret, a state the data does not have) and
  `spaceship_quantum` everywhere (engaging the quantum drive needs NAV master mode, and the data has
  no master modes), the targeting maps in missile and scan mode (the docs conflict). Settle one and
  change `MAPS`. The page's filters are in `LIVE_MODES`: Flight is combat, missile and scan.
- **Statuses** come from `STATUS` alone. Each entry quotes the whole sentences of this file or of the
  issue log it rests on and names where each sits (a section or a heading here, or
  `reference/ISSUES.md item N`), with the date or build of a confirmation where the docs give one
  (`When`). Toggle A's two rows (js2 25, 26) had no `When` from 2026-12-02 to 12-18 (`dashboard/DECISIONS.md` RG-3, a matter of the page's room then); since 2026-12-19 they carry the date of their flight in `seat_general`, which the page does not draw (VW-10).
  The test checks that every quote occurs exactly once in this file and
  `reference/ISSUES.md` together, in the place named, as whole sentences: it starts where a sentence starts (not after a colon
  or a mid-line dash) and ends where one ends. Whether a quote uses a word of its status
  (`STATUS_WORDS`, and `MODE_WORDS` for `MAPS`) is advisory: the generator prints a warning, and
  nothing fails. **Nothing can check that a sentence means what the status claims:** when you change
  a status or rewrite a sentence it quotes, read the two together. A row with no status is one the docs record neither a flight report
  nor a doubt about. `controls.hand.json`'s statuses for the activity strips must agree, and the test
  says so.
- **Eight PNGs**, named after their views: `grip_front`, `grip_side`, `base`, `keypad`, `dials`,
  `levers` (the throttle panel cut in three), `right_module`, `left_module`. One light color in 16
  opacity steps (`RIG_ART`), at native size, with MOZA's software annotations painted out
  (`READINGS`: the sample readings "65535", "0" and "32767", the lit level bars dimmed, and since
  2026-12-01 the captions "Right Module" and "Left Module", which the page prints itself; the axis
  words X and Y and the device's own engravings stay). The printed cards keep them all.
- **Number discs:** `DISCS` names each disc by a rough position read off the art; the generator
  finds the discs itself and refuses a view where a claimed number has no disc, two share one, or a
  disc is unclaimed. `FINGERPRINTS` pins the names as they were read by eye (all 103, on contact
  sheets, 2026-11-28): a hash of the art under each number's disc. When a name lands on another disc,
  or the art or the disc finder changes, the run and the test fail until the names are read again:
  `python tools/regen_cards.py --sheets <a folder outside the repo>` writes a contact sheet per view;
  read every tile, fix `DISCS` where a name is wrong, then paste the output of
  `python tools/regen_cards.py --fingerprints` into `FINGERPRINTS`.
- **`--dashboard-only`** writes just these files and needs no browser. The output is byte-identical
  from any working directory.
- **`dashboard/tests/test_rig.py` fails until you regenerate** after a card row, a status, a mode,
  the art, the rig code, `MOZA.xml` or the catalog changes. It also reads `cards/*.svg` and fails when
  a card row was changed and only `--dashboard-only` was run. It checks the images themselves (each
  PNG decoded with the standard library and hashed), the disc names (fingerprints, and the order of
  the discs within each hat, rocker and encoder), and pins the list of row ids. With Pillow it builds
  everything in memory and compares the committed files: `rig.json` byte for byte, each PNG by its
  pixels, palette and chunk list (another zlib build compresses the same image to other bytes).
  Without Pillow that comparison is skipped, and the run prints what it did not check. Run it with
  `python -m unittest discover -s dashboard/tests -p "test_rig.py"`.
- The dashboard page's rig reference section shows them (`dashboard/CLAUDE.md`, "The page (stage
  3)").

---

## 9. Reference links

- **Local master catalog:** [`reference/SC_KEYBINDS_DATABASE_v5.0.md`](reference/SC_KEYBINDS_DATABASE_v5.0.md)
- **Star Citizen wiki - Controls:** <https://starcitizen.tools/Guide:Controls>
- **Master Modes / IFCS:** <https://starcitizen.tools/Flight_system>
- **ESP (Enhanced Stick Precision):** <https://starcitizen.tools/ESP>
- **Star Citizen Wiki API** - per-ship game-data extract, the source of the **[ref]** facts in §11: `https://api.star-citizen.wiki/api/v2/vehicles/<slug>` (e.g. `anvl-liberator`, `orig-m80`, `drak-golem`)
- **starbinder** - dead (domain expired, see §7); listed for history only: <https://starbinder.space/>

---

## 10. Authoritative actionmaps - local sources & validation

Every `<action>` in `MOZA.xml` must sit inside the **actionmap CIG defined for it**. Put it in the
wrong map and the game **silently drops the binding** - no error, it just does nothing. (This bit a
camera experiment: `view_fov_*` / `view_enable_camview_mode` placed in `spaceship_view` did nothing -
they belong to `view_director_mode`, not `spaceship_view`.)

### 10.1 Where the authoritative mapping lives (all local)

| Source | What it gives | Notes |
| --- | --- | --- |
| **`Data.p4k` → `Data\Libs\Config\defaultProfile.xml`** | The **complete** action→actionmap list for the installed build, with every default binding and activation mode. | **Ground truth.** [`tools/gamedata.py`](tools/gamedata.py) reads it directly in about a second (§7); the catalog in `reference/` is its rendered form - each section heading there *is* the actionmap. Available before you ever launch the game. |
| **Game export** `…\StarCitizen\LIVE\user\client\0\Profiles\default\actionmaps.xml` | The game's **normalized copy of the currently-loaded profile** - every *accepted*, non-default binding filed under its true actionmap, plus the device each joystick instance resolved to. | **Proof of acceptance.** Only as fresh as the last in-game profile load - check its timestamp. Its `<options … Product=…>` lines also record which physical device was `js1`/`js2` in that session (§1). |

> **The same action name can exist in more than one actionmap.** `v_pitch`, `v_yaw`, `v_view_yaw`,
> `v_view_pitch`, `v_flightready` and `v_starmap` each have a ship copy and a
> ground-vehicle copy. They are separate bindings - a rebind or clear under one map does not touch the other.
> The door and port actions had the two copies in 4.10 and have one in 5.0, in `seat_general` **[game]**,
> where toggle A's six are since 5.0's LIVE day (`reference/ISSUES.md` item 41).

### 10.2 Why the game export doubles as a validator

When you load a profile (Options → Keybindings → Load, or `pp_rebindkeys MOZA.xml`), the game rewrites
that export. Two behaviors make it a free correctness check:

1. It files each **accepted** action under the actionmap it really belongs to.
2. It **drops** any action whose actionmap is wrong, or whose binding it otherwise rejects.

So an action **missing** from the export after a load is either:

- a **default** (the game omits bindings equal to SC defaults - e.g. `v_pitch`=`js1_y`, trigger→mining-laser fire) - **benign**, or
- **dropped** (wrong map / rejected binding) - **a bug to fix**.

An action present under a **different** actionmap than `MOZA.xml` uses is an outright **mismatch**.

What the export **cannot** show is a stock default the profile never touched - it lists only what
*differs* from stock. That blind spot is why §2.5's overlaps went unseen; `gamedata.py check` covers it.

The export also shows two things about the **inputs** (both learned on 2026-11-26, `reference/ISSUES.md` item 23):

- An action in the export with a **different input** than `MOZA.xml` means the game replaced or lost
  the binding - for example the second of two rebinds on one action winning.
- An action in the export that `MOZA.xml` **does not declare** is a leftover from an earlier load. The
  game keeps it, and it still fires.

Since 2026-12-14 the validator reads two slots of each action, the joystick one and the **gamepad**
one (`gp<N>_`), and compares them apart: the hand-held tractor beam's controller block (§4, a trial,
`reference/ISSUES.md` item 39) is the profile's one set of gamepad rebinds, and its first load,
on 2026-12-14, showed the game writing a gamepad rebind back in the profile's own form (`gp1_y`,
`gp1_shoulderl+a`) **[seen]**. A gamepad binding in the export that `MOZA.xml` does not declare is a `LEFTOVER` like a
joystick one: the rest of the controller is meant to stay stock. Mouse rebinds stay out
of the comparison, and keyboard ones too but for an action `MOZA.xml` has a keyboard line for (none today; item 42).

### 10.3 Run the checks

Two steps, in this order:

```sh
# 1) BEFORE launching (no game launch needed) - from the project root:
python tools/gamedata.py check
python tools/gamedata.py actions --check   # the dashboard's actions list current? (exit 10 when it would change;
                                           # the dashboard's service rebuilds it at its next start)

# 2) AFTER loading MOZA.xml in-game (Keybindings > Load, or console: pp_rebindkeys MOZA.xml)
#    AND quitting the game (it writes the export on exit):
python tools/validate_actionmaps.py
```

- **`gamedata.py check`** reports `UNKNOWN` (no such action in this build), `WRONG-MAP` (the game will
  drop it), `MULTI-BIND` (more than one rebind of one device type on an action, one line per device:
  `... - 2 joystick rebinds (...)`; the game keeps only the last; a joystick and a gamepad rebind on
  one action are not one, §2.5), `PAD-INPUT` (a gamepad input with a part that no stock gamepad
  binding of the build uses, most likely a typing mistake the game would drop silently; printed
  with the `UNKNOWN` lines), `BAD-PREFIX` (a `<rebind>` whose input has no known device prefix,
  `js<N>_`, `gp<N>_`, `kb<N>_` or `mo<N>_` in lower case: `GP1_y`, `gp_y`, `jsl_x`, an empty input or
  none; one line each with the actionmap, the action and the input as written, printed with the
  `UNKNOWN` lines; since 2026-12-14, because such a mistake fills no slot and passed silently),
  `STRAY-PROFILE` (a second control-profile `.xml` somewhere under the mappings folder, which the
  game lists in its profile menu; printed only when one is found, `reference/ISSUES.md` item 27) and
  `GHOST` (an un-overridden stock joystick binding, §2.5). Non-zero exit on any
  UNKNOWN / WRONG-MAP / MULTI-BIND / PAD-INPUT / BAD-PREFIX / STRAY-PROFILE. The expected `GHOST` list is the "deliberately left in place"
  table in §4 - anything new there after a patch deserves a look. After the two `GHOST` lists, a
  profile with gamepad rebinds gets one more section, *Gamepad rebinds in this profile: N*: one line
  per rebind in the file's order, with the input, the actionmap and action, the mode in force and the
  stock gamepad input it replaces, and under it a `shares on foot:` line when an action of an on-foot
  map has the same input in force on the gamepad (information only: it never changes the exit
  code). A profile with none, no action with two rebinds and every input of a known prefix (today's
  `MOZA.xml` without its gamepad lines) prints what it printed before 2026-12-14, byte for byte;
  on another, a `MULTI-BIND` line names its device, a joystick rebind beside a keyboard one on one
  action is no longer one, and a rebind with no known prefix is a `BAD-PREFIX`.
  Since 2026-11-28 `check` and `gamedata.py actions` decide bound, cleared and live default with
  one function. Five edges moved with it, none present in today's profile (its output did not
  change): an `<action>` with no `<rebind>` no longer counts as overriding the game's joystick
  default (it is a `GHOST` when it has one); a rebind only to a keyboard, mouse or gamepad input
  leaves the joystick default live too; the inputs a `MULTI-BIND` loses no longer count as used, so
  a ghost on one moves from the first list to the second; an empty input (`<rebind input=""/>`, or a
  `<rebind>` without one) is not a joystick input, so the default stays live; and so is an input
  whose prefix is not in lower case (`JS2_...`). The actions list reports the multi-bind as a
  `multi-bind` problem and the empty or upper-case input as `other-device` (a rebind to a keyboard
  or mouse input is `other-device` too; a gamepad rebind was one until 2026-12-14, and since then
  fills the action's gamepad slot and is no problem).
- **`validate_actionmaps.py`** reports, per action against the export:
  - `OK` - same actionmap and same input;
  - `MISMATCH` - filed under a different actionmap;
  - `INPUT-DIFF` - same actionmap, different input (lost or replaced, or the profile was edited
    since the last load);
  - `LEFTOVER` - a joystick or gamepad binding in the export that `MOZA.xml` does not declare;
  - `NOT-IN-EXPORT` - not listed (equal to stock, or dropped).

  Since 2026-12-14 each action's joystick and gamepad slots are compared apart, and the action is
  `INPUT-DIFF` when either differs, a slot only one side holds included; the line shows the
  joystick side first: `tractor_beam / tractor_beam_increase_distance: MOZA=[clear (js1_), gp1_y
  press]  GAME=[clear (js1_)]`. Counts stay one per action. A `NOT-IN-EXPORT` line names the
  devices `MOZA.xml` declares for the action (`MOZA=[tractor_beam] gamepad`) once the profile has a
  gamepad rebind. A block *Rebinds in the export with a prefix this tool does not read* appears only
  when the export holds a rebind whose prefix is not `js`, `gp`, `kb` or `mo`, and never changes the
  exit code: it would show the game writing a gamepad rebind back in another form.

  Non-zero exit on `MISMATCH`, `INPUT-DIFF` or `LEFTOVER`. A **cleared** default (`js1_ `) differs
  from stock, so it should be listed in the export after a load - one that shows up as
  `NOT-IN-EXPORT` means the game did not take the clear. The two clears of old bindings (`reference/ISSUES.md` item
  30) are different: their actions have no stock joystick binding, so an emptied slot equals stock
  and go unlisted (`NOT-IN-EXPORT` is then fine; both did after the 2026-11-28 load), while a clear
  the game did not take shows as `INPUT-DIFF`, with the old input still held. Since 2026-12-08 a
  clear the game holds counts as the clear whatever `activationMode` or `multiTap` it keeps on it:
  that day's load kept the old `delayed_press` on the cleared *Request Cargo Loading* (§2.5). Such
  a clear is counted `OK` and listed apart, under *Clears held with a leftover mode*. The load of
  2026-12-14 emptied that slot, and the action has been `NOT-IN-EXPORT` since (§2.5). Since
  2026-12-15 (T851) a slot `MOZA.xml` only clears and the export holds **empty**, the action listed
  for another slot (its other device, or a keyboard or mouse rebind), counts as the clear too, for
  the joystick slot as for the gamepad's: the gamepad clear of `tractor_beam_reset_rotation` left
  the action listed with `js2_button57` alone (§2.5). Such a clear is counted `OK` and listed apart,
  under *Clears held as an empty slot*, one line per action naming the slot, with both sides. An
  emptied slot equals stock only where the action has no stock input on that device; this tool does
  not read the game's defaults, and `gamedata.py check` does (a stock input there would mean the
  clear was not taken, which the heading says). A binding (not a clear) the export holds as an empty
  slot stays `INPUT-DIFF`, and an emptied slot does not hide a difference on the action's other
  slot. Since 2026-12-19 the keyboard slot of an
  action `MOZA.xml` has a keyboard line for is compared the same way (none today; item 42); a key the
  user changed in the game is still no business of this tool. Tests: `python
  tools/test_validate_actionmaps.py` (32 tests, the rule's 7 in `ClearHeldAsAnEmptySlot`, the
  keyboard's 4 in `KeyboardSlot`).

Workflow when adding/moving a binding: look the action up in the catalog (its section heading is the
actionmap) → edit `MOZA.xml` → `gamedata.py check` → load it in-game → quit → `validate_actionmaps.py`.
When a binding is **removed** from `MOZA.xml`, expect a `LEFTOVER` for it and clear it in the game. The
export check is what caught `v_target_pin_selected` and `view_restore_defaults`; the game-data check is
what caught the stock *Landing System (Toggle)* and *Interaction Mode* overlaps.

> **State on 2026-11-20:** both steps pass. Step 1: 131 entries OK, 0 unknown, 0 wrong-map. Step 2,
> after `MOZA.xml` was loaded in a 4.10.3 session: 128 OK, 0 mismatch, and the only 3 `NOT-IN-EXPORT`
> are the known stock-equal bindings (`v_pitch`, mining-laser fire, salvage focused fire). The export
> lists all 10 clears as `js1_ `, `v_strafe_back` on `js2_rotz`, and *Request Cargo Loading* with its
> `delayed_press` mode. That session enumerated AB6 = joystick 1, MTQ = 2, Razer keyboard = 3.
>
> **State on 2026-11-26:** both steps pass. Step 1: 131 OK, 0 unknown, 0 wrong-map, 0 multi-bind.
> Step 2, after the corrected profile was reloaded at 1:09 PM: 128 OK, 0 mismatch, 0 input-diff,
> 0 leftover, and the same 3 stock-equal `NOT-IN-EXPORT` (`reference/ISSUES.md` item 23). Flown that afternoon (`reference/ISSUES.md` items 23 and 24).
>
> **State on 2026-11-26, evening:** `MOZA.xml` changed after that load: reverse moved to the stick
> press alone and the failed trial came out (`reference/ISSUES.md` item 24). Step 1 passes (130 OK). Step 2 reports an
> input difference on `v_strafe_back` until the profile is
> loaded again. The trial's leftover was deleted from the saved profile with the game closed.
>
> **State on 2026-11-26, night:** both steps pass again. The profile was loaded at 6:29 PM. Step 2
> after the 8:29 PM quit: 127 OK, 0 mismatch, 0 input-diff, 0 leftover, and the same 3 stock-equal
> `NOT-IN-EXPORT`. The export lists `v_strafe_back` = `js1_button29`. That session enumerated
> AB6 = joystick 1, MTQ = 2, Razer keyboard = 3. Flown (Corsair, Golem); the user confirmed the
> stick press reverses (`reference/ISSUES.md` item 24).
>
> **State on 2026-11-28:** `MOZA.xml` changed after the last load: the AB6 wings' top three buttons
> swapped places (`reference/ISSUES.md` item 29). Step 1 passes (130 OK). Step 2, run against the saved profile before
> any load: 121 OK, 0 mismatch, 6 input-diff (the six moved actions, each still on its old button in
> the game), 0 leftover, and the same 3 stock-equal `NOT-IN-EXPORT`. Loading the profile clears the
> six.
>
> **Later on 2026-11-28:** the COM hat press became pin on a tap and the two old actions on it are
> cleared (`reference/ISSUES.md` item 30). Step 1 passes (131 OK). Step 2, still before any load: 119 OK, 0 mismatch,
> 8 input-diff (the six wing actions, and the two clears, which the game still holds as
> `js2_button57`), 0 leftover, and 4 `NOT-IN-EXPORT` (the usual 3, and the new
> `v_target_pin_selected`, which the game does not hold yet). One load clears all of it.
>
> **State after the user's 2:09 PM quit on 2026-11-28:** both steps pass. Step 1: 131 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind. Step 2: 126 OK, 0 mismatch, 0 input-diff, 0 leftover, and 5
> `NOT-IN-EXPORT`: the usual 3 stock-equal, and the two clears of `reference/ISSUES.md` item 30, whose emptied slots
> equal stock. So the wing swap and pin on a tap (`reference/ISSUES.md` items 29 and 30) are loaded and accepted, not
> yet reported flown. The profile was loaded in the 12:28 PM or the 1:25 PM session (the saved
> profile of 10:16 AM still held the old bindings), but neither session's log holds a
> `MOZA.xml loaded` line, so the log does not show which, or how. Both logs list the Razer keyboard
> as joystick 0, the MTQ as 1 and the AB6 as 2, and the export written at 2:09 PM gives instance
> 1 = AB6, 2 = MTQ, 3 = Razer (§1) **[seen]**.
>
> **State on 2026-12-01:** `MOZA.xml` changed after the last load: MTQ toggle A also unlocks and
> locks all ports (`reference/ISSUES.md` item 32). Step 1 passes (133 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, the same ghost list). Step 2, against the saved profile of 12:47 PM that day, before
> any load: 126 OK, 0 mismatch, 0 input-diff, 0 leftover, and 7 `NOT-IN-EXPORT`: the usual 5, and
> the two new port actions, which the game does not hold yet. After the next load both should be
> `OK`.
>
> **State after the user's 8:25 AM quit on 2026-12-02:** both steps pass. Step 1: 133 OK, 0
> unknown, 0 wrong-map, 0 multi-bind. Step 2, against the export the game wrote at 8:25:50 AM: 128
> OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 5 `NOT-IN-EXPORT` (3 stock-equal, the two
> clears of `reference/ISSUES.md` item 30) **[seen]**: the two port actions are now held on their
> buttons. No log since 2026-12-01 has a `MOZA.xml loaded` line, so which session loaded the profile
> is not shown. The session's log lists the Razer keyboard as joystick 0, the MTQ as 1 and the AB6
> as 2, and the export gives instance 1 = AB6, 2 = MTQ, 3 = Razer (§1) **[seen]**. Toggle A, ports
> included, worked in that session by the user's report (`reference/ISSUES.md` item 32).
>
> **State on 2026-12-05:** `MOZA.xml` changed after the last load: the Golem OX's tractor-beam trial
> and two clears, in `tractor_beam` (`reference/ISSUES.md` item 33). Step 1 passes (138 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind; the two `GHOST` lines on js1 3 and 4 are gone). Step 2, against the saved
> profile of 11:56 AM that day, before any load: 128 OK, 0 mismatch, 0 input-diff, 0 leftover, and 10
> `NOT-IN-EXPORT`: the usual 5 and the five new actions, which the game does not hold yet. After the
> next load all five should be `OK`: the three bindings and the two clears differ from stock.
>
> **State after the user's 8:32 PM quit on 2026-12-05** (both steps run at 5:19 AM on 2026-12-06):
> both steps pass. Step 1: 138 OK, 0 unknown, 0 wrong-map, 0 multi-bind, the same ghost list. Step 2,
> against the export the game wrote at 8:32:22 PM: 133 OK, 0 mismatch, 0 input-diff, 0 leftover, and
> the usual 5 `NOT-IN-EXPORT` (3 stock-equal, the two clears of `reference/ISSUES.md` item 30)
> **[seen]**. The export's `tractor_beam` block holds detach on `js1_button5`, throw on `js1_button2`,
> reset rotation on `js2_button57` and both distance actions as `js1_ ` **[seen]**, so the trial of
> `reference/ISSUES.md` item 33 is loaded and accepted, not tried in a ship. This time the log shows
> the load: the 4:51 PM session's log has the console's `pp_RebindKeys` at 4:58:06 PM and
> `%SAVEDATA%/Controls/Mappings/MOZA.xml loaded. Enjoy!` at 4:58:10 PM **[seen]**; the logs of the
> 5:46 PM and 7:28 PM sessions, whose quits wrote the export again, have no such line. From that
> 4:51 PM session on (the 5:13 AM log of 2026-12-06 too), the log lists only two joysticks, the AB6 as
> joystick 0 and the MTQ as 1, and no Razer keyboard; that morning's sessions and the 3:55 PM one
> listed the keyboard first, as before. The export gives instance 1 = AB6, 2 = MTQ, and instance 3
> with no device (§1) **[seen]**. Why the keyboard no longer appears was not shown then; on 2026-12-14 its game-controller interface was found disabled in Windows, the likely reason (§1) **[inferred]**.
>
> **State on 2026-12-08:** `MOZA.xml` changed after the last load: the MTQ "NAV" key (`js2_button5`,
> `v_master_mode_cycle`) and "SPD" key (`js2_button7`, `v_toggle_qdrive_engagement`) carry
> `activationMode="press"` (`reference/ISSUES.md` item 34). Step 1 passes (138 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, the same ghost list). Step 2, against the saved profile of 6:21 PM on 2026-12-07, before any
> load: 131 OK, 0 mismatch, 2 input-diff (the two actions, which the game holds with no mode), 0 leftover, and the usual 5 `NOT-IN-EXPORT`.
> After the next load both should be `OK`.
>
> **State after the user's 2:43 PM quit on 2026-12-08:** both steps pass. Step 1: 138 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind, the same ghost list. Step 2, run at about 2:44 PM and again at 3:10 PM:
> 133 OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 5 `NOT-IN-EXPORT` (3 stock-equal, the
> two clears of `reference/ISSUES.md` item 30) **[seen]**. The export holds `js2_button5` and
> `js2_button7` with `activationMode="press"` **[seen]**, so the press modes of
> `reference/ISSUES.md` item 34 are loaded and accepted, not yet confirmed in a ship. This time the
> export was not written at the quit: it carries the time 1:50:13 PM, between the session's start
> (1:49 PM) and its entry into the world (1:50:52 PM), and the 2:43:30 PM quit left it as it was
> **[seen]**. So the profile was loaded at the main menu just before 1:50:13 PM (inferred); the log
> has no `MOZA.xml loaded` or `pp_RebindKeys` line, so it does not show the load. The log lists two
> joysticks, the AB6 as joystick 0 and the MTQ as 1, and no Razer keyboard, as every log has since
> the 4:51 PM session of 2026-12-05; the export gives instance 1 = AB6, 2 = MTQ, and instance 3 with
> no device (§1) **[seen]**.
>
> **State on 2026-12-08, evening:** `MOZA.xml` changed after the last load: the MTQ "FD", "ALT" and
> "AP" keys (`v_toggle_jump_request` on `js2_button9`, `v_atc_request` on `js2_button8`, `v_autoland`
> on `js2_button10`) carry `activationMode="press"`, and *Request Cargo Loading*
> (`v_atc_loading_area_request`) and *Docking (Initiate)* (`v_toggle_docking_request`) are cleared
> (`reference/ISSUES.md` item 35): 122 bindings + 16 clears. Step 1 passes (138 OK, 0 unknown,
> 0 wrong-map, 0 multi-bind, the same ghost list). Step 2, against the saved profile of 1:50:13 PM
> that day, before any load: 128 OK, 0 mismatch, 5 input-diff (the three bindings, which the game holds
> with no mode, and the two cleared actions, which it still holds on `js2_button8` with
> `delayed_press` and on `js2_button10`), 0 leftover, and the usual 5 `NOT-IN-EXPORT`. After the next
> load the three bindings should be `OK`, and the two clears `NOT-IN-EXPORT` (neither action has a
> stock joystick binding, so an emptied slot equals stock, as with the clears of
> `reference/ISSUES.md` item 30). *(Noted 2026-12-09: the prediction for the cargo clear did not
> hold. The game kept the old hold's mode on it, so it shows in the export; the next entry gives
> the outcome.)*
>
> **State after the 6:37 PM load on 2026-12-08:** the user loaded `MOZA.xml` at 6:33:27 PM and again
> at 6:37:18 PM (two `MOZA.xml loaded` lines in the game's log), and the game wrote its saved
> profile at the second load, while it kept running **[seen]**. Both steps pass. Step 1: 138 OK,
> 0 unknown, 0 wrong-map, 0 multi-bind, the same ghost list. Step 2: 132 OK, 0 mismatch,
> 0 input-diff, 0 leftover, and 6 `NOT-IN-EXPORT`: the usual 5, and the docking clear, whose emptied
> slot equals stock. The three press modes are held on their keys. The cargo clear is held as
> `<rebind input="js1_ " activationMode="delayed_press"/>`: the clear went in and the old hold's
> mode stayed (§2.5). Until the validator counted a clear as the clear whatever mode it keeps (a
> change of the same day), that was step 2's one `INPUT-DIFF`, beside 131 OK. So
> `reference/ISSUES.md` item 35 is loaded and accepted, not yet confirmed in a ship.
>
> **State on 2026-12-14:** `MOZA.xml` changed after the last load: knob detent 5 also enters the
> Golem OX's tractor view and detent 4 leaves it (`reference/ISSUES.md` item 38): 124 bindings +
> 16 clears across 23 actionmaps. Step 1 passes (140 OK, 0 unknown, 0 wrong-map, 0 multi-bind, the
> same ghost list). Step 2, against the saved profile of 5:36 AM that day, before any load: 132 OK,
> 0 mismatch, 0 input-diff, 0 leftover, and 8 `NOT-IN-EXPORT`: the usual 6 and the two new actions,
> which the game does not hold yet. After the next load both should be `OK`: neither has a stock
> joystick input, so the export must list them.
>
> **Later on 2026-12-14:** `MOZA.xml` changed again before any load: the hand-held tractor beam's
> controller block, layout 1 (`reference/ISSUES.md` item 39), seven gamepad rebinds in `tractor_beam`,
> four of them on new actions, and the header names the gamepad: 124 bindings + 16 clears across 23
> actionmaps on the rig, and 7 controller rebinds. Step 1 passes: 144 OK (four more actions), 0
> unknown, 0 wrong-map, 0 multi-bind, no `PAD-INPUT`, the same two ghost lists, and the section
> *Gamepad rebinds in this profile: 7* lists the seven inputs; `gp1_x` shares on foot with *reload*,
> *holster* and, while incapacitated, the respawn (a long hold), and `gp1_shoulderl+thumbry` with the
> zero-g vertical strafe **[seen]**. Step 2, against the saved profile of 5:36 AM that day, before any
> load: 129 OK, 0 mismatch, 3 input-diff, 0 leftover, and 12 `NOT-IN-EXPORT` **[seen]**. The three
> are the actions that gained a gamepad rebind beside their joystick one (reset rotation and the
> distance pair), each differing on the gamepad side only; the four new are the actions with a
> gamepad rebind alone (the turn hold, its two axes, the roll), listed with the word `gamepad`. After
> the next load all seven should be `OK`, and the `NOT-IN-EXPORT` count back to the usual 6 if item
> 38's two are taken too. Item 39 says what each other result means.
>
> **State after the 4:13 PM load on 2026-12-14:** the user played from 4:11 to 4:23 PM, and the game
> wrote its saved profile at 4:13:10 PM, as the session left the menu for the universe; the quit at
> 4:23 PM did not write it again **[seen]**. The log has no `MOZA.xml loaded` or `pp_RebindKeys`
> line, so how the profile was loaded is not shown. Step 2, run at 4:31 PM: 136 OK, 0 mismatch,
> 0 input-diff, 0 leftover, and 8 `NOT-IN-EXPORT` **[seen]**: the 3 stock-equal, the two clears of
> `reference/ISSUES.md` item 30, the docking clear, the cargo clear, whose slot the game now holds
> empty (from 2026-12-08 it held the clear with the old hold's `delayed_press`, §2.5), and
> `tractor_beam_rotate_y`, marked `gamepad`. So item 38's two knob actions and six of item 39's
> seven controller rebinds are loaded and accepted: the export holds the three shared actions'
> joystick and gamepad lines side by side, and `gp1_y` and `gp1_x` with `activationMode="press"`
> **[seen]**. The game did not take the tip: its action has no gamepad slot in the game's file, and
> the line came out of `MOZA.xml` the same day, as item 39's table decided. After that, step 1:
> 143 OK (one action fewer), 0 unknown, 0 wrong-map, 0 multi-bind, no `PAD-INPUT`, the same ghost
> lists, and *Gamepad rebinds in this profile: 6*; step 2: the same 136 OK, 0 mismatch,
> 0 input-diff, 0 leftover, and 7 `NOT-IN-EXPORT`, the usual set from now on **[seen]**. The log
> lists two joysticks, the AB6 as joystick 0 and the MTQ as 1, and the export gives instance 1 =
> AB6, 2 = MTQ, and instance 3 with no device (§1) **[seen]**. In a ship, detent 5 took the user
> into the Golem OX's tractor view that afternoon (§4 *Mode switching & LAMP*); the controller
> block is not yet used.
>
> **Later on 2026-12-14, after the user's try on foot:** the user loaded `MOZA.xml` again at
> 5:23 PM and the game wrote its saved profile then **[seen]**; against it, step 2 gave the same
> 136 OK, 0 mismatch, 0 input-diff, 0 leftover and 7 `NOT-IN-EXPORT` **[seen]**. Then `MOZA.xml`
> changed: the hand-held tractor beam's controller block moved to the user's second pick
> (`reference/ISSUES.md` item 39): push on `gp1_y` and pull on `gp1_shoulderr`, each
> `activationMode="all"` with `holdTriggerDelay="0.15" holdRepeatDelay="0.12"`, roll up on
> `gp1_shoulderl+thumbr_up` and a new roll down on `gp1_shoulderl+thumbr_down`: 124 bindings +
> 16 clears across 23 actionmaps on the rig, and 7 controller rebinds. Step 2, against the saved
> profile of 5:23 PM, before any load of the change: 133 OK, 0 mismatch, 3 input-diff, 0 leftover,
> and 8 `NOT-IN-EXPORT` **[seen]**. The three differ on the gamepad side only: the push in its mode
> (`all` in the file, `press` in the game), the pull in its input and mode (`gp1_shoulderr` with
> `all`, against `gp1_x` with `press`), and the roll up in its input (`gp1_shoulderl+thumbr_up`,
> against `gp1_shoulderl+shoulderr`); the eighth `NOT-IN-EXPORT` is the new roll down, marked
> `gamepad`. Step 1, run after the game closed (6:16 PM): 144 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, no `PAD-INPUT`, the same two ghost lists, and *Gamepad rebinds in this profile: 7*,
> where `gp1_shoulderr` shares on foot with *Interaction Mode* and no line names `gp1_x` any more
> **[seen]**. After the next load every action should be `OK` with the usual 7 `NOT-IN-EXPORT`,
> and the saved profile should hold no `gp1_x` and no `gp1_shoulderl+shoulderr`; whether it writes
> the pacing attributes back is read by hand, since no tool compares them. Item 39 says what each
> other result means.
>
> **After the 6:15 PM quit on 2026-12-14:** the change was still **not loaded** then (it was at
> 7:37 PM, the next entry). The session that
> started at 5:20 PM loaded `MOZA.xml` once, at 5:23 PM, before the change reached the profile at
> 5:55 PM, and the game wrote its saved profile again at the 6:15 PM quit **[seen, the log and the
> file's time]**. Step 2 against that saved profile gives what it gave before the load: 133 OK,
> 0 mismatch, 3 input-diff (the same three), 0 leftover and 8 `NOT-IN-EXPORT` **[seen]**, and the
> saved profile still holds `gp1_x` and `gp1_shoulderl+shoulderr` with no pacing attribute
> **[seen]**. So nothing about the game taking the second layout was known yet: one load was still
> needed.
>
> **State after the 7:37 PM load on 2026-12-14:** the user loaded `MOZA.xml` from the Options menu
> (*Keybindings > Control Profiles > Load*), before going into the universe, in the session that
> started at 7:36 PM; their capture of the dialog shows the GamePad row's list open on None, with
> `1: N/A`, the controller, below it (§2.5) **[seen]**. The game wrote its saved profile at 7:37:13
> PM; the log has no load line **[seen]**. Step 2, run at about 7:38 PM and again at 7:39 PM:
> 137 OK, 0 mismatch, 0 input-diff, 0 leftover, and the usual 7
> `NOT-IN-EXPORT`, "The game holds exactly what MOZA.xml declares." **[seen]**. The saved profile
> holds `gp1_y` and `gp1_shoulderr` with `activationMode="all"` and **neither** `holdTriggerDelay`
> nor `holdRepeatDelay`, and `gp1_shoulderl`, `gp1_shoulderl+a`, `gp1_shoulderl+thumbrx`,
> `gp1_shoulderl+thumbr_up` and `gp1_shoulderl+thumbr_down`; no `gp1_x` and no
> `gp1_shoulderl+shoulderr` **[seen]**. So the second layout of `reference/ISSUES.md` item 39 is
> loaded and accepted, not yet used on foot, and the game does not keep the pacing attributes in its
> saved profile (§2.3). Step 1 was not run again: the game was running, and the change since its
> run at 6:16 PM is in comments only. The log lists two joysticks, the AB6 as joystick 0 and the MTQ
> as 1, and the export gives instance 1 = AB6, 2 = MTQ, and instance 3 with no device (§1)
> **[seen]**.
>
> **State after the 10:03 AM quit on 2026-12-15:** `MOZA.xml` changed after the 7:37 PM load: the
> controller block's third layout (`bd07f02`, committed 9:20 AM; `reference/ISSUES.md` item 39),
> pull on `gp1_shoulderl` with `all`, push still on `gp1_y`, and `gp1_ ` clears on the four rotate
> actions and on reset rotation's gamepad line. In the session that started at 8:34 AM the log has
> `MOZA.xml loaded. Enjoy!` at 9:25:35 AM and no `pp_RebindKeys` line **[seen]**, from a load in the
> Options menu **[told]** (so a menu load can leave the line, §2.5); the user then reported "LB pulls smooth now" **[told]**. The game wrote its saved profile at the 10:03:37 AM
> quit **[seen]**: `tractor_beam_decrease_distance` `js1_ ` + `gp1_shoulderl` `all`,
> `tractor_beam_increase_distance` `js1_ ` + `gp1_y` `all`, `tractor_beam_reset_rotation`
> `js2_button57` alone, and no rotate action: the gamepad clears emptied the slots the game held,
> the first proof that a `gp1_ ` clear works (§2.5). Step 2 at 10:04 AM, before the validator's
> rule for an emptied slot: 132 OK, 0 mismatch, 1 input-diff (`tractor_beam_reset_rotation`:
> `MOZA=[js2_button57, clear (gp1_)]  GAME=[js2_button57]`), 0 leftover and 11 `NOT-IN-EXPORT` (the
> usual 7 and the four rotate actions, marked `gamepad`) **[seen, by the lead]**. With the rule
> (T851), at about 10:07 AM against the same files: 133 OK, 0 mismatch, 0 input-diff, 0 leftover,
> 11 `NOT-IN-EXPORT`, exit 0, the reset listed under *Clears held as an empty slot* **[seen]**. The
> 11 are the usual set from now on. The log lists two joysticks, the AB6 as joystick 0 and the MTQ as
> 1, and the export gives instance 1 = AB6, 2 = MTQ, and instance 3 with no device (§1) **[seen]**.
>
> **Later on 2026-12-15:** `MOZA.xml` changed again (loaded in the session of 5:35 PM, the next entry): the controller block's fourth
> layout (`9b20bf9`, about 10:05 AM; `reference/ISSUES.md` item 39): *Interaction Mode*
> (`player_choice`, `pc_interaction_mode`) gets `gp1_y` beside its `js1_ ` clear, the push moves to
> `gp1_shoulderr` with `all` and no pacing attribute, the pull and the five clears stay: 124
> bindings + 16 clears across 23 actionmaps on the rig, and 3 controller rebinds + 5 controller
> clears. Step 1, game closed (10:09 AM): 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, no
> `PAD-INPUT`, the same two ghost lists, exit 0, and *Gamepad rebinds in this profile: 8* (the three
> rebinds and the five clears; `gp1_y` on *Interaction Mode*, mode `hold+release`, "replaces stock:
> shoulderr"), with no `shares on foot:` line **[seen]**. Step 2 against the saved profile of
> 10:03 AM: 131 OK, 0 mismatch, 2 input-diff (`pc_interaction_mode`: `gp1_y` not held;
> `tractor_beam_increase_distance`: `gp1_shoulderr all` against `gp1_y all`), 0 leftover, 11
> `NOT-IN-EXPORT`, exit 1 **[seen]**. After the next load every action should be `OK`, the reset
> still under *Clears held as an empty slot*, with the usual 11 `NOT-IN-EXPORT`.
>
> **State after the 6:24 PM quit on 2026-12-15:** both steps pass, and the controller block's fourth
> layout (`9b20bf9`; `reference/ISSUES.md` item 39) is loaded and accepted. The log of the session
> that started at 5:35 PM has no `MOZA.xml loaded` and no `pp_RebindKeys` line **[seen]**; the saved
> profile of the 10:03 AM quit held the third layout, and no session ran between the two (the log
> backups) **[seen]**, so the profile was loaded in that session, most likely from the Options menu
> **[inferred]**. The game wrote its saved profile at the 6:24:38 PM quit **[seen]**:
> `tractor_beam_increase_distance` `js1_ ` + `gp1_shoulderr` `all`, `tractor_beam_decrease_distance`
> `js1_ ` + `gp1_shoulderl` `all`, `pc_interaction_mode` `js1_ ` + `gp1_y` with no mode,
> `tractor_beam_reset_rotation` `js2_button57` alone, and no rotate action. Step 2 (T924, and again
> at 6:33 PM): 133 OK, 0 mismatch, 0 input-diff, 0 leftover, 11 `NOT-IN-EXPORT` (the usual set),
> exit 0, the reset under *Clears held as an empty slot*, and "The game holds exactly what MOZA.xml
> declares." **[seen]**. Step 1, game closed (6:37 PM): 144 OK, 0 unknown, 0 wrong-map,
> 0 multi-bind, exit 0, *Gamepad rebinds in this profile: 8* **[seen]**. The user tried the layout
> on foot in that session: "all good", RB pushes and LB pulls smoothly, and Interaction Mode on Y
> works **[told]**. The log lists two joysticks, the AB6 as joystick 0 and the MTQ as 1, and the
> export gives instance 1 = AB6, 2 = MTQ, and instances 3 to 8 with no device, where the exports
> read before listed instance 3 alone **[seen]**; why it now lists six empty instances is not shown
> **[verify]**.

>
> **State on 2026-12-18:** `MOZA.xml` changed after the last load: twelve rebinds gain
> `activationMode="press"` (`reference/ISSUES.md` item 40); counts unchanged, 124 bindings + 16 clears
> across 23 actionmaps on the rig, and 3 controller rebinds + 5 controller clears. Step 1, game closed
> (6:05 AM): 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0, its output identical to the run before the
> change **[seen]**. Step 2 against the saved profile of the 6:38 PM quit on 2026-12-17, before any load:
> 121 OK, 0 mismatch, 12 input-diff (the twelve, each held on its input with no mode), 0 leftover, the
> usual 11 `NOT-IN-EXPORT`, exit 1 **[seen]**. After the next load every action should be `OK`; whether
> the game writes back `press` on *Toggle Missile Operator Mode*, where it equals the stock mode in
> 4.10, is not known, and if it does not the validator lists that action `INPUT-DIFF` **[verify]**.
>
> **State on the branch `prep-5.0-toggle-a`, 2026-12-18, for 5.0's LIVE day:** MTQ toggle A's six
> door and port actions move from `spaceship_general` to `seat_general` (`reference/ISSUES.md` item
> 41); counts unchanged, 124 bindings + 16 clears across 23 actionmaps (`spaceship_general` keeps
> *Flight / Systems Ready*). Step 1, game closed (about 6:29 AM): against LIVE's 4.10 files 138 OK,
> 0 unknown, 6 wrong-map (the six: 4.10 defines them in `spaceship_general` and `vehicle_general`),
> 0 multi-bind, exit 1, as expected on the branch; against the PTU build 13461600 (`--p4k` the PTU's
> `Data.p4k`) 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0; the two ghost lists the same in
> both **[seen]**. Step 2 against the saved profile of the 6:38 PM quit on 2026-12-17 (written by
> 4.10): 115 OK, 6 mismatch (the six, held in `spaceship_general`), 12 input-diff (item 40's press
> modes, not yet loaded), 6 leftover (the same six, held in `spaceship_general` and not declared
> there any more), the usual 11 `NOT-IN-EXPORT`, exit 1 **[seen]**. After the load on 5.0 the six
> should be `OK` in `seat_general`; whether 5.0 drops the saved profile's `spaceship_general` lines,
> whose actions it no longer defines there, or keeps them as `LEFTOVER` is not known **[verify]**.
>
> **State on 2026-12-18, 5.0 on LIVE (build `5.0.205.33738`, change 13468618):** the branch is merged,
> so `MOZA.xml` on `main` has toggle A's six in `seat_general`. Step 1 against LIVE's own files, game
> closed (5:20 PM): 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, no `PAD-INPUT`, exit 0, the same
> two ghost lists, and *Gamepad rebinds in this profile: 8* with no `shares on foot:` line **[seen]**.
> Of the profile's actions the catalog shows one other change from 4.10: the stock mode of *Toggle
> Missile Operator Mode* is `tap` now **[game]**. Not loaded in 5.0 yet, so step 2 waits for the first
> load and quit.
>
> **State after the first 5.0 session, 2026-12-18:** the user loaded the profile at the main menu
> before 5:56 PM **[told]**; the log has no `MOZA.xml loaded` and no `pp_RebindKeys` line **[seen]**.
> Step 2 at 5:56 PM, the game still running, and again after the 7:35 PM quit: 133 OK, 0 mismatch,
> 0 input-diff, 0 leftover, the usual 11 `NOT-IN-EXPORT`, exit 0, the reset under *Clears held as an
> empty slot*, and "The game holds exactly what MOZA.xml declares." **[seen]**. So item 40's twelve
> press modes and item 41's six actions in `seat_general` are loaded and accepted, and 5.0 kept none
> of the old `spaceship_general` lines. The log lists two joysticks, the AB6 as joystick 0 and the
> MTQ as 1 **[seen]**. On that flight (the Origin M60, Levski to Nyx I and back) neither toggle A nor
> any of the twelve but the camera-cycle press was used **[seen, the dashboard's recording]**; the
> NAV key and *Set Power Off* `agreed`, and nothing `differed`.
>
> **State on 2026-12-24, the hotfix `5.0.205.51942` (change 13486822, on LIVE since the evening of
> 2026-12-23):** nothing in the profile changed. Step 1, game closed (7:03 AM, and again at 7:10 AM):
> 144 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0, and the catalog the same but for its build line
> **[seen]**. Step 2 against the saved profile of the 8:20 PM quit on 2026-12-23, the first session on
> this build: 133 OK, 0 mismatch, 0 input-diff, 0 leftover, the usual 11 `NOT-IN-EXPORT`, exit 0, and
> "The game holds exactly what MOZA.xml declares." **[seen]**. The log lists the AB6 as joystick 1 and
> the MTQ as 2 in the dashboard's count, as usual **[seen]**.
>
> **State after the 6:06 PM load on 2026-12-24:** the user loaded the profile with the gimbal toggle's
> press mode and the hand mining tool's two controller lines (`reference/ISSUES.md` items 43 and 44) in
> the session of 6:01 to 6:55 PM; the game wrote its saved profile at 6:06:08 PM, and the log has no
> load line **[seen]**. Step 2: 134 OK, 0 mismatch,
> 0 input-diff, 0 leftover, 12 `NOT-IN-EXPORT`, exit 0 **[seen]**: the usual 11 and
> `weapon_change_mining_throttle`, which the game did not take. `attackSecondary` is held on
> `gp1_triggerl_btn` and `js1_button16` with `press` **[seen]**. The refused line then came out of
> `MOZA.xml`; nothing has to be loaded again, because the game never held it. After that, step 1, game
> closed: 145 OK, 0 unknown, 0 wrong-map, 0 multi-bind, exit 0, *Gamepad rebinds in this profile: 9*;
> step 2: 134 OK and the usual 11 `NOT-IN-EXPORT`, exit 0 **[seen]**.
>
> **State on 2026-12-29:** `MOZA.xml` changed after the last load: the Golem OX's tractor distance on js1 17 / 19 sets
> `activationMode="all"` (`reference/ISSUES.md` item 15). Step 1, game closed: 145 OK, 0 unknown, 0 wrong-map, 0 multi-bind,
> exit 0. Step 2, before any load: 132 OK, 2 input-diff (the two, held with no mode), 0 leftover, the usual 11
> `NOT-IN-EXPORT`, exit 1 **[seen]**. Loaded that afternoon: the saved profile of 2:29 PM gives 134 OK, 0 input-diff and
> the usual 11 `NOT-IN-EXPORT`, exit 0 **[seen]**.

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

---

*Last reviewed for Star Citizen Alpha 5.0 - build `5.0.205.51942` (2026-12-24). Update the version stamp and the catalog file when you refresh the database.*
