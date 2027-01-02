# `ffb/`: working notes

`scffb`, the force feedback service: a Python process of its own that reads the game's telemetry (CIG's bridge,
through the dashboard's reader) and the rig's buttons, and adds short-lived effects to the MOZA base through
MOZA's Flight SDK. **It moves a motor in the user's hand.** Entry: `python ffb/scffb.py <command>`; the logon
task `scffb` starts it at sign-in. A person's guide is [`README.md`](README.md); the bench's units, steps and
results are [`BENCH.md`](BENCH.md); the plan, with every requirement and its reason, is
`.claude/scbot/notes/T693/PLAN.md` (git-ignored).

## What holds today

- **The ceiling is 30 % of the base's torque and every effect 20 %** (`limits.HARD_CAP_PCT` 30.0 with
  `moza.RAW_CEILING` 9,830; `limits.SIZE_PCT` 20, raw 6,553). Settled by the user on 2026-12-19: "i think 30/ 20
  is good lets leave it at that". **Don't propose another change.**
- **The base's own Spring (75) and Adaptive Centering (40 / 20) are the user's settings in MOZA Cockpit: this
  service never writes them,** nor any other setting of the device. The Spring stays the centering, and a dead
  service leaves the stick as it is.
- Our own added spring follows the size: `SPRING_CAP_PCT` is five ninths of `SIZE_PCT` (11.11 %, raw 3,641),
  never over 25 %.
- **Confirmed:** 33 effects built and benched hands off on the real base; `scale` passed at 40 % (the record
  in `moza.UNITS_CONFIRMED`, which covers every lower ceiling); flown at 30 / 20 twice on 2026-12-19, 1,147
  plays, none missing. Effects play from a pilot or a crew seat. On the recordings only, not flown: the mining
  hum ending as the rock breaks.
- **A rig that is not the user's:** no MTQ is needed; the buttons come from the player's own saved profile; an
  AB9 starts at master 50 and works by two owners' word, its HID descriptor never seen here [verify].
- `tractor` is off by default; `enabled` defaults to true.

## Rules

- **Only the lead runs what touches the device, after asking the user at that moment:** `run` without `--dry`,
  `bench`, `probe`, and `install` / `uninstall` (a Windows setting). A crew member never does. Anyone may run
  `status`, `stop`, `set`, `replay`, `flight`, `centering`, `run --dry` and `sdk verify`.
- **The ceiling and the life (`MAX_LIFE_MS` 500) change on the user's word only,** and so do the sizes. A
  ceiling over 40 % closes the service until the lead's `bench --step scale` has passed at it.
- **No safety constant is read from a file, and a setting can only lower a strength.** The constants are in
  `scffb/limits.py`, the raw ceilings and gates in `scffb/moza.py`, literals on purpose, pinned by tests.
- **No rig mute, no rig switch, no hands-off guard, no heat or duty limit of ours:** the user's words. Do not
  add one unasked.
- **Every send passes `Governor.tick`:** no force without fresh data, a seated pilot or crew member in a
  spaceship, the game in front and the switch on. Nothing but `governor.py` and `bench.py` calls a `Base`.
- **Tests cannot move the stick:** importing `tests/scffb_testlib.py` sets `SCFFB_TEST=1`, under which the real
  SDK loader, the network and the machine's hold are refused. Every new test imports it.
- **One sender on the machine** (`hold.take` in `MozaBase.open()`); a reader opens `MozaBase(reader=True)`.
- **MOZA's SDK stays the way the base is driven** (the user); CIG's own force feedback data is empty.
  `sdk/MOZA_SDK.dll` is pinned by checksum, and only the pinned file is loaded.
- **The suite is heavy** (about 6 minutes), so never while the game runs:
  `python -m unittest discover -s ffb/tests -p "test_*.py"`.
- **An effect's shape or timing** changes in tuning, each change a row in BENCH.md's *Tuning*; a third change
  of one value goes back to an Architect. **A new effect** touches `effects.py`, `settings.NAMES`,
  `limits.SLOTS`, the bench's lists, `flight.py` and the README's table.
- Before `install` from anywhere but the main checkout, look where the task `scffb` points: it is replaced.

## Index

| Open | When |
| --- | --- |
| [notes/safety.md](notes/safety.md) | **Before you touch a limit, a gate, the governor, the SDK loader or the tests' fence.** Word for word: "The safety properties", "The constants, and who may change one", "Changing the two caps" (the routine the code's comments point at), "The tests and their fence", "Who runs what" |
| [notes/standing.md](notes/standing.md) | What is true now and how it came to be: "Where it stands" (the caps, the mining hum, the operator mode, `touchdown`) and "What is open" |
| [notes/service.md](notes/service.md) | Work on the code: "Module map", "The stream: CIG's bridge, its port, and why it is missing", "One sender at a time, and the logon task", "The files under `ffb/data/`", "Measuring the centering" |
| [notes/other-rigs.md](notes/other-rigs.md) | An AB9, a rig without an MTQ, another maker's stick: "Which button does what", "The other joysticks", "A button the player names", "How the press works", "An AB9 starts at 50" |
| [notes/bench-and-flights.md](notes/bench-and-flights.md) | The evidence, when a claim needs its proof: the earlier ceilings, what was benched and tuned, `grip` and `offset`, each flight read |
| [`BENCH.md`](BENCH.md) | Before a bench run; the units and every result |
| `../dashboard/AGENTS.md`, *Force feedback* | The dashboard's side: the band's `FFB` row, the settings, `POST /api/ffb` |
| `../reference/ISSUES.md`, item 37 | The trail of every change of the two caps |
