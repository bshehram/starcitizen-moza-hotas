# The frame capture

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 7107-7205. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The switch (`frames.enabled`); who captures; the worker; the start
- No handle to the game (DECISIONS SV-6)
- The place; the reading at the end; the state words
- GPU memory; commands (`scdash.py frames ...`); tests

## The frame capture (T619 stage F3, 2026-12-11)

The design is the crew's (`.claude/scbot/notes/T619/briefs/FRAMES-DESIGN.md`, git-ignored); the plan it
serves is `../reference/PERFORMANCE.md`. Three modules: `scdash/frames.py` (stage F1) holds **every rule**
(the thresholds, the lock to the refresh grid, the `s` row, a place's figures, the gain rule) and the
reader of a run file and of `readings.jsonl`; `scdash/framecap.py` (stage F2) is the capture over
PresentMon's SDK, one thread a run; the service (stage F3) joins them behind one switch.

- **The switch** is `frames.enabled` (`config.frames_setting`, judged alone and failing closed exactly as
  `record_setting`), off in `DEFAULTS` and in `config.example.json`, on in the user's own `config.json`
  (DECISIONS ST-14). It is read live (`_fr_take_switch`, from the look; not in `_setting_digests`) and
  written by the pop-up's *Frame rate capture* row through `POST /api/settings`, `"on"` / `"off"` on the
  wire and true / false in the file, like `terminal.enabled` (`SWITCH_KEYS`); 409 in a replay.
- **Who captures:** only a live instance (`mode == "live"`) with the switch on, for the game process the
  probe found (the lowest of `ProcessProbe.game_pids`). A replay and `timeline` never make a capture; a test
  instance captures nothing with the code's default, its probe never sees the real game (the tests'
  fence), and with the switch on and no source given it gets `FencedFrameSource`, which refuses every run
  as unavailable, so no test reaches PresentMon. The tests give a fake source (`Service(frame_source=)`).
- **The worker** (`_fr_work`, thread `scdash-frames-jobs`, made at the first job, none while off) runs
  every disk step in the order asked: the reading of runs left unread (once, first), a start, a stop and
  its reading. The loop only queues (`_fr_ask_start` when the game appears, at the start with the game
  running, when switched on, or once a process id is known; `_fr_ask_stop` with "game gone", "switched
  off" or "service stop") and stamps the place (`_fr_turn`, no I/O; not while catching up on a large log).
  The stop waits for the worker at most `FRAMES_JOIN_SECONDS` (4 s).
- **The start** waits off the loop for `Game.log`'s `Change resolution:` line (a game just started has not
  written it, and without the refresh rate every frame neither GPU-bound nor waiting reads as unknown),
  polling every `FRAMES_HEAD_POLL_SECONDS` for at most `FRAMES_HEAD_WAIT_SECONDS` (180 s), never past a
  stop; then one `FrameCapture` for the run, its row maker `functools.partial(frames.second_row,
  refresh_ms=1000 / hz)` when the log gave a rate, else `frames.second_row`, its head
  `frames.graphics_settings(<the log's folder>)` with `rules` = `frames.RULES` (it reads `Game.log` and
  `attributes.xml` only through `winutil.open_shared` (the latter by `telemetry_auth.read_profile`), which shares delete, so a read of ours never stops
  the game renaming or replacing either: SV-6, review T625, T626). The picture (the display
  line, the renderer, the scale) is read only from the log the service has seen begin for this run (T624):
  the follower's session count is taken when the game process appears (`_fr_game_appeared`, before that
  turn's read, as `_ro_base` and `_rec_log_base` are), goes with the start job, and until a session starts
  past it the picture stays null, because the file still holds the last run's lines (the game empties it in
  place at its launch); a run that starts so after the wait has no refresh rate. A service started with the
  game running has no such count, and the log read from the top counts, as for the stream's gate
  (`_ro_announced`). When the last run is still being written as the start begins (its stop gave up after
  2 s, a write stuck on the disk), the start first waits for it to end, polling the same way and never past
  a stop, with the words "Starting: the last run is still being written"; then it reads that run and goes
  on as above (T626, review T625; before, the start returned and that run of the game was never captured).
- **No handle to the game** (DECISIONS SV-6, T624): `framecap.PmApiSource` gives PresentMon's own service
  the game's process id (`pmStartTrackingProcess`), and the service follows the process; no handle to it is
  opened in the dashboard's process, by our code or, at the proof's count, by the SDK. PresentMon's own
  service holds one `PROCESS_QUERY_LIMITED_INFORMATION` handle to each process it tracks, while it tracks
  it (review T625; any PresentMon capture does), which the user accepted on Dec 11 (DECISIONS SV-6). The source notices
  the exit itself from the system's process table (`framecap.ProcessWatch`: `winutil.process_table` once
  every `EXIT_CHECK_S`, 1 s, about 2.4 ms of CPU a look; the id gone, or held by a process created at
  another time), reads on for `EXIT_DRAIN_S` (1.5 s) and ends the run "game gone" about 1.6 to 3 s after
  the exit; the service's own probe stops the capture too (`_game_gone`). `test_framecap.TheExitWatch` and
  `test_service.NothingEndsAProcess` hold it.
- **The place** (`_fr_where`): `code` the state's location while not left (null in transit), `name` as
  `State.place_word` names it; `seat` true in a vehicle's seat and false on foot by the telemetry model's
  seat word, else false when the log recorded leaving the seat of the ship boarded, else null (the log
  never records sitting down, so being aboard is not taken as seated).
- **The reading at the end:** after the capture's stop (under 2 s), `frames.places(frames.read_run(path))`
  is appended to `data/frames/readings.jsonl` (`atomic_write` of the old bytes, a cut last line ended
  first, and the new lines), and the run's name to `data/frames/runs-read.txt`, the list of runs read, so a
  run with no reading line (no place reached 60 s of rows, or the source was unavailable) is not read
  again. A run that cannot be read is logged in one line and left as it is. At the service's start (switch
  on) every `run-*.jsonl` neither in the readings file's `run`s nor in the list is read (a run cut by a
  power loss, a stop before its reading); when either file cannot be read nothing is read, never twice.
- **The state words** (`_fr_state`, the message's `service.frames` and `status.frames`, [`STATE.md`](../STATE.md)):
  `off`, `waiting` ("Waiting for the game"), `starting` (waiting for the display line, or for the last
  run still being written), `capturing`
  ("Capturing since 7:30 PM"), `unavailable` (the source's words: "PresentMon is not installed (its SDK
  was not found)", "PresentMon's service is not running (...)"; a run file with a head and an end is
  still written, and read: no reading line), `failed` ("Stopped: ..." for `source failed`, "Stopped by a
  fault in the capture: ..." for `capture failed`, the size limit and a failed write each in words; also a
  game whose process id is not known). An unavailable or failed state stays until the next run starts.
- **GPU memory** (T684, 2026-12-13: the user's yes that morning, to see whether the card's memory runs
  out in busy places): the live source, `framecap.PmApiSource`, starts a `framecap.MemorySampler` at the end
  of a good `open`. Its own thread ("scdash-frames-vram", never the capture's) reads the GPU memory used
  once each whole second through the stats panel's NVML reader (`sysstats._Nvml`, `nvml.dll` from System32
  by its full path, `nvmlDeviceGetMemoryInfo`: the card's memory in use by every program, not the game's
  share; 0.003 ms a call [seen, 2026-12-13, game closed]), and the capture writes one
  `vram` line a sample, `{"k":"vram","t","used","total"}` in MiB, in order with the rows like a place line.
  An NVML that is missing or fails gives no line, is made again a minute later, and costs one log line at
  the run's end ("no GPU memory was recorded (...)"), never a stop; `close` does not wait for the sampler.
  The tests' fakes and `FencedFrameSource` have no `memory_samples`, so their run files are unchanged. The
  reader (`frames.join_vram`, in `gather`) gives each row the highest sample of its own second and of the
  whole seconds its longest frame ran on into, and marks each run's worst 1 % of sampled seconds by longest
  frame; `frames compare` ends with a GPU memory table per settings state (per group, situation, ship and
  activity: seconds sampled, peak and median GB, seconds near full at 95 % of the card's total or more, and
  "W of N": of the N worst seconds in that row, W near full), and `frames read <run>` adds a line per place.
  Runs from before have none ("GPU memory: no samples in these runs").
- **Commands:** `python dashboard/scdash.py frames last` (the newest run's readings), `frames compare`
  (the grouped table, decision 6, with a row per activity and the jump-point transits a group of their own, then the GPU memory table), `frames compare places|<code>` (place by place), `frames read <run file or CSV>` (one run's figures per place), and
  `status`'s line `Frames    on: <words>` (with the run file and its rows while capturing), or
  `Frames    off (<why>)`.
- **Tests:** `python -m unittest discover -s dashboard/tests -p "test_frames_service.py"` (25 tests,
  about 40 s: a fake source on a clock 40 times faster than the wall), beside `test_frames.py` (F1),
  `test_framecap.py` (F2), and `status`'s Frames line in `test_cli.py` (`FramesLine`, one test a state
  word, and `FramesLineOfAnInstance`). The GPU memory: `test_framecap.GpuMemoryLines`, `Sampler`,
  `PmApiSourceMemory` and `GpuMemoryEndToEnd` (a 100 s synthetic run through the capture and the real row
  maker, read back by `frames compare` with its figures pinned, and gone when the `vram` lines are cut),
  and `test_frames.GpuMemory`.
