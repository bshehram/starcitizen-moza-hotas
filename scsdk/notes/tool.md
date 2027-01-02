# `tools/scsdk.py`: `check`, `update`, `status`, `build`, `clean`

What each line of `check` means, how `update` works and its traps, the build and its plain folder, the tests, and what is easy to break.

Moved word for word out of the always-loaded notes of `scsdk/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `scsdk/`; only the targets of relative links were rewritten for this folder.

Sections:
- `check`: what each line means
- `update`: how it works, and its traps
- `status --online`, `build` and `clean`
- Tests
- Easy to break

## `check`: what each line means

Exit 0 and one line `scsdk: <tag> (<commit, 12>), <n> files, bridge: built | not built`. Otherwise
exit 1 and one line per fault, the fixed word first:

| Word | Fault |
| --- | --- |
| `MANIFEST` | the manifest is missing, not JSON, or not of the shape above |
| `MISSING` / `HASH-DIFF` | a listed copy is not here / its SHA-256 is not the manifest's |
| `CARGO-TOML` | `bridge/Cargo.toml` exists and does not parse |
| `NO-SDK-DEP` | it names no dependency whose `git` is CIG's repo (`https://github.com/cig-oss/starcitizen-sdk`, with or without `.git`, any case) |
| `NO-REV` / `REV-DIFF` | such a dependency is pinned by `tag`, `branch` or nothing / by a `rev` that is not `sdk.commit`. Read in `[dependencies]`, `[dev-dependencies]`, `[build-dependencies]`, `[target.*.…]`, `[workspace.dependencies]` and `[patch.*]` |
| `NO-LOCK` | `bridge/Cargo.lock` is missing or does not parse (every build is `--locked`) |
| `LOCK-REV` / `LOCK-STALE` | a locked package from CIG's repo is locked at another commit (the part after `#` in its `source`) / the lock holds none |
| `BUILD-JSON`, `BUILD-COMMIT`, `BUILD-MISSING`, `BUILD-HASH` | `bin/build.json` exists and does not parse or gives no SHA-256 / its `sdk_commit` is not `sdk.commit` / `bin/scbridge.exe` is missing / its SHA-256 is not the one `build.json` gives |

"built" needs `bin/build.json` and every check of it passing. **`build.json`'s shape, for S2:** a
JSON object with at least `sdk_commit` (the manifest's commit at the build) and `sha256` (of
`bin/scbridge.exe`); S2 may add keys (the mock program's hash, the cargo version), which `check`
ignores. R-S2 also wants the Python side to start only a `scbridge.exe` whose SHA-256 equals
`build.json`'s: that is `telemetry_sdk.check_program`'s, not `check`'s.

## `update`: how it works, and its traps

- **Sources:** with no `--zip`, the ZIP and `SHA256SUMS` come from
  `https://github.com/cig-oss/starcitizen-sdk/releases/download/<tag>/` (asset names
  `starcitizen-sdk-<tag>.zip`, `SHA256SUMS`, as on every release so far **[seen, the GitHub API]**)
  into a new `tempfile.mkdtemp(prefix="scsdk-update-")` folder, never under the repo. HTTPS only,
  redirects to HTTPS only (GitHub sends downloads to its object store), certificate checks on, a
  generic User-Agent (`release-check/1.0`) and nothing else of ours, at most 64 MiB.
- **Order:** the sum, every member name (absolute, a drive, NUL or a `..` part anywhere refuses the
  whole ZIP), the six members read into memory (each listed `from`, and `SDK_VERSION.md` for
  `game` / `schema` / `crates`: the rows *Game version*, *Telemetry schema*, *Rust crates*), the
  commit (`git ls-remote --tags <repo> refs/tags/<tag> refs/tags/<tag>^{}`, the peeled commit
  first; `--commit` instead, offline), the diffs, the new revs of `bridge/Cargo.toml`; only then
  the writes, each through a temporary file and a rename, the manifest last. A refusal prints
  `REFUSED: ... Nothing was written.` and exit 1. The members are looked up as `<top>/<from>`
  when every member sits under one top folder, as in CIG's ZIP, else as `<from>`.
- **The protos' diff** comes from a small proto3 reader in the tool (`_Parser`): package, nested
  messages and enums, `optional` / `repeated`, `oneof` (label `oneof <name>`), `map<K, V>`,
  `reserved`, options and `[...]` field options; services, imports and `extend` are skipped;
  `group` and anything it does not know refuse the update ("fix tools/scsdk.py's reader first"),
  since a diff it cannot make is not shown as "no change". Fields are compared by number within
  their message (a rename at one number is `~`), enum values by name (a renumbering is `~`). A
  type written with the package (`sc.game.telemetry.v1.FrameHeader`, `.sc...`) is shown without
  it; a type named relative to a nested scope is shown as written. When the bytes changed but no
  schema line did, it says "comments or layout only".
- **`fields.toml`:** ids added, removed, and changed (an entry whose table differs).
- **The bridge:** every `rev` of a dependency on CIG's repo is rewritten from the old commit to the
  new one; when one is not at the old commit, the update refuses (`check` names it). The lock is
  then stale (`LOCK-REV`) until cargo updates it in `bridge/`: S2's build routine.
- **Untrusted data:** a member name or a tag from the network is printed only as a bounded `repr`.

## `status --online`, `build` and `clean`

`status --online` is one GET of `https://api.github.com/repos/cig-oss/starcitizen-sdk/releases?per_page=100`
(anonymous: 60 requests an hour per address), and lists the `sc-X.Y.Z` tags newer than the pin,
drafts left out, prereleases marked. `tools/guide.py patch` could run it as a step (a suggestion of
plan 7.8; `tools/scguide/patch.py` is not this folder's).

`build` refuses with exit 3 while `StarCitizen.exe` runs (or when `tasklist` cannot be read), and
exits 2 when `cargo` (PATH, else `<CARGO_HOME>/bin`) or `protoc` (PATH, or `PROTOC`) is missing or
there is no `bridge/Cargo.toml`, and exits 1, before cargo runs and with nothing written, when a copy of
CIG's files is missing or not the manifest's (`copy_faults`, the same `MISSING` / `HASH-DIFF` lines as
`check`: `build.rs` compiles `proto/` into the program, review T1008 F4) or the bridge is not pinned
(`bridge_faults`). Then
`cargo build --release --locked` and `cargo test --release --locked` in `bridge/`, cargo's build
folder outside the repo (`CARGO_TARGET_DIR`, else `<temp>/scsdk-bridge-target`); only when both pass
are `scbridge.exe` and `scbridge-mock.exe` copied into `bin/` and `bin/build.json` written last
(`sdk_commit`, `sha256`, `mock_sha256`, `rustc`, `built_unix_ms`); it ends with `check`'s line and
exit code. A cold build is about a minute here **[seen, T1007]**, 105 s with everything downloaded again
**[seen, T1209, Dec 28 2026]**. A step that takes too long, or that Ctrl+C stops, is ended with the programs it
started (`run_held`, `run_shown`). Rust and
`protoc` are installed on the user's PC since Dec 18 (T1002: Rust 1.100.1 with the MSVC toolchain,
`protoc` 36.2) **[told, by the lead]**.

**The plain folder (T1209, Dec 28 2026).** On Windows `protoc` reads its arguments in the PC's old code page and takes
them for UTF-8, so with a letter outside ASCII in an absolute path it says "directory does not exist" (36.2; a space
and an `&` are fine) **[seen]**. It gets such paths from our `build.rs` (the repo, cargo's build folder) and from the
build script of CIG's `sc-telemetry-proto` (cargo's home, the temporary folder), which is not ours to change, and it
does not find its own `include` beside itself under one. All of them sit under the user's name, so a name such as Zoë
was enough for no bridge. When the path of the repo's folder, cargo's home, the temporary folder, cargo's build folder
or `protoc` has such a letter (`is_plain`: as given, and with short names and links followed), `cmd_build` runs cargo
in a new folder `%ProgramData%\scsdk-build-<16 hex digits>` (under the system drive's root when that one cannot be
made; exit 1 and "no plain folder could be made" when neither can):

- **In it** (`lay_out`): this folder without `bin/`, `protoc` with its `include` (one with a plain path, or with no
  `include` beside it, such as a shim, is used where it is), `CARGO_HOME`, `CARGO_TARGET_DIR`, `TEMP` and `TMP`. The
  person's `config.toml` of cargo comes along (a proxy, a mirror), their credentials do not. cargo's own folder goes
  first on `PATH`: rustup's cargo looks for `rustc` in `<CARGO_HOME>/bin`, where there is none now, and then on `PATH`.
- **Rust stays where it is**: with rustup's home under `Zoë & Sam` and under `美咲` both builds passed **[seen]**.
- **It is deleted at the end**, also after a failure and Ctrl+C **[seen, real builds stopped after 50 s]**. A build
  that is ended from outside cannot: its folder goes with the next such build, with `scsdk.py clean`, with Setup when
  Setup ended it, or with Setup's Remove. The open file `in-use` in it keeps a second build's hands off.
- It takes 0.65 GB at its largest and downloads the crates each time (110 s here) **[seen]**. With plain paths nothing
  of this happens, and every line printed is what it was.

## Tests

`python tools/test_scsdk.py` (75 tests, 8 s **[seen, T1209, Dec 28]**; those of `build` run it with a stand-in for
cargo, and `PlainFolder`'s stand-in fails, as the real one does, on any path with a letter outside ASCII). They read the
real folder without writing to it (`check` passes, the manifest's form, the five names, LF and
`git check-attr` saying `text: unset`, the counts above while the pin is sc-5.0.4, the
`.gitignore` line), and work on copies of `../tools/scsdk_fixture/` in temporary folders for the
rest: `scsdk/` there is an invented pinned folder (tag sc-0.0.1, commit `0123456789ab...`) and
`release/` an invented newer release laid out as CIG's repo, from which the tests build ZIPs. Its
`types.proto` differs from the pinned one in exactly three ways (a field added, an enum value
removed, a type changed) and a comment; its `fields.toml` by an id added, one removed and one
changed. No test opens a socket: `SCSDK_TEST` makes the real HTTPS opener and `git ls-remote`
refuse, and `socket.socket` is replaced by a guard. `SCSDK_TOOL` names another copy of the tool for
a mutation run: 20 mutants, 20 killed **[seen, T1003, Dec 18]**. No test needs the game, cargo or
the network, so the tests may run with the game closed or open, but the user's rule holds: no test
run while the game runs.

## Easy to break

- **Copy CIG's files as bytes** (`cp`, `shutil.copyfile`, `Path.write_bytes`), never through a text
  read and write, and keep `.gitattributes` before the first `git add`: with `core.autocrlf` a
  CRLF copy would fail `check` on every checkout.
- **The commit, not the tag:** the repo was created on Dec 17 and had four releases within 14
  hours **[seen, T1000]**; a tag can be moved. `bridge/Cargo.toml` names CIG's crates by `rev`.
- **No scans of the game's program file for the layout:** it comes from the pinned protos (plan T1000
  section 4, the ruling on licence §4).
