# `scsdk/bridge/`: working notes

The bridge: a Rust program on CIG's crates that reads the game's telemetry and prints it as lines. Both
services read the game through it and nothing else: the dashboard's `telemetry_sdk.SdkReader` runs `run` with
`--fields text`, the force feedback service the same reader with `--fields none`. Build it with
`python tools/scsdk.py build` from the repo root; its commands are `run`, `facts`, `layout`, `dump` and `version` ([`README.md`](README.md)). The folder's notes
are [`../AGENTS.md`](../AGENTS.md); the plan is `.claude/scbot/notes/T1000/PLAN.md` (git-ignored), 7.3, 7.4,
7.6 and 7.7.

## Rules

- **`gap` is not loss.** It counts frames the game built and did not send (one is sent about every 50 ms); two
  clients get different frames. Don't report it as dropped data.
- **No passphrase, no connection at all;** `no-passphrase` is printed once per profile state.
- **A frame line over 256 KiB is not printed** (stderr says so); its sequence counts in the next `gap`.
- **Never let cargo write `target/` under the repo.** By hand, `cargo test --release --locked` here with
  `CARGO_TARGET_DIR` outside the repo and `protoc` on PATH; with a letter outside ASCII in a path only the tool
  builds.
- **Toolchain: MSVC** (`x86_64-pc-windows-msvc`), not GNU. Every build is `--locked`.
- **CIG's crates are named by `rev`,** the pin's commit: `tools/scsdk.py update` rewrites them, not a hand.
- **The tests open nothing but loopback ports of CIG's mock.** Never build or test while the game runs.
- This folder holds no notes of its own: the crate stays code, and its notes are one file beside the SDK's.

## Index

| Open | When |
| --- | --- |
| [../notes/bridge.md](../notes/bridge.md) | Before any change to the bridge: "Files" (each source file's job), "Decisions made at the build", "Not as the brief asked", "Running" (the build, the 31 tests and what each proves) |
| [../notes/tool.md](../notes/tool.md) | What `build` does and checks, and the plain folder it may build in |
| `../../dashboard/AGENTS.md`, *How the stream reaches the page* | What the services do with the bridge's lines |
