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
    "Q1.no_ab6": "needs a MOZA AB6: none was seen on this PC",
    "Q1.no_mtq": "for the MHG + AB6 + MTQ: no MTQ was seen on this PC",
    "Q1.no_ab6_4": "for the MHG + AB6 + MTQ: no AB6 was seen on this PC",
    "Q1.anyway1": "No AB6 was seen. It may play on another MOZA flight base; that is not tested, and it does "
                  "nothing on other makers' bases.",
    "Q1.anyway4": "On other hardware the game will not load this profile cleanly: it names these devices by "
                  "their ids. I will still copy it for you to read or change.",

    "Q2": """\
I found Star Citizen in more than one place:
{places}
Which one do you play? The parts follow that one.
[1]""",
    "Q2.none": "I could not find Star Citizen. Type the path of its LIVE folder (it holds Data.p4k and Game.log), "
               "or press Enter to leave out the parts that need it.",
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
    "Q3.rust": "  Rust                         about 1 GB    no administrator rights",
    "Q3.protoc": "  Protobuf (protoc)            about 10 MB   no administrator rights",
    "Q3.cpp": """\
  Microsoft's C++ build tools  about 3.5 GB  Windows will ask "Do you want to
                               allow this app to make changes?": that is
                               Microsoft's installer. Only the two pieces Rust
                               needs are installed, not Visual Studio.""",
    "Q3.total": "Together: about {disk} of disk and {minutes} minutes, most of it Microsoft's download. The game "
                "may run during the downloads; it must be closed for the build itself, the last 5 minutes or so. "
                "By going on you accept each maker's license terms (Microsoft's: "
                "https://visualstudio.microsoft.com/license-terms/).",
    "Q3.total_small": "Together: about {disk} of disk and {minutes} minutes. The game may run during the "
                      "downloads; it must be closed for the build itself, the last 5 minutes or so. By going on "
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
 [{mark}] In the game: Options, then Comms, FOIP, VR & Head Tracking, set
     Game Telemetry to Yes. Leave Game Telemetry Actions off. Then quit.""",
    "W5.cockpit": """\
 [{mark}] In MOZA Cockpit: on the AB6, force feedback mode Integrated, force
     feedback on, Spring above zero. Leave Cockpit running when you fly.""",
    "W5.bindings": """\
 [{mark}] In the game: save your present bindings under a name of their own first.
     Then Options, Keybindings, Control Profiles, Load, pick MOZA, and set the
     GamePad row to "1: N/A" (that is your controller).""",
    "W5.joystick": """\
 [{mark}] SC Dashboard's launch check expects my two MOZA devices. I turned it off
     for you. To have it check your own stick: see the dashboard's guide,
     "The joystick check".""",
    "W5.joystick_yours": """\
 [{mark}] SC Dashboard's launch check expects my two MOZA devices. You have
     settings of your own there, so I left them alone. To turn the check off,
     or to have it check your own stick: see the dashboard's guide,
     "The joystick check".""",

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
    "W6.tail": """\
You can delete the folder you downloaded. To check, change, update or remove:
Start menu, SC MOZA, Setup.""",
    "W6.paths": "Guides: {home}\\README.md     Log: {log}",
    "W6.close": "Press Enter to close.",

    # -- running it again ----------------------------------------------------------------------
    "R1": """\
Installed: {parts}  ({date}, in {home})
  1. Check that everything works
  2. Change: add or remove a part, sign-in start, shortcuts, build the bridge
  3. Repair: set the installed parts up again
  4. Remove
[1]""",
    "again.unfinished": "Setup was not finished on {date}. Go on from there? [Y/n]",
    "again.newer": "This copy is newer ({new}) than the installed one ({old}). Update? [Y/n]",
    "again.kept_yours": "You changed {name}: I kept yours; the new one is {name}.new",
    "again.clone": "This is a Git clone: update it with git pull, then run Setup again.",
    "again.foreign_profile": "A MOZA.xml that is not this one is already in the game's folder. I left it alone. "
                             "Yours to decide: move it away and run Setup again, or keep it.",
    "remove.ask": "Remove these? [y/N]",
    "remove.data": "Your settings, recordings and the Guide's data ({size}) are in {home}. Keep them? [K/d]",

    "check.bridge": "built",
    "check.bridge.no": "not built: run Setup, Change, Build the bridge",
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
          "'App Installer', and run this again; or install {program} yourself from {address} and run this again.",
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
    "not_built": "not built yet",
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
