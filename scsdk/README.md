# The telemetry bridge, on Cloud Imperium Games' Star Citizen SDK (`scsdk/`)

Since Star Citizen 5.0 the game has an official telemetry service: while you play, it sends what the
ship and the player are doing, about 20 times a second, to programs on the same PC that hold its
passphrase. Cloud Imperium Games (CIG) publish the **Star Citizen SDK** for it, with the source on
GitHub (`cig-oss/starcitizen-sdk`) and one release for each game release.

The [force feedback](../ffb/README.md) and the [dashboard](../dashboard/README.md) in this repo read
that telemetry through one small program, the **bridge**, built on CIG's own client library, and
through nothing else. You build it once, from source; no built program is in the repo. This folder
holds the bridge's source, the few files of CIG's SDK the project uses directly, and the pin that says
which release they come from.

It is optional: without it the dashboard still follows the game's log, but it has no ship readings and
no balance, and the force feedback has nothing to play.

**This project is unofficial and independent. It is neither endorsed nor supported by Roberts
Space Industries or Cloud Imperium Games.**

## Build the bridge

The quick way is `Install.cmd`: [the front page's quick start](../README.md#quick-start). The steps below are the
same thing by hand. `Install.cmd` asks before it builds the bridge, and gets only the tools you don't have yet.

You need three free tools. In PowerShell, with Windows' own package manager:

```powershell
winget install Rustlang.Rustup
winget install Google.Protobuf
winget install Microsoft.VisualStudio.BuildTools --override "--passive --wait --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.26100"
```

They are Rust 1.88 or later ([rustup.rs](https://rustup.rs)), `protoc`
([its releases](https://github.com/protocolbuffers/protobuf/releases)), and the C++ compiler and
Windows SDK that Rust needs on Windows
([rustup's page about it](https://rust-lang.github.io/rustup/installation/windows-msvc.html)); the
third is about 4.4 GB, Windows asks for an administrator's OK for it, and Visual Studio with *Desktop
development with C++* does as well. By installing them you accept each maker's license terms
([Microsoft's](https://visualstudio.microsoft.com/license-terms/)). Open a **new** PowerShell afterwards, close
the game, and from the repo's folder:

```powershell
python tools/scsdk.py build
python tools/scsdk.py check     # should end with "bridge: built"
```

The first build goes online for CIG's crates and takes a few minutes. It also runs the bridge's
tests, against CIG's own stand-in for the game.

If your Windows user name has a letter that is not English (ë, 美), the build says so and runs in a folder of its own
under `C:\ProgramData`, because `protoc` cannot read such a path. It deletes that folder at the end. If you closed the
window in the middle, `python tools/scsdk.py clean` deletes what is left.

Then switch the telemetry on in the game: *Options → Comms, FOIP, VR & Head Tracking → Game
Telemetry* → **Yes**. The game makes a passphrase, which the bridge finds by itself and never shows.
Leave *Game Telemetry Actions* off: nothing here presses anything in the game.

| It says | What to do |
| --- | --- |
| `cargo is not installed` | Install Rust, and open a new PowerShell. |
| `protoc is not on PATH` | Install `protoc`, and open a new PowerShell. |
| `linker 'link.exe' not found`, from cargo | The C++ build tools are missing: the third line above. |
| It refuses because Star Citizen runs | Close the game and run it again. |

Nothing here sends anything off your PC. While the game runs with *Game Telemetry* on, any program on
your PC that has the passphrase can read the stream, so don't share it, or a log that holds it. CIG say
the service may change between releases.

## Whose files these are, and under which license

| File | Whose | License |
| --- | --- | --- |
| `proto/sc/game/telemetry/v1/api.proto`, `proto/sc/game/telemetry/v1/types.proto` | Cloud Imperium Games: the layout of the telemetry service, copied byte for byte from the pinned release | the Star Citizen Developer Terms and License, in `LICENSE-CIG.txt` |
| `fields.toml` | Cloud Imperium Games: their catalog of the telemetry's fields (labels, units, limits), copied byte for byte | the same |
| `LICENSE-CIG.txt`, `NOTICE-CIG.txt` | Cloud Imperium Games: the license and the notice that come with the SDK, byte for byte | the same |
| `sdk_manifest.json`, `.gitattributes`, `README.md`, `CLAUDE.md` | this project | MIT, like the rest of the repo |
| `bridge/` | this project, but for `bridge/src/profile.rs`, adapted from CIG's Stream Deck plugin | MIT; that one file under CIG's license |

The MIT license of this repo does **not** cover CIG's files. Their license is source-available, not
open source: free, non-commercial and for Star Citizen only. It allows copying these files into a
project like this one, on the condition that the license and the notice come with them, which is
why `LICENSE-CIG.txt` and `NOTICE-CIG.txt` sit beside them. None of CIG's artwork, icons or logos
is in this repo.

## The pin

`sdk_manifest.json` names the SDK release (its tag, such as `sc-5.0.4`), the commit that tag
pointed to when it was pinned (a tag can be moved later; the commit cannot), the release ZIP's
name and SHA-256, the game version, schema and crate version the release states, and for each
copied file the path it has in CIG's repo and its SHA-256. It also records the release of CIG's
Stream Deck plugin that one source file of the bridge is adapted from.

The copies keep CIG's exact bytes, line endings included: `.gitattributes` stops git from
converting them.

## Commands

All from the repo's root folder, with Python 3.12 or newer (standard library only):

| Command | What it does |
| --- | --- |
| `python tools/scsdk.py check` | Checks that every copied file is here with the SHA-256 the pin gives, that the bridge is pinned to the same commit, and that its built program is the one recorded (`bridge: built`, or `not built`). Prints one line and exits 0 when all is well, one line per problem and exit 1 otherwise. Writes nothing and goes online for nothing. |
| `python tools/scsdk.py status` | Prints the pin. With `--online` it also asks GitHub's public release list (one anonymous request, nothing about you sent) and lists the SDK releases newer than the pin. |
| `python tools/scsdk.py update --tag sc-X.Y.Z` | Takes a new SDK release: downloads its ZIP and `SHA256SUMS` into a new temporary folder, checks the ZIP against the sum, reads the copied files out of it (nothing else is unpacked), prints what changed in the telemetry's layout and its field catalog, and only then rewrites the copies and the pin. `--dry-run` prints and writes nothing. `--zip FILE --sums FILE` uses a release already downloaded, and `--commit` gives the tag's commit when working offline. |
| `python tools/scsdk.py build` | Builds the bridge from source, runs its tests against CIG's mock of the game, and puts the program in `scsdk/bin/` (git-ignored). [Build the bridge](#build-the-bridge) has what it needs. It refuses to run while Star Citizen runs. |
| `python tools/scsdk.py clean` | Deletes the folder under `C:\ProgramData` of a build that was cut off. Only a build under a path with a letter that is not English makes one. |

## After a game patch

CIG publish one SDK release for each game release. If the readings stop after a patch, first look
whether this repo has followed: `git pull`, then `python tools/scsdk.py build` with the game closed. (Set up with
`Install.cmd`? Download the ZIP again and double-click the new one: it builds the bridge again when it changed.)
To take a new release yourself:

1. `python tools/scsdk.py status --online` says whether a newer release is out.
2. `python tools/scsdk.py update --tag <the new tag> --dry-run` shows what changed in the layout
   (messages, fields and their numbers, names, types and labels, enum values) and in the field
   catalog (ids added, removed or changed), and writes nothing.
3. The same without `--dry-run` takes it; then `python tools/scsdk.py check` and `git diff scsdk/`.
4. `python tools/scsdk.py build` with the game closed: until then the dashboard and the force feedback
   service say `no bridge` and read nothing from the game.

The bridge itself is described in [`bridge/`](bridge/README.md), the repo as a whole in the
[front page](../README.md).
