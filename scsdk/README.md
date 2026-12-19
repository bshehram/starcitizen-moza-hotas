# `scsdk/` — Cloud Imperium Games' Star Citizen SDK, pinned for this project

Star Citizen 5.0 comes with an official telemetry service: a local gRPC server in the game client
that sends what the ship and the player are doing, about 20 times a second, to programs on the
same PC. Cloud Imperium Games publish the **Star Citizen SDK** for it (source on GitHub,
`cig-oss/starcitizen-sdk`, one release for each game release). The SDK is written in Rust.

This folder holds the few files of that SDK that this project uses directly, and the pin that says
exactly which release of the SDK they come from. The side-screen dashboard and the force feedback
service in this repo read the game's telemetry through a small program built on CIG's own client
library at the pinned release, the [bridge](bridge/README.md), and through nothing else.

**This project is unofficial and independent. It is neither endorsed nor supported by Roberts
Space Industries or Cloud Imperium Games.**

**Where it stands (December 19, 2026):** the bridge is the one way both services read the game, since it
read a whole session side by side with the reader this project had written before, with not one
difference. The built program is not in the repo: build it once with the command below, and again after
taking a new SDK release.

## Whose files these are, and under which licence

| File | Whose | Licence |
| --- | --- | --- |
| `proto/sc/game/telemetry/v1/api.proto`, `proto/sc/game/telemetry/v1/types.proto` | Cloud Imperium Games: the layout of the telemetry service, copied byte for byte from the pinned release | the Star Citizen Developer Terms and Licence, in `LICENSE-CIG.txt` |
| `fields.toml` | Cloud Imperium Games: their catalog of the telemetry's fields (labels, units, limits), copied byte for byte | the same |
| `LICENSE-CIG.txt`, `NOTICE-CIG.txt` | Cloud Imperium Games: the licence and the notice that come with the SDK, byte for byte | the same |
| `sdk_manifest.json`, `.gitattributes`, `README.md`, `CLAUDE.md` | this project | MIT, like the rest of the repo |
| `bridge/` | this project, but for `bridge/src/profile.rs`, adapted from CIG's Stream Deck plugin | MIT; that one file under CIG's licence |

The MIT licence of this repo does **not** cover CIG's files. Their licence is source-available, not
open source: free, non-commercial and for Star Citizen only. It allows copying these files into a
project like this one, on the condition that the licence and the notice come with them, which is
why `LICENSE-CIG.txt` and `NOTICE-CIG.txt` sit beside them. None of CIG's artwork, icons or logos
is in this repo.

Nothing here sends anything anywhere: the telemetry stays on your PC.

## The pin

`sdk_manifest.json` names the SDK release (its tag, such as `sc-5.0.4`), the commit that tag
pointed to when it was pinned (a tag can be moved later; the commit cannot), the release ZIP's
name and SHA-256, the game version, schema and crate version the release states, and for each
copied file the path it has in CIG's repo and its SHA-256. It also records the release of CIG's
Stream Deck plugin that one source file of the bridge is adapted from.

The copies keep CIG's exact bytes, line endings included: `.gitattributes` stops git from
converting them.

## Commands

All from the repo's root folder, with Python 3.11 or newer (standard library only):

| Command | What it does |
| --- | --- |
| `python tools/scsdk.py check` | Checks that every copied file is here with the SHA-256 the pin gives, that the bridge is pinned to the same commit, and that its built program is the one recorded (`bridge: built`, or `not built`). Prints one line and exits 0 when all is well, one line per problem and exit 1 otherwise. Writes nothing and goes online for nothing. |
| `python tools/scsdk.py status` | Prints the pin. With `--online` it also asks GitHub's public release list (one anonymous request, nothing about you sent) and lists the SDK releases newer than the pin. |
| `python tools/scsdk.py update --tag sc-X.Y.Z` | Takes a new SDK release: downloads its ZIP and `SHA256SUMS` into a new temporary folder, checks the ZIP against the sum, reads the copied files out of it (nothing else is unpacked), prints what changed in the telemetry's layout and its field catalog, and only then rewrites the copies and the pin. `--dry-run` prints and writes nothing. `--zip FILE --sums FILE` uses a release already downloaded, and `--commit` gives the tag's commit when working offline. |
| `python tools/scsdk.py build` | Builds the bridge from source, runs its tests against CIG's mock of the game, and puts the program in `scsdk/bin/` (git-ignored). It needs Rust and `protoc` ([the dashboard's README](../dashboard/README.md#optional-the-telemetry-stream) says where to get them), goes online the first time to fetch the crates, and refuses to run while Star Citizen runs. |

## After a game patch

CIG publish one SDK release for each game release. After a patch:

1. `python tools/scsdk.py status --online` says whether a newer release is out.
2. `python tools/scsdk.py update --tag <the new tag> --dry-run` shows what changed in the layout
   (messages, fields and their numbers, names, types and labels, enum values) and in the field
   catalog (ids added, removed or changed), and writes nothing.
3. The same without `--dry-run` takes it; then `python tools/scsdk.py check` and `git diff scsdk/`.
4. `python tools/scsdk.py build` with the game closed: until then the dashboard and the force feedback
   service say `no bridge` and read nothing from the game.

The tools in [`../tools/`](../tools/README.md) are described in that folder's README; the repo as a
whole in [`../README.md`](../README.md).
