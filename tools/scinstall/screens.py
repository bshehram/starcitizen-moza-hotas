"""Every sentence the installer shows, by id (plan T1194, sections 7, 8 and 9; requirement R9).

The words are the plan's, held to it by `tools/test_install_screens.py` and `tools/install_fixture/screens/`.
`NOT_IN_PLAN` names the texts the plan asks for without giving the words. The two screens before Python
exists (B0 and P1) are in `bootstrap.ps1`.

`render(id, field=value, ...)` fills a text in. A field the text needs and does not get, or gets and does not
need, is an error. Lines are at most 78 characters: a longer one is broken at a space and goes on under its
own text. A path is never broken, so that it can be copied; one longer than a line stands on a line of its
own. A field that is a path is passed through `World.shown` by the caller first, so that its length is the
length on the screen.

In a text, a tab stands between the two columns of a table's row, and NB is a space no line is broken at.
"""
import re

WIDTH = 78
COLUMN = 42                              # where the second column of W2's table starts
NB = "\u00a0"

HOME_COMMAND = ".\\Install.cmd" + NB + "-Home" + NB


class WrongFields(Exception):
    """A text got fewer or more fields than it has."""


TEXTS = {
    # -- the first run -------------------------------------------------------------------------
    "W1": """\
Four parts, take any of them:
  1. Force feedback   the ship on a MOZA AB6 stick
  2. SC Dashboard     a second-screen page that follows what you do (any gear)
  3. SC Guide         the game's ships, items, blueprints and jobs (any gear)
  4. The bindings     my profile for the MOZA MHG + AB6 + MTQ, and its cards

It never changes your bindings, the game's files or MOZA Cockpit, never asks
for a password, and sends nothing anywhere. Downloads come only from
python.org (on an older Python also pypi.org), Microsoft, the Rust project
(rust-lang.org, crates.io) and GitHub (Google's Protobuf, Cloud Imperium
Games' own SDK).

Enter takes the answer in [brackets]. Q stops, and nothing more is changed.
Where it says [Y/n], Enter means yes. Where it says [y/N], it means no.
Looking at this PC...""",

    "W2.windows": "{name}, {bits}-bit\tok",
    "W2.windows.no": "{name}, {bits}-bit\ttoo old for this",
    "W2.powershell": "Windows PowerShell {version}\tok",
    "W2.powershell.no": "Windows PowerShell 5.1\tnot found",
    "W2.winget": "winget {version} (installs programs)\tok",
    "W2.winget.no": "winget (installs programs)\tnot found",
    "W2.python": "Python {version}\tok",
    "W2.python.no": "Python 3.12 or newer\tnot found",
    "W2.zstandard": "zstandard {version} (a Python package)\tok",
    "W2.zstandard.own": "zstandard (a Python package)\tnot needed with this Python",
    "W2.zstandard.no": "zstandard (a Python package)\tnot found: Setup can add it",
    "W2.pillow": "Pillow {version} (a Python package)\tok",
    "W2.pillow.no": "Pillow (a Python package)\tnot found: no part needs it",
    "W2.game": "Star Citizen: {channel} in {folder}\tok",
    "W2.game.no": "Star Citizen\tnot found",
    "W2.moza": "MOZA AB6: {ab6}    MOZA MTQ: {mtq}",
    "W2.moza.ab9": "MOZA AB9: {ab9}    MOZA MTQ: {mtq}",       # the three `.ab9` texts: an AB9 seen and no AB6
    "W2.moza.yes": "seen",
    "W2.moza.no": "not seen",
    "W2.browser": "{name}\tok",
    "W2.browser.no": "Microsoft Edge or Google Chrome\tnot found",
    "W2.disk": "Free space on {drive} {free} GB\tok",
    "W2.disk.no": "Free space on {drive} {free} GB\ttoo little: about {need} GB is needed",
    "W2.rust": "Rust {version} (for the bridge)\tok",
    "W2.rust.old": "Rust {version} (for the bridge)\ttoo old: Setup can update it",
    "W2.rust.no": "Rust (for the bridge)\tnot found: Setup can install it",
    "W2.protoc": "Protobuf {version} (for the bridge)\tok",
    "W2.protoc.no": "Protobuf (for the bridge)\tnot found: Setup can install it",
    "W2.cpp": "C++ build tools (for the bridge)\tok",
    "W2.cpp.no": "C++ build tools (for the bridge)\tnot found: Setup can install them",
    "W2.bridge": "The telemetry bridge\tbuilt",
    "W2.bridge.no": "The telemetry bridge\tnot built",
    "W2.bridge.fault": "The telemetry bridge\tnot as it should be: build it again",
    "W2.cockpit": "MOZA Cockpit\trunning",
    "W2.cockpit.no": "MOZA Cockpit\tnot running",
    "W2.smart_app_control": "Smart App Control is not on\tok",
    "W2.smart_app_control.no": "Smart App Control is on\tit would block the bridge",
    "W2.game_closed": "Star Citizen is closed\tok",
    "W2.game_closed.no": "Star Citizen is running\t{steps} will wait for you to close it",
    "W2.game_closed.two": "two steps",
    "W2.game_closed.one": "one step",
    "W2.game_closed.unknown": "Is Star Citizen running?\tI cannot tell",
    "W2.mappings": "The game's folder for profiles\ttried only when you choose part 4",

    "Q1": """\
Which parts do you want? Type their numbers, or A for all four.
  1. Force feedback   {note1}
  2. SC Dashboard
  3. SC Guide
  4. The bindings     {note4}
[{default}]""",
    "Q1.no_ab6": "for a MOZA AB6 or AB9: no AB6 was seen on this PC",
    "Q1.no_mtq": "for the MHG + AB6 + MTQ: no MTQ was seen on this PC",
    "Q1.no_ab6_4": "for the MHG + AB6 + MTQ: no AB6 was seen on this PC",
    "Q1.anyway1": "No AB6 was seen. Two players report that it works on an AB9, with the strength turned down. Other "
                  "MOZA flight bases are not tested, and it does nothing on other makers' bases.",
    "Q1.ab9": "An AB9 was seen. Two players report that force feedback works on one; I have none to test on. It starts "
              "at half strength there. Before you fly, read \"On an AB9\" in its guide, ffb\\README.md.",
    "Q1.anyway4": "On other hardware the game will not load this profile cleanly: it names these devices by "
                  "their ids. I will still copy it for you to read or change.",

    "Q2": """\
I found Star Citizen in more than one place:
{places}
Which one do you play? The parts follow that one.
[1]""",
    "Q2.none": "I could not find Star Citizen. Type the path of its LIVE folder (it holds Data.p4k and Game.log), "
               "or press Enter to stop: every part needs the game.",
    "Q2.wrong": "That folder has no Data.p4k or Game.log. Start the game once from the RSI Launcher, or try "
                "another folder.",

    "Q3.head": """\
The ship's readings (and all of force feedback) come through a small program,
the telemetry bridge, that is built on this PC from its source. Nobody ships
it ready-made. {tools}""",
    "Q3.three": "Building it needs three free tools:",
    "Q3.two": "Building it needs two free tools:",
    "Q3.one": "Building it needs one free tool:",
    "Q3.none": "The tools it needs are on this PC already.",
    "Q3.rust": "  Rust                         about 0.7 GB  no administrator rights",
    "Q3.protoc": "  Protobuf (protoc)            about 10 MB   no administrator rights",
    "Q3.cpp": """\
  Microsoft's C++ build tools  about 4.4 GB  Windows will ask "Do you want to
                               allow this app to make changes?": that is
                               Microsoft's installer. Only the two pieces Rust
                               needs are installed, not Visual Studio.""",
    "Q3.total": "Together: about {disk} of disk and {minutes} minutes, depending on your internet; most of it is "
                "Microsoft's download. The game may run during the downloads; it must be closed for the build "
                "itself, the last 5 minutes or so. By going on you accept each maker's license terms (Microsoft's: "
                "https://visualstudio.microsoft.com/license-terms/).",
    "Q3.total_small": "Together: about {disk} of disk and {minutes} minutes, depending on your internet. The game "
                      "may run during the downloads; it must be closed for the build itself, the last 5 minutes or so. By going on "
                      "you accept each maker's license terms.",
    "Q3.total_none": "It takes 5 minutes or so, and the game must be closed for it.",
    "Q3.yes": "  Y  build it",
    "Q3.no": "  N  not now: {without}. You can run this setup again any time to add it.",
    "Q3.without_dashboard": "the dashboard works without ship readings",
    "Q3.without_ffb": "force feedback cannot work without it, so I will leave force feedback out",
    "Q3.default": "[{default}]",

    "S9": """\
Smart App Control is on on this PC. It blocks programs that are not signed,
and the bridge you would build here is not signed, nor is MOZA's own SDK file.
Force feedback and the ship's readings will most likely not run here. I do not
change that setting. The dashboard without ship readings, the Guide and the
bindings still work. Build the bridge anyway? [y/N]""",

    "Q4": "Start {what} by itself each time you sign in to Windows? It waits quietly until the game runs, with "
          "your ordinary rights. [Y/n]",
    "Q4.dashboard": "the dashboard's service",
    "Q4.ffb": "force feedback",
    "Q5": "Put shortcuts for {what} on your Desktop? They are in the Start menu under SC MOZA either way. [Y/n]",
    "Q5.both": "SC Dashboard and SC Guide",

    "W3.head": "This is what I will do:",
    "W3.home": "  - put the program in {home}",
    "W3.home_other": "    (another folder: close this window and run  " + HOME_COMMAND + "\"D:\\Folder\")",
    "W3.live": "  - tell the parts where the game is (a setting of your user: SCDASH_LIVE)",
    "W3.tools": "  - install {tools}, and build the bridge",
    "W3.bridge": "  - build the bridge",
    "W3.ffb": "  - set up force feedback{signin}",
    "W3.dashboard": "  - set up SC Dashboard{signin}, and open its window",
    "W3.signin": ", start it at sign-in",
    "W3.guide": "  - build SC Guide from your game (about 3 minutes, game closed)",
    "W3.bindings": "  - copy MOZA.xml to the game's profiles (the game loads it only when you say)",
    "W3.sum": "About {disk} of disk and {minutes} minutes.",
    "W3.start": "Start? [Y/n]",
    "W3.no": "Nothing was changed.",

    # -- the work ------------------------------------------------------------------------------
    "W4.step": "[{number}/{total}] {step}...",
    "W4.ok": "ok",
    "W4.skipped": "skipped: {why}",
    "W4.building": "building: {done} of about {total} pieces, {time}",
    "step.H1": "Copying the program to its folder",
    "step.H2": "Telling the parts where the game is",
    "step.H3": "Adding a Python package (zstandard)",
    "step.B1": "Installing Rust",
    "step.B2": "Installing Protobuf",
    "step.B3": "Installing Microsoft's C++ build tools",
    "step.B4": "Building the telemetry bridge",
    "step.F1": "Checking MOZA's own SDK file",
    "step.F2": "Setting force feedback to start at sign-in",
    "step.F3": "Making the shortcut that starts force feedback",
    "step.D1": "Turning off the dashboard's joystick check",
    "step.D2": "Setting SC Dashboard to start at sign-in",
    "step.D3": "Starting SC Dashboard",
    "step.D4": "Opening SC Dashboard's window and making its shortcuts",
    "step.G1": "Reading your game for SC Guide (about 3 minutes)",
    "step.G2": "Building SC Guide",
    "step.G3": "Opening SC Guide's window and making its shortcuts",
    "step.M1": "Copying MOZA.xml to the game's profiles",
    "step.M2": "Making the shortcut to the button cards",
    "step.Z1": "Making the Start menu folder, SC MOZA",
    "step.Z2": "Checking everything",

    "B3.before": "Windows will now ask whether Microsoft's installer may make changes. Answer Yes. Its own window "
                 "shows the progress; this one waits.",
    "B4.wait": "Close Star Citizen, then press Enter (S: skip the bridge for now)",
    "fail.part": "[R]etry, [S]kip this part, [Q]uit",
    "fail.bridge": "[R]etry, [S]kip the bridge, [Q]uit",

    # -- the end -------------------------------------------------------------------------------
    "W5.head": """\
{count} only you can do. Do them in any order, then run Setup again
(Start menu, SC MOZA) and it will tell you what is still missing.""",
    "W5.three": "Three things",
    "W5.two": "Two things",
    "W5.head_one": "One thing only you can do. Do it, then run Setup again (Start menu, SC MOZA) and it will tell "
                   "you whether it is done.",
    "W5.telemetry": """\
 [{mark}] In the game: Options, then "Comms, FOIP, VR & Head Tracking", set
     Game Telemetry to Yes. Leave Game Telemetry Actions off. Then quit.""",
    "W5.cockpit": """\
 [{mark}] In MOZA Cockpit: on the AB6, force feedback mode Integrated, force
     feedback on, Spring above zero. Leave Cockpit running when you fly.""",
    "W5.cockpit.ab9": """\
 [{mark}] In MOZA Cockpit: on the AB9, force feedback mode Integrated, force
     feedback on, Spring above zero. Leave Cockpit running when you fly.""",
    "W5.bindings": """\
 [{mark}] In the game: Options, Keybindings, Control Profiles. First save your
     present bindings under a name of their own. Then Load, pick MOZA, and set
     the GamePad row to "1: N/A" (that is your controller).""",
    "W5.joystick": """\
Good to know: SC Dashboard can check, each time the game starts, that your
sticks are there. It expects my two MOZA devices, so I turned that off for
you. To have it check your own stick, see "The joystick check" in the
dashboard's guide, dashboard\\README.md.""",
    "W5.joystick_yours": """\
Good to know: SC Dashboard checks, each time the game starts, that my two MOZA
devices are there. You have settings of your own for it, so I left them alone.
To turn the check off, or to have it check your own stick, see "The joystick
check" in the dashboard's guide, dashboard\\README.md.""",

    "W6.head": "Done.",
    "W6.ffb": "  Force feedback   set up; waiting for: {what}",
    "W6.ffb.telemetry": "Game Telemetry in the game",
    "W6.ffb.cockpit": "MOZA Cockpit",
    "W6.ffb.ready": "  Force feedback   set up",
    "W6.dashboard": "  SC Dashboard     running: {address}{signin}",
    "W6.dashboard.signin": "  (starts at sign-in)",
    "W6.guide": "  SC Guide         built: open it from the Start menu, SC MOZA",
    "W6.bindings": "  The bindings     MOZA.xml is in the game's folder: load it when you like",
    "W6.left_out": "  {part}   left out: {why}",
    "W6.window_later": "The windows were not opened, because the game is running. When it is closed, run Setup, "
                       "Repair: it makes their taskbar buttons right.",
    "W6.delete": "You can delete the folder you downloaded.",
    "W6.tail": """\
To check, change, repair or remove: Start menu, SC MOZA, Setup.
To update: download the ZIP again and double-click the new Install.cmd.""",
    "W6.guides": "Guides: {home}\\README.md",
    "W6.log": "Log: {log}",
    "W6.close": "Press Enter to close.",

    # -- running it again ----------------------------------------------------------------------
    "R1": """\
Installed: {parts}  ({date}, in {home})
  1. Check that everything works
  2. Change: add or remove a part, sign-in start, shortcuts, build the bridge
  3. Repair: set the installed parts up again
  4. Remove{update}
[1]""",
    "R1.update": "To update, download the ZIP again and double-click the new Install.cmd.",
    "again.unfinished": "Setup was not finished on {date}. Go on from there? [Y/n]",
    "again.newer": "This copy is newer ({new}) than the installed one ({old}). Update? [Y/n]",
    "again.kept_yours": "You changed {name}: I kept yours; the new one is {name}.new",
    "again.clone": "This is a Git clone: update it with git pull, then run Setup again.",
    "again.foreign_profile": "A MOZA.xml that is not this one is already in the game's folder. I left it alone. "
                             "Yours to decide: move it away and run Setup again, or keep it.",
    "remove.ask": "Remove these? [y/N]",
    "remove.data": """\
Keep what the parts have written ({size})?
  - your settings, recordings and the Guide's data in {home}{bridge}{windows}
K keeps all of it. D deletes all of it for good. [K/d]""",

    "check.bridge": "built",
    "check.bridge.no": "not built: run Setup, choose Change, and answer Y to the bridge",
    "check.telemetry": "Game Telemetry is on",
    "check.cockpit.later": "checked when the game is closed",
    "check.guide.old": "the game was patched since: run Setup, Repair",
    "check.profile": "the game holds the profile",
    "check.profile.no": "not loaded yet, or loaded and changed since",

    # -- every question ------------------------------------------------------------------------
    "ask.again": "Type one of: {choices}",
    "ask.quit": "Nothing more was changed.",

    # -- when a step fails ---------------------------------------------------------------------
    "S1": "This needs 64-bit Windows 10 (22H2) or Windows 11. This PC has {what}. Nothing was changed.",
    "S2": "You opened this inside the ZIP. Right-click the ZIP, choose Extract All, then double-click Install.cmd "
          "in the new folder.",
    "W0": "Windows' installer tool (winget) is missing on this PC. Either open the Microsoft Store, update "
          "'App Installer', and press R; or install {program} yourself from {address} and press R.",
    "W0.python": "python.org/downloads",
    "W0.rust": "rustup.rs",
    "W0.protoc": "github.com/protocolbuffers/protobuf/releases",
    "W0.cpp": "visualstudio.microsoft.com/downloads",
    "S3": "I could not reach {host}. Check your internet connection, then press R. Nothing is half-installed: the "
          "step starts over.",
    "S4": "This needs about {need} GB free on {drive}; there is {free} GB. Free some space, or run "
          + HOME_COMMAND + "\"{other}\\Folder\".",
    "S5": "Microsoft's build tools were not installed: Windows needs an administrator's Yes for them. I never ask "
          "for a password; if Windows asked for one, an administrator of this PC has to type it. Without them "
          "there is no bridge: {without}.",
    "S6": "Star Citizen is running. Close it, then press Enter. (S: skip this step; Setup run later does it.)",
    "S7": "Something on this PC, most likely the antivirus, blocked {file}. I do not change its settings. Look at "
          "its history for that file, allow it there if you trust it, then press R.",
    "S8": "Windows would not let me write to your Desktop (Controlled folder access). The shortcut is in the Start "
          "menu under SC MOZA.",
    "S10": "The bridge could not be built in {path}. Run " + HOME_COMMAND + "\"C:\\SCMOZA\" to use a folder with "
           "plain letters.",
    "S11.home": "I cannot write to {folder}. Choose another with -Home.",
    "S11.game": "I cannot write to {folder}. Copy MOZA.xml there yourself: Explorer will ask for permission.",
    "S12": "{step} did not work: {line}. The whole output is in the log.",
    "S13": "Microsoft's installer wants Windows restarted. Restart, then double-click Install.cmd again: it goes on "
           "from here.",

    # -- by hand -------------------------------------------------------------------------------
    "old_python": "This needs Python 3.12 or newer, and this is Python {version}. Double-click Install.cmd: it finds "
                  "or installs the right one.",
    "not_built": "A file of this program is missing. Download the ZIP again, extract it, and double-click Install.cmd in "
                 "the new folder.",
    # stage 4: the program's folder, the update, the profile's folder, and what Remove leaves
    "home.same": "The program's folder cannot be the folder you downloaded, or a folder inside it. Extract the ZIP "
                 "again somewhere else and double-click Install.cmd there, or choose another folder with -Home.",
    "home.taken": "{folder} holds other files already, {file} for one. I replaced nothing. Move them away, or "
                  "choose another folder with -Home.",
    "again.not_newer": "This copy ({offered}) is not newer than the installed one ({installed}), so I updated "
                       "nothing.",
    "again.cut_off": "The last update was cut off, so the program's folder holds parts of two versions. "
                     "Double-click Install.cmd in the newest copy you downloaded: it goes on from there.",
    "M1.no_folder": "The game has not made its own folders yet. Start Star Citizen once, quit it, then press R.",
    "link.setup": "Check, change, update or remove what Setup put on this PC",
    "link.cards": "Which button does what, to look at or print",
    "left.changed": "{path}: changed since Setup put it there.",
    "left.more": "{count} more files that were changed since Setup put them there.",
    "left.other": "{path}: Setup did not put it there.",
    "left.variable": "The setting SCDASH_LIVE: it holds another value now.",
    "left.data": "{path}: your settings, recordings and the Guide's data.",
    "left.folder": "{path}: there are other files in it.",
    "left.empty": "{path}: it is empty, but something still uses it. Delete it when you like.",
    "remove.busy": "{file} is in use, so I could not delete it. Close SC Dashboard's and SC Guide's windows, then "
                   "press R.",
    # stage 3: the flow's own: the summary of a change, the removal, a dry run, what W6 says of a part left out
    "tool.python": "Python",
    "tool.rust": "Rust",
    "tool.protoc": "Protobuf",
    "tool.cpp": "Microsoft's C++ build tools",
    "W3.in_place": "  - use the program where it is (a Git clone), in {home}",
    "W3.zstandard": "  - add a small Python package, zstandard (about 1 MB, from pypi.org)",
    "W3.cards": "  - make a Start menu shortcut to the button cards",
    "W3.take_away": "  - take away {parts}",
    "W3.desktop_off": "  - take away the Desktop shortcuts",
    "W3.time": "About {minutes} minutes.",
    "step.U1": "Updating the program",
    "step.R": "Taking away what {part} has outside the program's folder",
    "step.R.desktop": "Taking away the Desktop shortcuts",
    "step.R.all": "Taking away everything else on the list",
    "fail.step": "[R]etry, [S]kip this step, [Q]uit",
    "fail.all": "[R]etry, [Q]uit",
    "again.one_home": "The parts are in {home} already. To move them: Remove first, then run Install.cmd from the "
                      "downloaded folder again.",
    "change.none": "Nothing is different, so nothing was changed.",
    "remove.goes": "This is what I will take away:",
    "remove.services": "  - {parts}: stopped, and no longer started at sign-in",
    "remove.program": "  - the program in {home}",
    "remove.rest": "  - the shortcuts, the setting SCDASH_LIVE and the MOZA.xml that Setup made, each only if it is "
                   "still as Setup left it",
    "remove.stays": "This stays:",
    "remove.stays_tool": "  - {tools}: other programs may use it. To remove it: Windows Settings, Apps, Installed apps",
    "remove.stays_tools": "  - {tools}: other programs may use them. To remove them: Windows Settings, Apps, Installed "
                          "apps",
    "remove.stays_game": "  - everything in the game, the bindings it has loaded too (to go back, load the profile "
                         "you saved), and its telemetry option",
    "remove.stays_cockpit": "  - MOZA Cockpit and its settings",
    "remove.stays_clone": "  - every file of your Git clone",
    "remove.data.bridge": "\n  - the telemetry bridge that was built there",
    "remove.data.windows": "\n  - the browser folder of the two windows, {folder}",
    "remove.build": "  - what building the bridge left behind, in your Temp folder and ProgramData",
    "remove.done": "Removed. Setup's logs stay in {folder}",
    "check.head": "What I found:",
    "check.row": "  {label}   {says}",
    "W6.part": "  {part}   {says}",
    "W6.tail_in_place": "To check, change or remove: Start menu, SC MOZA, Setup.",
    "out.bridge": "it needs the bridge, which was not built. To add it later: run Setup, Change",
    "out.failed": "{step} did not work",
    "out.game": "the game was running. Close it and run Setup, Repair",
    "out.foreign": "another MOZA.xml is in the game's folder. To use mine: move that one away, then run Setup, Repair",
    "out.mappings": "MOZA.xml could not be copied to the game's folder",
    "out.other": "one step was skipped (see above)",
    "mappings.none": "The game has not made its folder for profiles yet, so MOZA.xml has no place to go. Start the "
                     "game once, then run Setup, Repair.",
    "S11.setup": "I cannot write to {folder}, where Setup keeps its record. Nothing more was changed.",
    "answers.bad": "I could not use the answers file {file}: {why}. Nothing was changed.",
    # the join of the stages (T1204)
    "Q3.out_ffb": "Then I do not build the bridge, and I leave force feedback out: it cannot work without the bridge.",
    "Q3.out_dashboard": "Then I do not build the bridge now. The dashboard works without ship readings.",
    "S4.tools": "The bridge and its tools need about {need} GB free on {drive}, and there is {free} GB. To add them later: "
                "free some space, then run Setup and choose Change.",
    "ask.quit_half": "Nothing more was changed. To go on from here, double-click Install.cmd again.",
    "W6.bindings.held": "  The bindings     the game has loaded them",
    "dry.start": "This is a dry run: I look for real, and say what I would do instead of doing it.",
    "dry.end": "This was a dry run. Nothing was changed.",
    # the fixes after the review (T1208): Repair and the program's own files, a removal that was cut off
    "again.unfinished_remove": "Taking the program away was not finished on {date}. Go on with it? [Y/n]",
    "step.U2": "Checking the program's own files",
    "W3.files": "  - check the program's own files",
    "repair.lost": "Some of the program's own files are missing or damaged, and I have no good copy of them here. "
                   "Download the ZIP again, extract it and double-click its Install.cmd: say yes when it offers an "
                   "update, or choose Repair.",
    "repair.back": "{path}: put back.",
    "repair.back_more": "{count} more files were put back.",
    "repair.gone": "{path}: missing or damaged.",
    "repair.gone_more": "{count} more files are missing or damaged.",
    "repair.changed": "I left the changed files as they are. To get one back as it was: delete it, then choose Repair "
                      "in a fresh download of this version.",
    "label.program": "The program",
    "out.files": "some of its files are missing or damaged. Download the ZIP again and double-click its Install.cmd",
    # stage 5AB: what S12's {line} says when the program itself gave no usable last line
    "why.ended": "{program} ended with {code}",
    "why.absent": "I still cannot find {program} on this PC",
    "why.busy": "another installation is running on this PC; wait for it to end, then press R",
    "why.policy": "the rules of this PC do not allow it ({program} ended with {code})",
    "why.no_start": "Windows did not start {program}",
    "why.timeout": "it took longer than {minutes} minutes",
    "why.cargo": "cargo is not there, so Rust is missing",
    "why.protoc": "protoc is not there, so Protobuf is missing",
    "why.linker": "there is no linker, so Microsoft's C++ build tools are missing",
    # stage 5C: the parts' own steps, and the rows of the final check
    "why.silent": "it ended with {code} and gave no reason",
    "why.no_answer": "it was started, but it does not answer yet",
    "why.not_written": "{file} could not be written",
    "skip.not_chosen": "not chosen",
    "skip.both_seen": "both MOZA devices were seen on this PC",
    "F3.about": "Starts force feedback for Star Citizen",
    "undo.ffb": "Taking force feedback's service away",
    "undo.dashboard": "Taking SC Dashboard's service away",
    "left.task_other": "The logon task {name}: it starts another copy of this program.",
    "F2.other": "Force feedback already starts at sign-in from another copy of this program, in {folder}. I left that "
                "as it is. To use this copy instead: run \"python ffb\\scffb.py uninstall\" in that folder, then "
                "Setup, Repair.",
    "F2.foreign": "Windows already has a logon task named scffb, and it is not this program's: it starts {program}. I "
                  "left it as it is.",
    "out.ffb_other": "another copy of this program starts it",
    "out.ffb_task": "a logon task of another program has its name",
    "left.link_other": "The Desktop shortcut {name}: it opens another copy of this program, in {folder}.",
    "left.windows": "{path}: another copy of this program uses it for its windows.",
    "label.bridge": "The bridge",
    "label.telemetry": "The game",
    "label.cockpit": "MOZA Cockpit",
    "label.ffb": "Force feedback",
    "label.dashboard": "SC Dashboard",
    "label.dashboard_log": "Dashboard log",
    "label.dashboard_signin": "Dashboard start",
    "label.dashboard_telemetry": "Ship readings",
    "label.dashboard_bridge": "Dashboard bridge",
    "label.guide": "SC Guide",
    "label.bindings": "The bindings",
    "check.bridge.fault": "not as it should be: run Setup, choose Change, and answer Y to the bridge",
    "check.bridge.declined": "not built, as you chose: the dashboard works without ship readings. To add it: run Setup, "
                             "choose Change, and answer Y to the bridge",
    "check.telemetry.unknown": "Game Telemetry: not known, the bridge has to be built to read it",
    "check.telemetry.unread": "Game Telemetry: not known, the game's settings could not be read",
    "check.cockpit": "set as force feedback needs it",
    "check.cockpit.mode": "the force feedback mode is not Integrated or Telemetry: set it to Integrated",
    "check.cockpit.work_mode": "the work mode is not force feedback: set it to force feedback",
    "check.cockpit.ffb_on": "force feedback is off: switch it on",
    "check.cockpit.spring": "Spring is at zero: set it above zero",
    "check.cockpit.unread": "not every setting of the base could be read",
    "check.cockpit.closed": "not running: start it, then check again",
    "check.cockpit.no_base": "the base did not answer: switch it on, see that MOZA Cockpit lists it, then check again",
    "check.dashboard": "running: {address}",
    "check.dashboard.no": "not running: run Setup, Repair",
    "check.dashboard.no_signin": "not set to start at sign-in: run Setup, Repair",
    "check.dashboard.by_hand": "not at sign-in, as you chose",
    "check.dashboard.signin": "by itself when you sign in to Windows",
    "check.dashboard.log": "reads {file}",
    "check.dashboard.waiting": "waiting for the game",
    "check.guide": "current",
    "check.guide.newer": "made by an older version of this program: run Setup, Repair",
    "check.guide.no": "not built, or not whole: run Setup, Repair",
    "check.profile.missing": "MOZA.xml is not in the game's folder: run Setup, Repair",
    "check.profile.changed": "the MOZA.xml in the game's folder is another one, or was changed since. To use mine: "
                             "move it away, then run Setup, Repair",
    # the force feedback guide's table "When you feel nothing", a row each: what it means, then what to do
    "ffb.none": "It is not started. Run Setup, Repair: that starts it.",
    "ffb.none.by_hand": "It is not started. Start it from the Start menu: SC MOZA, Start force feedback.",
    "ffb.idle": "The game is not running. Start the game.",
    "ffb.stream.other": "No telemetry from the game: {why}. Its guide says more: ffb/README.md.",
    "ffb.no_bridge": "The bridge is not built, failed its check, or keeps exiting. Run Setup, choose Change, and "
                     "answer Y to the bridge.",
    "ffb.no_game_folder": "The game's folder was not found. Run Setup, Repair: that tells it where the game is.",
    "ffb.off_in_game": "Game Telemetry is off. In the game: Options, then \"Comms, FOIP, VR & Head Tracking\", set "
                       "Game Telemetry to Yes.",
    "ffb.refused": "The game refused the passphrase, or none was found. Check that Game Telemetry is on, then "
                   "restart the game. If it stays, set it to No and back to Yes.",
    "ffb.stream": "Nothing is sent yet, which is normal in the menus. Wait until you are in the game world.",
    "ffb.rig": "Windows' game controllers could not be read. It tries again every ten seconds. If it stays, restart "
               "the PC.",
    "ffb.cockpit": "MOZA's device service is not running. Start MOZA Cockpit.",
    "ffb.base": "MOZA's SDK lists no flight base, or it could not be opened. Check the base in MOZA Cockpit, and that "
                "no other force feedback program holds it.",
    "ffb.base_mode": "The base takes no effects in this mode. In MOZA Cockpit set it to Integrated, with force "
                     "feedback on.",
    "ffb.sdk_file": "ffb/sdk/MOZA_SDK.dll is missing. In the program's folder run: python ffb/scffb.py sdk fetch",
    "ffb.seat": "You are not in a ship's pilot or crew seat. Take a seat.",
    "ffb.front": "Another window has the focus. Click the game.",
    "ffb.no_data": "The telemetry has stopped. Usually passes. If not, restart the game.",
    "ffb.active": "Effects may play now. If you feel nothing, turn the overall strength up. In the program's folder run: "
                  "python ffb/scffb.py set master 100 (0 to 100; 100 is the full size). Then check that the effect "
                  "itself is on: ffb/README.md, \"On, off and strength\".",
    "ffb.off": "You switched it off. In the program's folder run: python ffb/scffb.py set enabled true",
    "ffb.off_unread": "Its settings file cannot be read, so it stays off. In the program's folder delete "
                      "ffb/data/settings.json: the default settings come back, switched on.",
    "ffb.fault": "It stopped itself. In the program's folder run: python ffb/scffb.py set enabled false, wait a few "
                 "seconds, then the same with true.",
    "ffb.fault_file": "It stopped itself. In the program's folder run: python ffb/scffb.py sdk fetch, then set enabled "
                      "false, wait a few seconds, then set enabled true.",
    "ffb.unknown": "It answers \"{words}\", which this Setup does not know. Its guide: ffb/README.md.",
}

# The plan asks for these without giving their words (told to the lead on Dec 28, 2026).
NOT_IN_PLAN = frozenset((
    "W2.windows.no", "W2.powershell", "W2.powershell.no", "W2.winget", "W2.winget.no", "W2.python.no",
    "W2.zstandard", "W2.zstandard.own", "W2.zstandard.no", "W2.pillow", "W2.pillow.no", "W2.game.no",
    "W2.browser.no", "W2.disk.no", "W2.rust", "W2.rust.old", "W2.rust.no", "W2.protoc", "W2.protoc.no", "W2.cpp",
    "W2.cpp.no", "W2.bridge", "W2.bridge.no", "W2.bridge.fault", "W2.cockpit", "W2.cockpit.no",
    "W2.smart_app_control", "W2.smart_app_control.no", "W2.game_closed", "W2.game_closed.one",
    "W2.game_closed.unknown", "W2.mappings",
    "Q1.no_ab6_4", "Q3.two", "Q3.one", "Q3.none", "Q3.total_small", "Q3.total_none",
    "W3.bridge", "W3.ffb", "W5.two", "W5.head_one", "W5.joystick_yours",
    "W6.ffb.cockpit", "W6.ffb.ready", "W6.left_out", "W6.window_later",
    "step.H1", "step.H2", "step.H3", "step.B1", "step.B2", "step.B3", "step.F1", "step.F2", "step.F3", "step.D1",
    "step.D2", "step.D3", "step.D4", "step.G1", "step.G2", "step.G3", "step.M1", "step.M2", "step.Z1", "step.Z2",
    "W0.rust", "W0.protoc", "W0.cpp", "old_python", "not_built",
    # stage 4
    "home.same", "home.taken", "again.not_newer", "again.cut_off", "M1.no_folder", "link.setup", "link.cards",
    "left.changed", "left.more", "left.other", "left.variable", "left.data", "left.folder", "left.empty",
    "remove.busy",
    # stage 3
    "tool.python", "tool.rust", "tool.protoc", "tool.cpp", "W3.in_place", "W3.zstandard", "W3.cards", "W3.take_away",
    "W3.desktop_off", "W3.time", "step.U1", "step.R", "step.R.desktop", "step.R.all", "fail.step", "fail.all",
    "again.one_home", "change.none", "remove.goes", "remove.services", "remove.program",
    "remove.rest", "remove.stays", "remove.stays_tools", "remove.stays_game", "remove.stays_cockpit",
    "remove.stays_clone", "remove.stays_tool", "remove.done", "check.head", "check.row", "W6.part",
    "W6.tail_in_place", "out.bridge", "out.failed", "out.game", "out.foreign", "out.mappings",
    "out.other", "mappings.none", "S11.setup", "answers.bad", "dry.start", "dry.end",
    # the join of the stages
    "Q3.out_ffb", "Q3.out_dashboard", "S4.tools", "ask.quit_half", "W6.bindings.held",
    # the fixes after the review
    "remove.data", "again.unfinished_remove", "step.U2", "W3.files", "repair.lost", "repair.back", "repair.back_more", "repair.gone",
    "repair.gone_more", "repair.changed", "label.program", "out.files", "remove.data.bridge", "remove.data.windows",
    "remove.build",
    # stage 5AB
    "why.ended", "why.absent", "why.busy", "why.policy", "why.no_start", "why.timeout", "why.cargo", "why.protoc",
    "why.linker",
    # stage 5C
    "why.silent", "why.no_answer", "why.not_written", "skip.not_chosen", "skip.both_seen", "F3.about", "undo.ffb",
    "undo.dashboard", "left.task_other", "label.bridge", "label.telemetry", "label.cockpit", "label.ffb",
    "label.dashboard", "label.dashboard_log", "label.dashboard_signin", "label.dashboard_telemetry",
    "label.dashboard_bridge", "label.guide", "label.bindings", "check.bridge.fault", "check.telemetry.unknown",
    "check.telemetry.unread",
    "check.cockpit", "check.cockpit.mode", "check.cockpit.work_mode", "check.cockpit.ffb_on", "check.cockpit.spring",
    "check.cockpit.unread", "check.cockpit.closed", "check.cockpit.no_base", "check.dashboard", "check.dashboard.no",
    "check.dashboard.no_signin", "check.dashboard.by_hand", "check.dashboard.signin", "check.dashboard.log",
    "check.dashboard.waiting", "check.guide", "check.guide.newer", "check.guide.no",
    "check.profile.missing", "check.profile.changed", "ffb.none", "ffb.none.by_hand", "ffb.idle", "ffb.stream.other",
    "ffb.no_bridge", "ffb.no_game_folder", "ffb.off_in_game", "ffb.refused", "ffb.stream", "ffb.rig", "ffb.cockpit",
    "ffb.base", "ffb.base_mode", "ffb.sdk_file", "ffb.seat", "ffb.front", "ffb.no_data", "ffb.active", "ffb.off",
    "ffb.off_unread", "check.bridge.declined",
    "ffb.fault", "ffb.fault_file", "ffb.unknown",
    "F2.other", "F2.foreign", "out.ffb_other", "out.ffb_task", "left.link_other", "left.windows",
))

FIELD = re.compile(r"\{(\w+)\}")
PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|%\w+%)")
MARKER = re.compile(r"^ *(?:\[.\] |- |\d\. |[A-Z]  )?")
GAP = re.compile(r"\S {3,}(?=\S)")


def fields_of(text_id):
    return set(FIELD.findall(TEXTS[text_id]))


def render(text_id, **fields):
    """The text with its fields filled in, its lines at most 78 characters. Raises WrongFields, and KeyError
    for an id that is not there."""
    text, wanted = TEXTS[text_id], fields_of(text_id)
    given = {name for name, value in fields.items() if value is not None}
    if given != wanted:
        raise WrongFields("%s: missing %s, not known %s" % (text_id, sorted(wanted - given) or "none",
                                                            sorted(set(fields) - wanted) or "none"))
    filled = FIELD.sub(lambda m: _value(fields[m.group(1)]), text)
    return "\n".join(line for one in filled.split("\n") for line in _lines(one)).replace(NB, " ")


def _value(value):
    value = str(value)
    return value.replace(" ", NB) if PATH.match(value) else value


def _lines(line):
    """One line of a text as the lines shown: a table's row laid out, a long line broken."""
    if "\t" in line:
        left, right = line.split("\t")
        gap = max(2, min(COLUMN - 2 - len(left), WIDTH - 2 - len(left) - len(right)))
        line = "  " + left + " " * gap + right
    line = line.rstrip()
    gaps = [m.end() for m in GAP.finditer(line) if m.end() <= COLUMN]
    hang = " " * (gaps[-1] if gaps else MARKER.match(line).end())
    start, out = len(MARKER.match(line).group()), []
    while len(line) > WIDTH:
        cut = line.rfind(" ", start + 1, WIDTH + 1)
        if cut < 0 or not line[start:cut].strip():
            cut = line.find(" ", max(WIDTH, start + 1))
            if cut < 0:
                break
        out.append(line[:cut].rstrip())
        line, start = hang + line[cut:].lstrip(), len(hang)
    return out + [line]


def short_path(path, width):
    """`C:\\...\\LIVE` for a path that is longer than `width`: its start and its last folder."""
    parts = [p for p in re.split(r"[\\/]+", path) if p]
    return path if len(path) <= width or len(parts) < 3 else "%s\\...\\%s" % (parts[0], parts[-1])


def places_list(places):
    """Q2's lines: [(channel, path)] numbered from 1."""
    wide = max(len(channel) for channel, _ in places)
    return "\n".join("  %d. %s   %s" % (n, channel.ljust(wide), path.replace(" ", NB))
                     for n, (channel, path) in enumerate(places, 1))


def bridge_question(missing, disk, minutes, ffb):
    """Q3 for the tools that are missing (of `rust`, `protoc`, `cpp`), with their totals; `ffb` when force
    feedback is one of the chosen parts."""
    missing = [tool for tool in ("rust", "protoc", "cpp") if tool in missing]
    lines = [render("Q3.head", tools=TEXTS["Q3." + ("none", "one", "two", "three")[len(missing)]])]
    lines += [render("Q3." + tool) for tool in missing]
    if not missing:
        lines.append(render("Q3.total_none"))
    else:
        lines.append(render("Q3.total" if "cpp" in missing else "Q3.total_small", disk=disk, minutes=minutes))
    lines += [render("Q3.yes"), render("Q3.no", without=TEXTS["Q3.without_ffb" if ffb else "Q3.without_dashboard"]),
              render("Q3.default", default="Y" if ffb else "N")]
    return "\n".join(lines)
