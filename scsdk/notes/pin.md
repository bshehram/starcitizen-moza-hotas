# `scsdk/`: what is here, whose it is, and the pin

CIG's files and ours, the licence's limits, the pin's values and the manifest.

Moved word for word out of the always-loaded notes of `scsdk/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `scsdk/`; only the targets of relative links were rewritten for this folder.

## What the folder is, and where it stands

CIG's Star Citizen SDK (`cig-oss/starcitizen-sdk`), pinned for this project: the five files of CIG's
the repo holds a copy of, the pin, and the bridge program built on CIG's Rust crates (stage S2 of
plan T1000; its notes are [`bridge/AGENTS.md`](../bridge/AGENTS.md)). The plan is `.claude/scbot/notes/T1000/PLAN.md` (git-ignored), sections
7.2 (the parts and the pin), 7.6 (R-S1 to R-S11), 7.8 (upgrades) and 7.10 (stages). The human page
is [`README.md`](../README.md). The tool is [`../tools/scsdk.py`](../../tools/scsdk.py), its tests
`../tools/test_scsdk.py`, its invented test data `../tools/scsdk_fixture/`.

**Where it stands (Dec 19 2026, stage S7):** the bridge is the only way the dashboard and the force
feedback service read the game's telemetry: `../dashboard/scdash/telemetry_sdk.py`'s `SdkReader` runs
`bin/scbridge.exe`, one for each service, after `check_program` (R-S2) passes; how the stream goes on
from there is in `../dashboard/AGENTS.md`, "How the stream reaches the page", and why there is no other
reader in `../dashboard/DECISIONS.md` TM-30. `check`, `status`, `update` and `build` are built and tested;
the bridge (`bridge/`) builds from source and its 31 tests pass against CIG's mock (T1007, T1010); its
commands are `run`, `facts`, `layout`, `dump` and `version` (`bridge/README.md`). On LIVE it read a whole
session on Dec 19 beside our own reader of then, 2,185 and 1,983 snapshots compared, every one the same
**[seen]**. The user accepted CIG's licence for this project and the copies in this public repo on Dec 18
(plan T1000 section 12) **[told]**. **`bin/` is built, never committed:** with no `bin/scbridge.exe`, or one
of another commit than the pin, both services say `no bridge` and there is no stream, so a build belongs to
every fresh checkout that runs them and to every `update`.

## What is here, and whose

| Path | Whose | How it is kept |
| --- | --- | --- |
| `LICENSE-CIG.txt` | CIG's `LICENSE` (the Star Citizen Developer Terms and Licence) | byte for byte, SHA-256 in the manifest |
| `NOTICE-CIG.txt` | CIG's `NOTICE` | byte for byte |
| `proto/sc/game/telemetry/v1/api.proto`, `types.proto` | CIG's, from `crates/sc-telemetry-proto/proto/` | byte for byte |
| `fields.toml` | CIG's, from `crates/sc-field-catalog/` | byte for byte |
| `sdk_manifest.json` | ours | written by `update` (`render_manifest`: two-space JSON in its own key order, LF) |
| `.gitattributes` | ours | `proto/** -text`, `fields.toml -text`, `*-CIG.txt -text`: git never converts their line endings (`core.autocrlf` is on here) |
| `README.md`, `AGENTS.md` | ours | the docs convention: the README links only to README files |
| `bridge/` | ours, stage S2 | `Cargo.toml`, `Cargo.lock` (committed), `build.rs`, `src/` (with `profile.rs` adapted from CIG's StarDeck `game_install.rs`, opening with CIG's SPDX lines and a list of changes), `tests/` |
| `bin/` | built, git-ignored (`.gitignore`: `scsdk/bin/`) | `scbridge.exe`, `scbridge-mock.exe`, `build.json` |

**Nothing else of CIG's enters the repo:** no other source file, no artwork, icon or logo (licence
§3), no part of the release ZIP's `THIRD_PARTY_*` files. The licence (§1) allows the copies on
condition that the licence and notices come with every copy and changes are identified: the five
files are unchanged, and `bridge/src/profile.rs` lists its changes. The root `LICENSE` and
`README.md` say that the MIT licence does not cover these files (the lead's sentences, plan 7.2).
The README carries the licence's required line, word for word: "This project is unofficial and
independent. It is neither endorsed nor supported by Roberts Space Industries or Cloud Imperium
Games."

**The pin's values** (sc-5.0.4, commit `6142464dc436238ea2b69ba714de5605272742ea`, ZIP SHA-256
`691f7e2c...dbefdfbc`, game Star Citizen Alpha 5.0.0, schema `sc.game.telemetry.v1`, crates 0.2.0)
are plan 7.2's **[seen: `git ls-remote` and the GitHub API by T1000]**. The five copies' SHA-256
were checked against the plan's before copying, and equal the files inside the release ZIP
`starcitizen-sdk-sc-5.0.4.zip` (whose SHA-256 equals its `SHA256SUMS` line), each under the ZIP's
one top folder `starcitizen-sdk-sc-5.0.4/` at its `from` path **[seen, T1003, Dec 18]**. The
published protos hold 202 fields and 74 enum values in 47 messages and 14 enums, and `fields.toml`
138 ids, by `tools/scsdk.py`'s reader **[seen, T1003]**; T1000 counted the same 202 and 74.

## The manifest

```
sdk:      repo, tag (sc-X.Y.Z), commit (40 hex), zip, zip_sha256, game, schema, crates   (all required)
stardeck: repo, tag, commit, adapted {path in CIG's plugin repo: sha256}                  (kept as is)
files:    {path here: {from: path in CIG's repo, sha256}}                                 (at least one)
```

A key given twice, a `files` name or `from` that is not a plain relative path (`..`, a backslash,
a drive), a short commit or a missing key is `MANIFEST ...` and exit 1. `update` changes only
`sdk.tag`, `commit`, `zip`, `zip_sha256`, `game`, `schema`, `crates` and each file's `sha256`; it
keeps `from`, the file list and `stardeck`. A test keeps the tracked manifest in the form
`render_manifest` writes, so an update's diff shows values only.
