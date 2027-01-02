# The game's telemetry: how the stream reaches the page, the bridge, the whole frame

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 5368-5425, 5647-5740. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- Stage 6 in the service
- How the stream reaches the page (plan T1009 stage S7): the passphrase and the game's files, the six steps, the frames
- The bridge in the service: the capture, the old captures, the `SdkReader`'s check and lifetime, the exit rule, a bridge never outlives its service, what `status` keeps of its stderr, the tests' fence
- The whole frame in the model (plan T1049 stage EM): `other`, the warnings, fuel of 0, `g_limit`, the recordings, the cost

## Stage 6 in the service (stage 6b-B, 2026-11-29)

The service holds the game's telemetry stream through `scdash/readouts.py`, and the
page's message carries what it reads (`board.readouts`, the seat in the view rules and the
strip, Combat's `telemetry`; [`STATE.md`](../STATE.md), "`readouts`"). With the stream off, unannounced,
refused or gone, the service does what it does without one: no connection, no error, no extra write.

### How the stream reaches the page (plan T1009 stage S7, 2026-12-19)

CIG's Star Citizen SDK is the one way in, for this service and for the force feedback service
(`../ffb/AGENTS.md`). Nothing in Python opens a connection to the game, speaks the stream's protocol,
decodes a message or takes the passphrase: `tests/test_telemetry_static.py` holds every module of both
services to that, and to starting the bridge in one place only.

**The passphrase and the game's files.** The game keeps it in its settings file (`attributes.xml`), beside
the telemetry switches and the graphics settings this code does read, so the file's bytes pass through
Python for as long as one read takes. `telemetry_auth.py` is the one module that opens and parses that file
(rule 6 of the static test): `read_switches` for the gate, and `read_profile(live, names, prefixes)` for the
stats panel's settings line and the frame reports' settings. Both give the attributes named and nothing
else; the parse builds no tree, an attribute with `passphrase` in its name is never given, and a read leaves
nothing of the rest in the process, a half-written file included (the canary tests: `test_telemetry_auth`,
`test_sysstats`, `test_frames`; review T1057 F1, T1060: until Dec 19, 2026 the stats sampler held the whole
file). A new reader of that file goes through `read_profile`.

1. **The game** serves the stream on this PC (port 2942 unless the game is told another) when its Game
   Telemetry option is on, to a client that sends the passphrase the game keeps in its saved profile.
2. **The bridge**, `../scsdk/bin/scbridge.exe` (ours, built from source on CIG's client crate at the
   pinned commit: `../scsdk/bridge/AGENTS.md`), reads that passphrase from the game's files under the
   folder it is handed (`--live`), connects to 127.0.0.1 and prints JSON lines: `hello`, `status`,
   `contract`, and a `frame` for each one the game sends. The service's reader asks for CIG's field
   catalog with each frame (`--fields text`).
3. **`telemetry_sdk.SdkReader`** runs it as a child process, only while the gate is open (below) and only
   after `check_program` passes: the program is there with a readable `build.json` beside it, its SHA-256
   is the one `build.json` gives, and its commit is the pin in `../scsdk/sdk_manifest.json`. A thread reads
   the lines and keeps the newest frame; nothing is worked out there.
4. **`telemetry_layout.Layout`**, made from the line `scbridge layout` prints, turns a printed frame into
   the sparse tree the readings are written against (`sparse()`: a field at its default absent, an enum by
   its short name, a float at a 32-bit float's precision), and **`telemetry_readings.Readings`** turns that
   tree into plain readings by its one table. Both run in the caller's thread, once per new frame.
5. **`readouts.Readouts`** is asked once a second (`sample()`): `clean()` builds the whitelist model from the
   readings, with 5.0's own fields and the tracked contract beside them (`fields()`, `contract()`).
6. **The service's turn** (`_readouts_turn`) keeps the model as a board input, and `board.build` puts it in
   the page's message as `readouts`, which `web/app.js` draws. The session recorder takes its readings from
   the same snapshot (`Readouts.readings()`).

There is no second reader and no fallback: with no bridge that may run, the condition is `no bridge`
and the page is the one without a stream. After an update of the SDK or a fresh checkout, `python
tools/scsdk.py build` makes the bridge again.

**The frames.** The game sends one about every 50 ms, whatever its frame rate. A frame's `sequence` rises by
1 for each frame the game *builds* (CIG's proto, `FrameHeader.sequence`), so the numbers step over the
frames that were built and not sent, and two clients are sent different ones **[seen 2026-12-19: 57,253
frames in one capture, 50 ms apart at the median, never more than 5 built frames from one sent to the next;
the last number 139,121, beside 139,120 frames rendered in that run's frame capture]**. The bridge's `gap`,
and the reader's `gap_total`, count those built and unsent frames: the stream's normal sampling, not loss,
which is why `scdash.py status` does not print the count. Whether an event on an unsent frame comes with
a later one is not known.

*("### The service's side", old lines 5426 to 5646, is `telemetry-service.md`.)*

### The bridge in the service (plan T1009 stage S4a, 2026-12-18; the one reader since S7)

- **The capture** (`telemetry.capture`, `config.telemetry_capture`; default false): the bridge records each
  frame it prints to a file under `<data>/telemetry/capture/`, in CIG's capture format, at most 512 MB a
  file (`telemetry_sdk.CAPTURE_MAX`). Each start of the bridge has a file of its own, named by that start's
  UTC time (`<yyyymmdd-hhmmss>.sctlm`), so a new launch of the game does not write over the last one
  (before 2026-12-19 one name served a whole run of the service). The folder is made by the service, with no
  link on the way; the service deletes nothing there. A capture holds everything the stream sends, the
  user's handle and balance too: it stays on this PC and out of every tracked file. `scbridge dump --capture
  FILE` prints one as the bridge's lines.
- **The old captures.** Two files of our own older format (`SCDTLM1`, `<data>/telemetry/capture-*.sctlm`, Nov
  27, 2026) are the user's data: nothing reads them any more, and nothing deletes them. The tag
  `own-telemetry-reader` has the code that reads them.
- **The `SdkReader`'s check** (R-S2; review T1057 F2, T1060, 2026-12-19): asked before every start of the
  bridge. A pass (`check_program` and the `layout` call) holds while the program, `build.json` and the
  manifest keep their size and write time (`telemetry_sdk.files_key`), so a pin or a build that moves under
  a running service stops the next start, not the bridge that runs. A failure is never kept: check and
  layout are made again every `CHECK_S` (5 s) while the gate is open, so a program locked for a moment or a
  slow `layout` call at the game's start costs seconds. `Readouts.bridge_built()` follows the same rule.
- **The `SdkReader`'s lifetime** (R-P3, review T1022, built as T1028): after a fresh check and `layout` call
  (up to 5 s) the run loop goes round again, so a `stop()` or a gate shut during that call starts no
  `run`; a `start()` right after a `stop()` joins the old run thread before its first start, so two
  bridges of ours are never alive; a changed port restarts a running bridge once; a bridge that does not
  end within 3 s of its input closing is killed. An unexpected exit is followed by a new start 5 s later.
- **The exit rule** (plan T1009 4.3; review T1057 F3, T1060, 2026-12-19): the third unexpected exit inside 60 s
  is `no bridge` / `exits`, and from then on the bridge gets one try every 300 s. Only a run that lasted
  `RUN_GOOD_S` (60 s) clears the count, not `connected`: a bridge that connects and dies each time was
  started every 5 s for ever and never said so. An exit is the bridge's process ending while the gate is
  open. A stream the game cuts (its server restarts, a loading screen) is a `disconnected` line: the bridge
  lives on and connects again by itself, and nothing is counted. The gate shut and open again (the next run
  of the game), or a bridge built anew, gets its own try at once; with the count not cleared, one exit there is `exits` again.
- **A bridge never outlives its service** (T1060, review T1057 F4): on Windows each child the reader starts is
  put in a job object that ends it with this process (`SdkReader._hold`; `winutil.kill_on_close_job`,
  `hold_in_job`), one job for each run of the reader's thread. The closed stdin still ends the real
  bridge at once in every ordinary case; the job is for one that hangs while the service stops (the stop
  waits `READOUTS_JOIN_SECONDS`, 2 s, which is under the reader's 3 s before its own kill; the force
  feedback service does not wait at all), crashes or is killed. A job that cannot be made or joined is one
  WARNING in the service's log and changes nothing else. Between the start and the call that puts it in the
  job the bridge is for a moment in none.
- **What `status` keeps of its stderr** (the lead's ruling on T1022 F4): of each line only
  `telemetry_sdk.log_word`'s words, its level, its target and the gRPC code's name when the line carries
  one (`WARN sc_telemetry_client::stream Unauthenticated`), each from a closed set (`LOG_LEVELS`,
  `LOG_TARGETS`, `GRPC_CODES`; `other` for a line of no such shape), the last 5 in `bridge_log`, and the
  count of the lines in `bridge_lines`; never the message, whose text can be the game's. `_spawn` refuses a
  command outside `BRIDGE_COMMANDS`.
- **The tests' fence**: under `SCDASH_TEST_NO_GAME` a reader the service makes gets `FENCED_BRIDGE` (a name in
  the data folder's `telemetry/` that only a test puts anything at) as its program, so by itself it sits
  at `no bridge` / `not built` and starts nothing, with one start-up WARNING ("... the stream's bridge is
  never started (the tests' fence)"). A test that needs a bridge hands a `Readouts` in with a fake one
  (`bridge=`: `program`, `build`, `manifest`, `popen`, `waiter`), or uses `PlayedStream`.

Tests, each by `python -m unittest discover -s dashboard/tests -p "<file>"`: `test_telemetry_static.py` (what
the sources of both services may not do: name a call that makes the game act, start the bridge outside
`SdkReader._spawn`, import a network module in a telemetry file, name the place of the passphrase),
`test_telemetry_sdk.py` (the reader over a fake bridge), `test_telemetry_layout.py` and
`test_telemetry_readings.py` (the sparse tree and the table, held to frames our old decoder gave, kept in
`telemetry_sparse_golden.json`), `test_telemetry_auth.py` (the switches), `test_readouts*.py` (the model, the
gate, the service) and `test_telemetry_bridge_dump.py` (the tests' own printing, `stream_lib.printed`, held
frame by frame to the real `scbridge dump`; it skips, saying why, unless `scsdk/bin/scbridge.exe` passes
`check_program`). `tests/wire_lib.py` writes the protobuf captures this and `test_readouts_fields.EndToEnd` feed
the real programs; nothing in the dashboard itself reads or writes protobuf. The bridge's own tests are Rust's
(`../scsdk/bridge/AGENTS.md`, *Running*).

The cost of the stream in this service (processor time, memory) was measured on 2026-11-29 with our
old reader alone; it has not been measured with the bridge **[verify]**.

### The whole frame in the model (plan T1049 stage EM, 2026-12-19)

`telemetry_readings.TABLE` names every field of 5.0's frame but the repeated messages (the weapons list, the
place's hierarchy, the events), the tracked contract, the frame's game clock, the record ids, the force feedback
part and the four private paths; `readouts._stage_e` makes the model's keys of it ([`STATE.md`](../STATE.md), "Stage
EM's keys"). They are read by the band's two rows, by the alerts, and by the models of the Ship, Me and Game pages
and of the views' `free` (`views.ship_status`, `me_status`, `game_status`; `STATE.md`, "The status pages"). All of it
moves once a second, with `sample()`.

- **A field that becomes a reading leaves `other`.** Before adding an entry to the table, look for who reads the
  field there: `../ffb/scffb/model.py` reads `atmospheric_density` from `other` and takes a missing one for 0.0 (no
  air), so that entry has the rule `in_other` and stays in both. `test_readouts_all.py`
  (`test_the_force_feedback_services_density_is_the_frames`) runs that service's own model over a built frame.
- **The warnings:** `readouts.LIMITS` is the one table of the limits, for the alerts and for the pages' tones
  (`level`); `Warnings` holds the timing (three samples on, five off; the missile one and three).
- **A fuel of 0 is an empty tank only while the engines' power is on** (`readouts._tank`, both tanks): with it off 5.0
  reads hydrogen at 0 in every frame [seen, Dec 19], so a 0 then is "not known" and raises nothing.
- **`g_limit` is the peak G endured** [CIG's proto], not a limit: the reading's name is kept for the old recordings,
  `scdash.py last` prints it under that name, and the model's key is `g_peak`.
- **The recordings** hold the heart rate, the network rates, the server's times and the rest under names of their
  own; those made before Dec 19 have them under `o.` names (`o.actor.vitals.heart_rate` is `heart_rate_bpm`).
- **The cost** [seen, Dec 19, on the capture's own seated frames, the game closed]: `Readings.build` 0.21 ms a frame
  (0.14 before), `clean()` 0.08 ms (0.03), a recording's `tel` lines 55 % smaller; `board.build` at most 1.65 ms at the
  median on a full invented model (Cargo; 0.83 before).

Tests: `test_readouts_all.py` (the whole sets of the model's keys are pinned there), `test_views_status.py`,
`test_alerts_stream.py`, and `test_recordcheck_doors.py` (toggle A's check in 5.0's words).
