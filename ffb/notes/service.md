# `ffb/`: the service's parts

The module map, the stream (CIG's bridge, its port, why it is missing), one sender at a time, the logon task, the files under `ffb/data/`, and measuring the centering.

Moved word for word out of the always-loaded notes of `ffb/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `ffb/`; only the targets of relative links were rewritten for this folder.

Sections:
- Module map
- The stream: CIG's bridge, its port, and why it is missing (plan T1009 stage S7, Dec 19)
- One sender at a time, and the logon task
- The files under `ffb/data/` (git-ignored)
- Measuring the centering

## Module map

| File | What it does | Pure? |
| --- | --- | --- |
| `scffb.py` | The entry script: a dispatcher that imports only the module of the command asked for (`run --dry` never imports `moza.py`). Exit 0 done, 2 usage, 3 lock held, 4 SDK file mismatch. | - |
| `scffb/limits.py` | Every safety constant (below). Read as `limits.NAME` at the moment of use, so a test's patch reaches every user. | constants |
| `scffb/base.py` | The base protocol, `check_command` (the single list of refusals: the cap, the duration), `FakeBase`. | yes |
| `scffb/moza.py` | The only module that loads MOZA's DLL (`ctypes`): `MozaBase` (the service's), `BenchBase` (the bench's, the one class with a constant push and a damper, R4), `raw()` (each field's raw ceiling), the reads (`info()`, `torque()`), the gates `UNITS_CONFIRMED` and `SPRING_CONFIRMED`. | no |
| `scffb/hold.py` | The machine's one hold for a sending base (`%LOCALAPPDATA%\scffb\hold.lock`, or `SCFFB_HOLD`). | no |
| `scffb/sdkfile.py` | The pinned manifest, the hash check through the handle that is loaded, `sdk fetch` and `sdk verify`. | no |
| `scffb/model.py` | A stream snapshot to the `Inputs` the effects and the gate read. Since stage B2 of plan T1009 (Dec 18) 5.0's own master mode and quantum state decide `master` and `jump` when the stream sends them (`master_field`, `jump_field`; `master_from` and `jump_from` say "stream" or "rule"), the rules when it does not, as in the dashboard (`../dashboard/DECISIONS.md` TM-29). `op_mode` (T1082) is the ship's own operator mode. | yes |
| `scffb/effects.py` | Inputs, the rig's state and the settings to the wanted commands, one function per effect; the seat's mode (`seat_mode`: the ship's word, else the knob, T1082), the rig stand-ins (gunfire, missile launch, mining and salvage beliefs, the ping), the cues' chooser. Which button of which device does each job is `State.buttons` (T1220): `BUILTIN`, the user's rig, until `set_buttons` puts another map in force; the button constants above it only build `BUILTIN`. Sends nothing, keeps no clock. | yes |
| `scffb/bindings.py` | The game's saved profile to the button map (T1220): the roles, the actions behind them, the stock inputs, `read`, `derive`, and which other joysticks get a slot (`extras`, `doubled`). Opens the one file it is given, no device; imports nothing of `scffb`. | no (one file) |
| `scffb/governor.py` | The gate, the caps, the per-axis stacking by rank, the refresh, the call budget, the fault latch; the only caller of a `Base` (bench aside). | yes |
| `scffb/sources.py` | The game's and MOZA device service's processes, the rig's HID (every press of each device; the MTQ may be missing; the base an AB6 or an AB9, `Rig.base`; up to two other joysticks, `RigNow.more`), the saved bindings (`Bindings`, T1220), the game's folder, the telemetry stream (`Stream`: one `SdkReader` over CIG's bridge, the port rule, the word for why it is missing). | no |
| `scffb/settings.py` | `data/settings.json`: defaults, validation, clamping, the whole-file write; whether a master is named, and the base's own start while none is (`load_named`, `in_force`); the buttons a player names (`parse_buttons`). | no |
| `scffb/service.py` | The loop and its states, the lock, `status.json` (its `notes`: what is not there and what to do), the logs, the trace, the replay; which button map is in force (`button_map`, `with_own`), and what the rig is made with (`rig_plan`); `run`, `status`, `stop`, `set`, `replay`, `buttons`. | no |
| `scffb/task.py` | The logon task (`install`, `uninstall`), `schtasks` by full path, the account by its SID. | no |
| `scffb/probe.py` | Reads the SDK's devices, the base's settings and the rig once; refuses while the game runs. | no |
| `scffb/bench.py` | The bench (`bench --step NAME`, `--from`, `--judge`): hands off, but for `grip`, the one step with the user's hand on the stick (plan §13.22, run only by name, as its hands-off partners `coef` and `offset`, §13.23). | no |
| `scffb/flight.py` | A flight's trace and effect log to each effect's plays, false and missing plays, the stick's movement. No device. | no |
| `scffb/centering.py` | How the stick returns to center (`centering`): bench records' `scale` step and traces' stick lines to the pull by deflection, the returns' times and the hands-off center, before and after. No device (T835). | no |
| `sdk/`, `sdk_manifest.json` | `MOZA_SDK.dll` 1.0.0.6, committed unchanged (nothing of MOZA's forbids it, `sdk/MOZA-TERMS.txt`), and its pin. | - |
| `tests/` | The suite; `scffb_testlib.py` sets the fence, holds the pins of the two caps and runs a test at fixed caps (`at_caps`, its child processes too, through `child_caps/`). | - |

## The stream: CIG's bridge, its port, and why it is missing (plan T1009 stage S7, Dec 19)

CIG's Star Citizen SDK is the only way to the game's telemetry here, as in the dashboard
(`../dashboard/AGENTS.md`, "How the stream reaches the page"; why: `../dashboard/DECISIONS.md` TM-30).
Nothing in this service connects to the game, decodes its messages or reads its passphrase. Flown on 5.0
LIVE on Dec 18 with our own reader of then (245 plays, 0 missing, 0 false **[seen]**; the user: "working
well" **[told]**); on Dec 19 the bridge ran beside that reader for a whole session, 1,983 pairs of
snapshots, every one the same **[seen]**, and the settings went to the bridge alone at 6:29 AM. Not yet
flown on the bridge alone.

- **The reader:** `sources.Stream` holds one `SdkReader` of the dashboard's
  (`dashboard/scdash/telemetry_sdk.py`: CIG's client, run as `scsdk/bin/scbridge.exe`, which reads the
  passphrase itself), made with the LIVE folder `_live_folder()` gives, `game_running` from `Game`,
  `fields=False` and the port rule's port; `latest()` passes through. The bridge is held in a job object, so
  it ends with the service however that ends (`../dashboard/AGENTS.md`, "A bridge never outlives its
  service"); a job that fails is one `stream: ...` line in the log. With no LIVE folder found no reader is
  made: a `sources.NoFolder` stands in (no process, no thread, no reading, state `no game folder`; until
  T1155 a `NoBridge` with the state `no bridge`, which told nobody what was wrong).
- **The game's folder** (T1155, Dec 25): `sources._live_folder()`, the dashboard's one function
  `config.live_folder` with the settings of `dashboard/data/config.json`, so in the dashboard's order: `live`
  there, `SCDASH_LIVE`, the repo's place in the game install (no command of `scffb.py` has `--live`). Until
  then config.json was not read, so a clone outside the game folder found nothing. A folder that is not
  there, or holds none of `sources.LIVE_MARKS`, counts as not found: a typo, or `StarCitizen` for
  `StarCitizen\LIVE`. While it is missing it is looked for every `RETRY_S`, and the stream is made as soon
  as it is found, with no restart.
- **The port:** the settings' `stream_port` when set, else the game side's `port` (1024 to 65535,
  from `user.cfg` or the environment `[PTU build 13461600, provisional]`), else 2942. The game's side is
  `telemetry_auth.read_switches(live)` (the switches and the port, never the passphrase), through
  `sources.switches_side`; it is asked when the stream is made (at each game launch, after `_to_idle`) and
  when the settings are read again (`Stream.set_port`), not every tick; the reader is told only when the
  port in use changes, and then restarts its bridge once.
- **`status.json`'s `sources.stream_why`:** `refused`, `off in game` (`sources.STREAM_WHYS`: the game
  refused the passphrase, wants one and none was found, or asked to slow down; its telemetry service is
  off) or `no bridge` (plan R-S11: the bridge is not built, its hash or its SDK pin differs from
  `scsdk/bin/build.json` and the manifest, its layout fails, or it exits three times in a minute) or
  `no game folder` (above), else null; `sources.WHY_WORDS` is the four. Asked of `Stream.why()` (one
  `status()` call, never raising) at most every `service.WHY_S` (1 s) and only while the state is `waiting` / `stream`; null in every other
  state. A changed word is written at once and logged (`stream why=refused`, `stream why=no_bridge`,
  `stream why=-`). **No new state, no gate, nothing that mutes or scales an effect:** the state stays
  `waiting`, `why` stays `stream`, and force feedback stays on (the user, Dec 14). `python ffb/scffb.py
  status` prints it on the line under `stream_age_ms`. The dashboard (`dashboard/scdash/ffb.py`,
  `STREAM_WHY_TEXTS`) has a sentence for each of the four, and for null, an unknown value or a status
  without the key "Waiting for the game's telemetry stream."; the word stays "No stream".
- **No fallback:** with `no bridge` there is no snapshot, the service waits on `stream` and nothing older
  plays. `python tools/scsdk.py build` makes the bridge (game closed).
- **`stream_source`** chose between two readers until stage S7. A `settings.json` that still has it, with any
  value, loads as if it were not there (not counted as unknown), and the next `set` writes the file without
  it. `status.json`'s `sources.stream_source` is always `sdk`.
- **The fence:** under `SCFFB_TEST` a real `SdkReader` is refused (`Fenced`); a test hands in a stand-in as
  `reader`, and a game side as `side`.

**CIG's own force feedback data is empty.** The stream's messages have a `force_feedback` part; CIG's telemetry
page calls it "Not filled yet" `[ref, read Dec 19]`, and 0 of the 57,253 frames of that morning's capture had it
`[seen, Dec 19]`. So the effects stay worked out here, from the ship's readings. MOZA's SDK stays the way this
service drives the base; CIG's is looked at for force feedback only where it has something specific to Star
Citizen (the user, Dec 19, about 6:40 AM) `[told]`.

## One sender at a time, and the logon task

- **One sender at a time** (HOLD-A, commit `2bded44`): `moza.MozaBase.open()` takes a machine-wide
  hold (`hold.py`) before MOZA's DLL loads and gives it back after the SDK's end. The probe and
  `python tools/cockpit_preset.py check --base` are readers, take no hold, and work beside the
  service (plan §13.18). **Reviewed (T748, Dec 13, 8:51 PM): passed;** its fix round is on `main` (a reader's `sdk` refuses `command()` too). A reader beside a sender that is PLAYING force leaves its effects alone: the bench step `reader` (J6, T762) on the base, Dec 13, 10:43 PM, three opens and closes beside a 50 ms sine, longest gap 62.1 ms (100 allowed), amplitude 0.92 to 1.15 of the lead-in [seen, one run]; so the probe and `check --base` may run during a flight with force. HOLD-B (14c5fcd) and K3c (9:04 PM) are done.
- **The logon task `scffb`** was installed at 6:01 PM on Dec 13 by the lead, on the user's OK
  `[told]`. Read at 8:43 PM `[seen]`: `python ffb/scffb.py status` printed "scffb: no service is
  running" (exit 0, expected: the service was stopped); `schtasks /query /tn scffb` listed `scffb`,
  status Ready, next run N/A (exit 0); its verbose listing gives the last result 267011 (the
  scheduler's "has not yet run": the five-minute repetition begins at the next sign-in) and the
  action `pythonw.exe ffb\scffb.py run --background`, started in the main checkout.
  **Since Dec 14 the task passes `--trace`** (the user's choice, about 6:05 AM: every flight
  recorded for the tuning). **The five-minute relaunch starts only at a sign-in:** a `stop` (as
  before a bench) leaves the service down until the next sign-in or `schtasks /Run /TN scffb`.
  On Dec 14 the user flew a Hornet at 5:33 AM with no force for that reason: the service was
  stopped for the night's benches at 6:17 PM and came back only at their 5:37 AM sign-in
  (`log/scffb-20261214.log`) `[seen]`. After a bench, start it again, or tell the user before
  they fly.

## The files under `ffb/data/` (git-ignored)

`lock` (held for the process's life), `stop` (the `stop` command's request), `status.json` (written
whole every 2 s and at each change, removed at the end; the dashboard reads it), `settings.json`
(written by `set`, which the dashboard runs), `log/scffb-YYYYMMDD.log` and
`log/effects-YYYYMMDD.jsonl` (UTC dates, kept 14 days and 20 MB), `trace/` (with `run --trace`,
which the logon task passes since Dec 14: since T767 one file per game launch,
`trace-YYYYMMDD-HHMMSS.jsonl` by the UTC time the service saw the game start, opened at the log's
`game running` and closed at `game gone` and at the service's end, none while the game is closed;
trimmed by `service.trim_traces` at the start and at each open to 14 UTC days by the name's date
and 500 MB in all, oldest first, never the open file nor a file not named as a trace; the files
from before T767 are one per service start and read the same; `test_service_trace.py`),
`bench/bench-<stamp>.json` (each bench run's record, with the lead's `.out` captures beside some).
Outside the repo: the hold, `%LOCALAPPDATA%\scffb\hold.lock` with its note `hold.json`. Nothing
personal is written in any of them.

## Measuring the centering

- `python ffb/scffb.py centering [FILE ...]`, or `--before FILE ... --after FILE ...`, with `--json`
  for one JSON object: bench records (their `scale` step) and traces (their stick lines), told apart
  by content; with no file, the newest `scale` record and the two newest traces. No device: anyone.
- Units: deflection is (stick - 0.5) x 200 and the bench's fractions of the range x 200; torque is
  the trace's reading / 0.8192, the same SDK reading the bench takes (`MozaBase.torque_xy`), not a
  share; the pull is positive toward center. Every rule and limit is in `centering.py`'s docstring.
- After a change of the base's centering, `scale` passes again first (the bench's gate), then a
  flight with `--trace`; compare with `--before` (the old record, traces) `--after` (the new ones).
