# `scsdk/bridge/` — working notes for Claude

The bridge of plan T1000 (`.claude/scbot/notes/T1000/PLAN.md`, git-ignored): 7.3 the lines, 7.4 the
supervisor, 7.6 R-S1 to R-S11, 7.7 the tests. Built as stage S2 (T1007, Dec 18 2026). The human
page is [`README.md`](README.md); the SDK folder's notes are [`../CLAUDE.md`](../CLAUDE.md).
**Nothing uses the bridge yet:** the dashboard and the force feedback service still read the
stream with the old reader (S3 and S4 wire it in; the old reader goes at S7).

## Files

| File | What |
| --- | --- |
| `Cargo.toml`, `Cargo.lock` | CIG's four crates by `rev` (the manifest's commit; `tools/scsdk.py check` holds them to it); the lock committed, every build `--locked` |
| `build.rs` | runs `protoc` (PATH, or `PROTOC`) for a descriptor set of `../proto/` (`--include_imports`), and reads `tag`, `commit`, `schema` of `../sdk_manifest.json` into the program (`hello`) |
| `src/lib.rs` | the modules and the pin constants |
| `src/wire.rs` | every line of 7.3; a frame's JSON through `prost-reflect` from the descriptor; `why()`; the closed sets `STATES`, `AUTHS`, `WHYS`, `PROFILES` |
| `src/profile.rs` | **CIG's licence**: adapted from StarDeck's `game_install.rs` (its header lists the changes); the `Finder` that opens a file only when its `stat` changed (R-S7) |
| `src/supervisor.rs` | the loop of 7.4: looks every 5 s, spawns CIG's task, prints, aborts on `Unauthenticated` and spawns again only for a passphrase not refused (R-S6) |
| `src/sample.rs` | invented frames (sequence 1001 on, an invented contract at revision 3) for the tests and the mock |
| `src/main.rs` | the command line; stdin read to EOF on a thread of its own, then exit (R-S8); `tracing` to stderr at a fixed level (no environment variable raises it) |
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
Never while the game runs. No test opens anything but loopback ports of CIG's mock.

Tests (21, about 13 s when built): in `src/` 10 unit tests (`wire`: R-S5 `altitude` absent then
`0.0`, a no-presence zero printed, `why` of each text; `profile`: R-S7 one open over ten looks and
again after a size or time change, `user.cfg`, newest profile first, `facts` shows no character,
missing / unreadable); `tests/inprocess.rs` 6 (R-S6 on a paused clock, `end_stream`, `abort`,
`corrupt_frames`, `hang`, the descriptor round trip of a full frame); `tests/process.rs` 5 (a clean
run's lines and R-S8, R-S3's canary over stdout, stderr, the capture, the arguments and the
environment, R-S4 by name and by the mock's counter, `facts`, `no-passphrase` with no call).
A mutation run on Dec 18 (T1007): the R-S7 gate, R-S6's refused check, R-S5's default fields and
R-S8's stdin watch each removed, each caught.
