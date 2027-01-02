# The double-click installer: `Install.cmd`, `install.py`, `scinstall/`

The order of a run, the one door to the PC, whose files it may touch, the two bases, and the tests.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

- **The double-click installer: `Install.cmd` (root), `install.py`, `scinstall/`** (2026-12-28; plan `.claude/scbot/notes/T1194/PLAN.md`, the steps'
  contract beside it). For strangers: one ZIP, one double-click, the four parts to choose from, everything built on their PC, nothing of ours
  precompiled (the user's word). The order: `Install.cmd` starts Windows PowerShell 5.1 on `scinstall/bootstrap.ps1`, which finds a 64-bit Python 3.12+
  in the registry or has winget install the newest (`$PythonId`), then `install.py`: `checks.py` (one function a need, reading only), `flow.py` (the
  questions, the second run's *Check*, *Change*, *Repair*, *Remove*), `home.py` (the copy to `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`, `manifest.json`,
  the update, the removal), `prereqs.py` (Rust, Protobuf, Microsoft's build tools, the bridge), `parts.py` (each part's own commands, its check and undo),
  `state.py` (`state.json`, the log and its scrubber), `screens.py` (every sentence, by id).
  - **`world.py` is the one door to the PC:** each method is marked `@reads` or `@changes`; `DryWorld` prints a change and makes none; a command that only
    looks has to be named in `only_reads`. A program is started by its full path. Tests run on `FakeWorld` (`install_test_support.py`), a PC written as a dict.
  - **Nobody's file is replaced or deleted** unless its SHA-256 is one the manifest recorded, or it is damaged (empty or zeroed). A run that was cut off
    anywhere goes on at the next start (`pending` in the manifest and the record). Break a rule here only with the review's list beside you
    (`.claude/scbot/notes/T1206/`).
  - **Two bases, an AB6 or an AB9** (2026-12-29, plan `.claude/scbot/notes/T1220/PLAN.md`, 5.10). Force feedback needs one of them: the needs `ab6` and `ab9`
    (USB id `VID_346E&PID_1000`; like the others, "Windows has listed it at some time"). `checks.base_word(found)` says which one this PC has: `"AB6"` when it was seen,
    beside an AB9 too, as in the service; else `"AB9"`; else None. **`ab6` still means the AB6 itself:** the bindings, their notes and the dashboard's joystick
    check (step D1) go by it and the MTQ. Three texts show only with an AB9 and no AB6: `W2.moza.ab9` (the devices' line in the table), `Q1.ab9` (said
    when force feedback is chosen, in place of `Q1.anyway1`) and `W5.cockpit.ab9` (the step in MOZA Cockpit; `Flow.cockpit_step` looks for itself, because
    *Check*, an update and a run that goes on have no results of `look`). A PC with an AB6, or with no base, reads what it read before, so the set-up
    video stands. The installer writes no setting of the service: the "half strength" of `Q1.ab9` is the service's own start on an AB9 (stage S3).
    The transcript is `ab9-no-ab6.txt`.
  - **A changed question or sentence** moves three things: `screens.py`, `install_fixture/screens/` (the plan's texts, compared word for word) or `NOT_IN_PLAN`,
    and the transcripts (`python tools/test_install_flow.py --write`, then READ them: they are what a person sees); a changed question also goes into
    `install_fixture/sandbox/runs.json`.
  - **`bootstrap.ps1` and `Install.cmd`:** ASCII, CRLF (the root `.gitattributes`), PowerShell 5.1 syntax. A function that starts winget or Python must not have its
    output assigned or piped, or the program loses the window.
  - **A folder name with a letter outside ASCII** (a Windows user name such as Zoë): protoc cannot read it, so `scsdk.py build` then builds in a plain folder under
    `%ProgramData%` and deletes it.
  - **Tests:** `python tools/test_install_<bootstrap|checks|flow|home|parts|prereqs|screens|state>.py` (about 440, the slowest 37 s; they install and start nothing).
    `.github/workflows/installer.yml` runs them, a real install and the bridge's build on GitHub's clean Windows (it uploads nothing; the user's yes of
    2026-12-28), and the repo's suites on the newest Python. `install_fixture/sandbox/` runs the whole thing in Windows Sandbox, which stays turned on on the
    user's PC (`RUN.md` there; runs a to d, 6 to 9 minutes each, all held on 2026-12-28): run it again after a change to what a stranger meets.
