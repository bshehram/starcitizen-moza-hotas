# `ffb/`: the safety properties, the constants and who may change one

Word for word, in one file: the properties and where each is enforced and shown, every constant with who may change it, "Changing the two caps", the tests' fence, and who may run what on the device.

Moved word for word out of the always-loaded notes of `ffb/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `ffb/`; only the targets of relative links were rewritten for this folder.

Sections:
- The safety properties (plan §9, as they hold on `main`)
- The constants, and who may change one
- The tests and their fence
- Who runs what

## The safety properties (plan §9, as they hold on `main`)

| Property | Enforced in | Shown by |
| --- | --- | --- |
| No force above the ceiling, from any caller. | `base.check_command` (percent at most `limits.HARD_CAP_PCT`, duration 1 to `MAX_LIFE_MS`) in `FakeBase` and in `MozaBase` before any DLL call (R2); `moza.raw()` on the integer sent, per field (`RAW_CEILING` 9,830 and `SATURATION_CEILING` 3,641 since Dec 19, about 11:35 AM; `COEFFICIENT_CEILING` 10,000); the governor's per-axis sum (R5, §13.5). | `test_moza_effects.py` (`Shipped`: the shipped ceilings against the tests' pins; the raw ceiling with the cap), `test_governor_stack.py` (2,000 random sets), `test_fence.py` (the plan's constants). |
| A percent is never more force than it says. | `moza.FULL_SCALE["magnitude"]` 32767, measured on the base (plan §4.7); the gate `UNITS_CONFIRMED` (a record whose full scale is the present one and whose raw ceiling, an int, is at or above the present `RAW_CEILING`, else `UnitsUnconfirmed` before any DLL call, R42, R45, T1046). | The 6:32 PM `scale` record of Dec 14 (at 40 %); `test_moza_effects.py` (`test_P11_anything_but_a_record_at_this_ceiling_refuses`, `test_T1046_a_record_at_the_ceiling_or_above_it_sends`). |
| No force outlives the service by more than `MAX_LIFE_MS` (500 ms). | A duration on every command, refreshed every `REFRESH_S` while wanted; no "infinite" path (R3). | `life` and `kill` on the base (7:03 PM, and again in K3b). |
| No force without fresh data, a seated pilot or crew member in a spaceship, the game in front and the switch on. | `Governor.tick`, the one function every send passes (R6, R7, R8): its gate keys `fresh`, `seated`, `pilot`, `spaceship`, `front`; `pilot` opens for a `PILOT` or `CREW` seat (`limits.SEAT_ROLES`, since Dec 14: "i dont want it disabled via the rig even if its automatic to help with the tractor beam id ratgher keep it on", the user, about 4:30 PM `[told, through the lead]`); `enabled` in the settings. No rig mute (`limits.MUTED_DETENTS` is `()`, `SWITCH` `None`). | `test_governor*.py`; `test_fence.py` (no `Base` call outside `governor.py` and `bench.py`). |
| No net push. | The protocol has no offset; only `BenchBase` has a constant and a damper, and only `bench.py` names it (R4). | `test_fence.py`. |
| Nothing of the device's settings changes. | `moza.py`'s command table: effect commands and reads only (R1). | `test_moza_*.py`; `cockpit_preset.py check --base` before and after a bench. |
| The loaded file is the pinned file. | `sdkfile.held` (the hash read through the handle that stays open while the DLL loads, R14 to R16). | `test_sdkfile.py`. |
| A fault anywhere ends in silence. | The tick's top-level catch; `stop_all` on leaving `active`; `FAULT_LATCH` (10) base faults in a row latch `fault` (R12). | `test_governor*.py`, `test_service.py`. |
| One sender on the machine. | `hold.take` inside `MozaBase.open()` (R77 to R80); a reader's `Sdk` refuses `command()`. Reviewed (T748), passed. | `test_hold.py`; HOLD-B's `second` step, to come. |
| Tests cannot move the stick. | The fence (R19, below). | `test_fence.py`; any test run. |

## The constants, and who may change one

The safety constants are in `scffb/limits.py` and the raw ceilings and gates in `scffb/moza.py`;
nothing of them is read from a file, and settings can only lower a strength.

- **The ceiling** (`limits.HARD_CAP_PCT` 30.0 with `moza.RAW_CEILING` 9,830, which a test pins
  together) and **the life** (`MAX_LIFE_MS` 500): the user's word only. A ceiling raised above
  the record in `moza.UNITS_CONFIRMED` (40 %, raw 13,107) closes the service until the lead's `bench
  --step scale` has passed at it and its record is set (BENCH.md, "Running it"); a lowered one needs
  no run.
- **The sizes** (`limits.SIZE_PCT`, 20 % (raw 6,553), the user's "soft" cap, on every effect in
  `effects.py`): the user's word; the spring's `SPRING_CAP_PCT` follows it, five ninths.
- **Changing the two caps** (the user changes them by feel; ten minutes):
  1. The new numbers: `HARD_CAP_PCT` and `SIZE_PCT` in `scffb/limits.py`, each with the user's words and the
     time; `CAP, SIZE` in `tests/scffb_testlib.py`, the tests' one line of pins.
  2. `RAW_CEILING` and `SATURATION_CEILING` in `scffb/moza.py`, literals on purpose (R2's second key).
     `python -m unittest discover -s ffb/tests -p "test_moza_effects.py"` fails with both right numbers.
  3. Everything else follows. Run the whole ffb suite (about 6 minutes; not while the game runs), then
     the trail here, in BENCH.md's top note, the README, root `AGENTS.md` and `reference/ISSUES.md` item 37.
  4. A ceiling over 40 % waits for the bench (`UNITS_CONFIRMED`, above).
  5. Restart the service: `python ffb/scffb.py stop`, then the logon task `scffb`.
- **An effect's shape and timing** (period, length, gap, threshold): changed in tuning, each change
  a row in BENCH.md's "Tuning" with its evidence and the user's words (plan §13.9); a third change
  of the same value on the same effect goes back to an Architect.
- **The spring's scale, ceiling and gate** (`moza.FULL_SCALE["saturation"]` 32767,
  `SATURATION_CEILING` 3,641 (the size's, above), the raw of `SPRING_CAP_PCT`, `SPRING_CONFIRMED` with `stamp`, `unit` and `ceiling`): set only from
  a passed real `grip` record (stage G-B, plan §13.22 R122); the gate refuses unless the record's
  unit is the present scale and its `ceiling` at least the present `SATURATION_CEILING` (plan
  §13.22.4 G8), so either one changed alone closes the service's spring until the bench has run at
  it. The coefficient's scale (10000, the convention) moves only in stage G-C, on an Architect's word.
- **The bench's raw ceilings** (`moza.BENCH_COEFFICIENT_CEILING` 32,767 and
  `moza.BENCH_SATURATION_CEILING` 8,192, which hold only `BenchBase.spring_raw` and `damper_raw`):
  move only on an Architect's or the lead's word, with a reason, and the saturation's never above the
  hard ceiling's share: under a ceiling of less than 25 % it is `RAW_CEILING`, and `grip`'s
  `GRIP_CAP_PCT` (25, what the passed run sent) that ceiling (T1046). A test pins it to both.
- **No rig mute, no rig switch, no hands-off guard, no heat or duty limit of ours:** the user's
  words of Dec 13 (about 6:26 PM, 12:50 PM, 6:36 PM and 6:25 PM) `[told]`. Do not add one unasked.
- **Off by default:** `tractor` (`settings.DEFAULT_OFF`), until the throw on js1 2 is reported
  working in the Golem OX. `enabled` defaults to true (the user, about 2:08 PM) `[told]`.
- **A new effect** touches `effects.py`, `settings.NAMES`, `limits.SLOTS` if it needs a slot, the
  bench's lists and `flight.py`, and the table in [`README.md`](../README.md). The dashboard holds no
  list of effects (its rows come from the status); `dashboard/scdash/ffb.py`'s `EFFECT_WORDS` only
  gives words for seven.

## The tests and their fence

- The whole suite: `python -m unittest discover -s ffb/tests -p "test_*.py"`; the bench's alone:
  `-p "test_bench*.py"`. The dashboard's half: `python -m unittest test_ffb test_ffb_service` from
  `dashboard/tests`. No test needs the device, the game or the network.
- **The fence (R19):** importing `tests/scffb_testlib.py` sets `SCFFB_TEST=1`, under which the real
  SDK loader raises `sdkfile.Fenced`, the network fetch is refused, and the hold refuses the
  machine's file (`SCFFB_HOLD` names one in a temporary folder of the test's own process);
  `SCFFB_SCHTASKS` stands in for `schtasks`. `test_fence.py` also checks that the pure modules use
  no clock, thread, file or `ctypes`, and that nothing but `governor.py` (and `bench.py`) calls a
  `Base`.
- Like every test here: break the code on purpose and see the test catch it before counting it.

## Who runs what

- **Touches the device** (loads the SDK, opens the base): `run` without `--dry`, `bench`, `probe`.
  Also `install` and `uninstall` (a Windows setting). **Only the lead runs these, after asking the
  user at that moment** (plan §1, decision 3); a crew member never does. A bench needs the game
  closed, MOZA Cockpit open with the base as BENCH.md's "Running it" sets it, nothing touching the
  stick, and `python tools/cockpit_preset.py check --base` with no difference; `probe` refuses while
  the game runs.
- **No device, anyone:** `status`, `stop`, `set`, `replay`, `flight`, `centering`, `run --dry`, `sdk verify`;
  `sdk fetch` downloads MOZA's zip (about 100 MB) and touches no device. Heavy runs (the suite) wait
  while the game runs, as everywhere in this repo.
- A service from another checkout or worktree: `install` uses `schtasks /F`, so it replaces a task
  named `scffb` wherever it points; check the action's folder (`schtasks /query /tn scffb /v`)
  before installing from anywhere but the main checkout.
