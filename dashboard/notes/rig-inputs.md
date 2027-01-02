# The rig's inputs

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 5741-5749, 5761-6027. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- Two modules (`riginput.py`, `operatormode.py`)
- The HID backend; the reader; the game gate; the baseline: a settle window from the first state
- The operator mode in the service; the seat's lists and the master word
- A press made outside the game (stage H2)
- The setting fails closed; the tests' fence
- Measured, winmm (why it was replaced); measured, the HID backend
- Rules the code keeps, with the test that fails without each; stage H1's rules; stage H2's rules

## The rig's inputs (stage M2, 2026-12-02; the HID backend, stage H1, the same day)

The operator part of the band's coming `MODE` cell (guns, missile, scan, mining, salvage), read from
the rig's own controls, as the user chose (the mode design's Q1): read only, shown only after
a press in the current seat, cleared at a seat change, marked not yet checked (until the user's
flight of 2026-12-03: `operatormode.CHECKED`). Built in a worktree
(T171) from `.claude/scbot/notes/T164/briefs/M2.brief.md`. Since stage M3 the band's MODE cell draws
it (`mode.operator`).

**On in the live config since 2026-12-02, about 9:20 PM** (the user's approval that day at 6:58 PM, once stages H1 and H2 were reviewed and on `main`; `data/config.json` read again on 2027-01-01: `rig_input.enabled` true **[seen]**). It is false in the code and in `config.example.json`, so a clone and every test instance read no device. The first backend, Windows' joystick functions (winmm), was replaced by `HidBackend` in stage H1 and removed (its code is in `5f0e1d5`; "Measured, winmm" below says why). *(These words are T1259's, in place of the old paragraph "Not to be switched on yet", old lines 5750 to 5760.)*

**Two modules.** `scdash/riginput.py` reads the buttons (`RigReader`, its thread, and a backend behind
five members, and a sixth since stage H2: `find(names)` for the names given only, a held
one answered with its key and never opened again; `buttons(key)`, a mask, `NOT_YET` (held, no state
yet) or a failure; `release(key)` at every drop; `close()` once at the thread's end; `fenced`; and
`foreground()`, the foreground window's process id or None. A key is any hashable
value but None; HID's is the device's interface path, never logged or shown); `scdash/operatormode.py`
turns rising edges into the mode, pure (its docstring has the rule's whole table). It is not
`operator.py`, the design's first name: that shadowed the standard library's `operator` for any Python
started in `scdash/` (`ImportError: cannot import name 'or_'`, seen 2026-12-02; the lead's decision).

**The HID backend** (`HidBackend`; ctypes on cfgmgr32, hid and kernel32, loaded at the
first `find()` on the reader's thread through its `loader` seam, each DLL its own instance with
`use_last_error=True`, every signature set from `_SIGNATURES`, pointer-wide handles). Finding:
cfgmgr32's list of present HID interface paths, read again when it grew between the size call and
the list call; a path is a candidate only when its text holds `vid_346e&pid_1101` or
`vid_346e&pid_1002` (any case), so the Razer keyboard's controller and every other device are never
opened; a candidate is opened with access 0, shared for read and write, and checked (its attributes'
ids, a joystick collection, page-9 buttons, every watched button in one report id's caps, each with a
single bit of its own in that report, found with `HidP_SetUsages` on a blank report), closed, then
opened for reading (`GENERIC_READ`, the same sharing, overlapped) and checked again; a failed check
counts its fixed words in `refusals`, never a path. Reading: one overlapped `ReadFile` per device per
poll with room for the handle's whole queue (`HidD_GetNumInputBuffers`: 32 [seen]); it completes at
once with every queued report (the devices send about 1,000 a second, so at 20 Hz the batch is
always full) or stays pending; a read completed since the last poll is taken and a new one started
in the same call. The newest report of the watched buttons' report id is the state (the AB6's
force-feedback reports, id 18, skipped; `HidP_GetUsages` only when its bytes changed). Since fix
round 1 (review T188, finding 1) every report of that id is read in order at the watched buttons'
places and each change is handed on in that order (`buttons()` gives a tuple, the state last), so a
press shorter than a poll is one rising edge, a double tap two, and a quick knob turn's detents
come in the order they were passed (before, 19 to 18 to 17 in one batch gave 17, 18 and showed MSL
on GUN). Releasing: every pending read cancelled (both devices' before any wait), waited for
within `RELEASE_WAIT_SECONDS` (0.5) in all, then the preparsed data freed and the event and handle
closed; a record whose cancel never completes stays whole in the module's `_LEAKED` (event open), and
while the records kept and the ones held reach `MAX_LEAKED` (4), `find()` opens nothing. Never
called: `WriteFile`, `HidD_SetOutputReport`, `HidD_SetFeature`, `HidD_GetFeature`,
`HidD_GetInputReport`, `HidD_SetNumInputBuffers` (not in H1, the lead's D7), `HidD_FlushQueue`,
`DeviceIoControl`. Known limit: what the full queue dropped (about 18 ms of
each 50 ms poll) is never seen, so a press, or a release between two taps, wholly inside it is lost.
A full leak list is said in `status`'s `detail` and logged once (`RIG_LEAK_WORDS`, review T188
finding 3).

**The reader** (`RigReader`): one thread, made and started from the service's turn only while the
game process runs, the game's joystick list is logged (below) and a reader exists (a live instance
with `rig_input.enabled`), stopped in the turn that sees the game gone or the gate shut (it ends
within one poll; the stop never blocks; the service's own stop joins it for at most
`RIG_JOIN_SECONDS`, after the last save; the backend's `close()` runs once in a `finally`). At
`POLL_HZ` (20: the thread's own wake-ups were most of the cost, and the backend's seen buttons catch
a press shorter than a poll) it reads the MTQ and the AB6, found by USB ids alone
(`DEVICES`), never by name or order; a device missing, or whose read failed (dropped with
`release(key)`), is looked up again every `LOOKUP_SECONDS` (10), only the missing one. Rising
edges only, of the knob's detents 17 to 21 and the AB6's 4 and 24 (`WATCHED`), queued (at most
`MAX_PRESSES`) for the service's turn; the service's own reader is made with `on_press` setting the
loop's `_wake`, and `_next_wait` gives a turn within `RIG_PRESS_WAIT_SECONDS` while a press waits.
`ThePressReachesThePage.test_end_to_end_with_the_loop_and_a_real_reader` holds it with the service's
own reader over a stand-in backend, `poll_seconds` and `process_check_seconds` 5 and a limit of 0.6 s,
so it fails without the wake or without `_next_wait`'s line (review T175 finding 2; its probe: 0.11 s
with the wake, 4.5 s without, the next regular turn).

**The game gate** (stage H1, `_rig_turn` and `_rig_condition_of`): the thread starts
only once the log session being read began after the game process appeared (the stream's rule:
`follower.sessions` past `_ro_base`, which `_game_appeared` sets whatever `telemetry.enabled`; a
service started with the game running has no base, and the log read from the top counts) and that
session has logged its `Connected joystick` lines (`state.preflight["ok"]` not None). So the game
opens its devices before our handles exist, and the last session's list, already in the state when
the game appears, never opens the gate. The gate is part of `want`, checked every turn. Meanwhile
`status`'s condition is "waiting for the game's joystick list", logged once (`TheGate`).

**The baseline: a settle window from the first state.** After every (re)acquire of a device, every
state for `SETTLE_SECONDS` (0.5) from the first state the backend gives replaces the baseline and no
edge counts, so a knob resting on a detent is never a press, at the start or after a USB drop, even
from a device whose first state comes late (`NOT_YET` until then is neither a failure nor a
baseline). The HID first report comes within about 1 ms of the open and carries the held buttons
[seen]; the window was first made for winmm, whose first `joyGetPosEx` in a fresh process
returned success with no button held in 4 of 5 processes [seen 2026-12-02, T171's probe], and it
still covers a device that sends odd reports after a reconnect [verify: not seen]. A press made
within half a second of a device's first state is lost with it.

**The operator mode in the service** (`_rig_turn`, under the lock, right after the stream's turn):
the thread started or stopped; the tracker made unknown when the game is gone, when the stream's
(seat, ship class) differs from the last turn's (a ship appearing or going, and the stream's model
going away, count), and when its `seat_entries` rose (an ACTOR_ENTER_SEAT, review T166 finding 8);
then the turn's presses in order. The reset comes first: a press in the second before a seat change
goes with it, and a press right after a seat entry the stream reports late is dropped by that report
[verify: how late the stream reports a seat]. With the stream off, only the game's exit resets it. A
change moves `_rig_version`, the last of `_board_inputs()`, so the board is rebuilt on a press even
with the stream held still (review T166 finding 3). The model (`{"operator", "laser"}`, the laser
null while `operatormode.LASER_TRACKING` is False: the user's Q7, "MINING until checked") goes to
`board.build` and `board.pick` as `rig` (`_rig_model`; None without a reader) and nowhere else:
`board.build` puts it in the views' context as `ctx.rig`. `operatormode.CHECKED` is True since the
user's flight of 2026-12-03 (the mode knob, T209; *Settled since stage 5* above): the rule was
checked, not that every value is right; and at some point in many knob and toggle presses the cell
did not reflect the game [user], the case not pinned down (task T216; *Only the user can check*
above).

**The seat's lists and the master word (task T218, 2026-12-04; fix round T252).** `_rig_turn` hands
the tracker, after a reset and before the turn's presses, the class's pilot seat record while the
stream's seat is the pilot's (`_rig_seat`, through `RefData.operator_modes`, kept out of
`RefData.ship()` because that dict reaches the state's snapshot), else every distinct record
(`RefData.operator_records`), and the stream model's master word (None in a class the ships table
calls a ground vehicle). Each of the rule's worlds keeps the record it was made with.
`Tracker.state` is the rule's whole model (master, worlds); `Tracker.model` stays the board's part,
`{"operator", "laser"}`, and moves only when that part does.
Tests: `test_riginput.TheSeatAwareRule` (every cell of T216
§1 for the Golem as literals, every master switch, the repro cases R1 to R6, each open point
settled, `test_presses_before_the_first_master_are_read_in_it`,
`test_a_seat_whose_record_is_not_known_follows_every_record`,
`test_the_fallback_s_toggle_in_nav_is_not_known`), `test_riginput_service.TheMasterAndTheSeat`
(every record, no table, the Ironclad Assault, a ground vehicle), `test_reference.Ships`
(`test_the_fleet_s_pilot_seats`, `test_the_pilot_seat_rule`, `test_refdata_keeps_each_record_once`),
`test_views.ModeCellWordsT218Test`, and the new words in `test_page_browser.py`'s
`test_the_mode_cell`. T252's 14 mutations each fail a test (re-run on T253's merged tree, 2026-12-04).

**A press made outside the game** (stage H2, the user's "Show unknown", 2026-12-02; built
by T189, not yet reviewed). Whether the game takes the stick's and the throttle's buttons while
another window is in front is not known (*Only the user can check* above), so such a press makes the
operator part unknown. At a poll that found one or more rising edges the reader's thread asks the
backend once for the foreground window's process id (`HidBackend.foreground()`:
`GetForegroundWindow`, then `GetWindowThreadProcessId(hwnd, byref(DWORD))`; user32 loaded at the
first look through the same `loader` seam, `use_last_error=True`, the HWND `c_void_p`; no handle to
any window or process, nothing sent; never at a poll without an edge) and queues every edge of that
poll with it, so `take()` gives `(device, button, pid)`. The probe's snapshot gives the game's own
ids (`ProcessProbe.game_pids`, beside `launcher_pids`, None from the start of each look until it has
read the list). In `_rig_turn` a press whose id is among them takes the table's step; any other (an
id not the game's, no foreground window, game ids not known) calls `Tracker.outside()`, which acts as
`reset()`: a knob detent made with the game in front sets a mode again, the missile toggle from
unknown stays unknown. The id is compared and dropped: `status`'s `rig_input.outside` counts such
presses since the service started, and the first of a run of the game logs `rig input: a press was
made while another window was in front: ...` with no id. That the game's window belongs to
`StarCitizen.exe`'s process is [seen 2026-12-02 8:00:59 to 8:14:05, T008's focus log]. Still to see
in the first flight: with the reader on, `outside` stays 0 while every press is made with the game in
front (`python dashboard/scdash.py status --json`, `rig_input.outside`).
Cost [seen 2026-12-02, game closed]: no call at a poll without an edge; a look
about 1 us (`GetForegroundWindow` 0.22 us, `GetWindowThreadProcessId` 0.52 us, each timed alone), so a
turn of the knob through its five detents costs at most four looks, about 4 us, against about 140
us for one poll of the HID read.

**The setting fails closed** (`config.rig_input_setting`, as `telemetry_setting`): a `rig_input` that
is not an object, a key in it other than `enabled`, an `enabled` that is not true or false, or a
`config.json` that cannot be read at the start gives `{"enabled": false, "refused": <fixed words>}`;
`load_settings` judges the block alone. The service logs one line at its start (`rig input: not read
(...)`, a WARNING for refused words; with a reader, `rig input: on; ...`), and a line per change of
condition (`rig input: reading (MTQ found, AB6 found)`, `devices not found (...)`, `idle`, since H1
`waiting for the game's joystick list`), at most
`RIG_LOG_LINES` (20) for one run of the game. `status`'s `rig_input` block is
`{enabled, why_off, running, found, condition, detail, outside}` ([`STATE.md`](../STATE.md), the `GET
/api/status` row; `outside` since stage H2). No button state, no operator mode and no process id is in
`status`, `service.log`, `state.json` or a summary (`StatusAndLog`, `PressesOutsideTheGame`).

**The tests' fence.** Under `SCDASH_TEST_NO_GAME` (the game's fence, set by `tests/scdash_testlib.py`
for the whole run and every process it starts) `riginput.default_backend()` gives `FencedBackend`,
which finds nothing and loads no DLL; a service's own reader takes that default, says "the tests'
fence: no device is read" in `status` and a WARNING at its start. `test_riginput.TheFence` and
`test_riginput_service.ThePlainFence` show it with `ctypes.WinDLL` replaced by a recorder that
refuses (`no_dll` also refuses ctypes' own `_dlopen`, so even a loader bound before the patch loads
nothing). Every other test hands in a stand-in backend (`Live`, `Script`), a stand-in reader
(`StubRig`), or an `HidBackend` whose loader gives fakes of the three DLLs, and of user32 since stage
H2 (`World`): each fake function refuses a call unless the backend set the T174 probe's signature, and a function they do
not define (`HidD_GetInputReport`, `WriteFile`, ...) is a fault every test checks.

**Measured, winmm** (why it was replaced) [seen 2026-12-02, game closed; `.claude/scbot/notes/T171/measure.py`, a `Service` in
its own process with a stand-in probe saying the game runs, so the thread ran throughout; CPU from
`os.times`, the private working set from `winutil.own_memory`; the four runs side by side, 300 s
each after 10 s of warm-up; outputs in `measure300/`]:

| Run | CPU, % of one core | Private working set | Reads a second |
| --- | --- | --- | --- |
| No reader (the baseline) | 0.042 | 23.2 MB | 0 |
| A stand-in backend at 60 Hz (the reader's own cost: thread, queue, the service's turn) | 0.208 | 23.3 MB | 120 (60 a device) |
| winmm, both devices found | 3.76 | 23.6 MB | 120 |
| winmm, the AB6 looked for under an id no device has (a lookup every 10 s) | 3.61 | 23.8 MB | 60 |

Against the brief's line (0.3 % of one core and 3 MB over the service without the reader): the
stand-in is inside it (+0.17 %, +0.1 MB); winmm is 12 times over it in CPU (+3.6 to 3.7 %), and over
the build's budget of 1 %, while its memory (+0.4 to 0.6 MB) is inside. Shorter runs gave the same
picture: winmm at 1 Hz 2.0 to 4.3 %, at 10 Hz 3.0 %, at 60 Hz 2.3 to 4.8 %, and 4.2 % with no MOZA
device found at all; a bare process that made one `joyGetDevCapsW(0)` or `joyGetPosEx(0)` call and
slept spent 1.1 to 1.5 % (one `joyGetNumDevs`: nothing). So the cost is Windows' joystick layer's,
about 1 % for each joystick it has touched (a lookup touches all five on this PC), not the poll's
(`joyGetPosEx` takes 0.7 us). winmm has no call to close a joystick, so the cost would outlive the
thread too, for the rest of the service's life [inferred from the bare process; not measured after a
stop].

**Measured, the HID backend** [seen 2026-12-02, 6:32 to 6:38 PM, game closed; the same way, four side
by side, the built backend; `.claude/scbot/notes/T174/build/measure_hid.py`, outputs in `batch1/`]:

| Run | CPU, % of one core | Private working set | Reads a second |
| --- | --- | --- | --- |
| No reader (the baseline) | 0.052 | 23.5 MB | 0 |
| A stand-in backend at 20 Hz | 0.109 | 23.6 MB | 40 |
| HID, both devices found | 0.177 | 23.7 MB | 40 |
| HID, the AB6 looked for under a product id no device has (a lookup every 10 s) | 0.156 | 23.7 MB | 20 |

Against the lead's target (at most 0.43 points over the baseline beside it, and 0.5 %
absolute): 0.125 and 0.104 points over it, about twenty times cheaper than winmm. No error; 12,374 of
12,400 batches full (the normal case); the poll interval's 95th percentile 63 ms, its maximum 78 ms
(a measurement's counters, `RigReader.interval_stats()` and the backend's, never in `status`). After a
stop the backend has closed every handle it opened (6 of 6), and the process spends 0.0 % over the
next 20 s. Not measured: with the game running (the user's OK first; the first such run records
those counters and whether every designed open succeeded).

**Rules the code keeps, with the test that fails without each** [seen 2026-12-02: each mutation
alone in a scratch copy, both test files run there; `.claude/scbot/notes/T171/mutate.py` and
`mutations.json`; the unmutated copy passed]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| Rising edges only | a held button counted every poll; falling edges instead | `TheEdges`, `TheBaseline` (11 and 7 tests) |
| The baseline over a settle window | the first read alone as the baseline | `TheBaseline.test_the_first_read_may_be_empty` |
| A baseline at an acquire | none (a found device compared with nothing held) | `TheBaseline` and others (12) |
| A new baseline at every reacquire | the state from before the loss kept | `TheBaseline.test_a_new_baseline_at_every_reacquire`, `test_a_failed_read_of_the_mtq_then_the_knob_moved` |
| The settle window at every reacquire (review T175 finding 3) | the window only at the first acquire | `TheBaseline.test_a_reacquire_whose_first_read_is_empty` |
| Reset at a seat or class change | that reset removed | `TheResets.test_a_seat_or_ship_change_resets` (each case) |
| Reset at a seat entry | that reset removed | `TheResets.test_a_seat_entry_from_the_stream_resets` |
| Reset when the game goes | removed | `TheResets.test_the_game_gone_resets`, the end-to-end test |
| The fence | the default backend ignores it | `TheFence`, `ThePlainFence` |
| The mode a board input | `_rig_version` left out of `_board_inputs` | `ThePressReachesThePage` (both), `TheResets` |
| The thread only while the game runs | started whatever the game | `TheThreadFollowsTheGame`, `TheResets`, the end-to-end test |
| A waiting press shortens the wait | the hook in `_next_wait` removed | `test_a_waiting_press_shortens_the_wait`, and the end-to-end test alone |
| The service's reader wakes the loop (review T175 finding 2) | made without `on_press` | `ThePressReachesThePage.test_end_to_end_with_the_loop_and_a_real_reader` |
| No reader with the setting off | the setting read as on | `TheSetting`, `StatusAndLog` |
| The reset before the turn's presses | after them | `TheResets.test_a_reset_comes_before_the_turn_s_presses` |

**Stage H1's rules** (the design's mutations, and a few of the thread's) [seen 2026-12-02: each alone
in a scratch copy, both test files run there; `.claude/scbot/notes/T174/build/mutate.py` and
`mutations.json`; 28 mutations, every one caught; the unmutated copy passed]:

| Rule | Mutation | Fails (among others) |
| --- | --- | --- |
| Only MOZA paths opened | the path filter removed | `Finding.test_01`, `test_04` |
| Shared for read and write | the share mode without write | `Finding.test_02` and 27 more |
| `release` at every drop; `close` at the end | either call removed | `Reading.test_09`, `TheNewInterface`; `Finding.test_02`, `Reading.test_07` and 11 more |
| The settle window from the first state | from the acquire again | `TheNewInterface.test_the_settle_window_starts_at_the_first_state` |
| `NOT_YET` is not a failure; is not 0 | treated as a failure; 0 before the first state | `Reading.test_08` and 6 more; `Reading.test_05`, `test_22` |
| The newest report of the button id | the newest whatever its id; the front of the batch | `Reading.test_05` |
| A held device never opened again | answered with None; opened a second time | `Finding.test_04`, `test_21` |
| The game gate, with its session rule | removed; the preflight alone | `TheGate.test_16_*`, `TheThreadFollowsTheGame.test_started_only_while_the_game_runs` |
| Nothing asked of the device | a `HidD_GetInputReport` call in `buttons()` | `Reading` (28 tests: the fake has no such function) |
| The batch's seen buttons, forgotten after a call | dropped; kept | `Reading.test_06a_*`, `test_22` |
| Fix round 1: the changes in order, the state last; said when the leak list is full | the changes dropped, kept, reversed, cut to the last; one look for a moving batch; the leak words removed (`fix1/mutate.py`, 33 mutations) | `InOrder`, `Reading.test_06a_*`, `TheLeakList` |
| Fix round 1: the single-bit check; the leak bound counts held devices | removed; held devices left out (review T188's `mutate2.py`) | `Finding.test_06b` (two bits in one byte), `Releasing.test_the_leak_bound_counts_the_devices_held` |
| The loader resolved at the first `find()`, `use_last_error` | `loader=ctypes.WinDLL`; dropped | `TheSeam.test_17`, `TheFence.test_14_without_the_fence_the_default_is_hid` |
| Every watched button in one report id | the check removed | `Finding.test_19` |
| Both cancels before any wait, one shared 0.5 s | a wait before the next cancel; a wait each | `Releasing.test_10`, `test_20` |
| A record whose cancel never completes kept whole, at most `MAX_LEAKED` | its event closed; the bound removed | `Releasing.test_20` |
| A completed read followed by a new one in the same call | left to the next poll | `Reading.test_22`, `test_09` |
| Rising edges; keys only for names asked for; lookups only for the missing; `POLL_HZ` 20 | level; every name; every device; 60 | `Reading` and `TheEdges` (22); `TheNewInterface.test_a_key_only_for_a_name_asked_for`; `TheBaseline` (3); `TheEdges.test_the_watched_lists` |

**Stage H2's rules** [seen 2026-12-02, 8:28 to 8:45 PM, game closed: each alone in a
scratch copy, both test files run there; `.claude/scbot/notes/T189/mutate.py`, `mutations.json`;
29 mutations of H2 and H1's 33 again, every one caught (X16 after its test was made able to see it,
`mutations_x16.json`); the unmutated copy passed]:

| Rule | Mutation | Fails (among others) |
| --- | --- | --- |
| A look only at a poll with an edge, one for the poll's edges | at every poll; one per edge (the builder's choice) | `TheForegroundLook.test_no_look_at_a_poll_without_an_edge`, `test_the_edges_of_one_poll_share_one_look` |
| Every edge carries its poll's look | the id dropped; only the first edge's | `TheForegroundLook.test_each_edge_carries_its_poll_s_look`, `TheLookOverFakes.test_a_quick_turn_is_one_look` |
| "Show unknown" (not B, not C) | a press outside taken as in front; dropped; `Tracker.outside` doing nothing | `PressesOutsideTheGame` (12, 6 and 6 tests) |
| Rule 1: no window, game ids not known, count as outside | either counted as in front | `PressesOutsideTheGame.test_no_foreground_window_counts_as_outside`, `test_game_ids_not_known_count_as_outside` |
| The turn's presses in order | those outside after those in front | `PressesOutsideTheGame.test_the_presses_of_a_turn_in_order` |
| Rule 3: user32 through the seam, `use_last_error`, HWND pointer-wide | `ctypes.WinDLL` directly; no `use_last_error`; a DWORD HWND either way | `TheLookOverFakes.test_user32_at_the_first_look_through_the_seam`, `TheSeam.test_17`, the fakes' signature check (17 to 19 tests) |
| No id from no window, a failed call or an id of 0; a look's odd answer or exception never stops the thread | the null check, the failed-call check, `or None`, the thread's check, its `try`, its count removed | `TheLookOverFakes.test_the_window_and_its_id`, `TheForegroundLook.test_a_look_that_raises_or_gives_no_id_gives_none` |
| The fence | the fenced backend's look reaching user32 | `TheFence.test_the_fenced_backend_has_the_whole_interface` |
| Rule 4: a count in `status`, no id in the log | the count not kept or not in `status`; the id logged; the line at every press; never again after a run | `PressesOutsideTheGame.test_no_id_in_status_or_the_log_a_count_only`, `StatusAndLog` |
| The probe's game ids from its one snapshot, None after a failed look | not taken without a launcher; kept from the look before; from the launcher's name | `TheProbesGameIds.test_one_snapshot_gives_the_game_s_ids` |
| The launcher's own look (`look_for_launcher`, T191) leaves the game's ids (review T201, fix round 1) | `look_for_launcher` also setting `game_pids` to None (T201's M1) | `TheProbesGameIds.test_one_snapshot_gives_the_game_s_ids` |

*("### The recording (stage R2, 2026-12-04)", which followed here, is `recorder-rig.md`.)*
