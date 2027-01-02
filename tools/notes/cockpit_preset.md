# `cockpit_preset.py`: the AB6's preset of MOZA Cockpit

`check`, `pull` and `install` of the tracked preset; what is compared with what.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

- **`cockpit_preset.py` keeps the AB6's "Star Citizen" preset of MOZA Cockpit in the repo** (T704,
  2026-12-13; the design is T702's, `.claude/scbot/notes/T702/RECOMMENDED.md` §7, requirements CP-R1
  to CP-R8 in its `briefs/preset.md`). The tracked file is `../cockpit/MOZA_AB6_Star_Citizen.preset`;
  what it is, the three places that must agree, the routines and the traps are in
  [`../cockpit/AGENTS.md`](../../cockpit/AGENTS.md). Standard library only.
  - **`check [--base]` writes nothing anywhere** (`--base` imports `ffb/scffb/moza.py` with
    `sys.dont_write_bytecode` and uses only `MozaBase.open`, `sdk.parameters`, `sdk.read` and
    `close`, on a `MozaBase(reader=True)` since HOLD-A (2026-12-13), which takes no hold, so it reads
    beside a running service and sends nothing; every value is collected before anything is printed, because MOZA's SDK session points
    standard output at the null device). Statuses and exit codes are in the script's docstring:
    `PRESET-DIFF`, `DEVICE-FILE-DIFF`, `BASE-DIFF`, `NO-REPO-FILE`, `NO-PRESET`, `NOT-LOADED`,
    `IDLE-AT-START` exit 1; `NOT-ON-BASE` is one counted line, and `NOTE` lines change nothing.
    Values compare as numbers (`[75]`, `75`, `75.0`; false and true as 0 and 1), lists element by
    element, `date` never. One exception, against the base only (the lead's ruling, T704): a
    `Main_VariablePointCurve_*` list is [N, x1, y1, ... xN, yN] and then padding **[inferred]**, so
    the same N and points with other padding is a `NOTE`, and a changed point or N a `BASE-DIFF`.
  - **No hardware id, account name or profile path in any output:** device files are "device file
    1", bases in `lastLoadPresets.json` "base 1", Cockpit's folder `Documents\MOZA Cockpit 2.0`,
    error texts lose any hex run of 12 or more characters (`masked`), and an `OSError` prints its
    text without its file name.
  - **`pull` and `install` go through one fence** (`fence`), because `pull` copies the raw bytes:
    strict JSON (`parse`: no NaN or Infinity, no key given twice in any object, nesting too deep a
    refusal and not a `RecursionError`), an object holding exactly the twelve keys of `TOP_KEYS`,
    each top-level text of the shape the 2026-12-13 preset has (`TOP_TEXT`: `date` digits,
    `vehicles` empty, `uuid` a braced uuid, ...), `devices` short device names with `AB6`, `games`
    empty names only, every setting name of `SETTING_KEY`'s pattern (`Main_...` in `device_params`,
    lower case in `telemetry_params`, `-` allowed as the real `..._y-2` keys have it) with no hex run
    of 12 or more, and only numbers, booleans and lists of them as values. A refusal never prints a
    refused value, nor a key that could be an id or a path (`safe_name`). The 343 real settings pass
    (a test). Both write through a temporary file in the target's folder and a rename, and read the
    file back. `library_entry` takes a preset by its uuid before its name, and refuses an index
    `file_path` that is not a plain `.preset` name (without that check `install` wrote over
    `lastLoadPresets.json`: review T705).
  - **`install` (run once on the real folder, 2026-12-13 3:33 PM, passed):** never run it against the real Cockpit folder without the
    user's OK at the time. It refuses without `--yes`, while `moza cockpit.exe` or
    `cockpit-native.exe` runs (`tasklist`; a list it cannot read refuses too), without an index
    entry for the repo file's uuid, and when the library's file is missing; it backs that file up
    under `%LOCALAPPDATA%\scbot-cockpit\backup\<yyyymmdd-hhmmss>\` first. The process list and the
    backup root are arguments of `cmd_install`, for the tests.
  - Tests: `python tools/test_cockpit_preset.py` (about a second), on the invented
    `cockpit_preset_fixture/` (its `.gitattributes` keeps the bytes as written); no real id in it,
    keep it that way. Two tests read the tracked files: the watched-settings table of
    `../cockpit/AGENTS.md` against the tracked preset (14 rows; skipped without the preset), and
    the preset's LF rule (skipped where git gives no answer, as in an export), and the tracked
    preset passes the fence. `COCKPIT_TOOL` names another copy of the script, for a mutation run: 51
    tests on 2026-12-13 after review T705's fix round, and 37 of 38 hand mutations of the rules
    caught (21 of 22 before the round, and one or more per fix); the one left (the curve
    rule not comparing N) is equivalent, since curves with another N have point lists of another
    length (the script is `.claude/scbot/notes/T704/mutate.py`, git-ignored).
