# scbridge: the telemetry bridge

You don't run this by hand: [build it once](../README.md#build-the-bridge), and the dashboard and the
force feedback start it themselves. This page is for whoever changes it.

A small program of ours, written in Rust, built from source on Cloud Imperium Games' official Star
Citizen SDK crates. It connects to the game's local telemetry service with CIG's own client, finds
the telemetry passphrase in the game's saved profile (as CIG's StarDeck does), and prints what the
game sends as lines of JSON for the dashboard and the force feedback service to read. Everything it
sends to the game is sent by CIG's client. It never presses a game action, and it never shows the
passphrase.

- `scbridge run --live <LIVE folder>`: the stream, one JSON line at a time, until its input closes.
  Only an address on this PC is taken (`--addr`: `127.0.0.1`, `[::1]` or `localhost`). With
  `--capture FILE` it also records each printed frame in CIG's capture format, and with
  `--capture-max-bytes N` it stops recording once the file holds N bytes (frames go on printing).
- `scbridge layout`: one JSON line describing the telemetry messages and enums, read from the
  copied protos.
- `scbridge dump --capture FILE`: a recorded capture printed as `run` would have printed it.
- `scbridge facts --live <LIVE folder>`: whether a passphrase was found, its length and shape, never
  a character of it.
- `scbridge version`: the program's and the SDK's versions.
- `scbridge-mock`: a fake game for tests, around CIG's mock server.

Build and test it with `python tools/scsdk.py build` (Rust and `protoc` needed; it refuses while the
game runs). The SDK's own folder is described in [`../README.md`](../README.md).

`src/profile.rs` is adapted from CIG's StarDeck and stays under CIG's license
(`../LICENSE-CIG.txt`); the rest of this folder is ours, under the repo's MIT license.
