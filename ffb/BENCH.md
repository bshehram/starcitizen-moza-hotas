# The AB6 bench (stage M2)

What the hands-off bench measures on the AB6, and the units it sends in. Device readings only.

**State on 2026-12-13, 3:10 PM: built and tested on the stand-ins, never run on the base.**
`moza.UNITS_CONFIRMED` is `None`, so the service's `MozaBase` sends no effect (R42). It is set only
from a result file whose `scale` step passed on the real base, quoted under *Results* below.

## The units: a convention, with its sources

MOZA states no full scale for the force fields and no unit for `period`, in English or in Chinese
(plan §4.5). `ffb/scffb/moza.py` therefore sends in **a convention, `[ref]`, not MOZA's statement:
1 % of ours is 100 raw SDK units**, in a `magnitude`, a condition's coefficients and its
saturations, and a period is sent in milliseconds. It is the convention every number the plan
borrowed is in, and the smaller of the two candidates (the other is the field type's own limit,
32767 or 65535), so a wrong pick can only make a command weaker than its percent says. The projects
below were read for facts, no code taken (SC FFB is GPL-3.0, the other two MIT).

| Constant | The line | From |
| --- | --- | --- |
| `FULL_SCALE["magnitude"]` 10000 | "magnitude / coefficients: 0..10000 (10000 = full force)" | SC FFB (`Subs-Curated-Bindings/SC-FFB`), `moza.py` |
| `FULL_SCALE["magnitude"]` 10000 | "Magnitudes are MOZA SDK units; ±10000 is presumably full scale." | `pinadesignjp/starcitizen-moza-ffb`, `docs/TUNING.md` |
| `FULL_SCALE["coefficient"]` 10000 | "coeff scale: 0..10000 = 0..100% of the base's effect strength." | `torobucks/ACE8FFBMozaDirect`, `bridge/AceBridge/MozaSdk.cs` |
| `FULL_SCALE["saturation"]` 10000 | Sent as 10000 for both saturations of every condition effect. | the same file; SC FFB's `condition(... saturation=10000 ...)` |
| `PERIOD_RAW_PER_MS` 1 | "the sine period is in **milliseconds** (DirectInput's microsecond convention was wrong for this SDK and made rumble play a multi-second cycle)" | `torobucks/ACE8FFBMozaDirect`, `README.md` |
| MOZA itself | "\| `magnitude` \| `int16` \| Force magnitude \|", example `constant.magnitude = 600;`: no range, in the English or the Chinese guide | `FlightBase_Force_Feedback_Command_Guide.md` §5.1 |
| The torque reading | "Return X-axis motor output torque, scaled up by 10000 ... ∈[-16940,16940]" | MOZA's command repository inside `MOZA_SDK.dll`, `MainGet_Steer_TorqueOutX` |

Three things hold whatever the true scale is:

- **The raw ceiling** (`moza.RAW_CEILING` 2500, plan §4.5 U2, R2's raw half). `moza.raw()` refuses,
  before any DLL call, a `magnitude`, `positiveSaturation` or `negativeSaturation` whose raw integer
  is above 2,500 in size, and a coefficient above 10,000. It reads the integer that would be sent and
  does not use `FULL_SCALE`: with `FULL_SCALE["magnitude"]` set to 32767, 25 % converts to 8,192 and
  8 % to 2,621, both refused; 7 % converts to 2,294 and is sent. Raising it is a code change on the
  user's word.
- **The service's gate** (`moza.UNITS_CONFIRMED`, U3, R42): while `None`, `MozaBase.periodic` and
  `.spring` raise `moza.UnitsUnconfirmed` (a `Refused`) before any DLL call. `BenchBase` is not held
  by it. Until it is set, a live service counts each refused effect as a fault (`counts.refused`) and
  latches `fault` after ten, by its own rules (R12; read in `governor.py`, not run): the gate
  holding, not a defect.
- **The bench's gate** (U4, R43): no bench step but `scale` sends anything until `scale` has passed
  on the base as it is set (*Running it* below).

## The other fields, as sent

| Field | Sent | Source |
| --- | --- | --- |
| `duration` (604, 606, 607) | ms, 1 to 500 | Guide §5.1: "`duration` \| `uint16` \| Duration in ms" (stated for 604; the same field name in 606 and 607) |
| `enableAxis`, `directionX`, `directionY` (606, 607) | `enableAxis` 7 (X 1 + Y 2 + direction 4) with both directions 0 for "y" (pitch) and both 9000 for "x" (roll) | Plan §4.5 U7 `[ref: SC FFB, measured 2026-12-02: "every effect acts on ONE axis, picked by its direction"; pinadesignjp: "pitch force = magnitude x cos(directionY / 100 deg)", "roll force = magnitude x sin(directionX / 100 deg)"]`. The `scale` step checks it on this base (its axis and sign checks). |
| `enableAxis` and directions (604) | X, Y, DirectionEnable = 0, 1, 1 with 0 and 0 for "y"; 1, 1, 1 with 9000 and 9000 for "x" | The same; the guide's own example is the "y" form |
| `offset`, `phase`, `centerPointOffset`, `deadBand`, `parameterBlockOffset` | 0 | Zero-mean effects around the base's own center (plan A3) |
| A push's direction | the sign of `magnitude` (int16) | Which way a positive push moves each axis is recorded by `scale` (`push_positive_moves`), not assumed |
| Effect types (603) | 1 constant, 3 square, 4 sine, 8 spring, 9 damper | Guide §3 |
| Session | 610(2) then 610(1) at the first effect; 609(1) after every update; 610(3) for `stop_all` | Guide §4, §6; an update does not extend a running effect [ref: plan F8] |
| The torque (`BenchBase.torque()`) | reads SDK parameters 95 and 96 (`Main_Steer_TorqueOutX` / `Y`, by name) | A read, never a write (R1); full torque reads 1.694. That X is our "x" (roll) is `[verify]`: the axis check reads it. |

`BenchBase.info()` also reads the settings that change how far an effect moves a free stick
(`moza.BENCH_PARAMETERS`: 63 game force feedback, 79 max torque, 90 friction, 98 temperature
protection, 132 to 139 the breakout force ("adaptive centering") and its zones, 146 advanced
settings), so every result file records them and the bench's gate compares them.

## Running it (the lead, after the user's OK-2)

Before a run: the game is closed, MOZA Cockpit is open, nothing touches the stick, and
`python -m unittest discover -s ffb/tests -p "test_*.py"` passes. The base as the user set it at
about 2:40 PM on 2026-12-13 (SDK read at 2:43 PM `[seen, the lead's read]`): strength 100, Spring 75,
Damper 40, Inertia 10, Friction 10, adaptive centering 20 with a range of 10.

1. `python ffb/scffb.py bench --step scale`, about a minute (the SDK's open may wait up to 5 s).
   It prints one line per value and axis, y first, then x:
   `scale: y raw 100 (1 %): square pp 0.10 % mean +0.00 %, push +0.20 % of travel, torque 0.0169
   (1.0 % of full)`, and at the end `scale: passed, found 10000, E y 13300 x 13250` (found is
   `10000`, `32767` or `not known`) or `scale: FAILED <the rule, the axis, the value>`, then
   `bench: done` or `bench: stopped: ...` with the result file's name. Exit 0 passed, 1 failed.
2. `python ffb/scffb.py bench`, every step in order, `scale` again first, about 3 to 4 minutes. One
   line a step (`<step>: ok {...}` or `FAILED`), the scale lines as above, then `bench: done,
   results in bench-<stamp>.json` (in `ffb/data/bench/`). It ends at the first failed step.

A step asked for alone (`--step smoke`, ...) runs only when the newest result file with a `scale`
step, of the same kind (real or `--fake`), has it passed and its `info` equals the base's `info()`
now; otherwise it prints `bench: refused: ...` and exits 7, having sent nothing. A change of any
Cockpit slider means `--step scale` again.

**Force:** no command above 25 % (raw 2,500) or 500 ms, and the bench's live commands on one axis
never add up to more than 25, magnitudes and saturations together (plan §4.5 U6; a send that would
is a stop). In real terms, by the plan's table (§4.5): raw 2,500 is at most a quarter of one axis's
full force, about 1.05 N·m, 7 N (1.6 lbf) at the grip, at strength 100 if 100 % is 10000; about
0.32 N·m, 2 N (0.5 lbf) if it is 32767. `scale` says which, or "not known: between about 2 N and 7 N
at the grip".

**What the lead watches:** in `scale`, buzzes and pushes that start too small to see and grow in
steps of about one and a half. It stops itself if the stick moves more than a tenth of its travel
or the torque reads over 30 % of full, and before a value that would pass either by the last one's
reading. Then the rest: small taps and buzzes only. Anything more is a reason to switch force
feedback off in Cockpit or pull the USB cable. **The bench's own stop:** the stick more than 30 %
of travel from its rest, or no HID report for 200 ms: `stop_all`, close, exit 1.

## The steps

Every push starts with the stick still: within 1 % of travel of its rest and moved less than 0.2 %
in the last 100 ms, waited for up to 2 s (then the step fails).

| Step | Plays | Records | Fails when |
| --- | --- | --- | --- |
| scale | per axis (y, x) and value (1, 1.5, 2.25, 3.4, 5, 7.5, 11, 16.5, 25 %: raw 100 to 2,500, each at most 1.55 times the last): a square, 25 ms period, 400 ms; then a push, 300 ms | `info()` before and after the session start; the rest center and noise; 20 torque reads at rest; per value the square's peak to peak and mean (both axes), its torque (the median size of the reading less the rest mean, 50 to 350 ms), the push's end (the mean of its last 50 ms), peak and first torque; E, `found`, `strength_scales_sdk`, `push_positive_moves`, `period_ms`, `first_moving_pct` | a stop rule, the stick not back within 1 % after 500 ms, and the end checks: *axis* (at 25 the push moved its axis at least 3 times the other, or the square torque did; neither: "no response"), *sign* (one sign of push per axis), *mean* (every square within 0.5 % of rest), *period* (20 to 30 ms where measurable) |
| smoke | `info()`, rest, session start, `info()`; a push on y; a 5 % sine (25 ms, 200 ms); `stop_all`; the push; `close`, `open`; the push; `info()` | the three pushes, the return | `info()` changed, the first push under 0.2 %, the pushes apart by more than 10 % of the first, no return within 1 %. Its push is 10 %, unless `scale`'s 11 % push moved y less than 0.5 %: then `scale`'s smallest moving value; none: "the base holds the stick against the cap" |
| rest | nothing, 2 s | center, noise, sample rate | (at least 200 samples a second expected) |
| periodic | sine 5 to 25 %, period 15 to 100 ms, 400 ms, both axes | peak to peak and mean, % of travel | a mean above 0.5 % of travel |
| bursts | gear, vtol, touchdown, countermeasure at their maximum (plan §5.5) | peak to peak, mean | (recorded) |
| push | constant 10 and 25 %, 300 ms, each axis, each direction | peak and end, torque | (recorded) |
| spring | per axis, a push 100 ms after an added spring (500 ms): baselines 5, 10, 15 with no spring; the guard, 5 against coefficient 25, saturation 5; stiffness, 5 against 25, 50, 100 at saturation 20; the knee, coefficient 100: 10 against 5, 15 against 10, 20 against 5 | end and peak, torque; per spring run the baseline push that moves the stick as far (`equivalent_push`, a straight line between the baselines, 0 at 0), the push the spring took (`taken`) and `taken / saturation`; "not measurable" (null) when the baseline of 15 moved under 0.5 % | the guard moved the stick more than 1.1 times the baseline of 5 and 0.2 % of travel more (the spring pushes away from the center) |
| damper | a 15 % push on y, then 500 ms of settling, without and with a damper (coefficient 100, saturation 10, from 100 ms before the push through the settle) | settle ms, peak | (recorded) |
| life | one 500 ms sine, never refreshed | when the vibration ended | not 500 ms within 50 ms |
| kill | a child process refreshes a sine; the bench kills it after 1 s | the vibration's end after the kill | later than 600 ms |
| second | a second child opens while one holds the base | its answer | not `unavailable` |
| after | `info()` once more | | differs from smoke's first `info()` |

What the `scale` numbers mean (plan §4.5): E is the raw value that would read as the motor's full
torque (1.694), the least-squares slope through the origin of (square torque / 1.694) against the
raw value, over the values whose square torque is at least 5 times the rest noise; not usable with
fewer than 4 such values, one with fewer than 8 reads, torques that do not rise, or the two axes more
than 25 % apart. `found` is `10000` when E is 9,000 to 15,000 on both axes, `32767` when 29,000 to
48,000, else `not known`. A `32767` is never by itself a ground for more force (the base's own
Damper and Inertia answer the square too, so E errs high). With the strength under 90 %,
`strength_scales_sdk` says whether E is near the scale divided by the strength (true) or near the
scale (false). The torque reads run back to back with the HID samples in one loop, so in `scale`
the HID rate is the torque read's rate (both recorded).

## Results

Not measured yet: no number here until the lead's run. To be filled from the result file: the
`scale` table (one row per value and axis: raw, percent, the square's peak to peak, the push's
displacement, the square torque as a share of 1.694), E and what was found in the words of the
plan's outcome table (§4.5), the base's settings from `info()`, which way a positive push moves each
axis, the measured period, one sentence of what the 25 % cap is in real force on this base; then
every other step's table, the date and the firmware as the SDK reports them.

## For the user's Spring decision

Not measured yet: how far a 25 % push moves the stick at today's Spring (`push`), and the periodic
effects' peak to peak (`periodic`).

## Tests

`python -m unittest discover -s ffb/tests -p "test_moza_effects.py"` (the shipped units, the raw
ceiling with `FULL_SCALE` patched to 32767, the gate on `MozaBase` and not on `BenchBase`, the field
mapping with the axis fields of U7, the torque read, every refusal with no DLL call) and
`-p "test_bench.py"` (the bench on `FakeBenchBase` and a simulated stick: the staircase, the gate
of R43 for every step and for the force child, the scale step's three stop rules and its axis and
still checks, the per-axis sum on every command, the bench's own stop, smoke's failures and its push
size, `bench --fake` writing every step, the R4 fence). `python ffb/scffb.py bench --fake --out
<a scratch file>` runs every step on the stand-ins in about 5 s and exits 0.
