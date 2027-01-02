# `scsdk/bridge/`: the bridge

Its files, the decisions made at the build, where it differs from its brief, running it and its tests. (The crate's folder holds no notes: they are here.)

Moved word for word out of the always-loaded notes of `scsdk/bridge/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `scsdk/bridge/`; only the targets of relative links were rewritten for this folder.

Sections:
- Files
- Decisions made at the build (plan 7.3's "verify at build")
- Not as the brief asked
- Running

The bridge of plan T1000 (`.claude/scbot/notes/T1000/PLAN.md`, git-ignored): 7.3 the lines, 7.4 the
supervisor, 7.6 R-S1 to R-S11, 7.7 the tests. Built as stage S2 (T1007, Dec 18 2026). The human
page is [`README.md`](../bridge/README.md); the SDK folder's notes are [`../AGENTS.md`](../AGENTS.md).
**Both services read the game through it and nothing else** since stage S7 (Dec 19 2026): the
dashboard's `telemetry_sdk.SdkReader` runs `run` with `--fields text`, the force feedback service's the
same reader with `--fields none` (`../../dashboard/AGENTS.md`, "How the stream reaches the page").

**`gap` is not loss.** A frame's `sequence` rises by 1 for each frame the game builds (CIG's proto,
`FrameHeader.sequence`), and the stream sends one about every 50 ms, so `gap` (the step from the frame
before, less one) counts frames the game built and did not send, with the odd line over the size limit
below **[seen 2026-12-19: 57,253 frames in one capture, 50 ms apart at the median, never more than 5 built
frames from one sent to the next]**. Two clients get different frames. Whether the events of an unsent
frame come with a later one is not known.

## Files

| File | What |
| --- | --- |
| `Cargo.toml`, `Cargo.lock` | CIG's four crates by `rev` (the manifest's commit; `tools/scsdk.py check` holds them to it); the lock committed, every build `--locked` |
| `build.rs` | runs `protoc` (PATH, or `PROTOC`) for a descriptor set of `../proto/` (`--include_imports`), and reads `tag`, `commit`, `schema` of `../sdk_manifest.json` into the program (`hello`) |
| `src/lib.rs` | the modules and the pin constants |
| `src/wire.rs` | every line of 7.3; a frame's JSON through `prost-reflect` from the descriptor; `why()`; `gap()`; the closed sets `STATES`, `AUTHS`, `WHYS`, `PROFILES`; `layout()`, the line of `scbridge layout` (plan T1009 4.2, stage S2b): written by hand from `POOL` so the messages and fields keep the descriptor's order; `optional` is `proto3_optional` alone, `oneof` a real oneof's index (a proto3 optional's synthetic one is `null`), an enum `{"<number>": "<value name>"}` (the first name where two share a number) |
| `src/profile.rs` | **CIG's licence**: adapted from StarDeck's `game_install.rs` (its header lists the changes); the `Finder` that opens a file only when its `stat` changed (R-S7) |
| `src/supervisor.rs` | the loop of 7.4: looks every 5 s, spawns CIG's task, prints, aborts on `Unauthenticated` and spawns again only for a passphrase not refused (R-S6) |
| `src/dump.rs` | `scbridge dump`: a capture file read record by record (varint length, then a frame; at most `MAX_RECORD`, 64 MiB), printed as `hello` and `frame` lines with `run`'s gap rule (`wire::gap`); a record the file ends inside or that does not decode: the whole frames before it printed, one line on stderr, exit 1 |
| `src/sha256.rs` | SHA-256 by hand (FIPS 180-4, held to NIST's and hashlib's examples), for `layout`'s `hash`: no crate added to `Cargo.lock` for it |
| `src/sample.rs` | invented frames (sequence 1001 on, an invented contract at revision 3) for the tests and the mock |
| `src/main.rs` | the command line; stdin read to EOF on a thread of its own, which then tells the run to stop and, 1 s later (`HARD_STOP`), ends the process with exit 0 whatever the run is doing (R-S8: a run blocked writing to a stdout nobody reads, a full pipe, never sees the stop; review T1008 F1); `--addr` checked by `addr.rs` before anything else of `run`; `tracing` to stderr at a fixed level (no environment variable raises it) |
| `src/addr.rs` | loopback only (the lead's ruling on review T1008, F2): `--addr` is `127.0.0.1`, `[::1]` or `localhost` (any case) with a port 1 to 65535, bare or after `http://` / `https://`, nothing before the host or after the port; else exit 2 with `scbridge: addr-not-loopback: ...` or `addr-malformed` on stderr (`ADDR_REFUSALS`), nothing on stdout, the address never printed |
| `src/bin/scbridge-mock.rs` | CIG's `MockServer` as a program: prints `{"t":"mock","addr":...}`, at stdin's close `{"t":"counters",...}`; the passphrase only from `--passphrase-file` |
| `tests/` | `common/mod.rs` (scratch LIVE folder, the mock on a thread, `check_line` against the closed sets), `process.rs` (the program), `inprocess.rs` (the supervisor and the descriptor) |

## Decisions made at the build (plan 7.3's "verify at build")

- **Frame JSON:** `prost-reflect` 0.16.5 with `serde`, against prost 0.14.6 (it builds; `pbjson`
  not needed). `SerializeOptions`: proto names, enum names, 64-bit integers as numbers,
  `skip_default_fields(false)`: prost-reflect then prints a field when it has no presence or is set
  (`fields.rs`, `!supports_presence() || has()`), which is 7.3's rule. Floats are written straight
  to text (`serde_json::Serializer`), so an `f32` keeps its shortest text (`0.82`), never through
  `serde_json::Value` (which widens to `0.8199999928474426`).
- **`why`:** CIG's `ConnectionStatus::Disconnected { last_error: Option<String> }` holds
  `ClientError`'s Display text (`error.rs`): `could not reach the game at ...` and `... is not a
  usable telemetry endpoint ...` are `connect`; `malformed telemetry frame ...` is `malformed`;
  `telemetry RPC failed: code: '<description>'...` (tonic 0.14.6's `Status` Display) is placed by
  matching the description against `tonic::Code::from_i32(n).description()`: 14 `unavailable`, 8
  `throttled`, 12 `unimplemented`, another code `rpc` with its number; any other text `rpc` with no
  code; `None` (the game ended the stream with OK) `ended`. Only the word and the number are printed.
- **Toolchain:** MSVC (`x86_64-pc-windows-msvc`, VS Build Tools 2026), not GNU (T1002).
- **`facts`** has one key beyond the plan's: `passphrase.invalid`, true when a passphrase is there
  that CIG's `Passphrase::parse` refuses (not printable ASCII, over 128 characters).
- **No passphrase:** no connection at all; `no-passphrase` is printed once per profile state.
- **A frame line over 256 KiB** is not printed (stderr says so); its sequence counts in the next
  frame's `gap`. A frame is written to `--capture` only when printed.
- **`--capture-max-bytes N`** (S2b): once the file holds N bytes no more records are written (one
  WARN line on stderr, once), so it ends at most one frame past N; frames go on printing. Only with
  `run --capture`, N a whole number above 0, else exit 2. The file is made new at each start (`File::create`:
  one of the same name is overwritten), so the dashboard gives every start a name of its own; how long
  captures are kept is the user's (nothing deletes them).
- **`layout`** (S2b) has 47 messages, 202 fields, 14 enums and 74 values at sc-5.0.4, `hash`
  `47456046e6f7f312` [seen, T1010]. The S2b brief's example enum `GearState` is not in the pinned
  protos: the gear is `VehicleFlightState.gear`, enum `VehicleComponentDeploymentState`.

## Not as the brief asked

- **`hang` gives no `disconnected`.** CIG's client has no idle timeout and its docs say never to wait
  for a frame ("a game on the main menu may not send"), so a stream that stops sending is a live
  session. A frame watchdog of ours would break the menu case. The test asserts the opposite: still
  `connected`, no `disconnected`, and the run still ends within 2 s.
- **SPDX lines:** CIG's `game_install.rs` has none in the file; StarDeck's `REUSE.toml` gives them
  for `crates/**`. `profile.rs` writes those two lines and says so.

## Running

`python tools/scsdk.py build` (from the repo root): the pins, `cargo build --release --locked`,
`cargo test --release --locked`, the programs into `../bin/`, `../bin/build.json` last. By hand:
`cargo test --release --locked` here, with `CARGO_TARGET_DIR` outside the repo (the tool's default is
`<temp>/scsdk-bridge-target`; never let cargo write `target/` under the repo) and `protoc` on PATH.
That needs paths of plain ASCII: with any other letter in one, only the tool builds (`../AGENTS.md`, "The plain folder").
Never while the game runs. No test opens anything but loopback ports of CIG's mock.

Tests (31, about 13 s when built): in `src/` 12 unit tests (`sha256` among them) (`wire`: R-S5 `altitude` absent then
`0.0`, a no-presence zero printed, `why` of each text; `profile`: R-S7 one open over ten looks and
again after a size or time change, `user.cfg`, newest profile first, `facts` shows no character,
missing / unreadable; `addr`: the forms taken and refused); `tests/inprocess.rs` 8 (R-S6 on a paused
clock, `end_stream`, `abort`, `corrupt_frames` (each also: the line right after every connect,
the reconnect's too, is a `contract` line), `hang`, the descriptor round trip of a full frame,
CIG's 1 s gap before the first call after a refusal (`after_rejection`, the passphrase looked for
every 50 ms), a contract line over 256 KiB not printed); `tests/process.rs` 11 (a clean run's lines
and R-S8, R-S8 with stdout never read (a full pipe), R-S3's canary over stdout, stderr, the
capture, the arguments and the environment, R-S4 by name and by the mock's counter, `facts`,
`no-passphrase` with no call, an `--addr` that is not loopback refused with nothing printed; and
S2b's four: `layout` against the pool, field by field; the capture's cap with every frame still
printed; `dump` of a run's capture equal to the run's lines; `dump` of a file cut short).
`tests/common/mod.rs`'s `MockThread::counters()` reads the mock's counters while it runs.
A mutation run on Dec 18 (T1007): the R-S7 gate, R-S6's refused check, R-S5's default fields and
R-S8's stdin watch each removed, each caught. Review T1008's mutation run found three rules no
test held (M2 the gap after a refusal, M4 the cap on lines that are not frames, M5 the contract
after each connect) and a fault (F1, the unread stdout); T1010 added the tests above and ran the
three again with F1's exit and F2's check removed: see `.claude/scbot/notes/T1010/HANDOFF.md`.
