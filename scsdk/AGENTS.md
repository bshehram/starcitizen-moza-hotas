# `scsdk/`: working notes

Cloud Imperium Games' Star Citizen SDK (`cig-oss/starcitizen-sdk`), pinned: five files of CIG's, the pin, and
the bridge program built on CIG's Rust crates ([`bridge/AGENTS.md`](bridge/AGENTS.md)). The bridge is the only
way the dashboard and the force feedback service read the game's telemetry. The tool is
`python tools/scsdk.py check | status [--online] | update | build | clean`, its tests
`python tools/test_scsdk.py`. A person's page is [`README.md`](README.md); the plan is
`.claude/scbot/notes/T1000/PLAN.md` (git-ignored), sections 7.2, 7.6, 7.8 and 7.10.

## Rules

- **`bin/` is built, never committed.** With no `bin/scbridge.exe`, or one of another commit than the pin, both
  services say `no bridge` and there is no stream: run `build` on every fresh checkout and after every `update`.
- **Nothing else of CIG's enters the repo:** no other source file, no artwork, icon or logo, no part of the
  release ZIP's `THIRD_PARTY_*` files. The five files stay unchanged, with the licence and the notice beside
  them; `bridge/src/profile.rs` lists its changes. The README keeps the licence's required line, word for word.
- **Copy CIG's files as bytes** (`shutil.copyfile`, `Path.write_bytes`), never through a text read and write,
  and keep `.gitattributes`: a CRLF copy fails `check` on every checkout.
- **The commit, not the tag:** a tag can be moved. `bridge/Cargo.toml` names CIG's crates by `rev`, and
  `Cargo.lock` is committed (every build is `--locked`).
- **No scan of the game's program file for the layout:** it comes from the pinned protos (the ruling on the
  licence's §4).
- **`build` refuses while `StarCitizen.exe` runs** (exit 3). It builds and tests the bridge, cargo's folder
  outside the repo, and copies the programs into `bin/` only when both passed.
- **What comes from the network is untrusted:** a member name or a tag is printed only as a bounded `repr`, and
  `update` checks the sum and every member name before it reads a file.
- **A folder name with a letter outside ASCII** stops `protoc`, so `build` then works in a plain folder of its
  own and deletes it.

## Index

| Open | When |
| --- | --- |
| [notes/pin.md](notes/pin.md) | Whose file is what and how each is kept: "What is here, and whose", the pin's values, "The manifest". Before you add, copy or change a file here |
| [notes/tool.md](notes/tool.md) | Work on `tools/scsdk.py`, or a line of `check` you cannot read: "`check`: what each line means", "`update`: how it works, and its traps", "`status --online`, `build` and `clean`", "The plain folder", "Tests", "Easy to break" |
| [notes/bridge.md](notes/bridge.md) | The bridge's own notes: see [`bridge/AGENTS.md`](bridge/AGENTS.md) |
| `../dashboard/AGENTS.md`, *How the stream reaches the page* | How the stream goes on from the bridge; why there is no other reader: `../dashboard/DECISIONS.md` TM-30 |
