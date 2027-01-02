# The session recorder in the service (stage R3)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 6420-6652. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The switch; the reader follows the switch; `classify(pid)`; open and close
- The emits; the `svc` words; the stop; the start-up sweep; `status.record`
- Known limit: a switch flip drops a press not yet taken; a switch-on in the middle of a run; tests
- Measured (stage R3)
- The closing state on the page (plan T539 stage K2)

## The session recorder in the service (stage R3, 2026-12-04)

Built by T227 from T220's design (§4.2, §4.5 to §4.8, §6), reviewed by T259, fixed by T268 (with
T262's ruling L1, the `tel` line's `vtol`), the fix round confirmed by T259 [built and tested
over the fakes; measured in-process
with the game stand-in, the played stream and a stand-in rig backend; not yet run with the game].
All of it is one block of `service.py` (`_setup_record` to `_rec_status`, `page_projection`,
`iso_ms`, the constants `REC_OFF_WORDS`, `REC_LOOK_SECONDS` 1.0, `REC_KEYS_SECONDS` 10.0,
`REC_EVENT_WORDS`) and one-line calls at the hooks.

- **The switch.** `record.enabled` as `config.record_setting` judged it at the start (a refused block:
  off, one WARNING "recorder: off (<words>)", the words in `status.record.why_off`), then read live in
  `_look_at_theme` (`_rec_take_switch`; a missing or damaged file changes nothing): off closes the open
  recording at once ("switched off"), on opens one at once when the game runs ("switched on"). `record`
  is left out of the restart notice (`_setting_digests`). A replay never records. **Off means nothing:**
  no `Recorder` made or called, the rig reader made without sink, `classify` or `say`, no file, no
  `data/record`.
- **The reader follows the switch.** The sink is fixed when a `RigReader` is made, so the service's
  own reader is made again whenever its sink differs from the switch (`_rec_follow_reader`, at the top
  of `_rig_turn` and at the switch): the old one stopped (it ends within a poll), the new one started
  in that turn while the game runs, with its own settle window and a `found` / `held` pair. A reader a
  test hands in is left as it is. With the sink: `sink=` the service's `_rec_sink` (forwards to
  `Recorder.emit` only while a recording is asked for), `classify=` `_rec_classify`, `say=` the
  service's `log.warning` (T239 item 4).
- **`classify(pid)`**: "none" (no foreground window), "dash" (the process of the window the service
  opened, read each turn from GameWindow's own record `_own` [verify: a browser that hands its window to
  another process shows as "other"]), "game" (the probe's `game_pids` as the last turn read them),
  "other", or "unknown" when the game's ids are not known. Two references read; no id leaves it.
- **Open and close.** A recording opens at `_game_appeared` ("game appeared"; one in its tail is
  closed first, "game appeared"), on the first turn of a service started with the game running
  ("service started": `start_reading` sets `game_running` without `_game_appeared`), and when switched on
  with the game running. It closes `RECORD_TAIL_SECONDS` (330) after `_game_gone` ("tail over"), when
  switched off, and at the stop ("service stopped"). While one is asked for, the loop turns at least
  every `REC_LOOK_SECONDS` (1 s), so the switch and the tail's end are taken within a second with no game
  running. The head line's `rig` is "on" when the service's own reader records into it, else "off";
  `tel` "on" with a stream reader; `tz` the PC's UTC offset.
- **The emits** (each an enqueue; `_rec_turn` runs before `_rig_turn` each turn, so a recording is
  asked for before the reader's thread starts and its `found` line is kept):
  - `tel` `{"r": readings, "o": other}` once per new snapshot, only while the game runs (the tail has
    life-cycle and page lines only); `o` is left out when the tree is empty or None (T539). The head
    carries `"keep": 2` (`recorder.KEEP`), so a reader can tell a recording made with T539's rules
    from one before (no `keep`). `Readouts.readings()` gives `(readings, vtol, other)` from one
    `latest()` (`(None, None, None)` when the gate is shut, there is no snapshot or the reader
    raises; `other` the snapshot's `other` dict, read only, or None): the
    snapshot's `readings` dict (a new snapshot is told by its identity) and its **withheld `vtol`**
    (T262's L1: the readings table files `vtol` under the snapshot's `withheld` part, which the page never
    shows). The line's `r` is a copy of the readings with `vtol` added when the snapshot has one (not
    None), the reader's dict never changed, so the VTOL rules and the no-VTOL item can read it.
  - `page`: DESIGN §4.6's projection (`page_projection`) at each publish whose message changed and at
    each open, the scan figures under `scan`, `band.power` a list of 1/0, `balance` a bool, alerts
    `kind:level`; `page` `{"clients": n}` when the page streams change. Since plan DX the line's
    `alerts` are the alerts that hold, dismissed on the page or not: the service writes the
    `kind:level` of the alerts it sent, then those of `alerts_dismissed` not in the list yet, so check
    C5 still sees a failed preflight the user dismissed.
    Since stage RC1 (ruling U126; parts P and R) the projection has twelve more keys,
    made by `service.contract_projection(model)` from the model that was sent, each null where its source
    is absent; 30 keys in all, the last `guild` (plan T1127): [step, first site's rating, clock running] or null (`recorder.PAGE_KEYS`):
    - `held`: the drawn contract block's `of`; on the tracker its `held` rows and `more_held` together.
    - `pinned`: that block's `pinned` (on the tracker, the leading row's).
    - `obj`: `[done, of]` from that block's `progress`: its `done`, and `done` + `open` + `failed` (the
      objectives that are not withdrawn, which is what `obj_of` counts). Not `obj_n`: that is the current
      objective's place, null with a single objective. The lead's reading of ruling U126 (Dec 10): the
      done count is what check K3 reads.
    - `ended`: on the tracker only, the newest ended row's word, one of `recorder.ENDED_WORDS`
      (Complete, Failed, Abandoned, Withdrawn: views.END_WORDS's words).
    - `tally`: Combat's `tally` as `[destroyed, crippled, lost]` (null on foot).
    - `brief`: whether the model's `brief` (Combat, Cargo) is drawn: true for an object, false for null,
      null on a view whose model has no `brief` key.
    - `site`: the on-foot site lines' words (`where`, `own`, `candidates`, as the page draws them):
      Combat's `brief.site`, else the drawn block's (on the tracker, the leading row's).
    - `manifest`: Cargo's `manifest` as `[contracts, stops, done, no_stops]`: the stop rows over its
      places and `more` together, the rows whose `state` is "done".
    - `trades`: Cargo's `trades`, its rows and `more` together.
    - `bought`: on Cargo, whether `trades.open` holds a buy (U108's open buy); false with no `trades`.
    - `cards`: on Crafting, its `cards` and `more` together (Crafting is sent since stage AC3 part V,
      when it is picked by hand).
    - `run` (part R, the lead's word of Dec 10): whether a plan run is current on the board (its
      `plan.run` not null; never the run's name); null on a board with no `plan`. Check K6 reads it.

    The writer judges each by its own rule (`recorder.PAGE_RULES`): `held`, `trades`, `cards` a
    whole number 0 to `PAGE_COUNT` (9999); `pinned`, `brief`, `bought`, `run` a bool; `obj`, `tally`,
    `manifest` lists of 2, 3 and 4 such numbers; `ended` one of `ENDED_WORDS`; `site` at most
    `PAGE_SITE` (8) texts, cleaned, cut to PAGE_TEXT and refused when one reads as a path; each also
    null. Any other value is a fault, counted in `status.record.refused`, and not written; the line's
    other keys are. `PAGE_FIELDS` (40) did not move: it bounds an object's keys (the band's 11), and the
    fullest line (29 keys, the band, 64 scan figures, 64 alerts) is written whole
    (`test_recorder.ProjectionGate`).
  - `svc` "pin set" and "pin cleared" (ruling U127, for check K7): the pin route writes the first when it
    stores a pin and the second when it clears one, with no field (never the mission id). Both are in
    `recordread.SVC_WORDS`.
  - `log` `{"what": "session", "first": <the session's first line time, UTC ms>, "change": <the
    build number when it is digits>}` at each new log session. After "game appeared" only a session
    the follower starts from then on (`follower.sessions` past `_rec_log_base`, taken in
    `_rec_game_appeared` before that turn's read, as `_ro_base` is for the stream): until the game
    empties `Game.log` the follower still holds the last run's session, and before T278 that session
    was each such recording's first `log` line [seen, the four recordings of 2026-12-04]. A service
    started with the game running (no appearance seen) takes the session it reads, as before.
  - `rule` `{seq, take: in|out, op: [before, after], master}` per press the rule took (the reader's
    `take(with_seq=True)` when it has the sink); `master` `{"master": SCM|NAV|null}` when the
    tracker's master switched; `reset` `{"why": seat|entry|game gone}` (game gone only when it
    changed the tracker); `svc` marks below.
  - `svc` "universe clock" (plan T1108 R12): `off_ms`, the game's universe clock less `rate` (6) times the real one, once a
    recording and when it moved by more than 60 s. Until T1119 it was less the real one itself, a figure that grew by 5 s a
    second, so the recordings of the morning of 2026-12-23 have the line every 1.4 s, with no `rate`: the reader prints one.
- **The `svc` words** (`recordread.SVC_WORDS`, stage R4): "game appeared", "game gone",
  "service started" (`fg`: the foreground word at that moment, from the rig backend's read-only look),
  "service stopped", "rig" and "stream" (`cond`: the condition word when it changes), "setting" (`key`,
  `value`, from the settings pop-up), "actions" (`took_ms`, once), "keys" (`n`, `non_ascii`, `astral`:
  terminal input counted in `_terminal_in`, one line per 10 s while there is typing, never the text),
  and through `on_event` (window.py, terminal.py): "window opened", "window close asked" (`why`:
  game|launcher, `windows`: how many top-level windows were asked), "window close held" (the terminal
  busy), "window closed" (`after_s`), "launcher gone" (L1), "launcher post" (LW's WM_CLOSE), "terminal
  on" / "terminal off" (a switch after `begin()`), "terminal started" (`resume`), "terminal ended"
  (`code`, `job_empty`: the job held no process once the run ended, null when the session cannot
  say), and T1243's five (`window.WATCH_MARKS`): "window minimized" (`by`: the program in front, null for
  none), "window covered" (`by`, `for_s`), "window shown" (`after_s`), "window brought back" (`ok`: Windows
  took the request) and "window left down" (`after_s`). `on_event` is guarded in each class (`_event`: a raise counted in `event_errors`, nothing else
  changes); the service's `_rec_event` keeps only null, bools, numbers and the texts of
  `REC_EVENT_WORDS` ("launcher", "game"), and in the `by` of T1243's marks a program's bare file name
  (`window.PROGRAM_RE`, or "another program"): any other text (a window title) is dropped and counted in
  `status.record.refused` (`_rec_refused`: a filter working, as the writer counts its own refusals);
  a mark that fails (an exception inside `_rec_event`) is counted in `errors`.
- **The stop.** After the last save, outside the lock: "service stopped", the close queued, the writer
  asked to end (`_rec_stop`, never blocks); after the rig's join, the writer joined for at most
  `RECORD_JOIN_SECONDS` (`_rec_join`; a writer stuck on a stalled disk is left, said once by the
  recorder).
- **The start-up sweep** covers `data/record` (only when it is a folder and not reached through a link).
- **`status.record`** ([`STATE.md`](../STATE.md)): the switch in force and why it is off, the open
  recording's path through `shown_path`, its lines and bytes, the recorder's counts with the
  service's marks added; and `rig_input.record`, the reader's own counts, while it has the sink.
- **Known limit: a switch flip drops a press not yet taken** [seen, review T259]. The reader the
  service makes again at a flip (`_rec_follow_reader`) starts with no edges, and the old one's untaken
  presses go with it: a knob turn in that moment is lost and the MODE cell stays unknown until the next
  turn of the knob. It happens only when `record.enabled` is edited in `config.json` while a ship is
  flown; left as it is.
- **A switch-on in the middle of a run** starts the rig part of that recording only after the reader
  is made again (a settle window, well under a second), and the recording begins mid-run.
- **Tests:** `python -m unittest discover -s dashboard/tests -p test_recorder_service.py` (21 tests,
  about 18 s): a run's `log` line names its own session, never the last run's, also in a recording a
  switch-on opens later in that run (T299), and a service started mid-run logs the session it reads
  (T278); the switch (the code's default makes nothing, no sink, `classify` or `say`; a refused
  block; off and on in the live config); two runs with the tail patched short and every service kind,
  terminal keys through the `/terminal/keys` route, one game-gone reset, the band whole, nothing
  refused or dropped; a press with another window in front; the canaries and `refused` for a mark's
  text; `status.record`; a stalled writer; every mark through the code path that makes it (the
  window's owned launch, a close held, asked and seen done, the launcher watch's post, the terminal's
  switch, start and end through a made-up Session, and a press with the service's own window in front
  as "dash", keys counted at the close); an `on_event` that raises; the `tel` line's withheld `vtol`;
  a mark that fails counted as an error; the settings pop-up's mark, the actions mark once, a turn a
  second in the tail, a replay that never takes the switch, the start-up sweep of `data/record`.
  T268's mutation run on its final files (review T259's 29 mutations and five more, m30 to m34, by
  a script in T268's scratch folder): 34 of 34 caught [seen 2026-12-04, 2:38 PM, the game closed]. Stage RC1's: `ProjectionKeys` (each key
  from boards `board.build` made over courier.log and run_a.log; `site` and `cards` over hand-made models;
  RC1_KEYS and `run`), `PinMarkAndPrivacy` (the two marks with no field; a log holding a title, a mission
  id, an amount, a place, a handle and a player id leaves none of them in the recording), and in
  `test_recorder.py` `ProjectionGate` (each bad value a fault, the fullest line of 29 keys, `run`
  included, written whole).

### Measured (stage R3, 2026-12-04, 2:38 to 3:10 PM, the game closed) [seen]

`.claude/scbot/notes/T227/run_r3.py` and `measure_r3.py`, run by T268's batch driver: six batches of
300 s each (after 10 s of warm-up), one process at a time, off and on alternating. Each is a live
Service in-process with the game stand-in (a probe saying it runs, game ids given), the played stream
at 15 messages a second (`PlayedStream`, the speed changed every second: `telemetry` "streaming"), and
the service's own rig reader over `test_riginput`'s `Live` backend (the MTQ knob turned every 2 s, an
AB6 button flashed every 3 s; `Live` has no axes, so no axis spans were made). "Other python" is how
many other python processes ran on the PC as the batch started (other crews' work).

| Batch | Start | Recorder | Other python | CPU, % of one core | Private WS end, MB |
| --- | --- | --- | --- | --- | --- |
| 1 | 2:38 PM | off | 15 | 0.516 | 30.73 |
| 2 | 2:43 PM | on | 2 | 0.667 | 30.66 |
| 3 | 2:48 PM | off | 2 | 0.589 | 30.74 |
| 4 | 2:54 PM | on | 2 | 0.672 | 30.97 |
| 5 | 2:59 PM | off | 4 | 0.662 | 30.96 |
| 6 | 3:04 PM | on | 28 | 0.766 | 30.89 |

Medians: off 0.589 %, on 0.672 % of one core: the recorder's increment +0.083 points (target at
most 0.1); the median of the five differences between neighboring batches is also +0.083 (they range
from +0.010 to +0.151). The off batches alone spread over 0.15 points and rose through the half hour,
so the increment is near the target and inside the noise: the figures cannot tell 0.08 from 0.12.
The absolute ceiling of 0.5 % of one core is missed even with the recorder off (median off 0.589 %,
on 0.672 %; batches 0.52 to 0.77 %): it is this setup's cost (the stand-in game, the played stream,
the stand-in rig), not a recorder cost; the recorder's increment, +0.083 points, is within its 0.1
target and within the noise. Private working set at the end 30.66 to 30.97 MB in both modes (target at most 3 MB
more). Each recording: 1,280 to 1,291 lines, about 114 KB in 300 s, 0 dropped, 0 errors, 0 refused,
306 writer wake-ups (the 1 s beat); kinds head, page 158, svc 6, log, found 2, held 2, tel about
290, reset, btn 510, rule 255, rigstat 60, sync 5, end.

Where the increment goes [seen, T268's `bench.py` and a per-thread run]: the writer's own line-making
at the batches' rates comes to about 0.03 points (a `tel` emit 18 us, 15 a second: 0.027; a page
projection and its line 38 us, half a second: 0.002; JSON and the rest under 0.002), and the writer
thread's own CPU in a 120 s run was 0.031 s (0.026 points, at Windows' 15.6 ms accounting step). The
rest is the reader's recording (R2, its own thread) and the emits on the main loop, which the
per-thread figures are too coarse to split. The once-a-second turns while a recording is open cost
nothing here: with the game running the loop already turns once a second (`poll_seconds` 1.0; 305
to 312 publishes in 300 s in both modes). They add turns only in the tail, the 330 s after the game
exits (the loop would otherwise wait up to `process_check_seconds`, 10 s): not measured.

**The closing state on the page** (plan T539 §5.8, stage K2, Dec 9; DECISIONS TM-21: the user's choice of
the Designer's variant 2, a "Last known" block in the idle view, and the hand-over, the last balance in
the strip while the game starts). The service hands the board a small hint, `board_hints["last"]`,
`closing.glance`'s dict (`{"when", "cut_short", "balance", "ship", "fuel", "qt"}`, each part `{"v", "t"}`
or null; never the whole closing object, because `_board_inputs` serializes the hints every turn), and
`views.last_known` words it into the payload's top-level `last` and the idle model's `last_known`
([`STATE.md`](../STATE.md), "`last`"). `glance` reads four names alone: `balance_auec` (a whole number from
0), `vehicle_class` (a class of `[A-Za-z0-9_]{1,64}`, only a key into the reference table: never shown),
and `fuel_hydrogen_frac` and `fuel_quantum_frac` only when they were last sent at or after the ship's
`s`, during its last stay. `Service._last_turn`, each turn before the board is judged (after the rig's
turn), keeps the rule:

- **Off** (`_rec_on` false: the switch off, a refused block, a replay): the hint is None and nothing is
  read.
- **At the start and after each switch-on:** `lastread.read_last` once, the hint its glance; a problem
  other than "missing" is said once a run in the log ("the closing state for the page: last.json cannot
  be read"), with no value.
- **While no game runs:** a `Recorder.closing()` object not taken yet (by identity) whose recording has a
  "game gone" mark or an end. One of a recording still open is never taken: it would read "cut short".
- **While the game runs:** the hint stays as it stood when the game appeared. After a build whose payload
  draws a live balance (`readouts.balance` not null under a rule other than `no_game` and `menu`;
  `Service._last_after_build`, called after the board's signature is taken, so the dropped hint builds
  the next board) it is None until the game is gone, whatever the stream does: an old figure never comes
  back in the middle of a session. With the stream off the live balance never comes, and the last one
  stays in the strip for the run under its own time.

No value of it is in `state.json`, `status`, `service.log` or the recording's `page` line (K2-R7).
Tests: `tests/test_closing.py` (`Since`, `Glance`), `tests/test_views_last.py` (14 tests, under 1 s:
the wording, each null case, "Ship" for an unknown class, a date on another day, the failed payload),
`tests/test_last_service.py` (9 tests, about 2 s, over `test_recorder_service.RecCase` with a log cut
in its middle so the view rule is "ship" while the game runs: the whole run, an open recording's object,
a cut-short file, the menu rule, the switch off and on, a replay, an unreadable and a missing file, and
no value outside the page).
