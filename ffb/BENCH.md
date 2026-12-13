# The AB6 bench (stage M2)

What the hands-off bench measures on the AB6, and the units it sends in. Device readings only.

**State on 2026-12-13, 2:26 PM: built and tested on the stand-ins, never run on the base.** The
bench refuses to run (exit 6) until each full scale below is set from a cited source, because
MOZA's documents state none of them.

## The full scales it waits for

`ffb/scffb/moza.py` converts our percent of the base's full force into MOZA's raw fields with
`FULL_SCALE` and `PERIOD_RAW_PER_MS`. All four are `None`, and every force send is refused
(`moza.ScaleUnset`, "full scale not set: <field>") before any DLL call:

| Constant | MOZA's field | What MOZA's documents say (SDK 1.0.0.6, read 2026-12-13) |
| --- | --- | --- |
| `FULL_SCALE["magnitude"]` | 604 and 606 `magnitude` | Command guide §5.1: "`magnitude` \| `int16` \| Force magnitude"; its example sends `constant.magnitude = 600;`. The generated header: `std::int16_t magnitude{};`. The command repository inside the DLL: `"range":"[-32768, 32767]"`, which is only the type's range. No full scale is stated. |
| `FULL_SCALE["coefficient"]` | 607 `positiveCoefficient`, `negativeCoefficient` | The header: `std::int16_t`; the repository: `[-32768, 32767]`. No full scale is stated. |
| `FULL_SCALE["saturation"]` | 607 `positiveSaturation`, `negativeSaturation` | The header: `std::uint16_t`; the repository: `[0, 65535]`. No full scale is stated. |
| `PERIOD_RAW_PER_MS` | 606 `period` | The guide names the field only; the header: `std::uint32_t period{};`. No unit is stated. Plan F9 says ms [ref: SC FFB]. |

The API reference, the developer guide, the changelog, the README and both examples say nothing
on any of the four. The repository's own `unit` entries are shifted by one field (606 `offset` and
607 `positiveSaturation` read "ms"), so its metadata is not relied on. An Architect fills each
constant from a source and quotes it here. A full scale three times too large would turn the 25 %
cap into 75 %.

## The other fields, as sent

| Field | Sent | Source |
| --- | --- | --- |
| `duration` (604, 606, 607) | ms, 1 to 500 | Guide §5.1: "`duration` \| `uint16` \| Duration in ms" (stated for 604; the same field name in 606 and 607) |
| `enableAxis` (604) | three fields: X, Y, DirectionEnable = 1 | Guide §5.1: "Set `field0` for X, `field1` for Y, and `field2` for DirectionEnable"; its Y-only example sets 0, 1, 1 with both directions 0 |
| `enableAxis` (606, 607) | one uint8: X 1, Y 2, DirectionEnable 4 | The header gives a uint8. The bit order is inferred from 604's field order [verify]; plan F9 says the same [ref: SC FFB] |
| `directionX`, `directionY` | 0 | Guide: "Angle * 100"; repository range `[0, 36000]` |
| `offset`, `phase`, `centerPointOffset`, `deadBand`, `parameterBlockOffset` | 0 | Zero-mean effects around the base's own center (plan A3) |
| A push's direction | the sign of `magnitude` (int16) | [verify]: the smoke step's push shows it |
| Effect types (603) | 1 constant, 3 square, 4 sine, 8 spring, 9 damper | Guide §3 |
| Session | 610(2) then 610(1) at the first effect; 609(1) after every update; 610(3) for `stop_all` | Guide §4, §6; an update does not extend a running effect [ref: plan F8] |

## Running it (the lead, after the user's OK-2)

Before a run: the game is closed, MOZA Cockpit is open, nothing touches the stick, the full scales
are set, and `python -m unittest discover -s ffb/tests -p "test_*.py"` passes.

1. `python ffb/scffb.py bench --step smoke`, about 10 s. In order, it reads `info()` and 1 s of rest
   before the session start, starts the session, and reads `info()` again. Then a 10 % push on y for
   300 ms, a 5 % sine on y (25 ms period, 200 ms), `stop_all`, the push again, `close` and `open`,
   the push a third time, and a last `info()`. It prints `smoke: ok {...}` or `smoke: FAILED {...}`
   and then `bench: done` or `bench: stopped: ...`. It fails when a parameter of `info()` changes,
   when the first push moves the stick less than 0.2 % of travel, when the three pushes differ by
   more than 10 % of the first, or when the stick ends more than 1 % of travel from its first rest.
   **A failure stops everything**: the mapping of `stop_all` and `close` then goes to an Architect.
2. `python ffb/scffb.py bench`, every step in order, about 1 to 2 minutes (each SDK open may wait
   up to 5 s for the device list). It prints one line a step and `bench: done, results in
   bench-<stamp>.json` (in `ffb/data/bench/`). The exit is 0 when every step passed and 1 when one
   failed or the bench stopped itself.

**Force:** no command above 25 % or 500 ms (refused otherwise). The spring step plays a 25 % push
against an added spring of saturation 10 or 20 (each command at or under 25, as briefed), so on y
the commands live together sum to 35 and 45. **The bench's own stop:** the stick more than 30 %
of travel from its rest, or no HID report for 200 ms, gives `stop_all`, close, and exit 1.
**What to watch:** small taps and buzzes only. Anything more is a reason to pull the USB cable.

## The steps

| Step | Plays | Records | Passes when |
| --- | --- | --- | --- |
| smoke | as above | `info()` x3, the three pushes, the return | as above |
| rest | nothing, 2 s | center, noise, sample rate | (at least 200 samples a second expected) |
| periodic | sine 5 to 25 %, period 15 to 100 ms, 400 ms, both axes | peak-to-peak and mean, % of travel | every mean within 0.5 % of travel |
| bursts | gear, vtol, touchdown, countermeasure at their maximum (plan §5.5) | peak-to-peak, mean | (recorded) |
| push | constant 10 and 25 %, 300 ms, each axis, each direction | peak displacement | (recorded) |
| spring | the 25 % y push with a spring at coefficient 0, 50, 100 (saturation 10) and 100 (saturation 20) | peak, ratio to the free push, whether 10 was at saturation | (recorded) |
| damper | a 10 % y push, then the settle time, without and with a damper (100, saturation 15) | settle ms | (recorded) |
| life | one 500 ms sine, never refreshed | when the vibration ended | 500 ms, within 50 ms |
| kill | a child process refreshes a sine; the bench kills it after 1 s | the vibration's end after the kill | within 600 ms |
| second | a second child opens while one holds the base | its answer | `unavailable` |
| after | `info()` once more | | equals smoke's first `info()` |

## Results

Not measured yet: no number here until the lead's run (the tables, the base's Spring and mode as
`info()` reports them, the date and the firmware).

## For the user's Spring decision

Not measured yet: how far a 25 % push moves the stick at today's Spring, and the periodic effects'
peak-to-peak, come from the `push` and `periodic` steps.

## Tests

`python -m unittest discover -s ffb/tests -p "test_moza_effects.py"` (the field mapping with made-up
test scales, every refusal with no DLL call, and the refusal while a scale is unset) and
`-p "test_bench.py"` (the bench on `FakeBenchBase` and a simulated stick: its own stop, smoke's
failures, every command inside the limits, `bench --fake` writing every step, the R4 fence).
