# The AB6 bench (stage M2)

What the hands-off bench measures on the AB6, and the units it sends in. Device readings only.

**State on 2026-12-19, about 11:35 AM (task T1063): the ceiling is 30 % of the base's full torque (raw
9,830) and every effect 20 % (`limits.SIZE_PCT`, raw 6,553), the user's word ("lets adjust the force feel
to 30 / 20 instead of 40 / 30 percents"); our spring's cap is five ninths of the size, 11.11 % (raw 3,641).
Live on the service, not flown; nothing of the bench has run on the base at these figures.** That morning
20 / 10 was flown from 10:32 to 10:36 AM ("too weak") and 40 / 30 from 10:36 to 11:28 AM. The base's own
settings did not change. What a change of the two caps does here:

- **The service needs no new `scale` run** up to 40 %: its gate takes a record whose raw ceiling is at or
  above the present one, and `moza.UNITS_CONFIRMED` (Dec 14, 6:32 PM) sent 1.6 to 40 %. **The bench's other
  steps do need one:** their gate after `scale` wants a record at exactly the present ceiling.
- **`scale`'s ladder** is shares of the cap: 1.2 to 30 % now (raw 393 to 9,830), a push up to 13.2 %, and one
  value for `top` to judge (over 25 %).
- **The other steps' sizes are worked out from the caps and did not change** from those of Dec 14:
  `effects` sends sizes of 4.5 and the spring at 2.5, its coefficient at most 15 (its master is 4.5 over
  the size, 22.5 now; the spring's scenes play at the G that asks for that coefficient, 6.75 now, the
  spring alone for 2.0 s); `grip`'s cap is 25 % and the bench's raw ceiling 8,192; `damper` pushes 11 %;
  `offset` has its top level, raw 7,209.
- **Under a ceiling of less than 25 %** `grip`'s cap and the bench's raw ceiling are the hard ceiling (at 20
  %: 6,553, its largest level raw 6,144) and `offset` drops the levels over it; under one of less than 21 %
  `damper` pushes the ceiling less 10 (task T1046). `ffb/tests/test_bench_caps.py` runs the steps on the
  fakes at the shipped cap, at 40 and at 20.

The 40 % state below is history.

**State on 2026-12-14, about 5:45 PM (task T828): the ceiling is 40 % of the base's full torque
(raw 13,107), the user's "hard" ceiling, and every effect 30 % (`effects.SIZE_PCT`, raw 9,830), their
"soft" ceiling ("lets change "hard" ceiling percent to be 40% and the "soft" ceiling percent to be 30%
across the board"). The spring's cap stays 16.67 % (raw 5,461), on their word that the spring should
stay constant (the base's own Spring is MOZA Cockpit's, never written; `limits.py` has their words).
`moza.UNITS_CONFIRMED` is the record of the `scale` run at 40 %, Dec 14, 6:32 PM
(`bench-20261214-183200.json`: passed, found 32767, E y 33,071 x 28,299, periods 101.5 / 100.7 ms) [seen].
**`scale` at Adaptive Centering 60 / 30 (Dec 15, 7:26 AM, the lead, on the user's OK) passed under
ruling T836 as built (41ab4fe):** `bench-20261215-072655.json`, found 32767, `E_fast` y 27,999 x
27,552, 40 Hz `E` y 35,591 x 21,455 (x noted), periods 100.5 / 101.0 ms, the base equal to the tracked
preset before the run (`cockpit_preset.py check --base`, 0 differences) [seen]. The fast line falls
with each centering step (about 31,000 at 20 / 10, 29,500 at 40 / 20, 27,800 at 60 / 30), most at the
top on x: x's cap square read torque 0.4209, about 1.19 times its 20 / 10 reading [seen]. Review T844
of T839 found two holes in R44 as ruled (a base too strong under the cap whose cap reads right; an
unreadable `E_fast` passing as "not known"); ruling T846 (Dec 15) closed them by judging R44 in four
parts (*What the `scale` numbers mean*). **The pass stands:** judged again by the four parts as
built (task T847, `_scale_checks` on the stored record), it gives no R44 failure, `found` 32767,
`E_unit` y 32,106 x 33,020, `E_fast` y 27,999 x 27,552, the largest reading ratio y 1.266 at 12 % and
x 1.285 at 40 % (under 1.4) [seen, T847's local check]; the 6:32 PM and 7:13 PM ladders pass the same
way (`E_unit` 32,008 / 29,672 and 32,768 / 32,936). `UNITS_CONFIRMED` stays the 6:32 PM record and the
service is not held (its gate reads only full scale and raw ceiling; ruling T846 section 4) [seen].
**60 / 30 is about the top of what `scale` passes** (ruling T846 section 5, [inferred: three settings,
one run at two of them]): one more centering step of the size of the last two puts the line at about
26,600 (y) and 25,600 (x), x's cap value at about 1.44 times and x's `g` near 0.5, so the next raise
most likely fails the step on T, V or `g`, with U still passing; then the centering goes back to the
last setting that passed, unless the user says a released stick may get more.

| Rule | 20 / 10 | 40 / 20 | 60 / 30 | Fails at |
| --- | --- | --- | --- | --- |
| T, the line, y / x | 31,708 / 30,832 (three runs' mean) | 29,461 / 29,617 | 27,999 / 27,552 | under 26,000 |
| V, the largest value, y / x | 1.10 / 1.12 | 1.18 / 1.12 | 1.27 / 1.28 | over 1.4 |
| R72's `g` on x | 0.88 to 1.06 | 0.814 | 0.652 | under 0.5 |
| U, E_unit, y / x | 32,008 / 29,672 | 32,768 / 32,936 | 32,106 / 33,020 | under 26,000 |

**From 7:14 PM on Dec 14 the bench was closed:** after the user raised Adaptive Centering to 40 / 20
(Cockpit, about 7:12 PM; `cockpit/CLAUDE.md`), `scale` failed hands off at 7:13 PM
(`bench-20261214-191335.json`: "E 25226 on x, under 26000"; E y 30,899 x 25,226, share at the cap
0.440 / 0.449, the stick first moving at 8.0 / 12.0 % against 5.44 / 8.0 % at 20 / 10, returns ~20 ms
quicker with less overshoot) [seen]. That the base's stronger breakout force enters the torque
read is the likely reason [inferred]; Architect T836 rules on it. The service is not held: its gate
reads only `UNITS_CONFIRMED` [seen, `moza._units_gate`]. The bench's hands-off sizes stay (the lead's rulings A and
A2, about 5:50 PM): the 7.5 % cap, `scale`'s absolute limits, the raws, `grip`'s 25 %; the `effects`
step keeps master 15, so it sends every size at 4.5 (7.0 before), and its own governor cap goes to
5.0 (the K5 row of "The steps"). The 50 % state below is history.**

**State on 2026-12-14, about 4:45 PM (task T823): the ceiling is 50 % of the base's full torque
(raw 16,384), the user's word at about 4:25 PM after their first flight with every effect ("the
absolute top highest now is 50% instead ... it was making my desk shake too much"), with everything
scaled by 2/3, their pick: every effect at 46.67 % (`effects.SIZE_PCT`, raw 15,291), the spring's cap
`limits.SPRING_CAP_PCT` 16.67 % (raw 5,461, `moza.SATURATION_CEILING`). `moza.UNITS_CONFIRMED` is the
record of the `scale` run at the 50 % ceiling, Dec 14, 5:17 PM (`bench-20261214-171719.json`: passed,
found 32767, E y 30,576 x 30,762, periods 101.6 / 101.9 ms) [seen]. The 75 % state below is history.**

**State on 2026-12-13, 7:01 PM: the ceiling is 75 % of the base's full torque (raw 24,576, the
user's word at about 6:28 PM; 25 % before, then briefly 80 %), and every effect plays at 70 % (raw
22,937). At 7:00 PM `scale` passed on the base at the 75 % ceiling (plan 4.11's fast square climbing
alone above 25 %, under *Results*): the scale and the period unit are confirmed there, and
`moza.UNITS_CONFIRMED` is that run's record (`{"stamp": "20261213-190022", "full_scale": 32767,
"raw_ceiling": 24576}`), so the service's `MozaBase` may send effects up to the ceiling (R42, R45). A
change of the ceiling sets it back to `None` until the bench has run at the new one. The steps after
`scale` (plan 4.10, sized in percent of torque) have not run on the base yet.**

## The units: one measured, the rest a convention

MOZA states no full scale for the force fields and no unit for `period`, in English or in Chinese
(plan §4.5). **A `magnitude`'s full scale is measured on this base: raw 32767 is 100 % of its full
torque** (plan §4.7, *Results* below), so a percent of a magnitude is a true percent of full torque.
**A saturation's full scale is measured too, since stage G-B (Dec 14): raw 32767 is 100 % of full
torque**, found by the hands-on `grip` step (K7, row K7 below; plan §13.22, R122). A coefficient's
is still **a convention, `[ref]`, not MOZA's statement: 1 % is 100 raw SDK units** (`coef` read raw
10,000 to 32,767 "linear", row K-coef; moving it is stage G-C's). A period is sent in milliseconds (the re-cut `scale`
measures it). The projects below were read for facts, no code taken (SC FFB is GPL-3.0, the other two
MIT).

| Constant | The line | From |
| --- | --- | --- |
| `FULL_SCALE["magnitude"]` 32767 | Measured: the base's own limiter at Max torque 2 cuts the torque reading at 164 counts (2 % of 8192), which the reading's slope at Max torque 100 reaches at raw 646 to 651 | `bench-20261213-151539.json`, `-151626.json`, `-153703.json`; plan §4.7 |
| (was) `FULL_SCALE["magnitude"]` 10000 | "magnitude / coefficients: 0..10000 (10000 = full force)" | SC FFB (`Subs-Curated-Bindings/SC-FFB`), `moza.py` |
| (was) `FULL_SCALE["magnitude"]` 10000 | "Magnitudes are MOZA SDK units; ±10000 is presumably full scale." | `pinadesignjp/starcitizen-moza-ffb`, `docs/TUNING.md` |
| `FULL_SCALE["coefficient"]` 10000 | "coeff scale: 0..10000 = 0..100% of the base's effect strength." | `torobucks/ACE8FFBMozaDirect`, `bridge/AceBridge/MozaSdk.cs` |
| `FULL_SCALE["saturation"]` 32767 | Measured (stage G-B): `grip` on the base with the user's hand, `found` 32767, both axes on the line (y units 28,100 to 32,900, x 32,200 to 32,700, 8 levels each), the spring's full pull 24.7 % (y) and 24.9 % (x) of torque at raw 8,192 | `bench-20261214-141337.json`; plan §13.22 R122 |
| (was) `FULL_SCALE["saturation"]` 10000 | Sent as 10000 for both saturations of every condition effect. | the same file; SC FFB's `condition(... saturation=10000 ...)` |
| `PERIOD_RAW_PER_MS` 1 | "the sine period is in **milliseconds** (DirectInput's microsecond convention was wrong for this SDK and made rumble play a multi-second cycle)" | `torobucks/ACE8FFBMozaDirect`, `README.md` |
| MOZA itself | "\| `magnitude` \| `int16` \| Force magnitude \|", example `constant.magnitude = 600;`: no range, in the English or the Chinese guide | `FlightBase_Force_Feedback_Command_Guide.md` §5.1 |
| The torque reading | "Return X-axis motor output torque, scaled up by 10000 ... ∈[-16940,16940]" (the range, `moza.TORQUE_RANGE` 1.694, is about 2.07 times the reading at full torque, `moza.FULL_TORQUE` 0.8192) | MOZA's command repository inside `MOZA_SDK.dll`, `MainGet_Steer_TorqueOutX` |

The effects kept their raw values when the unit changed (plan §4.7 W2): boost 3.7 % (raw 1,212),
gear and VTOL 4.6 (1,507), countermeasure 5.5 (1,802), touchdown 2.4 to 6.1 (786 to 1,999), buffet
at most 3.7 (1,212), the springs' saturation `limits.SPRING_CAP_PCT` (10.0 at the cap 25, raw 1,000).

Three things hold whatever the true scales are:

- **The raw ceilings** (plan §4.5 U2, §4.7 W3, R2's raw half), one per field. `moza.raw()` refuses,
  before any DLL call, a `magnitude` whose raw integer is above `moza.RAW_CEILING` (9,830, 30 % of
  full torque, since Dec 19, about 11:35 AM) in size, a saturation above `moza.SATURATION_CEILING` (3,641,
  since then too) and a coefficient above 10,000. It reads
  the integer that would be sent and does not use `FULL_SCALE`. `RAW_CEILING` is the raw value of
  `limits.HARD_CAP_PCT` and moves only with it, on the user's word; `limits.SPRING_CAP_PCT` (11.11) is
  the most `SATURATION_CEILING` lets through: tests pin both pairs, so either one raised alone raises
  nothing.
- **The spring's gate** (`moza.SPRING_CONFIRMED`, plan §13.7 R61, §13.22.4 G8, R122): `{"stamp":
  "20261214-141337", "unit": 32767, "ceiling": 8192}`, the passed `grip` record. `MozaBase.spring`
  raises `moza.SpringUnconfirmed` (not a fault: `stiffness` is skipped) before any DLL call unless the
  record's unit is the present `FULL_SCALE["saturation"]` and its `ceiling`, an int, is at least the
  present `SATURATION_CEILING`. `BenchBase` is not held by it. The hands-off `spring` step sends
  fixed raws (250, 500, 1,000, 2,500, `SPRING_SATURATION_RAWS`) whatever the scale (the lead's
  ruling on G-B, R52, R62).
- **The service's gate** (`moza.UNITS_CONFIRMED`, U3, R42, R45): unless it is a record
  `{"stamp": ..., "full_scale": 32767, "raw_ceiling": N}` whose full scale is the present one and whose
  raw ceiling, a whole number, is at or above the present `RAW_CEILING` (equal to it until T1046),
  `MozaBase.periodic` and `.spring` raise `moza.UnitsUnconfirmed` (a `Refused`) before any
  DLL call; a raised ceiling closes the service until the bench has run at it, a lowered one does not.
  `BenchBase` is not held by it. Until it is set, a live service counts each refused effect as a fault
  (`counts.refused`) and latches `fault` after ten, by its own rules (R12; read in `governor.py`, not
  run): the gate holding, not a defect.
- **The bench's gate** (U4, R43, R46): no bench step but `scale` sends anything until `scale` has
  passed on the base as it is set and at the present full scale and raw ceiling (*Running it*).

## The other fields, as sent

| Field | Sent | Source |
| --- | --- | --- |
| `duration` (604, 606, 607) | ms, 1 to 500 | Guide §5.1: "`duration` \| `uint16` \| Duration in ms" (stated for 604; the same field name in 606 and 607) |
| `enableAxis`, `directionX`, `directionY` (606, 607) | `enableAxis` 7 (X 1 + Y 2 + direction 4) with both directions 0 for "y" (pitch) and both 9000 for "x" (roll) | Plan §4.5 U7 `[ref: SC FFB, measured 2026-12-02: "every effect acts on ONE axis, picked by its direction"; pinadesignjp: "pitch force = magnitude x cos(directionY / 100 deg)", "roll force = magnitude x sin(directionX / 100 deg)"]`. Seen to hold on this base (§4.6: the torque follows the asked axis only). |
| `enableAxis` and directions (604) | X, Y, DirectionEnable = 0, 1, 1 with 0 and 0 for "y"; 1, 1, 1 with 9000 and 9000 for "x" | The same; the guide's own example is the "y" form |
| `offset`, `phase`, `deadBand`, `parameterBlockOffset` | 0 | Zero-mean effects around the base's own center (plan A3) |
| `centerPointOffset` | 0, except in the bench's `offset` step: +-32,767 raw there (`BenchBase.spring_raw`'s `center`, refused past `moza.BENCH_CENTER_MAX`; the service's `_condition` sends 0) | Plan A3; the `offset` step, plan §13.23 (R131) |
| A push's direction | the sign of `magnitude` (int16) | A positive push moved the HID value down on both axes `[seen, §4.6]`; `scale` records it (`push_positive_moves`) |
| Effect types (603) | 1 constant, 3 square, 4 sine, 8 spring, 9 damper | Guide §3 |
| Session | 610(2) then 610(1) at the first effect; 609(1) after every update; 610(3) for `stop_all` | Guide §4, §6; an update does not extend a running effect [ref: plan F8] |
| The torque (`MozaBase.torque()`) | reads SDK parameters 95 and 96 (`Main_Steer_TorqueOutX` / `Y`, ids looked up by name at the first read) | A read, never a write (R1); the service never calls it (B2b's `--effects` does). Full torque reads 0.8192. |

`BenchBase.info()` also reads the settings that change how far an effect moves a free stick
(`moza.BENCH_PARAMETERS`: 63 game force feedback, 79 max torque, 90 friction, 98 temperature
protection, 132 to 139 the breakout force ("adaptive centering") and its zones, 146 advanced
settings), so every result file records them and the bench's gate compares them.

## Running it (the lead, after the user's OK for a bench session)

Before a run: the game is closed, MOZA Cockpit is open with the base as set A (strength 100, **Max
torque 100**, game force feedback 100, Spring 75, Damper 40, Inertia 10, Friction 10, adaptive
centering on at 40 with a zone of 20 since about 10:35 AM on Dec 15, the user's choice (60 / 30 from about 8:13 PM
on Dec 14, the 7:26 AM `scale` of Dec 15 made at it; 40 / 20 from 7:12 PM on Dec 14; every record up to the 6:32 PM `scale` that day was made at 20 / 10), mode 2 integrated), nothing touches the stick, and
`python -m unittest discover -s ffb/tests -p "test_*.py"` passes.

**The `scale` step has to pass again after a raised ceiling, or before any other step at a changed
one.** The service plays at 30 % on the 40 % record (the top note). A ceiling raised over that record
closes it: a running service counts each refused effect and latches `fault` after ten (the service's
gate, above) until step 1 below has passed and the lead has set its record (`{"stamp": <its stamp>,
"full_scale": 32767, "raw_ceiling": <the raw ceiling>}`).

1. `python ffb/scffb.py bench --step scale`, about two minutes (on each axis nine values, 1.2 to 30 % of torque at the 30 % ceiling, each a 100 Hz buzz of 0.4 s, up to 19.8 % also the 40 Hz buzz and up to 13.2 % a push; at 40 % they were 1.6 to 40 %, the 40 Hz buzz up to 17.6 % and a push up to 12 %; plan 4.11 "The run") (the SDK's open may wait up to 5 s;
   each return takes as long as the stick needs, up to 3 s). One line per value and axis, y first,
   then x: `scale: y raw 328 (1.0 %): square pp 0.00 % mean +0.00 %, push +0.00 % of travel, torque
   0.0082 (1.0 % of full), back in 120 ms` (`no push` and no return for a value whose push is not
   sent, `not back` when the stick did not come back); after each axis's ladder `scale: y period
   squares at 0.09 of the cap: 99.8 ms (100 asked), 139.3 ms (140 asked)` (`none` for a square with
   no period, each period read by the fit since ruling T836); a line `scale: x 40 Hz line E 25226
   is under 26000: noted, not judged (the fast squares' line is 29617)` for an axis whose 40 Hz line
   is under the band (it fails nothing); at the end `scale: passed, found 32767, E fast y 27999 x
   27552, unit y 32106 x 33020 (40 Hz y 35591 x 21455), period y 100.5 x 101.0 ms` (since ruling
   T846, Dec 15: the unit values' E beside the line; `-` for a number a record made before ruling
   T836 or T846 lacks, `not read` for a 40 Hz line that could not be read; never `None`; until
   T836 the line was `E y ... x ...`, the 40 Hz line) (a passed step's found is `32767` or
   `weaker`, ruling T846) or `scale: FAILED <the rule>`, then `bench: done` or
   `bench: stopped: ...` with the result file's name. Exit 0 passed, 1 failed. After a passed
   `scale` at the 25 % cap no other step runs until an Architect has read its `return` records
   (plan §4.8 X8, §4.9 Y5): the later steps' waits were cut before the returns were seen.
   R44's endings and what follows each (ruling T846, section 7):

   | The run ends | It means | Then |
   | --- | --- | --- |
   | `scale: unit: E ...` | A real finding about the unit. | Stop the service (`python ffb/scffb.py stop`), tell the user, an Architect reads the record. Nothing is flown until then. |
   | `scale: the fast squares' E ... with the unit values at E ...`, or `scale: at N % on ... reads ... times its value` | The unit holds; a released stick gets more than the rule allows. After a centering raise: the centering (see *What the `scale` numbers mean*). At unchanged settings: not expected. | After a raise: tell the user, the centering back to the last setting that passed, run again. At unchanged settings: stop the service, an Architect. |
   | `scale: not read on ...` | A part could not be read; nothing is known. | First read the record's `row_max`: a ratio over 1.4 is V's case (a value too strong, the top's torques no longer rising), so treat it as a V failure (review T848). Otherwise run once more. A second time: an Architect, with both records. |

   **`python ffb/scffb.py bench --step period`** (plan §4.9 Y3, R50) runs the period proof alone,
   about ten seconds: four half-second buzzes, two on each axis, at the period share of the newest
   `scale` record (0.09 of the cap at 5:07 PM: 2.25 % of torque, raw 737), which should not move the
   stick. It carries that record's ladder forward: it refuses (exit 7, `bench: refused: ...`, having
   sent nothing and not started the FFB session) unless the newest result with a `scale` step, of
   the same kind, passed or failed on a `period:` rule alone, was made at the present full scale,
   raw ceiling and cap, has every push back, and its ladder checks hold when worked out again from
   the file with `found` "32767" (`ladder_word`), and its `info` equals the base's `info()` now.
   Then it writes a new `scale` record: the old one as it was (its `values`, `E`, `found`, `rest`,
   `info` unchanged; no `slow`), the new `period`, `ladder_from` (the old file's name) and
   `period_rest` (this run's rest). Its lines: `period: the ladder of <file>, made at 25.0 % of torque,
   is carried`, the two `scale: <axis> period squares ...`, then `scale: passed, ..., the ladder from
   <file>` or `scale: FAILED <the rule>`. Exit 0 passed, 1 failed, 7 refused. It is not part of a
   `bench` with no `--step`; a passed one is the newest passed `scale` record, so the other steps'
   gate reads it.
2. **`python ffb/scffb.py bench --from smoke`** (plan §4.10 Z12, R54), after a passed `period` run:
   the eleven later steps (smoke, rest, periodic, bursts, push, spring, damper, life, kill, second,
   after), about two minutes, under the gate and without `scale` (`--from X` runs X and every later
   step; with `--step` as well it prints `bench: --step and --from do not go together` and exits 2).
   One line a step (`<step>: ok {...}` or `FAILED`, a return record shown as its `back` and `ms`),
   then `bench: done, results in bench-<stamp>.json` (in `ffb/data/bench/`). It ends at the first
   failed step; refused, it exits 7 having sent nothing. `kill` and `second` run in fresh processes,
   each gated on the same newest `scale` record. While another scffb program (the service, another
   bench) holds the machine's hold, any real bench prints `bench: refused, another scffb program
   holds the base (<what>, pid <pid>)` and exits 3 before anything is loaded (plan §13.18 L6,
   R81); stop that program first. `python ffb/scffb.py bench` with no option is the
   whole run, `scale` again first and then every step, about 4 minutes: for a new cap or a changed
   base.

A step asked for alone (`--step smoke`, ...) runs only when the newest result file with a `scale`
step, of the same kind (real or `--fake`), has it passed at the present full scale and raw ceiling
(`full_scale`, `raw_ceiling` in the step) and its `info` equals the base's `info()` now; otherwise
it prints `bench: refused: ...` and exits 7, having sent nothing. A change of any Cockpit slider, or
of the ceiling, means `--step scale` again.

**Force:** `scale`'s ladder is in shares of the cap, `limits.HARD_CAP_PCT` (30 % of full torque since
Dec 19, about 11:35 AM); every later step's sizes are percents of full torque that do not move with the
cap (plan 4.11 C8); no command above the cap (raw 9,830) or 500 ms, and the
bench's live commands on one axis never add up to more than the cap, magnitudes and saturations
together (a spring or damper sent in percents counts its saturation's percent, a true share of torque
since stage G-B's measured unit of 32767, raw / 327.67; a raw damper counts its raw saturation / 100,
its percent in the counted unit of 10000; a raw spring counts its saturation's true share of torque,
raw / 327.67 at the measured unit, `raw x 100 / moza.FULL_SCALE["saturation"]`, and is not sent when
that unit is not a positive number (ruling T831 BL3, task T833; until T833 it counted
`limits.SPRING_CAP_PCT` whatever its raws, R123). In real terms (plan §4.7, with one axis's full
torque taken as 4.2 N·m and the hand 0.15 m above the pivot, both `[verify]`): raw 8,192 is about
1.05 N·m, 7 N (1.6 lbf) at the grip on y; x may be up to 13 % stronger per raw unit.

**What the lead watches:** in `scale`, buzzes that start small (raw 393 at the 30 % cap) and grow in steps of about
one and a half to raw 9,830, each followed by a push of the same size while the pushes are predicted
to stay inside a tenth of the stick's travel (at the 25 % cap by the 4:29 PM run: pushes up to raw
5,407, which moved the stick 5.1 % of travel at its peak, and none at raw 8,192); after each push a
wait of up to 3 s for the stick to come home; then, per axis, two half-second buzzes (100 and 140 ms)
at the largest push that did not move the stick (raw 737 by the 5:07 PM run), timed by the torque
reading, which should not move it either. It stops itself
if the stick moves more than a tenth of its travel or the torque reads over 0.41 (twice the cap's own
reading, half of full torque), and before a value that would pass either by the last square's
reading. In `bench --from smoke` (plan §4.10, in its words): the stick works by itself for about two
minutes. Most of it is faint buzzing that does not move it: the service's own effects at their real
sizes, 2.4 to 7.5 % of the base's torque. Between them about forty short pushes of a third of a
second, the largest at 11 % of the base's torque (0.44 of the cap), which twitch the stick up to 3 %
of its travel in either direction on either axis; it is back in its center within a third of a
second each time. Once, near the end, the stick leans about 1 % of its travel forward or back for
about two seconds and lets go (`kill`). Nothing plays at the cap, and the later steps stop
themselves (`stop_all`, exit 1) if the stick moves more than a tenth of its travel. Anything more is
a reason to switch force feedback off in Cockpit or pull the USB cable. **The bench's own stop:** the stick more than
30 % of travel from its rest, or no HID report for 200 ms: `stop_all`, close, exit 1.

### K7: `grip` with the user, then `coef` (plan §13.22.11; the lead, each step on the user's OK)

`grip` is the first step with a hand on the stick. **Both steps are built and tested on the fakes
only (stage G-A: `grip` T769, `coef` T770, `grip`'s fix round after review T771: T772). `coef` ran
on the base on Dec 14 at 7:40 AM, before `grip`, on the user's OK for hands-off runs (row K-coef
below); `grip` has never run on the base. Since plan §13.23 (the user's choice, Dec 14 about 7:50
AM) the hands-off `offset` step (K7a) runs before `grip`.**

1. Tell the user, in a sentence or two: they hold the stick at the end of its travel twice, back and
   then left, about half a minute each, reading the window's lines; the test adds at most a quarter of
   the base's torque on top of the stick's own pull, in small steps; letting go ends it at once.
2. The game closed. `python ffb/scffb.py stop`. MOZA Cockpit open. `python tools/cockpit_preset.py
   check --base`: 0 differences.
3. `grip` in a console window the user can see, from the repo root in PowerShell:
   `Start-Process cmd.exe -ArgumentList '/k','python ffb\scffb.py bench --step grip'` [verify: not
   tried; the user typing `python ffb/scffb.py bench --step grip` in a terminal of their own is the
   same run]. About a minute and a half. The window shows only the lines of `GRIP_WORDS` (below).
4. `python ffb/scffb.py bench --judge <the newest ffb/data/bench/bench-*.json>`. One run; a second
   only after one that did not count (`void`), with the user still there.
5. `python ffb/scffb.py bench --step coef`, hands off, about two and a half minutes; then `bench
   --judge` on its file (`coef: linear`, `clamped` or `not clear`). It does not wait on `grip`'s
   outcome unless that was "tripped", "away" or "life".
6. `python tools/cockpit_preset.py check --base`: 0 differences. `schtasks /Run /TN scffb`, and
   `python ffb/scffb.py status` shows the service.

**K7a, the hands-off `offset` step (plan §13.23.8), before K7:** built and tested on the fakes only
(stage G-O, T776; its ladder re-cut by plan §13.23.14, T779). **Run once on the base, Dec 14 at
11:37 AM: it stopped "late" `where` "before" at its second play** (`bench-20261214-113718.json`):
after the first push the reading rested, steady to a count, 0.92 % of torque off the rest the step
had read once, against the quiet check's 0.5 % [seen]. Plan §13.23.16 (LG8, LG9; built by T801 on the
fakes, not reviewed, a804c58) reads every play from its own foot. **Run again with it on Dec 14 at
12:44:49 PM: through the baselines at pushes of 2.0 and 3.4 % (six plays), then "late" at push 5.0's
first play, "its onset not in the onset window; on_pct 4.639, onset_ms 22, peak_pct 1.2"**
(`bench-20261214-124449.json`) [seen]. No spring was sent; `check --base` 0 differences before and
after [seen]. The rest level before each play wandered from -0.78 to +1.66 % of travel, and the
onset's reading changed sign with the side of center the stick rested on [seen, the record's
`pre_pct` and `on`]. Plan §13.23.17 (T810) read both records: the 5.0 % push showed 22 ms after its
send at 92 % of its size, then the stick broke free and the base's own reaction threw the reading to
the other side inside the onset window, and `on` (the largest size, either sign) took that rebound
[seen, the record by `plays.py`]. **Fix 5 (LG10 to LG13, R160 to R168; built by T813 on the fakes, not
reviewed):** `on` is read on the side of the onset window's first read at or over the resolution, the
other side's largest read is `on_against` (its `T_against` counts toward the live pull, never toward a
level's `T` or "over"); phases A and C raise only to an expectation of 3.5 % of torque (LG11, so the
step measures under the breakout: phase C's largest raw saturation is 300 at unit 10000, 1,000 at
32767 and 2,000 at 65535); a phase C play over its line by its place or `T_against` alone ends phase C
"place" and is never on the line (LG12); every play keeps its `trace`, the quiet check waits up to
8 s, and the life pair is always played and read on the reading too (LG13). **What LG11 gives up:**
`sat_raw_max` is now about 3 % of torque (so `stiffness`'s cap "at what `offset` proved" would be 3 %,
not 10), and a base whose raw saturation 200 already pulls over about 3.5 % (a unit under about 5,700)
caps in phase A and gives no unit. It costs one cell of the fakes as well: at unit 65535, slope 2.5 %
of torque per percent of travel and an onset lag of 0.05 s, every level stays under 3.05 % of torque,
the lowest (raw 200, 0.3 %) reads its unit about 23 % high, and the step ends "not known", why
"disagree", with nothing found, no pull over the line and nothing sent after a send not seen. The
lead accepted it as LG11's cost at that cell only (Dec 14, about 2:38 PM; the tests pin it as
`DISAGREE_CELL`); this base's own unit is known, 32767, since `grip` passed at 2:13 PM [seen,
`ffb/data/bench/bench-20261214-141337.json`]. **Run a third time with fix 5 (`fae102e`) on Dec 14 at
3:25 PM: all ten baselines on y passed (pushes of 2.0 to 11.0 %, both directions, three plays each),
then "noisy" at the first null play** (`bench-20261214-152529.json`) [seen]: T_on 0.108 against
`OFFSET_NULL_MAX_PCT` 0.1, its trace a slow drift of the reading from -0.079 to -0.128 % over 230 ms
just after the 11 % baselines; the next two nulls read 0.037 and 0.013. No spring sent; `check --base`
0 differences before and after [seen]. With `grip`'s unit in hand, `offset` was the cross-check (R137)
only, and **the user closed it on Dec 14 at about 3:50 PM (Q-H, plan §13.23.18)**: no spring was ever
sent by `offset` on this base, the unit rests on `grip`'s record of 2:13 PM, and the step stays, run
only by name; a fourth run would need plan §13.23.18's LG14. The game closed, the service stopped, MOZA Cockpit open,
`python tools/cockpit_preset.py check --base` 0 differences, nothing touching the stick, then
`python ffb/scffb.py bench --step offset` (about ten minutes since plan §13.23.17's cap, each play
waiting for its quiet run: pushes of at
most 11 % of torque, each 300 ms, the life pair 500 ms) and `bench --judge` on its file; `check --base` again after. What
each ending means, and what follows it (plan §13.23.8's table, with the rows of the lead's ruling on
review T777, plan §13.23.13):

| `offset` ends | Then |
| --- | --- |
| passed, unit N | `grip` as planned; its unit must be N (R137). |
| "no signal" on every side (`void`): the base takes no center from the SDK, or the reading does not show it | `grip` as planned. |
| "no signal" on one axis only (found "not known", why "no signal", not `void`) | Not known: an Architect with the record, before `grip`. |
| "no signal" (every side, or one axis), now after one play an axis (plan §13.23.15): that axis's first level (raw coefficient 250, saturation 200) showed nothing; the center is not taken, or the axis's pull there is under 0.2 % of torque. The axis's other side reads "not played". | As before: every side, `grip` as planned; one axis only, an Architect with the record before `grip`. |
| "one way" | An Architect with the record, before `grip`. |
| "no clip", "disagree", "outside", "sides disagree" | `grip` as planned; an Architect reads both records. |
| failed: "tripped", "flip", "life", "not back" | No `grip` and no spring in flight before an Architect has read the record. |
| failed: "over" (plan §13.23.15): a saturation level read over its prediction; the spring does not grow as a line | As "tripped": no spring in flight and no `grip` before an Architect has read the record. |
| failed: "late" (R138: the stick moved out after a play's window) | The run ends there; an Architect with the record before any further send. |
| failed: "late", `where` "missing", now in any phase (plan §13.23.15): a play that had to show did not; a force may still be to come, or a level read at the reading's resolution | Plan §13.23.13's row: the run ends there, an Architect with the record before any further send. |
| failed: "late", `where` "before", "moving" (plan §13.23.16): the reading did not come to rest within 8 s of a still stick (3 s until plan §13.23.17); the base is still working at something, or a force is on that the step did not send | Plan §13.23.13's row: the run ends there, an Architect with the record before any further send. |
| failed: "late", `where` "before", "level": the reading rests steady more than 3 % of torque from zero, further than this base's rest has ever stood | The same. |
| failed: "late", `where` "before", "stick": the stick rests more than 0.3 % of travel off its center | The same. |
| passed, unit N, life "not resolvable" by the place and "ok" by the reading (plan §13.23.17) | The unit, read hands off under the breakout; a spring's reading left at its own end as a push's did. `grip`'s unit must be N (R137); its lapse proves the spring's end under a hand. |
| a side with `c_end` "place" | The stick broke free at that level: its place read over the line, its reading did not. Not a failure: the unit is read from the levels under it. |
| not passed, "life by the reading: late" | A spring's reading stepped back over 100 ms after a push's, or not inside 1.2 s. Nothing was stopped. An Architect with the two traces, before `grip`. |
| "noisy" | A null play read 0.1 % or more from its own foot: the level was still moving after the 11 % baselines. No spring was sent. An Architect with the nulls' traces. |
| failed "late", any `where` (since plan §13.23.17) | As before; the record now holds every read of the play that ended it (`trace`). |

| `grip` ends | Then |
| --- | --- |
| passed, `found` N | Stage G-B from that file. |
| not counted: "released", "not held", "not at rest", "stalled" | Once more, if the user is there. |
| "motor full", "no base pull", "noisy" (nothing was sent) | An Architect, with the record (its sweeps). |
| "headroom" (a phase ended "full" with fewer than three levels on the line: the base's own pull at the end left the ladder too little of the motor to see three levels clip; plan §13.22.15) | As "motor full": an Architect, with the record's sweeps. |
| passed, with `sat_raw_max` under the quarter's raw value | The unit is found; the hold ended "full" before the quarter was sent. Stage G-B stops, as its brief says, and a question goes to the user, recommended first: the spring's cap at what the hold proved (18.75 % if raw 6,144 at unit 32767), or another sitting with a hold short of the end, to be designed (plan §13.22.15). |
| "no signal", "no clip", "disagree", "outside", "shape", "drift", "axes disagree" | An Architect with the file; no second run before that. |
| failed: "tripped", "away", "life" | No spring in flight; an Architect before anything else is sent hands on. After a "life", the lead runs `python ffb/scffb.py bench --step life`, hands off, at once: its usual 500 to 540 ms means the spring outlived its length (no spring in flight; an Architect with both records); late by about as much as `grip`'s `life_ms` means the reading lagged in this sitting (`grip` once more when `life` reads as usual, if the user is there; plan §13.22.15). |

## The steps

Every push starts with the stick still: within 1 % of travel of its rest and moved less than 0.2 %
in the last 100 ms, waited for up to 3 s (then the step fails; plan §4.8 X3). The ladder's sizes are shares of the cap (at 30:
0.04 is 1.2 %, raw 393; 1.0 is 30 %, raw 9,830; at 40: 1.6 %, raw 524, to 40 %, raw 13,107); the later steps' are percents of full torque. A step that reads torque first measures the reading's
rest level (20 back-to-back reads) and records it (`torque_rest`); a step that does not need torque
does not read it, so the stick is sampled at the HID's full rate (about 600 a second, against about
53 with torque reads).

| Step | Plays | Records | Fails when |
| --- | --- | --- | --- |
| scale | per axis (y, x) and value (shares 0.04, 0.06, 0.09, 0.136, 0.2, 0.3, 0.44, 0.66, 1.0, each at most 1.55 times the last; 1.2 to 30 % at the cap of 30, 1.6 to 40 % at the cap of 40): the fast square, 10 ms period (100 Hz), 400 ms, read by the torque, and its return; up to 25 % of torque (`SLOW_SQUARE_PCT`, kept by the lead's ruling on T823, Dec 14, about 4:55 PM, as is the push limit) also the 40 Hz square, 25 ms period, 400 ms, read by the torque; then, up to 16.5 % of torque (`SCALE_PUSH_PCT`), a push, 300 ms, and its return, while pushes are sent (below); a fast square is sent only while the last one's largest excursion, times the step and 1.7, stays within 10 % of travel (plan 4.11 C1 to C4); after each axis's ladder the period proof (below): two squares at the period share, 100 and 140 ms asked, 500 ms each, read by the torque, each with its return | `cap_pct`, `full_scale`, `raw_ceiling`, `stop_torque`; `info()` before and after the session start; the rest center and noise and the torque's rest; `fast_period_ms`, `slow_square_pct`, `push_limit_pct`, `reached` (per axis the last value whose fast square played, written as it climbs); per value its share, percent and raw, `fast` (as the square, with `period_ms` and its `return`), the 40 Hz square (`square`, null above 25 %): its peak to peak and mean (both axes), `peak` (its largest distance from rest, either axis), its torque (the median size of the reading less the rest, 50 to 350 ms) and `max_dev` (the largest such size), the push's end (the mean of its last 50 ms), peak (its largest distance from rest, either axis) and first torque, `back` and `return`; for a value with no push, `push`, `back` and `return` null and `push_skipped` (why); the period proof (`period`, below; each play's `period_ms` by the fit, with `fit_r2`, and the sign flips' period as `flips_ms` with `flips`); E (the 40 Hz squares' line) and `E_note`, `E_fast` (the fast squares' line) and `E_fast_note`, `E_unit` (the three lowest values' median E) and `E_unit_note`, `row_max` (per axis the largest reading ratio, `pct` and `ratio`, since ruling T846), `found`, `share_at_cap`, `strength_scales_sdk`, `push_positive_moves`, `period_ms`, `first_moving_pct` | a stop rule, the stick not back within 1 % of travel in 3 s after a push or a period square (R47), and the end checks: *axis* (the push at the highest share that has one moved its axis at least 3 times the other; when it moved neither 0.5 %, or no value has a push, the cap's square torque did; neither: "no response"), *sign* (one sign of push per axis, over the values with a push), *mean* (every square within 0.5 % of rest), *R44* in four parts since ruling T846 (Dec 15), y before x in each: the unit values, *B* when `E_unit` cannot be read ("scale: not read on x: the unit values (...)") and *U* when it is under 26,000 ("scale: unit: E ... on ... over the three lowest values, under 26000: more torque per raw unit than the scale says"); then the line, *B* when `E_fast` cannot be read ("scale: not read on x: the fast squares' line (...)") and *T* when it is under 26,000 ("scale: the fast squares' E ... on ..., under 26000, with the unit values at E ...: more torque up the ladder than its values say"); `E`, the 40 Hz squares' line, is recorded and only noted and said when under 26,000, the base's own centering being in the reading of a free stick, least at 100 Hz, and never stands in for a line that cannot be read (from ruling T836 to T846 R44 was *T* alone, with the words "... under 26000: more torque per raw unit than the scale says"; before T836 it read `E`); *top* (R72, recorded in `top`: `g`, the fast square's line over the 40 Hz square's where both read, from 0.5 to 2 or "it cannot carry the line"; each value above 25 % at most 1.4 times the fast square's line, or "more torque per raw unit than the scale says"; under 0.7 is `weaker`, said and not failed); then R44's *V* (ruling T846: a fast square, on any value, reading over 1.4 times its value against the scale itself, "scale: at 12.0 % on y the fast square reads 1.449 times its value, over 1.4"; y before x, lowest value first). Any R44 part's words, first or not, make `found` "not known"; then *period* (R49: on each axis both period squares give a period within a tenth of what was asked, 90 to 110 and 126 to 154 ms, and the stick's mean under each is within 0.5 % of rest; since ruling T836 S4 the period is the best least-squares fit of a sine and a level to the play's torque reads, searched every 0.5 ms from 40 to 400 ms, and none ("period: none measured on y, 100 asked (fit 0.21)") when it explains under 0.4 of the reads' variance, from fewer than 12 reads, or peaks at either end of the range; until then the sign flips' count, which the centering's rebound fooled on x at 40 / 20, 96.9 ms read for 140) |
| smoke | `info()`, rest, session start, `info()`; a push on y at the home share (300 ms); a sine of 0.2 (25 ms, 200 ms); `stop_all`; the push; `close`, `open`; the push; `info()`; each push and the sine from a still stick and followed by its return | `share` (the home share), `push_size`; the three pushes' settled displacements (`push_pct`) and largest excursions (`peak_pct`), no torque reads; `returns` (the three pushes'), `sine_pp_pct`, `sine_return`; `return_pct` (the rest after the last push against the first) | no home share in the gate's `scale` record, before anything is sent ("no push of the scale step moved y 0.5 % of travel and was home within 100 ms: an Architect cuts this step"); a return not back; `info()` changed, the first push under 0.2 %, a later push farther from the first than the larger of 10 % of it and 0.2 % of travel, no return within 1 % |
| rest | nothing, 2 s | center, noise, sample rate | (at least 200 samples a second expected) |
| periodic | each continuous effect of plan §13.4 (`service_periodics`, read from `effects.py`: thrust x sine 28 ms, boost y sine 50, boost critical y square 100, gunfire y square 100, gunfire 2 y square 60, buffet x sine 70, quantum spool x sine 40; and §13.10.4's two hums, each at both ends of its rate: laser rest x sine 60, laser full x sine 25, beam scrape x sine 35, beam field x sine 90; and §13.16.4's two: the tunnel's bed x sine 65 and the ground rush y square 35), for its refresh's life (500 ms), at its **bench size** min(its size, 7.5 %), from a still stick, against **its own rest** (20 reads just before the send, plan §13.17.4 V2), read with the torque for its length and **600 ms more** (`PLAY_TAIL_S`, V3), then its return (plan §13.7, R62) | per play `name`, `wave`, `axis`, `size` (the service's, 70) and `bench_size` (sent), `period_ms`, `duration_ms`, the stick's peak to peak and mean over its length, the torque on its axis and the other (medians from 5 ms to the length, off the play's own rest), `max_dev`, `period_read_ms`, `flips`, `period_check`, `return`, and (V3) `send_ms` (the send call's own time), `rest` and `rest_after` (the median of the capture's last 100 ms), `rest_shift` (own axis, after less before), `trace` (every read, `[ms from the send, x, y]` as read), `stick` (`[ms, % of travel]` of the commanded axis at the first sample, at each change and at the last), `onset_ms` and `end_ms` (the first and last read over a third of the command off `rest`), `quiet_ms` (the last read over that floor off `rest_after`), `last_flip_ms` (the last of R49's flips, dead band 0.2 command, by the length + 50), `late_flips` (flips with a dead band of 0.5 command later than the length + 50). The step's `torque_rest` is the first play's | the stick not back (the run stops there, `halt`); the period by the torque's sign flips outside a tenth of what was asked (`off`) or not read, judged only where the play holds 5 flips, the reads' median gap g is at most a 3.5th of the period (`READS_PER_PERIOD`), and the error that gap allows in a period read from the play's n flips, 2 g / (n - 1) (`period_error_ms`: each flip is timed between two reads), is at most a tenth of the period (the lead's ruling on V5 of Dec 13, T746: with 3 flips the error is a whole gap, and a jettison square of 100 ms read every 22 ms read 88), else `not resolvable` (recorded, never failed: the period's unit is the gate's proof and each effect's own period the command log's, §13.17.4 V5); then the first of V4's rules that fails: no read over the floor ("does not show"); `end_ms` more than 60 ms before the length, or, where the period is judged, the last flip more than half a period and 60 ms before it ("ended early"); a late flip ("went on past its length": a drive flips the reading more than half a command each way, the spring's hold after a slow square falls on one side and cannot); since plan §13.21 (BR4, R101, R102) also more flips with that dead band in the whole capture than the play's own (`_own_flips`: ceil(2 L / p) - 1) and one for the spring's hold (`HOLD_FLIPS`: reads cannot add a flip, so no clock is needed), and, on a still stick (no place of `stick` more than `STILL_PCT`, 0.1 % of travel, from its first) where the reads do not resolve the half periods, a read over the floor later than the onset + the length + 50 ms; the late flip is tried first, then the count, then the end; `quiet_ms` more than 300 ms past the length or `rest_shift` over half a command ("the motor was not quiet"); else its axis's median reading under 3 times the other's; and its mean over 0.5 % of travel. No upper bound on `end_ms` any more: the spring taking the stick home reads in it (§13.17.3). A failed proof does not stop the run (V6) |
| bursts | each one-shot of plan §13.4 (`service_bursts`: boost kick, hit, countermeasure, missile launch, missile warning, gear, VTOL, touchdown, quantum exit, engines on, engines off; and §13.10.4's module, tool mode, jettison and tractor throw; and every cue of §13.16.4 from `effects.CUES` by its `why` (`service_cues`: the tunnel's entry and exit, proximity and proximity major, autopilot, shields up and down, to NAV and to SCM, power on, air edge, liftoff, boost ready, ping, and `switch` and `fuel`, one row each while its two `why`s share a shape, a row a `why` should they differ) and the touchdown's firm and hard shapes from `effects.TD_SHAPES`: 33 rows) with its wave, axis, period and length from `effects.py`, at its bench size, as `periodic` plays | as `periodic` | as `periodic`, with 3 flips enough for the period (a burst of one period is `not resolvable`); a failed proof does not stop the run |
| push | constants of 5, 7.5 and 11 % of torque (`PUSH_PCTS`), 300 ms, rising, y then x, positive then negative, each from a still stick and followed by its return; a size is sent only where `scale`'s ladder row on that axis with the lowest percent at or above it has a push that peaked at most 5 % of travel (else that size and the larger ones are not sent there), and, after the first of an axis and direction, when the last sent push's peak, grown by the size and by 1.7, stays within 10 % | per row `axis`, `pct`, `magnitude`, `ladder_pct`, `sent`; when sent `peak_pct`, `end_pct`, `torque`, `first_torque`, `return` | a return not back |
| spring | per axis (y, x), every play three times and the median of its place taken (`d`, the mean of the push's last 50 ms): pushes alone of 3.4, 5, 7.5 and 11 % of torque (the baselines), then pushes of 7.5 and 11 % 100 ms after a spring of coefficient 100 (500 ms) at saturations 2.5, 5, 10 and 25 % in the counted unit (raw 250, 500, 1,000, 2,500 at today's 10000), each play followed by its return (plan §13.7, R61) | per row `axis`, `run` (baseline or spring), `push`, `saturation`, `raw`, `d` and its three `plays`; for a spring play at least 0.3 % of travel out `T` = push less the baseline push that gives `d` (else `T_at_least`), on the line of baselines **from its foot** (plan §13.18.5, R82): from (0, 0) when the 3.4 % baseline moved the stick at least 0.3 % of travel, else from the last baseline that moved it less, as it read (`foot`, per axis); under the larger push each row's `clip` = T_top - T (T_top the highest saturation's T under that push, or its `T_at_least`; null on that row itself and where either is unknown); `levels` (a lower saturation whose two pushes give T within 0.8 % of torque **and whose clip is at least 0.6 % of torque**, `SPRING_CLIP`, two HID steps: `level`, `unit` = raw x 100 / level, `band`; the highest saturation never has one); `found` ("10000", "32767", "65535" when two saturations' units fall in one band of 8,000-12,000, 26,000-40,000, 52,000-80,000; else "not known"), `why` ("" with a band; else the first of "baselines" (an axis whose baselines give no line), "no clip" (no lower saturation clipped), "one level", "disagree"), `slopes` (per axis the median of T / d under the larger push, % of torque per % of travel) and `base_slope` (the baselines' top segment), `unit_changes`. The reading is `bench.spring_read`, a function of the rows alone, which `--judge` runs again on a stored file | a return not back; a spring that leaves the stick further out than its push alone, on two lines (ruling T831 BL6, task T833): a single play over 1.25 times its baseline and 0.5 % of travel more fails the step at that play, nothing played after it ("the spring pushed away from the center on y (one play: <its place> % of travel against <the baseline> alone)"); a row's median over 1.1 times and 0.2 % more fails it after the row's last play ("the spring pushed away from the center on y"). `found` "not known" is a result, not a failure |
| damper | a push of 11 % of torque (less under a ceiling of less than 21 %) on y without and with a damper (coefficient 100, saturation 10 % in the counted unit, sent as the fixed raws 10,000 and 1,000 through the bench's raw damper `damper_raw` whatever the saturation scale, the lead's ruling A2 on stage G-B: 3.1 % of full torque at today's 32767; from 100 ms before the push and sent again after it, alive through the return), each from a still stick | `without` and `with`, each `peak_pct`, `end_pct`, `return` | a return not back (no other rule: the service has no damper) |
| life | at the still share of y (7.5 % at 5:07 PM), a 25 ms square on y, 500 ms: **once**, the torque read for 1 s; then **re-sent**, four sends 0.2 s apart each with a life of 500 ms, the torque read 0.2 s after each but the last and 1 s after it; each play from a still stick and followed by its return | `share`, `pct`, `floor` (a third of that command's reading: 0.0205 at 7.5 %), `end_ms` (the first play's); `once`: `end_ms` (the last read whose size of (y reading less rest) is over the floor), `reads`, `shown_reads`, `pp_pct`, `return`; `resent`: the same with `sends_ms` (each send's time since the first) and `gap_ms` (the longest time between two reads over the floor) | no still share, before anything is sent; a return not back; under 5 reads over the floor in the first 400 ms; the first play's end outside 440 to 550 ms; the re-sent play cut out for more than 60 ms ("the re-sent effect cut out for ... ms"), or its end outside 440 to 550 ms after the last send ("the re-sent effect ended at ... ms, ... expected"). Play 2 is not sent when play 1 failed |
| kill | from a still stick, a child process holds a constant push on y at the home share (a life of 500 ms, sent again every 0.2 s, as the service re-sends); the bench watches the stick 1 s, kills the child, and watches 1.5 s more | `share`, `pct`, `held_pct` (the mean of y less the center over the last 0.5 s before the kill), `end_after_kill_ms` (the last sample more than 0.2 % of travel from the center, at the HID's full rate), `after` (`[ms, % of travel]` at 0, 100, 200, 300, 400, 500, 600, 700, 1,000 and 1,500 ms after the kill); when not held, `before` every 100 ms | no home share; `held_pct` under 0.5 % ("the child's push does not hold the stick out: the kill cannot be timed"); no sample out after the kill ("the stick was not out at the kill"); the end later than 700 ms (the force's 500 and the stick's way back: "the push outlived the killed process") |
| response | on y then x, a 7.5 % sine for 500 ms at each period of 20, 25, 28, 33, 40, 50, 60, 70, 100, 140 and 200 ms, from a still stick, against its own rest, read with the torque for 500 ms and 600 ms more, then its return (plan §13.9, R63; §13.17.4 V2, V3) | per row the axis, period, the stick's peak to peak and mean, the torque on its axis and the other (from 50 ms, off the play's own rest), `reads`, `return`, and `periodic`'s V3 keys (`send_ms`, `rest`, `rest_after`, `rest_shift`, `trace`, `stick`, `onset_ms`, `end_ms`, `quiet_ms`, `last_flip_ms`, `late_flips`): eleven rows an axis | a return not back (the run stops there, `halt`); no other rule |
| effects | the real governor (`governor.Governor`, the real effects) at its own cap of 5.0 % (`Governor(cap=5.0)`) and a `master` worked out from the size (`EFFECTS_MASTER`, 22.5 at a size of 20 %), so every size plays at 4.5 and the spring at 2.5, with a coefficient of at most 15 (since task T1063, Dec 19; from T828 the same sends came from master 15 and sizes of 30 %. At 4.5 in a cap of 5.0 an event or a cadence leaves 0.5, under the governor's 1.0, so what is beside it stops, which the stack rules below want. The spring's scenes play at `EFFECTS_SPRING_G`, the G that asks for 15: at full load the coefficient would be the master. Cap 7.5 with sizes at 7.0 before T828), on the bench's base; a fresh Governor a scene, settings with only the scene's effects on; a new invented Inputs every 50 ms (a seated pilot in SCM, the game in front, the knob on the scene's detent, the AB6's presses as the scene says), each scene's events after the 0.5 s settle window, then one tick with the effects off (the governor's own `stop_all`). The governor's clock is the scene's time on the bench's clock, the frame of the Inputs' own `t` (the cue chooser's `cue_busy` and the ping's gap meet the two). The scenes (`effects_scenes`, 43 scenes, about 104 s of scene time on the real base, a still stick and a return around each): each of plan §13.4's fourteen alone (thrust, boost with its kick and its critical wave, gunfire on both stages, hit, countermeasure, missile launch on the knob's 2, missile warning, gear, VTOL, touchdown, buffet, the quantum spool and exit, stiffness, engines off and on), then the six of §13.10.4 alone (laser, module, tool mode and jettison with the knob on its 4, Mining; beam, scraping then the disintegrate field, and tractor with the knob on its 5, Salvage; each from invented presses), then the thirteen of §13.16.4 alone (a made tunnel in NAV: the 203.94 reading, then its G in straight lines through 0, 25, 60, 25 and 0 over 10 s, held open with G 0 until past 20 s so that it closes with the exit thump; proximity minor then major; a made descent at twice `RUSH_SINK_ON` that levels off; ESP and G-safe falling together; shields up then down; master mode to NAV and back to SCM; the power plant on; a step through the hangar's air edge; liftoff; the boost full again; a press and release of js1 20, the ping; lights then night vision; hydrogen falling through a quarter and a tenth) and the touchdown at 3.5 and 6 m/s (firm, hard; every threshold read from `effects.py` by name), then the four stacks of §13.7: boost with gunfire; those with a countermeasure kick and the spring; thrust with buffet and a hit; the spring with boost; and the fifth stack of K6 (§13.10.7): the laser with thrust and a module zap; and §13.16's three: the cue to SCM over boost's bed and the y spring (§13.16.5's example), the ground rush taking slot 12 from a live gunfire and giving it back, a tunnel of 2 s opening over a live thrust and closing silently. Each from a still stick, and followed by the stick's return | per scene: `name`, `on`, `length_s`, `plays` (sends by `why`), `log` (every call in order: ms from the scene's start, call, slot, axis, size, period, length, wave, coefficient, `why`; a guard's refusal as `refused`), `stick_pct` (the farthest the stick went on each axis, from the scene's start to its return), `back`; the step's `cap`, `master`, `size` | a send's slot, axis, wave, period or length is not the bench's own copy of §13.4 (`EFFECT_SPEC`, so a change in `effects.py` fails it); alone, a size not 4.5 (7.0 until T828; thrust, buffet and the tunnel's bed, whose sizes follow a reading: over 4.5, or never within 0.1 of it; the spring: a saturation not 2.5, a coefficient over 15 or never 15), an expected play missing, another play; in a stack, a size over 4.5 or the stack's rule (§13.5: gunfire at 4.5 and boost stopped while it holds; the y spring stopped or lowered and gunfire stopped before the kick in the same tick, both sent again within 100 ms of its end; thrust and buffet sharing the cap, both stopped before the hit, both back within 100 ms of its end; the same for the laser and thrust around the module zap (the zap first); boost at 2.5 beside the spring of 2.5 (the step's cap less the spring; 5.0 at the cap of 7.5 until T828); the spring lowered or stopped and boost stopped before the cue to SCM, both back within 100 ms of its end, both live before it; gunfire on slot 12 before the alarm, the ground rush on it within 100 ms of the alarm, no gunfire on it until the clear, gunfire back within 100 ms of it; thrust on slot 9 before the tunnel, the entry and slot 9 stopped within 100 ms of the opening, no thrust inside, the bed from 0.5 s after the opening (within 100 ms), no exit, no bed after the close, thrust back within 100 ms of it); in any scene, a send on slot 24 that starts before the one before it there has run its length (two cues live at once, either axis); the stick past 3 % of travel. **Stops the step** (`halt`): a send its guard refuses (a periodic over 7.5 %, or an axis's live sum over the step's cap, 5.0 % since T828 and 7.5 % before, before anything is sent), any tick on which a base call failed (`stop_all`, the base closed), a stick not back. A failed proof carries on (V6) |
| second | no force: a `hold` child holds the base (in a real run a sending `BenchBase`, which takes the machine's hold, `hold.py`); then a second `hold` child, then an `open` child that is a **reader** (takes no hold, sends nothing); then the holder is killed and the hold read every 20 ms for up to 2 s (plan §13.18 L8, R79). The measuring process loads no SDK and takes no hold. Under `--fake` the children take the real hold on a file beside the results | `second_hold` (the second `hold` child's answer: `locked` when the hold kept it off), `sdk_second_open` (the reader's answer, `opened` or `unavailable`: MOZA's SDK's own answer to a second program, recorded with no rule), `freed_ms` (from the kill to the first read of the hold free) | `second_hold` not `locked` ("a second program was not held off (<word>)"); the hold not free 2 s after the kill ("the hold was not freed by the holder's end"). It proves our own rule, one sender on the machine, with real processes: K3b (Dec 13, 7:56 PM) found that MOZA's SDK lets a second process open the base while a first holds it (MOZA Cockpit 2.0.0.132, device service 2.0.0.15, SDK 1.0.0.6), so the old rule, a second open refused, could not hold |
| reader | a 7.5 % sine, y, 50 ms, re-sent every 200 ms, about 6 s plus the reader's SDK loads, from this process, which holds the base; a `--child reader` (a `MozaBase(reader=True)`, the probe's) opens, reads what the probe reads (info, SDK version, devices, parameters) and closes, three times, each call on the bench's word right after a send, the next re-send then 400 ms later (plan §13.18, T748's F4; T762) | per call its times (`word_ms`, the child's `t0_ms`/`t1_ms`, `seen_ms`), `gap_ms`, `amp`, `around`; `before`, `longest_gap_ms`, the whole `trace` | a gap over two periods (100 ms) without a read over a third of the command in a call's window (from its word to 300 ms past its answer) or outside them; a window's amplitude under 0.6 or over 1.5 of the lead-in's; a call answered with an error (its words); no answer in 20 s; the play not showing before the first call. Limits from the stored `periodic` 50 ms sine on y (213012: gaps at most 56.1 ms, windows 1.04 to 1.06 of the command) |
| after | `info()` once more | | differs from smoke's first `info()` |

**The later steps' sizes** (plan §4.10 Z1, Z2, Z9; R52, R53), from the gate's `scale` record and two
limits set from the 5:07 PM `return` records at set A (`bench-20261213-170749.json`, where a push of
up to 7.5 % of torque came home within 50 ms without a swing, one of 11 % swung once, and a 40 Hz
square of up to 7.5 % did not move the stick):

- **The hands-off limits**, in percent of full torque, not shares of the cap (the stick answers the
  torque): a push of at most 11 % (`HANDS_OFF_PUSH_PCT`, 0.44 of the 25 % cap) and a periodic effect
  of at most 7.5 % (`HANDS_OFF_PCT`, 0.3 of it); under every ceiling since the two stay, as do the spring and
  damper steps' raws (kept by the lead's ruling on T823, Dec 14, about 4:55 PM); the bench's raw
  saturation ceiling and `damper`'s push go down only under a ceiling of less than 25 and 21 % (T1046). No step but `scale` and `period` sends more, a
  saturation above 0.4 of the cap, or anything at the cap. A push of a later step above 11 % (at
  another cap) stops the bench before it is sent: "a push of the later steps (...) is above the
  bench's hands-off limit (11.0 %): an Architect cuts the bench again".
- **The home share** (`smoke`, `kill`): the highest share of y's ladder of at most 11 % whose push
  came back, left the stick at least 0.5 % of travel out (`end`) and whose return curve was within
  0.2 % of rest at every point from 100 ms on. 0.3 (7.5 %) on y and on x at 5:07 PM.
- **The still share** (`life`): the highest share of y's ladder of at most 7.5 % whose 40 Hz square
  moved the stick under half an HID step peak to peak (`PERIOD_STILL`). 0.3 on y at 5:07 PM.
- **Still before, `return` after:** every play of a later step starts from a still stick and is
  followed by a `return` record (below); a stick not back in 3 s fails the step, which keeps what it
  measured. The later steps stop (`stop_all`, exit 1) when the stick passes 10 % of travel from its
  center: "the stick passed 10 % of travel from the center".

What the `scale` numbers mean (plan §4.7 W6): E is the raw value that would read as the motor's full
torque (0.8192), the least-squares slope through the origin of (square torque / 0.8192) against the
raw value, over the values whose square torque is at least 5 times the rest noise; not usable with
fewer than 4 such values, one with fewer than 8 reads, or a top four that does not rise. It is read
twice per axis (ruling T836, Dec 14): `E` over the 40 Hz squares, and `E_fast` over the fast (100
Hz) squares, which every value plays. **R44 judges the fast squares in four parts** (ruling T846,
Dec 15), on each axis:

- **U, the unit:** `E_unit`, the median of raw x 0.8192 / the fast square's torque over the axis's
  three lowest values (`UNIT_ROWS`; 1.6, 2.4 and 3.6 % of torque at the cap of 40), each of which
  must read (a torque above zero, at least 5 times the rest noise, at least 8 reads). Under 26,000:
  "scale: unit: E ... on ... over the three lowest values, under 26000: more torque per raw unit
  than the scale says".
- **T, the line:** `E_fast` under 26,000: "scale: the fast squares' E ... on ..., under 26000, with
  the unit values at E ...: more torque up the ladder than its values say". With U judged first, a
  T failure means the unit values read right, and the words say so.
- **V, one value:** a fast square whose reading ratio, (torque / 0.8192) / (raw / 32,767), is over
  1.4 (`ROW_OVER`) on any value: "scale: at 12.0 % on y the fast square reads 1.449 times its value,
  over 1.4". Judged after *top*, so *top* reaches what it reached. `row_max` records each axis's
  largest ratio and its percent.
- **B, not read:** `E_unit` or `E_fast` that cannot be read fails the step with why: "scale: not
  read on x: the unit values (the value at 2.4 % had fewer than 8 torque reads in its window)",
  "scale: not read on x: the fast squares' line (the square torques do not rise with the value)".
  No part falls back to the 40 Hz line.

The order of the first failing words: cap, axis, sign, mean; the unit values (B or U, y before x);
the line (B or T, y before x); *top*; V (y before x, lowest value first). **`found`** is `not
known` whenever any R44 part raised its words, first or not; otherwise it is read from `E_fast`:
`32767` when it is 26,000 to 38,000 on both axes, `weaker` when it is above 38,000 on an axis and
under 26,000 on none (as an overall strength under 100 might make it). So a passed step has
`32767` or `weaker`, and `gate_word` opens on no other ("the newest scale step did not find the
unit"). The note that the two axes differ by more than 25 % (`E_note["both"]`) and
`strength_scales_sdk` (with the strength under 90 %, whether `E_fast` is near 32767 divided by the
strength, true, or near 32767) read `E_fast` too. **Why the unit values:** the base's own centering
is in the reading of a released stick (it answers the shake of a stick nobody holds), and it does
not reach the three lowest values: they read 0.99 to 1.10 times the scale in all five records and
did not move with the centering (ruling T846 1.2) [seen]. At Adaptive Centering 20 / 10, 40 / 20
and 60 / 30 the line `E_fast` read y 31,952 / 29,461 / 27,999 and x 31,078 / 29,617 / 27,552,
`E_unit` y 32,008 / 32,768 / 32,106 and x 29,672 / 32,936 / 33,020, and the largest value's ratio y
1.10 / 1.18 / 1.27 and x 1.12 / 1.12 / 1.28 (ruling T846 1.1) [seen]. A wrong unit lifts every
value alike, so it cannot hide behind a cut or drooping top: U names it (every value 1.26 times or
more fails, on `--fake` [seen, T847]). `E_fast` is fitted over every value, and the two above 25 %
carry about 80 % of its weight (each value counts by its raw value squared), so the line moves
with them: the same excess on both, past about 1.32 times the line of the values under 25 %, fails
T before *top* is judged. *Top* (1.4 times) still stops the step on an excess the line does not
carry, one value above 25 % alone, within limits seen on `--fake` at the cap of 40 on Dec 15
(review T844's `reach.py`, steps of 0.01 and 0.005, after ruling T846's build) [seen]: the 0.66
share's value (26.4 %) fails on *top* from 1.40 to 1.51 times; from 1.52 it reads over the cap's
value, the line's top four no longer rise, and B ends the step first ("not read ... the square
torques do not rise with the value"); from 1.97 the ladder's own stop ends it before the cap is
sent ("next value: ..."). Before ruling T846 *top* reached 1.40 to 1.96 there. The cap's value
fails on *top* from 1.40 to 1.465 times and on T from 1.47 (`E_fast` 25,955), as before. An
earlier version of this paragraph said "up to about 2.07 times (past that R44 again)": wrong, the
ladder's stop came first. A weak top (a value above 25 % under 0.7 times the line) is said, never
failed, where the line reads; a top weak enough that the top four do not rise fails on B (0.6 on
both top values, `test_bench.Cap75.test_2`). Until ruling T836, 1.5 on both was a *top* failure.
**`E`, the 40 Hz line, is recorded and noted, not judged:** under 26,000 on an axis its `E_note`
says "the 40 Hz line is under 26000; the fast squares' line is the judged one" and the step says one
line; it still reaches the step through `top`'s `g` (0.5 to 2). Why (the ruling's records
`[seen]`): the torque reading is the motor's net output, and the base's own centering answers a
free stick inside it, most at 40 Hz and least at 100 Hz. The 40 Hz line moved by 8 % on y and 9.5 %
on x in four runs at unchanged settings, the fast line within 1.2 % and 1.4 %: at Adaptive
Centering 20 / 10, `E_fast` y 31,574 to 31,952 and x 30,644 to 31,078 (Dec 13, 7:00 PM; Dec 14,
5:17 PM and 6:32 PM); at 40 / 20 (Dec 14, 7:13 PM), y 29,461 and x 29,617, while `E` on x fell to
25,226 and failed the step as it was judged then. Before the ruling this paragraph expected E about
32,300 to 32,500 on y and about 29,050 on x. `share_at_cap` is the cap square's torque / 0.8192.

**The return** (plan §4.8 X1 to X3, R47). After every push of `scale`, and after each period square,
the bench samples the stick over HID only (no torque reads, so at the full rate; the 30 % stop and
the HID silence stop hold) and goes on the moment the stick is **back**: at least 100 ms after the
wait began, its last sample within 1 % of travel of the rest center and its peak to peak over the
last 100 ms under 0.2 %, on both axes (the same test as the stillness before a push). Not back within
3 s fails the step: `the stick did not come back within 1 % of travel in 3 s, <the value>: it rests
at y -1.50 %, x +0.00 %`. When it is back the bench samples 0.3 s more, and reads the rest place at
the end of that. The record (`return`, in each value's row and in each period play), displacements as signed
fractions of travel from the rest center, times in ms from the end of the effect:

| Key | What it is |
| --- | --- |
| `back` | Whether the stick was back within 3 s. |
| `ms` | When it was back; null when not. |
| `out_ms` | The last sample farther than 1 % from the center on either axis; 0 when none was. |
| `rest` | Per axis (`y`, `x`), the mean of the last 50 ms sampled: the end of the 0.3 s when back, the end of the 3 s when not. |
| `min`, `max` | The commanded axis's smallest and largest displacement over all the samples (a swing through the center shows as one of each sign). |
| `curve` | `[ms, displacement]` on the commanded axis at 0, 25, 50, 75, 100, 150, 200, 300, 400, 500, 750, 1,000, 1,500, 2,000, 2,500 and 3,000 ms, up to the last sample: the last sample at or before each. |
| `samples` | How many samples were taken. |
| `torque_at_fail` | Only when not back: per axis, the mean of 5 back-to-back torque reads less the rest level. A motor still pushing means something holds the stick; a motor at rest means the base is not trying. |

**Where the pushes stop** (plan §4.8 X4, R48). A value's push is sent only when the last push's
largest excursion, times this value's share over that push's share, times 1.7 (`SCALE_GROWTH`), stays
within 10 % of travel; after the first value where it would not, that axis's later values are played
as squares only (the row's `push_skipped` gives the numbers). The squares go on to the cap. A next
value whose last square's largest excursion, times the step, times 1.7, would pass 10 % fails the
step before it is sent, and so does one whose last largest torque (of the square and the push) times
the step would pass the torque line.

A push's `peak` is its largest distance from rest on either axis, as a square's is (plan §4.9 Y6), so
a push that lands on the wrong axis is held under the stop like any other. A push's `end` at 16.5 %
of torque and above is not a settled place: it is where a stick still swinging was in the push's last
50 ms (three samples while the torque is read); the push's size is its largest excursion, `peak`
(plan §4.9 Y7).

**How the period is proved** (plan §4.9 Y1, Y2; R49). Not on the stick: under about 11 % of torque a
hands-off stick barely follows a 10 Hz square, and above that it rings at its own swing of about
200 ms. The clock is the motor's torque reading, which follows the command within one read whatever
the stick does. On each axis, after its ladder: two squares, asked at 100 and at 140 ms, 500 ms each
(`SLOW_MS`), at the **period share** (`period_share`): the highest share of the ladder whose push was
sent and did not move the stick (its `peak` under 0.05 % of travel, half an HID step; 0.09 of the cap
at 5:07 PM), or the ladder's lowest share when every push moved it. Each square is played from a
still stick, measured with torque reads under the `scale` step's stops (a tenth of the travel, the
torque line), and followed by its return. The reading, its rest level taken off, has a side: + over
the dead band, - under minus it, none inside it; the dead band is a fifth of the command's own reading
(`PERIOD_DEAD` 0.2). The first side only starts the count; each later change of side is a **flip**,
timed at the middle between its read and the read before. The period is twice the time from the first
flip to the last, divided by the flips less one (`_torque_period`), and needs five flips
(`PERIOD_MIN_FLIPS`). Never a single gap: with a read every 17 to 19 ms one gap at 100 ms is 38 or
57 ms, while the span over all flips is known to about 5 %. Two periods because the reads are slow:
a square ten times faster than asked can fold down to a false 100 ms, but not to both 100 and 140.
Both must be within a tenth of what was asked (`PERIOD_TOL`), on both axes. The record, `period`,
per axis:

| Key | What it is |
| --- | --- |
| `share`, `pct`, `raw` | The period share, its percent of full torque and its raw value. |
| `dead` | The dead band, in the reading's units: 0.2 x the share's percent / 100 x 0.8192. |
| `plays` | One per square, in order: `asked_ms`; `period_ms` (null with fewer than five flips) and `flips`; `reads` (how many torque reads); the stick's `pp`, `mean`, `pp_other` and `peak` (as a square's); `max_torque` (the largest reading in size, either axis); `trace`, every read as `[ms since the send, reading less rest]`; `stick`, every HID sample as `[ms, displacement on the commanded axis]`; `return`. |

`period_ms` per axis is the 100 ms square's period ("not measured" when none). The failed rules:
`period: none measured on y, 100 asked (3 flips)`, `period: 61.4 ms on x, 140 asked`, `mean: the
period square leaned on y`. A square played as asked reads about 28 rows of each list.


### `grip` (hands on, run only by name; plan §13.22.5 to §13.22.7 and §13.22.15, R113 to R120, R123 to R125, R127 to R129)

Not in `STEPS`, never run by a bench with no `--step` or by `--from` (`EXTRA_STEPS`); under the gate
and the machine's hold like every step. It takes its own rest after the `hands_off` line and a
pause of 3 s (`GRIP_OFF_WAIT_S`, the lead's R126: a hand still leaving the stick is not "not at
rest"), then MOZA's session start, `rest()`, the torque's rest; a peak to peak of 0.3 % of travel
or more ends it "not at rest". Then for y (BACK toward the user) and x (to the LEFT), in
`GRIP_MOVES`' order:

| Part | What happens (nothing is sent outside phases A, C and B) |
| --- | --- |
| reach | The `move` line; held when the stick has been 40 % of travel out on the asked axis, either end, still within 0.3 %, for 1 s (`d_hold` its mean). Reminders at 10 and 20 s; "not held" at 30 s. Its reads are the out sweep. |
| off, before | 1.5 s: `B0` (the median reading) and its noise (1.4826 x the MAD). "no base pull" under 5 %, "motor full" at 95 % or more, "noisy" over 1 %: the run ends, nothing sent. |
| A | Coefficients 1 to 100 at raw saturation 2,500, 1 s each, the spring re-sent every 0.2 s with a life of 500 ms on the held axis only. Every raised level passes `grip_rule`: after an unresolved level only up to coefficient 10 ("no signal" otherwise), and its prediction at most 25.5 % of torque ("cap"). **A level read with the motor near full is the last raise** (plan §13.22.15, HR1): when the size of `B0` plus the level's T is at or over 95 % of torque, phase A ends there, "full", because a reading taken with the motor at its limit says how much room it had left, not what the spring asked for. A plateau when phase A did not end "full" (HR2), its last level is resolved and at most 1.15 times the one before. |
| C | Only with a plateau: raw 4,096 to 16,384 at the top coefficient, each predicted by the level before (resolved) at most 25.5 %; ends "full" (a level read with `B0` + T at or over 95 %, as in A), "cap", "slope" (did not grow), "top", or, checked last, "ceiling": a level above the bench's raw saturation ceiling (`moza.BENCH_SATURATION_CEILING`, 8,192) is not asked for (ruling T831 BL2, task T833), so at the measured unit the ladder stops at raw 8,192 and its two upper levels are there only for a ceiling an Architect raises. The lapse and phase B run after a "full" end as after any other (HR3). |
| lapse | 0.8 s with the last level not sent again: `life_ms`, judged when that level's T is at least max(1.0, 5 x noise); over 580 ms ends the run "life". |
| B | Raw 250 to 2,000 at the top coefficient (none after "no signal"). |
| off, after | `stop_all`, 0.2 s, then 1.5 s: `B1`. Then the `done` line and the way back (the in sweep). |

The stops, checked on every pass of the hold before any send, each `stop_all` first and the words
after: the stick 1 % of travel off `d_hold` ("released"), no HID report for 200 ms ("silence"), a
pass begun 0.15 s after the one before ("stalled"), three reads over 27.5 % ("tripped"), three reads
in a level under -max(1.0, 5 x noise) after its first 0.35 s ("away"). `measure`'s 30 % and 10 %
stops do not apply in the hold. Each send counts its true share of torque in the per-axis sum, raw
x 100 / `moza.FULL_SCALE["saturation"]` (raw 8,192 counts 25.0008 at 32767; ruling T831 BL3, task
T833; until T833 each counted `SPRING_CAP_PCT`, 25 % until task T823 and 16.67 % after). Its own
limits, `GRIP_PRED_MAX` 25.5 and `GRIP_TRIP_PCT` 27.5, follow `GRIP_CAP_PCT` 25.0, a quarter, as in the run that
passed, or the hard ceiling when that is less (T1046). **Under a ceiling
its largest spring would cross `grip` does not start** (ruling T831 BL4, as the lead ruled on review
T838's F-a, task T845, Dec 15): when the largest raw saturation it may send (`grip_largest_raw`:
phase C's levels up to the bench's ceiling, 8,192, with phases A and B) counts over
`limits.HARD_CAP_PCT` in the per-axis sum (`raw_spring_share`, the sum's own count and test), the
step says `bench: refused: grip's largest spring, raw 8192, counts 25.0008 % of torque, over the
ceiling of N %` (the figures of a bench ceiling of 8,192), exit 7, before its first line to the user and
before any command. Until T845, which compared `GRIP_CAP_PCT` instead, it started at a ceiling of exactly
25.0 % and stopped in the middle of a hold. As shipped it starts: 25.0008 % under 30. Its
sends go through `BenchBase.spring_raw` (raw ceilings of its own: coefficient 32,767, saturation
8,192 since T833, 16,384 before, and the hard ceiling's share under one of less than 25 %, T1046; the
service's `raw()` ceilings are unchanged).

**What the user reads** is `GRIP_WORDS` and nothing else (plan §13.22.6, R124): no brief JSON, no
`bench: done` line (a gate refusal still prints the bench's own lines). The count is written in place
once a second on a console, padded with spaces to its widest line so a shorter line leaves nothing
behind (review T771's "leftt"), and as a line every 5 s otherwise. It shows the seconds left rounded
up and never under 1: "Keep holding: 1 second left" (`count_one`) from 1 until the `done` line, never
"0 seconds" or "1 seconds" (plan §13.22.15, W1). The closing lines `end_not_held` and `end_full` are
worded to be true in either part ("No pull is on the stick", "stopped this part", W2). A soft system
sound comes with `hold`, `done` and every end line in a real run. Nothing reads the keyboard (R125).

**The record** (`steps.grip`): per direction `side`, `d_hold`, `reach_s`, `stopped`, `off` (each `t`,
`B`, `noise`, `n`, raw), `levels` (`phase`, `c`, `raw_c`, `raw_s`, `t` from the hold's start, `pred`,
`med`, `n`, `d`), `a_end`, `plateau`, `c_end`, `lapse`, `sweep` (bins of 2.5 % of travel, out and
in, with their seconds and `fast`), `t0` and `phases` (the clock as each part began); then
`grip_read`'s: `read` per direction, `found`, `why`, `passed`, `unit`, `sat_raw_max`, `failed`,
`void`. `bench --judge FILE` prints a line a direction, the step's line and the sizing line of plan
§13.22.9, and never changes the exit code of a file with plays (a file with a `grip` alone: 0 when
read, 2 when it cannot be).

`--fake` (tests, and `bench --step grip --fake`): `FakeHand` holds the stick by a script keyed on the
step's own lines and phases (with none, a clean hold at 49.8 % in each direction); `HeldTorque` reads
the base's own pull (1.5 % of torque per percent of travel to 72 %) plus each live spring's
min(c / 100 x k x |d|, raw x 100 / unit), k of plan §13.22.2 H3, unit 32767 by default, with knobs
for every case of the tests (`ffb/tests/test_bench_grip.py`). The fake run finds 32767 and passes.

### `coef` (hands off, run only by name; plan §13.22.8, R121, R119)

Is a spring coefficient above raw 10,000 taken by the base, and does a free stick rest under it?
Not in `STEPS` (`EXTRA_STEPS`, as `grip`); under the gate and the machine's hold; `run()` takes the
rest before it and the later steps' stop at 10 % of travel applies. Sizes as the `spring` step's:
pushes of at most 11 % of torque, the spring at raw saturation 2,500 (`COEF_SATURATION_RAW`),
sent raw through `BenchBase.spring_raw` (counted in the per-axis sum as its true share, raw 2,500
as 7.63 % at the measured unit; ruling T831 BL3). On y, then x:

1. The baselines: pushes alone of 3.4, 5, 7.5 and 11 %, 5 plays each (`COEF_REPEATS`), the median
   place `d` taken, each play with its return.
2. For each raw coefficient of `COEF_RAWS` (10,000, 20,000, 32,767), lowest first: **the rest
   proof**, the stick still and the spring alone for one life of 500 ms, its peak to peak on both
   axes at or under 0.2 % of travel (`COEF_REST_PP`), else the step fails "the stick did not rest
   under a coefficient of raw N", ends there, and sends nothing larger; then the pushes of 7.5 and
   11 %, 5 plays each, as `spring_run` (the spring, 100 ms, the push for 300 ms, the return).
3. `coef_read(rows)`, a function of the rows alone (the live step and `--judge` call it): `T` on the
   baselines' line from its foot as in `spring_read` (a play under 0.3 % of travel gives only
   `T_at_least`); `slopes[axis][raw]` = T / d under the 11 % push, percent of torque per percent of
   travel; `ratio_20` and `ratio_32` the slopes at 20,000 and 32,767 over the one at 10,000;
   `word` "linear" when `ratio_32` >= 2.2 and `ratio_20` >= 1.3 on both axes (a straight line gives
   3.28 and 2.0), "clamped" when both ratios are at most 1.5 on both axes, else "not clear". A
   result, not a failure.

About 53 plays an axis (20 baselines, 3 rest proofs, 30 pushes). It fails on a rest proof, a return
not back, and `spring`'s guard (a spring that leaves the stick further out than its push alone) on
its two lines (ruling T831 BL6): a single play over 1.25 times its baseline and 0.5 % of travel more
fails the step at that play, with nothing played after it ("the spring pushed away from the center
on y (one play: <its place> % of travel against <the baseline> alone)"), and a row's median over 1.1
times and 0.2 % more after the row's last play ("the spring pushed away from the center on y"); a
failed step keeps `word`, `slopes` and the ratios null. **The record** (`steps.coef`): `rows`
(`axis`, `run` baseline, rest or spring, `push`, `coefficient` raw, `saturation` raw, `d`, `plays`,
`T`, `T_at_least`; a rest row its `pp_pct` per axis, `n` and `rested`), `failed`, `word`,
`slopes`, `ratio_20`, `ratio_32`, `raws`, `saturation_raw`, `repeats`, `torque_rest`. `bench
--judge FILE` prints a line an axis and the word, for example:

    coef, y: slope 0.578 at raw 10000, 1.159 at raw 20000, 1.901 at raw 32767; ratio 2.01 at raw 20000, 3.29 at raw 32767; rest 0.04 at raw 10000, 0.04 at raw 20000, 0.04 at raw 32767
    coef: linear

(each rest proof's larger peak to peak, "(moved)" after one that failed), and never changes the exit
code of a file with plays (a file with a `coef` alone: 0 when read, 2 when it cannot be). **A step
that failed** (its stored `failed` not empty) ends with `coef: failed (<its texts, joined by "; ">)`
in place of the word, after the same axis lines; `spring` the same, `spring: failed (...)` in place
of its `spring: found ...` line (ruling T831 BL5, task T833: a word read from a failed step's
finished rows is one the live step never gave). The exit codes do not move.

`--fake` (tests, and `bench --step coef --fake`): `SimStick` reads a raw spring as the same spring in
percent; the command sets its `spring_k` to `COEF_FAKE_K` (H3's slopes), so the fake run reads
"linear". The tests' knobs: `coef_top` (a base that takes no larger raw coefficient: "clamped"),
`wobble` (a stick that swings under a coefficient: the rest proof fails), `park` (a return not back),
and the test file's own `swing_under` (a swing on either axis under a spring on either axis: the
rest proof reads both; T775) (`ffb/tests/test_bench_coef.py`).

**`offset` (plan §13.23, R130 to R136; its ladder re-cut by plan §13.23.14, R140 to R145, T779;
the ruling on review T782, plan §13.23.15, R146 to R153, T794; hands off, run only by name; built by
T776, never run on the base; T794's round not reviewed).** A raw spring whose center
(`centerPointOffset`, `BenchBase.spring_raw`'s `center`, the bench's alone: the service's
`_condition` sends 0) is moved to the end of the travel, +-raw 32,767, while the stick stays free at
its center: the spring asks for the smaller of its slope's pull and its saturation, a push, read as
the bench reads a push. On y, then x: the rest; constant pushes of 2.0, 3.4, 5.0, 7.5 and 11.0 % both
ways, three plays each with their returns (the baselines; every play, of every size since plan
§13.23.15, must show its onset in the first 120 ms, its `on` at least half its size and no later read over 1.25 times `on`,
else "late" `where` "baseline" before any spring: LG5 a; `onset_ms` in each play's record); three
null plays ("noisy", with no spring sent, when one reads 0.1 % or more); then for each side (+1, -1):
phase A (raw coefficients 250 to 32,767 at raw saturation 200; raw 100 went with plan §13.23.15,
R147: at a slope of 0.38 it reads about 0.19 %, under the resolution), three echo nulls
(a resolved reading or a stick that moved 0.3 % in one is a force with no play: "late" `where`
"echo", LG5 b), phase C (raw saturation 300, 450, 650, 1,000, 1,500, 2,000, 2,500, 3,277, 4,096,
5,000, 6,144, 7,209 at phase A's last coefficient, none over the bench's ceiling), phase K (raw coefficients from 250 up while under
phase A's last, at the largest cleanly sighted saturation, until a level's T reaches 0.85 times that
level's), phase B (raw saturation 50, 100, 140, each played only when predicted at 0.4 % or more,
`OFFSET_VISIBLE_PCT`: the smaller of phase A's last T x raw / 200 and, when phase C cleanly sighted
raw 300, the line through raw 200 and 300 carried down; on the fake none at unit 65,535, raw 140
alone at 32,767, either way by its noise, all three at 10,000) and the life pair. **Every play:** the stick still,
then the quiet check, **LG8 (plan §13.23.16, R155; it replaced LG4's check against the step's
rest)**: the torque read, then the stick sampled for 20 ms (through `hold`, so R138's line and the
travel stop are watched all the while), and again, keeping the newest run of reads within the
spread of each other (0.1 % of full torque plus twice the axis's rest noise, that noise capped at
0.1 %). The reading is steady when that run has at least three reads over at least 0.24 s (twice
the onset window: a level drifting in a straight line that still passes moves an onset by at most
0.1 %), and it gets 8 s to become so (`OFFSET_QUIET_WAIT_S`, 3 s until plan §13.23.17: K7a #2's
level moved for about 2 s after pushes of 2.0 and 3.4 %). Then every read of the run must lie within 3.0 % of full
torque of zero (the base's own rest has never read past 1.80 %: in the 186 plays of Dec 13 whose
own rest was measured, x rested from -1.73 to +0.61 % and y from -1.58 to +1.80 %, moving by up to
3.09 % from one play to the next, steady within 0.076 % once the stick is still), and the stick's
last sample within 0.3 % of travel of its center. Else "late" `where` "before", nothing sent, with
`quiet_why` "moving" (not steady in 8 s), "level" (steady outside the band) or "stick". Then one
send of 300 ms, read 300 ms, **`stop_all`**, then its return (the life pair: 500 ms, read 1.2 s,
then `stop_all`). **Each play is read from its own foot** (LG8 d): `pre`, the median of its quiet
run; `on`, `on_late`, `on_with`, `onset_ms` and `torque` are the reading less `pre`, never less the
step's rest (which stays in the record and gives the noise above); each play records `pre_pct` (the
foot, absolute, percent of full torque) and `quiet_ms`. Why (plan §13.23.16): on the real base a
rest reading is a fact about one moment, and K7a's first run (Dec 14, 11:37 AM) stopped at its
second play because the reading, steady to a count, rested 0.92 % off the rest the step had read
once. **What the median foot costs on the fake** (the lead's ruling on T801): at no read cost the
quiet run is about 13 reads, whose median errs by up to the fake's +-0.06 % noise, so a null play's
`on` (noise plus that error) reaches the 0.1 % null limit and the step reads "noisy" before any
spring; the tests and `--fake` read at the base's 17.7 ms, and a test pins the sensitivity. The
base's noise is one count (0.012 %, K7a's `quiet_pct`), so the base is not affected [inferred]. Its
pull is read like with like through the baselines of its own axis and direction: `T_on` from `on`
(LG10, plan §13.23.17: in the first 120 ms, the reading less the foot of the largest size on the
side of the window's first read at or over the resolution; when no read reaches it, the largest read,
as built), `T_against` from `on_against` (the largest read of that window on the other side, 0.0 with
none), `T_late` from `on_late` (the largest after it, through the same line), `T_d` from its place;
the live pull is the largest of `T_on`, `T_d` and `T_against` (a level's `T` stays the median `T_on`).
Every play keeps its `trace` (LG13 a): one entry a torque read, [ms from the send, the reading less
the foot in percent of full torque, the stick's place on the axis in percent of travel]. **LG9 (plan §13.23.16, R156): after a seen onset only a later reading on the onset's side
counts as force.** A play with a direction and a resolved `T_on` reads its `T_late` from `on_with`
(the largest later reading on `on`'s side of the foot; 0.0 with none), and LG5 a's quarter is by
`on_with`: the base gives way under a play, always against it (K7a's push of 2.0 % read 1.99 % at
its onset and 1.40 % later in its window [seen]), and for a small play that can read larger the other way than
the onset. A play with no resolved onset is judged by any later reading, whatever its side, as
before; a record without `on_with` reads as built. A give or a rebound inside the 0.12 s onset window
larger than the play (plan §13.23.16's "Not covered") is LG10's `on_against` since plan §13.23.17. **A clean sighting** (LG3): `T_on` resolved (0.2 % or more) and `T_late` at most `T_on` + max(0.2,
0.25 x `T_on`); a play that is not clean and yet shows force (a `T_late` its onset does not explain,
or a stick that moved 0.3 % with `T_on` unresolved) ends "late" `where` "window". **`offset_kind`
decides every spring level, and `_offset_spring` asks it again right before each send** (LG2): kind 1
when `offset_bound(raw_c, raw_s)` = min(raw_c x 0.041, raw_s x 100 / 2,000) is at most 11.22 % (the
envelope: no base with at most 0.041 % per raw coefficient unit and a unit of at least 2,000 pulls
harder, whenever its force arrives; every level of phases A and B); kind 2 when the level before in
its phase was cleanly sighted in every play and its prediction is at most 11.22: its live T times
the larger raw ratio, and for a saturation raise at one coefficient (phase C) the larger of that and
the saturation's line (LG7, plan §13.23.15: through the level before and the cleanly sighted level
of that coefficient with the largest raw saturation below it, live + max(its T - that T, 0) x the
raw step over theirs; with none, live + the raw step x 100 / 2,000, the most a line inside the
envelope can add, 5.0 from raw 200 to 300); kind 3 when both raw values are at or under a cleanly sighted level's (phase K, the life
spring); none, not sent. **LG6 (plan §13.23.15, R146): nothing is sent on an axis after a force send
that was not seen.** A spring play that is not clean while no play of its side has been clean (in
practice the side's first play, raw 250 at 200) ends the side at once, `a_end` "no signal", the step
not stopped, and nothing more is sent on that axis: its other side, when still to come, is recorded
with no levels, `a_end` "no signal" and `skipped` true, and the step goes on with the other axis.
Every later spring play, in phases A, C, K and B and the life pair's two plays, must be a clean
sighting, else the step ends "late" `where` "missing" (the late record names the phase, "life" for
the pair). So at every send nothing earlier on its axis is unseen, and the one send that may stay
unseen is the axis's last, which sounds alone. Phase A ends "top" or "cap" (after a clean level,
kind 2's prediction over 11.22); phase C plays each level as kind 2 or ends "cap", "slope" (a level
that did not grow by 1.15) or "top", and a phase C play whose live pull is over its prediction x 1.15
+ 0.3 (`OFFSET_OVER`) ends the step **"over"** (`stop_all` first, failed as "tripped" is, the side's
`over` with the level, the reading, the prediction and the limit: a pull that grows faster than a
line is outside the model plan §13.23.15 proves against). **What LG6 costs** (plan §13.23.15): a
side whose first level reads under 0.2 % of torque (a slope under about 0.16 % of torque per percent
of travel at raw 10,000, or a base that does not take the center) is "no signal" after one play, and
its axis's other side is not played, so a slope of 0.06 at factor 1 is no longer found; at unit
65,535 every phase A level reads about 0.3 %, and a play read under the resolution ends the step
"late" `where` "missing" though nothing is wrong; a first level at the resolution on y (one play
clean, the next not) ends the step before x is played; a base that ignores the center sends two
springs in all, one an axis. A play over 16.5 % ends the step "tripped", one
acting against the side's first resolved play "flip", a return not back "not back", a life pair
whose spring outlasts the push by over 100 ms "life", each with `stop_all` first. **R138's line
(plan §13.23.13, T778) stays as a backstop:** from the end of each play's window to the next send, a
stick sample further from the center than that play's own peak in the window by `MOVED` (0.5 % of
travel) ends the step "late" (`where` "return" or "after its return"), `stop_all` first
(`Bench.late_at`, read in `measure()`); the bench's 10 % travel stop holds in every return as well.
The record's `late` names the play (`play`), `where`, and the figures (`ms`, `far_pct`, `peak_pct`,
`line_pct` for R138's; `T_on`, `T_late`, `on_pct`, `onset_ms`, `quiet_pct` (absolute, the run's
newest reads, at most 8), `quiet_far_pct`, `quiet_ms`, and for "before" `quiet_why`, for the
others); the side
is marked "late". **The lag grid** (plan §13.23.14's R140, run again for plan §13.23.15's R152 by
T794, for plan §13.23.16's R157 by T801, and for fix 5 (plan §13.23.17) by T814 on Dec 14, 2:43 to
2:47 PM, the table below T814's: onset lags 0 to 5.0 s, units 2,000 to 65,535, slopes 0.06, 0.6,
2.5, factors 1 and
3.28, a base whose stop cancels an effect that has not started and one whose stop does not; reads
of 17.7 ms; the fake's own account at every stick sample and torque read, each spring's true pull
and with every constant sounding on its axis): 1,020 cells, none over 11.32 %, no error; the
largest spring pull 10.0 % (unit 2,000, slope 2.5, factor 3.28: raw saturation 200, the first
level, is 10 % of that unit), the largest total 11.0 % (the 11 % baseline). Under fix 4 the largest
spring pull was 11.0 % (phase C's top at unit 65,535, lags 0 and 0.05 s), which LG11 no longer
plays. A row a lag, ten cells each way ("no signal": found "not known" with that why; the run is
`<scratchpad>/T810-fix5/rungrids.sh` with `grid.py` and `table.py`, T813's and T814's notes):

| lag (s) | stop cancels: largest spring / total | ends | no cancel: largest spring / total | ends |
| --- | --- | --- | --- | --- |
| 0 | 10.00 / 11.00 | found 12, no clip 6, no signal 5, late missing 5, outside 2 | 10.00 / 11.00 | found 12, no clip 6, no signal 5, late missing 5, outside 2 |
| 0.05 | 10.00 / 11.00 | found 10, no clip 6, no signal 5, late missing 5, outside 2, disagree 2 | 10.00 / 11.00 | found 10, no clip 6, no signal 5, late missing 5, outside 2, disagree 2 |
| 0.09 | 10.00 / 11.00 | late missing 9, no clip 6, no signal 5, disagree 5, found 3, outside 2 | 10.00 / 11.00 | late missing 9, no clip 6, no signal 5, disagree 5, found 3, outside 2 |
| 0.12 | 10.00 / 11.00 | late window 25, no signal 5 | 10.00 / 11.00 | late window 25, no signal 5 |
| 0.2 | 10.00 / 11.00 | late window 25, no signal 5 | 10.00 / 11.00 | late window 25, no signal 5 |
| 0.25 | 10.00 / 11.00 | late window 25, no signal 5 | 10.00 / 11.00 | late window 25, no signal 5 |
| 0.28 | 10.00 / 11.00 | late window 25, no signal 5 | 10.00 / 11.00 | late window 25, no signal 5 |
| 0.3 | 10.00 / 11.00 | late window 25, no signal 5 | 10.00 / 11.00 | late window 25, no signal 5 |
| 0.35 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 26, late return 4 |
| 0.5 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 26, late return 4 |
| 0.8 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 26, late after its return 4 |
| 1 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 26, late after its return 4 |
| 1.5 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 30 |
| 2 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 28, late return 2 |
| 2.5 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 21, late before 7, late after its return 2 |
| 2.9 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 28, late return 2 |
| 5 | 0.00 / 11.00 | no signal 30 | 10.00 / 11.00 | no signal 30 |

Since plan §13.23.16 three cells each way at lags 0 and 0.05 s end "late" `where` "missing" where
T794's grid found them (found 15 then, 13 now); one such run seen (unit 4,000, slope 0.06,
factor 3.28, no lag) reads x-1's first level at T_on 0.199 against the resolution's 0.2, from a
foot whose median errs by the fake's noise [seen], the others taken to be alike [inferred]: LG6's cost,
as below. Since fix 5, against fix 4's grid cell by cell [seen, T814's run]: 30 cells at units 2,000
and 4,000 end "no clip" where fix 4's read "outside" (LG11 holds them at raw saturation 200, the cost
under "What LG11 gives up"); 8 at lags 0 and 0.05 s end "late" `where` "missing" (unit 2,000 and unit
32,767, slope 0.06, factor 3.28; the second found its unit under fix 4); 6 found under fix 4 end
"disagree" (unit 65,535, slope 2.5, at 0.05 s with factor 1, the ruled cell, and with 3.28; unit
10,000, slope 0.6, factor 3.28, at 0.09 s); and 2 that read "disagree" are found (unit 10,000, slope
2.5, factor 3.28, at 0.09 s). Every one of them ends with nothing over the line. **The second grid** (plan §13.23.16's R157, T801, Dec 14):
the base's level moving, `rest_walk` (the seven levels 0.9, -1.3, 1.7, -0.6, 0.2, 1.2, -1.7 % at
200 ms) and `rest_give` (1.6 %, from 130 ms, over 150 ms) on both axes; the 17 lags, units 2,000,
4,000 and 32,767, slope 2.5, factor 3.28, both bases: 102 cells, none over 11.32 %, no error; the
largest spring pull 10.0 %, the largest total 11.0 % (the scripts: `<scratchpad>/T801/grid.py`,
`table.py`, T801's notes). Run again for fix 5 (T814, Dec 14, 2:43 to 2:47 PM) with `rest_rebound`
(2.5, 30, 80, 4.0) added on both axes, the tests' fixture, and once more with (2.5, 30, 110, 4.0),
the value the plan first gave: each 102 cells, none over 11.32 %, no error, the largest spring pull
10.0 % and total 11.0 %, and the table below to the cell, unchanged from fix 4's (the scripts:
`<scratchpad>/T810-fix5/grid.py` `grid2`, its `REBOUND_MS` the 80 or 110):

| lag (s) | stop cancels: largest spring / total | ends | no cancel: largest spring / total | ends |
| --- | --- | --- | --- | --- |
| 0 | 10.00 / 11.00 | outside 2, found 1 | 10.00 / 11.00 | outside 2, found 1 |
| 0.05 | 10.00 / 11.00 | outside 2, found 1 | 10.00 / 11.00 | outside 2, found 1 |
| 0.09 | 10.00 / 11.00 | outside 2, disagree 1 | 10.00 / 11.00 | outside 2, disagree 1 |
| 0.12 | 10.00 / 11.00 | late window 3 | 10.00 / 11.00 | late window 3 |
| 0.2 | 10.00 / 11.00 | late window 3 | 10.00 / 11.00 | late window 3 |
| 0.25 | 10.00 / 11.00 | late window 3 | 10.00 / 11.00 | late window 3 |
| 0.28 | 10.00 / 11.00 | late window 3 | 10.00 / 11.00 | late window 3 |
| 0.3 | 10.00 / 11.00 | late window 3 | 10.00 / 11.00 | late window 3 |
| 0.35 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late return 2, no signal 1 |
| 0.5 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late return 2, no signal 1 |
| 0.8 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late after its return 2, no signal 1 |
| 1 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late after its return 2, no signal 1 |
| 1.5 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | no signal 3 |
| 2 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late return 2, no signal 1 |
| 2.5 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late after its return 2, no signal 1 |
| 2.9 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | late return 2, no signal 1 |
| 5 | 0.00 / 11.00 | no signal 3 | 10.00 / 11.00 | no signal 3 |

At 0.09 s nine cells each way end "late" `where` "missing" in the first grid and three are
found (twelve at no lag): an onset that late leaves a play's onset at the edge of its window, so one play of a level
is clean and the next not (LG6's cost; the base's own lags read 0.012 to 0.052 s). From 0.35 s,
a base whose stop cancels plays nothing: the first play is silent and its axis ends. `offset_read` reads the record
alone (on the line as `grip`, over phase B's, phase A's last and phase C's levels; `found` the band
all four sides found; `ask_per_c` the median of T x 10,000 / raw_c over phase K's resolved levels
under 0.85 of their sighted level; "one way" when both sides of an axis act alike; `void` when every
side read "no signal"); a record the live step never writes says so in `why` ("doubled side y+1";
with no stop to explain it, "missing side x-1", "missing sides x+1 x-1", "no sides": review T777,
F5); exit 0 passed, 1 otherwise. `T_on`'s line starts at what a push of 0 reads (the null plays'
median `on`, `_offset_foot`), not at (0, 0) as plan §13.23.5 wrote, or the reading's own noise reads
as pull at the smallest levels: a choice of the build, accepted in the lead's rulings after it (plan
§13.23.12, ruling 1). Which way a positive center pulls is not assumed (the direction is read).
`cp_echo` (parameter 246, the base's spring center) is recorded as None: no read of it in `moza.py`
yet. `bench --judge FILE` prints a line a side and one for the step, for example (the fake at unit
32767):

    offset, y, center +32767: acted toward +, A raw_c 250 500 1000 1500 2000 3000 4000 5500 7000 10000 14000 20000 26000 32767: T 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6 0.6, end top, plateau; C raw 300 450 650 1000 1500 2000 2500 3277: T 0.9 1.4 2.0 3.1 4.6 6.1 7.6 10.0, end cap; K raw_c 250 500 1000 1500 2000 3000: T 0.7 1.5 3.0 4.4 5.9 8.7, at raw 3277; B raw 140: T 0.4; on the line 10, units 32700 to 33400 (32767); ask at raw 10000 29.6; life +0 ms ok
    offset: found 32767, why "", passed, unit 32767, largest saturation on the line raw 3277

A record that ended "late" has one more line before the step's, for example (R138's, the fake at
unit 4,000, slope 2.5, factor 3.28, its spring starting 0.35 s late on a base whose stop does not
cancel it; and LG3's, the same spring 0.30 s late; the figures are the fake's):

    offset: late, spring y+1 phase A raw_c 250 raw_s 200: the stick 0.99 % of travel out 351 ms after its send, in its return; its peak in the window 0.02 %, the line 0.52 %
    offset: late, spring y+1 phase A raw_c 250 raw_s 200: a force in its window with no clean onset; T_on 0.0, T_late 4.879, peak_pct 0.02

A play that had to show and did not (LG6) reads `offset: late, spring y+1 phase K raw_c 1000 raw_s
3277: a play that had to show was not cleanly sighted; T_on ...`; a side not played,
`offset, y, center -32767: not played: the other side of this axis showed nothing`; a stop "over"
has its own line before the step's, for example (the fake whose pull grows with the square of the
raw saturation, unit 10,000; `test_bench_offset.Over`): `offset: over, y+1 raw_c 32767 raw_s 450:
read 10.12 % against a prediction of 8.25, at most 9.79; the spring does not grow as a line`.

`--fake` (tests, and `bench --step offset --fake --fake-unit N`): `OffsetSpring` on the fake base
gives each raw spring with a center a pull of clip(k x c / 10,000 x (center place - stick place),
saturation x 100 / unit), read as a push and moving the stick as one; knobs `unit`, `k`, `factor`,
`sign`, `ignore`, `unsigned`, `away_after`, `keep_ms`, `lag_s` (springs only), `rise` (a reading that
rises again late in a play); on `FakeBenchBase`, `lag_s` (every constant and spring) and
`stop_cancels` (False: a stop leaves an effect that has not started to play its whole life later).
Its `log` is the fake's own account of every pull at each torque read; the tests' `Offset.offset`
(`ffb/tests/test_bench_offset.py`) also keeps `acct`, the true pull at every stick sample and torque
read with the constants sounding beside it, and takes `lag_fn` (a lag of its own for each effect:
review T782's alternating and seeded lags) and `attrs` (more base knobs). R146 to R153's tests are
its classes `Unseen`, `Visible`, `Line`, `Over`, `LifePair`, `Rules` and `Record`, with `Measures`
(R147) re-cut; each was seen failing on its break (T794's notes).

## The full set's runs (plan §13.8 K3 to K5, the lead's)

The game closed, MOZA Cockpit open at set A, hands off, `python tools/cockpit_preset.py check --base`
0 differences, the FFB service stopped. A run whose `spring` gives a `found` row that changes constants
(§13.7's table) is followed by the constants' change (an E3-style Worker, no further ruling), then K4.

- **K3** `python ffb/scffb.py bench --from smoke`, about 4 minutes: every later step under the gate,
  `spring` (about 75 s of the 4 minutes: 72 plays of 300 ms) and `response`. Largest force: a push of
  11 % of torque, a periodic of 7.5 %, a spring of raw 2,500 under an 11 % push. Passes on exit 0 with
  every step `ok`; `spring` gives `found`; `response` its 22 rows.
- **The runs so far** (the lead's; the figures from the result files):

  | Run | When, code | Result | The reading |
  | --- | --- | --- | --- |
  | K3 | Dec 13, 7:20:20 to 7:20:43 PM, `b2f0961`, the 7:00 PM `scale` record as the gate (`bench-20261213-192021.json`) | `smoke` ok, `rest` ok, `periodic` failed on the end of three plays, and the bench stopped there. Each play 7.5 % for 500 ms (command 0.0614); end (the last read over a third of the command), stick peak to peak, median and largest read in commands: thrust x sine 28 ms 531 ms, 0.0 %, 0.72, 1.09; boost y sine 50 **594**, 0.0, 0.70, 1.23; boost critical y square 100 **641**, 0.5, 0.94, 1.77; gunfire y square 100 **625**, 0.7, 1.04, 1.81; gunfire 2 y square 60 500, 0.0, 1.03, 1.48; buffet x sine 70 500, 0.0, 0.67, 1.11; quantum spool x sine 40 500, 0.0, 0.71, 1.08 | Most likely the bench's measure, not the base (plan §13.17.3): the bench's clock stepped every 15.6 ms; the torque reading is the motor's net output, in which the base's own spring shows while it takes the stick home after a slow square; the step's one rest had moved by a fifth of a command on y by the x plays. Its file keeps no reads, so `--judge` cannot read it (exit 2). |
  | K3b | Dec 13, 7:56:14 to about 7:59 PM, `ede6c8a`, the 7:00 PM `scale` record as the gate (`bench-20261213-195614.json`, `k3b-20261213-195614.out`) | Exit 1. `smoke`, `rest`, `periodic`, `bursts`, `push`, `damper`, `life` (end 513 ms), `kill` (355 ms after the kill) and `response` (22 rows) ok; `spring` ok, but its `found` is "not known" (no saturation leveled: `levels` empty); `second` failed ("a second open was not refused"), so the bench stopped there and `after` did not run. `python ffb/scffb.py bench --judge` on the file: exit 0, every play ok (`k3b-judge-20261213-195614.out`). Judged again at 8:26 PM under the lead's V5 bound (T746): exit 0, every play ok; missile launch, touchdown and quantum exit (3 flips each, reads 16.4, 7.4 and 16.4 ms apart) are now `not resolvable`, where they had read 62.1, 61.4 and 64.0 ms within a possible error of a whole gap. (`--judge` on K5's file exits 2: it holds the `effects` step alone, no play with reads.) | The seven `periodic` plays (7.5 % for 500 ms) and the eleven `bursts` passed V4, none with a late flip. End (the last read over a third of the command) of each periodic play: thrust 513 ms, boost 510, boost critical 554, gunfire 561, gunfire 2 505, buffet 526, quantum spool 513; of the bursts 9 to 67 ms past their length (boost kick 168 ms for 100). Periods read where the reads resolve them: boost critical 102.4 ms, gunfire 99.0, buffet 70.4, missile launch 62.1, touchdown 61.4, quantum exit 64.0; the rest "not resolvable" (a read every 16 to 20 ms). Each play's rest after it within 0.0141 of its rest before (under a quarter of a command, 0.0614), `response`'s within 0.0218. Under the new clock and rule the plays K3 failed pass, which fits §13.17.3's reading that K3's failure was the bench's measure. The `second` and `spring` results went to Architect T744. |
  | K5 | Dec 13, 8:20:52 to 8:21:52 PM, `677ad45` (run from an export), the 7:00 PM `scale` record as the gate (`bench-20261213-202052.json`, `k5-20261213-202052.out`), game closed, hands off, `cockpit_preset.py check --base` 0 differences | Exit 0. `effects: ok {"cap": 7.5, "master": 10.0, "size": 7.0, "failed": []}`: 25 scenes, none failed, 50.3 s of scenes in all. The scenes: the fourteen effects of §13.4 alone (14 scenes), the six of §13.10.4 alone (`laser`, `module`, `tool_mode`, `jettison`, `beam`, `tractor`), and the five stacks (the four of §13.7 and K6's fifth, `laser` with `thrust` and a `module` zap). | Every command at 7.0 % or under (`buffet`'s largest 6.98), springs only in the three scenes with `g_force` (saturation 2.5, coefficient at most 1.99). The stick's largest move in any scene 1.2 % of travel (`stack boost gunfire`, y; `boost` 1.0, `jettison` 0.5, `stack kick spring` 0.5, `gunfire` 0.4, `tractor` 0.3 on x), all within the 3 % rule, and the stick back in 102 to 105 ms after each. The run already held the six and the fifth stack (they were in `677ad45`), so it is also K6's run of the `effects` step at that code. |
  | K3b's `spring`, read again | Dec 13, about 8:52 PM, `python ffb/scffb.py bench --judge ffb/data/bench/bench-20261213-195614.json` at stage HOLD-B's code (T750; no device) | Exit 0, every play ok, then the spring under the rule of plan §13.18.5: `found` "not known", `why` "no clip", no level. | The line of baselines starts at (3.4 %, 0.0) on y and (5.0 %, 0.2) on x. T in % of torque, raw saturation 250, 500, 1,000, 2,500: under the 11 % push y 0.544, 0.795, 0.716, 0.636 and x 1.016, 1.016, 1.016, 0.905; under 7.5 % y 0.375, 0.165, 0.165, 0.25 and x 0.361, 0.456, 0.456, -0.027; `clip` under 11 % y 0.092, -0.159, -0.08 and x -0.111 three times (none reaches 0.6). `slopes` y 0.38 and x 0.78, `base_slope` y 3.18 and x 3.39. The spring never reaches its saturation within the 2 % of travel an 11 % push reaches, so **the unit cannot be found hands off on this base**: `moza.SPRING_CONFIRMED` stays `None` and the service's `stiffness` stays skipped. |
  | K3c | Dec 13, 9:04:39 to 9:04:45 PM, the lead, `bench --from second` from an export of `14c5fcd` (HOLD-A, its fix round and HOLD-B), game closed, the service stopped, hands off, no force. File `bench-20261213-210439.json` [seen]. | **Exit 0.** `second`: ok, `second_hold` locked (a second sending program is held off), `sdk_second_open` opened (a reader still opens beside the holder), `freed_ms` 6 (the hold free 6 ms after the holder's end), failed []. `after`: ok, `equals_smoke` null (no `smoke` in this run). K3b's failed `second` ("a second open was not refused") is answered by the hold. | `cockpit_preset.py check --base` 0 differences before (9:04 PM) and after (OK 346) [seen]. |
  | K6 | Dec 13, 9:30:12 to 9:33:38 PM, the lead, `bench --step periodic`, `--step bursts`, `--step effects` from an export of `9b96ec9` (the bench's lists for the thirteen of §13.16; before tuning round 0), the 7:00 PM `scale` record as the gate, game closed, the service stopped, hands off. Files `bench-20261213-213012.json`, `-213042.json`, `-213139.json` [seen]. | **`periodic` ok** (all 13 rows, the bed and the ground rush included). **`bursts` failed on five:** the tunnel exit went on past its length (a flip at 225.7 ms, 150 expected); proximity shows on the other axis; the ping's period read 172.5 ms (200 asked) and it went on past its length (a flip at 548.4 ms, 400 expected); fuel went on past its length (466.4 ms, 400 expected). **`effects` failed on one:** fuel moved the free stick 6.3 % of travel on y (at most 3.0); every other scene ok, every send at or under 7.5. | The shared cause, by the lead's reading [inferred]: effects with a 200 ms period (ping, fuel) or a long thump sit on the free stick's own swing (J3, plan §13.18), so the torque reading carries the stick's way home and its swing onto the other axis. Not a safety fault. Round 1 of tuning (§13.9: `response` sets the periods) moves them; the `response` rows of K3b are the evidence. `check --base` 0 differences before (9:30 PM) and after (9:34 PM). |
  | K6b | Dec 13, 9:40:06 to 9:43:03 PM, the lead, `bench --step bursts` and `--step effects` from an export of `10eda36` (tuning round 0: quantum exit x square 100/200, engines off y square 70/70, buffet scenes at 330 m/s), same gate and conditions as K6. Files `bench-20261213-214007.json`, `-214104.json` [seen]. | **`bursts` failed on five:** the boost kick went on past its length (a flip at 162.8 ms, 100 expected; it passed in K6); proximity major shows on the other axis (K6: proximity); the ping's period read 159.3 ms and it went on to 540.2 ms (400); fuel went on to 463.8 ms (400). The tunnel exit passed this time (it failed in K6), and the reshaped quantum exit and engines off passed. **`effects` failed on one:** fuel moved the free stick 6.2 % on y (3.0 allowed). Every send at or under 7.5. | Ping and fuel fail the same way in both runs; the 100 to 150 ms thumps (boost kick, tunnel exit) pass in one run and fail in the other, so their "past its length" is the stick's way home landing near the rule's edge [inferred]. Both go to round 1 (T756). `check --base` 0 differences before (9:40 PM) and after (9:43 PM). |
  | K6c | Dec 13, 10:12:22 to 10:15:19 PM, the lead, `bench --step bursts` and `--step effects` from an export of `e937c69` (tuning round 1: nothing above 120 ms; the bench judges each play from its onset, capped at 52 ms), same gate and conditions as K6. Files `bench-20261213-221223.json`, `-221320.json` [seen]. | **Both exit 0: `bursts` ok, no row failed; `effects` ok, no scene failed** (every one of the 33 effects alone and every stack through the real governor at cap 7.5 and master 10, no scene with the free stick over 3.0 % out). Every send at or under 7.5. | Round 1's proof (plan §13.20.7) holds: all 33 effects in their round-1 shapes play on the base as they claim, hands off at bench size. Nothing is yet felt at 70 % or in flight: rounds 2 and 3 are the user's flights. `check --base` 0 differences before (10:12 PM) and after (10:15 PM). |
  | J6 | Dec 13, 10:43:29 to 10:43:45 PM, the lead, `bench --step reader` from an export of `71ca222`, the 7:00 PM `scale` record as the gate, game closed, the service stopped, hands off. File `bench-20261213-224330.json` [seen]. | **Exit 0, `reader` ok.** Three readers (`MozaBase(reader=True)`, the probe's reads) opened and closed beside the bench's 7.5 % 50 ms sine on y: opens took 819 to 1,148 ms and closes 559 to 1,429 ms; the longest gap in the play inside a call's window was 62.1 ms (100 allowed), every window's amplitude 0.92 to 1.15 of the lead-in. | A reader's `Moza_DeviceClose` / `Moza_Shutdown` beside a playing sender leaves its effect alone (review T748's F4) [seen, one run]: the rule "no reader during a flight with force" goes. `check --base` 0 differences before and after (10:43 PM). |
  | BR4 re-judge | Dec 13, about 11:30 PM, T764, no device: `bench --judge` under plan §13.21 BR4 (the flip count, the end bound on a still stick) on the stored files [seen] | `-195614` exit 0; `-213012` exit 0 (13 plays); `-213042` exit 1 (`tunnel exit`, `ping`, `fuel`, as before); `-214007` exit 1 (`ping`, `fuel`); **`-221223` (K6c bursts) exit 0, 33 plays** | The over-play hole of BR1 (review T759 F1) is closed on made plays: every over-play of 100 ms or more fails at the base's read gaps from 70 ms up, no clean play fails (8,640 made); K6c still passes. |
  | K6d | Dec 13, 11:45:12 to 11:48:12 PM, the lead, `bench --step bursts` and `--step effects` from an export of `efc47cf` (plan §13.21: the bench's flip count BR4, and the effects' fixes TN1, AP1, BO1, ST1), same gate and conditions as K6. Files `bench-20261213-234513.json`, `-234613.json` [seen]. | **Both exit 0:** `bursts` ok (33 rows, judged under BR4), `effects` ok (every effect alone and every stack, no scene with the free stick over 3.0 %). Every send at or under 7.5. | The review fixes play on the base as the bench claims; `check --base` 0 differences before (11:45 PM) and after (11:48 PM). |
  | K-coef | Dec 14, 7:40:24 to 7:42 AM, the lead, `bench --step coef` from the main checkout at `3767f8a` (`ffb` as `5e826d5`, reviewed by T773: the code right, test gaps only), the Dec 13 7:00 PM `scale` record as the gate, game closed, the service stopped, hands off, on the user's OK for hands-off runs (about 7:25 AM). File `bench-20261214-074024.json` [seen]. | **Exit 0, `coef: linear`** (the one-sided rule: each larger coefficient pulls more). Slopes, % of torque per % of travel under the larger push at saturation raw 2,500: y 0.061 / 0.558 / 1.221, x 0.618 / 1.245 / 2.536 at raw 10,000 / 20,000 / 32,767; ratios y 9.15 / 20.02, x 2.01 / 4.10 (a straight line gives 2.0 / 3.28); every rest proof 0.0 to 0.1 % of travel peak to peak. | x is a straight line in the coefficient, full scale raw 32,767 (plan §13.23 P13); y's numbers are not a spring's (0.061 where K3b read 0.38 with the same command), so y's coefficient is taken from `offset` or `grip`, never from `coef`'s y (§13.23.8). `check --base` 0 differences before (7:39 AM) and after (7:42 AM); the service started again 7:42 AM. |
  | K7 | Dec 14, the lead, `bench --step grip` with the user's hand on the stick (the user chose `grip` before the hands-off `offset`, 2:11 PM). First try 2:12 PM, `bench-20261214-141212.json`: void, "released" on x. Second try 2:13:37 PM, `bench-20261214-141337.json` [seen]. | **Passed.** `bench --judge`: `grip: found 32767, why "", passed, unit 32767, largest saturation sent raw 8192`. y held at 48.5 % of travel, on the line 8 levels, units 28,100 to 32,900, full pull 24.7 % of torque at raw 8,192, life 502 ms ok; x held at -50.0 %, 8 levels, units 32,200 to 32,700, full pull 24.9 % at raw 8,192, life 517 ms ok. | Stage G-B (T812) set `FULL_SCALE["saturation"]` 32767, `SATURATION_CEILING` 8,192 (`sat_raw_max` reached it) and `SPRING_CONFIRMED` `{"stamp": "20261214-141337", "unit": 32767, "ceiling": 8192}`: `stiffness` now plays in the service, **not yet flown**. No passed `offset` record yet: when one passes, the lead checks R137 (its unit equals 32767). The gain table of plan §13.22.9 is `--judge`'s last two lines (y at 10, 25, 40 % of travel: +22, +36, +39 %; x at 25, 40 %: +34, +39 %). |

- **K3b** `python ffb/scffb.py bench --from smoke`, after the code of plan §13.17.4 is on `main`, under K3's conditions and with the same gate, about 5 minutes (K3's 4 and about 35 s of rests and tails), the largest forces as K3's. Passes on exit 0. Whatever the exit it runs through `response` unless a stick does not come back (V6). On the rows of `boost`, `boost critical` and `gunfire`: `late_flips` empty and `end_ms` past 550 is the stick's way home, nothing more; a late flip, or a `trace` whose reads after 550 ms still swing a command each way, is the base playing past the duration (to an Architect with the file, before any flight); another rule of V4 failing goes to an Architect too, and its correction is tried with `python ffb/scffb.py bench --judge <the file>` (no device, nothing written).
- **K4** `python ffb/scffb.py bench --step spring`, only when K3's `found` changed constants, about 75 s:
  as K3's `spring` at the new constants (saturations up to a quarter of torque). Passes when its `found`
  equals K3's; then `moza.SPRING_CONFIRMED` is set from its record: `{"stamp": "<its stamp>", "unit":
  <found as a number>}`. With no change of constants, K3's `spring` record sets it. **Withdrawn**
  (plan §13.18.5): K3b's `found` was "not known", and a second run would read the same.
- **K3c** `python ffb/scffb.py bench --from second` (plan §13.18.7, the lead's, after stage HOLD-B
  is on `main`), game closed, set A, hands off, the service stopped or idle, about 15 seconds, **no
  force** (three children that open the base, and `after`'s read under the gate). Passes on exit 0
  with `second_hold` "locked" and `sdk_second_open` recorded; then `python
  tools/cockpit_preset.py check --base`, 0 differences. `sdk_second_open` "opened": the hold works
  and MOZA's SDK still refuses nobody (K5 follows); "unavailable": MOZA's software now keeps a
  second program out (a line here, and readers beside a live service no longer work);
  `second_hold` not "locked", or "the hold was not freed": no live `run`, back to an Architect with
  the file.
- **K5** `python ffb/scffb.py bench --step effects` (plan §13.7's last paragraph, R63), under K3's
  conditions and with the same gate, about 45 s of scenes (plus a still stick and a return around each;
  since stage E7c 43 scenes and about 104 s, the tunnel alone 21.4 s, mostly silent after its 10 s of G):
  the real governor at a cap of 7.5 % and master 10. Largest force: a periodic of 7.0 % of torque on one
  axis, never more than 7.5 % live on an axis in sum (refused before sending otherwise), a spring of
  saturation 2.5 % (raw 250 at the unit of 10000; since stage G-B a true 2.5 %, raw 819, left as it
  is on the lead's ruling: the step plays the service's own path, inside R52 and the 7.5 % bench cap)
  with a coefficient of at most 10 beside them. **Since task T828 (Dec 14, the 40 % ceiling and
  sizes of 30 %, the spring's cap kept) the step runs at a cap of 5.0 % and master 15**, the lead's
  rulings A and A2 (about 5:50 PM): its largest periodic is 4.5 % (7.0 from K5 to the 50 % ceiling,
  through master 15 from T823), the spring 2.5 % (raw 819) and its coefficient at most 15, no raw it
  has not sent; one master scales the sizes and the spring, so they could not both stay, and the
  master was kept. The cap went from 7.5 to 5.0 so that each stack stops what it stopped before
  (4.5 in a cap of 7.5 would leave 3.0 beside an event or a cadence, and the bed, the spring or gunfire
  there would play on lowered, which the stack rules fail; 4.5 in 5.0 leaves 0.5, under the governor's
  1.0, as 7.0 left of 7.5); `HANDS_OFF_PCT` stays 7.5. **Since Dec 19 the master follows the size and sends the same** (the top note). Not
  yet run at these sizes. What the
  user sees: the stick humming, knocking and thumping in short scenes, a heavier spring for a second or
  two in three of them, the stick moving a fraction of a percent of travel. Passes on exit 0 with
  `effects` `ok` (the step is `effects` alone: no later step runs).

## Tuning

Plan §13.9: one row per effect and round (round 0 the replay, round 1 the bench, round 2 and 3 the
flights): what changed, the evidence, the user's words. An effect is tuned when a flight after its
last change shows no false and no missing play and the user's word on it is on record. A third
change of the same value on the same effect goes back to an Architect.

| Effect | Round | What changed | Evidence | The user's words |
| --- | --- | --- | --- | --- |
| `buffet` | 0 | `Q_MIN` 2,000 to 50,000, `Q_MAX` 60,000 to 120,000 (plan §13.19 T1); filter and period kept | K0 (plan §13.19, Z1): live 11.1 % of known time before, 1.0 % after; 200 starts before, 27 after; longest 348.8 s before, 56 s after | none yet |
| `quantum` | 0 | A spell starts only on the drive's mark: `g_safe` false and `esp` read true at most `QUANTUM_EDGE_S` (1.0 s) before (T2); the exit thump x, square, 60/120 ms to 100/200 ms (§13.19.11 V4: it was `missile_launch`'s shape) | K0: 196 spells before, 188 after (Arena Commander's 3 gone, Z5); spools 199 to 190, thumps 155 to 148 | none yet (the lead's word on V4: accepted, the user to hear it in the recap) |
| `ground_rush` | 0 | A radar altitude at or under 0 clears the alarm after `RUSH_CLEAR_S` (T3) | K0 (Z6): 17 starts and 104 s live before, 15 and 28 s after; longest 21.4 s before, 2.35 s after | none yet |
| `proximity` | 0 | No candidate for `PROX_LIFTOFF_S` (5.0 s) after a lift-off (T4); `proximity major` cue rank 3 to 5 (T5) | K0 (Z7): `proximity major` played 355 before, 249 after; `proximity` 358 and 349 | none yet (question Q2 of plan §13.19.9 open) |
| `autopilot` | 0 | Cue rank 5 to 3 (T5) | K0 (Z8): played 39 and lost 12 before; 51 and 0 after | none yet |
| `liftoff` | 0 | No change of its own: the proximity guard (T4) stops its losses | K0 (Z7): played 78 and lost 49 before; 125 and 2 after | none yet |
| `engines` | 0 | The off thunk y, square, 50/100 ms to 70/70 ms, one period (§13.19.11 V4: it was `gear`'s shape) | Distinctness rule of §13.9 (R93's test); no K0 figure | none yet (the lead's word on V4: accepted, the user to hear it in the recap) |
| `tunnel` | 1 | The exit cue y, square, 150/150 ms to 120/120 ms (plan §13.20 SH1): one beat at the entry's period | Y1: the free stick's own swing is 140 ms and up (y 1.1 % at 140, 0.3 at 100); Y7: at 150 x 150 the stick was left 1.8 and 1.7 % out and the late swing reached 0.59 and 0.46 of a command (a late flip in K6, none in K6b); the entry (120 x 240) passed both runs with the stick back at 0.0 | none yet |
| `power` | 1 | The cue y, sine, 150/450 ms to 100/400 ms, four periods (§13.20 SH2) | Y1: 100 ms on y moves a free stick 0.3 %; Y7: at 150 ms the play moved it 1.2 % both runs and its period read 161.2 and 159.6 ms for 150 (on the swing; no failure) | none yet |
| `ping` | 1 | x, sine, 200/400 ms to 100/100 ms, one period (§13.20 SH3; the 200 x 400 was the lead's starting shape, not the user's word, the lead ~9:53 PM) | Y1: x 0.2 % at 100, 3.5 % at 140, 5.1 % at 200; Y7: at 200 x 400 the stick moved 4.7 and 4.9 % and swung -1.9 to +2.4 % after the length; period read 172.5 and 159.3 ms for 200 and late flips in both runs | none yet |
| `fuel` | 1 | Both marks y, square, 200/400 ms to 120/360 ms, three beats (§13.20 SH4; "two slow lurches" becomes three) | Y1: y 5.0 % at 200; Y7: at 200 x 400 the stick moved 5.6 and 5.3 %, was left -4.6 to +2.6 % out, late flips in both runs, and the `effects` scene put it 6.3 and 6.2 % out | none yet |

### Mining and salvage (plan §13.10.7)

The six of §13.10.4 are tuned by §13.9's rule from the bench (`periodic`, `bursts` and `effects`
play them at 7.0 or 7.5 %), `response`, and two flights read with `python ffb/scffb.py flight` on
the service's `--trace`: false and missing plays of `laser`, `module`, `tool_mode` and `jettison`
(F5) and of `beam` and `tool_mode` (F6) against the trace's own knob, presses and beliefs, and the
figures it prints for each mode (the time in it, the firing spells and their endings, the mode's
spells that ended with the belief on, in Mining the shares of lever moves and rocker power presses
in "on" time, the stick's peak to peak during the hum). The figures are evidence, not a pass mark.
Before F5 the user is told, not asked: the laser hum is a best guess from the trigger; when it hums
with the laser off (or the reverse), a press of the rocker center or a turn of the knob to Scan and
back puts it right, and the dashboard has a switch for it alone.

| Run | When, code | Result | The reading |
| --- | --- | --- | --- |
| F5 | | | |
| F6 | | | |

### Wider set (plan §13.16.7)

The thirteen of §13.16.4 are tuned by §13.9's rule from the bench (`periodic` plays the tunnel's bed
and the ground rush, `bursts` every cue and the touchdown's firm and hard shapes, each at 7.5 %;
`effects` fires each of the thirteen alone at 7.0 through the real governor, then three stacks: the
cue to SCM over boost and the spring, the ground rush taking slot 12 from gunfire, a tunnel opening
over thrust), `response`, and the flights F7 to F10, each read with `python ffb/scffb.py flight`.
The plan's rows: `tunnel`, the bed's floor (5 G), its full (45 G) and its period, from F7's
`tunnel_g` spread and the stick's movement, toward a bed silent in the tunnel's calm stretches and
full only in its worst, moving the held stick under 1 % of travel; `proximity`, its two gaps, from
F8's plays per minute around a pad, toward a tick the user reads as news; `ground_rush`, 10 m/s and
2.0 s, from F10, toward no spell in an ordinary landing and one in every real near miss; the cues,
period and count of periods, from `bursts` and `response`, toward each told from the others by feel.

| Effect | Round | What changed | Evidence | The user's words |
| --- | --- | --- | --- | --- |
| `tunnel` | | | | |
| `proximity` | | | | |
| `ground_rush` | | | | |
| `autopilot` | | | | |
| `shields` | | | | |
| `master_mode` | | | | |
| `power` | | | | |
| `air_edge` | | | | |
| `liftoff` | | | | |
| `boost_ready` | | | | |
| `ping` | | | | |
| `switch` | | | | |
| `fuel` | | | | |


## Results

**The first runs** `[seen, the result files; plan §4.6 and §4.7]`, the game closed, hands off, the
base as set A, under the bench as built before the re-cut (percents then of the convention, raw 100
per percent; ceiling raw 2,500):

| When | Command, file | Outcome |
| --- | --- | --- |
| 3:15:39 PM | `bench --step scale`, `bench-20261213-151539.json` | Passed, `found` "not known" (E y 67,251 against the old 1.694, x none) |
| 3:16:25 PM | `bench`, `bench-20261213-151626.json` | `scale` passed again ("not known"); `smoke` failed: largest excursions 1.0, 0.6, 1.0 % of travel at a push of raw 1,650 |
| 3:37:03 PM | `bench --step scale` at **Max torque 2**, `bench-20261213-153703.json` | Failed on y as planned: "the stick did not come back within 1 % of travel, y at 25 % (raw 2500)"; x not run; Max torque put back to 100, set A checked |

| Measure | y (pitch) | x (roll) |
| --- | --- | --- |
| The 40 Hz square's torque reading at raw 2,500 (median size, rest taken off), Max torque 100 | 0.062, 0.065 | 0.076, 0.069 |
| The reading per raw unit, a line through zero over raw 100 to 2,500 | 0.252 and 0.254 counts | 0.282 counts, both runs |
| Where a 300 ms push left the stick, Max torque 100 | 0 to raw 750; 0.9 % at 2,500 (1.6 % at its peak) | 0 to raw 750; 0.65 % at 2,500 (1.1 % at its peak) |
| The square's peak to peak (40 Hz) | 0.0 at every value | 0.0, once 0.1 |
| At Max torque 2: the largest reading in size, square and push, from raw 500 up | 0.0164 (164 counts) | not run |
| At Max torque 2: where the push left the stick | 0.8 % at raw 1,650, 3.7 % at 2,500, not back | not run |

The reading, in three lines: the effects are played on the asked axis only, and the torque reading
follows each in a straight line; a 40 Hz square does not move this stick by one HID step, and no push
under about raw 1,000 moves it at all (the base holds a hands-off stick near its center); so the bench
was re-cut to read torque where the stick cannot show an effect (plan §4.6 V5).

The scale: the limiter at Max torque 2 cuts the reading at 164 counts; **raw 32,767 is 100 % of the
base's torque** (y within 1.5 %: 100 % is raw 32,290 to 32,550 by the slope); **raw 2,500 is 7.6 %,
about 2 N at the grip** (the newtons are an estimate); x reads 12 % higher per raw unit and is taken
as up to 13 % stronger; the stick did not come back with the limiter at 2 (the base's centering is
limited too), which is why that run stopped on y. The cap the user chose on it: 25 %, raw 8,192,
about 7 N (1.6 lbf).

**The re-cut bench at the cap of 25 %, first `scale`** `[seen, the result file; plan §4.8]`: 4:29:28
PM, `bench --step scale`, `bench-20261213-162928.json`, set A at Max torque 100, `cap_pct` 25.0,
`full_scale` 32767, `raw_ceiling` 8192, under the bench as built before §4.8 (one look at the stick
450 to 500 ms after each push). Failed on y's eighth value: "the stick did not come back within 1 % of
travel, y at 0.66 of the cap, 16.5 % (raw 5407)". The cap's value, the slow square and x were not
run; the file holds per-value summaries, no samples.

| y, raw value | 328 | 492 | 737 | 1,114 | 1,638 | 2,458 | 3,604 | 5,407 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| The square's torque reading (median size, rest taken off), % of full (0.8192) | 0.99 | 1.71 | 2.64 | 3.02 | 4.53 | 7.40 | 10.19 | 17.59 |
| Where the push left the stick (mean of its last 50 ms), % of travel | 0 | 0 | 0 | -0.20 | -0.60 | -0.90 | -1.88 | -3.65 |
| The push's largest excursion, % of travel | 0 | 0 | 0 | 0.3 | 0.7 | 1.7 | 2.8 | 5.1 |
| Back within 1 % at the one look | yes | yes | yes | yes | yes | yes | yes | no |

E on y over these eight values, by the step's own arithmetic: 32,382 (the step wrote none; it failed
before its end checks). By the same run the rule of §4.8 sends pushes up to raw 5,407 and none at raw
8,192 (5.1 % times 1.52 times 1.7 is 13 %), and played the slow square at raw 2,458 (share 0.3).

**The 5:07 PM run** `[seen, ffb/data/bench/bench-20261213-170749.json; plan §4.9]`: `python
ffb/scffb.py bench --step scale`, the game closed, hands off, set A, Max torque 100, `python
tools/cockpit_preset.py check --base` 0 differences just before; `cap_pct` 25.0, `full_scale` 32767,
`raw_ceiling` 8192; `info` the same before and after the session start. Both axes ran all nine
values, every push came back, the axis and sign checks held, `found` "32767", E 30,824 on y and
30,161 on x (6 and 8 % under 32,767, inside the band, 2 % apart). **Failed, "period: none measured on
y, 100 asked"**, exit 1, on the slow square of §4.8 (since replaced, below). Percent of full torque
(0.8192 of the reading), percent of travel:

| Commanded, % of full torque (raw) | 1.0 (328) | 1.5 (492) | 2.25 (737) | 3.4 (1,114) | 5.0 (1,638) | 7.5 (2,458) | 11.0 (3,604) | 16.5 (5,407) | 25.0 (8,192) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| y: the 40 Hz square's reading, % of full | 1.00 | 0.94 | 1.42 | 2.39 | 4.27 | 7.51 | 11.56 | 17.75 | 27.14 |
| x: the same | 0.43 | 1.56 | 2.37 | 3.48 | 5.54 | 8.57 | 12.74 | 19.65 | 25.60 |
| y: the square's peak to peak movement | 0 | 0 | 0 | 0 | 0 | 0 | 0.1 | 0.6 | 2.5 |
| x: the same | 0 | 0 | 0 | 0 | 0 | 0.1 | 0.3 | 0.4 | 1.9 |
| y: the push's largest excursion | 0 | 0 | 0 | 0.1 | 0.7 | 1.6 | 2.9 | 5.3 | not sent |
| y: the push's last 50 ms (`end`) | 0 | 0 | 0 | -0.10 | -0.60 | -0.92 | -2.00 | -3.84 | - |
| x: the push's largest excursion | 0 | 0 | 0 | 0.1 | 0.5 | 1.0 | 1.9 | 3.5 | 7.9 |
| x: the push's last 50 ms (`end`) | 0 | 0 | 0 | -0.10 | -0.35 | -0.63 | -1.10 | -3.20 | -3.23 |
| y: back after, ms | 125 | 125 | 125 | 125 | 125 | 125 | 218 | 625 | - |
| x: back after, ms | 125 | 125 | 125 | 125 | 125 | 125 | 344 | 469 | 719 |

Every return's rest place is the center (once +0.10 % on x). The returns from 2 % of travel and more
pass through the center: a hands-off stick at set A swings by itself, one full swing in about 200 ms,
dying in two to three swings; from under 1 % it comes home without a swing in under 50 ms. The `end`
values at 16.5 % and above are a phase of that swing, not a settled place (above). The slow squares
(100 ms, 500 ms, raw 2,458) moved y 0.80 % and x 1.60 % of travel peak to peak, with no period found
on either axis; the file holds no sample of them, so why is not shown (plan §4.9 reading 6). No push
moved the stick under 3.4 % of torque on either axis: the period share of this ladder is 0.09 of the
cap (2.25 %, raw 737) on both.

**The 5:44 PM run** `[seen, ffb/data/bench/bench-20261213-174420.json]`: the user's standing OK of
5:42 PM (rig tests until 10:42 PM), the game closed, MOZA Cockpit open with set A and Max torque 100,
hands off; `python tools/cockpit_preset.py check --base` 0 differences at 5:44 PM; then
`python ffb/scffb.py bench --step period` (code 1dc0795), 5:44:20 to 5:44:29 PM, exit 0. The 5:07 PM
ladder was carried ("made at 25.0 % of torque"); `scale` passed, `found` "32767", E y 30,824 x
30,161. Each square at 0.09 of the cap (2.25 % of torque, raw 737, dead band 0.00369):

| Axis | Asked | Period read | Flips | Reads | Stick peak to peak | Largest torque | Back |
| --- | --- | --- | --- | --- | --- | --- | --- |
| y | 100 ms | 99.6 ms | 9 | 27 | 0.00 % | 0.0304 | 125 ms |
| y | 140 ms | 140.8 ms | 6 | 25 | 0.00 % | 0.0282 | 125 ms |
| x | 100 ms | 101.6 ms | 9 | 27 | 0.00 % | 0.0322 | 125 ms |
| x | 140 ms | 143.8 ms | 6 | 28 | 0.00 % | 0.0409 | 125 ms |

All four within a tenth of asked, so the period's raw unit is the millisecond, and the stick did not
move. `moza.UNITS_CONFIRMED` is set to this record. The later steps, cut from the 5:07 PM `return`
records (plan §4.10), run next as `bench --from smoke`; no result of theirs is written here yet.

**The 7:00 PM run at the 75 % ceiling** `[seen, ffb/data/bench/bench-20261213-190022.json]`: the
user's standing OK of 5:42 PM (rig tests until 10:42 PM, and at about 6:10 PM "do all the tests on
your own with the rig as needed"), the game closed, MOZA Cockpit open with set A, the service
stopped, hands off; `python tools/cockpit_preset.py check --base` 0 differences at 7:00 PM; then
`python ffb/scffb.py bench --step scale` (code 7ba5cc6, run from an export of it), 7:00:21 to
7:01:08 PM, exit 0. `found` "32767", E y 31,194 x 28,090, `reached` 75.0 on both axes, `top` g y
0.984 x 0.903 (none weaker), periods y 105.5 / 137.6 ms and x 103.5 / 134.2 ms (100 / 140 asked).

| Axis | Commanded % (raw) | Fast square: stick pp, torque % of full | 40 Hz square: stick pp, torque % | Push, back in |
| --- | --- | --- | --- | --- |
| y | 3.0 (983) | 0.00, 3.1 | 0.00, 2.9 | -0.20 %, 125 ms |
| y | 10.2 (3,342) | 0.00, 11.0 | 0.00, 10.0 | -1.57 %, 250 ms |
| y | 15.0 (4,915) | 0.00, 15.7 | 0.30, 13.3 | -3.62 %, 687 ms |
| y | 22.5 (7,373) | 0.40, 23.0 | 0.90, 25.7 | none |
| y | 33.0 (10,813) | 0.40, 33.8 | none | none |
| y | 49.5 (16,220) | 1.10, 52.7 | none | none |
| y | 75.0 (24,575) | 2.00, 77.2 | none | none |
| x | 3.0 (983) | 0.00, 3.0 | 0.00, 3.1 | -0.10 %, 125 ms |
| x | 10.2 (3,342) | 0.10, 10.0 | 0.00, 12.0 | -0.97 %, 218 ms |
| x | 15.0 (4,915) | 0.30, 16.5 | 0.00, 16.9 | -2.80 %, 562 ms |
| x | 22.5 (7,373) | 0.90, 23.7 | 0.50, 27.0 | none |
| x | 33.0 (10,813) | 1.00, 32.9 | none | none |
| x | 49.5 (16,220) | 0.70, 53.4 | none | none |
| x | 75.0 (24,575) | 2.60, 81.1 | none | none |

The torque followed the command to the ceiling on both axes, and a free stick moved at most 2.6 % of
travel under the 100 Hz square at 75 %. `moza.UNITS_CONFIRMED` is set to this record.

**The 7:03 PM `life` and `kill` runs** `[seen, ffb/data/bench/bench-20261213-190318.json and -190326.json]`,
the same conditions, code adde3cc run from an export, with the 7:00 PM `scale` record as the gate:
`python ffb/scffb.py bench --step life`, exit 0: an effect of 6.75 % of torque sent once ended at
531 ms (500 asked), and sent again four times (at 0, 203, 406, 609 ms) played with no gap over 32 ms
and ended at 1,109 ms; the stick did not move and was back in 125 ms. `python ffb/scffb.py bench
--step kill`, exit 0: the child held a push of 10.2 % of torque (the stick 1.3 % out); 359 ms after
the child was killed the stick was back at center. The dead-man switch (R3) holds on the base.

## For the user's Spring decision

Not measured yet: how far a push at the cap moves the stick at today's Spring (`push`), and the
periodic effects' peak to peak and torque (`periodic`).

## Tests

The gate at the 75 % ceiling (plan 4.11, brief CAP75 A3) is `Cap75` in `test_bench.py`, which keeps
the brief's name: at a cap of 40 (`setUpModule`, as every bench test but `test_bench_caps.py`),
where the top has values over 25 % to judge, the ladder (`test_1_the_ladder_at_40`: each value's fast square, the 40 Hz square to 25 %, here
17.6 %, pushes to 16.5 %, here 12 %, `top` on 26.4 and 40 %, `reached`), more and
less torque at the top, a fast square that cannot carry the line, the fast square's own stop and a
stick thrown during the cap's fast square, a stick not back after a fast square, the ladder at a
patched cap of 25 carried by `period`, `_scale_checks` on made-up rows, and the later steps' sizes
the same command for command at 50 and 25. Tests about the 25 % runs (the 5:07 PM file, the measured
stick) run at a patched cap of 25 (`cap_25`, `at_25`).

`python -m unittest discover -s ffb/tests -p "test_moza_effects.py"` (the shipped units and ceilings,
the cap, the spring cap and the raw ceiling pinned together, each field held to its own ceiling, the
gate on `MozaBase` as a record at the present ceiling and not on `BenchBase`, the field mapping with
the axis fields of U7, the torque read on `MozaBase`, every refusal with no DLL call),
`-p "test_effects.py"` (each effect's raw value pinned, the springs' saturation following the spring
cap) and `-p "test_bench.py"` (the bench on `FakeBenchBase`, whose torque has a rest level, and a
simulated stick that follows a push with an overshoot and a square of 50 ms or slower, and that a
test can make come home slowly, park off center or swing through the center after a push: the
staircase in shares of the cap, the gate of R43 and R46 for every step and for the force child, the
scale step's stop rules, its axis, still, period and E checks, the return rule and its record (R47),
the pushes under the travel stop on a stick modeled on the 4:29 PM run (R48), the period from the
torque reading's flips on made-up readings and on a fake base whose read costs 19 ms and whose
reading can play at another period, the period share, the `period` step's carried ladder and its
eight refusals with nothing sent (R49, R50), the per-axis sum on every command, the whole bench at a cap of 15, every torque step against
its own rest, smoke's settled pushes, its floor and its percent, `bench --fake` writing every step,
the R4 fence; and for plan §4.10 (R51 to R54, in LaterShares and LaterSteps, numbered as its AO): the
home and still shares on rows made to the 5:07 PM numbers and, when that git-ignored file is
present, on the file itself (0.3, 0.3, 0.3), `push_pct`'s refusal at a cap of 40, `bench --from
smoke` under the gate with nothing above the hands-off limits in its command log, its refusal and
its exit 2 beside `--step`, smoke at the home share, a slow stick waited for and a parked one failing
with nothing sent after, the 10 % stop, `periodic`'s grid read from `effects.py` and its refusal of
a size above 7.5 %, the bursts shown by the torque (and one too short for the base not shown),
`push`'s peak rule, the spring's twenty runs and its guard against the baseline of its own push,
`life`'s two plays against a base whose re-send leaves a gap, is ignored, or an effect that lives
200 ms too long, `kill` on a held push in real time with the child's sends read from its trace,
and against a push that outlives the kill or does not hold the stick out, and `damper`'s two
returns); and for plan §13.7 and §13.9 (R61 to R63, `FullSet`, with `test_9`, `test_10` and
`test_12` of LaterSteps): `found` from fake springs of unit 10000, 32767 and 65535 (the simulated
stick's spring levels at raw x 100 / `spring_unit` % of torque), "not known" from a stiffness that
never levels and from two pushes whose T differ by 1 % around a level, `_spring_found`'s rules, `bench
--from smoke` at 75 with no push over 11, no periodic over 7.5 and no saturation over raw 2,500 and every
effect of §13.4 at size 70 and bench size 7.5, the shares in percent of torque, the periods read from
`effects.py` and a reading at another period failing, `not resolvable` at 19 ms reads, a burst too short
or too weak for the base not shown, and `response`'s eleven rows an axis at 7.5 %). `moza.SPRING_CONFIRMED`
and `MozaBase.spring`'s refusal are `SpringGate` in `test_moza_effects.py`. The fake base's `resend` ("extends", "ignored", "gap") and `min_play_ms` are test knobs, and so are plan §13.17.4 V8's, all off by default: `overplay_ms` (every periodic's reading goes on that long past its duration; negative, it ends that much early), `hold` = (share, ms) (after a periodic's reading ends, its axis reads that share of its command on the side opposite to its last half period, falling in a straight line to 0 over the ms) and `rest_drift` ({axis: amount}: that axis's resting reading moves by the amount after each periodic); `read_s` 0.0177 is the real base's read. `test_bench_k3b.py` holds R73 to R76 (§13.17.5): `Clock` (R73), `Capture` (R74), `LengthRule` and `PlayProof` (R75), `CarryOn` (R76, `--judge` too); run the bench's tests with `python -m unittest discover -s ffb/tests -p "test_bench*.py"`. Two cases differ from §13.17.5's words, and the file's docstring says why: a hold of (0.7, 140) falling in a straight line ends about 73 ms late (past the old bound; K3's 125 to 141 ms is a hold of (0.7, 250)), and R76's over-play is held to `periodic` and `bursts`, since `life` judges its own end and stops the run. The tests named H1 to H6
and P8 to P14 are the breaks of brief M2 (`.claude/scbot/notes/T693/briefs/M2.md`, git-ignored),
and those numbered 1 to 10 (`test_1_...` to `test_10_...`) in ReturnRule, PushesUnderTheStop and
ScaleStops are the tests of its "What 4.8 adds" Y; those in TorquePeriod, PeriodProof and PeriodStep,
and `test_H5_6` and `test_7_5`, carry the numbers of its "What 4.9 adds" AE (11 is in the `bench
--fake` test). `python ffb/scffb.py bench --fake --out <a scratch file>` runs every step on the
stand-ins in about 6 s and exits 0; `python ffb/scffb.py bench --fake --step period --out <a file in
the same folder>` then carries that run's ladder and exits 0, and `python ffb/scffb.py bench --fake
--from smoke --out <a file in the same folder>` runs the eleven later steps under that ladder and
exits 0.

Stage E6 (plan §13.10, R70, R71; T746): `test_bench_effects.py` has `FifthStack` (the fifth stack's
rule on made command logs: passes a right log, fails with the zap sent before the hums are stopped,
the hums back late, no zap, or hums not sharing) and `MiningAndSalvage` (the six's scenes and their
knob, `periodic` and `bursts` playing the six at bench size with reads every 1, 17.7 and 22 ms,
`effects` failing with the laser on y or the module's period changed, and a laser of 80 % never sent
over 7.5); `test_bench_k3b.py`'s `PeriodBound` holds the lead's V5 bound (a 3-flip burst read every
22 or 17.7 ms not resolvable, judged both ways at 1 ms reads, the bound inclusive, a 13-flip periodic
still judged at 17.7 ms); `test_flight.py`'s `MiningAndSalvage` reads a made Mining spell (three
taps, the rocker center, a 0.6 s hold, lever moves in and out of "on" time, a module press) to exit
0 with the figures worked out by hand, names a removed `module` play, a `laser` play on the knob's 1
and a removed `tool_mode` play, and checks the 0.3 s hum rule, jettison's 0.25 s hold, a press
outside Mining, a dropped cue (`"sent": false`) that is no play, and Salvage with the tractor off by
default and on.

Stage E7c, the bench's part (plan §13.16.7, RW8; T754): `test_bench_effects.py` has `WiderSet`
(the fifteen new scenes in place after the twenty of §13.4 and §13.10.4 and the three new stacks
last; `effects` on the default fake passing with each scene's plays exactly its own, the tunnel's
entry, bed (on slot 9, x, its period, reaching 7.0) and exit (past 20 s), the ground rush on slot 12,
every cue at 7.0 on slot 24 in its own shape, every send at or under 7.5; `periodic` and `bursts`
playing the twenty new rows at bench size 7.5 with reads every 1 and 17.7 ms, each shape read from
`effects.py` by name and following a change there, and two `why`s of one effect that differ in shape
getting a row each; `effects` failing with the cue slot moved to 23, `shields up` on the other axis,
the bed's period 5 ms longer, the ground rush on slot 11, and, with the chooser's `cue_busy` broken,
a cue on x started one tick into a cue on y, where with the real chooser the second is dropped and
named as missing) and `WiderSetRules` (the three new stack rules and the slot-24 rule on made command
logs: thrust inside the tunnel, a late bed, thrust back late, slot 9 not stopped at the opening;
gunfire sent while the alarm holds slot 12, gunfire back late, the rush on another slot; boost not
stopped before the cue, the spring and boost not live before it; two cues overlapping, on either
axis). At a read every 22 ms, `air edge` (sine 45 ms) and `switch` (sine 20 ms for 20 ms) do not show
on the fake: the switch is shorter than the gap, and every read of the 45 ms sine falls near a zero
(`test_10` and `MiningAndSalvage` pin those two words); at 1 and 17.7 ms both show. Eight breaks of
`bench.py` made by hand were each caught (the slot-24 rule off, each stack rule blind to its fault,
`autopilot` or the ground rush left out of the lists, the bench's copy of the bed's period changed,
the governor's clock put back to the bench's own).

Stage HOLD-B (plan §13.18, R79, R81, R82; T750): `test_bench_hold.py`. `Second` runs the `second`
step on `--fake` in real time with real child processes on the real `hold` module and a temporary
hold file: it passes (`locked`, `opened`, `freed_ms` under 2,000), fails "a second program was not
held off (ready)" when the children are given no hold file, and "the hold was not freed by the
holder's end" when the holder is not ended; a child that answers `locked` stops the bench.
`Children`: the real `open` child is a reader and the `hold` and `push` children are not (a
stand-in `BenchBase` sees the argument); `BaseHeld` answers `locked` and exit 3, the plain
`BaseUnavailable` `unavailable`; `--fake` children are held off by another process's hold and give
it back; a real `cmd_bench` prints the one refusal line and exits 3 while another process holds the
tests' hold (nothing made, nothing loaded) and goes on once it is free. `SpringRead` holds K3b's own
rows (the figures above, the foot, the clips, no level, "no clip", the slopes), the old line from
(0, 0) failing on them, and `why` in its order; `SpringStep` the fake springs of unit 10000, 32767
and 65535 still found where they clip, a shallow spring "no clip" at every unit, a still 3.4 %
baseline that keeps every row's T, and flat baselines "baselines"; `JudgeSpring` `--judge` on a
file with K3b's spring alone (exit 0, the lines, nothing written) and on rows it cannot read (the
exit not changed). The stage's three breaks, each made and seen to fail: the clip condition removed
(`test_R82_k3b_rows_give_the_plans_figures` and three more), the real `open` child made a sending
base (`test_R81_the_real_open_child_is_a_reader`), the `BaseHeld` branch removed from `run_child`
(`test_R81_a_real_child_that_meets_the_hold_is_locked`).
