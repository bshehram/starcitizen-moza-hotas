# `dashboard/`

A small local dashboard for a second monitor: it reads Star Citizen's own log file while the game
runs and shows the current location, the next step of the plan, the numbers needed for the job in
hand, timers and alerts. It reads the game's files and, when the game has switched it on, the
game's own local data stream on this PC (127.0.0.1); it only asks the game for those readings and
changes nothing in it. `"telemetry": {"enabled": false}` in `data/config.json` leaves the stream
alone.

**What exists now: every part of the plan is built.** The log reader, the background service, the
page with its views and the rig reference, the dashboard's own window, starting by itself at
sign-in, the readings from the game's telemetry stream, the settings pop-up and the Claude
terminal. The full test session with the game was flown on December 2, 2026: the dashboard's
window took the foreground for under a second as it opened, and the game took it back in the same
second and kept it (nothing noticed at launch; a focus log shows it), most of the ship band's readings matched the cockpit (the
quantum fuel row never showed), and the MTQ's toggle A worked. A few checks are still to come in
later sessions, and the changes asked for after it are being designed. The log reader prints a short, readable
account of a session in your local time: the joystick check (are both the AB6 base and the MTQ
throttle connected? a different order in the list is only a note), where you went, ships, quantum
jumps, contracts, refinery orders, trades, deaths, and how the session ended. The service follows
the game's log while you play, works out which view fits the moment, the alerts and timers, and
what your plan file says, and serves the page at http://127.0.0.1:47826/. `open` shows that page in
a window of its own (see "The dashboard's own window" below); any browser tab at that address
works too. The service can also open the window by itself when the game starts and close it a few
minutes after the game exits (off until you switch it on: "The window with the game" below), and
the service can start by itself when you sign in to Windows ("Starting by itself at sign-in"
below).

**What the page shows.** Across the top, the status strip: the time, the game's state, the joystick
check as a clear pass or fail, the session's length, where you are and your ship. Under it, one
view at a time, chosen by the dashboard from what the game's log says and from the plan: Preflight
at the main menu (red when the stick base or the throttle is missing), Travel during a quantum
jump, Mining, Salvage, Combat, Cargo or Mission by the contract, the run's leg or the ship,
Refinery and Selling at the plan's places, Now otherwise, and Idle when no game runs. Alerts run
across the top of the view (at most three, the rest counted on one line); timers are inside the
views; the latest events are at the bottom. Mining and Salvage also list every scan reading the
place can give, from the game's own records, sorted so a number on the scanner can be looked up
at a glance: on Mining each ore's rocks at each cluster size, with your targets and anything
within 1% of them marked; on Salvage the hull pieces, scrap fields and derelicts. The dashboard
cannot read the scanner itself. With the game's telemetry stream on (step 9 of the set-up list
below), a band under the strip shows the ship's readings while you sit in a seat, and the strip
your aUEC balance. With the Claude terminal on, its panel takes a column at the right (a band at
the bottom in portrait).

**With the mouse, at the desk.** The cells at the right end of the status strip: *Live* (the
dashboard chooses), the menu button, and *Rig reference*. The menu picks a view by hand (it stays
until the situation changes, or until *Back to Live*), and adds or removes a quick timer (type a
name if you like, then a duration). A click the service could not take is said at the bottom
right. Nothing needs the keyboard, and the page never takes focus by itself.

**Rig reference.** *Rig reference* opens the MOZA stick and throttle: eight pages (grip front, grip
side, base; keypad, dials, levers, right module, left module) and Find. Each page is the
manufacturer's diagram, its buttons numbered, beside the list of what each control does. Point at
a row to see its button ringed on the diagram, or the other way round; click either to see the
control's job in every mode. The mode filter (All, Flight, Mining, Salvage) opens on the mode the
dashboard thinks you are in: under Mining or Salvage the controls that change job are cyan and the
ones that do nothing there are gray. Find lists every control; type a button number or a word to
narrow it. Its second list, *Actions*, has every action the game lists, bound on the rig or not,
with the game's label, its default and, when the rig binds it, the control that carries it: the service checks it against
the installed game's own files each time it starts (that needs the packages of step 1 of the
set-up list below). The reference stays open until you click *Live*.

Run these from the repo's root folder (Python 3; the set-up list at the end says what to install):

```sh
python dashboard/scdash.py timeline                           # the current Game.log
python dashboard/scdash.py timeline "26 Nov 26 (15 11 12)"    # a session, by part of its name (the current one too)
python dashboard/scdash.py timeline --list --since 2026-11-26 # the sessions since a date
python dashboard/scdash.py timeline --json                    # the same as data
python dashboard/tests/run_parallel.py                        # the tests, several at once (about four minutes)
python -m unittest discover -s dashboard/tests                # the same, one at a time (over half an hour)
```

The service:

```sh
python dashboard/scdash.py start      # starts it in the background (no window) and waits until it answers
python dashboard/scdash.py status     # is it running, is the game seen, its memory and CPU, the view and the plan
python dashboard/scdash.py stop       # stops it; it stays stopped until the next `start`
python dashboard/scdash.py run        # the same in the foreground, until Ctrl+C
python dashboard/scdash.py replay "26 Nov 26 (15 11 12)"   # a past session, at speed, on port 47827
python dashboard/scdash.py replay "26 Nov 26 (15 11 12)" --plan dashboard/plan.example.json   # with a plan
```

A replay never reads your own plan: it has none unless `--plan` names a file, which it copies into
its own temporary folder.

Repeating a command is safe: a second `start` finds the running one, a second `stop` says it is not
running. With no game running it only looks for the game every 10 seconds. It reads the game's
files, and connects to the game's own telemetry stream on 127.0.0.1 when the game's log announces
it in that session, only to the port the log names and only while the game runs (see step 9 of the
set-up list below; `telemetry.enabled` switches it off). It listens on this PC alone (127.0.0.1),
and runs below normal priority. To change a setting
(the port, for example), copy `config.example.json` to `data/config.json` and edit that copy; every
setting is explained in the example. A `config.json` saved with a byte-order mark (as Windows
PowerShell 5.1 saves) is read like any other.

## Starting by itself at sign-in

```sh
python dashboard/scdash.py install           # the service starts when you sign in to Windows
python dashboard/scdash.py install --print   # shows what it would register, and changes nothing
python dashboard/scdash.py uninstall         # takes it away again
```

`install` registers one task in the Windows Task Scheduler, called **SC Dashboard**. It runs the
service (with `pythonw`, so no window) each time you sign in, as you and with your ordinary
rights, and looks again every five minutes: if the service has stopped or crashed, it starts it
again; if it is running, the extra start exits at once. The five-minute look begins at your next
sign-in. A `stop` stays stopped: the five-minute look sees the stop marker and does nothing, until
you `start` again. With the task installed, `start` and `open` ask the scheduler to start the
service, so the scheduler always knows the copy that runs.

`install` reads the task back from the scheduler and checks every setting. If the scheduler will
not take the task without administrator rights, `install` puts a shortcut in your Startup folder
instead and says so: that starts the service at sign-in, but has no five-minute look. It never
asks for administrator rights. Running `install` again replaces the task (a task of the same name
that is not this dashboard's is left alone, and `install` says so); `uninstall` removes the
task (or the shortcut) and the record of it in `data/task.json`, and leaves a running service
running (`stop` stops it). `status` has an "Autostart" line, which says when the task points at a
Python that is no longer there (after a Python upgrade that moved it): run `install` again then.

## The base color

The page takes its colors from one setting, `theme.base` in `data/config.json`: red, green and
blue, each 0 to 255, written the way MOZA Cockpit shows an LED color. `"0,0,255"`, the default,
is the blue of the rig's lights; `"0,255,0"` is green. Only the color's hue and saturation are
used: how light each part of the page is stays as designed, so every text keeps its contrast,
and red, amber and green keep their meanings under every base. A base with no color (white, any
gray, black) gives a gray page with the look's own accent. `"rgb(0, 255, 0)"`, `"#00FF00"` and
`[0, 255, 0]` are accepted too; anything else is refused with a note in `data/service.log`, and
the page takes the default.

```json
"theme": { "base": "0,255,0" }
```

**Dark, light or system.** A second key beside it, `theme.appearance`, picks the look: `"dark"`
(the default, the page as it has always been), `"light"` (a light page: the same layout and the
same contrast between every pair of colors, the ground light and the text dark), or `"system"`,
which follows the browser's light or dark setting, and so Windows' app mode in the dashboard's own
window. Alerts, the failed preflight and the "no connection" banner look the same in every look:
red, amber and green on their own dark fills. On the light page the small status marks (the
joystick check's PASS, a red line in the event list, a gain or a loss) take a deeper shade of the
same color, so they can be read on a light ground. A word other than these three is refused with a
note, and the page takes the dark look; a refused `base` leaves the appearance as it is, and the other way
round.

```json
"theme": { "base": "0,255,0", "appearance": "light" }
```

The light look needs Microsoft Edge or Google Chrome 123 or later (Firefox 120, Safari 17.5): an
older browser cannot read the stylesheet's two-look colors (current versions are far newer).

Unlike the other settings, these two are picked up while the service runs: an open page recolors
itself, with no reload, within a second or two while the game runs and within about ten seconds
when it does not. `start --base 0,255,0` (and `run`, `replay`) uses a color for that run alone, and
the file's base color is then not read (its appearance still is). While the service already runs,
`start --base` starts nothing and says the color was not applied: stop the service first. `status`
shows the base in use, where it came from, and the appearance.

## Landscape or portrait

The page has a landscape and a portrait layout. By default it takes the one that fits the shape of
its window. `page.orientation` in `data/config.json` can choose one instead: `"auto"` (the
default, follow the window), `"landscape"` or `"portrait"`.

```json
"page": { "orientation": "portrait" }
```

In a window of that shape the page fills it as usual. In a window of the other shape (portrait in a
landscape window) the page is drawn as it would be on the side monitor turned that way, 1080 x 1920
or 1920 x 1080, made smaller to fit and centered, with a note beside it giving the layout and the
size: a portrait page in a 1920 x 1080 window is drawn at 56 %. Its text is then smaller than the
page's usual 18-pixel minimum. The picture is never turned on its side: for a monitor stood on end,
turn the display in Windows' display settings, and the page follows the window by itself. A word
other than these three is refused with a note in `data/service.log`, and the page follows the
window.

Like the theme, it is picked up while the service runs: every open page changes its layout with no
reload, within a second or two while the game runs and within about ten seconds when it does not.
`status` prints it on its `Layout` line.

## The settings pop-up

The gear at the end of the status strip (and the Settings button of the note beside a layout
drawn smaller) opens a pop-up with the three settings above: the base color (type it and press
Apply or Enter), Dark, Light or System, and Follow the window, Landscape or Portrait; and a fourth,
the Claude terminal Off or On ("The Claude terminal", below). Each choice
goes to the dashboard service, which writes that one key into `data/config.json` (making the file
if there is none) and reads it back; every open dashboard window then follows. Nothing on the page
changes until the service has it, and a choice it refuses is put back, with the reason under it.

The service writes the whole file again: every value, every comment key and the order of the keys
stay, but blank lines go, a group written on one line is spread over several, and a number may come
back spelled another way (`1.50` as `1.5`). A file it cannot write back exactly is left alone, and
the pop-up says why: one that is empty or not JSON, holds a key written twice or a `NaN`, has
`"theme"` as something other than a group, or is over 1 MB, or would be once written out again
(the indent makes a file written on one line larger). Fix or remove it, then try again. A service
started with `--base` keeps its base color fixed, and the pop-up says so; the others still change.

One choice goes out at a time: a click on another setting while one is on its way is not sent, and
the pop-up says so under it. A refusal that arrives after the pop-up was closed is said at the
bottom right of the page. If you save `config.json` in an editor in the same few milliseconds as a
click in the pop-up, your save can be replaced by the service's copy with the one setting changed;
a save made a moment apart from a click is never lost.

## The dashboard's own window

```sh
python dashboard/scdash.py open              # starts the service if needed, then opens the window
python dashboard/scdash.py open --portrait   # the same, shaped for a monitor stood on its end
python dashboard/scdash.py open --landscape  # the same, shaped for a monitor lying flat
python dashboard/scdash.py shortcut          # writes dashboard/SC Dashboard.lnk, which runs `open`
python dashboard/scdash.py shortcut --desktop   # ... and puts a copy on your Desktop
```

`open` shows the page in Microsoft Edge's app mode (Google Chrome if Edge is missing): a window
with no tabs, address bar or toolbar, and its own button on the taskbar. If the service is not
running, `open` starts it first, as `start` does (it also clears a stop marker). If the window is
already open, it says so and opens nothing; a page open in an ordinary browser tab does not count,
so the window still opens beside it.

- **With one screen**, the window opens in the middle of
  the main screen, sized so the page gets 1920x1080, the side monitor's own size, or as much as
  the screen has room for. Move it and resize it as you like. With the layout set to Landscape or
  Portrait (see *Landscape or portrait* above, or the settings pop-up), the window takes that
  shape, so the page fills it at full size: 1080x1920 for Portrait. `--portrait` (1080x1920) and
  `--landscape` (1920x1080) shape the window whatever the layout says; when that is the other
  shape, `open` says the page is drawn smaller in it, and how much (in a message box when it runs
  without a console, as from a shortcut you gave the flag; the usual shortcut passes none). On a
  screen with no room for the layout's shape (Portrait on a 1920x1080 screen) the window is as
  large as fits, the page is drawn smaller in it, and `open` prints that with no message box: the
  page shows its own note. With "Follow the window" the window is 1920x1080 unless `--portrait`
  is given, as before.
- **With a second screen connected**, it fills that screen, in whichever way the screen stands
  (F11 leaves full screen, Alt+F4 closes the window), whatever the layout says: the layout only
  picks how the page is drawn there, and "Follow the window" is the one that fits the screen.
  `--portrait` and `--landscape` mean nothing there. `--main` keeps it a window on the main
  screen instead, shaped as with one screen. It was tried on 2026-11-30 with the side monitor standing in portrait: the
  window filled it and the page got the whole 1080x1920. Landscape, and turning the monitor
  while the window is open, have not been tried yet. If the dashboard's browser was already
  running, the new window opens where that browser puts it, and `open` says so: close the
  dashboard window and open it again to move it.
- **Another browser:** `--browser chrome.exe` (or the full path to the program), or set it once
  in `data/config.json` under `"window"` (see `config.example.json`); `--browser` wins over the
  setting. It has to be a Chromium browser. A name without a folder is looked up where Windows
  records installed programs and then in the folders of your PATH, never in the current folder,
  and a drive letter with no folder after it (`C:chrome.exe`) is not taken either; a batch file (`.bat`, `.cmd`) is refused when one of its arguments holds a character the command
  prompt would read as a command (`& | < > ^ %` or `"`).
- **Two `open` at once** (a double click on the shortcut) open one window: the second waits for
  the first and then finds the window open. If the window's browser is running but its page is
  not connected yet (it is still loading, or the service has just restarted), `open` waits about
  ten seconds for the page before it opens another.

**The shortcut, for the taskbar.** `shortcut` writes `dashboard/SC Dashboard.lnk`. It runs `open`
through `pythonw`, so no console window appears; if something goes wrong (no browser, the
service will not start) you get a message box, and the problem is also written to
`data/service.log`. To pin it to the taskbar, right-click the shortcut, choose **Show more
options**, then **Pin to taskbar** (the same menu has **Pin to Start**); dragging it onto the
taskbar works too. The window then gets a taskbar button of its own while it is open. A shortcut
holds the full paths of Python and of this folder, so it is never committed (`*.lnk` is in the
repo's `.gitignore`): make it again with `shortcut` after Python or the repo moves. Its icon is
`scdash.ico`, made by `make_icon.py` (needs Pillow).

**The window's browser profile.** The window runs from a browser profile of its own, in
`%LOCALAPPDATA%\scdash\browser`, outside this repo and the game folder: it holds the window's own
cache and remembers where you put the window, and nothing in it is shared with your everyday
browser. It is started with the options that stop a new profile from going online by itself
(updates, sync, first-run pages). To remove it, close the dashboard window and delete the folder,
for example in PowerShell:

```powershell
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\scdash\browser"
```

The next `open` makes a fresh one. A `"profile"` setting must be a full path outside this repo
and the game folder, and not your browser's own profile (the `User Data` folder of Edge, Chrome,
Brave, Vivaldi or Chromium, or any `User Data` folder a Chromium browser has used): anything else
is refused with a message that names the setting. The window's browser starts below normal
priority, so it gives way to the game, as the service does (the browser sets the priority of the
helper processes it starts itself).

## The window with the game

Settings in `data/config.json`, under `"window"`, make the service follow the game:

- `"with_game"`: `"off"` (the default: only `open` and the shortcut open the window), `"side"`
  (open it when the game starts, but only on a second screen of the side monitor's size,
  1920x1080 either way up, beside the main one; with any other screens it opens nothing, so it
  never goes full screen over the game) or `"always"` (with one screen too, on the main screen,
  shaped by the layout setting as `open` shapes it).
  The service does nothing to bring the window to the front. At the launch of December 2 the
  window held the foreground for under a second as it opened, then the game took it back and
  kept it, and the user noticed nothing; whether the stick and throttle still reach the game
  while another window has the keyboard has not been tried yet.
- Only a game start the service sees opens the window. A service that starts while the game is
  already running (after a restart) opens nothing by itself: open the window with the shortcut
  then.
- `"close_after_game_minutes"`: how long after the game exits the service asks the window to
  close, as Alt+F4 would (default 5; 0 never). If the game starts again in the meantime, the
  window stays. Only a window the service opened itself is closed: one you opened with `open` or
  the shortcut, or one the service found already open, is left alone. Nothing is ever forced
  shut.
- `"close_with_launcher"`: `true` also asks the window the service opened to close when the RSI
  Launcher exits: once per exit, 5 to 10 seconds after its last process has gone (a launcher that
  restarts within 5 seconds is ignored, and one that comes back undoes its exit). If the game
  is still running then, nothing happens until the game exits, and the window closes at once
  instead of after the delay above. A launcher that only hides in the tray is still running.
  `false` (the default) never looks for it. `"launcher_process"` names its program
  (`"RSI Launcher.exe"`).

The service reads them when it starts, so run `stop` and `start` after a change. `status` shows
a "Window" line with what it decided last.

## The Claude terminal

The terminal region beside the views (below them in portrait) can run Claude Code in the repo's
folder, with the dashboard's own brief (`prompts/SCBOT-DASHBOARD.md`). It is **off** until you turn
it on: **Claude terminal** in the settings pop-up (the gear at the end of the status strip), Off or
On. It needs Claude Code itself, installed with
`winget install --id Anthropic.ClaudeCode -e --source winget --scope user` and signed in once
(step 10 of the set-up list below).

- **Turning it on or off** works at once, with no restart and nothing asked first, from the
  dashboard's window or from any browser tab showing the dashboard. Every open dashboard page then
  reloads itself (the pop-up closes with it). On: Claude starts in the dashboard's window with a new
  conversation. Off: Claude ends at once, and the views take the terminal's room. Its conversation
  is expected to stay in Claude Code's own `/resume` list, as after closing the window (not yet seen
  in use). The help line under the switch says this before you click.
- **By hand**, the switch is `"terminal": {"enabled": true}` (or `false`) in `data/config.json`,
  taken while the service runs (within about ten seconds, or a second or two while the game runs).
  Only `true` turns it on: any other value is off, and the service's log says why. The terminal's
  other settings (the program, its arguments, the brief) are still read when the service starts,
  so change those with `stop` and `start`. A window opened before this switch existed needs closing
  and opening again with the shortcut, once.
- **Only in the dashboard's own window** (the one the shortcut opens, or the one that opens with the
  game). A plain browser tab still shows every view, and its terminal region says where the
  terminal runs. If the window itself says that, close it and open it again with the shortcut.
- **The keyboard.** The bar says where your keys go: "Typing here", "Click to type", or "Alt+Tab
  here to type". The dashboard never takes the focus by itself. While the window has the keyboard,
  the game is running and you are in a ship, the bar also says "Keyboard is here, not in the
  game". Whether the game still reads the stick and throttle then is something to try once on the
  ground; if it does, `"caution": false` in the same `terminal` block hides that line.
- **Keys** work as in a normal terminal, with a few exceptions. Shift+Enter makes a new line, Ctrl+C
  copies when text is selected (otherwise it interrupts), Ctrl+V pastes, and F11 is the window's full
  screen. Ctrl+W, Ctrl+N and Ctrl+T belong to the browser, not to Claude: Ctrl+W (deleting a word in
  many terminals) closes the window, and Claude ends a minute later. Links in Claude's output are
  not opened by a click. Selecting
  with the mouse works when the page is shown at full size. In a layout forced on a window of the
  other shape, or in a 4K browser tab, it is switched off, because it would select the wrong text there.
- **When Claude is not running** the last screen stays, dimmed, with what happened and what you
  can do, each choice a button and a key: start it, continue the last conversation, or start a new
  one after the service restarted. The small "End" button in the bar ends a Claude that no longer
  answers its own keys.
- The panel is drawn by **xterm.js** 6.0.0 and its fit add-on 0.11.0, kept unchanged in
  `web/vendor/xterm/` with their MIT licenses (`THIRD_PARTY_NOTICES`). Nothing is fetched from the
  internet.

## Setting up on a fresh Windows install

Everything the dashboard needs or changes outside this repo is in this section, in the order to
do it. Each step says how to check that it took and what a second run does: every step is safe to
repeat, so if a restore script has already done some of them, their checks say so and you go on.
Run the `python` commands from the repo's root folder in PowerShell, with plain `python` (not
`python -I`, which hides packages installed for your user).

### Before you wipe Windows, or delete the game's USER folder

The repo sits inside the game's folder (`...\StarCitizen\LIVE\user\client\0\controls\mappings`),
so deleting the game's `USER` folder, which a game patch sometimes asks for, deletes the repo with
it. Everything git tracks is on GitHub once it is pushed. These are not, and need a backup:

- **`dashboard\data\`**, the whole folder: your settings (`config.json`), the saved state with
  your quick timers, the session records, the plan (`plan.json`), the service's log and the record
  of what `install` did.
- **`gameplan\`** at the repo root, the game plan that `data\plan.json` is built from, if you
  keep one there.

`git status --ignored --short` lists everything in the repo that is not on GitHub. Stop the service
first (`python dashboard\scdash.py stop`), so no file is copied half written. The `SC Dashboard.lnk`
shortcut need not be kept: step 7 makes it again.

### On the fresh install, in order

1. **Python 3.12 or newer, and the packages.** This PC uses the python.org installer, installed
   for the current user with "Add python.exe to PATH" ticked; it brings `pythonw.exe`, which the
   logon task and the shortcut run. Then:

   ```powershell
   python -m pip install -r tools/requirements.txt
   ```

   The service itself uses the standard library only, but each time it starts it runs
   `tools/gamedata.py` to list the game's actions for the rig reference's Find page, and on a
   Python older than 3.14 that needs the `zstandard` package to read the game's archive (without
   it, Find's Actions list says why it could not be built). Pillow, the other package, is for the
   reference cards.
   *Check:* `python --version` says 3.12 or newer, and `python -m pip show zstandard` names a
   version (on 3.14 or newer it is not needed). *Again:* pip says "Requirement already satisfied".

2. **The game, and Easy Anti-Cheat.** Install Star Citizen with the RSI Launcher in the same
   folder as before, so the repo's path inside it stays the same. After the Windows reinstall of 2026-11-27 the game would not start until its
   anti-cheat was installed by hand: in PowerShell opened as administrator, run the game's own
   `EasyAntiCheat_EOS_Setup.exe install <productid>` from `...\StarCitizen\LIVE\EasyAntiCheat\`,
   the id being the `productid` in the `Settings.json` beside it. This is the game's, not the
   dashboard's; it is here so it is not forgotten.
   *Check:* the game starts. *Again:* not tried; it is needed only when the game will not start.

3. **GitHub, and the repo in its place.** This PC reaches GitHub over HTTPS only, signed in
   through the GitHub CLI, and holds no SSH key: never use an SSH address. Sign in once:

   ```powershell
   gh auth login
   ```

   (GitHub.com, HTTPS, sign in with a web browser.) Then, if the repo is not there yet, clone it
   as the game's `mappings` folder: the game loads `MOZA.xml` from there, and the dashboard finds
   the game's log from there.

   ```powershell
   cd "<the game's folder>\StarCitizen\LIVE\user\client\0\controls"
   gh repo clone bshehram/starcitizen-moza-hotas mappings
   ```

   (`git clone https://github.com/bshehram/starcitizen-moza-hotas.git mappings` does the same.)
   The clone refuses a `mappings` folder that already holds files: move them out of it first, and
   never put a copy of `MOZA.xml` back anywhere inside it (the game lists every profile file it
   finds in the mappings folder, subfolders included, and shows a copy as a second "MOZA (1)").
   *Check:* `gh auth status` says you are logged in; `git status` in the repo says "On branch
   main". *Again:* `gh auth login` asks before it signs you in again; the clone refuses the folder
   once it exists, so update it with `git pull` instead.

4. **Your play data back.** Copy the backed-up `dashboard\data\` (and `gameplan\`) into the repo
   before the service first starts. What in it refers to the old install sorts itself out with the
   steps below: `task.json` names a logon task this Windows does not have (`status` says so until
   step 6), a `stopped.json` left by the `stop` before the backup keeps automatic starts off until
   `start` (step 6 runs it), and an old `run.json` is ignored, since its process is gone. With no
   backup the dashboard starts with its defaults and makes the folder itself.
   *Check:* `dashboard\data\` holds your `config.json`, if you had changed a setting. *Again:* the
   same files are copied over themselves; stop the service first if it runs.

5. **Check the repo.**

   ```powershell
   python dashboard/tests/run_parallel.py
   ```

   runs the dashboard's tests, several at once: about four minutes on this PC (one at a time,
   `python -m unittest discover -s dashboard/tests` takes over half an hour). Every test should
   pass. Some are skipped, each with its reason: for example the privacy tests until the game has
   written a log, and the browser tests without Microsoft Edge. The tests never touch
   `dashboard\data`, the dashboard's port or the real game log. *Again:* the same run.

6. **Starting at sign-in: the logon task.**

   ```powershell
   python dashboard\scdash.py install --print   # the task it would register; changes nothing
   python dashboard\scdash.py install
   python dashboard\scdash.py start
   ```

   `install` registers one task in the Windows Task Scheduler, **SC Dashboard**: at each sign-in of
   your account, and every five minutes after it, it runs `pythonw.exe dashboard\scdash.py run
   --background` in the repo's folder, as you and not elevated; a copy that finds the service
   running exits at once ("Starting by itself at sign-in" above has the rest). If the scheduler
   refuses the task, `install` puts `SC Dashboard service.lnk` in your Startup folder
   (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`) instead and says so: that starts the
   service at sign-in, but nothing restarts it. `start` starts the service now, through the task,
   and removes a stop marker the backup brought back.
   *Check:* `python dashboard\scdash.py status` begins with `Running:`, and its `Autostart` line
   reads `the logon task "SC Dashboard" (registered; installed ...)`. The five-minute look begins
   at the next sign-in: sign out and in once, and the service runs without a `start`.
   *Again:* `install` replaces the task with the same one, and `start` finds the service running.
   `uninstall` takes the task away (a running service keeps running). After moving to another
   Python, run `install` again: `status` says when.

7. **The window's shortcut.**

   ```powershell
   python dashboard\scdash.py shortcut --desktop
   ```

   writes `dashboard\SC Dashboard.lnk` and a copy on your Desktop; both run `open` through
   `pythonw`. Pin one to the taskbar (right-click it, **Show more options**, **Pin to taskbar**).
   The window is Microsoft Edge in app mode (Google Chrome if Edge is missing), and Edge comes with
   Windows. *Check:* the shortcut opens the dashboard's window (with the side monitor connected,
   full screen on it). *Again:* both files are written again; a taskbar pin from before the
   reinstall has to be made again.

8. **The side monitor.** In Windows' display settings, give the side monitor a scale of 100 % and
   the orientation it stands in (portrait for 1080 x 1920). The page is laid out for 1080 x 1920
   or 1920 x 1080 at 100 %, and that is what it got on this PC on 2026-11-30, the monitor standing
   in portrait; other scales have not been tried. To have the window open on it by itself when the
   game starts, set `"window": {"with_game": "side"}` in `data\config.json` (a restored file keeps
   your choice), then `stop` and `start` ("The window with the game" above).
   *Check:* `status`'s `Window` line begins `with the game side`. *Again:* nothing changes.

9. **The telemetry stream: optional, and your choice.** The game serves its own local data stream
   (your aUEC balance, and in a ship's seat fuel, speed, gear, power and countermeasures) only
   when the RSI Launcher was started with one environment variable set. This PC has it set for
   its user, permanently, by the user's choice. Before you set it, know what it means:
   - The stream is undocumented, and the game's terms of service have a clause against using
     features that are not documented for an advantage and one against connections that are not
     expressly approved. Whether either reaches a read-only display on your own PC is unsettled;
     no trouble has been reported.
   - While the game runs, any program on this PC can read the stream, not only the dashboard.
   - The publisher may change or remove it (some test builds of the next version have it
     switched off). The dashboard works fully without it.

   To set it for your Windows user:

   ```powershell
   setx GRPC_CLIENT_SERVER_ENABLED true
   ```

   then quit the RSI Launcher completely (from the notification area too) and start it again: the
   game started from it serves the stream. To undo it, run
   `reg delete HKCU\Environment /v GRPC_CLIENT_SERVER_ENABLED` and restart the launcher.
   `"telemetry": {"enabled": false}` in `data\config.json` (then `stop` and `start`) makes the
   dashboard leave the stream alone whatever the game does; a `telemetry` value there that cannot
   be used, or a `config.json` that cannot be read when the service starts, leaves it alone too.
   The dashboard connects only to the port the game's log announces in that session, on
   127.0.0.1, only while the game runs, and only reads.
   *Check:* in a new PowerShell window,
   `[Environment]::GetEnvironmentVariable("GRPC_CLIENT_SERVER_ENABLED", "User")` prints `true`.
   With the game started from the restarted launcher, its log announces the stream a few seconds
   after the start
   (`Select-String -Path "<the game's folder>\StarCitizen\LIVE\Game.log" -Pattern GameTelemetryService`
   finds `[sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:2942 [Insecure]`), and `status`'s
   `Telemetry` line says `streaming on port 2942` (or `waiting: ...`). `not announced by the game
   this session` means the launcher was started without the variable; `off: ...` names the setting
   that turned it off. *Again:* `setx` writes the same value again.

10. **Claude Code, for the terminal panel: optional.** First see whether it is already there:
    `claude --version` in a new PowerShell window. If not:

    ```powershell
    winget install --id Anthropic.ClaudeCode -e --source winget --scope user
    ```

    This installs one `claude.exe` and a link to it in a folder on your PATH
    (`%LOCALAPPDATA%\Microsoft\WinGet\Links`, seen on this PC on 2026-11-28). It does not update
    itself: `winget upgrade Anthropic.ClaudeCode` does. Then sign in once, in an ordinary terminal,
    where its sign-in link can open your browser: open a new PowerShell window in the repo's root
    folder, run `claude`, follow its sign-in, answer its question about trusting the folder, and
    type `/exit`. (Whether the sign-in also works inside the dashboard's panel has not been tried:
    a link there does not open on a click.)
    The service looks for `claude.exe` in the folders of its own PATH each time it starts Claude,
    never in the current folder. A service that was started before the install does not have the
    new PATH entry: sign out of Windows and in again, so that the logon task starts it afresh
    (whether a `stop` and `start` through the task is enough has not been tried). If `claude.exe`
    is somewhere else (Anthropic's own install script puts it in `%USERPROFILE%\.local\bin`, which
    is not on PATH), give its full path as `"terminal": {"program": "<full path>"}` in
    `data\config.json`, then `stop` and `start`.
    Then turn the panel on in the dashboard's own window (the shortcut's): the gear at the end of
    the status strip, **Claude terminal**, **On**.
    *Check:* `claude --version` prints a version; Claude starts in the panel; `status`'s `Terminal`
    line says `on (config.json); Claude running for ..., the window attached`. `Claude Code was not
    found` there means the service's PATH does not have it (above). *Again:* a second
    `winget install` finds the package installed (and upgrades it when a newer one is out); the
    sign-in is kept; choosing On again changes nothing.

11. **A last look.** With the game running and you in a ship's seat, `python dashboard\scdash.py
    status` shows every part working:

    ```text
      Window    with the game side; ...
      Telemetry streaming on port 2942
      Terminal  on (config.json); Claude running for 3 min 10 s, the window attached
      Autostart the logon task "SC Dashboard" (registered; installed ...)
    ```

### What the dashboard keeps outside the repo

Everything else it writes is in `dashboard\data\`. Outside the repo there are only these, all
under your own user (nothing needs administrator rights):

| What | Where | Made by | To remove it |
| --- | --- | --- | --- |
| The logon task | the Task Scheduler's **SC Dashboard** (or `SC Dashboard service.lnk` in your Startup folder) | `install` | `uninstall`, which also removes `data\task.json` |
| The window's browser profile: its cache, and where you put the window | `%LOCALAPPDATA%\scdash\browser`, or the folder the `window.profile` setting names | the first window | delete the folder with the dashboard window closed; the next window makes a fresh one, which has forgotten where you put it |
| The terminal's own folder: the last conversation's id, the brief as handed to Claude, and the keys that let only the dashboard's window reach the terminal | `%LOCALAPPDATA%\scdash\instances\<24 hex digits>` | the first window opened (by `open`, the shortcut or the game), and the terminal | delete the folder with the service stopped; it is made again when needed. The window then has to be closed and opened again with the shortcut before it reaches the terminal, and "continue the last conversation" no longer knows the last one (Claude Code's own `/resume` list still has it) |
| The shortcut's Desktop copy | your Desktop | `shortcut --desktop` | delete it; `shortcut --desktop` makes it again |
| Temporary files | `%TEMP%`: the task's definition while `install` runs; the test runner's `scdash-tests` folder (its timings, and each run's logs) | `install`; the tests | `install` removes its file at once; the runner removes run logs older than 7 days; delete `scdash-tests` whenever you like |

Not the dashboard's own, but set up for it: the launcher variable (step 9), and Claude Code with
its sign-in, which live in Claude Code's own folders (step 10).

`timeline` finds the game folder from where this repo sits inside it. In a copy of the repo
somewhere else, add `--live <path to the LIVE folder>` or give the log file's path.

Your own play data (settings, saved state with your quick timers, session records, the service's
log, the list of the game's actions, and the plan in `data/plan.json`, which `tools/gameplan.py`
builds from the game plan and the dashboard only reads) lives in `dashboard/data/`, which is never
committed: this repo is public. The saved state is never
overwritten before it has been read: if another program holds it, the dashboard waits, and if it
is damaged, the dashboard renames it to `state.damaged.json` and starts afresh, so your timers can
still be recovered from that copy. A later damaged file goes to `state.damaged-2.json` and so on:
the first copy is never replaced. A file saved with a byte-order mark (as Windows PowerShell
does) is read normally. The code that came from other open-source projects (CSR; xterm.js for the
terminal; the Oklab color matrices behind the base color) is credited, with each license, in
`THIRD_PARTY_NOTICES`. What was decided while the dashboard was built, and why, is in
`DECISIONS.md` in this folder; the plan it was built from, with a record of each build session,
is kept whole in `BUILD-HISTORY.md`.

Back to the [project README](../README.md).
