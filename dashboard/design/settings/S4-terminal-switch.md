# S4: the Claude terminal's switch in the settings pop-up

The design of stage S4, written on 2026-11-30 by an Architect (queue task T101) from `main` at
`4815970`. It adds a fourth setting to the pop-up of [`SETTINGS.md`](SETTINGS.md) (stages S1 to
S3): a switch that turns the dashboard's Claude terminal on and off while the service runs. Workers
build it in two stages, S4-A (the service) and S4-B (the page), from this file alone; a reviewer
checks each build against it. Read SETTINGS.md's "The pop-up" and "The endpoint" first: this file
changes only what it names.

## Where it stands

- **Designed and mocked up on 2026-11-30, and changed the same day to the user's three answers
  (2026-11-30, shortly before 11:59 AM, "Decisions"), then reviewed by a second Architect (queue
  task T104, "build after named changes") and changed to its findings A to I and two of J. Not
  built.** Nothing in `scdash/`, `web/` or `tests/` has changed for it.
- **It goes after stage 4b-D** (the terminal panel in the page, queue task `T028`, being finished in
  its worktree on this date), and S4-B also after stage 6b-C (`T032`): "Stages" below.
- The mockup is the real page's markup and stylesheet with the fourth section added and invented
  data: headless captures and sheets in the git-ignored `dashboard/data/design/settings/s4/`
  (`index.html` lists them), made by the scripts in `.claude/scbot/notes/T101/mock/`, retaken after
  the user's answers. The designer looked at every sheet. **The user has seen none of it.**
- The user answered the design's three questions on 2026-11-30 ("Decisions", at the end): a new
  conversation when it is turned back on; **off at once, with no confirmation**; the closer spacing.
  Both stages are built to those answers.

## What it is for, and what it is not

The user, 2026-11-30, about 11:26 AM, clearing the lead to turn the terminal on in the live
settings: "yes you are cleared tgo turn the terminal on in live settings just make sure i have a
toggle for it in the settings area".

So: **a switch in the settings pop-up that turns the Claude terminal on and off, and works the
moment it is used.** Off means what `terminal.enabled` false means today: no terminal region, no
Claude, the views take the room. On means the terminal as stages 4b-A to 4b-D built it.

It is not:

- **A way to change the terminal's other eleven settings.** The program, its arguments, the brief,
  the linger and the rest stay in `config.json`, read when the service starts, as today. Only
  `terminal.enabled` becomes live.
- **A way for any page to reach the terminal.** Only the dashboard's own window does (4b-C). The
  switch changes whether the terminal exists, never who may use it.
- **A start or stop button for Claude.** The panel has those (4b-D: Enter to start, the bar's
  "End"). The switch is the whole terminal, region included.

## The facts it rests on

All read in the code of `main` at `4815970` on 2026-11-30 **[seen]** unless marked.

- `terminal.enabled` is read once, at the start. `Service._setup_terminal` makes the `ByteStream`,
  the `Terminal` and the `WindowKey` only when it is true in a live instance; `_register` then
  registers the four terminal routes, the stream, `enter` and the vendor files
  (`server.serve_xterm()`). Off, every one of them is a 404, and `GameWindow` gets no ticket, no
  drop and no hold.
- `Server.page_vars` is copied at the start and filled into `index.html` at each request;
  `_take_page` replaces it whole when the layout changes. `data-terminal` comes from
  `self.settings["terminal"]["enabled"]`, and so does the message's `service.terminal`.
- The page's Content-Security-Policy gets a style nonce only when `serve_xterm()` was called
  (`Server.style_nonce`). **A page served without a nonce cannot style xterm.js**: 4b-D's two
  wrappers need it (4b-D brief, "Loading"). A policy cannot be loosened after the page has loaded
  **[ref: the CSP specification; a meta policy can only add restrictions]**.
- The 4b-D page decides at load: `TERM_ON = document.documentElement.dataset.terminal === "on"`; it
  takes the `#t=` ticket off the address whatever the setting, and posts it to `enter` only when
  `TERM_ON` **[seen in worktree `T028`, 2026-11-30, not on `main`]**.
- `open` hands the window a ticket only when the instance's `status` says `terminal.enabled` true
  (`scdash.py`, about line 832). So a window opened while the terminal is off has no key.
- `Hub._join()` refuses a stream with `Refused(503, ...)` before any header is sent (the cap, a
  closed hub). `ByteStream.serve()` asks `admit` again under its lock when a reader attaches, and
  `end_readers()` ends the readers attached now.
- `Terminal._end_run(why, linger=True)` under the terminal's lock, then `_finish_end(rec)` outside
  it (`terminal.json` written with `running` false first, then the tree ended, at most 5 s), is how
  the linger ends a run; the next reader then gets an autostart. `Terminal.close()` at the
  service's stop leaves `running` true on purpose, so the next start offers "continue or start
  new". A stop during a start is handled by the `Session` (`if self.stopped and self._job is not
  None`, `terminal.py` about line 420) and by the token `_end_run` bumps.
- `busy()` reads the last key and output times and nothing else, so after a run ends it can say yes
  for up to 30 minutes.
- The live look (`_look_at_theme`) logs "a restart is needed for terminal" for any change of the
  `terminal` group: `_setting_digests` digests whole groups but `theme` and `page`.
- `POST /api/settings` takes `theme.base`, `theme.appearance` and `page.orientation`; its `value` is
  a text of at most 32 characters (`SETTING_KEYS`, `setting_value`); the page checks
  `typeof a.value === "string"` (`sendSetting`).
- **[seen 2026-11-30, the mockup in headless Edge on this PC]** With a fourth section the pop-up is
  about 1,006 px high at 1920 x 1080, so it fits with 37 px to spare; with the "No connection"
  notice it is taller than the window and its box scrolls, the footer cut at the bottom edge.
  With the short window's closer spacing (today under 800 px high) it fits at 1920 x 1080 with the
  notice; at 1920 x 950 (a browser tab) it fits without the notice and scrolls by a few pixels
  with it. At 1080 x 1920 it fits with room in every state. Captures (retaken after the user's
  answers): `sheets/tight.png`, `sheets/portrait.png`.
- **[verify]** Everything about the real window: the reload is fast enough not to be noticed, the
  terminal comes up in the window after it, and the switch under a real mouse.

## What the user sees

Captures, retaken after the user's answers and drawn with the closer spacing: `sheets/states_a.png`
and `states_b.png` (landscape, dark), `sheets/light.png`, `sheets/portrait.png`, `sheets/tight.png`
(S3's spacing beside the closer one, a 1920 x 950 tab, 1280 x 720).

- **The pop-up has a fourth part, "Claude terminal",** under Layout: two joined cells, **Off** and
  **On**, drawn like Appearance's, and a help line.
- **On.** A click on On marks the cell busy. A moment later every open dashboard page reloads
  itself (the pop-up closes with it). In the dashboard's own window the terminal region is there
  and Claude starts by itself with the session brief, as when the window is opened. In a plain
  browser tab the region says that the terminal runs only in the dashboard's own window (4b-D's
  "locked" words).
- **Off applies on the click, at once, with no confirmation** (the user's answer, 2026-11-30,
  shortly before 11:59 AM), from
  any page, whether Claude is running or not, as Appearance's cells do. If Claude is running it ends
  at once, and its conversation with it; every page reloads, and the views take the terminal's room.
  The help line says so beforehand, plainly.
- **The help line** says what the setting does where the user is:
  - off: "Off: no Claude, and the views take the terminal's room. On starts Claude in the
    dashboard's own window. Changing it reloads every open dashboard page."
  - on, in the window: "Claude runs in this window's panel. Off ends Claude's conversation at once;
    it stays in Claude Code's own /resume list. Changing it reloads every open dashboard page."
  - on, anywhere else: "Claude runs in the dashboard's own window, not in this tab. Off ends
    Claude's conversation at once; it stays in Claude Code's own /resume list. Changing it reloads
    every open dashboard page."
  - in a replay (both cells disabled): "No terminal in a replay."
- **Refusals and the other states** are the pop-up's own (SETTINGS.md, "Its states"): "Not saved:
  " and the reason under the cells, "Saved. The service has not picked it up yet." in the amber
  style, the "No connection" notice with every control disabled.

## The decisions

### 1. Live, at once, with the pages reloading themselves

**The switch takes effect at once.** The service makes the terminal's parts in every live
instance, whatever the setting says, and the setting opens and closes a gate in front of them. The
page reloads itself when the setting it was served with is not the one in force.

Why at once, and not at the next start:

- A switch that waits for a restart needs a restart the user has no button for. Restarting the
  service from the switch costs a new token, a catch-up read of the log, the actions list's
  start-up step, and the window the service opened with the game, which a restarted service no
  longer owns and so never closes (CLAUDE.md, "Ownership, in memory only").
- The other two live settings already work this way (the one reader, the live look, the message).

Why every route stays registered: the request guard's rule is that every route is named with its
guard at registration (server.py, `route()`). Registering routes while the server runs would make
that rule depend on timing. So the routes, the stream, `enter` and the vendor files are registered
at the start, each behind the guard it has today, and while the switch is off each answers a
plain refusal **after** its guard has run (so a page without the window's key still gets its 403
first).

Why a reload, and not `data-terminal` switched in place as `data-orient` is: the page's policy
carries the style nonce only when the page was served with the terminal on, and a policy cannot be
loosened afterwards (facts above). A page served off cannot draw xterm.js, so turning on needs a
new page. Turning off could be done in place, but it would leave the two wrappers installed and
xterm.js loaded in a page that no longer has the terminal; a reload in both directions is one rule
and leaves every page exactly as a fresh one.

### 2. Turning it off with Claude running

- **The program ends at once, through its job,** as the linger ends it: `idle`, "The terminal was
  switched off.", `terminal.json` written with `running` false first, then the tree ended (at most
  5 s). The end runs on a thread of its own, never under the main loop's lock (the switch is applied
  by the live look, which runs under that lock; holding it 5 s would make every change wait and
  stall the loop).
- **`running` false, so the next start does not ask.** Turning the terminal off is the user's
  choice, not a cut-off; under BUILD-HISTORY §15 ("A waiting Claude. 'Continue or start new' only when a page
  was still open at the restart") a deliberate end gets no question.
- **The conversation stays Claude Code's.** Claude Code keeps its sessions on disk; the dashboard's
  are named "Dashboard" in its own `/resume` list (CONTRACT.md, the command line: `--name` is
  **[seen in the help; not tried]**, and whether a conversation in which nothing was typed is
  listed is **[verify]**; the user's check 4 is the test). The service also keeps the conversation
  id, so `resumable` stays true.
- **No confirmation** (the user's answer, 2026-11-30, shortly before 11:59 AM: off at once). The
  help line says beforehand that Off ends Claude's conversation at once and where it is kept.

### 3. Turning it on

- **The program starts with the window's page, as today.** Off always leaves the terminal `idle`
  with the reason "The terminal was switched off." (from `exited`, `failed` or `missing` too, the
  exit code cleared), and On clears `interrupted` and makes an autostart due (as after the linger);
  the window's page reloads, posts its size, opens the stream, and the attach starts Claude: **always
  a new conversation** with the brief loaded (the user's answer to question 1), also when the
  service found a cut-off run at its start less than 120 s before. Nothing starts while no window's
  page is attached.
- **The other eleven settings are the ones the service started with.** A hand edit of
  `terminal.program` while the service runs still needs a restart, and the log still says so.
- **S4 assumes nothing about what `terminal.brief` holds.** Its path is read at the service's
  start; the file's text is read at each start of Claude (`compose_brief` in `_launch_steps`), so
  a changed prompt file under the same name applies at the next switch-on with no restart.
- **The brief's defaults change with S4-A** (the dashboard's own prompt, committed as `c9d29b0`):
  `terminal.brief` defaults to `"prompts/SCBOT-DASHBOARD.md"` (was `"SCBOT.md"`) and
  `terminal.brief_note` (`terminal.DEFAULT_NOTE`) to exactly "This session was started by the
  dashboard's terminal panel, not typed by the user. Its brief is prompts/SCBOT-DASHBOARD.md, below,
  and it applies to every message in this conversation." A `config.json` that names either keeps
  its own value.
- **The page lays itself out by reloading** (decision 1). The region, the nonce, the vendor files
  and 4b-D's start-up are then exactly a fresh page's.
- **The window keeps or gets its key:** every window `open` and the service open carries a ticket
  from S4 on, the terminal on or off ("The window's key, whatever the switch", below). So the
  window already open when the user turns the terminal on has a key, and its terminal works after
  the reload. (A window opened before S4-A was built has none: it shows the "locked" words once,
  and is closed and opened again with the shortcut; the shortcut alone says "already open". The
  user's checks say so.)

### 4. The control

- **Two joined cells, Off then On,** the pop-up's own radio cells (`.seg`, `.seg__b`), as
  Appearance and Layout are: the look is settled, and a third kind of control in a pop-up of four
  settings would be one too many. Off is first, as on a two-position switch.
- **Label** "Claude terminal" (the panel's own name, "Claude", and the region's).
- **Keyboard:** the group is one Tab stop between Layout and Done; the arrow keys move between the
  cells, and each move is a choice sent at once, as in Appearance and Layout (a choice on its way
  disables the group, so one key press is one change). An arrow key on On can therefore end
  Claude: that is the user's answer (no confirmation), and the help line says so. Tab stays inside
  the pop-up (`showModal()`); Escape closes it.
- **The 18 px floor:** every new text is `--t-s` or `--t-cap`, as the other parts'. No new rule in
  `style.css` but the breakpoint below, and no color.
- **Room:** with four parts, the short window's closer spacing (`@media (max-height: 800px)` in
  `style.css`) applies from **1200 px** high down, so the pop-up and a notice stay in sight on the
  side monitor in landscape. This changes the spacing of S3's pop-up at 1080 px high (the parts
  sit closer); at 1920 px high nothing changes (the user's answer to question 3: yes). In a
  shorter window it still scrolls inside itself: at 1920 x 950 with the notice, and at 1280 x 720
  (`sheets/tight.png`).
- **Both looks, both orientations:** captured; no new color.

### 5. The endpoint

`terminal.enabled` becomes the fourth key `POST /api/settings` writes, by every rule of
SETTINGS.md's "The endpoint" (one key, refuse never repair, the signature before each try of the
rename, written then read back through the live look, `applied`).

- **The value on the wire is a text, `"on"` or `"off"`;** the file holds the JSON `true` or
  `false`, as the setting's own rule requires. So the endpoint keeps one value type ("value is a
  text"), and the page's code keeps comparing texts.
- **The same value:** the file already holding `true` for `"on"`, or `false` for `"off"`, writes
  nothing and answers `changed` false. A file holding `"true"`, `1` or `null`, or no such key, does
  not hold the value: it is written (as for the other three keys, a missing group is made).
- **400** `enabled must be one of: on, off` for any other value, JSON `true` included.
- **409** `a replay has no terminal` in a replay (its `config.json` is a temporary one).
- **The answer** carries `"terminal.enabled": "on"` or `"off"` in `settings` (what the service runs
  with) and `applied` as for the others.
- **The message** keeps `service.terminal` true or false, now the switch in force; it changes
  while the service runs. Nothing else about the terminal goes on the state stream (STATE.md's
  rule): the page learns whether Claude runs only from its own terminal stream.
- **`status`:** `terminal` gains `from` (`"config.json"`, `"default"`, or `"refused"` when the
  file holds a value the switch cannot use, with `refused` beside it in fixed words that name no
  value from the file, as telemetry's `refused`) and `window_key` (true in every live instance);
  `enabled` is the switch in force, and the rest of the block is there whether it is on or off.
  The text form gains one line:

  ```
    Terminal  on (config.json); Claude running for 12 min, the window attached
    Terminal  off (default)
    Terminal  off (config.json); Claude is being ended (3 processes)
    Terminal  off (config.json holds a value the switch cannot use)
    Terminal  none in a replay
  ```

- **`STATE.md`'s message section** says that `service.terminal` can change while the service runs
  and that a page whose `data-terminal` differs reloads itself; its "The terminal" section says
  what off means now (the table in "The design" below).

### 6. Safety

- **Who reaches the terminal is unchanged.** Every terminal route keeps its guard
  (`WINDOW_PRIVATE`, `WINDOW_CHANGE`, `CHANGE` for `enter`), named at registration. The switch only
  adds refusals in front of what the guard lets through.
- **A plain tab can turn the terminal on or off,** as it can change the other settings, and as it
  can stop the whole service (`POST /api/shutdown` is a `CHANGE` route too): anything that holds
  the page's token could already end Claude. Turning it on lets the tab reach nothing; Claude starts
  only when the window's own page attaches, with the program the settings name.
- **No program the settings did not name:** the program and its arguments are the ones the
  service read at its start; no request carries one.
- **No program running with the switch off,** by three checks, each tested: the gate is closed
  inside the terminal's own lock before the run is ended, so a start, a key or an attach that got
  past the route's check a moment earlier is refused there; a start already under way when the
  switch goes off is given up (the token, and the `Session`'s stop during a start); and the run is
  ended through its job, which takes everything it started.
- **The window is not held open by a switched-off terminal:** `busy()` says no while off, so the
  window the service opened with the game closes as usual after the game.

### 7. Tests and stage order

"Tests that must exist" and "Stages" below.

## The design

### What off and on mean for each part (live instance)

| Part | On | Off |
| --- | --- | --- |
| `Terminal`, its `ByteStream`, the `WindowKey` | made at the start in every live instance | the same objects, made at the start |
| `POST /api/terminal/in`, `size`, `start`, `stop` | as today | after the guard, 503 `{"error": "the terminal is off"}` |
| `GET /api/terminal/out` | as today | after the guard, 503 `{"error": "the terminal is off"}`, before any header; readers attached at the switch are ended |
| `POST /api/terminal/enter` | as today | as today (the window's key, whatever the switch) |
| `/vendor/xterm/*` | served | 404 |
| The page's policy | a fresh style nonce in each page | no nonce (today's string) |
| `data-terminal` on a page served now | `on` | `off` |
| `service.terminal` in the message | true | false |
| `GameWindow`'s ticket, drop, hold | given | given; the hold (`busy()`) says no |
| `status` `terminal` | `enabled` true and the run's figures | `enabled` false and the figures of the last run (its processes falling to 0) |

A replay makes none of these, as today: every terminal route is a 404, `data-terminal` comes from
`--terminal` (layout only), and `terminal.enabled` in the replay's own `config.json` is not read
while it runs.

### The service (`scdash/service.py`)

- **`self.term_on`**, the switch in force: from `terminal.enabled` at the start (`load_settings`'
  judgment), then from the live look. `_page_vars()` and `_service_block()` read it, not
  `self.settings`.
- **`_setup_terminal`** makes the stream, the `Terminal` and the `WindowKey` in every live instance
  (no longer only when enabled), and the `Terminal` starts switched on or off as `term_on` says.
  `_register` registers the routes, the stream, `enter` and `serve_xterm()` whenever the terminal
  exists, and tells the server the switch (`set_terminal`). `GameWindow` gets the ticket, the drop
  and the hold whenever the key exists.
- **The live look** gains `config.terminal_switch(obj)` beside `page_setting`, and
  `_take_terminal(on, given)` beside `_take_page`, in live mode only. Judged by the start's rule:
  `true` is on; `false`, no key, no group are off; anything else (`"true"`, `1`, a `terminal` that
  is not an object) is **off, with a note in the log and `status`'s `from` `"refused"`** (fails
  closed, as the telemetry switch does). A damaged or unreadable file changes nothing, as for the
  theme. **A missing `config.json` also changes nothing for the switch** (one log line; review
  T104 C): the theme takes its defaults then, but the switch goes off only from a file that was
  read and judged, so an editor or a tool that deletes and writes the file again cannot end a
  conversation. The next start reads a missing file as off, as today.
- **The first look runs before the server exists and before `terminal.begin()`** (`run()` calls
  `_refresh_theme()` before `Server(...)`, `_register` and `begin()`). `_take_terminal` works then,
  as `_take_page` does: with `self.server` None it sets only `term_on` and the terminal's and the
  stream's switch, and `_register` then tells the server and builds `page_vars` from `term_on`.
  `Terminal.switch` before `begin()` sets its flags and starts no thread (`begin()` publishes).
- **`_take_terminal`**, under the main lock (where the look runs), when the value differs. **The
  order, in both directions: the terminal and the stream's gate first, then `term_on`, then the
  page-facing parts last** (review T104 B):
  - **off:** `self.terminal.switch(False)` (the gate inside the terminal's lock, then the run ended
    on its own thread), the stream's gate closed (which ends its readers), `term_on` false, the
    server's switch, `page_vars` replaced whole, one log line ("terminal off (was on)"), `_dirty`;
  - **on:** `self.terminal.switch(True)`, the stream's gate opened, `term_on` true, the server's
    switch, `page_vars` replaced whole, the log line, `_dirty`. (The terminal before the gate: a
    reader that attaches in between finds `_off` already false and gets its autostart.)

  `page_vars` is built from `term_on` (`_page_vars()` reads it), so it must come after `term_on`;
  otherwise every page is served the old value while the message says the new one. It is replaced
  before the message that carries the change can go out (the message is sent later in the same
  turn, or by `_after_change` after the look), so a page that reloads on that message is served the
  new value.
- **The route's own check:** `_terminal_route` answers 503 `the terminal is off` when `term_on` is
  false, after `_closing`'s 503; `_terminal_enter` is not checked. The terminal's own check is the
  one that closes the race; this one only saves the work.
- **The restart notice:** `_setting_digests` digests the `terminal` group without its `enabled`
  key (a group that is not an object is digested whole, as today), and a remainder that is empty
  counts as no group at all. So flipping the switch logs no "restart is needed", the endpoint
  making a `terminal` group that holds only `enabled` logs none either (review T104 E), and
  changing `terminal.arguments` still does.
- **The endpoint:** `SETTING_KEYS` gains `terminal.enabled`; `setting_value` takes `"on"` and
  `"off"` for it; `_write_setting` stores `True` or `False` and compares with `is` (a stored `1` or
  `"true"` is another value); the 409 for a replay comes before the write; `_settings_in_force`
  gains the key as `"on"` or `"off"`; the log line names the value as the file holds it (`true`).
- **`status`:** `_terminal_status` gives `{"enabled", "from", "window_key", ...}` in a live
  instance (`Terminal.info()` plus those, and `refused` with `from` `"refused"`), `{"enabled":
  false}` in a replay. The `Terminal` line is made by one formatter from that block.

### The server (`scdash/server.py`)

- **`Server.set_terminal(on)`** and `terminal_on`, False until told (fails closed: a server whose
  owner never said the terminal is on serves no vendor file). A vendor file answers 404 while
  `terminal_on` is false.
- **The nonce and `data-terminal` come from one copy of `page_vars`** (review T104 F): `_file`
  takes `vars = self.page_vars` once, fills the placeholders from it, and makes a nonce only when
  `style_nonce` (xterm.js is served at all) and `vars.get("terminal") == "on"`. So no page is served
  `on` without a nonce, or `off` with one, while the switch changes.
- **`ByteStream.set_gate(open)`**: closed, `_join` refuses with `Refused(503, "the terminal is
  off")`, the gate is looked at again under the stream's lock when a reader attaches (beside
  `admit`, so a request that joined just before the gate closed never becomes a reader), and
  closing it ends the readers attached now, with no last event (as `end_readers()`). Open is the
  default, so a `ByteStream` made alone (the stream's own tests) behaves as today.
- No guard changes. `route()` and `stream()` are called at the start only, as today.

### The terminal (`scdash/terminal.py`, `Terminal`)

- **`switch(on)`**, the one way in:
  - off, under its lock: `_off` true, then `_end_run(WHY_OFF, linger=True)` **whatever the state**:
    with a run current or starting it ends that run; with nothing running (`idle`, `exited`,
    `failed`, `missing`) it still sets `idle`, `WHY_OFF`, the exit code cleared, `_interrupted` and
    `_running_flag` false (review T104 A: `_attached` autostarts only from `idle`, so without this
    an On after Claude had ended by itself would start nothing). Then `stream.new_run()`, so an On
    never replays the ended conversation's last screen and none of it stays in memory while off.
    Outside the lock, on a thread of its own named `scdash-terminal-off`, `_finish_end(rec)`
    (`terminal.json` with `running` false first, then the tree, if there is one). Returns at once.
  - on, under its lock: `_off` false, `_interrupted` false and `_visit_used` false (the next reader
    gets an autostart of a new conversation, the user's answer 1, also within 120 s of a start that
    found a cut-off run), the status published.
- **`close()`** at the service's stop also joins the `scdash-terminal-off` thread, at most
  `STOP_SECONDS` (review T104 H), so "the terminal ended first at the stop" still holds when the
  stop comes during an off.
- **`WHY_OFF = "The terminal was switched off."`**, a fixed text like `WHY_STOPPED`.
- **Refused while off, under the lock:** `start` and `stop` (503 `the terminal is off`), `keys`
  and `size` (the same), and the autostart in `_attached` (no start). `_launch_steps` already gives
  up a start whose token changed; `switch(False)` bumps it through `_end_run`.
- **`busy()`** says no while off.
- **`info()`** gains nothing of its own; the service adds `enabled`, `from` and `window_key`.
- **`begin()`** runs in every live instance; with the terminal off, a `terminal.json` that says
  `running` true still makes `interrupted`, which is dropped after 120 s as today, or by an On
  (above). With the terminal on at the start it is answered in the window, as today.

### The window's key, whatever the switch

The `WindowKey` exists in every live instance, and **`enter` works with the terminal off.**

- `open` hands the window a ticket whenever the instance's `status` says `terminal.window_key` true
  (not `terminal.enabled`), so every window it opens holds a key, and so does every window the
  service opens with the game.
- The page posts its ticket to `enter` whenever it took one from the address and its mode is live,
  before anything else, the terminal on or off (4b-D posts it only with the terminal on).
- Why: with the key tied to the switch, a window opened while the terminal was off would show
  "locked, open it again" the moment the user turned the terminal on, and the switch would not do
  what it says. The key changes nothing about who may reach the terminal: it is still given only
  through the browser's command line, once, to the window's own profile.
- Turning the terminal off keeps `window.json` and the key, so off, on again keeps the window's
  terminal working without a new ticket.

### The page (`web/app.js`, `index.html`, `style.css`)

- **The reload rule,** in `render()`, right after the service-id check: in live mode, when the
  message's `service.terminal` is a boolean that differs from the served `data-terminal`, the page
  closes its stream and reloads. A page less than 3 s old waits until it is 3 s old and looks again
  at the newest message, so a page can never reload more often than every 3 s. The page keeps
  nothing in storage for it.
- **The ticket:** posted to `enter` in live mode whenever one was taken, the terminal on or off
  (above). 4b-D's other start-up steps stay under `TERM_ON`.
- **The fourth part** of the pop-up, after Layout, in `index.html`:

  ```html
  <section class="set__part" aria-labelledby="set-term-h">
    <h3 class="cap" id="set-term-h">Claude terminal</h3>
    <div class="seg" role="radiogroup" aria-labelledby="set-term-h">
      <label class="seg__b"><input type="radio" name="terminal" value="off"><span>Off</span></label>
      <label class="seg__b"><input type="radio" name="terminal" value="on"><span>On</span></label>
    </div>
    <p class="set__msg" id="set-term-err" role="alert" hidden><svg class="i"><use href="#i-stop"/></svg><span id="set-term-err-t"></span></p>
    <p class="set__msg set__msg--warn" id="set-term-msg" hidden><svg class="i"><use href="#i-warn"/></svg><span id="set-term-msg-t"></span></p>
    <p class="set__help" id="set-term-help"></p>
  </section>
  ```

  and in `style.css` the short window's block moved from `@media (max-height: 800px)` to
  `(max-height: 1200px)`, its comment updated. No other rule: the part is drawn by the pop-up's own
  `.set__part`, `.seg`, `.set__msg` and `.set__help`.
- **The script:** `SET_GROUPS` gains `terminal: "terminal.enabled"`, `SET_NAMES` "Claude terminal";
  `settingsOf` reads `svc.terminal` (a boolean, else the message is not used) as `"on"` or
  `"off"`, and `svc.mode`; `settingNow` and `lineOf` know the key. In a replay both cells are
  disabled and the help line says so.
- **Off and On are sent on the click** through `sendSetting`, as the other groups' cells are: no
  confirmation, no second step (the user's answer to question 2).
- **The help line** is written by the page from the message and from whether the page is the
  window with a terminal panel (4b-D's `TERM_ON` and a panel that is not "locked"): wording in
  "What the user sees". It needs nothing from the terminal's own status.
- **Text from the service is set as text,** as everywhere.

### `config.example.json`, the docs

- `_terminal` says that `enabled` is read while the service runs and written by the settings pop-up,
  and that the other keys are read at the start. The value stays `false`. Its `brief` and
  `brief_note` take the new defaults (decision 3).
- `STATE.md`: "The terminal" opens with the table above instead of "None of it exists with
  `terminal.enabled` false"; the settings table's `enabled` row says "live (stage S4)"; the endpoint
  table gains the 503s; the message section's `service.terminal`; `POST /api/settings` gains the
  key, its values and the 409.
- `dashboard/CLAUDE.md`, `README.md`: the switch, in blocks of their own.
- SETTINGS.md's "Not in it" line ("the terminal's switch (stage 4b's, and it needs a restart
  today)") points here. **For the lead to apply**: this design edits no other file.

## What fails, and what happens

| Case | What happens |
| --- | --- |
| The tree does not end within 5 s after off | The terminal's state is `idle` already; `Session.stop`'s own warning is logged; `status` shows the processes until they are gone. The job ends them when its last handle closes. |
| The service stops while the tree is being ended | `close()` joins the `scdash-terminal-off` thread (at most 5 s), so the tree is gone before the server stops; past that the job ends it when the process exits. `terminal.json` says `running` false already. |
| The switch flips twice while a run is ending | Each `switch` takes the lock; a second off finds no run; an on clears `_off`, and the ending run's `on_exit` belongs to an old token and changes nothing. A new run starts only when a reader attaches. |
| A start request passed the route's check, then off | `Terminal.start` refuses inside its lock (503). |
| A start was under way when off came | `_end_run` bumps the token; `_launch_steps` gives it up; a `Session` stopped during its start ends what it started. |
| A reader joined the stream just as the gate closed | The gate is looked at again under the stream's lock at the attach: the request ends with no event. |
| `config.json` is half-saved (damaged) or held | Nothing changes until a look can read it. |
| `config.json` is missing (deleted, or between a delete and a new write) while on | The switch stays on, with one log line; the theme takes its defaults as today. The next start reads a missing file as off. |
| `config.json` holds `"enabled": "yes"` (a hand edit) while on | Off, with one note in the log ("setting 'terminal.enabled' must be true or false; the terminal is off"), `status` `from` `"refused"` and its line "off (config.json holds a value the switch cannot use)". The same as at the next start. |
| The page's reload races the change | `page_vars` is replaced before the message goes out; a page younger than 3 s waits, so no loop. |
| The window was opened before S4-A was built (no key) | After on, its panel says "locked"; the user opens the window again with the shortcut, once. |
| A plain tab turns it off while the user types in the window | The window's page reloads without the region; Claude has ended, its conversation in Claude Code's `/resume` list. No confirmation, by the user's answer. |

## Deliberately left out

- **The other eleven terminal settings live.** Their changes need a restart, as today, and the log
  says so. Making `program` live would mean a running conversation's program can differ from the
  file's; the switch is all the user asked for.
- **A service restart from the switch.** See decision 1.
- **xterm.js loaded into a page served off.** The policy forbids it; see decision 1.
- **Whether Claude runs, on the state stream.** STATE.md's rule keeps the terminal off the state
  stream that every page with the token reads; with no confirmation, nothing in the pop-up needs it.
- **A confirmation before Off.** Designed first and dropped by the user's answer (question 2).

## Tests that must exist

Each written so that it can fail: the rule each one guards is named, and the build's report says
which of them it saw fail with the rule taken out (a mutation each).

**S4-A, the service** (`tests/test_terminal_switch.py`, new; real instances through
`tests/terminal_host.py` with the stand-in, the window's key from `test_service_helpers.window_cookie`):

1. On from off through `POST /api/settings` `{"key": "terminal.enabled", "value": "on"}`: the
   file holds `"enabled": true` inside `terminal`, every other key and `_` comment in order; the
   answer's `settings["terminal.enabled"]` is `"on"`, `applied` true; the next message's
   `service.terminal` is true; `GET /` is served `data-terminal="on"` with a nonce in its policy;
   `/vendor/xterm/xterm.js` is 200; with the key, the stream attaches and the stand-in starts with
   `--session-id` (a new conversation). *Fails without the live look's terminal step.*
2. Off with the stand-in running: the answer 200; the stand-in's processes gone within 6 s (job
   accounting 0); `terminal.json` `running`
   false; the reader attached ends; `/api/terminal/in` with the key and `GET /api/terminal/out` each
   503 `the terminal is off`; without the key each 403 (the guard first); `GET /` served `off`, no
   nonce; the vendor file 404; the next message `service.terminal` false.
3. Off, then on: the first reader gets an autostart (*fails without `_visit_used` reset*), not a
   resume; `status`'s `resumable` true. The same from a stand-in that **exited** by itself (code 7)
   and from a **failed** start (a stand-in ending at once), each with nothing running at the off
   (*fails when off leaves `exited` or `failed` in place*, review T104 A); and from `interrupted`
   (an instance started with `terminal.json` saying `running` true, then off and on within 120 s):
   a new conversation, not the two choices.
4. Off, then a service restart, then on: no `interrupted` (*fails if off leaves `running` true*).
5. The race, with `Terminal` alone and a made-up `Session` (as `TheRules`): `switch(False)` then
   `start(False)` is 503; `_attached()` after it starts nothing; `keys` is 503. A start whose
   `Session.start` blocks, then off, then released: nothing left running, state `idle`. A running
   `Session` whose `stop` takes 3 s: `switch(False)` returns within 0.2 s, and in a service run in
   the test process with `terminal.Session` patched to that class (the service has no seam for
   it), a second settings change posted during those 3 s answers within 1 s (*fails when the tree
   is ended under the main lock*). The service's stop during those 3 s returns only after the
   stop of the made-up `Session` (`close()` joins the off thread, review T104 H).
6. The stream's gate alone: a reader that passed `_join` before the gate closed does not attach
   (hold it between `_join` and the attach with a patched `admit`).
7. `busy()` false while off, true again after on with a recent key; with the window opened with the
   game and the game gone, the close is not held while off.
8. The same value: `true` in the file and `"on"` sent: `changed` false, the file's time unmoved;
   `"true"` (a text) in the file: written as `true`; no `terminal` group and `"off"` sent: the
   group is made holding `"enabled": false`.
9. 400 for `"yes"`, `true` (JSON), `""`, a 33-character text; 409 in a replay; the guard's refusals
   as for the other keys.
10. The live look by hand: `"enabled": true` written to the file while off turns it on within one
    look; `"enabled": "yes"` while on turns it off with the note and `status` `from` `"refused"`;
    a damaged file changes nothing; **a deleted file while on changes nothing** (the stand-in still
    runs two looks later; review T104 C); a start with `"enabled": true` is on from the first look,
    which runs before the server and `begin()` (review T104 G). **After every path** (the endpoint
    each way, a hand edit each way, the first look, a deleted file, a refused value), the
    `data-terminal` that `GET /` serves and whether its policy has a nonce agree with the next
    message's `service.terminal` (*fails with the "on" order of the first draft*, review T104 B and
    F).
11. The restart notice: flipping `enabled` by hand logs no "restart is needed"; the endpoint
    writing `"on"` into a file with no `terminal` group logs none (review T104 E); changing
    `terminal.arguments` logs it for `terminal`.
12. `enter` with the terminal off: a good ticket gets the key (*fails with `enter` gated*); `open`
    against a live instance with the terminal off writes a ticket (`test_open.OpenerTicket`,
    changed on purpose); the service's own opener hands one with the terminal off
    (`test_window_game.TicketWithTheGame`, changed on purpose).
13. `status --json` and the text line, in the five forms of decision 5 (`test_cli.py`): the
    formatter given a made-up block for each, and real instances for on, off and the replay ("being
    ended" lasts well under a second on a real instance, so it is not caught live).
13b. The brief's new defaults: `config.DEFAULTS["terminal"]["brief"]` is
    `"prompts/SCBOT-DASHBOARD.md"` and `terminal.DEFAULT_NOTE` is the exact text of decision 3; the
    tests that pin the old ones change on purpose; with no `config.json`, the stand-in's brief file
    starts with that note and holds the prompt file's text.
14. Idle cost: a live instance with the terminal off, before and after S4-A, 5 minutes, one page:
    private working set within 1 MB, no thread busy (the terminal's timer thread sleeps with nothing
    due). Measured and written down, not a unit test.

Existing tests that change on purpose, each named in the report: the 4b-B and 4b-C tests that
expect 404 for the terminal routes with `enabled` false (now 503 after the guard, and `enter` 200);
`test_server`'s vendor tests (`set_terminal(True)`); the tests that pin the brief's old defaults;
and the 4b-C review's (T083) rows for the off case, which stop holding on purpose:
P2 (`test_open.TicketThroughOpen.test_with_the_terminal_off_no_fragment_and_no_file`: now a
ticket and a fragment with the terminal off), W1 (`test_window_game.TicketWithTheGame` and
`test_window_key.OffAndReplay.check_today`: the ticket, drop and hold given with the terminal off),
M46 (`test_window_key.OffAndReplay.test_13_off`: vendor files 404 and no nonce while off, but
registered; `test_13_a_replay_with_the_terminal` unchanged), R10 (`OffAndReplay`'s hold test: the
hold given, and saying no while off).

**S4-B, the page** (`tests/test_page_browser.py`, `test_page_static.py`, `test_page_terminal.py`):

15. The reload: a page served off gets a message with `service.terminal` true and reloads once
    (navigations counted over the DevTools protocol); a page that keeps getting the served value
    for 10 s never reloads; a page under 3 s old reloads no sooner than at 3 s. *Fails without the
    age rule when `page_vars` is stale.*
16. The ticket posted with the terminal off: a page opened at `/#t=<ticket>` on an instance with
    the terminal off makes exactly one request under `/api/terminal/` (`enter`) and none under
    `/vendor/` (4b-D's test 1, changed on purpose), and its address has no fragment before it.
17. The switch with real pointer events: On from off, the page reloads, the region is there and
    the stand-in prints into the panel. Off with the stand-in running: exactly one post at the
    click, nothing asked; the page reloads without the region and the stand-in is gone within 6 s.
18. The arrow keys: focus on the checked On cell, Left: one post (`"off"`), the group disabled
    until the message carries it, so a second Left meanwhile sends nothing.
19. The help line, in the window with the panel running, in a plain tab, off, and in a replay
    (both cells disabled): each of the four wordings of "What the user sees", set as text; the two
    "on" wordings say that Off ends Claude's conversation at once and name `/resume`.
20. Twelve Tab presses stay inside the pop-up, and the group is one stop.
21. No text under 18 px in the pop-up at 1920 x 1080, 1080 x 1920 and 1280 x 720, with the notice
    and without; at 1920 x 1080 the box does not scroll with the notice (*fails with the closer
    spacing at 800 px*).
22. Static: no color literal, no `--c-` in `app.js`, the new texts set as text.

## Stages

Two stages, each one Worker in one context, each reviewed before the next.

| Stage | Owns | Goes after | Beside |
| --- | --- | --- | --- |
| S4-A, the service | `scdash/service.py`, `scdash/server.py` (the switch, the gate, the nonce from one `page_vars` copy; not the guard), `scdash/terminal.py` (`Terminal`, and `DEFAULT_NOTE`), `scdash/config.py` (`terminal_switch`, and the `terminal` defaults' `brief`), `scdash.py` (the ticket's condition in `cmd_open`, the `Terminal` line of `status`), `config.example.json` (`_terminal`), `STATE.md`, `dashboard/CLAUDE.md`, `dashboard/README.md` (blocks of their own), `tests/test_terminal_switch.py` (new), the changes on purpose in `test_terminal_service.py`, `test_window_key.py`, `test_server.py`, `test_open.py`, `test_window_game.py`, `test_cli.py`, and the tests that pin the brief's defaults | 4b-D (`T028`) on `main`: it changes `test_window_key.py` and the docs | 6b-C (`T032`), which owns the page's files, `test_page_static.py`, `test_page_browser.py` and a block of `dashboard/CLAUDE.md` ("The page"): the two share only `dashboard/CLAUDE.md`, each in a block of its own, so the lead merges that file when the second lands (or runs them one after the other) |
| S4-B, the page | `web/app.js`, `web/index.html`, `web/style.css` (blocks of their own, and the short window's breakpoint), `tests/test_page_browser.py`, `test_page_static.py`, `test_page_terminal.py` (changes named), the captures | S4-A and 6b-C (`T032`) on `main`: both own the page's three files | nothing that owns a page file |

Not to touch, in either: `MOZA.xml`, `tools/regen_cards.py` and `web/rig/`, `design/avionics/`,
`BUILD-HISTORY.md`, SETTINGS.md and this file (say in the report what turned out wrong in them),
`web/vendor/`, `scdash/windowkey.py`, `scdash/window.py`, the guard in `server.py`. Port 47826, the
live data folder, the real private folder and the real `claude` are never used; every program a
test starts is `terminal_standin.py`; nothing shows a window.

### The brief for S4-A

- **Role:** Worker. **Goal:** `terminal.enabled` live in the service, written by
  `POST /api/settings`, with no program running while it is off, and every window opened with a key;
  and the brief's new code defaults: `terminal.brief` `"prompts/SCBOT-DASHBOARD.md"` (`config.py`,
  `DEFAULTS["terminal"]`, about line 80) and `terminal.DEFAULT_NOTE` exactly "This session was
  started by the dashboard's terminal panel, not typed by the user. Its brief is
  prompts/SCBOT-DASHBOARD.md, below, and it applies to every message in this conversation.", with
  the tests that pin them and `config.example.json`'s values and text.
- **Read first:** root `SCBOT.md`, "How I work" and "What counts as known"; `prompts/SCBOT-WORKER.md`;
  this file whole; SETTINGS.md, "The endpoint"; `dashboard/STATE.md`, "The terminal";
  `dashboard/CLAUDE.md`, "Stage 4b-B", "Stage 4b-C", "Stage 4b-D" and "The settings pop-up";
  `service.py`'s `_setup_terminal`, `_register`, `_look_at_theme`, `_take_page`, `_api_settings`,
  `_write_setting`, `_setting_digests`; `terminal.py`'s `Terminal`; `server.py`'s `Hub._join`,
  `ByteStream.serve`, `serve_xterm`, `_file`; `tests/terminal_host.py`, `test_service_helpers.py`.
- **Files:** S4-A's row of "Stages".
- **Rules easy to break:**
  1. The tree is never ended under the main lock: `switch(False)` returns at once.
  2. The gate is closed inside the terminal's lock before the run is ended, and looked at again at
     the stream's attach.
  3. Every route is registered at the start with its guard as today; the off answers come after
     the guard.
  4. The order in `_take_terminal`, both ways: the terminal and the stream's gate, then `term_on`,
     then the server's switch and `page_vars` last, all before the message that carries the change.
     The nonce and `data-terminal` come from one copy of `page_vars`.
  4b. The first look runs before the server exists and before `terminal.begin()`: `_take_terminal`
     works with `self.server` None, and `Terminal.switch` before `begin()` starts no thread.
  5. Off writes `running` false before the tree is ended (`_finish_end`'s order), sets `idle` with
     its reason whatever the state, and `close()` joins its thread. On clears `interrupted`.
  5b. A missing `config.json` changes nothing for the switch; a refused value is off and says so in
     `status`.
  6. Only `enabled` is live; the program and its arguments are the start's.
  7. Write, then read back: the running switch is set by the live look only, never from the request.
  8. Fails closed: a value that is not `true` is off; a server not told is off.
  9. `enter` and the ticket do not depend on the switch.
- **If the context runs short:** stop after the service and the terminal with tests 1 to 11 (the
  switch by hand edit and by the endpoint); the ticket's condition, `status`'s line and tests 12 to
  14 are a clean second half. The suite passes at that point.
- **Done when:** the new tests pass and the whole suite passes, with the count before and after;
  tests 2, 3, 5, 6 and 10 each seen to fail with their rule taken out (say how); the idle
  measurement of test 14 written down; the formatter's five forms of the `Terminal` line, and
  `python dashboard/scdash.py status` on test instances for on, off and a replay, pasted as text
  in the report.
- **Report:** under 6,000 characters: each "done when" line, the files, the tests changed on
  purpose and why, what is not proven.

### The brief for S4-B

- **Role:** Worker. **Goal:** the fourth part of the pop-up (applied on the click, no
  confirmation: the user's answer), its help lines, the reload rule, the closer spacing below
  1200 px, and the ticket posted whatever the switch.
- **Read first:** as S4-A, plus SETTINGS.md's "The pop-up"; the 4b-D block of `web/app.js`
  (`termTakeTicket`, `termStart`, `TERM_ON`, the "locked" state); the mockup in
  `dashboard/data/design/settings/s4/` (`mock.html`, `mock_s4.js`: the wording).
- **Files:** S4-B's row of "Stages".
- **Rules easy to break:**
  1. The help line says, in both "on" wordings, that Off ends Claude's conversation at once and
     that it stays in Claude Code's own `/resume` list: it is the only warning there is.
  2. The reload never loops: the 3-second age rule; replay pages never reload for it.
  3. The ticket leaves the address before the first request, and is posted once.
  4. One key press is one change: the group is disabled while its choice is on its way.
  5. The pop-up's refusals are worded in the pop-up; text from the service is set as text.
  6. No color literal, no token name in `app.js`, nothing under 18 px; boxes measured on the
     screen go through `drawnScale()` (none should be needed).
- **Done when:** the new tests pass and the whole suite passes; tests 15, 18 and 21 each seen to
  fail with their rule taken out; the real page's captures of every state in "What the user sees",
  both looks, 1920 x 1080, 1080 x 1920 and 1920 x 950, looked at beside the mockup's sheets, in
  `dashboard/data/design/settings/s4/real/` with an `index.html`.
- **Report:** as S4-A's.

## The user's checks after the build

Only the user can do these; the lead walks them at the real window with the real Claude Code.

1. The live `config.json` has the terminal on (the lead's step after 4b-D). Open the pop-up in the
   dashboard window: Claude terminal shows On, and the help line says Claude runs in this window's
   panel.
2. Off, with Claude running: nothing asks; the page reloads at once, the region is gone, and no
   `claude.exe` is left (Task Manager). The help line said beforehand that Off ends the
   conversation.
3. On: the page reloads and Claude is up with the dashboard's prompt, nothing typed. (If this
   window was opened before S4-A was built, the panel says to open it again: close the window,
   then open it with the shortcut, once; the shortcut alone says "already open".)
4. In Claude, `/resume`: the conversation from before the switch is in the list.
5. From a plain tab: the switch works both ways; the help line says Claude runs in the
   dashboard's own window.
6. The pop-up at the side monitor in landscape: all four parts in sight without scrolling; the
   switch readable from the seat.

## How to attack it

- **The race.** Flip the switch 50 times as fast as the endpoint takes it, with the window's page
  attached and the stand-in starting; afterwards no stand-in is left, the state matches the file,
  `terminal.json` says `running` false whenever the switch is off. Post `start` and keys in a tight
  loop while switching off.
- **The gate.** Hold a stream request between `_join` and the attach across a switch-off.
- **The reload.** Serve a stale `data-terminal` (patch `page_vars` to lag) and watch for a loop;
  flip twice within 3 s.
- **The file.** Every hostile `config.json` of SETTINGS.md's list under this key: `"enabled":
  "true"`, `1`, `null`, a `terminal` that is a list, the key twice, `terminal` twice.
- **The key.** With the switch on, try every terminal route from a page that has the token and no
  key: nothing but 403s. Turn the switch on from that page: still 403s.
- **The window with the game.** Game ends, switch off, the window closes on time; switch on with
  a key typed a minute ago, the close is held.
- **Measure** the idle cost of a live instance with the terminal off before and after S4-A.

## Decisions

The user's: asked with the recommendation first, **answered on 2026-11-30, shortly before 11:59
AM** (through the lead). Both stages are built to the answers.

| # | Question | Recommendation | The other way, and what it costs | The user's answer |
| --- | --- | --- | --- | --- |
| 1 | When the terminal is turned back on, does Claude start a new conversation or ask "continue it / start a new one"? | A new conversation, as after closing the window; the last one is in Claude Code's own `/resume` list, named "Dashboard". | Ask each time (4b-D's two choices): one more key after every switch-on. | **A new conversation** (the recommendation). |
| 2 | Turning it off while Claude is running: ask first? | Ask, in the pop-up, with "Keep it on" focused. | Apply on the click like the other settings: one click, or an arrow key, ends a conversation in progress. | **Off at once, no confirmation** (not the recommendation). The help line says plainly that Off ends Claude's conversation, which stays in Claude Code's own `/resume` list. |
| 3 | With four settings, the pop-up's parts sit closer below 1200 px high (was 800), so the whole pop-up stays in sight on the side monitor in landscape. | Yes: with the closer spacing the "No connection" notice fits at 1920 x 1080 (`sheets/tight.png`). | Keep S3's spacing at 1080: the pop-up scrolls inside itself when a notice shows. | **Yes** (the recommendation). |

Made by this design, open to change:

| Decision | Why |
| --- | --- |
| Live, with the routes always registered and a gate after the guard. | Decision 1; the guard's rule holds. |
| A reload in both directions, not `data-terminal` in place. | The policy's nonce; one rule. |
| The window's key exists and `enter` works with the terminal off; `open` always hands a ticket in a live instance. | Otherwise the switch's On shows "locked" in the window the user is looking at. Who may reach the terminal does not change. |
| Off writes `running` false and leaves `idle` with its reason whatever the state; On clears `interrupted`. | A deliberate end, BUILD-HISTORY §15; and the user's answer 1 (always a new conversation), the lead's reading of it for an On within 120 s of a cut-off run. |
| A missing `config.json` changes nothing for the switch. | Review T104 C: a delete-and-write by an editor or a tool must not end a conversation. |
| A plain tab can turn the terminal on or off. | As it can every setting, and as it can stop the service; it reaches nothing either way. |
| A refused `enabled` read live is off, with a note. | The start's rule; fails closed, as the telemetry switch. |
| `"on"` / `"off"` on the wire, `true` / `false` in the file. | One value type at the endpoint and in the page. |
| A replay refuses the key (409). | A replay has no terminal. |
| Off then On cells, label "Claude terminal". | The pop-up's own control; the panel's own name. |

## Considered and turned down

- **At the next start, with a "restart needed" help line.** No button restarts the service, and a
  restart costs the token, the catch-up, the actions step and the ownership of the window opened
  with the game.
- **The switch restarting the service by itself.** The same costs, and a stop that ends Claude for
  every change.
- **Registering the terminal routes when the switch turns on.** Routes registered while the server
  runs make the guard's rule a matter of timing; a gate after the guard is the same refusal with
  none of that.
- **A plain 404 while off.** The routes exist; 503 with a reason says what is going on to a page
  that was served on a moment ago.
- **Loading xterm.js into a page served off,** with a nonce in every page's policy. It widens the
  policy of every page for a page that may never turn the terminal on, and leaves the wrappers
  behind when it is turned off.
- **A switch control (`role="switch"`) instead of the two cells.** A new kind of control in a
  pop-up whose other choices are cells, which already have the keyboard behavior.
- **A confirmation before Off** ("Keep it on" / "Turn it off" under the cells, the first design's).
  Turned down by the user on 2026-11-30: off at once. With it went the page's need to know
  whether Claude runs.
- **Whether Claude runs, sent on the state stream.** It puts the terminal's state on the stream
  every page with the token reads, against STATE.md's rule, and nothing needs it now.
- **Making the other eleven settings live at the switch-on.** Not asked for; a running
  conversation's program could then differ from the one it was started with.
