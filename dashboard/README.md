# `dashboard/`

A small local dashboard for a second monitor: it will read Star Citizen's own log file while the
game runs and show the current location, the next step of the plan, the numbers needed for the job
in hand, timers and alerts. It reads the game's files and, when the game has switched it on, the
game's own local data stream on this PC (127.0.0.1); it only asks the game for those readings and
changes nothing in it. `"telemetry": {"enabled": false}` in `data/config.json` leaves the stream
alone.

**What exists now: the log reader (stage 1 of the plan), the background service (stage 2) and the
page with its views and the rig reference (stage 3).** The log reader prints a short, readable
account of a session in your local time: the joystick check (are both the AB6 base and the MTQ
throttle connected? a different order in the list is only a note), where you went, ships, quantum
jumps, contracts, refinery orders, trades, deaths, and how the session ended. The service follows
the game's log while you play, works out which view fits the moment, the alerts and timers, and
what your plan file says, and serves the page at http://127.0.0.1:47826/. `open` shows that page in
a window of its own (see "The dashboard's own window" below); any browser tab at that address
works too. The service can also open the window by itself when the game starts and close it a few
minutes after the game exits (off until you switch it on: "The window with the game" below).
Starting by itself at sign-in comes in a later stage.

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
cannot read the scanner itself.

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
narrow it. The reference stays open until you click *Live*.

Run these from the repo's root folder (Python 3, nothing to install):

```sh
python dashboard/scdash.py timeline                           # the current Game.log
python dashboard/scdash.py timeline "26 Nov 26 (15 11 12)"    # an older session, by part of its name
python dashboard/scdash.py timeline --list --since 2026-11-26 # the sessions since a date
python dashboard/scdash.py timeline --json                    # the same as data
python -m unittest discover -s dashboard/tests                # the tests (about five minutes)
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
it in that session, only to the port the log names and only while the game runs (see step 5 of the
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

- **With one screen** (until the side monitor is connected), the window opens in the middle of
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

Two settings in `data/config.json`, under `"window"`, make the service follow the game:

- `"with_game"`: `"off"` (the default: only `open` and the shortcut open the window), `"side"`
  (open it when the game starts, but only on a second screen of the side monitor's size,
  1920x1080 either way up, beside the main one; with any other screens it opens nothing, so it
  never goes full screen over the game) or `"always"` (with one screen too, on the main screen,
  shaped by the layout setting as `open` shapes it).
  The service does nothing to bring the window to the front, but whether the game keeps the
  focus and the stick input when the window opens has not been tried in a session yet.
- Only a game start the service sees opens the window. A service that starts while the game is
  already running (after a restart) opens nothing by itself: open the window with the shortcut
  then.
- `"close_after_game_minutes"`: how long after the game exits the service asks the window to
  close, as Alt+F4 would (default 5; 0 never). If the game starts again in the meantime, the
  window stays. Only a window the service opened itself is closed: one you opened with `open` or
  the shortcut, or one the service found already open, is left alone. Nothing is ever forced
  shut.

The service reads them when it starts, so run `stop` and `start` after a change. `status` shows
a "Window" line with what it decided last.

## The Claude terminal

The terminal region beside the views (below them in portrait) can run Claude Code in the repo's
folder, with the dashboard's own brief (`prompts/SCBOT-DASHBOARD.md`). It is **off** until you turn
it on: **Claude terminal** in the settings pop-up (the gear at the end of the status strip), Off or
On. It needs Claude Code itself:
`winget install --id Anthropic.ClaudeCode -e --source winget --scope user`.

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

The dashboard is not finished, so this list is short. Every step is safe to repeat.

1. **Python 3.12 or newer**, with `python` on your PATH. The dashboard needs nothing else: it
   uses the standard library only. (The other tools in this repo need
   `python -m pip install -r tools/requirements.txt`.)
2. **The repo in its place inside the game folder:**
   `...\StarCitizen\LIVE\user\client\0\controls\mappings`. If you fetch it again, use
   `gh repo clone bshehram/starcitizen-moza-hotas` or the HTTPS address.
3. **Check it:** run the tests command above from the repo's root folder. Everything should pass.
   Two privacy tests are skipped until the game has written a log.
4. **The window's shortcut:** `python dashboard/scdash.py shortcut --desktop`, then pin it to the
   taskbar as described in "The dashboard's own window" above. Microsoft Edge comes with Windows,
   so nothing else is needed.
5. **Optional, for the telemetry readouts:** the game only serves its local
   telemetry stream when the RSI Launcher was started with one variable set. To set it for your
   Windows user, run `setx GRPC_CLIENT_SERVER_ENABLED true`, then quit the launcher completely
   and start it again. To undo it, run `reg delete HKCU\Environment /v GRPC_CLIENT_SERVER_ENABLED`
   and restart the launcher. With it set, the service connects to the stream on 127.0.0.1: only
   to the port the game's log announces in that session, only while the game runs, and it only
   reads. The page shows the readings in a band under the status strip while you sit in a
   ship's seat (hydrogen fuel, speed, gear, flight mode, lights, LAMP, the power toggles, decoys
   and noise, and quantum fuel if the game ever sends it), and your aUEC balance in the strip,
   marked "Not yet checked in a ship" until they have been compared with the cockpit; `status`
   has a `Telemetry` line. To leave the stream alone, put `"telemetry": {"enabled": false}` in `data/config.json`
   and restart the service. A `telemetry` value there that cannot be used, or a `config.json`
   that cannot be read when the service starts, leaves it alone too, and `status` says why.
6. **Starting at sign-in:** `python dashboard/scdash.py install`, as described in "Starting by
   itself at sign-in" above. It names the Python it was run with, so run it again after moving to
   a new Python (`status` says when that is needed).

Only for the Claude terminal, which is off until you turn it on: Claude Code itself, with
`winget install --id Anthropic.ClaudeCode -e --source winget --scope user` ("The Claude terminal"
above).

`timeline` finds the game folder from where this repo sits inside it. In a copy of the repo
somewhere else, add `--live <path to the LIVE folder>` or give the log file's path.

Your own play data (settings, saved state with your quick timers, session records, the service's
log, and the plan in `data/plan.json`, which Claude writes and the dashboard only reads) lives in
`dashboard/data/`, which is never committed: this repo is public. The saved state is never
overwritten before it has been read: if another program holds it, the dashboard waits, and if it
is damaged, the dashboard renames it to `state.damaged.json` and starts afresh, so your timers can
still be recovered from that copy. A later damaged file goes to `state.damaged-2.json` and so on:
the first copy is never replaced. A file saved with a byte-order mark (as Windows PowerShell
does) is read normally. The code that came from other open-source projects (CSR, and
xterm.js for the terminal) is credited in `THIRD_PARTY_NOTICES`. The design for the whole dashboard is `PLAN.md` in this folder.

Back to the [project README](../README.md).
