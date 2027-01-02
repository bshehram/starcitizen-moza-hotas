# The window: how it is opened (`open`)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 3675-3929. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- One way to open the window (`window.open_window`): one opener at a time, the decision, the seed, the launch
- `open` (`cmd_open`): the browser, the profile, the service, the opener; a batch file as the browser; the net; the boxes
- The exact command line (never `--kiosk`)
- With the Layout setting forced (T059): one display, its shape, the note, a second display, priority, no console
- The lock file, with real headless Edge

## Stage 4: the window (`open`, `shortcut`, the window with the game), 2026-11-28

The window half of stage 4: `open` and
`shortcut`, and since T007 the service opening the window when the game starts and closing the
one it opened itself after the game exits. The logon task
(`install`, `uninstall`) is not part of it.

**One way to open the window** (`window.open_window`). `open` and the service both call it, so
the two cannot disagree about whether a window is open.

1. **One opener at a time** for a profile folder: a named mutex,
   `Local\scdash-open-<sha256 of the folder>` (`window.OpenerLock`, as `InstanceLock` does it),
   taken before the decision. It is held until the started browser's lock file has appeared, or
   `LOCKFILE_WAIT` (5 s) has passed, or the started process has ended (nothing more can come from
   it: a step past T007's brief, with the same outcomes, sooner). A second opener waits for it as
   long as the first can hold it (`opener_wait`: the reconnect wait, 5 s, and 5 s more), then
   decides afresh; still held after that, it opens nothing ("busy"). Nothing that waits for the
   user happens while the lock is held. Before T007, two `open` at the same moment started the
   browser twice (T019 probe F).
2. **The decision.** The profile is in use when Chromium's `lockfile` is in it and its
   modification time is not before the last Windows start (`winutil.boot_time()`: the creation
   time of the `System` process, id 4, in the process table; an absolute time, where a tick count
   may or may not include sleep). A lock file a power cut or a hard reset leaves behind no longer
   reads as "already open" for good (probe G; delete-on-close is not carried out then [ref:
   Windows; not produced here]).
   - In use and a page connected: already open, nothing started.
   - In use and no page: it waits `reconnect_wait(retry_ms)` = `retry_ms` / 1000 + 5 s (`app.js`'s
     own retry) + 1 s, 9 s at the default, whatever the service's age, and stops waiting when the
     page comes or the lock file goes. Then already open, or it opens (a launch then goes to the
     running browser, whose placement switches are dropped). **[seen 2026-11-30, T008: the
     handed-over process ends in 0.1 s with exit code 0, and the new window opens where the running
     browser's own start-up line puts windows: at a `--main` browser's rectangle, not full screen;
     full screen on the main screen for a browser started with the line from before T008; full
     screen on the side, the page 1080x1919 (a pixel short), for one started with T008's line.]**
     `open_window` then says `handed` (the profile in use, the started process ended with exit
     code 0, no fresh lock file of its own: T099), and `open` gives `HANDED_TEXT` (printed, or without a console an
     information box, as "already open"; the log line either way) instead of where the window went: the
     running browser placed it itself, and to move it, close the dashboard window and open it
     again (the lead's decision, 2026-11-30: no refusal, the window not moved). A started browser
     that had ended by the end of the wait (`LOCKFILE_WAIT`, 5 s) with another code is not handed:
     `open` gives `ENDED_TEXT` (no window may have opened; "within 5 s of being started", and no
     backticks, since the box shows them as plain characters: T141) the same way. The log line is written before the box, which waits (T099). Before, the wait happened only while
     the service was younger than 8 s, so an `open` while the first window was still loading
     started a second one at once (probe E).
   - Not in use: it opens. A connected page is a tab elsewhere: said, with the `max_pages` warning.
3. **The seed** (T647, Dec 11; [`DECISIONS.md`](../DECISIONS.md) WN-10). Just before the launch, after
   the placement and the batch-file check and before the ticket, the profile is read again: a
   profile folder not in use then is seeded against Chromium's Windows sign-in check
   (`window.seed_for_launch`: `tools/headless.py`'s `seed_profile`, then `seed_ok` reads it back,
   the same two calls as the test browsers and SC Guide's window, T632). A Chromium browser
   whose profile's `Local State` holds no answer newer than the Windows password tries one sign-in
   with an empty password (T345): the window's own profile held only Edge's answer from the day it
   was made, so a Windows password change, or a new folder, would have cost one counted failed
   sign-in. A seed that does not hold (a `Local State` that is not a JSON object, a folder that
   cannot be made or written, the helper not loadable, the two keys not reading back) ends with
   "refused" and `window.SEED_REFUSED`, which names the profile and the reason: nothing is started,
   and no ticket is made. `open` prints it and exits 1 (an error box under pythonw); the service
   logs "the window was not opened (refused): ..." and shows it in `status`. Not seeded: a profile
   in use (its browser keeps `Local State` and rewrites it; the launch is handed to it). Under the
   tests' fence (`FENCE_ENV`) a browser is never started on the user's real default profile folder,
   however it is spelled (`window.launch_fenced`, T649, review T648 F1): `open_window` ends with
   "refused" and `window.FENCE_REFUSED` before anything else, in use or not (no lock, no seed, no
   ticket, no launch); a real folder that cannot be worked out is refused too. The real folder is
   `real_default_profiles()`, the start environment's and Windows' known folder's, less one case:
   the start environment's when it lies inside the temporary folder and is not the known folder's,
   which is a process a test started with LOCALAPPDATA moved there (test_open's `scdash.py open`).
   Every other folder, a test's moved default included, is seeded and launched as without the
   fence. The helper is loaded by its file, `<repo>/tools/headless.py`
   (`window.headless_module`): the `headless` already imported when it is that file, else loaded
   under that name; the dashboard's package puts nothing on the import path for it.
   **What it writes into the real profile** (`%LOCALAPPDATA%\scdash\browser`): in `Local State`,
   `password_manager.os_password_blank` false and `password_manager.os_password_last_changed`
   "15746918400000000" (2100-01-01, a JSON string), every other key kept in its order; and an empty
   `First Run` when there is none (the real profile had none). Nothing under `Default` (the
   window's place, the page's theme and settings), no other file. The file is written whole through
   a temporary file, so Edge's own number form (`1.797027025065656367e+12`) comes back in
   Python's (`1797027025065.6562`), the same double **[seen 2026-12-11, on a copy of the real `Local State`
   in the crew's scratch: one value changed, `os_password_last_changed`, from the date Edge had
   stored there to the seed's; 283 values and the key order otherwise equal]**. While Edge runs it writes
   its own answer back over the seed, so every launch seeds again.
4. **The launch** (`window.launch`), then the wait of step 1. The window is the started process's
   own (`owned`) only if a fresh lock file (modified at most `FRESH_SLACK`, 1 s, before the
   process's creation time) appeared while that process was still running, and the lock file had
   not been there before the launch. A launch handed to a browser already running from the
   profile ends within seconds and is never the service's to close.
   Since stage 4b-C a launch can carry the terminal's one-time ticket: `open_window(ticket=)` calls
   the function under the opener lock, after the placement and the batch-file check, only when a
   launch follows, and starts `<url>#t=<ticket>`; `res["cmd"]` stays the command line without the
   fragment, `res["ticket"]` says whether the command line started carried one, and no line it says
   names the ticket. A function that raises (or gives something that is not a ticket) starts the
   window without one, with one line naming the fault's kind.

**`open`** (`cmd_open`, which wraps `_open` in the net below):

1. **The browser** (`find_browser`), so nothing is started when there is nothing to show it in:
   `--browser`, else the `window.browser` setting, else Edge, then Chrome (App Paths, HKCU then
   HKLM; their install folders; PATH). On this PC App Paths gives
   `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` [seen]. A named browser that is
   missing is an error, not a reason to use another.
   - Only something with a folder in it (absolute, or with a `\` or `/`) is a path, and it must
     be a file. A bare name is only ever a name: App Paths, then the absolute folders of PATH
     (`window.on_path`), never the current folder, which is the repo root from the shortcut. On
     Windows `.exe` is added to a bare name without a suffix. Before, `--browser msedge.exe` in a
     folder holding a file of that name took that file, and `shutil.which` looks in the current
     folder first and takes `.bat` and `.cmd` through PATHEXT (probe H). The crew's shell sets
     `NoDefaultCurrentDirectoryInExePath`, which hides the second: the test unsets it.
   - A drive with no folder after it (`C:name.exe`) is not found: Windows reads it in the current
     folder on that drive, and until T041 it was found there (T037 probe P3). A relative path
     with a folder in it (`.\name.exe`) is a path, taken against the current folder, as T007's
     brief has it.
   - A value the lookups cannot take (a NUL character, for one) is "not found", not a crash.
2. **The profile** (`profile_dir`): refused, with a message naming `window.profile`, when the
   value is not a full path, lies inside the repo or inside the game's `LIVE` folder (compared
   after `resolve()`, so `..` and a junction count, and in Windows' letter case), or is a
   browser's own everyday profile: `User Data` under `Microsoft\Edge*`, `Google\Chrome*`,
   `BraveSoftware\Brave-Browser*`, `Vivaldi` or `Chromium` (`window.EVERYDAY_PROFILES`), any
   `User Data` folder that holds `Local State` (the file every Chromium browser keeps there), or
   a folder inside one. A `\\?\` or `\\.\` prefix is taken off first (`window._plain`): with it,
   `resolve()` kept the prefix and `\\?\<repo>\browser` was accepted, and so were Brave's,
   Vivaldi's and Chromium's own profiles (T037 finding 8). Before T007, nothing checked it, and
   `"profile": "browser"` from the shortcut was `<repo>\browser` (probe H). The default is
   checked too.
3. **The service:** `_ensure_running()`, the code `start` uses (it clears a stop marker too).
   Nothing is opened unless the instance is healthy (probes A, B and C held). With a console, a
   failed start prints its reason once: `_Out.fail(detail=)` puts the reason in the log and the
   box, and does not print it again.
4. **The opener** above, at the running instance's own port (not the settings'), with the
   displays read from Windows (`window.placement()`) and, since T059, the page's Layout setting
   (`page.orientation`) read from that instance's `/api/status` (`scdash.layout_of`): the live
   value, the one the new page is drawn with, not `config.json` (which can be a moment ahead of
   the service, or name a layout an instance from before the setting does not draw). Anything it
   cannot read (no status, no `page` block, a word not in `config.ORIENTATIONS`) is "auto", with
   no error and no line. The same `/api/status` read gives the window key (stage 4b-C). Since
   T059 that one read comes before the displays are read (still one read, the same timeout), and
   an answer that is not a JSON object counts as no status: the window opens without a ticket.
   Before T059 such an answer ended in the net (exit 1, an error box). Both accepted by the review
   T124 (F4).

- **A batch file as the browser** (`batch_problem`, checked in the opener and in `launch`
  itself): refused, with a plain message, when any argument holds one of `& | < > ^ %` or `"`.
  cmd.exe parses a batch file's arguments again, and an `&` in the profile path ran a second
  command (probe I). The tests' `.cmd` stand-in has none of them in its arguments.
- **The net:** an unexpected exception anywhere in `open` is caught. Its kind goes in an error box
  (with a console: printed, and the traceback on stderr) and its traceback in `data/service.log`,
  never through a link. Before, under `pythonw` from the shortcut, `"browser": "a\u0000b"` ended
  with exit 1 and nothing shown or logged.
- **The boxes:** a problem has the error icon; "already open" is information
  (`MB_ICONINFORMATION`, 0x40), not a warning. `MB_SETFOREGROUND`: the user started the command.
- Exits: 0 opened or already open; 1 a refusal, a failure or the net; the service's code when it
  did not start (2 for a port taken). One `INFO open: started ...` line goes to
  `data/service.log`.

**The exact command line** (Edge on this PC, one display at 3840x2160 and 100 %, taskbar 48 px):

```
msedge.exe --user-data-dir=%LOCALAPPDATA%\scdash\browser --app=http://127.0.0.1:47826/
           --window-position=952,496 --window-size=1936,1119 --no-first-run
           --no-default-browser-check --disable-background-networking
           --disable-component-update --disable-sync
```

(the profile path is passed expanded). With `--portrait`: `--window-position=1372,76
--window-size=1096,1959`. With a second display: `--window-position=<x>,<y> --window-size=<w>,<h>
--start-fullscreen`, the display inset by `INSIDE_MARGIN` (`side_rect`; on this PC, the side
monitor left of the main screen in portrait: `--window-position=-980,340 --window-size=880,1720`)
**[seen 2026-11-30, T008]**. Never `--kiosk`.

**With the Layout setting forced (T059)**, computed on this PC with `winutil.monitors()` read-only
(2026-11-30, about 7 PM: main screen 3840x2160 at 100 %, work area 3840x2112; the side monitor at
-1080,551, 1080x1920, so the window without `--main` goes there), not launched:

| `open` | Follow the window | Landscape | Portrait |
| --- | --- | --- | --- |
| `--main` | `--window-position=952,496 --window-size=1936,1119` | the same | `--window-position=1372,76 --window-size=1096,1959` |
| `--main --landscape` | the same as Follow the window | the same | 952,496 / 1936,1119, and the note (56 %) |
| `--main --portrait` | 1372,76 / 1096,1959 | 1372,76 / 1096,1959, and the note (56 %) | the same |
| no flag | `--window-position=-980,651 --window-size=880,1720 --start-fullscreen` | the same | the same |

- **One display:** the window is the page's size plus `window.FRAME` = (16, 39), centered in the
  primary's work area, in the browser's scaled units (physical / scale). When the work area is
  smaller, the window is capped to it and the output says so. `FRAME` is exact for Edge on this PC
  **[seen 2026-11-30, T008: `--main` gave a 1936x1119 window and a 1920x1080 page, `--main
  --portrait` 1096x1959 and 1080x1920, and a 1905x2092 window a 1889x2053 page; Windows 11 build
  26300, 100 %]**.
- **Its shape (T059, the user's "yes" to the settings design's question 4, 2026-11-29):** `--portrait`
  (1080x1920) or `--landscape` (1920x1080, new; the two are refused together) shapes it whatever
  the setting says; without a flag, a forced Layout setting (Landscape or Portrait) does, so the
  forced page fills its window at full size; with "Follow the window" it is 1920x1080, as before.
  A forced Landscape is today's `--main` window, a forced Portrait today's `--portrait` one. With
  the setting at "auto" (or anything `open` cannot read) every command line is the one from
  before T059, byte for byte: `test_open.LayoutSetting` holds the sha256 of 8,000 lines (2,000
  made-up arrangements of none to three displays, each with and without `--portrait` and
  `--main`) made with the code before the change (`.claude/scbot/notes/T059/golden.py`).
- **The note** (`window.layout_note`, added to `describe()`): when the page will be drawn smaller
  than its window, because the forced layout is not the shape of the page it gets
  (`place["smaller"]`, `window.drawn_at`: the page's own rule, portrait when the height is at
  least the width, so the exact square is portrait as in `web/style.css`'s fit, and its
  percentage, `min(W / frame width, H / frame height)` rounded half up as `Math.round` does; the
  page's 1.5 zoom is left out, no window `open` makes being that large, and at an exact half the
  page's own figure may differ by one, not compared in a browser), it says "The Layout setting is
  Portrait, so the page is drawn smaller in this landscape window: about 56 % of full size."
  - **"Without --landscape the window would be portrait."** is added only when the flag did it:
    the flag is against the setting (`place["against"]`) and the window without it would hold
    the page at full size (`place["fits_without"]`). Before the review T124 (F1) it came with any
    flag, and on a 1920x1080 screen Portrait plus `--landscape` named a portrait window that would
    in fact be 1096x1032, landscape, and as small.
  - **A box** under pythonw (`needs_telling(res, place)`, the log line first, as for the
    handed-over line) only when a flag shaped the window against the setting and the page is drawn
    smaller: the case the design names. Since T124 (F3) the note without a flag, on a screen with
    no room for the forced shape (Portrait on a 1080p screen: a 1096x1032 window, the page
    1080x993, about 52 %), is printed with a console and logged, never boxed: the page shows its
    own note, and a box at every start from the shortcut would be in the way.
  - When the setting alone chose the shape, the printed line ends "The window is portrait because
    the Layout setting is Portrait." (no box). A launch handed to a running browser, or one that
    ended at once, says only that.
- **A second display:** a non-primary display of 1920x1080 or 1080x1920 if there is one, else the
  first (for `open`; the service's "side" takes only the first kind, see below). The window has to
  lie wholly on the display, not only start inside it: Edge takes `--window-position` as the
  window's top-left, gives a window without `--window-size` the size it would have on the main
  screen, and full screen fills the display the window overlaps most **[seen 2026-11-30, T008: the
  line before T008 (the side display's center, no size) gave a 1905x2092 window, 1365x960 px of it
  on the main screen and 540x960 on the side, and full screen went to the main screen, from a fresh
  profile and from one remembering the real profile's placement]**. So `side_rect()` gives the
  overlap of both readings (the scaled one estimated by placing the display against the primary's
  edge at its own scale), or the scaled one alone when they do not overlap, inset by
  `INSIDE_MARGIN`, as position and size; it is also the window's size after F11. With it the window
  went full screen on the side display and the page got 1080x1920, from a fresh profile and from
  profiles remembering a window on the main screen (normal or maximized) or the real profile's
  placement **[seen 2026-11-30, T008]**. Whether Chromium reads the switches in physical or scaled
  pixels is still open: both displays were at 100 %, where the two readings
  agree. `--main` keeps a window on the main screen. `inside_point()`, the point it used before,
  was removed (T098). The Layout setting changes nothing here (T059): the window is the display,
  full screen, the setting only picks the page's layout, and "Follow the window" is the one that
  fits it; `--portrait` or `--landscape` prints that it is for the main screen.
- **Priority:** the browser is started below normal priority, out of the caller's job (falling
  back without breakaway when a job refuses it), with `CREATE_NO_WINDOW`, working folder the home
  folder, and not waited for. Below normal is the browser's own process only: Chromium sets the
  priority of the processes it starts itself **[seen 2026-11-28 (T019), headless Edge started
  with `launch()`'s flags: the browser's own process below normal; of its 15 processes 5 below
  normal, 6 normal, 1 above normal, 3 idle; the same started at normal priority: 6 normal, 1
  above normal, 1 idle]**. Before, this file said the whole tree inherited it.
- **No console** (pythonw from the shortcut): `_Out` puts a problem in an error box and in
  `data/service.log` (`ERROR open: ...`), and "already open" in an information box; progress is
  not shown.

**The lock file, with real headless Edge** **[seen 2026-11-28 at 1:10 PM, by T007:
`.claude/scbot/notes/T007/tools/edge_lock.py`, `--headless=new` added to `open_window`'s command
line, a profile in a scratch folder, one browser at a time, ended through the handle held]**:
`open_window` returned after 0.16 s with the lock file there (well inside the 5 s it allows), its
modification time 0.09 s after the started process's creation time, and `owned`. Ten seconds
later the same process (id, creation time, `msedge.exe`) still ran: the process started is the
browser's own, not a launcher that hands over. Ended, the lock file was gone at the first look. A
lock file dated three days back was rewritten when Edge started (modification time 0.08 s after
the process's creation), so a left-over file does not spoil ownership.
