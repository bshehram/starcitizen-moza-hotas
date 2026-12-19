"""`python ffb/scffb.py bench [--step NAME] [--fake]`: the hands-off bench (plan T693 stage M2;
sections 4.5, 4.6 and 4.7).

It plays effects on the AB6 and measures the stick's position over HID and the motor's torque
reading through the SDK, with nothing touching the stick, the game closed and MOZA Cockpit running.
Every command passes `base.check_command` (the cap `limits.HARD_CAP_PCT`, 500 ms) and `moza.raw`
(each field's raw ceiling) in `moza.BenchBase`, the one class with a constant push and a damper (R4:
only this module names it). Each run writes its numbers to `ffb/data/bench/bench-<stamp>.json`,
with the base's settings as `info()` reads them.

- **`scale` in shares of the cap** (plan 4.7 W6): its ladder is shares of `limits.HARD_CAP_PCT`,
  read when it runs (`at`), so it climbs to whatever cap the user picks; its limits on the 40 Hz
  square and the push, and every later step's sizes, are percents of full torque that do not move
  with the cap (plan 4.11 C3, C8). Coefficients are percents. A magnitude's percent is of the base's
  full torque (raw 32767, plan 4.7 W1).
- **Steps** (`STEPS`, in order; no `--step` runs them all): scale, smoke, rest, periodic, bursts,
  push, spring, damper, life, kill, response, effects, second, reader, after. A step that fails stops the
  bench there
  (exit 1), but for a failed proof of `periodic`, `bursts`, `response` or `effects` (`CARRY_ON`, plan
  13.17.4 V6): it is recorded, the run goes on, and at the end the bench says "bench: finished, failed:
  ...", writes `failed_steps` and exits 1; a stick not back in one of them still stops it (`halt`).
- **`--judge FILE`** (V7): judges the `periodic` and `bursts` rows of a result file again from their
  `trace` and `rest` with `_play_proof`, the function the live step calls; no device, no gate, nothing
  written; exit 0, 1, or 2 for a file that cannot be read or holds no trace. Then it reads a stored
  `spring` step again from its rows (`spring_read`, plan 13.18.5, R82) and prints it; that part
  never changes the exit code, and a file with a `spring` step and no play is judged for it alone
  (exit 0).
- **The clock** (V1): a run in real time reads `REAL_CLOCK` (`time.perf_counter`), the real bench, the
  HID stick, the children and the fake in real time alike.
  `--from X` (plan 4.10 Z12, R54) runs X and every later step under the gate, never `scale`.
- **The later steps** (every step after `scale`, plan 4.10 Z1 to Z11, R51 to R53) play what the
  service plays and never the cap: pushes of at most `HANDS_OFF_PUSH_PCT` (`push_size`), periodic
  effects of at most `HANDS_OFF_PCT`, both percents of full torque, frozen at the sizes of plan 4.10
  (4.11 C8: `SMOKE_SINE`, `PUSH_PCTS`, `DAMPER_*`); `smoke` and `kill` push at the `home_share` of
  the gate's `scale` record (its largest value at or under 11 % of torque), `life` plays at its
  `still_share` (at or under 7.5 %), whatever the cap (plan 13.7, R62); `periodic` and `bursts` play
  every effect of plan 13.4 with its own wave, axis, period and length, read from `effects.py`, at
  its bench size (`bench_size`), each against its own rest and read for `PLAY_TAIL_S` past its length,
  its reads kept in its row (`trace`, `stick`), and proved by the torque reading (`_play_proof`, plan
  13.17.4 V2 to V5); `spring` measures
  the spring's unit (`found`, plan 13.7, R61); `response` the stick's answer by period (13.9, R63);
  `effects` (13.7's last paragraph, R63, K5) runs the real governor at `Governor(cap=5.0)` and
  master 15 (cap 7.5 until task T828, master 10 until T823) through a fixed script of invented
  Inputs and presses (`effects_scenes`: each effect alone, then the stacks), judged on its command
  log against the bench's own table (`EFFECT_SPEC`, `effects_check`) and on the stick (within
  `EFFECTS_TRAVEL`); a base call that fails on a tick ends it (`stop_all`, the base closed, `halt`),
  and its sends pass a guard of their own (`EffectsBase`).
  Every play starts from a still
  stick and is followed by a `return` record; a stick not back fails the step, and the stick 10 %
  of travel from its center (`LATER_STOP_TRAVEL`) stops the bench.
- **`scale` first** (plan 4.5 U4, 4.6 B, 4.7 O, 4.8; R43, R44, R47, R48): a staircase from 4 % of
  the cap to the cap (`SCALE_SHARES`), no value more than 1.55 times the one before, on y then on x,
  each value as the fast square (`FAST_PERIOD_MS`, 100 Hz) with its return, up to `SLOW_SQUARE_PCT`
  of torque as the 40 Hz square too, both read by the torque, and up to `SCALE_PUSH_PCT` as a 300 ms
  push (plan 4.11 C1, C3). A fast square is sent only while the last one's largest excursion, times
  the step, times `SCALE_GROWTH`, stays within 10 % of travel (C4); the same rule holds the 40 Hz
  square and the push (X4); after the first push that would not, the axis's values have no push.
  Above `SLOW_SQUARE_PCT` each value must read, by its fast square, at most `TOP_OVER` times the
  fast square's line over the values both squares played, whose ratio to the 40 Hz line must be
  within `FAST_GAIN` (`_top_check`, R72). Two lines through zero are read per axis (ruling T836, Dec
  14): `E` from the 40 Hz squares, recorded and only noted when under `E_BAND`, and `E_fast` from
  the fast squares, which R44 and the classing judge (the base's own centering answers a free stick
  inside the torque reading, least at 100 Hz). R44 has four parts (ruling T846, Dec 15): U, the
  median E of the three lowest values' fast squares (`E_unit`, `UNIT_ROWS`), which the centering has
  not reached, under `E_BAND[0]`; T, `E_fast` under it; V, one fast square over `ROW_OVER` times its
  value (`row_max` records the largest), judged after the top; B, `E_unit` or `E_fast` not read. Any
  of them fails the step with `found` "not known"; a passed step has "32767" or "weaker", and
  `gate_word` opens on no other. `reached` says per axis how far the ladder got.
  After each push the stick gets `RETURN_WAIT_S` to come back (`wait_back`), and how it came back
  is recorded (`return`); not back fails the step (X1, X2). After each axis's ladder the period
  proof (plan 4.9 Y1, R49): two squares of 500 ms, asked at 100 and 140 ms, at the highest share
  whose push did not move the stick (`period_share`), each timed by the motor's torque reading less
  its rest (since ruling T836 S4 the best least-squares fit of a sine and a level, `_fit_period`,
  with its `fit_r2`; the sign flips outside a dead band of a fifth of the command's reading,
  `_torque_period`, are kept as `flips_ms` and judge nothing), each written with its trace and its
  return. Its stop rules (the stick 10 % of travel from rest, a torque reading over twice the cap's
  own, or a next value that would pass either by the last square's reading) end it at once with
  `stop_all`. Its checks (axis, sign, mean, R44's four parts with the top between T and V; then both
  periods within a tenth of what was asked on both axes) fail it; the axis and sign checks read the rows that have a
  push (X6), and a push's largest excursion reads both axes (Y6). It finds E and `E_fast` per axis
  against `moza.FULL_TORQUE` and classifies the scale by `E_fast` ("32767", "weaker"; "not known"
  whenever a part of R44 failed); it never changes a unit. Its result records `cap_pct`,
  `full_scale` and `raw_ceiling` (R46).
- **`period`** (plan 4.9 Y3, R50; `EXTRA_STEPS`, run only as `--step period`): the period proof
  alone. It refuses (exit 7, nothing sent, no session start) unless the newest `scale` record has a
  clean ladder (`ladder_word`) made with the base's `info()` as it is now, then writes a `scale`
  record that carries that ladder unchanged with the new `period` and `ladder_from`.
- **The torque reading** (plan 4.6 A): a step that reads torque measures the rest level first
  (`measure_torque_rest`), in its own process, and reads every torque against it; a step that does
  not need torque does not read it (a read takes about 19 ms on the real base and cuts the
  position's sampling from about 600 to about 53 a second).
- **The gate** (R43, R46): `bench --step X` for any X but `scale` and `period` refuses with exit 7, sending
  nothing, unless the newest result file with a `scale` step (in the results folder, of the same
  kind, fake or real) has it passed at the present full scale and raw ceiling and its `info` equals
  the base's `info()` now. A child that would send force (`--child push`) checks the same itself
  (`--expect`), and works the home share out of that record.
- **Every push starts with the stick still:** within 1 % of travel of the rest center and moved
  less than 0.2 % in the last 100 ms, waited for up to 3 s (`RETURN_WAIT_S`, plan 4.8 X3).
- **The per-axis sum** (plan 4.5 U6): the bench's own live commands on one axis never add up to more
  than the cap, magnitudes and saturations together (plan 4.7 W4). A spring or damper sent in
  percents counts its saturation's percent, a true share of torque since stage G-B's measured unit
  of 32767 (raw / 327.67); a raw damper (`damper_raw`) counts its raw saturation / 100, its percent
  in the counted unit of 10000; a raw spring (`spring_raw`) counts its raw saturation's true share,
  raw x 100 / moza.FULL_SCALE["saturation"] (ruling T831 BL3; limits.SPRING_CAP_PCT whatever its
  raws until T833), and is not sent when that unit is not set. A send that would go over is a stop.
- **The bench's own stop:** the stick more than 30 % of travel from its resting center, or no new
  HID report for 200 ms: `stop_all`, close, write what it has, exit 1.
- **`kill` and `second`** never load the SDK in the process that measures, and take no hold there:
  their children hold the base (`--child`), and when this process has loaded the SDK already it
  runs them in a fresh process of its own. (Plan F8's "a second SDK client sees no devices" did not
  hold on this PC: K3b's second process opened the base, plan 13.18 J4. So the machine's one hold,
  `hold.py`, is what keeps a second sender off, and `second` proves it with real processes, L8.)
- **`reader`** (bench step J6; plan 13.18, the lead's ruling on review T748, finding F4; T762): this
  process holds the base and plays one sine (`READER_PLAY`) while a `--child reader`, a
  `moza.MozaBase(reader=True)` as the probe and `tools/cockpit_preset.py` make it, opens, reads what
  the probe reads and closes, READER_CALLS times, each call on this process's word given right after
  a send; the torque reading must keep its play through every call (`_reader_proof`). Its child runs
  in real time, so under `--fake` on the simulated clock it runs in a fresh process of its own
  (`REAL_TIME_STEPS`), as `kill` and `second` do.
- **The machine's hold** (plan 13.18 L6): a real run refuses with exit 3 and one line while another
  scffb program holds it, before anything is loaded; each sending open takes it (`BenchBase`).
- **`--fake`:** every step on `FakeBenchBase` (`base.FakeBase` with the push, the damper and a
  simulated torque reading with a rest level; a test sets what a re-send does, `resend`) and a
  simulated stick (`SimStick`: follows a push with an overshoot and a square of 50 ms or slower, not
  a 25 ms one, is home at once after a push unless a test sets how it comes back, and is held out
  while the kill child's push lives), on a simulated clock (the children's steps in real time).
- Position is 0 to 1 per axis (`riginput.HidBackend.axis_value`, three decimals). The `scale` step
  writes positions and displacements as fractions of travel; the other steps write percent of
  travel (`_pct`). Torques are the SDK's numbers (`moza.FULL_TORQUE` at full torque). Exit codes: 0
  every step passed, 1 a step failed or the bench stopped, 2 usage, 3 the machine's hold is another
  scffb program's, 6 a full scale is None, 7 refused by the gate.
"""
import json
import math
import os
import statistics
import queue
import subprocess
import sys
import threading
import time
from collections import namedtuple
from pathlib import Path

from . import base, effects, hold, limits

STEPS = ("scale", "smoke", "rest", "periodic", "bursts", "push", "spring", "damper", "life", "kill",
         "response", "effects", "second", "reader", "after")
NO_SDK_STEPS = ("kill", "second")          # the measuring process holds only the HID reader
REAL_TIME_STEPS = NO_SDK_STEPS + ("reader",)    # children beside it: never on the simulated clock
DATA = Path(__file__).resolve().parent.parent / "data" / "bench"
ENTRY = Path(__file__).resolve().parent.parent / "scffb.py"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_SCALE, EXIT_GATE = 0, 1, 2, 6, 7
EXIT_LOCKED = 3         # the machine's hold is another scffb program's (plan 13.18 L6; run's own 3)
SECOND_FREED_S, SECOND_POLL_S = 2.0, 0.02   # `second`: the hold free within 2 s, read every 20 ms

MAX_EXCURSION = 0.30            # of travel from the resting center: the bench's own stop
HID_SILENCE_S = 0.2             # no new report for this long: the bench's own stop
POLL_S = 0.001                  # the HID poll; a new report is a sample (at least 200 a second)
MIN_RATE_HZ = 200
MEAN_LIMIT_PCT = 0.5            # a periodic effect's mean displacement, percent of travel (R4)
REST_S, GAP_S = 1.0, 0.3
SLOT_A, SLOT_B, SLOT_SPRING = 1, 2, 7
LIVE_MARGIN_S = 0.05            # the sum guard counts a command live this long past its duration

# Every magnitude and saturation below is a SHARE of the cap (plan 4.7 O: the built percent / 25);
# `at(share)` is its percent of full torque. Coefficients are percents.

# The later steps (every step after `scale`, plan 4.10 Z1, R52) never play at the cap: a push of at
# most HANDS_OFF_PUSH_PCT and a periodic effect of at most HANDS_OFF_PCT, both in PERCENT OF FULL
# TORQUE, not shares of the cap (the stick answers the torque; set from the 5:07 PM records at set A).
HANDS_OFF_PCT = 7.5
HANDS_OFF_PUSH_PCT = 11.0
LATER_STOP_TRAVEL = 0.10        # SCALE_STOP_TRAVEL: the later steps stop at 10 % of travel (Z3)
# The home share (Z2): a push that left the stick HOME_MIN_END out and was within HOME_NEAR of rest
# at every point of its return curve from HOME_FROM_MS on.
HOME_MIN_END, HOME_FROM_MS, HOME_NEAR = 0.005, 100, 0.002

# smoke (plan 4.6 V4, 4.10 Z2): three pushes at the home share, each read as its settled
# displacement (the mean of its last 50 ms), agree when each later one is within the larger of 10 %
# of the first and 0.2 % of travel.
SMOKE_SPREAD, SMOKE_FLOOR = 0.10, 0.002
SMOKE_RETURN = 0.01             # back within 1 % of travel of the first rest
MIN_PUSH = 0.002                # the first push must move the stick at least 0.2 % of travel
SMOKE_SINE = (5.0, 25, 200)     # (percent, period ms, duration ms) between the first two pushes

# periodic and bursts (plan 4.10 Z4, Z5; 4.11 C8): the service's periods and lengths, read from
# effects.py when the step runs (service_periods, service_bursts), at sizes a free stick can take:
# `periodic` sines of PERIODIC_PCTS, `bursts` each one-shot at min(its size, HANDS_OFF_PCT); R4's mean.
# Plan 13.7 (R62, R71): `periodic` plays each continuous effect of sections 13.4 and 13.10.4
# (`service_periodics`) and `bursts` each one-shot (`service_bursts`), with its own wave, axis, period
# and length (a continuous effect for limits.MAX_LIFE_MS, its refresh's life), at its bench size
# min(its size, HANDS_OFF_PCT);
# the record carries both. Each play is proved by the torque reading (`_play_proof`, plan 13.17.4 V2
# to V5): its period within PERIOD_TOL by the sign flips (R49's count), judged where the play holds at
# least PERIODIC_FLIPS (periodic) or BURST_FLIPS (bursts) flips, the reads come at most a
# READS_PER_PERIOD-th of the period apart, and the flips' own timing error cannot pass the tolerance:
# a flip is timed between two reads, so the period read from n flips is off by up to 2 g / (n - 1)
# for a read gap g, and that must be at most PERIOD_TOL of the period (the lead's ruling of Dec 13
# on V5, T746: with 3 flips the error is a whole gap, so a 100 ms square of 200 ms read every 22 ms
# reads 88). Else "not resolvable", recorded and never failed: the period's unit is the gate's
# proof, each effect's own period the command log's (V5). Its length by
# V4: it shows, it did not end more than LENGTH_EARLY_MS early, no flip of more than LATE_DEAD of a
# command each way later than LENGTH_LATE_MS past its length, and the motor quiet by QUIET_MS past it
# with its resting reading within REST_SHIFT of a command of where it was; its axis (the commanded
# axis's median reading at least AXIS_RATIO times the other's); and R4's mean. Each play is read
# against its own rest (measured just before it, V2) for PLAY_TAIL_S past its length, and its row
# keeps every read (`trace`) and the stick's places (`stick`, V3); the rest after is the median of
# the capture's last REST_AFTER_MS. Since plan 13.20 (BR1, R97) every time of V4 and the figures'
# window count from the play's onset, not from its send. A burst shorter than SHORT_BURST_MS that
# does not show is played again, up to SHORT_TRIES plays (13.20 BR3, R99): the base's reads come
# 7 to 20 ms apart and can miss a 20 to 50 ms play. Since plan 13.21 (BR4, R101, R102) V4's "not
# long" also fails a capture with more LATE_DEAD flips than the play's own (`_own_flips`) and
# HOLD_FLIPS for the spring's hold (3a, the count: reads cannot add a flip, so no clock is needed),
# and, on a still `stick` (no place more than STILL_PCT % of travel from its first) where the reads
# do not resolve the half periods, a reading over the floor later than LENGTH_LATE_MS past its
# length (3d, the end).
PERIODIC_FLIPS, BURST_FLIPS, READS_PER_PERIOD = 5, 3, 3.5
LENGTH_EARLY_MS, LENGTH_LATE_MS = 60, 50
PLAY_TAIL_S = 0.6
QUIET_MS, LATE_DEAD, REST_SHIFT, REST_AFTER_MS = 300, 0.5, 0.5, 100
HOLD_FLIPS, STILL_PCT = 1, 0.1
SHORT_BURST_MS, SHORT_TRIES = 60, 3
# The latest the play's clock may start (13.20 BR1, bounded by T757 on the lead's ruling of about
# 9:58 PM, Dec 13): the onsets seen on the base run 12 to 52 ms after the send (plan 13.20 Y4; in
# the stored files 13.9 to 52.9 ms in K3b's 40 plays, 14.0 to 52.2 in K6's and 12.0 to 52.1 in
# K6b's 33 bursts). Reads that alias a period near its zero crossings can find an onset far later
# (177 ms for a 35 ms sine read every 17.7 ms), which would move every time rule out with it.
ONSET_MAX_MS = 52
# plan 13.17.4 V6: a failed proof of these steps does not stop the run (a stick not back still does)
CARRY_ON = ("periodic", "bursts", "response", "effects")
# plan 13.17.4 V1: the clock of a run in real time (the real bench, HidStick, the children, the fake in
# real time). perf_counter is system-wide on Windows since Python 3.10, so a time may cross processes;
# the other clock of this PC's Python steps every 15.625 ms (plan 13.17.2 N1).
REAL_CLOCK = time.perf_counter
# response (plan 13.9, R63): on each axis a HANDS_OFF_PCT sine for RESPONSE_MS at each period of
# RESPONSE_PERIODS_MS: the stick's peak to peak and the torque reading at each.
RESPONSE_PERIODS_MS = (20, 25, 28, 33, 40, 50, 60, 70, 100, 140, 200)
RESPONSE_MS = 500
# push (Z6): rising, both directions; a size is sent only where the ladder's push at it or the next
# value above peaked under PUSH_MAX_PEAK of travel.
PUSH_PCTS = (5.0, 7.5, 11.0)
PUSH_MAX_PEAK = 0.05

# life (plan 4.6 E, 4.10 Z9, Z10, R3, R51): a 25 ms square on y at the still share, MAX_LIFE_MS long,
# timed by the torque; once, then re-sent LIFE_RESENDS times REFRESH_S apart as the service re-sends.
LIFE_PERIOD_MS, LIFE_READ_S, LIFE_SHOW_S, LIFE_MIN_READS = 25, 1.0, 0.4, 5
LIFE_EARLY_MS, LIFE_LATE_MS = 60, 50     # the last read over the floor: three reads early, 50 ms late
LIFE_RESENDS = 3
LIFE_GAP_MS = 60                # the re-sent effect: no stretch longer than this without a read over
# kill (plan 4.6 F, 4.10 Z11, R3): the child holds a constant push at the home share on y, re-sent
# every REFRESH_S with MAX_LIFE_MS as the service re-sends; the stick's place says force on or off.
KILL_HOLD_S, KILL_PP_S = 1.0, 0.5
KILL_LIMIT_MS = limits.MAX_LIFE_MS + 200     # the force's life, and the stick's way back to rest
KILL_WATCH_S = 1.5
KILL_CURVE_MS = (0, 100, 200, 300, 400, 500, 600, 700, 1000, 1500)
# reader (bench step J6; plan 13.18, the lead's ruling on review T748, finding F4; T762): does a reader
# beside a PLAYING sender leave its effect alone? This process, the holder, plays one sine of
# READER_PLAY at HANDS_OFF_PCT, each send MAX_LIFE_MS long, re-sent every REFRESH_S as the service
# re-sends, and reads the torque; a `--child reader` opens, reads and closes READER_CALLS times. Each
# call starts on this process's word, given right after a send, and the next re-send then waits
# READER_HOLD_OFF_S (under MAX_LIFE_MS, so the play goes on): a cut the reader's call makes in its
# first READER_HOLD_OFF_S lasts at least until that re-send and cannot hide under the next one.
# The period: the stick does not answer a 7.5 % play at 50 ms on y (`response` in K3b: peak to peak
# 0.0 % of travel at every period up to 70 ms on both axes, plan 13.18 J3), so it stays still.
# The limits, from the stored `periodic` records of the 50 ms sine on y (`boost`, 7.5 % for 500 ms,
# reads 12 to 22 ms apart; bench-20261213-213012.json, and K3b's 195614): the longest stretch with no
# read over a third of the command (`_play_proof`'s floor) is 56.1 ms (63.4 in K3b), so
# READER_GAP_PERIODS (two periods, 100 ms) clears the play's own gaps by 1.6 times, and a cut held to
# the next re-send (400 ms) is four times the limit. The amplitude is the largest |reading - rest| in a
# READER_WINDOW_S window: every 200 ms window of those plays read 1.04 to 1.06 of the command's own
# reading (0.89 to 1.20 in K3b), so each window of a call must read within READER_AMP of the lead-in's
# (the median of its windows), a cut of half the play or more failing.
READER_PLAY = ("sine", "y", 50)         # wave, axis, period ms
READER_CALLS = 3                # the reader opens, reads and closes this many times
READER_LEAD_S = 0.6             # the play alone before the first call: its own "before"
READER_SETTLE_S = 0.4           # the play alone after each answer, before the next word
READER_AFTER_S = 0.6            # the play after the last answer, before it is left to end
READER_HOLD_OFF_S = 0.4         # after a word, the next re-send waits this long (under MAX_LIFE_MS)
READER_START_S = 20.0           # the child's "ready" (nothing loaded yet) within this long
READER_WAIT_S = 20.0            # a call (the SDK's load, the device's open) answered within this long
READER_TAIL_S = 0.3             # each call's window: from its word to this long past its answer
READER_GAP_PERIODS = 2
READER_WINDOW_S = 0.2
READER_AMP = (0.6, 1.5)

# Every push starts with the stick still (brief M2, "Rules that are easy to break"), and the same
# test says when a released stick is back (plan 4.8 X1, X3; R47): `wait_back`.
STILL_NEAR, STILL_MOVE, STILL_SPAN_S = 0.01, 0.002, 0.1
RETURN_WAIT_S = 3.0        # how long a hands-off stick gets to come home (X1, X3)
RETURN_TAIL_S = 0.3        # sampled on after "back": the rest place is read at its end
RETURN_CURVE_MS = (0, 25, 50, 75, 100, 150, 200, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 3000)
RETURN_TORQUE_READS = 5    # after a return that failed, and only then
END_SPAN_S = 0.05               # a push's end displacement: the mean of its last 50 ms
MOVED = 0.005                   # a push "moved" the stick: 0.5 % of travel

# The scale step (plan 4.5 U4; 4.6 B; 4.7 O; brief M2 B, "What 4.6 adds" B, "What 4.7 adds" O).
SCALE_SHARES = (0.04, 0.06, 0.09, 0.136, 0.2, 0.3, 0.44, 0.66, 1.0)   # at 40: raw 524 to 13,107 (at 20: 262 to 6,553)
# Plan 4.11 C1 to C4 (the gate at the 75 % ceiling): every value is read with the fast square and, up
# to SLOW_SQUARE_PCT, with the 40 Hz square too; no push above SCALE_PUSH_PCT. Both limits are
# PERCENTS OF FULL TORQUE, not shares (the stick answers the torque): the largest 40 Hz square and the
# largest push both axes have taken hands off (4:29 and 5:07 PM, Dec 13). Above SLOW_SQUARE_PCT each
# value's fast square must read at most TOP_OVER times the fast square's own line over the values both
# squares played ("weaker" under TOP_UNDER is recorded, never failed), and the two squares' lines
# must be within FAST_GAIN of each other.
FAST_PERIOD_MS = 10        # the fast square: 100 Hz, the shortest period limits.PERIOD_MS allows
SLOW_SQUARE_PCT = 25.0     # percent of FULL TORQUE: `scale` plays no 40 Hz square above it
SCALE_PUSH_PCT = 16.5      # percent of FULL TORQUE: `scale` sends no push above it
TOP_OVER, TOP_UNDER = 1.4, 0.7
FAST_GAIN = (0.5, 2.0)     # the fast square's reading per raw unit over the 40 Hz square's
SCALE_AXES = ("y", "x")
SCALE_STOP_TRAVEL = 0.10        # 10 % of travel; the torque line is scale_stop_torque()
SQUARE_PERIOD_MS, SQUARE_MS, SCALE_PUSH_MS = 25, 400, 300
SQUARE_WINDOW_S = (0.05, 0.35)  # the square torque: reads from 50 to 350 ms after the start
SCALE_GAP_S, SCALE_BACK = 0.3, 0.01
SCALE_GROWTH = 1.7         # a largest excursion may grow this much faster than the share (X4)
TORQUE_READS = 20               # the rest level: this many back-to-back reads
FIRST_TORQUE_S = 0.005
AXIS_RATIO = 3
SCALE_MEAN = 0.005              # a square's mean displacement within 0.5 % of travel of rest
# The period, proved on the torque reading with the stick still (plan 4.9 Y1, R49): per axis two
# squares of SLOW_MS at PERIOD_ASKED_MS, at the highest ladder value whose push did not move the stick.
PERIOD_ASKED_MS = (100, 140)
SLOW_MS = limits.MAX_LIFE_MS    # each period square's length
PERIOD_TOL = 0.10               # a period passes within a tenth of what was asked
PERIOD_DEAD = 0.2               # the dead band: a fifth of the command's own reading, each side
PERIOD_MIN_FLIPS = 5
# Ruling T836 S4 (R49): a period square's period is the best least-squares fit of one sine and a
# level to its torque reads (`_fit_period`), searched every FIT_STEP_MS over FIT_RANGE_MS; it must
# explain FIT_MIN_R2 of the reads' variance, from FIT_MIN_READS reads, and peak inside the range.
FIT_RANGE_MS = (40.0, 400.0)
FIT_STEP_MS = 0.5
FIT_MIN_R2 = 0.4
FIT_MIN_READS = 12
PERIOD_STILL = 0.0005          # a push "did not move the stick": its peak under half an HID step
EXTRA_STEPS = ("period", "grip", "coef", "offset")    # run only by name, never by a bench with no
#                              # --step or --from (plan 4.9 Y3; 13.22.4 G1, R113; 13.23.4 OF1, R130)
E_NOISE_TIMES, E_MIN_VALUES, E_MIN_READS, E_AXES_APART, E_TOP = 5, 4, 8, 0.25, 4
E_BAND = (26000, 38000)         # "32767" inside it on both axes; the fast squares' E under it
#                                 fails the step (R44; the 40 Hz squares' E is noted, ruling T836)
# Ruling T846 (D1, D3; Dec 15): R44 in four parts. UNIT_ROWS is how many of an axis's lowest ladder
# values are the unit values: the median of their fast squares' E (`E_unit`) under E_BAND[0] fails
# the step (R44-U; the base's own centering has not reached them at any setting). The words say
# "the three lowest values": change them with it.
UNIT_ROWS = 3
# Ruling T846 D3 (R44-V): no single fast square may read more than ROW_OVER times its value
# against the scale itself, (torque / FULL_TORQUE) / (raw / full scale); judged after `top`.
ROW_OVER = 1.4
STRENGTH_UNDER, STRENGTH_TOL = 0.9, 0.12

# The spring step (plan 4.5 U6, 4.10 Z7, 4.11 C8: the spring the service may send, under a push that
# still settles; at most 21 % of torque on an axis), each (push %, coefficient, saturation %). A cap
# under 21 % cannot run it: the sum guard in `_send` stops it.
# Plan 13.7 (R61): the spring's unit. On each axis, every play SPRING_REPEATS times, the median of
# its place `d` (the mean over the push's last 50 ms, percent of travel): the baselines (a push alone,
# SPRING_BASELINES % of torque), then SPRING_PUSHES with a spring of SPRING_COEFFICIENT at each of
# SPRING_SATURATIONS (percents in the counted unit of 10000, sent as the fixed raws 250, 500, 1,000
# and 2,500 of SPRING_SATURATION_RAWS whatever FULL_SCALE["saturation"] holds: since stage G-B, Dec
# 14, that scale is the measured 32767, raw 2,500 is 7.6 % of full torque). A play at least
# SPRING_NEAR out gives the spring's torque
# T = P - P0(d) (P0 the baselines' line, `_equivalent_push`, from its foot, `_spring_curve`: plan
# 13.18.5); nearer, only "at least". A lower saturation whose two pushes give T within SPRING_LEVEL %
# of torque, and which is seen to clip (the highest saturation's T under the larger push, T_top, at
# least SPRING_CLIP more than its own), has a level (their mean), and its unit is raw x 100 / level;
# `found` is the band of UNIT_BANDS that two saturations' units fall in, else "not known"
# (`_spring_found`), with `why` (`spring_read`). The guard of plan 4.10 stays: a spring that leaves
# the stick further out than its push alone pushed away from the center (`_guard_away`), on two
# lines (ruling T831, BL6): a single play over GUARD_PLAY_TIMES (1.25) x the baseline and
# GUARD_PLAY_FLOOR (0.5 % of travel) more stops the step at that play, with nothing played after it;
# a row's median over GUARD_TIMES (1.1) x the baseline and GUARD_FLOOR (0.2 % of travel) more stops
# it after the row's last play. The same in `coef`.
SPRING_BASELINES = (3.4, 5.0, 7.5, 11.0)
SPRING_PUSHES = (7.5, 11.0)
SPRING_COEFFICIENT = 100
SPRING_SATURATIONS = (2.5, 5.0, 10.0, 25.0)
# The raws the step sends (the lead's ruling on stage G-B, Dec 14): each saturation of
# SPRING_SATURATIONS at the counted unit of 10000, and the coefficient's 100 %, sent through the
# bench's raw path (`spring_raw`) so that G-B's measured scale (FULL_SCALE["saturation"] 32767) does
# not move what this hands-off step sends: the raws that were benched and reviewed (R52, R62).
SPRING_SATURATION_RAWS = (250, 500, 1000, 2500)
SPRING_COEFFICIENT_RAW = 10000
SPRING_REPEATS = 3
SPRING_NEAR = 0.3               # percent of travel
SPRING_LEVEL = 0.8              # percent of torque
SPRING_CLIP = 0.6               # percent of torque, two HID steps: a saturation seen to clip (13.18.5)
UNIT_BANDS = (("10000", 8000, 12000), ("32767", 26000, 40000), ("65535", 52000, 80000))
SPRING_LEAD_S = 0.1             # the push starts 100 ms after the spring
GUARD_TIMES, GUARD_FLOOR = 1.1, 0.002   # the guard: over 1.1 x the baseline AND 0.2 % of travel more
GUARD_PLAY_TIMES, GUARD_PLAY_FLOOR = 1.25, 0.005    # one play: over 1.25 x the baseline AND 0.5 % of travel more


def _guard_away(d, base_d, times=None, floor=None):
    """The spring guard: `d` (percent of travel) is further out than the push alone left the stick
    (`base_d`, the baseline's median): over `times` x it and `floor` of travel (a fraction) more. The
    median's line by default (GUARD_TIMES, GUARD_FLOOR, read at the call); GUARD_PLAY_TIMES and
    GUARD_PLAY_FLOOR for one play (ruling T831, BL6)."""
    times = GUARD_TIMES if times is None else times
    floor = GUARD_FLOOR if floor is None else floor
    return d > times * base_d and d - base_d > _pct(floor)


# The damper step (Z8): a push of 11 % with and without a damper of coefficient 100 % and saturation
# 10 % in the counted unit of 10000. The raws the step sends (the lead's ruling A2 on stage G-B, Dec
# 14), through the bench's raw damper (`damper_raw`), as the spring step's SPRING_SATURATION_RAWS:
# raw 10,000 and 1,000 whatever FULL_SCALE["saturation"] holds (at the measured 32767 raw 1,000 is
# 3.1 % of full torque), the raws that were benched and reviewed (R52, R62). The push is less under a
# hard ceiling that has no room for 11 + 10 (10 at the 20 % of Dec 19's morning, task T1046): the
# per-axis sum would stop the step.
DAMPER_COEFFICIENT, DAMPER_SATURATION = 100, 10.0
DAMPER_PUSH = min(11.0, limits.HARD_CAP_PCT - DAMPER_SATURATION)        # 11 at a ceiling of 21 or more
DAMPER_COEFFICIENT_RAW, DAMPER_SATURATION_RAW = 10000, 1000

# The `grip` step (plan 13.22, R113 to R120, R123 to R125): HANDS ON, run only by name. The user holds
# the stick at the end of its travel, one direction per axis (GRIP_MOVES' order), while a spring (the
# bench's raw path, `BenchBase.spring_raw`) grows in small steps by the hold's own readings
# (`grip_rule`, the one function that decides every raised level) and the motor's torque is read. A
# place is a fraction of travel from the rest center in the code and a percent in the record; a pull
# is a percent of full torque (reading / moza.FULL_TORQUE x 100); a coefficient a percent (100 is raw
# 10,000); a saturation always raw. Every send has a life of limits.MAX_LIFE_MS, re-sent every
# limits.REFRESH_S; in the per-axis sum each counts its true share, raw x 100 /
# moza.FULL_SCALE["saturation"] (ruling T831 BL3; limits.SPRING_CAP_PCT until T833).
GRIP_AT_STOP = 0.40             # held: at least this far out on the asked axis ...
GRIP_STILL_PP = 0.003           # ... with a peak to peak under this ...
GRIP_HELD_S = 1.0               # ... for this long; d_hold is the mean place over it
GRIP_REACH_S = 30.0             # no hold this long after the `move` line: "not held"
GRIP_WAITING_S = (10.0, 20.0)   # the `waiting` reminders
GRIP_REST_PP_PCT = 0.3          # the rest's peak to peak, percent of travel: else "not at rest"
GRIP_OFF_WAIT_S = 3.0           # after the `hands_off` line, before the rest (the lead's R126)
GRIP_OFF_S = 1.5                # each off: B, the median reading, and its noise (1.4826 x the MAD)
GRIP_MAD = 1.4826
GRIP_BASE_MIN_PCT = 5.0         # |B0| under it: "no base pull"
GRIP_HEADROOM_PCT = 95.0        # |B0| at or over it: "motor full"; |B0| + T of a level just read
                                # at or over it: that phase's last raise, its end "full" (HR1,
                                # plan 13.22.15); B + T over it in `grip_read`: `near_full`
GRIP_NOISE_MAX_PCT = 1.0        # the off's noise over it: "noisy"
GRIP_COEFS = (1.0, 2.5, 5.0, 10.0, 20.0, 40.0, 70.0, 100.0)    # phase A, percent, at raw 2,500
GRIP_A_SAT_RAW = 2500
GRIP_SAT_UP_RAW = (4096, 6144, 8192, 12288, 16384)               # phase C, at the top coefficient
GRIP_SAT_LOW_RAW = (250, 500, 1000, 1500, 2000)                   # phase B, at the top coefficient
GRIP_LEVEL_S = 1.0              # each level
GRIP_SETTLE_S = 0.35            # a level's T: the median of its reads from this long after its start
GRIP_RESOLVE_PCT = 0.3          # resolved: T >= max(this, GRIP_NOISE_TIMES x noise)
GRIP_NOISE_TIMES = 3
GRIP_BLIND_COEF = 10.0          # a level after an unresolved one is sent only up to this coefficient
# The quarter of full torque `grip` was built for and passed at (K7, Dec 14, 2:13 PM): its own, not the
# service's spring cap. It was limits.SPRING_CAP_PCT (25.0) until that cap went to two thirds of 25
# with the 50 % ceiling (task T823, Dec 14): `grip` measures the spring's unit, and its two limits
# below stay where the passed run had them. Never over the hard ceiling (task T1046; the lead's ruling,
# with moza.BENCH_SATURATION_CEILING): under one of less than 25 % it is that ceiling, and phase C ends
# sooner (20 % on the morning of Dec 19, 2026: the largest level raw 6,144).
GRIP_CAP_PCT = min(25.0, limits.HARD_CAP_PCT)
GRIP_PRED_MAX = GRIP_CAP_PCT * 1.02         # 25.5: no level predicted over it is sent
GRIP_PLATEAU = 1.15             # a level that did not grow: T at most this times the level before
GRIP_LAPSE_S = 0.8              # the lapse: the last level of A or C not sent again
GRIP_LIFE_FLOOR_PCT, GRIP_LIFE_NOISE = 1.0, 5      # life judged when T >= max(1.0, 5 x noise)
GRIP_LIFE_LATE_MS = limits.MAX_LIFE_MS + 80        # a life over it: "life" (late)
GRIP_STOP_GAP_S = 0.2           # after stop_all, before the second off
GRIP_BACK_S = 20.0              # the way back: read until the stick is home, at most this long
GRIP_LEFT = 0.01                # a sample this far from d_hold: "released"
GRIP_STALL_S = 0.15             # a pass that began this long after the one before: "stalled"
GRIP_TRIP_PCT = GRIP_CAP_PCT * 1.1        # 27.5: three reads in a row over it: "tripped"
GRIP_AWAY_FLOOR_PCT, GRIP_AWAY_NOISE = 1.0, 5      # three reads under -max(1.0, 5 x noise): "away"
GRIP_IN_A_ROW = 3
GRIP_HOLD_S = 22                # the count's start (the `hold` line says 22 seconds)
GRIP_COUNT_EVERY_S = 5          # the count as a line this often when the output is not a console
GRIP_BIN = 2.5                  # the sweeps' bins, percent of travel
GRIP_BIN_MIN = 3
GRIP_FAST_S = 1.5               # a way faster than this is marked fast (its reading carries the damper)
GRIP_ON_LINE_PCT = 0.6          # on the line: T_top - T at least max(this, 3 x noise) ...
GRIP_ON_LINE_GROW = 0.9         # ... or the next lower on the line and T >= 0.9 x T below x raw ratio
GRIP_UNITS_SPREAD = 1.3         # found: the largest unit at most this times the smallest
GRIP_ON_LINE_MIN = 3
GRIP_DRIFT_PCT = 0.5            # |B1 - B0| over it: "drift"
GRIP_SHAPE_PCT = 0.3            # shape: no fall by more than max(this, 3 x noise)
GRIP_VOID = ("released", "not held", "not at rest", "stalled")
GRIP_FAKE_READ_S = 0.0177       # --fake: a torque read costs this (the real base's, plan 13.17 N3)
# What the user reads in a `grip` run, and nothing else (plan 13.22.6, R124): the exact lines. The
# directions come from GRIP_MOVES, in the order the step runs them.
GRIP_WORDS = {
    "intro": "This test needs your hand on the stick. While you hold the stick at the end of its "
             "travel, it adds a gentle pull toward the middle, never more than a quarter of what the "
             "stick can do. To stop at any moment, just let go of the stick.",
    "hands_off": "First, take your hand off the stick and leave it alone for a few seconds.",
    "move": "Part {part} of 2. Take the stick and {verb} it slowly, over about three seconds, all "
            "the way {where}, until it stops. Then hold it there.",
    "waiting": "Still waiting: {verb} the stick all the way {where} and hold it against the end.",
    "hold": "Good. Now HOLD it there, firmly, for 22 seconds. You will feel the pull grow in small "
            "steps.",
    "count": "Keep holding: {n} seconds left",
    "count_one": "Keep holding: 1 second left",
    "done": "Done. Now bring the stick slowly back to the middle, then let go.",
    "end_ok": "All done, thank you. You can leave the stick alone now.",
    "end_released": "The stick came away from the end, so the test stopped and the extra pull is "
                    "off. Nothing is wrong. Let go of the stick.",
    "end_stopped": "The test stopped itself and the extra pull is off. Let go of the stick.",
    "end_not_held": "The test did not see the stick held at the end, so it stopped. No pull is on "
                    "the stick.",
    "end_not_rest": "The stick was moving, so the test did not start. Take your hand off the stick.",
    "end_full": "The test stopped this part before adding any pull, because it could not get a "
                "steady reading with the stick at the end. Let go of the stick.",
}
GRIP_MOVES = (("y", {"part": 1, "verb": "pull", "where": "BACK toward you"}),
              ("x", {"part": 2, "verb": "push", "where": "to the LEFT"}))
GRIP_SOUND = ("hold", "done")   # and every end_ line: a soft system sound (a courtesy)
# Which end line a stop's word gives (plan 13.22.6); every other stop in a hold is end_stopped.
GRIP_END = {None: "end_ok", "released": "end_released", "not held": "end_not_held",
            "not at rest": "end_not_rest", "motor full": "end_full", "no base pull": "end_full",
            "noisy": "end_full"}

# The `coef` step (plan 13.22.8, R121): HANDS OFF, run only by name, the `spring` step's sizes. Is a
# spring coefficient above raw 10,000 taken by the base, and does a free stick rest under it? On y,
# then x: the baselines (SPRING_BASELINES, a push alone, COEF_REPEATS plays each, the median place
# taken, each with its return), then for each raw coefficient of COEF_RAWS, lowest first, the rest
# proof (the stick still, the spring alone through the bench's raw path for one life of
# limits.MAX_LIFE_MS; its peak to peak at or under COEF_REST_PP percent of travel on both axes, else
# the step fails and sends nothing larger) and then SPRING_PUSHES with the spring at raw
# COEF_SATURATION_RAW, as `spring_run`. `coef_read` gives each coefficient's slope (T / d under the
# larger push, T by the baselines' line as in `spring_read`), the two ratios to the slope at raw
# 10,000 and the word: "linear", "clamped" or "not clear" (a result, not a failure).
COEF_RAWS = (10000, 20000, 32767)
COEF_REPEATS = 5
COEF_REST_PP = 0.2              # percent of travel, the rest proof's peak to peak on each axis
COEF_SATURATION_RAW = 2500      # G10: at 1 to 2 % of travel it clips nothing a push reads
COEF_LINEAR = (1.3, 2.2)        # "linear": ratio_20 and ratio_32 at least these on both axes
COEF_CLAMPED = 1.5              # "clamped": both ratios at most this on both axes
COEF_FAKE_K = 58.0              # --fake: SimStick.spring_k for a `coef` run (H3's slopes, 0.38 to 0.78)

# The `offset` step (plan 13.23, R130 to R136; its ladder re-cut by plan 13.23.14, R140 to R145):
# HANDS OFF, run only by name. A raw spring whose center (`centerPointOffset`: BenchBase.spring_raw's
# `center`, the bench's alone, OF2) is moved to the end of the travel while the stick stays free at
# its real center: the spring asks for the smaller of its slope's pull and its saturation, a push,
# read as the bench reads a push. On y, then x: the rest; the baselines (constant pushes of
# OFFSET_BASELINES both ways, OFFSET_REPEATS plays each; from OFFSET_ONSET_CHECK_PCT up each must
# show its onset in the onset window, LG5 a); OFFSET_NULLS null plays (their pull at
# OFFSET_NULL_MAX_PCT or more ends the step "noisy" with no spring sent); then for each side (+1, -1)
# of OFFSET_CENTER_RAW: phase A (the whole coefficient ladder at OFFSET_A_SAT_RAW), the echo nulls
# (OFFSET_ECHO_NULLS, LG5 b), phase C (the saturation up), phase K (the coefficient's line), phase B
# (the saturation low) and the life pair. Every play: the stick still and the quiet check (LG4), one
# send of OFFSET_PLAY_MS (the life pair's limits.MAX_LIFE_MS), the reading for OFFSET_READ_S
# (OFFSET_LIFE_READ_S), stop_all, then its return. A play's pull is read like with like, through the
# baselines of its own axis and direction (`_offset_pull`): T_on by its `on` (the reading's largest
# size, less rest, in its first OFFSET_ONSET_S), T_late by the largest after it, T_d by its place.
# `offset_kind` is the one function that says, before every spring send, whether a level may be
# played and as which kind (LG2: 1 safe before the send by `offset_bound`, 2 raised on a clean
# sighting, 3 under a clean sighting): nothing is raised on silence. `offset_read` reads the record.
OFFSET_BASELINES = (2.0, 3.4, 5.0, 7.5, 11.0)   # percent of full torque, each both ways
OFFSET_REPEATS = 3
OFFSET_NULLS = 3
OFFSET_ECHO_NULLS = 3           # LG5 b: null plays after phase A, before anything is raised
OFFSET_ONSET_S = 0.12
OFFSET_ONSET_CHECK_PCT = 2.0    # LG5 a: a baseline this size or more shows its onset in the window
                                # (every size since plan 13.23.15, LG6 a)
OFFSET_NULL_MAX_PCT = 0.1
OFFSET_CENTER_RAW = 32767
OFFSET_PLAY_MS = 300
OFFSET_READ_S = 0.3
OFFSET_RESOLVED_PCT = 0.2       # about 16 counts of the reading
OFFSET_LATE_GROW = (0.2, 0.25)  # LG3 c: T_late at most T_on + max(0.2, 0.25 x T_on)
# LG8 (plan 13.23.16, R155): before a send the reading is steady (the newest run of reads within
# the spread of each other, at least OFFSET_QUIET_READS of them over OFFSET_QUIET_SPAN_S, the stick
# sampled for OFFSET_QUIET_GAP_S between reads, within OFFSET_QUIET_WAIT_S), every read of the run
# within OFFSET_REST_BAND_PCT of zero, and the stick at rest; the play's foot is the run's median
OFFSET_QUIET_SPREAD_PCT = 0.1   # the spread: this plus twice the rest's noise, capped ...
OFFSET_QUIET_NOISE_MAX_PCT = 0.1    # ... at this (a rest measured while the reading settles)
OFFSET_QUIET_READS = 3          # the least number of reads in the run
OFFSET_QUIET_SPAN_S = 2 * OFFSET_ONSET_S    # 0.24: a drift that passes moves an onset by 0.1 at most
OFFSET_QUIET_GAP_S = 0.02
OFFSET_QUIET_WAIT_S = 8.0       # LG13 b (plan 13.23.17, R164): its own number; the base's level
                                # moved for about 2 s after pushes of 2.0 and 3.4 % (K7a #2)
OFFSET_REST_BAND_PCT = 3.0      # the base's own rest has never read past 1.80 % (plan 13.23.16 Q3)
OFFSET_QUIET_WHY = ("moving", "level", "stick")
OFFSET_COEF_RAWS = (250, 500, 1000, 1500, 2000, 3000, 4000, 5500, 7000, 10000, 14000, 20000,
                    26000, 32767)   # plan 13.23.15 (R147): from 250, a level the base is expected to show
OFFSET_A_SAT_RAW = 200          # every level of phase A kind 1: at most 10 % at unit 2,000
OFFSET_ENV_ASK_PER_RAW = 0.041  # LG1: % of torque a raw coefficient unit asks at most (center 32,767)
OFFSET_ENV_UNIT_MIN = 2000      # LG1: the smallest saturation unit a base may have
OFFSET_PRED_MAX = HANDS_OFF_PUSH_PCT * 1.02     # 11.22: no level bound or predicted over it is played
OFFSET_PLATEAU = 1.15
OFFSET_SAT_UP_RAW = (300, 450, 650, 1000, 1500, 2000, 2500, 3277, 4096, 5000, 6144, 7209)  # see offset_sat_up
OFFSET_SAT_LOW_RAW = (50, 100, 140)
OFFSET_VISIBLE_PCT = 0.4        # R147: phase B plays a level only when predicted at this or more
OFFSET_OVER = (0.3, 0.15)       # LG7 (R149): a phase C play over pred x (1 + 0.15) + 0.3, "over"
OFFSET_K_NEAR = 0.85           # phase K ends at a level whose T reaches this share of its sighted pull
OFFSET_TRIP_PCT = SCALE_PUSH_PCT                # 16.5: a play's live pull over it, "tripped"
OFFSET_LIFE_READ_S = 1.2
OFFSET_LIFE_SETTLED_S = (0.2, 0.45)             # the settled place: the median from 200 to 450 ms
OFFSET_LIFE_MS = 100            # the spring's gone_ms over the push's by more: "life" (late)
OFFSET_STEP_SHARE = 1.0 / 3.0   # LG13 c (R165): a life play's step back, a third of its `on` or more
OFFSET_MEASURE_PCT = 3.5        # LG11 (R161): phases A and C raise only to an expectation this size
OFFSET_SPLIT = (1.0, 0.25)      # split: T_d off T by more than max(1.0, 0.25 x T)
OFFSET_STOPS = ("tripped", "over", "flip", "not back", "life", "noisy", "baselines", "late")
OFFSET_LATE_WHERE = ("baseline", "window", "before", "echo", "missing", "return", "after its return")
OFFSET_SIDES = (("y", 1), ("y", -1), ("x", 1), ("x", -1))
OFFSET_FAKE_K = {"y": 0.6, "x": 0.6}    # --fake: OffsetSpring's slopes at raw coefficient 10,000


def cap():
    """The cap, limits.HARD_CAP_PCT, read when a step runs (plan 4.7 O)."""
    return limits.HARD_CAP_PCT


def at(share):
    """A share of the cap as a percent of the base's full torque."""
    return share * limits.HARD_CAP_PCT


def scale_stop_torque():
    """The scale step's torque line: twice the cap's own reading (plan 4.7 O; 0.4096 at 25)."""
    from .moza import FULL_TORQUE
    return 2 * cap() / 100.0 * FULL_TORQUE


def life_floor(pct):
    """`life`'s floor: a third of the reading of a command of `pct` % (plan 4.10 Z9; 0.02048 at 7.5)."""
    from .moza import FULL_TORQUE
    return pct / 100.0 * FULL_TORQUE / 3


def push_size(pct):
    """A push of the later steps (plan 4.10 Z1, 4.11 C8, R52): `pct` (percent of full torque), or
    BenchStop when it is above HANDS_OFF_PUSH_PCT. Every push after `scale` takes its size from here
    before anything is sent."""
    if pct > HANDS_OFF_PUSH_PCT + 1e-9:
        raise BenchStop("a push of the later steps (%s %%) is above the bench's hands-off limit "
                        "(%s %%): an Architect cuts the bench again" % (_r(pct, 4), HANDS_OFF_PUSH_PCT))
    return pct


def home_share(rows):
    """Plan 4.10 Z2 (R52): of one axis's ladder rows of a `scale` record, the highest share of at
    most HANDS_OFF_PUSH_PCT whose push came back, left the stick at least HOME_MIN_END out (`end`)
    and whose return curve has a point at HOME_FROM_MS or later and none there over HOME_NEAR. None
    when no row qualifies."""
    ok = []
    for v in rows:
        p, ret = v.get("push"), v.get("return") or {}
        if p is None or v.get("back") is not True or at(v["share"]) > HANDS_OFF_PUSH_PCT + 1e-9:
            continue
        if abs(p.get("end") or 0) < HOME_MIN_END:
            continue
        late = [c[1] for c in (ret.get("curve") or []) if c[0] >= HOME_FROM_MS]
        if late and all(c is not None and abs(c) <= HOME_NEAR + 1e-9 for c in late):
            ok.append(v["share"])
    return max(ok) if ok else None


def still_share(rows):
    """Plan 4.10 Z9 (R52): of one axis's ladder rows, the highest share of at most HANDS_OFF_PCT
    whose 40 Hz square's peak to peak is under PERIOD_STILL. None when no row qualifies."""
    ok = [v["share"] for v in rows if at(v["share"]) <= HANDS_OFF_PCT + 1e-9
          and isinstance((v.get("square") or {}).get("pp"), (int, float))
          and v["square"]["pp"] < PERIOD_STILL]
    return max(ok) if ok else None


def service_periodics():
    """The continuous effects of plan 13.4 and 13.10.4 as effects.py defines them, read at the call
    (13.7, R62, R71): {name: (wave, axis, size %, period ms, length ms)}, each for its refresh's life
    (MAX_LIFE_MS); the axes and waves are 13.4's and 13.10.4's. Gunfire's two stages, boost's
    critical wave, the laser hum at the lever's rest and at FULL and the salvage beam's scraping and
    structural rates are plays of their own. Then 13.16.4's two (E7c, RW8): the tunnel's bed (x
    sine, on thrust's slot in flight) and the ground rush (y square, on gunfire's)."""
    from . import effects as e
    life = limits.MAX_LIFE_MS
    return {"thrust": ("sine", "x", e.THRUST_PCT, e.THRUST_PERIOD_MS, life),
            "boost": ("sine", "y", e.BOOST_PCT, e.BOOST_PERIOD_MS, life),
            "boost critical": ("square", "y", e.BOOST_PCT, e.BOOST_CRIT_PERIOD_MS, life),
            "gunfire": ("square", "y", e.GUN_PCT, e.GUN_PERIOD_MS, life),
            "gunfire 2": ("square", "y", e.GUN_PCT, e.GUN_2_PERIOD_MS, life),
            "buffet": ("sine", "x", e.BUFFET_PCT, e.BUFFET_PERIOD_MS, life),
            "quantum spool": ("sine", "x", e.QUANTUM_PCT, e.QUANTUM_PERIOD_MS, life),
            "laser rest": ("sine", "x", e.LASER_PCT, e.LASER_PERIOD_MS[0], life),
            "laser full": ("sine", "x", e.LASER_PCT, e.LASER_PERIOD_MS[1], life),
            "beam scrape": ("sine", "x", e.BEAM_PCT, e.BEAM_PERIOD_MS["scrape"], life),
            "beam field": ("sine", "x", e.BEAM_PCT, e.BEAM_PERIOD_MS["field"], life),
            "tunnel": ("sine", "x", e.TUNNEL_PCT, e.TUNNEL_PERIOD_MS, life),
            "ground rush": ("square", "y", e.RUSH_PCT, e.RUSH_PERIOD_MS, life)}


def service_periods():
    """The sorted distinct periods (ms) of the service's continuous effects, read at the call."""
    return sorted({v[3] for v in service_periodics().values()})


def service_bursts():
    """The one-shots of plan 13.4 and 13.10.4 as effects.py defines them, read at the call (13.7,
    R62, R71): {name: (wave, axis, size %, period ms, length ms)}; the touchdown at its largest. The
    axes and waves are 13.4's and 13.10.4's (`effects` checks the governor's own against them).
    Then every cue of 13.16.4 (E7c, RW8), from `effects.CUES` by its `why` and the touchdown's two
    new shapes from `effects.TD_SHAPES` (`service_cues`)."""
    from . import effects as e
    return dict(_service_bursts_13_4(e), **service_cues())


def service_cues():
    """Section 13.16.4's cues as effects.py defines them, read at the call, in its table's order:
    {name: (wave, axis, size %, period ms, length ms)}; the tunnel's entry and exit, `proximity`
    minor and major, `autopilot`, `shields` up and down, `master_mode` both ways, `power`, `air_edge`,
    `liftoff`, `boost_ready`, `ping`, `switch` and `fuel`, and `touchdown` firm and hard (X6). An
    effect whose two `why`s share one shape (`switch`: lights and night vision; `fuel`: a quarter
    and a tenth) is one play under the effect's name; should they differ, each is a play of its own
    under its `why`."""
    from . import effects as e

    def cue(why):
        _effect, _priority, axis, wave, period, length = e.CUES[why]
        return (wave, axis, e.CUE_PCT, period, length)
    out = {why: cue(why) for why in ("tunnel entry", "tunnel exit", "proximity", "proximity major",
                                     "autopilot", "shields up", "shields down", "to nav", "to scm",
                                     "power on", "air edge", "liftoff", "boost ready", "ping")}
    for name, pair in (("switch", ("lights", "night vision")),
                       ("fuel", ("fuel quarter", "fuel tenth"))):
        if cue(pair[0]) == cue(pair[1]):
            out[name] = cue(pair[0])
        else:
            out.update({why: cue(why) for why in pair})
    for why in ("touchdown firm", "touchdown hard"):
        _from, period, length, _why = next(s for s in e.TD_SHAPES if s[3] == why)
        out[why] = ("square", "y", e.TD_PCT[1], period, length)
    return out


def _service_bursts_13_4(e):
    """The one-shots of 13.4 and 13.10.4 (`service_bursts`' first part)."""
    return {"boost kick": ("square", "y", e.KICK_PCT, e.KICK_PERIOD_MS, e.KICK_MS),
            "hit": ("square", "x", e.HIT_PCT, e.HIT_PERIOD_MS, e.HIT_MS),
            "countermeasure": ("square", "y", e.CM_PCT, e.CM_PERIOD_MS, e.CM_MS),
            "missile launch": ("square", "x", e.LAUNCH_PCT, e.LAUNCH_PERIOD_MS, e.LAUNCH_MS),
            "missile warning": ("square", "x", e.WARN_PCT, e.WARN_PERIOD_MS, e.WARN_MS),
            "gear": ("square", "y", e.THUNK_PCT, e.THUNK_PERIOD_MS, e.THUNK_MS),
            "vtol": ("square", "x", e.THUNK_PCT, e.THUNK_PERIOD_MS, e.THUNK_MS),
            "touchdown": ("square", "y", e.TD_PCT[1], e.TD_PERIOD_MS, e.TD_MS),
            "quantum exit": ("square", "x", e.EXIT_PCT, e.EXIT_PERIOD_MS, e.EXIT_MS),
            "engines on": ("sine", "y", e.ENGINES_PCT, e.ENGINES_ON_PERIOD_MS, e.ENGINES_ON_MS),
            "engines off": ("square", "y", e.ENGINES_PCT, e.ENGINES_OFF_PERIOD_MS,
                            e.ENGINES_OFF_MS),
            "module": ("square", "x", e.MODULE_PCT, e.MODULE_PERIOD_MS, e.MODULE_MS),
            "tool mode": ("square", "y", e.TOOL_MODE_PCT, e.TOOL_MODE_PERIOD_MS, e.TOOL_MODE_MS),
            "jettison": ("square", "y", e.JETTISON_PCT, e.JETTISON_PERIOD_MS, e.JETTISON_MS),
            "tractor throw": ("square", "x", e.TRACTOR_PCT, e.TRACTOR_PERIOD_MS, e.TRACTOR_MS)}


def bench_size(size):
    """Plan 13.7 (P8, R62): an effect's bench size, min(its size, HANDS_OFF_PCT)."""
    return min(size, HANDS_OFF_PCT)


class BenchStop(Exception):
    """The bench's own stop, or a step that failed: stop_all, close, write, exit 1."""


class NotStill(BenchStop):
    """The stick was not still within RETURN_WAIT_S before a push."""


class GateRefused(BenchStop):
    """R43: no passed `scale` step for the base as it is set; nothing is sent, exit 7."""


class ScaleLine(Exception):
    """A stop rule of the scale step fired while a value played; the text names it."""


class OffsetLate(Exception):
    """R138 (plan 13.23.13): a stick sample, read after a play's window of `offset`, further from the
    center than that play's late line (`Bench.late_at`: its own peak in the window and MOVED). `t` is
    the sample's clock, `far` its distance (a fraction of travel, the larger of the two axes). Not a
    BenchStop: the step's own stop, caught in step_offset, which sends stop_all before anything else.
    Plan 13.23.14 raises it for its own late cases too, with `where` (OFFSET_LATE_WHERE: "baseline",
    "window", "before", "echo", "missing") and `what` (the play it is about, when not the watched
    one); `far` is then None or the stick's distance, and `detail` a few figures for the record."""

    def __init__(self, t, far, where=None, what=None, **detail):
        super().__init__("late (%s)" % where if where else
                         "the stick %.2f %% of travel out after a play's window" % (far * 100.0))
        self.t, self.far, self.where, self.what, self.detail = t, far, where, what, detail


class GripStop(Exception):
    """`grip` ended by one of plan 13.22.5's stops, or before a hold ("not held", "not at rest",
    "no base pull", "motor full", "noisy"); `word` is the record's word for it."""

    def __init__(self, word):
        super().__init__(word)
        self.word = word


class _GripHold:
    """The state of one direction of `grip` (plan 13.22.5) while its loop runs."""

    def __init__(self, axis, index, center, now):
        self.axis, self.i, self.c = axis, index, center
        self.held, self.t_hold, self.d_hold, self.arrive = False, None, None, None
        self.B0, self.toward, self.noise = None, 1.0, 0.0       # noise: percent of torque
        self.last_pass, self.last_report, self.sample = None, now, None
        self.trip = self.away = 0
        self.level_start = self.last_send = self.level_last_send = self.last_n = None
        self.reads = []                 # (t, reading on the axis, place or None)


def scales_missing():
    """The full scales the bench needs, by name, that are None ([] when every one is set)."""
    from . import moza
    out = ["moza.FULL_SCALE[%r]" % k for k, v in sorted(moza.FULL_SCALE.items()) if v is None]
    if moza.PERIOD_RAW_PER_MS is None:
        out.append("moza.PERIOD_RAW_PER_MS")
    return out


def newest_scale(folder, fake, exclude=None):
    """(path, scale step) of the newest result file in `folder` that has a `scale` step and the
    same `fake` flag, or None. Files that do not read as a result are passed over."""
    best = None
    skip = Path(exclude).resolve() if exclude is not None else None
    for path in Path(folder).glob("*.json"):
        if skip is not None and path.resolve() == skip:
            continue
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
            mtime = path.stat().st_mtime
        except (OSError, ValueError):
            continue
        step = r.get("steps", {}).get("scale") if isinstance(r, dict) else None
        if not isinstance(step, dict) or r.get("fake") is not fake:
            continue
        if best is None or mtime > best[0]:
            best = (mtime, path, step)
    return None if best is None else (best[1], best[2])


def gate_word(step, info):
    """None when a scale step opens the gate for a base that reads `info` (None: not compared),
    else why not, in fixed words."""
    from .moza import FULL_SCALE, RAW_CEILING
    if not step.get("passed"):
        return "the newest scale step did not pass"
    if step.get("found") not in ("32767", "weaker"):           # ruling T846 D6
        return "the newest scale step did not find the unit"
    if step.get("full_scale") != FULL_SCALE.get("magnitude") or \
            step.get("raw_ceiling") != RAW_CEILING:
        return "scale has not passed at this ceiling"
    if info is not None and step.get("info") != info:
        return "the base's settings differ from the newest passed scale step's"
    return None


def ladder_word(step):
    """Plan 4.9 Y3, R50: None when a scale record's ladder can be carried forward by `period`,
    else why not, in fixed words, checked in this order: the ceiling, the outcome (passed, or
    failed on a "period:" rule only), every push back, and the ladder's checks worked out again
    from the record (`_scale_checks` on a copy, with the record's own torque noise) with `found`
    "32767". Reads only; the record is not changed."""
    import copy
    from .moza import FULL_SCALE, RAW_CEILING
    if step.get("full_scale") != FULL_SCALE.get("magnitude") or \
            step.get("raw_ceiling") != RAW_CEILING or step.get("cap_pct") != cap():
        return "the newest scale step was made at another ceiling"
    rule = step.get("failed_rule")
    if step.get("passed") is not True and not (isinstance(rule, str) and rule.startswith("period:")):
        return "the newest scale step failed on its ladder"
    rows = step.get("values")
    if not isinstance(rows, list) or not all(isinstance(v, dict) for v in rows):
        return "the newest scale step's ladder does not check: its values do not read"
    if any(v.get("push") is not None and v.get("back") is not True for v in rows):
        return "a push of the newest scale step did not come back"
    again = copy.deepcopy(step)
    try:
        why = _scale_checks(again, (again.get("rest") or {}).get("torque_noise") or 0.0)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        why = "its values do not read"
    if why is None and again.get("found") != "32767":
        why = "found %s" % again.get("found")
    return None if why is None else "the newest scale step's ladder does not check: %s" % why


def period_share(rows):
    """Plan 4.9 Y1: of one axis's ladder rows, the highest share whose push was sent and did not
    move the stick (its peak under PERIOD_STILL, on either axis; a push with no peak is not taken as
    still); else the rows' lowest share."""
    still = [v["share"] for v in rows if v.get("push") is not None
             and isinstance(v["push"].get("peak"), (int, float)) and v["push"]["peak"] < PERIOD_STILL]
    return max(still) if still else min(v["share"] for v in rows)


# -- the stand-ins for --fake ---------------------------------------------------------------------

class SimClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeBenchBase(base.FakeBase):
    """FakeBase with the bench's push, damper and torque reading, under the same refusals as
    moza.BenchBase. The torque: a push or a square of p % reads p / 100 x moza.FULL_TORQUE on its
    axis while it is live (raw / 4 counts, as the real base reads; so --fake finds the scale
    "32767"), on top of a rest level (`rest_level`, which a step must measure) and a little noise.
    A test may make each read cost `read_s` on the simulated clock (the value is taken at the read's
    end) and play a periodic's reading at another period (`period_map`, plan 4.9 AE).
    `resend` (plan 4.10 AO) says what a send to a slot that holds an effect does: "extends" (the
    default, as the real base's update-then-start does) starts the effect's life again; "ignored"
    changes nothing while the slot holds an effect (until stop, stop_all or close); "gap" leaves a
    live effect's life as it stands, and a send after its end starts a new effect. An effect shorter
    than `min_play_ms` reads as no torque. It holds nothing itself: a `--fake` child takes the real
    `hold` on its `--lock` file (`run_child`, plan 13.18 L7). With `trace`, every periodic's and
    constant's end is appended to it, with its kind, axis and size (the kill step).

    Plan 13.17.4 V8, test knobs that let the fake show what the base showed, all off by default:
    `overplay_ms`, every periodic's reading goes on that long past its duration (negative: it ends
    that much early); `hold` = (share, ms), after a periodic's reading ends, the reading on its axis
    holds that share of its command on the side opposite to its last half period, falling in a
    straight line to 0 over `ms`; `rest_drift` = {axis: amount}, that axis's resting reading moves
    by the amount after each periodic's reading ends. Only the torque reading moves with them, not
    the stick. Plan 13.20 BR3 (R99), off by default: `miss_short` = n, the first n periodics
    shorter than SHORT_BURST_MS give no reading on either axis (the reads missed them).
    Bench step J6 (T762), off by default: `reader_cut` = "open" or "close" with `readers`, the file a
    `--fake` reader child appends its calls to (`run_reader`): at each such call's start every
    periodic then playing stops being read, as a reader that stopped the base's effects would leave
    it; a send after it plays again (as the real base's update-then-start would, `resend`).

    Plan 13.23.16 (R158), two knobs for `offset`, off by default (`{}`), that move only the torque
    reading (not the stick, not OffsetSpring.log, not any account of pull). A force effect is a
    constant or a raw spring; it sounds as `sounding` says (from its lagged onset to its lagged end,
    or to the stop, close or new send in its slot that ended it; one canceled before its onset never
    sounded). `rest_walk` = {axis: {"levels": (pct, ...), "ms": 200}}: when the k-th force effect on
    the axis that sounded stops sounding (k counted in the order they stop), the axis's resting
    reading starts for levels[(k - 1) % len(levels)] percent of full torque above `rest_level`, in a
    straight line from where it then is, over `ms` (0: at once). `rest_give` = {axis: (pct,
    start_ms, ms)}: while a force effect sounds on the axis, the resting reading moves against that
    effect's own reading (the other sign: a constant's magnitude, a raw spring's OffsetSpring pull)
    by `pct` percent of full torque, in a straight line over `ms` from `start_ms` after its onset,
    holds there while it sounds, and moves back over `ms` once it stops; it adds to the walk.
    Plan 13.23.17 (R160), a third, off by default: `rest_rebound` = {axis: (ratio, start_ms, ms,
    from_pct)}: while a force effect whose own pull (a constant's magnitude, a raw spring's
    OffsetSpring pull, by size) is `from_pct` percent of torque or more sounds on the axis, the
    resting reading moves against that effect's own reading by `ratio` times its size, in a
    straight line over `ms` from `start_ms` after its onset, holds, and moves back over `ms` once it
    stops sounding (K7a #2's play 7: about (2.5, 30, 110, 4.0)); it adds to the other two."""

    def __init__(self, clock, trace=None):
        super().__init__(clock)
        self._trace = trace
        self.rest_level = {"x": -0.008, "y": 0.0045}     # as the real base's wander (plan 4.6)
        self.torque_factor = 1.0                          # a test: more or less torque per raw unit
        self.gain = lambda e: 1.0           # a test: a factor on one live effect's reading (base.Live)
        self.read_s = 0.0           # a test: what one torque() call costs on the simulated clock
        self.period_map = lambda period_ms: period_ms     # a test: the period a reading plays at
        self.resend = "extends"
        self.min_play_ms = 0
        self.overplay_ms, self.hold, self.rest_drift = 0, None, {}      # plan 13.17.4 V8
        self.miss_short = 0                                             # plan 13.20 BR3 (R99)
        self._missed = 0            # short periodics given no reading so far (miss_short)
        self._played = []           # every periodic started: [Live, the time its reading stops]
        self.reader_cut, self.readers = None, None                      # bench step J6 (T762)
        self._readers_seen = 0      # the lines of `readers` already applied
        self.held = None            # `grip` (plan 13.22): a HeldTorque, the reading with a hand on
        self.offset = None          # `offset` (plan 13.23): an OffsetSpring, a spring's moved center
        # plan 13.23.14 (R140): `lag_s`, every constant and raw spring starts (and ends) that late; a
        # spring's OffsetSpring.lag_s adds to it. `stop_cancels` False: a stop leaves an effect that
        # has not started yet to play its whole life when its time comes (`_pending`); True, the
        # default, cancels it. Both off by default: every other step's reading is as before.
        self.lag_s, self.stop_cancels, self._pending = 0.0, True, []
        # plan 13.23.16 (R158): the two knobs, and every force effect started as [Live, the time it
        # starts sounding, the time it stops] (the end settled at each stop: `_settle`)
        self.rest_walk, self.rest_give, self._forces = {}, {}, []
        self._forces_seen, self._walk_open, self._give_open, self._walk_at = 0, {}, {}, {}
        self.rest_rebound, self._rebound_open = {}, {}                  # plan 13.23.17 (R160)

    def lag_of(self, e):
        """How late effect `e` starts and ends (plan 13.23.14): `lag_s`, and a raw spring also its
        OffsetSpring's own `lag_s`."""
        extra = self.offset.lag_s if self.offset is not None and e.kind == "spring_raw" else 0.0
        return self.lag_s + extra

    def sounding(self, t):
        """The effects the reading and the stick feel at `t`: each live or pending one inside its
        own lagged life (with no lag and none pending, exactly live(t)'s)."""
        return [e for e in list(self._live.values()) + self._pending
                if e.start + self.lag_of(e) <= t < e.end + self.lag_of(e)]

    def _pend(self, slots, t):
        """Before a stop of `slots` at `t`: under `stop_cancels` False, an effect there that has not
        started yet is kept to play later (`_pending`); a pending one that has started is stopped."""
        self._pending = [e for e in self._pending
                         if e.slot not in slots or e.start + self.lag_of(e) > t]
        if not self.stop_cancels:
            self._pending += [e for s, e in self._live.items()
                              if s in slots and e.start + self.lag_of(e) > t]

    def _kept(self, slot, t):
        """True when a send to `slot` at `t` must leave the slot's effect as it is (`resend`)."""
        e = self._live.get(slot)
        if e is None or self.resend == "extends":
            return False
        return True if self.resend == "ignored" else e.start <= t < e.end

    def _start(self, t, method, args, live):
        if self._kept(live.slot, t):
            base.check_command(live.kind, live.slot, live.axis, live.magnitude, live.period_ms,
                               live.duration_ms, wave=live.wave, coefficient=live.coefficient)
            self.calls.append(base.Call(t, method, args, "ok", self._sums(t)))
            return
        prev = self._live.get(live.slot)
        super()._start(t, method, args, live)
        self._replaced(prev, t)
        self._settle(t)

    def _settle(self, t):
        """Plan 13.23.16 (R158), after a stop, a close or a new effect in a slot at `t`: a force
        effect that is no longer live or pending stops sounding at `t`, or, when its onset had not
        come, never sounded (its end set to its onset), exactly as `sounding` then reads it."""
        here = {id(e) for e in list(self._live.values()) + self._pending}
        for f in self._forces:
            if f[2] > t and id(f[0]) not in here:
                f[2] = t if f[1] <= t else f[1]

    def _force_sign(self, e):
        """The sign of a force effect's own reading: a constant's magnitude, a raw spring's
        OffsetSpring pull (0 with none)."""
        if e.kind == "constant":
            v = e.magnitude
        else:
            v = self.offset.pull_of(e) if self.offset is not None else 0.0
        return (v > 0) - (v < 0)

    def _rest_moves(self, t, out):
        """Plan 13.23.16 (R158): `rest_walk`'s level and `rest_give`'s give at `t`, added to `out`
        (reading units). Each force effect is taken once into each axis's open lists; the walk's
        ends are final once at or before `t` (a later stop comes at a later clock)."""
        from .moza import FULL_TORQUE
        for f in self._forces[self._forces_seen:]:
            self._walk_open.setdefault(f[0].axis, []).append(f)
            self._give_open.setdefault(f[0].axis, []).append(f)
            self._rebound_open.setdefault(f[0].axis, []).append(f)
        self._forces_seen = len(self._forces)

        def ramp(x, a, m):              # 0 before a, 1 from a + m, a straight line between
            return 0.0 if x < a else 1.0 if m <= 0 or x >= a + m else (x - a) / m
        for axis, walk in self.rest_walk.items():
            n, (t0, a, b) = self._walk_at.get(axis, (0, (0.0, 0.0, 0.0)))
            m = walk.get("ms", 200) / 1000.0
            opened = [f for f in self._walk_open.get(axis, []) if f[2] > f[1]]   # sounded or will
            for f in sorted((f for f in opened if f[2] <= t), key=lambda f: f[2]):
                n += 1
                cur = a + (b - a) * ramp(f[2], t0, m)
                level = walk["levels"][(n - 1) % len(walk["levels"])] / 100.0 * FULL_TORQUE
                t0, a, b = f[2], cur, level
            self._walk_open[axis] = [f for f in opened if f[2] > t]
            self._walk_at[axis] = (n, (t0, a, b))
            out[axis] += a + (b - a) * ramp(t, t0, m)
        for axis, (pct, start_ms, ms) in self.rest_give.items():
            m, keep = ms / 1000.0, []
            for f in self._give_open.get(axis, []):
                if f[2] <= f[1]:
                    continue                        # canceled before its onset: never sounded
                keep.append(f)
                if t < f[1]:
                    continue                        # not sounding yet
                a = f[1] + start_ms / 1000.0
                g = ramp(t, a, m) if t < f[2] else \
                    ramp(f[2], a, m) * (1.0 - ramp(t, f[2], m))
                if t >= f[2] + max(m, 0.0):
                    keep.pop()                      # back at its level for good
                out[axis] -= self._force_sign(f[0]) * pct / 100.0 * FULL_TORQUE * g
            self._give_open[axis] = keep
        for axis, (ratio, start_ms, ms, from_pct) in self.rest_rebound.items():   # plan 13.23.17
            m, keep = ms / 1000.0, []
            for f in self._rebound_open.get(axis, []):
                if f[2] <= f[1]:
                    continue                        # canceled before its onset: never sounded
                size = abs(f[0].magnitude) if f[0].kind == "constant" else \
                    abs(self.offset.pull_of(f[0])) if self.offset is not None else 0.0
                if size < from_pct:
                    continue                        # too small to break the stick free
                keep.append(f)
                if t < f[1]:
                    continue
                a = f[1] + start_ms / 1000.0
                g = ramp(t, a, m) if t < f[2] else \
                    ramp(f[2], a, m) * (1.0 - ramp(t, f[2], m))
                if t >= f[2] + max(m, 0.0):
                    keep.pop()
                out[axis] -= self._force_sign(f[0]) * ratio * size / 100.0 * FULL_TORQUE * g
            self._rebound_open[axis] = keep

    def _replaced(self, prev, t):
        """A played periodic `prev` whose slot now holds another effect stops being read at `t`."""
        for p in self._played:
            if p[0] is prev and p[1] > t:
                p[1] = t

    def _reader_cuts(self):
        """Bench step J6's knob (T762): each new whole line "<call> <start> <end>" of `readers` whose
        call is `reader_cut` stops, at its start, every played periodic live then."""
        if self.reader_cut is None or self.readers is None:
            return
        try:
            lines = Path(self.readers).read_text(encoding="utf-8").split("\n")[:-1]   # whole lines
        except OSError:
            return
        for line in lines[self._readers_seen:]:
            words = line.split()
            if len(words) == 3 and words[0] == self.reader_cut:
                t = float(words[1])
                for p in self._played:
                    if p[0].start <= t < p[1]:
                        p[1] = t
        self._readers_seen = len(lines)

    def _traced(self, slot):
        if self._trace is not None and slot in self._live:
            e = self._live[slot]
            with open(str(self._trace), "a", encoding="utf-8") as f:
                f.write("%.6f %s %s %s\n" % (e.end, e.kind, e.axis, e.magnitude))

    def _cut(self, slots, t):
        """The played periodics now live in `slots` stop being read at `t` (a stop, a close, or a
        new effect in their slot)."""
        for p in self._played:
            if p[0].slot in slots and self._live.get(p[0].slot) is p[0] and p[1] > t:
                p[1] = t

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        before = self._live.get(slot)
        super().periodic(slot, wave, axis, magnitude, period_ms, duration_ms)
        e = self._live.get(slot)
        if e is not before and e is not None:
            if duration_ms < SHORT_BURST_MS and self._missed < self.miss_short:
                self._missed += 1           # 13.20 BR3's knob: this play is not in the reading
            else:
                self._played.append([e, e.end + self.overplay_ms / 1000.0])
        self._traced(slot)

    def stop(self, slot):
        self._cut((slot,), self.clock())
        self._pend((slot,), self.clock())
        super().stop(slot)
        self._settle(self.clock())

    def stop_all(self):
        self._cut(tuple(self._live), self.clock())
        self._pend(tuple(self._live) + tuple(e.slot for e in self._pending), self.clock())
        super().stop_all()
        self._settle(self.clock())

    def close(self):
        self._cut(tuple(self._live), self.clock())
        self._pending = []
        super().close()
        self._settle(self.clock())

    def _extra(self, kind, args, slot, axis, magnitude, duration_ms, coefficient, check):
        t = self._enter(kind, args)
        self._need_open(t, kind, args)
        try:
            check()
        except base.Refused:
            self.calls.append(base.Call(t, kind, args, "refused", None))
            raise
        if not self._kept(slot, t):
            prev = self._live.get(slot)
            e = self._live[slot] = base.Live(slot, kind, None, axis, magnitude, None, duration_ms,
                                             coefficient, t, t + duration_ms / 1000.0)
            self._replaced(prev, t)
            self._settle(t)
            if kind in ("constant", "spring_raw"):      # plan 13.23.16 (R158): a force effect
                self._forces.append([e, e.start + self.lag_of(e), e.end + self.lag_of(e)])
        self.calls.append(base.Call(t, kind, args, "ok", self._sums(t)))

    def constant(self, slot, axis, magnitude, duration_ms):
        from .moza import check_constant
        self._extra("constant", (slot, axis, magnitude, duration_ms), slot, axis, magnitude,
                    duration_ms, None, lambda: check_constant(slot, axis, magnitude, duration_ms))
        self._traced(slot)

    def damper(self, slot, axis, coefficient, saturation, duration_ms):
        self._extra("damper", (slot, axis, coefficient, saturation, duration_ms), slot, axis,
                    saturation, duration_ms, coefficient,
                    lambda: base.check_command("spring", slot, axis, saturation, None, duration_ms,
                                               coefficient=coefficient))

    def damper_raw(self, slot, axis, raw_coefficient, raw_saturation, duration_ms):
        """BenchBase.damper_raw's stand-in (the lead's ruling A2 on stage G-B): its refusals
        (_check_spring_raw's), then a live effect of kind "damper_raw" whose magnitude is the raw
        saturation and coefficient the raw coefficient. Like `damper`, it moves no fake stick."""
        from .moza import BenchBase
        self._extra("damper_raw", (slot, axis, raw_coefficient, raw_saturation, duration_ms), slot,
                    axis, raw_saturation, duration_ms, raw_coefficient,
                    lambda: BenchBase._check_spring_raw(slot, axis, raw_coefficient, raw_saturation,
                                                       duration_ms))

    def spring_raw(self, slot, axis, raw_coefficient, raw_saturation, duration_ms, center=0):
        """BenchBase.spring_raw's stand-in (plan 13.22.4 G7): its refusals, then a live effect of
        kind "spring_raw" whose magnitude is the raw saturation and coefficient the raw coefficient.
        A `center` that is not 0 (plan 13.23, R131) is the call's sixth argument in `calls` and goes
        to the `offset` knob (an OffsetSpring), which alone gives it a pull."""
        from .moza import BenchBase
        args = (slot, axis, raw_coefficient, raw_saturation, duration_ms) + \
            ((center,) if not (type(center) is int and center == 0) else ())
        self._extra("spring_raw", args, slot, axis, raw_saturation, duration_ms, raw_coefficient,
                    lambda: BenchBase._check_spring_raw(slot, axis, raw_coefficient, raw_saturation,
                                                       duration_ms, center))
        if center and self.offset is not None and slot in self._live:
            self.offset.note(self._live[slot], center)

    def torque(self):
        """The base protocol's read (plan 13.6): {"x", "y"}, as torque_xy reads it."""
        tx, ty = self.torque_xy()
        return {"x": tx, "y": ty}

    def torque_xy(self):
        from .moza import FULL_TORQUE
        if not self.opened:
            raise base.BaseUnavailable("closed")
        self._reader_cuts()                 # bench step J6's knob, off by default
        if self.read_s:                     # the read takes its time (the real one about 17 ms)
            self.clock.sleep(self.read_s)
        t = self.clock()
        out = dict(self.rest_level)
        for axis, amount in self.rest_drift.items():                     # V8: the rest moves
            out[axis] += amount * sum(1 for e, stop in self._played if stop <= t)
        if self.rest_walk or self.rest_give or self.rest_rebound:    # R158, R160: off by default
            self._rest_moves(t, out)
        for e in self.sounding(t):          # live(t)'s, unless a test lags them (plan 13.23.14)
            if e.kind == "constant" and e.duration_ms >= self.min_play_ms:
                out[e.axis] += e.magnitude / 100.0 * FULL_TORQUE * self.torque_factor * self.gain(e)
        for p in self._played:         # a test may swap a live effect for a copy with another end
            cur = self._live.get(p[0].slot)
            if cur is not None and cur is not p[0] and cur.kind == "periodic" and \
                    cur.start == p[0].start:
                p[0], p[1] = cur, cur.end + self.overplay_ms / 1000.0
        hold_s = self.hold[1] / 1000.0 if self.hold else 0.0
        for e, stop in self._played:     # a periodic reads from its start to its stop (V8 overplay)
            if e.duration_ms < self.min_play_ms or not e.start <= t < stop + hold_s:
                continue                                  # a test: too short for the base to play
            size = e.magnitude / 100.0 * FULL_TORQUE * self.torque_factor * self.gain(e)
            per = self.period_map(e.period_ms) / 1000.0
            if t >= stop:                # V8 hold: opposite to the last half period, falling to 0
                last = math.sin(2 * math.pi * (stop - e.start - 1e-6) / per)
                out[e.axis] += (-1.0 if last >= 0 else 1.0) * self.hold[0] * size * \
                    (1 - (t - stop) / hold_s)
                continue
            phase = math.sin(2 * math.pi * (t - e.start) / per)
            out[e.axis] += (size if phase >= 0 else -size) if e.wave == "square" else size * phase
        if self.held is not None:           # `grip`: the base's own pull and the springs, held
            self.held.add(self, t, out)
        if self.offset is not None:         # `offset`: a spring with a moved center, as a push
            for axis in ("x", "y"):
                out[axis] += self.offset.pull(self, axis, t) / 100.0 * FULL_TORQUE * \
                    self.torque_factor
        n = 0.0005 * math.sin(t * 7333.0)
        return out["x"] + n, out["y"] - n


class SimStick:
    """A stick for --fake. A push of p % settles at `response(p)` of travel (p x 0.2 % unless a test
    sets another), less by an added spring, after an overshoot of `overshoot` that decays in 30 ms;
    a test may scale the n-th push of this stick (`push_factors`, `overshoots`, from 0). A periodic
    effect of m % moves it +-m x 0.08 % (a square as a square, a sine as a sine) times
    `follow(period_ms)`: 1 from 50 ms up, 0 below (the real base shows no 25 ms square, plan 4.6);
    `period_map` (a test) plays it at another period. `trace`: the effects' ends a child wrote (the
    kill step), the child's push holding y `child_amp` out while one is live (plan 4.10 AO). A
    little noise.

    After a push ends (plan 4.8 Y) the stick is home at once, unless a test sets how it comes back:
    `home_s`, a straight line from where the push left it to its rest place over that long;
    `park(left)`, the rest place (a fraction of travel, signed with the push) for a push that left
    it `left` out, 0 by default; `swing` = (amplitude, seconds, period s), a swing through the center
    of that amplitude for that long (in place of `home_s`), then the rest place."""

    def __init__(self, clock, fake=None, trace=None, center=(0.5, 0.5)):
        self.clock, self.fake, self.trace, self.center = clock, fake, trace, center
        self.bump = None                    # a test sets (axis, travel) to move the stick
        self.response = lambda p: p * 0.002
        self.follow = lambda period_ms: 1.0 if period_ms >= 50 else 0.0
        self.period_map = lambda period_ms: period_ms
        self.overshoot, self.overshoots, self.push_factors = 0.15, None, None
        self.child_amp = 0.008
        self.spring_gain = 3.0              # a test: below 0, an added spring pushes away (4.10 AO)
        # plan 13.7: an added spring of coefficient c pulls back with spring_k x c / 100 % of torque
        # per unit of travel up to its level, raw x 100 / spring_unit % (it levels); spring_unit None:
        # the spring_gain stiffness, which never levels
        self.spring_unit, self.spring_k = 10000, 5000.0
        # `coef` (plan 13.22.8): a raw spring (kind "spring_raw": the raw coefficient in
        # `coefficient`, the raw saturation in `magnitude`) acts as the same spring in percent
        # (`_spring_pct`); `coef_top`, the largest raw coefficient the base takes (None: all; a
        # larger one acts as it); `wobble(raw coefficient)`, a swing's amplitude (a fraction of
        # travel, 0 none) on the spring's axis while a raw spring of it is live, period WOBBLE_S
        self.coef_top, self.wobble = None, lambda raw_coefficient: 0.0
        self.home_s, self.park, self.swing = 0.0, lambda left: 0.0, None
        # `grip` (plan 13.22): a FakeHand holds the stick where its script says, whatever the forces
        # (its `displacement(t)`); `mute`, [(from, to)] clock spans with no HID report (poll None)
        self.hand, self.mute = None, []
        self._starts = []
        self._pushes = {}                   # start: the push and, once it has ended, its return

    def _nth(self, values, n, default):
        return values[n] if values is not None and n < len(values) else default

    def _after(self, p, t):
        """A push's displacement `t - ended` after its end (plan 4.8 Y); None once it is at its
        rest place for good."""
        dt = t - p["ended"]
        if self.swing is not None:
            amp, span, period = self.swing
            if dt < span:
                return p["sign"] * amp * math.cos(2 * math.pi * dt / period)
        elif dt < self.home_s:
            return p["rest"] + (p["left"] - p["rest"]) * (1 - dt / self.home_s)
        return p["rest"] if p["rest"] else None

    WOBBLE_S = 0.08

    def _spring_pct(self, spring):
        """(coefficient %, saturation %) of a live spring: a raw one's in the percents of
        moza.FULL_SCALE, read at use (a coefficient's raw 10,000 is 100 %, and since stage G-B a
        saturation's raw 32,767), its coefficient cut at `coef_top`."""
        from .moza import FULL_SCALE
        if spring.kind != "spring_raw":
            return spring.coefficient, spring.magnitude
        c = spring.coefficient if self.coef_top is None else min(spring.coefficient, self.coef_top)
        return (c * 100.0 / FULL_SCALE["coefficient"],
                spring.magnitude * 100.0 / FULL_SCALE["saturation"])

    def _sprung(self, push, settled, spring):
        """Where a push of `push` % (alone it settles at `settled`) settles under `spring`."""
        from .moza import FULL_SCALE
        coefficient, saturation = self._spring_pct(spring)
        slope = settled / push if push else 0.0
        level = saturation * FULL_SCALE["saturation"] / float(self.spring_unit)
        k = self.spring_k * coefficient / 100.0
        d = slope * push / (1 + slope * k)
        return slope * max(push - level, 0.0) if k * d > level else d

    def poll(self):
        t = self.clock()
        if any(a <= t < b for a, b in self.mute):
            return None
        pos = {"x": self.center[0], "y": self.center[1]}
        held = self.hand.displacement(t) if self.hand is not None else {}
        live = () if self.fake is None or not self.fake.opened else \
            self.fake.sounding(t) if hasattr(self.fake, "sounding") else self.fake.live(t).values()
        springs = {e.axis: e for e in live if e.kind in ("spring", "spring_raw")}
        now_live = set()
        for e in live:
            if e.kind == "constant":
                if e.start not in self._starts:
                    self._starts.append(e.start)
                n = self._starts.index(e.start)
                s = springs.get(e.axis)
                over = self._nth(self.overshoots, n, self.overshoot)
                settled = self.response(abs(e.magnitude)) * self._nth(self.push_factors, n, 1.0)
                if s is not None and self.spring_unit is not None:      # plan 13.7: it levels
                    settled, stiff = self._sprung(abs(e.magnitude), settled, s), 1
                else:
                    c, sat = self._spring_pct(s) if s else (0.0, 0.0)
                    stiff = 1 + (self.spring_gain * c / 100.0 * sat / 10.0 if s else 0)
                shape = 1 + over * math.exp(-(t - e.start) / 0.03)
                here = math.copysign(settled * shape, e.magnitude) / stiff
                pos[e.axis] += here
                now_live.add(e.start)
                self._pushes[e.start] = {"axis": e.axis, "sign": math.copysign(1.0, e.magnitude),
                                         "left": here, "end": e.end, "ended": None}
            elif e.kind == "periodic":
                phase = math.sin(2 * math.pi * (t - e.start) / (self.period_map(e.period_ms) / 1000.0))
                wave = (1.0 if phase >= 0 else -1.0) if e.wave == "square" else phase
                pos[e.axis] += e.magnitude * 0.0008 * self.follow(e.period_ms) * wave
            elif e.kind == "spring_raw":            # `coef`'s knob: a spring the stick swings under
                pos[e.axis] += self.wobble(e.coefficient) * math.sin(
                    2 * math.pi * (t - e.start) / self.WOBBLE_S)
        off = getattr(self.fake, "offset", None) if self.fake is not None and self.fake.opened \
            else None
        if off is not None:                     # `offset` (plan 13.23): it moves the stick as a push
            for axis in ("x", "y"):
                p = off.pull(self.fake, axis, t, log=False)
                if p:
                    pos[axis] += math.copysign(self.response(abs(p)), p)
                    off.log.append((t, axis, p))    # the fake's account between reads too (T779)
        for start, p in list(self._pushes.items()):          # the pushes that have ended
            if start in now_live:
                continue
            if p["ended"] is None:
                p["ended"] = min(p["end"], t)
                p["rest"] = p["sign"] * self.park(abs(p["left"]))
            d = self._after(p, t)
            if d is None:
                del self._pushes[start]
            else:
                pos[p["axis"]] += d
        if self.trace is not None and _trace_end(self.trace) > t:     # the child's push holds y out
            pos["y"] += self.child_amp
        if self.bump is not None:
            pos[self.bump[0]] += self.bump[1]
        for axis, d in held.items():            # the hand's place, whatever the forces
            pos[axis] = (self.center[0] if axis == "x" else self.center[1]) + d
        n = 0.0002 * math.sin(t * 7919.0)
        return t, pos["x"] + n, pos["y"] - n


def _trace_end(path):
    """The end of the last effect a child wrote to its trace (the first word of the last line)."""
    try:
        lines = Path(path).read_text(encoding="utf-8").split("\n")
        lines = [ln for ln in lines if ln.strip()]
        return float(lines[-1].split()[0]) if lines else 0.0
    except (OSError, ValueError):
        return 0.0


class FakeHand:
    """--fake's hand for `grip` (plan 13.22, the G-A brief). It moves the stick by a script of moves,
    each started by a line the step says (heard through GripConsole's `cue`): {"cue": (key, axis),
    "after": s, "axis", "to": a signed fraction of travel, "over": s, "drift": a fraction of travel a
    second toward the center while it holds, "until": "done" (hold until the `done` line, then come
    home over "back" s and let go), or seconds after arriving (let go at once there), or {"phase":
    name, "nth": n, "after": s} (let go at once that long into the n-th, from 1, entry `phase` of the
    step's phase log `phases()`), or None (hold for good)}. While it holds, the stick's place is the
    script's, whatever the forces (SimStick); once it has let go the fake's free stick takes over.
    With no script: a clean hold at 49.8 % of travel in each direction of GRIP_MOVES (-1 for BACK
    and LEFT), timed from the step's own `move` lines. `released` lists the times it let go."""
    DEFAULT_TO = -0.498

    def __init__(self, clock, script=None):
        self.clock = clock
        self.script = [dict(m) for m in script] if script is not None else [
            {"cue": ("move", axis), "after": 0.5, "axis": axis, "to": self.DEFAULT_TO, "over": 3.0,
             "until": "done", "back": 3.0} for axis, _ in GRIP_MOVES]
        self.heard = []                 # (key, axis, t) of every line said
        self.phases = lambda: []        # the step's phase log: [(axis, phase, t)]
        self.released = []

    def cue(self, key, axis):
        self.heard.append((key, axis, self.clock()))

    def _heard(self, key, axis=None, after=None):
        return next((t for k, a, t in self.heard if k == key and (axis is None or a == axis)
                     and (after is None or t >= after)), None)

    def _let_go(self, m, tc, arrive):
        """(the time this move lets go or None, its way home in seconds or None)."""
        until = m.get("until")
        if until == "done":
            td = self._heard("done", None, tc)
            return (None if td is None else td + 0.3), m.get("back", 3.0)
        if isinstance(until, dict):
            hits = [p[2] for p in self.phases() if p[1] == until["phase"] and p[2] >= tc]
            n = until.get("nth", 1)
            return (hits[n - 1] + until.get("after", 0.0) if len(hits) >= n else None), None
        return (None if until is None else arrive + until), None

    def displacement(self, t):
        """{axis: displacement} while the hand holds the stick at `t`, else {}."""
        for m in self.script:
            tc = self._heard(*m["cue"])
            if tc is None or t < tc + m.get("after", 0.0):
                continue
            start = tc + m.get("after", 0.0)
            arrive, to = start + m.get("over", 0.0), m["to"]
            if t < arrive:
                return {m["axis"]: to * (t - start) / (arrive - start)}
            let_go, back = self._let_go(m, tc, arrive)

            def held_at(u):
                return to - math.copysign(m.get("drift", 0.0) * (u - arrive), to)
            if let_go is None or t < let_go:
                return {m["axis"]: held_at(t)}
            if back and t < let_go + back:
                return {m["axis"]: held_at(let_go) * (1 - (t - let_go) / back)}
            end = let_go + (back or 0.0)
            if end not in self.released:
                self.released.append(end)
        return {}


class HeldTorque:
    """--fake's torque reading with a hand on the stick (plan 13.22, the G-A brief), added to
    FakeBenchBase's reading: on each axis, toward the center, the base's own pull at the place
    (`base_slope` % of torque per percent of travel up to `base_top`, plus `base_ramp` % a second
    from the first read at GRIP_AT_STOP or more) and each live spring's min(c / 100 x k x |d|, raw
    saturation x 100 / unit) (c its coefficient in percent, k per axis: percent of torque per percent
    of travel at coefficient 100, H3's slopes), clipped at the motor's full
    torque, signed `reading_sign` x the place's sign, with Gaussian noise `noise` (raw, seeded).
    Knobs: `dead` (the reading never shows the spring), `sign` -1 (the spring pulls away from the
    center), `jump` = (c, f) (above coefficient c the pull is f times larger), `keep_ms` (a spring
    lives that long past its duration), `lag_s` (the reading lags the commands). `log`: (t, axis,
    the springs' true pull) at every read with a spring live: the fake's own account (R115)."""

    def __init__(self, place, k=None, unit=32767, base_slope=1.5, base_top=72.0, noise=0.0, seed=7):
        import random
        self.place = place
        self.k = dict(k or {"y": 0.38, "x": 0.78})
        self.unit, self.base_slope, self.base_top = unit, base_slope, base_top
        self.noise, self.rng = noise, random.Random(seed)
        self.base_ramp, self.reading_sign = 0.0, 1.0
        self.dead, self.sign, self.jump, self.keep_ms, self.lag_s = False, 1.0, None, 0, 0.0
        self.log = []
        self._held_since = {}

    def springs(self, fake, t, axis, d_pct):
        """(the springs' true pull on `axis` at `t`, percent of torque; whether one is live)."""
        from .moza import FULL_SCALE
        total, live, tt = 0.0, False, t - self.lag_s
        for e in fake._live.values():
            if e.axis != axis or e.kind not in ("spring", "spring_raw") or \
                    not e.start <= tt < e.end + self.keep_ms / 1000.0:
                continue
            c, s = (e.coefficient / 100.0, e.magnitude) if e.kind == "spring_raw" else \
                (e.coefficient, e.magnitude * FULL_SCALE["saturation"] / 100.0)
            p = min(c / 100.0 * self.k[axis] * d_pct, s * 100.0 / self.unit)
            if self.jump is not None and c > self.jump[0]:
                p *= self.jump[1]
            total, live = total + self.sign * p, True
        return total, live

    def add(self, fake, t, out):
        from .moza import FULL_TORQUE
        place = self.place(t)
        for axis in ("x", "y"):
            d = place.get(axis, 0.0)
            d_pct = abs(d) * 100.0
            if d_pct >= GRIP_AT_STOP * 100.0:
                self._held_since.setdefault(axis, t)
            pull = min(self.base_slope * d_pct, self.base_top)
            if axis in self._held_since:
                pull += self.base_ramp * (t - self._held_since[axis])
            spring, live = self.springs(fake, t, axis, d_pct)
            if live:
                self.log.append((t, axis, spring))
            total = max(-100.0, min(100.0, pull + (0.0 if self.dead else spring)))
            sign = self.reading_sign * (1.0 if d >= 0 else -1.0)
            out[axis] += sign * total / 100.0 * FULL_TORQUE + \
                (self.rng.gauss(0.0, self.noise) if self.noise else 0.0)


class OffsetSpring:
    """--fake's spring with a moved center (plan 13.23, the G-O brief), on FakeBenchBase's `offset`:
    for each live raw spring whose center is not 0, on its axis, a pull of clip(k x c / 10,000 x
    (cp - d), raw saturation x 100 / unit) percent of torque toward the center place cp = `sign` x
    center / 32767 x 50 x `factor` percent of travel, d the place the stick settles at under it (a push
    of p moves it `travel_pct` x p percent of travel, SimStick's own figure). It reads as a push of its
    size and moves the stick as one (SimStick). Knobs: `k` per axis (percent of torque per percent of
    travel at raw coefficient 10,000), `unit` (the saturation's), `factor` (raw 32,767 is that many
    halves of the travel), `sign` (which way a positive center pulls: not known on the base),
    `ignore` (the center is not taken), `unsigned` (its size is taken, not its sign), `away_after` (from
    that many distinct levels on, the pull is away from the center), `keep_ms` (a spring lives that
    long past its duration), `lag_s` (its onset comes that late, on top of the base's own `lag_s`,
    which lags every effect; a stop before the onset cancels it unless the base's `stop_cancels` is
    False, plan 13.23.14), `rise` = (s, factor) (from s after its onset the pull is that many times
    larger: a reading that rises again late in a play, R141). `log`: (t, axis, the true pull) at
    each torque read with one live: the fake's own account (R132)."""

    def __init__(self, unit=32767, k=None, factor=1.0, sign=1.0):
        self.unit, self.k, self.factor, self.sign = unit, dict(k or OFFSET_FAKE_K), factor, sign
        self.ignore = self.unsigned = False
        self.away_after, self.keep_ms, self.lag_s, self.rise = None, 0, 0.0, None
        self.travel_pct = 0.2
        self.centers, self.levels, self.log = {}, [], []

    def note(self, e, center):
        """A raw spring `e` (base.Live) was sent with `center`."""
        self.centers[(e.slot, e.start)] = center
        key = (e.axis, e.coefficient, e.magnitude, center)
        if key not in self.levels:
            self.levels.append(key)

    def pull(self, fake, axis, t, log=True):
        """The springs' true pull on `axis` at `t`, percent of torque, signed (0 with none live)."""
        total = 0.0
        for e in list(fake._live.values()) + list(getattr(fake, "_pending", [])):
            center = self.centers.get((e.slot, e.start))
            tt = t - (fake.lag_of(e) if hasattr(fake, "lag_of") else self.lag_s)
            if e.axis != axis or e.kind != "spring_raw" or not center or \
                    not e.start <= tt < e.end + self.keep_ms / 1000.0:
                continue
            p = self.pull_of(e)
            if self.rise is not None and tt - e.start >= self.rise[0]:
                p *= self.rise[1]
            total += p
        if log and total:
            self.log.append((t, axis, total))
        return total

    def pull_of(self, e):
        """One raw spring's pull while it lives (before `rise`), percent of torque, signed: 0 for an
        effect sent with no center. `pull` sums it; FakeBenchBase's `rest_give` reads its sign."""
        center = self.centers.get((e.slot, e.start))
        if e.kind != "spring_raw" or not center:
            return 0.0
        cp = 0.0 if self.ignore else \
            self.sign * (abs(center) if self.unsigned else center) / 32767.0 * 50.0 * self.factor
        k = self.k[e.axis] * e.coefficient / 10000.0
        s = e.magnitude * 100.0 / self.unit
        p = max(-s, min(s, k * cp / (1.0 + self.travel_pct * k)))     # where the stick settles
        away = self.away_after is not None and \
            self.levels.index((e.axis, e.coefficient, e.magnitude, center)) >= self.away_after
        return -p if away else p


def fake_grip(bench_obj, stick, script=None, **held):
    """Wire a FakeHand and a HeldTorque into a --fake bench for `grip`: (hand, a function that sets
    each new FakeBenchBase's `held` and its read cost GRIP_FAKE_READ_S). `held`: HeldTorque's keyword
    arguments."""
    hand = FakeHand(bench_obj.clock, script)
    hand.phases = lambda: bench_obj.grip_log
    stick.hand = hand
    bench_obj.grip_console().cue = hand.cue

    def fit(b):
        b.held = HeldTorque(hand.displacement, **held)
        b.read_s = GRIP_FAKE_READ_S
        return b
    return hand, fit


def grip_words(key, axis=None, n=None):
    """A line of GRIP_WORDS as the user reads it (plan 13.22.6): `axis` picks GRIP_MOVES' words."""
    return GRIP_WORDS[key].format(n=n, **(dict(GRIP_MOVES)[axis] if axis is not None else {}))


def grip_count(n):
    """The count's line for `n` seconds left (plan 13.22.15, W1): `count` for 2 and over, `count_one`
    at 1 (and below, which the step never shows: it holds the count at 1 until `done`)."""
    return grip_words("count_one") if n <= 1 else grip_words("count", n=n)


def grip_count_width():
    """The widest line the count can show, 22 down to 1: every count written in place on a console is
    padded to it, so a shorter line leaves nothing of a longer one behind (review T771, F5)."""
    return max(len(grip_count(n)) for n in range(1, GRIP_HOLD_S + 1))


def _beep():
    """A soft system sound (plan 13.22.6): a courtesy, never needed, any error ignored."""
    try:
        import winsound
        winsound.MessageBeep()
    except Exception:           # noqa: BLE001  (no sound module, no device: nothing is lost)
        pass


class GripConsole:
    """What the user reads in a `grip` run (plan 13.22.6, R124): GRIP_WORDS's lines and nothing else.
    To a stream (the bench's stdout) or, with none, to `lines` (a say function, one line a call).
    `count` is written in place once a second on a console (a carriage return, no line feed), and as
    a line every GRIP_COUNT_EVERY_S seconds when the output is not one; the next line ends it. `beep`
    (real runs only) sounds with GRIP_SOUND's lines and every end_ line. `cue` (a fake hand) hears
    each line's key and axis as it is said. Nothing here reads the keyboard (R125)."""

    def __init__(self, stream=None, lines=None, beep=None):
        self.stream, self.lines, self.beep = stream, lines, beep
        isatty = getattr(stream, "isatty", None)
        self.tty = bool(isatty is not None and isatty())
        self.cue, self.ended, self.said, self._inplace = None, False, [], False

    def _write(self, text, end="\n"):
        if self.stream is None:
            self.lines(text)
            return
        if self._inplace and end:
            self.stream.write("\n")
        self.stream.write(text + end)
        self._inplace = not end
        flush = getattr(self.stream, "flush", None)
        if flush is not None:
            flush()

    def line(self, key, axis=None):
        if self.cue is not None:
            self.cue(key, axis)
        self.said.append((key, axis))
        self._write(grip_words(key, axis))
        self.ended = self.ended or key.startswith("end_")
        if self.beep is not None and (key in GRIP_SOUND or key.startswith("end_")):
            try:
                self.beep()
            except Exception:       # noqa: BLE001  (a courtesy)
                pass

    def count(self, n):
        """The count at `n` seconds left (`grip_count`): in place on a console, padded with spaces to
        `grip_count_width()` (a shorter line over a longer one would leave its tail: "leftt", review
        T771 F5); as a line every GRIP_COUNT_EVERY_S seconds otherwise, unpadded."""
        self.said.append(("count_one" if n <= 1 else "count", n))
        if self.tty:
            self._write("\r" + grip_count(n).ljust(grip_count_width()), end="")
        elif (GRIP_HOLD_S - n) % GRIP_COUNT_EVERY_S == 0:
            self._write(grip_count(n))


class HidStick:
    """The AB6's position over HID, read only, through the dashboard's HidBackend (plan F6): a
    sample per call that found new reports, else None. Raises BenchStop when the AB6 is lost."""

    def __init__(self, clock=None, backend=None):
        from scdash import riginput
        self.clock = REAL_CLOCK if clock is None else clock
        self.backend = riginput.default_backend() if backend is None else backend
        if hasattr(self.backend, "record_all"):
            self.backend.record_all()
        self.key = self.backend.find([riginput.AB6]).get(riginput.AB6)
        if self.key is None:
            raise BenchStop("the AB6 was not found over HID")

    def poll(self):
        if self.backend.buttons(self.key) is None:
            raise BenchStop("the AB6 was lost over HID")
        changes = self.backend.changes(self.key)
        if not changes or not changes[2]:
            return None
        x, y = self.backend.axis_value(self.key, "X"), self.backend.axis_value(self.key, "Y")
        if x is None or y is None:
            return None
        return self.clock(), x, y

    def close(self):
        self.backend.close()


# -- the bench ------------------------------------------------------------------------------------

def _pct(v):
    return round(100.0 * v, 3)


def _r(v, n=5):
    return None if v is None else round(v, n)


class Bench:
    """The steps, on one base maker and one stick. `make_base()` gives a closed base; the bench
    opens it for the steps that need it and closes it before those that must not load the SDK."""

    def __init__(self, make_base, stick, clock, sleep, out, fake=False, say=print, realtime=True):
        self.make_base, self.stick, self.clock, self.sleep = make_base, stick, clock, sleep
        self.out, self.fake, self.say, self.realtime = out, fake, say, realtime
        self.base, self.sdk_loaded, self.center = None, False, None
        self.scale, self.gate_file, self.torque_rest = None, None, {"x": 0.0, "y": 0.0}
        self.sent_any, self._live = False, []
        self.stop_travel = None         # the later steps' stop (plan 4.10 Z3), set by run()
        self.late_at = None             # `offset`'s late line (R138), set only inside step_offset
        self.result = {"stamp": out.stem.replace("bench-", ""), "fake": fake, "steps": {},
                       "stopped": None}
        self.console = None             # `grip`: the user's GripConsole (grip_console())
        self.grip_log = []              # `grip`: [(axis, phase, clock)] as each phase began
        self.user_run = False           # a run of `grip`: the bench's own lines are not printed

    def grip_console(self):
        """The user's console in a `grip` run: `console` when set, else lines to `say`."""
        if self.console is None:
            self.console = GripConsole(lines=self.say)
        return self.console

    def axis_rows(self, axis):
        """One axis's ladder rows of the `scale` record this run goes by (the gate's, or its own)."""
        return [v for v in (self.scale or {}).get("values", []) or []
                if isinstance(v, dict) and v.get("axis") == axis]

    # -- the base and the stick -------------------------------------------------------------
    def open(self):
        if self.base is None:
            self.base = self.make_base()
            self.sdk_loaded = self.sdk_loaded or not self.fake
            info = self.base.open()
            self.result.setdefault("info", info)        # the base's settings, with every run
        return self.base

    def close(self):
        b, self.base = self.base, None
        self._live = []
        if b is not None:
            b.close()

    # -- every command goes through these: the per-axis sum (U6) ----------------------------
    def _send(self, slot, axis, size, duration_ms, call):
        now = self.clock()
        self._live = [c for c in self._live if c[3] > now and c[0] != slot]
        total = size + sum(c[2] for c in self._live if c[1] == axis)
        if total > limits.HARD_CAP_PCT + 1e-9:
            raise BenchStop("the bench's commands on %s would sum to %s, over %s"
                            % (axis, total, limits.HARD_CAP_PCT))
        self.sent_any = True
        call()
        self._live.append((slot, axis, size, now + duration_ms / 1000.0 + LIVE_MARGIN_S))

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        self._send(slot, axis, abs(magnitude), duration_ms, lambda: self.base.periodic(
            slot, wave, axis, magnitude, period_ms, duration_ms))

    def constant(self, slot, axis, magnitude, duration_ms):
        self._send(slot, axis, abs(magnitude), duration_ms,
                   lambda: self.base.constant(slot, axis, magnitude, duration_ms))

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        self._send(slot, axis, abs(saturation), duration_ms,
                   lambda: self.base.spring(slot, axis, coefficient, saturation, duration_ms))

    def damper(self, slot, axis, coefficient, saturation, duration_ms):
        self._send(slot, axis, abs(saturation), duration_ms,
                   lambda: self.base.damper(slot, axis, coefficient, saturation, duration_ms))

    def damper_raw(self, slot, axis, raw_coefficient, raw_saturation, duration_ms):
        """A raw damper (the lead's ruling A2 on stage G-B), counted in the per-axis sum as the
        `damper` step counted its damper before G-B: the raw saturation's percent in the counted
        unit of 10000 (raw 1,000 counts 10). That is the smallest unit of UNIT_BANDS, so the count
        is at least the damper's share of torque at any unit the bench can find (3.1 % at 32767).
        Its refusals (_check_spring_raw's) come first: a refused damper is neither counted nor sent."""
        from .moza import BenchBase
        BenchBase._check_spring_raw(slot, axis, raw_coefficient, raw_saturation, duration_ms)
        self._send(slot, axis, raw_saturation / 100.0, duration_ms,
                   lambda: self.base.damper_raw(slot, axis, raw_coefficient, raw_saturation,
                                                duration_ms))

    def spring_raw(self, slot, axis, raw_coefficient, raw_saturation, duration_ms, center=0):
        """A raw spring (plan 13.22.4 G7), counted in the per-axis sum as what it is (ruling T831,
        BL3, in place of R123's first half): its raw saturation's share of full torque at the
        measured unit, raw x 100 / moza.FULL_SCALE["saturation"] read at use (raw 2,500 counts 7.63,
        raw 8,192 counts 25.0008 at 32767). Its refusals (_check_spring_raw's) come first: a refused
        spring is neither counted nor sent. A saturation's unit that is not a positive number is a
        BenchStop with nothing sent: a raw spring that cannot be counted is not sent. Until T833 it
        counted limits.SPRING_CAP_PCT whatever its raws. The count is `raw_spring_share`'s, the one
        `grip_refusal` also uses (task T845). `center` (plan 13.23, OF2, R131), the raw
        centerPointOffset, only from the `offset` step: passed to the base only when it is not 0, so
        every other send is as it was."""
        from .moza import BenchBase
        BenchBase._check_spring_raw(slot, axis, raw_coefficient, raw_saturation, duration_ms, center)
        share = raw_spring_share(raw_saturation)
        more = {"center": center} if center else {}
        self._send(slot, axis, share, duration_ms,
                   lambda: self.base.spring_raw(slot, axis, raw_coefficient, raw_saturation,
                                                duration_ms, **more))

    def stop_all(self):
        self.base.stop_all()
        self._live = []

    def start_ffb(self):
        if hasattr(self.base, "start_ffb"):
            self.sent_any = True
            self.base.start_ffb()           # MOZA's session start (guide section 4)

    # -- measuring --------------------------------------------------------------------------
    def measure(self, seconds, torque=False, line=None):
        """([(t, x, y)], [(t, torque x, torque y)]) for `seconds`: every new HID sample and, with
        `torque`, the motor's torque read back to back. The bench's own stop on an excursion or HID
        silence; with `line` = (travel, torque), the scale step's stop rules on every sample and
        read (ScaleLine)."""
        start = last = self.clock()
        samples, reads = [], []
        while self.clock() - start < seconds:
            begun = self.clock()
            s = self.stick.poll()
            now = self.clock()
            if s is None:
                if now - last > HID_SILENCE_S:
                    raise BenchStop("no HID report for %d ms" % round(HID_SILENCE_S * 1000))
            else:
                last = now
                samples.append(s)
                if self.center is not None:
                    far = max(abs(s[1] - self.center[0]), abs(s[2] - self.center[1]))
                    if far > MAX_EXCURSION:
                        raise BenchStop("the stick passed %d %% of travel from the center"
                                        % round(MAX_EXCURSION * 100))
                    if self.stop_travel is not None and far > self.stop_travel:     # plan 4.10 Z3
                        raise BenchStop("the stick passed %d %% of travel from the center"
                                        % round(self.stop_travel * 100))
                    if self.late_at is not None and far > self.late_at:     # R138, `offset` only
                        raise OffsetLate(s[0], far)
                    if line is not None and far > line[0]:
                        raise ScaleLine("the stick passed %d %% of travel from its rest"
                                        % round(line[0] * 100))
            if torque:
                tx, ty = self.base.torque_xy()
                reads.append((self.clock(), tx, ty))
                if line is not None and max(abs(tx), abs(ty)) > line[1]:
                    raise ScaleLine("a torque reading passed %s" % line[1])
            if self.clock() - begun < POLL_S:
                self.sleep(POLL_S)
        return samples, reads

    def hold(self, seconds):
        """Samples for `seconds`: [(t, x, y)]. The bench's own stop on an excursion or HID silence."""
        return self.measure(seconds)[0]

    def rest(self, seconds=REST_S):
        samples = self.hold(seconds)
        if not samples:
            raise BenchStop("no HID sample at rest")
        cx = sum(s[1] for s in samples) / len(samples)
        cy = sum(s[2] for s in samples) / len(samples)
        if self.center is None:
            self.center = (cx, cy)
        return {"x": cx, "y": cy, "n": len(samples), "rate_hz": round(len(samples) / seconds),
                "noise_pp_pct": {"x": _pct(_pp(samples, 1)), "y": _pct(_pp(samples, 2))}}

    def wait_back(self, limit_s=RETURN_WAIT_S):
        """(t_back, samples): samples in 20 ms holds (the bench's own stops hold) until the stick is
        back: at least STILL_SPAN_S after the wait began, the window of the last STILL_SPAN_S is not
        empty, its last sample is within STILL_NEAR of the rest center and its peak to peak under
        STILL_MOVE, on both axes (plan 4.8 X1). `t_back` is the clock then, None once `limit_s` has
        passed; `samples` is every sample taken."""
        start = self.clock()
        samples, window = [], []
        while True:
            got = self.hold(0.02)
            samples += got
            window += got
            now = self.clock()
            window = [s for s in window if s[0] >= now - STILL_SPAN_S]
            if now - start >= STILL_SPAN_S and window and \
                    abs(window[-1][1] - self.center[0]) <= STILL_NEAR and \
                    abs(window[-1][2] - self.center[1]) <= STILL_NEAR and \
                    _pp(window, 1) < STILL_MOVE and _pp(window, 2) < STILL_MOVE:
                return now, samples
            if now - start >= limit_s:
                return None, samples

    def wait_still(self):
        """wait_back(); NotStill when the stick is not back within RETURN_WAIT_S (plan 4.8 X3)."""
        if self.wait_back()[0] is None:
            raise NotStill("the stick was not still within %s s" % RETURN_WAIT_S)

    def _return(self, axis, t_end):
        """Plan 4.8 X2 (R47): how the stick comes back after an effect whose measure loop returned
        at `t_end`. Waits with wait_back(), samples RETURN_TAIL_S more when back, and returns the
        record: back, ms, out_ms, rest (both axes, the mean of the last END_SPAN_S of everything
        sampled), min and max (the commanded axis), curve ([ms, displacement] at RETURN_CURVE_MS),
        samples, and torque_at_fail when not back (RETURN_TORQUE_READS reads minus the rest
        level). Displacements are signed fractions of travel."""
        t_back, samples = self.wait_back()
        if t_back is not None:
            samples = samples + self.hold(RETURN_TAIL_S)
        i = 1 if axis == "x" else 2
        c = {"x": self.center[0], "y": self.center[1]}
        d = [s[i] - c[axis] for s in samples]
        far = [s[0] for s in samples
               if max(abs(s[1] - c["x"]), abs(s[2] - c["y"])) > SCALE_BACK]
        tail = [s for s in samples if s[0] >= samples[-1][0] - END_SPAN_S] if samples else []
        curve, j = [], 0
        for ms in RETURN_CURVE_MS:               # the last sample at or before t_end + ms
            t = t_end + ms / 1000.0
            if not samples or t > samples[-1][0]:
                break
            while j + 1 < len(samples) and samples[j + 1][0] <= t:
                j += 1
            curve.append([ms, _r(d[j])])
        rec = {"back": t_back is not None,
               "ms": None if t_back is None else round((t_back - t_end) * 1000),
               "out_ms": round((far[-1] - t_end) * 1000) if far else 0,
               "rest": {a: _r(sum(s[k] - c[a] for s in tail) / len(tail)) if tail else None
                        for a, k in (("y", 2), ("x", 1))},
               "min": _r(min(d)) if d else None, "max": _r(max(d)) if d else None,
               "curve": curve, "samples": len(samples)}
        if t_back is None:
            reads = []
            for _ in range(RETURN_TORQUE_READS):
                begun = self.clock()
                reads.append(self.base.torque_xy())
                if self.clock() - begun < POLL_S:
                    self.sleep(POLL_S)
            rec["torque_at_fail"] = {
                a: _r(sum(r[k] for r in reads) / len(reads) - self.torque_rest[a])
                for a, k in (("y", 1), ("x", 0))}
        return rec

    def disp(self, samples, axis):
        """Displacements from the center on one axis, as fractions of travel."""
        i, c = (1, self.center[0]) if axis == "x" else (2, self.center[1])
        return [s[i] - c for s in samples]

    def play_hold(self, send, seconds, axis):
        """Send, then the stick for `seconds`: its displacements on `axis`. The caller waits for
        the stillness before and records the return after (plan 4.10 Z3)."""
        send()
        return self.disp(self.hold(seconds), axis)

    def measure_torque_rest(self):
        """Plan 4.6 A: the torque reading's rest level, measured now, with none of the bench's own
        commands live: TORQUE_READS back-to-back reads. Sets `self.torque_rest`; returns
        {"x", "y", "noise", "reads_per_s"} (the noise: the largest distance of a read from the
        mean)."""
        now = self.clock()
        end = max((c[3] for c in self._live), default=now)
        if end > now:
            self.hold(end - now)
        b, reads, t_first = self.base, [], self.clock()
        for _ in range(TORQUE_READS):
            begun = self.clock()
            tx, ty = b.torque_xy()
            reads.append((self.clock(), tx, ty))
            if self.clock() - begun < POLL_S:
                self.sleep(POLL_S)
        span = self.clock() - t_first
        mean = {"x": sum(r[1] for r in reads) / len(reads), "y": sum(r[2] for r in reads) / len(reads)}
        noise = max(max(abs(r[1] - mean["x"]), abs(r[2] - mean["y"])) for r in reads)
        self.torque_rest = dict(mean)
        return {"x": mean["x"], "y": mean["y"], "noise": noise,
                "reads_per_s": round(len(reads) / span) if span > 0 else None}

    def _rest_record(self, rest):
        return {"x": _r(rest["x"]), "y": _r(rest["y"]), "noise": _r(rest["noise"])}

    def push(self, magnitude, axis, duration_ms=300, line=None, still=True, torque=True):
        """A constant push from a still stick: its summary (fractions of travel, torques). With
        `still` False the caller waited for the stillness itself (before a spring or a damper);
        with `torque` False the torque is not read and the position is sampled at the HID's full
        rate (plan 4.6 A)."""
        if still:
            self.wait_still()
        t0 = self.clock()
        self.constant(SLOT_A, axis, magnitude, duration_ms)
        samples, reads = self.measure(duration_ms / 1000.0, torque=torque, line=line)
        return self._push_summary(t0, samples, reads, axis)

    def _push_summary(self, t0, samples, reads, axis, rest=None):
        """`rest` (plan 13.23.16, LG8 d; `offset`'s plays alone pass it): it stands in for the
        axis's `torque_rest` in `on` and `torque`."""
        if rest is None:
            rest = self.torque_rest[axis]
        other = "x" if axis == "y" else "y"
        d, e = self.disp(samples, axis), self.disp(samples, other)
        tail = [i for i, s in enumerate(samples) if s[0] >= samples[-1][0] - END_SPAN_S] \
            if samples else []
        k, ko = (1, 2) if axis == "x" else (2, 1)
        late = [r for r in reads if r[0] >= t0 + SQUARE_WINDOW_S[0]]
        first = next((r[k] for r in reads if r[0] >= t0 + FIRST_TORQUE_S), None)
        # `offset` (plan 13.23.5, LG10 of 13.23.17): the reads of the first OFFSET_ONSET_S less
        # rest, read on the onset's own side (`_offset_onset`); one reader for every play
        on, against = _offset_onset([r[k] - rest for r in reads if r[0] <= t0 + OFFSET_ONSET_S])
        return {"end": _r(sum(d[i] for i in tail) / len(tail)) if tail else None,
                "on": _r(on, 6), "on_against": _r(against, 6),
                "other": _r(sum(e[i] for i in tail) / len(tail)) if tail else None,
                # the largest distance from rest on either axis, as a square's (plan 4.9 Y6)
                "peak": _r(max(max(abs(a), abs(b)) for a, b in zip(d, e))) if d else None,
                "torque": _r(_median([abs(r[k] - rest) for r in late])),
                "torque_other": _r(_median([abs(r[ko] - self.torque_rest[other]) for r in late])),
                "first_torque": _r(first),
                "max_torque": _r(max((max(abs(r[1]), abs(r[2])) for r in reads), default=0.0)),
                "reads": len(reads), "samples": len(samples)}

    # -- the steps ----------------------------------------------------------------------------
    def step_scale(self):
        """Plan 4.5 U4, 4.6 B, 4.7 O: the units, from 4 % of the cap upward, hands off."""
        from .moza import FULL_SCALE, FULL_TORQUE, RAW_CEILING, raw
        b = self.open()
        out = {"passed": False, "failed_rule": None, "info": b.info(), "cap_pct": cap(),
               "full_scale": FULL_SCALE["magnitude"], "raw_ceiling": RAW_CEILING,
               "stop_torque": _r(scale_stop_torque()), "fast_period_ms": FAST_PERIOD_MS,
               "slow_square_pct": SLOW_SQUARE_PCT, "push_limit_pct": SCALE_PUSH_PCT,
               "values": [], "reached": {}, "period": {}}

        def fail(rule):
            out["failed_rule"] = rule
            out["failed"] = [rule]
            return out
        out["rest"], out["info_after_start"], noise, why = self._scale_opening(b, out["info"])
        if why:
            return fail(why)
        line = (SCALE_STOP_TRAVEL, scale_stop_torque())
        where = None
        stop = round(SCALE_STOP_TRAVEL * 100)
        try:
            for axis in SCALE_AXES:
                last, last_fast, last_square, last_push, no_push = None, None, None, None, False
                for share in SCALE_SHARES:
                    pct = at(share)
                    slow = pct <= SLOW_SQUARE_PCT + 1e-9             # the 40 Hz square (4.11 C1)
                    where = "%s at %s of the cap, %s %% (raw %d)" % (axis, share, _r(pct, 4),
                                                                      raw("magnitude", pct))
                    if last_fast is not None:                  # the fast square's own (4.11 C4)
                        k = share / last_fast["share"]
                        if last_fast["peak"] * k * SCALE_GROWTH > SCALE_STOP_TRAVEL:
                            return fail("next value: the last fast square's largest excursion %s %% "
                                        "times %.2f times %s would pass %d %%, %s not sent"
                                        % (_r(100 * last_fast["peak"], 2), k, SCALE_GROWTH, stop,
                                           where))
                    if slow and last_square is not None:       # the "next value" rule (X4, 3)
                        k = share / last_square["share"]
                        if last_square["peak"] * k * SCALE_GROWTH > SCALE_STOP_TRAVEL:
                            return fail("next value: the last square's largest excursion %s %% "
                                        "times %.2f times %s would pass %d %%, %s not sent"
                                        % (_r(100 * last_square["peak"], 2), k, SCALE_GROWTH, stop,
                                           where))
                    if last is not None:
                        k = share / last["share"]
                        if last["max_torque"] * k > line[1]:
                            return fail("next value: the last largest torque %s times %.2f would "
                                        "pass %s, %s not sent" % (last["max_torque"], k,
                                                                 _r(line[1]), where))
                    skipped = None                             # no push past the stop (X4, 1)
                    if pct > SCALE_PUSH_PCT + 1e-9:            # nor above the push limit (4.11 C3)
                        no_push = True                         # for the rest of this axis
                        skipped = "above the scale step's push limit, %s %% of torque" % SCALE_PUSH_PCT
                    elif last_push is not None:
                        k = share / last_push["share"]
                        if no_push or last_push["peak"] * k * SCALE_GROWTH > SCALE_STOP_TRAVEL:
                            no_push = True                     # for the rest of this axis
                            skipped = ("the last push's largest excursion %s %% times %.2f times %s "
                                       "would pass %d %%" % (_r(100 * last_push["peak"], 2), k,
                                                             SCALE_GROWTH, stop))
                    row = self._scale_value(axis, share, pct, line, raw("magnitude", pct),
                                            push=not no_push, slow=slow)
                    if skipped is not None:
                        row["push_skipped"] = skipped
                    out["values"].append(row)
                    out["reached"][axis] = pct                 # its fast square was played (C5)
                    fq, sq, pu = row["fast"], row["square"], row["push"]
                    ret = row["return"]
                    self.say("scale: %s raw %d (%s %%): fast square pp %.2f %% torque %.4f (%.1f %% "
                             "of full), %s, %s%s"
                             % (axis, row["raw"], _r(pct, 4), 100 * (fq["pp"] or 0),
                                fq["torque"] or 0, 100 * (fq["torque"] or 0) / FULL_TORQUE,
                                "no 40 Hz square" if sq is None else
                                "40 Hz square pp %.2f %% mean %+.2f %% torque %.4f (%.1f %% of full)"
                                % (100 * (sq["pp"] or 0), 100 * (sq["mean"] or 0), sq["torque"] or 0,
                                   100 * (sq["torque"] or 0) / FULL_TORQUE),
                                "no push" if pu is None else
                                "push %+.2f %% of travel" % (100 * (pu["end"] or 0)),
                                "" if ret is None else _back_words(ret)))
                    if not fq["return"]["back"]:
                        return fail(_not_back(fq["return"], where + ", after the fast square"))
                    if pu is not None and not row["back"]:
                        return fail(_not_back(ret, where))
                    last = {"share": share,
                            "max_torque": max(fq["max_torque"],
                                              sq["max_torque"] if sq is not None else 0,
                                              pu["max_torque"] if pu is not None else 0)}
                    last_fast = {"share": share, "peak": fq["peak"] or 0}
                    if sq is not None:
                        last_square = {"share": share, "peak": sq["peak"] or 0}
                    if pu is not None:
                        last_push = {"share": share, "peak": pu["peak"] or 0}
                rows = [v for v in out["values"] if v["axis"] == axis]
                why = self._period_proof(axis, rows, line, out["period"])     # plan 4.9 Y1
                if why:
                    return fail(why)
        except ScaleLine as e:
            self.stop_all()
            return fail("stop: %s, %s" % (e, where))
        except NotStill as e:
            return fail("%s, before %s" % (e, where))
        why = _scale_checks(out, noise)
        for line in _e_noted(out):                                    # ruling T836 S2: said only
            self.say(line)
        for axis, top in sorted(out.get("top", {}).items()):
            if top.get("weaker"):                                     # plan 4.11 C2: said, not failed
                self.say("scale: %s reads weaker than the line above %g %% (ratio %s at the cap)"
                         % (axis, SLOW_SQUARE_PCT, top["rows"][-1]["ratio"]))
        period_why = _period_checks(out)        # run either way: it writes period_ms
        why = why or period_why
        if why:
            return fail(why)
        out["passed"] = True
        return out

    def _scale_opening(self, b, info):
        """The opening of `scale` and `period` (plan 4.9 AC 3): the rest, the torque reading's rest
        level, the FFB session's start, info() again and half a second's rest. (rest record, info()
        after the start, torque noise, the first failing "opening:" rule's words or None)."""
        rest0 = self.rest(REST_S)
        trest = self.measure_torque_rest()
        noise = trest["noise"]
        self.start_ffb()
        info1 = b.info()
        rest1 = self.rest(0.5)
        rest = {"y": _r(rest0["y"]), "x": _r(rest0["x"]),
                "noise": _r(max(_pp_rest(rest0, "x"), _pp_rest(rest0, "y"))),
                "torque_noise": _r(noise),
                "torque_mean": {k: _r(trest[k]) for k in ("x", "y")},
                "torque_reads_per_s": trest["reads_per_s"],
                "hid_rate_hz": rest0["rate_hz"]}
        why = None
        if info1 != info:
            why = "opening: a parameter of info() moved at the session start"
        elif max(abs(rest1["x"] - rest0["x"]), abs(rest1["y"] - rest0["y"])) > SCALE_BACK:
            why = "opening: the rest position moved more than 1 % of travel"
        return rest, info1, noise, why

    def _period_proof(self, axis, rows, line, into):
        """Plan 4.9 Y1, Y2 (R49): on `axis`, a square of SLOW_MS at each period of PERIOD_ASKED_MS,
        at `period_share(rows)` of the cap, from a still stick, measured with torque reads under
        the scale step's `line`, each followed by its return (R47). The axis's record goes into
        `into[axis]` before the first play, and each play into its `plays` as it ends. Returns the
        words that fail the step (a stop, a stick not still, a return not back) or None. A stop
        sends stop_all at once. Each play's `period_ms` is `_fit_period`'s, with its `fit_r2`
        (ruling T836 S4); the sign flips' period is kept as `flips_ms`, with `flips`, judging
        nothing."""
        from .moza import FULL_TORQUE, raw
        share = period_share(rows)
        pct = at(share)
        dead = PERIOD_DEAD * pct / 100.0 * FULL_TORQUE
        k = 1 if axis == "x" else 2
        into[axis] = rec = {"share": share, "pct": pct, "raw": raw("magnitude", pct), "dead": _r(dead),
                            "plays": []}
        for asked in PERIOD_ASKED_MS:
            where = "%s, the period square at %d ms" % (axis, asked)
            try:
                self.wait_still()
                t0 = self.clock()
                self.periodic(SLOT_B, "square", axis, pct, asked, SLOW_MS)
                samples, reads = self.measure(SLOW_MS / 1000.0, torque=True, line=line)
            except ScaleLine as e:
                self.stop_all()
                return "stop: %s, %s" % (e, where)
            except NotStill as e:
                return "%s, before %s" % (e, where)
            play = self._square_summary(t0, samples, reads, axis)
            trace = [[round((r[0] - t0) * 1000, 1), _r(r[k] - self.torque_rest[axis])] for r in reads]
            flips_ms, flips = _torque_period([(ms / 1000.0, v) for ms, v in trace], dead)
            period, fit_r2 = _fit_period(trace)
            play = {"asked_ms": asked, "period_ms": period, "fit_r2": fit_r2, "flips_ms": flips_ms,
                    "flips": flips, "reads": len(reads),
                    "pp": play["pp"], "mean": play["mean"], "pp_other": play["pp_other"],
                    "peak": play["peak"], "max_torque": play["max_torque"], "trace": trace,
                    "stick": [[round((s[0] - t0) * 1000, 1), _r(v)]
                              for s, v in zip(samples, self.disp(samples, axis))]}
            play["return"] = self._return(axis, self.clock())
            rec["plays"].append(play)
            if not play["return"]["back"]:
                return _not_back(play["return"], where)
        self.say("scale: %s period squares at %s of the cap: %s" % (axis, share, ", ".join(
            "%s ms (%d asked)" % ("none" if p["period_ms"] is None else p["period_ms"], p["asked_ms"])
            for p in rec["plays"])))
        return None

    def step_period(self):
        """Plan 4.9 Y3 (R50): the period proof alone, carrying the newest scale record's ladder.
        Refuses (GateRefused: nothing sent, no session start) unless that ladder is clean
        (`ladder_word`) and its `info` is the base's `info()` now; then the opening of `scale`, the
        period squares on each axis at that ladder's period share, and a scale record: the old one
        as it was (without `slow`, `period`, `period_ms`, `failed`), the new `period`, `ladder_from`
        the old file's name and `period_rest` this run's rest. Not in STEPS."""
        import copy
        found = newest_scale(self.out.parent, self.fake, exclude=self.out)
        if found is None:
            raise GateRefused("no scale step on record (run --step scale first)")
        path, old = found
        why = ladder_word(old)
        if why is not None:
            raise GateRefused("%s (%s)" % (why, path.name))
        b = self.open()
        if old.get("info") != b.info():
            raise GateRefused("the base's settings differ from the newest scale step's (%s)"
                              % path.name)
        self.say("period: the ladder of %s, made at %s %% of torque, is carried" % (path.name,
                                                                                    old["cap_pct"]))
        out = copy.deepcopy(old)
        for key in ("slow", "period", "period_ms", "failed"):
            out.pop(key, None)
        out.update({"passed": False, "failed_rule": None, "ladder_from": path.name, "period": {}})

        def fail(rule):
            out["failed_rule"] = rule
            out["failed"] = [rule]
            return out
        out["period_rest"], _, _, why = self._scale_opening(b, old["info"])
        if why:
            return fail(why)
        line = (SCALE_STOP_TRAVEL, scale_stop_torque())
        for axis in SCALE_AXES:
            why = self._period_proof(axis, [v for v in old["values"] if v["axis"] == axis], line,
                                     out["period"])
            if why:
                return fail(why)
        why = _period_checks(out)
        if why:
            return fail(why)
        out["passed"] = True
        return out

    def _scale_value(self, axis, share, pct, line, raw_value, push=True, slow=True):
        """One value of the ladder (plan 4.8 X1, X2, X4; 4.11 C1, C4, C5): the fast square
        (FAST_PERIOD_MS) and its return (`fast`, with `period_ms` and `return`); with `slow` the
        40 Hz square and its gap (`square`, else None); with `push` the push and its return (`push`,
        `back`, `return`, else None). A stick not back after the fast square ends the value there,
        with nothing more sent."""
        self.wait_still()
        t0 = self.clock()
        self.periodic(SLOT_B, "square", axis, pct, FAST_PERIOD_MS, SQUARE_MS)
        samples, reads = self.measure(SQUARE_MS / 1000.0, torque=True, line=line)
        fast = self._square_summary(t0, samples, reads, axis)
        fast["period_ms"] = FAST_PERIOD_MS
        fast["return"] = self._return(axis, self.clock())
        row = {"axis": axis, "share": share, "pct": pct, "raw": raw_value, "fast": fast,
               "square": None, "push": None, "back": None, "return": None}
        if not fast["return"]["back"]:
            return row
        if slow:
            self.wait_still()
            t0 = self.clock()
            self.periodic(SLOT_B, "square", axis, pct, SQUARE_PERIOD_MS, SQUARE_MS)
            samples, reads = self.measure(SQUARE_MS / 1000.0, torque=True, line=line)
            row["square"] = self._square_summary(t0, samples, reads, axis)
            self.hold(SCALE_GAP_S)
        if push:
            row["push"] = self.push(pct, axis, SCALE_PUSH_MS, line=line)
            row["return"] = self._return(axis, self.clock())
            row["back"] = row["return"]["back"]
        return row

    def _square_summary(self, t0, samples, reads, axis):
        other = "x" if axis == "y" else "y"
        d, e = self.disp(samples, axis), self.disp(samples, other)
        k, ko = (1, 2) if axis == "x" else (2, 1)
        lo, hi = t0 + SQUARE_WINDOW_S[0], t0 + SQUARE_WINDOW_S[1]
        win = [r for r in reads if lo <= r[0] <= hi]
        return {"pp": _r(max(d) - min(d)) if d else None, "mean": _r(sum(d) / len(d)) if d else None,
                "peak": _r(max(max(abs(a), abs(b)) for a, b in zip(d, e))) if d else None,
                "pp_other": _r(max(e) - min(e)) if e else None,
                "mean_other": _r(sum(e) / len(e)) if e else None,
                "torque": _r(_median([abs(r[k] - self.torque_rest[axis]) for r in win])),
                "torque_other": _r(_median([abs(r[ko] - self.torque_rest[other]) for r in win])),
                "max_dev": _r(max((abs(r[k] - self.torque_rest[axis]) for r in win), default=None)),
                "reads": len(win), "samples": len(samples),
                "max_torque": _r(max((max(abs(r[1]), abs(r[2])) for r in reads), default=0.0))}

    def smoke_push(self):
        """Smoke's push (plan 4.10 Z2, R52): `push_size` of the home share of y's ladder rows in the
        gate's `scale` record, as a percent of torque, or None when there is none."""
        share = home_share(self.axis_rows("y"))
        return None if share is None else push_size(at(share))

    def _smoke_one(self, size):
        """One push of `smoke` from a still stick (`push` waits), then its return (Z3)."""
        p = self.push(size, "y", torque=False)
        return p, self._return("y", self.clock())

    def step_smoke(self):
        size = self.smoke_push()
        if size is None:
            return {"failed": ["no push of the scale step moved y 0.5 % of travel and was home "
                               "within 100 ms: an Architect cuts this step"]}
        b = self.open()
        info0 = b.info()
        rest0 = self.rest()
        self.start_ffb()
        info1 = b.info()
        out = {"info": info0, "info_after_start": info1, "rest": rest0,
               "share": home_share(self.axis_rows("y")), "push_size": size, "returns": []}
        pushes = []

        def one(n):
            p, ret = self._smoke_one(size)
            pushes.append(p)
            out["returns"].append(ret)
            if not ret["back"]:
                out["failed"] = [_not_back(ret, "smoke, push %d at %s %%" % (n, _r(size, 4)))]
                out["push_pct"] = [_pct(abs(q["end"] or 0.0)) for q in pushes]
                return False
            return True
        if not one(1):
            return out
        pct, period, duration = SMOKE_SINE
        self.wait_still()
        d = self.play_hold(lambda: self.periodic(SLOT_B, "sine", "y", pct, period, duration),
                           duration / 1000.0, "y")
        out["sine_pp_pct"] = _pct(max(d) - min(d)) if d else None
        out["sine_return"] = ret = self._return("y", self.clock())
        if not ret["back"]:
            out["failed"] = [_not_back(ret, "smoke, the sine")]
            return out
        self.stop_all()
        if not one(2):
            return out
        self.close()
        b = self.open()
        if not one(3):
            return out
        info2 = self.base.info()
        back = self.rest(0.5)
        settled = [abs(p["end"] or 0.0) for p in pushes]
        out.update({"info_end": info2, "push_pct": [_pct(v) for v in settled],
                    "peak_pct": [_pct(p["peak"] or 0.0) for p in pushes],
                    "return_pct": {"x": _pct(back["x"] - rest0["x"]),
                                   "y": _pct(back["y"] - rest0["y"])}})
        why = []
        if not (info0 == info1 == info2):
            why.append("a parameter of info() changed")
        if settled[0] < MIN_PUSH:
            why.append("the first push moved the stick less than %s %% of travel" % _pct(MIN_PUSH))
        if not _smoke_agree(settled):
            why.append("the three pushes differ by more than 10 % of the first and 0.2 % of travel")
        if max(abs(back["x"] - rest0["x"]), abs(back["y"] - rest0["y"])) > SMOKE_RETURN:
            why.append("the stick did not come back within 1 % of travel")
        out["failed"] = why
        return out

    def step_rest(self):
        self.open()
        return self.rest(2.0)

    def _play_capture(self, send, axis, length):
        """Plan 13.17.4 V2, V3 (R74): one play of `periodic`, `bursts`, `response` or `effects` from
        a still stick: `wait_still`, the play's own torque rest (`measure_torque_rest`, which waits
        out the bench's live commands), the clock (t0), `send()`, the clock again (`send_ms`), the
        stick and the torque for the length and PLAY_TAIL_S more, then the return. (t0, samples,
        rest as measured, the record's part: `send_ms`, `rest`, `trace`, `stick`; the return)."""
        self.wait_still()
        rest = self.measure_torque_rest()
        t0 = self.clock()
        send()
        send_ms = (self.clock() - t0) * 1000.0
        samples, reads = self.measure(length / 1000.0 + PLAY_TAIL_S, torque=True)
        ret = self._return(axis, self.clock())
        rec = {"send_ms": round(send_ms, 1), "rest": {"x": _r(rest["x"]), "y": _r(rest["y"])},
               "trace": [[round((r[0] - t0) * 1000.0, 1), round(r[1], 4), round(r[2], 4)]
                         for r in reads],
               "stick": _stick_list(samples, t0, self.disp(samples, axis))}
        return t0, samples, rest, rec, ret

    def _effect_play(self, name, spec, min_flips, noun):
        """One play of `periodic` or `bursts` (plan 13.7, R62; 13.17.4) through `_play_capture`: the
        effect of `spec` (wave, axis, size, period, length) at its bench size on SLOT_B. The record:
        its name, wave, axis, `size` (the service's) and `bench_size` (what was sent), the stick's
        peak to peak and mean over its length, the capture's keys, the figures of `_play_proof` and
        `failed` (its words), and the return. The proof reads the record as written (`trace`,
        `rest`), so `bench --judge` on the file gives the same words."""
        wave, axis, size, period, length = spec
        m = bench_size(size)
        t0, samples, rest, rec, ret = self._play_capture(
            lambda: self.periodic(SLOT_B, wave, axis, m, period, length), axis, length)
        row = _shake(axis, m, period, self.disp(
            [s for s in samples if s[0] <= t0 + length / 1000.0], axis))
        row.update(name=name, wave=wave, size=size, bench_size=m, duration_ms=length)
        proof = _play_proof(rec["trace"], rec["rest"], axis, m, period, length, min_flips, name,
                            noun, row["mean_pct"], stick=rec["stick"])
        row["failed"] = proof.pop("failed")
        row.update(proof)
        row.update(rec)
        row["return"] = ret
        row["_rest"] = rest
        return row

    def _effect_plays(self, table, min_flips, noun):
        """Every effect of `table` once (plan 13.7, R62), each against its own rest (13.17.4 V2;
        the step's `torque_rest` is the first play's); a stick not back ends the step there, with
        `halt` (V6). In `bursts` (plan 13.20 BR3, R99) a burst shorter than SHORT_BURST_MS whose
        play does not show (`onset_ms` null) is played again through `_effect_play` (a still stick,
        its own rest), up to SHORT_TRIES plays in all: the row kept is the first that shows, else
        the last, and every burst row records `tries`; a try whose stick is not back ends the step
        at that try, as any play. The words of one that never shows gain the count (`_tries_words`,
        which `judge` uses too)."""
        self.open()
        out = {"rows": [], "torque_rest": None, "failed": []}
        for name, spec in table.items():
            tries = 0
            while True:
                row = self._effect_play(name, spec, min_flips, noun)
                tries += 1
                rest = row.pop("_rest")
                if out["torque_rest"] is None:
                    out["torque_rest"] = self._rest_record(rest)
                if noun != "burst" or spec[4] >= SHORT_BURST_MS or row["onset_ms"] is not None \
                        or tries >= SHORT_TRIES or not row["return"]["back"]:
                    break
            if noun == "burst":
                row["tries"] = tries
                row["failed"] = _tries_words(row["failed"], tries)
            out["rows"].append(row)
            if not row["return"]["back"]:
                out["failed"].append(_not_back(row["return"], "%s, the %s %s"
                                               % ("bursts" if noun == "burst" else "periodic",
                                                  name, noun)))
                out["halt"] = True
                return out
            out["failed"] += row["failed"]
        return out

    def step_periodic(self):
        """Plan 13.7 (R62, R71): every continuous effect of 13.4 and 13.10.4 (`service_periodics`)
        with its own wave, axis and period, for its refresh's life, at its bench size; each proved
        by `_effect_play`."""
        return self._effect_plays(service_periodics(), PERIODIC_FLIPS, "play")

    def step_bursts(self):
        """Plan 13.7 (R62, R71): every one-shot of 13.4 and 13.10.4 (`service_bursts`) with its own
        wave, axis, period and length, at its bench size; each proved by `_effect_play`."""
        return self._effect_plays(service_bursts(), BURST_FLIPS, "burst")

    def step_response(self):
        """Plan 13.9 (R63): the stick's own answer by period. On y then x a HANDS_OFF_PCT sine for
        RESPONSE_MS at each of RESPONSE_PERIODS_MS through `_play_capture` (13.17.4 V2, V3: its own
        rest, the tail, `trace`, `stick`): the stick's peak to peak and mean, the torque reading (from
        50 ms), the capture's figures, then the return. No rule but the return: the rows are the
        result (eleven an axis); a stick not back ends the step with `halt` (V6)."""
        self.open()
        out = {"rows": [], "magnitude": HANDS_OFF_PCT, "duration_ms": RESPONSE_MS,
               "torque_rest": None, "failed": []}
        keep = ("torque", "torque_other", "max_dev", "reads", "onset_ms", "end_ms", "quiet_ms",
                "last_flip_ms", "late_flips", "rest_after", "rest_shift")
        for axis in ("y", "x"):
            for period in RESPONSE_PERIODS_MS:
                t0, samples, rest, rec, ret = self._play_capture(
                    lambda: self.periodic(SLOT_B, "sine", axis, HANDS_OFF_PCT, period, RESPONSE_MS),
                    axis, RESPONSE_MS)
                if out["torque_rest"] is None:
                    out["torque_rest"] = self._rest_record(rest)
                row = _shake(axis, HANDS_OFF_PCT, period, self.disp(
                    [s for s in samples if s[0] <= t0 + RESPONSE_MS / 1000.0], axis))
                proof = _play_proof(rec["trace"], rec["rest"], axis, HANDS_OFF_PCT, period,
                                    RESPONSE_MS, PERIODIC_FLIPS,
                                    first_ms=SQUARE_WINDOW_S[0] * 1000.0)
                row.update({k: proof[k] for k in keep})
                row.update(rec)
                row["return"] = ret
                out["rows"].append(row)
                if not ret["back"]:
                    out["failed"] = [_not_back(ret, "response, %s at %d ms" % (axis, period))]
                    out["halt"] = True
                    return out
        return out

    def step_effects(self, scenes=None):
        """Plan 13.7's last paragraph (R63, K5): the real governor, `Governor(cap=EFFECTS_CAP)` at
        `master` EFFECTS_MASTER, on this base, through `effects_scenes()` (or `scenes`): each from a
        still stick, its command log checked by `effects_check` and the stick by EFFECTS_TRAVEL from
        the scene's start to its return. Any tick on which a base call failed (`Result.fault`, the
        governor's own guard refusals included) ends the step there: `stop_all`, the base closed,
        `halt` (a safety stop, not a failed proof); so does a stick not back. A carry-on step (V6)."""
        self.open()
        out = {"cap": EFFECTS_CAP, "master": EFFECTS_MASTER, "size": EFFECTS_SIZE, "rows": [],
               "failed": []}
        for scene in (effects_scenes() if scenes is None else scenes):
            row = self._effects_scene(scene)
            out["rows"].append(row)
            out["failed"] += ["effects, %s: %s" % (scene.name, w) for w in row["failed"]]
            if row.get("halt"):
                out["halt"] = True
                return out
        return out

    def _effects_scene(self, scene):
        """One scene: a fresh Governor and effects.State on the open base, a fresh Inputs every
        TICK_S on a fixed schedule (the stick sampled between ticks), one more tick with the
        effects switched off (the governor's own stop_all), then the return."""
        from . import effects, governor, model
        self.open()
        self.wait_still()
        t0 = self.clock()
        bb = EffectsBase(self, t0)
        gov = governor.Governor(bb, bb.clock, cap=EFFECTS_CAP,
                                state=effects.State(rest_alt={EFFECTS_CLASS: EFFECTS_REST_M}))
        cfg = _effects_settings(scene.on)
        row = {"name": scene.name, "on": list(scene.on), "length_s": scene.length, "failed": []}
        samples, words = [], []
        n = int(round(scene.length / limits.TICK_S))
        for k in range(n + 2):
            wait = t0 + k * limits.TICK_S - self.clock()
            if wait > 0:
                samples += self.hold(wait)
            t = round(k * limits.TICK_S, 6)
            inputs = model.Inputs(seq=k + 1, t=t, **dict(EFFECTS_FLYING, **scene.values(t)))
            flags = governor.Flags(front=True, knob=scene.knob, rig=_effects_rig(scene, t))
            bb.now = self.clock()
            r = gov.tick(inputs, 0.0, flags, cfg if k <= n else cfg._replace(enabled=False))
            bb.name(r.sent)
            if r.fault:                      # T735 F-0: the step stops; the base is stopped, closed
                try:
                    self.stop_all()
                except base.BaseError:
                    pass
                self.close()
                row["failed"].append("a base call failed at %s ms: %s" % (
                    round((self.clock() - t0) * 1000.0, 1), bb.refused or r.error))
                row.update(log=bb.log, halt=True)
                return row
            if k <= n and r.state != "active" and not words:
                words.append("the governor was %s (%s) at %s s" % (r.state, r.why, t))
            if r.error and r.error not in words:
                words.append("the governor caught %s" % r.error)
        t_end = self.clock()
        t_back, got = self.wait_back()
        samples += got
        c = {"x": self.center[0], "y": self.center[1]}
        far = {a: max([abs(s[i] - c[a]) for s in samples] or [0.0]) for a, i in (("x", 1), ("y", 2))}
        row.update(plays={w: len(_sends(bb.log, w)) for w in sorted({r[9] for r in _sends(bb.log)
                                                                    if r[9] is not None})},
                   stick_pct={a: _pct(v) for a, v in far.items()},
                   back={"back": t_back is not None,
                         "ms": None if t_back is None else round((t_back - t_end) * 1000)},
                   log=bb.log)
        row["failed"] = words + effects_check(scene, bb.log)
        for a, v in far.items():
            if v > EFFECTS_TRAVEL + 1e-9:
                row["failed"].append("the stick went %s %% of travel out on %s (at most %s)"
                                     % (_pct(v), a, _pct(EFFECTS_TRAVEL)))
        if t_back is None:
            row["failed"].append("the stick was not back within %s s" % RETURN_WAIT_S)
            row["halt"] = True
        return row

    def step_push(self):
        """Plan 4.10 Z6, 4.11 C8: PUSH_PCTS rising (percent of torque, not shares), y then x, the
        positive direction then the negative. A size is sent on an axis only when the gate record's
        ladder row on that axis with the lowest `pct` at or above it has a push that peaked at most
        PUSH_MAX_PEAK (`ladder_pct`); with no such row that size and the larger ones are not sent
        there. After the first of an axis and direction, a size is sent only when the last sent
        push's peak grown with the size (times SCALE_GROWTH) stays within LATER_STOP_TRAVEL."""
        sizes = [push_size(pct) for pct in PUSH_PCTS]
        self.open()
        rest = self.measure_torque_rest()
        out = {"rows": [], "torque_rest": self._rest_record(rest), "failed": []}
        for axis in ("y", "x"):
            ladder = sorted(self.axis_rows(axis), key=lambda v: v["pct"])
            allowed, blocked = {}, False
            for pct in sizes:
                row = next((v for v in ladder if v["pct"] >= pct - 1e-9), None)
                peak = ((row or {}).get("push") or {}).get("peak")
                if not (isinstance(peak, (int, float)) and peak <= PUSH_MAX_PEAK + 1e-9):
                    blocked = True                    # this size and the larger ones (4.11 C8)
                allowed[pct] = None if blocked else row["pct"]
            for sign in (1, -1):
                last = None
                for pct in sizes:
                    m = sign * pct
                    send = allowed[pct] is not None
                    if send and last is not None:
                        send = last[1] * (pct / last[0]) * SCALE_GROWTH <= LATER_STOP_TRAVEL + 1e-9
                    if not send:
                        out["rows"].append({"axis": axis, "pct": pct, "magnitude": m,
                                            "ladder_pct": allowed[pct], "sent": False})
                        continue
                    p = self.push(m, axis)
                    ret = self._return(axis, self.clock())
                    out["rows"].append({"axis": axis, "magnitude": m, "pct": pct,
                                        "ladder_pct": allowed[pct],
                                        "peak_pct": _pct(p["peak"] or 0.0),
                                        "end_pct": _pct(p["end"] or 0.0), "torque": p["torque"],
                                        "first_torque": p["first_torque"], "sent": True,
                                        "return": ret})
                    if not ret["back"]:
                        out["failed"] = [_not_back(ret, "push, %s at %+g %%" % (axis, _r(m, 4)))]
                        return out
                    last = (pct, p["peak"] or 0.0)
        return out

    def spring_run(self, axis, pct, coefficient=None, saturation=None, raw=False):
        """One run: the stick still, the spring (500 ms), the push of `pct` 100 ms later for
        300 ms, then the push's return (plan 4.10 Z3, Z7; the push in percent of full torque, 4.11
        C8). With `raw` the spring's coefficient and saturation are raw values, sent through the
        bench's raw path (`spring_raw`): the `spring` step's fixed raws since stage G-B
        (SPRING_COEFFICIENT_RAW, SPRING_SATURATION_RAWS) and the `coef` step's (plan 13.22.8).
        Without it they are percents of full torque (`spring`), which no step sends since G-B."""
        push = push_size(pct)
        if coefficient is not None:
            self.wait_still()
            send = self.spring_raw if raw else self.spring
            send(SLOT_SPRING, axis, coefficient, saturation, limits.MAX_LIFE_MS)
            self.hold(SPRING_LEAD_S)
        p = self.push(push, axis, still=coefficient is None)
        ret = self._return(axis, self.clock())
        return {"axis": axis, "push": push, "coefficient": coefficient,
                "saturation": saturation, "end_pct": _pct(abs(p["end"] or 0.0)),
                "peak_pct": _pct(p["peak"] or 0.0), "torque": p["torque"],
                "first_torque": p["first_torque"], "return": ret}

    def step_spring(self):
        """Plan 13.7 (R61): the spring's unit, on y then x. The baselines (SPRING_BASELINES, a push
        alone), then each saturation of SPRING_SATURATIONS with SPRING_PUSHES, every play
        SPRING_REPEATS times and the median of its place taken (`d`, percent of travel), each with
        its return. The reading is `spring_read`, a function of the rows alone (plan 13.18.5, R82;
        `bench --judge` calls it too): T or `T_at_least` on each spring row from the baselines'
        line from its foot, `clip` under the larger push, the levels (a lower saturation seen to
        clip, its two pushes' T within SPRING_LEVEL) and their `unit`, `found`, `why`, `slopes`,
        `base_slope` and `foot`. Fails on a return (R53) and on the guard (a spring that leaves the
        stick further out than its push alone, `_guard_away`): at the first play over 1.25 x its
        baseline and 0.5 % of travel more, with nothing played after it, or by the row's median over
        1.1 x and 0.2 % more (ruling T831, BL6); `found` "not known" is a result, not a failure
        (13.7's table: back to an Architect with the rows). A step that fails keeps `found`, `why`,
        `slopes` and `base_slope` None; its finished rows still get their T."""
        from .moza import FULL_SCALE, BenchBase
        for pct in set(SPRING_BASELINES) | set(SPRING_PUSHES):
            push_size(pct)                                # before anything is sent
        raws = dict(zip(SPRING_SATURATIONS, SPRING_SATURATION_RAWS))  # fixed raws, whatever the scale
        for r in SPRING_SATURATION_RAWS:                  # Refused: nothing sent
            BenchBase._check_spring_raw(SLOT_SPRING, "y", SPRING_COEFFICIENT_RAW, r,
                                        limits.MAX_LIFE_MS)
        self.open()
        rest = self.measure_torque_rest()
        rows, failed = [], []
        out = {"rows": rows, "failed": failed, "levels": [], "found": None, "why": None,
               "slopes": None, "base_slope": None, "foot": None,
               "coefficient": SPRING_COEFFICIENT, "repeats": SPRING_REPEATS,
               "saturation_scale": FULL_SCALE.get("saturation"),
               "saturations": [{"pct": s, "raw": raws[s]} for s in SPRING_SATURATIONS],
               "torque_rest": self._rest_record(rest)}

        def median_run(axis, push, s, base=None):
            """(median d or None when a return failed or a play was away, the plays' compact
            records). `base`: None for a baseline row, the baseline's d for a spring row; a spring
            play that ends over the play's line (`_guard_away` at GUARD_PLAY_TIMES and
            GUARD_PLAY_FLOOR) fails the step there, after its return check (ruling T831, BL6)."""
            plays = []
            for _ in range(SPRING_REPEATS):
                r = self.spring_run(axis, push, None if s is None else SPRING_COEFFICIENT_RAW,
                                    None if s is None else raws[s], raw=s is not None)
                plays.append({"end_pct": r["end_pct"], "peak_pct": r["peak_pct"],
                              "torque": r["torque"], "return": r["return"]})
                if not r["return"]["back"]:
                    failed.append(_not_back(r["return"], "spring, %s, a push of %s %%%s" % (
                        axis, push, "" if s is None else " with a saturation of %s %%" % s)))
                    return None, plays
                if base is not None and _guard_away(r["end_pct"], base, GUARD_PLAY_TIMES,
                                                    GUARD_PLAY_FLOOR):
                    failed.append("the spring pushed away from the center on %s (one play: %s %% "
                                  "of travel against %s alone)" % (axis, r["end_pct"], base))
                    return None, plays
            return _median([q["end_pct"] for q in plays]), plays

        def stopped():
            spring_read(rows)               # the finished rows' T; the step has no finding
            return out

        for axis in ("y", "x"):
            base_d = {}
            for push in SPRING_BASELINES:
                d, plays = median_run(axis, push, None)
                rows.append({"axis": axis, "run": "baseline", "push": push, "saturation": None,
                             "raw": None, "d": d, "plays": plays})
                if d is None:
                    return stopped()
                base_d[push] = d
            for s in SPRING_SATURATIONS:
                for push in SPRING_PUSHES:
                    d, plays = median_run(axis, push, s, base_d[push])
                    row = {"axis": axis, "run": "spring", "push": push, "saturation": s,
                           "raw": raws[s], "d": d, "plays": plays, "T": None, "T_at_least": None}
                    rows.append(row)
                    if d is None:
                        return stopped()
                    if _guard_away(d, base_d[push]):
                        failed.append("the spring pushed away from the center on %s" % axis)
                        return stopped()
        out.update(spring_read(rows))
        out["unit_changes"] = out["found"] not in ("not known", str(FULL_SCALE.get("saturation")))
        return out

    # -- coef (plan 13.22.8, R121): hands off -------------------------------------------------
    def step_coef(self):
        """Plan 13.22.8 (R121): is a spring coefficient above raw 10,000 taken by the base, and does
        a free stick rest under it? On y, then x: the baselines (SPRING_BASELINES, a push alone,
        COEF_REPEATS plays each, the median place `d` taken, each with its return); then for each
        raw coefficient of COEF_RAWS, lowest first, the rest proof (`_coef_rest`; a stick that did
        not rest fails the step, which ends there and sends nothing larger), then SPRING_PUSHES
        with the spring at that raw coefficient and raw saturation COEF_SATURATION_RAW, as
        `spring_run` (`raw`). Fails on a return (R53) and on `spring`'s guard (a spring that leaves
        the stick further out than its push alone, `_guard_away`): at the first play over 1.25 x its
        baseline and 0.5 % of travel more, with nothing played after it, or by the row's median over
        1.1 x and 0.2 % more (ruling T831, BL6). The reading is `coef_read`, a function of the
        rows alone (`bench --judge` calls it too): its `word` is a result, not a failure. A step that
        fails keeps `word`, `slopes` and the ratios None; its finished rows still get their T."""
        from .moza import BenchBase
        for pct in set(SPRING_BASELINES) | set(SPRING_PUSHES):
            push_size(pct)                                # before anything is sent
        for c in COEF_RAWS:                               # moza's refusals: nothing sent
            BenchBase._check_spring_raw(SLOT_SPRING, "y", c, COEF_SATURATION_RAW,
                                        limits.MAX_LIFE_MS)
        self.open()
        rest = self.measure_torque_rest()
        rows, failed = [], []
        out = {"rows": rows, "failed": failed, "word": None, "slopes": None, "ratio_20": None,
               "ratio_32": None, "raws": list(COEF_RAWS), "saturation_raw": COEF_SATURATION_RAW,
               "repeats": COEF_REPEATS, "torque_rest": self._rest_record(rest)}

        def median_run(axis, push, c, base=None):
            """(median d or None when a return failed or a play was away, the plays' compact
            records). `base`: None for a baseline row, the baseline's d for a spring row; a spring
            play that ends over the play's line (`_guard_away` at GUARD_PLAY_TIMES and
            GUARD_PLAY_FLOOR) fails the step there, after its return check (ruling T831, BL6)."""
            plays = []
            for _ in range(COEF_REPEATS):
                r = self.spring_run(axis, push, c, None if c is None else COEF_SATURATION_RAW,
                                    raw=True)
                plays.append({"end_pct": r["end_pct"], "peak_pct": r["peak_pct"],
                              "torque": r["torque"], "return": r["return"]})
                if not r["return"]["back"]:
                    failed.append(_not_back(r["return"], "coef, %s, a push of %s %%%s" % (
                        axis, push, "" if c is None else " with a coefficient of raw %d" % c)))
                    return None, plays
                if base is not None and _guard_away(r["end_pct"], base, GUARD_PLAY_TIMES,
                                                    GUARD_PLAY_FLOOR):
                    failed.append("the spring pushed away from the center on %s (one play: %s %% "
                                  "of travel against %s alone)" % (axis, r["end_pct"], base))
                    return None, plays
            return _median([q["end_pct"] for q in plays]), plays

        def stopped():
            coef_read(rows)                 # the finished rows' T; the step has no word
            return out

        for axis in ("y", "x"):
            base_d = {}
            for push in SPRING_BASELINES:
                d, plays = median_run(axis, push, None)
                rows.append({"axis": axis, "run": "baseline", "push": push, "coefficient": None,
                             "d": d, "plays": plays})
                if d is None:
                    return stopped()
                base_d[push] = d
            for c in COEF_RAWS:
                proof = self._coef_rest(axis, c)
                rows.append(proof)
                if not proof["rested"]:
                    failed.append("the stick did not rest under a coefficient of raw %d" % c)
                    return stopped()
                for push in SPRING_PUSHES:
                    d, plays = median_run(axis, push, c, base_d[push])
                    row = {"axis": axis, "run": "spring", "push": push, "coefficient": c,
                           "saturation": COEF_SATURATION_RAW, "d": d, "plays": plays, "T": None,
                           "T_at_least": None}
                    rows.append(row)
                    if d is None:
                        return stopped()
                    if _guard_away(d, base_d[push]):
                        failed.append("the spring pushed away from the center on %s" % axis)
                        return stopped()
        out.update(coef_read(rows))
        return out

    def _coef_rest(self, axis, raw_coefficient):
        """`coef`'s rest proof (plan 13.22.8 step 2): the stick still, then the spring of
        `raw_coefficient` alone on `axis` for one life (limits.MAX_LIFE_MS), the stick sampled over
        it. Its row: the peak to peak on each axis (`pp_pct`, percent of travel), the samples, and
        `rested`, both at or under COEF_REST_PP."""
        self.wait_still()
        self.spring_raw(SLOT_SPRING, axis, raw_coefficient, COEF_SATURATION_RAW, limits.MAX_LIFE_MS)
        samples = self.hold(limits.MAX_LIFE_MS / 1000.0)
        pp = {"y": _pct(_pp(samples, 2)), "x": _pct(_pp(samples, 1))}
        return {"axis": axis, "run": "rest", "coefficient": raw_coefficient, "pp_pct": pp,
                "n": len(samples), "rested": bool(samples) and max(pp.values()) <= COEF_REST_PP}

    # -- offset (plan 13.23, R130 to R136): hands off -----------------------------------------
    def step_offset(self):
        """Plan 13.23.5 with its ladder re-cut by plan 13.23.14: the spring's unit hands off, with the
        spring's center moved to the end of the travel (`center` +-OFFSET_CENTER_RAW) and the stick
        free at its own center. Before any send: every push size (push_size) and every raw spring the
        step can send (moza's refusals). Then MOZA's session start and the rest, and on y, then x,
        `_offset_axis`. Every stop calls stop_all before anything is said: the step's own
        ("tripped", "over", "flip", "not back", "life", "noisy", "baselines", "late") end it with its
        record; the bench's (the travel stop, HID silence) are raised to `run`. "late" (OffsetLate)
        is caught here, stop_all at once, then `_offset_late`'s record: R138's (a stick past a play's
        late line, from the end of its window to the next send: `where` "return" or "after its
        return") and plan 13.23.14's ("baseline", "window", "before", "echo", "missing"). The
        reading is `offset_read`, a function of the record alone."""
        from .moza import BenchBase
        for pct in OFFSET_BASELINES:
            push_size(pct)                                # before anything is sent
        for c in OFFSET_COEF_RAWS:
            for s in (OFFSET_A_SAT_RAW,) + offset_sat_up() + OFFSET_SAT_LOW_RAW:
                for side in (1, -1):                      # moza's refusals: nothing sent
                    BenchBase._check_spring_raw(SLOT_SPRING, "y", c, s, OFFSET_PLAY_MS,
                                                side * OFFSET_CENTER_RAW)
        self.open()
        self.start_ffb()
        rest = self.rest()
        out = {"center_raw": OFFSET_CENTER_RAW, "repeats": OFFSET_REPEATS,
               "rest": {"x": _r(rest["x"]), "y": _r(rest["y"]), "noise_pp_pct": rest["noise_pp_pct"]},
               "torque_rest": {}, "baselines": [], "nulls": [], "sides": [], "stopped": None,
               "info_same": None}
        self.late_at, self._offset_watch, self._quiet_noise = None, None, {}
        try:
            for axis in ("y", "x"):
                word = self._offset_axis(out, axis)
                if word is not None:            # the step's own stop: stop_all came first
                    out["stopped"] = word
                    break
        except OffsetLate as e:                 # R138, LG3 to LG5: stop_all at once, then words
            self.stop_all()
            out["stopped"] = self._offset_late(out, e)
        except (BenchStop, base.BaseError):     # the bench's stops: stop_all before the words
            try:
                self.stop_all()
            except base.BaseError:
                pass
            raise
        finally:
            self.late_at = None                 # no other step is ever held under the line
        try:
            out["info_same"] = self.base.info() == (self.scale or {}).get("info")
        except base.BaseError:
            out["info_same"] = False
        out.update(offset_read(out))
        return out

    def _offset_halt(self, word):
        """A stop of the step's own: stop_all first; the word is the caller's to record."""
        self.stop_all()
        return word

    def _offset_late(self, out, e):
        """The "late" record, written after its stop_all: `late` in the step, from the play the
        watch names (`_offset_watch`): `play` (what was sent, or for "before" what was about to be),
        `where` (OFFSET_LATE_WHERE: "return", in that play's return, so not among the plays; "after
        its return", while the bench waited for the next send; "baseline", "window", "echo" and
        "missing", the play just read, which is recorded; "before", the quiet check before a send,
        nothing sent), `ms` (from that play's send to the sample, R138's alone), `far_pct`, its
        window's `on`, `peak_pct` and `line_pct`, and the figures the stop gave. A side's play also
        marks its side "late", and the level it cut short is read from the plays it has (none, when
        it was the level's first). Returns the word "late"."""
        w = self._offset_watch or {}
        out["late"] = dict({"play": w.get("play"), "where": e.where or w.get("where"),
                            "ms": round((e.t - w["t0"]) * 1000) if "t0" in w and e.far is not None
                            else None,
                            "far_pct": None if e.far is None else _pct(e.far), "on": w.get("on"),
                            "peak_pct": w.get("peak_pct"), "line_pct": w.get("line_pct")},
                           **e.detail)
        s = w.get("side")
        if s is not None:
            s["stopped"] = "late"
            lv = s["levels"][-1] if s["levels"] else None
            if lv is not None and "live" not in lv:     # cut short before _offset_level read it
                lv.update(_offset_level_read(out["baselines"], s["axis"], lv["plays"],
                                             _offset_foot(out["nulls"], s["axis"])))
                lv["cp_echo"] = lv["plays"][0].get("cp_echo") if lv["plays"] else None
        return "late"

    def _offset_quiet(self, axis):
        """LG8 (plan 13.23.16, R155; it replaces LG4's check against the step's rest): before a
        send, read the torque, sample the stick for OFFSET_QUIET_GAP_S through `hold` (R138's line
        and the travel stop watched all the while), and again, keeping the newest run of reads that
        lie within the spread of each other (OFFSET_QUIET_SPREAD_PCT plus twice the axis's rest
        noise, that noise capped at OFFSET_QUIET_NOISE_MAX_PCT; by FULL_TORQUE, absolute). The
        reading is steady when the run has OFFSET_QUIET_READS reads or more over
        OFFSET_QUIET_SPAN_S; it gets OFFSET_QUIET_WAIT_S to become so. Then, the first that applies:
        not steady, "moving"; a read of the run further than OFFSET_REST_BAND_PCT from zero,
        "level"; the stick's last sample further than SPRING_NEAR from the center on either axis
        (or none), "stick"; else quiet. Returns (quiet, the figures): `pre` (the play's foot, the
        run's median in the reading's own units, unrounded), `quiet_pct` (the run's newest reads, at
        most 8, absolute), `quiet_far_pct`, `quiet_ms` (the check's time), `quiet_why` (None when
        quiet)."""
        from .moza import FULL_TORQUE
        k = 0 if axis == "x" else 1
        spread = OFFSET_QUIET_SPREAD_PCT + min(2.0 * self._quiet_noise.get(axis, 0.0),
                                               OFFSET_QUIET_NOISE_MAX_PCT)
        begun, run, far, steady = self.clock(), [], None, False
        while True:
            run.append((self.clock(), self.base.torque_xy()[k] / FULL_TORQUE * 100.0))
            while max(v for _, v in run) - min(v for _, v in run) > spread:
                run.pop(0)                  # the newest run inside the spread
            got = self.hold(OFFSET_QUIET_GAP_S)     # the stick, still under R138's line
            if got:
                far = max(abs(got[-1][1] - self.center[0]), abs(got[-1][2] - self.center[1]))
            if len(run) >= OFFSET_QUIET_READS and run[-1][0] - run[0][0] >= OFFSET_QUIET_SPAN_S:
                steady = True
                break
            if self.clock() - begun > OFFSET_QUIET_WAIT_S:
                break
        values = [v for _, v in run]
        why = "moving" if not steady else \
            "level" if any(abs(v) > OFFSET_REST_BAND_PCT for v in values) else \
            "stick" if far is None or far * 100.0 > SPRING_NEAR else None
        return why is None, {"pre": _median(values) * FULL_TORQUE / 100.0,
                             "quiet_pct": [_r(v, 3) for v in values[-8:]],
                             "quiet_far_pct": None if far is None else _pct(far),
                             "quiet_ms": round((self.clock() - begun) * 1000), "quiet_why": why}

    def _offset_play(self, axis, send, what, side=None, read_s=OFFSET_READ_S, echo=False):
        """One play of `offset` (plan 13.23.5, OF4; 13.23.14 LG4): the stick still and the quiet
        check (`_offset_quiet`; not quiet, "late" with `where` "before" and nothing sent), `send()`
        once (None: a null play, nothing sent), the stick and the reading for `read_s`, stop_all,
        then its return. Read by `_push_summary`, one path for a constant push, a spring play and a
        null play (13.23.9 item 5), every reading less the play's own foot `pre` (LG8 d, plan
        13.23.16: the quiet run's median, never the step's rest): `on` and `on_against` (signed, its
        first OFFSET_ONSET_S, read on the onset's own side by `_offset_onset`, LG10 of plan
        13.23.17), `trace` (every torque read, `_offset_trace`, LG13 a), `on_late` (signed, the
        largest size after OFFSET_ONSET_S), `on_with` (LG9:
        signed, the largest size after OFFSET_ONSET_S on `on`'s side of the foot; 0.0 with none,
        None when `on` is None), `pre_pct` (the foot, absolute, percent of full torque),
        `quiet_ms`, `onset_ms` (from the send to the first read at half the window's largest size
        or more),
        `end_pct` (signed, percent of travel), `peak_pct`, `first_torque`, `torque`, `return`; with
        `echo`, `cp_echo`, the base's spring center read once after the send when the base can read
        it (parameter 246, a record, no rule; None else). R138: from the end of the window to the
        next play's send, the stick is held under the late line, the window's peak and MOVED
        (`late_at`; `measure` raises OffsetLate past it); `what` (what is sent) and `side` (the side
        a spring play is of) are for `_offset_late`'s record. Returns (the record, the samples, the
        send's time)."""
        self.wait_still()               # still under the last play's late line (R138)
        from .moza import FULL_TORQUE
        quiet, figures = self._offset_quiet(axis)
        pre = figures.pop("pre")        # LG8 d: the play's own foot, the quiet run's median
        if not quiet:                   # LG8: not steady, outside the band, or the stick off rest
            self._offset_watch = {"play": dict(what, axis=axis), "side": side, "where": "before"}
            raise OffsetLate(self.clock(), None, "before", **figures)
        self.late_at = None             # this play's own window is read for its peak, not held
        t0 = self.clock()
        if send is not None:
            send()
        cp = None
        if echo:
            read = getattr(self.base, "spring_center", None)
            cp = read() if callable(read) else None
        samples, reads = self.measure(read_s, torque=True)
        p = self._push_summary(t0, samples, reads, axis, rest=pre)
        k = 1 if axis == "x" else 2
        size = [(r[0], r[k] - pre) for r in reads]       # one path: `on`, on_late, on_with
        after = [v for t, v in size if t > t0 + OFFSET_ONSET_S]
        with_on = [v for v in after if p["on"] is not None and v * p["on"] > 0]   # LG9
        top = max((abs(v) for _, v in size), default=0.0)
        onset = next((t for t, v in size if top and abs(v) >= top / 2.0), None)
        peak = p["peak"] or 0.0
        self._offset_watch = {"play": dict(what, axis=axis), "side": side, "t0": t0,
                              "where": "return", "on": p["on"], "peak_pct": _pct(peak),
                              "line_pct": _pct(peak + MOVED)}
        self.late_at = peak + MOVED     # R138: held from here until the next send
        self.stop_all()                 # LG4: nothing of this play is left pending past its window
        rec = {"on": p["on"], "on_against": p["on_against"],    # LG10 (plan 13.23.17)
               "on_late": _r(max(after, key=abs), 6) if after else None,
               "on_with": None if p["on"] is None else
               _r(max(with_on, key=abs), 6) if with_on else 0.0,
               "pre_pct": _r(pre / FULL_TORQUE * 100.0, 3), "quiet_ms": figures["quiet_ms"],
               "onset_ms": None if onset is None else round((onset - t0) * 1000),
               "end_pct": _pct(p["end"] or 0.0), "peak_pct": _pct(peak),
               "first_torque": p["first_torque"], "torque": p["torque"],
               "trace": _offset_trace(reads, samples, t0, axis, pre, self.center),  # LG13 a
               "return": self._return(axis, self.clock())}
        self._offset_watch["where"] = "after its return"
        if echo:
            rec["cp_echo"] = cp
        return rec, samples, t0

    def _offset_raise(self, where, **detail):
        """Plan 13.23.14's "late" for the play just read (the watch's): `where` names the case."""
        self._offset_watch["where"] = where
        raise OffsetLate(self.clock(), None, where, **detail)

    def _offset_axis(self, out, axis):
        """Plan 13.23.5 steps 1 to 3 on one axis: the rest level, the baselines both ways (each of
        OFFSET_ONSET_CHECK_PCT and more showing its onset in the onset window, LG5 a), the null
        plays, then each side. Returns the stop word, or None."""
        from .moza import FULL_TORQUE
        rest = self.measure_torque_rest()
        self._quiet_noise[axis] = rest["noise"] / FULL_TORQUE * 100.0
        out["torque_rest"][axis] = self._rest_record(rest)
        for dirn in (1, -1):
            for push in OFFSET_BASELINES:
                plays = []
                row = {"axis": axis, "dir": dirn, "push": push, "on": None, "end_pct": None,
                       "plays": plays}
                out["baselines"].append(row)
                for _ in range(OFFSET_REPEATS):
                    rec = self._offset_play(axis, lambda: self.constant(
                        SLOT_A, axis, dirn * push_size(push), OFFSET_PLAY_MS),
                        {"kind": "baseline", "dir": dirn, "push": push})[0]
                    plays.append(rec)
                    if push >= OFFSET_ONSET_CHECK_PCT:          # LG5 a: the run's own timing
                        on = abs(rec["on"] or 0.0)      # the quarter by on_with (LG9, R156)
                        if on / FULL_TORQUE * 100.0 < push / 2.0 or \
                                abs(rec["on_with"] or 0.0) > 1.25 * on:
                            self._offset_raise("baseline", on_pct=_r(on / FULL_TORQUE * 100.0, 3),
                                               onset_ms=rec["onset_ms"])
                    if not rec["return"]["back"]:
                        return self._offset_halt("not back")
                row["on"] = _r(_median([q["on"] or 0.0 for q in plays]), 6)
                row["end_pct"] = _r(_median([q["end_pct"] for q in plays]), 3)
        if any(_offset_line(out["baselines"], axis, d, "on") is None for d in (1, -1)):
            return self._offset_halt("baselines")         # their reading does not rise
        nulls = []
        out["nulls"].append({"axis": axis, "plays": nulls})
        for _ in range(OFFSET_NULLS):
            rec = self._offset_play(axis, None, {"kind": "null"})[0]
            _offset_read_play(out["baselines"], axis, rec)
            nulls.append(rec)
            if not rec["return"]["back"]:
                return self._offset_halt("not back")
        if any(_offset_live(q) >= OFFSET_NULL_MAX_PCT for q in nulls):
            return self._offset_halt("noisy")
        for side in (1, -1):
            s = {"axis": axis, "side": side, "dir": None, "levels": [], "a_end": None,
                 "plateau": False, "echo": [], "c_end": None, "life": None, "stopped": None}
            out["sides"].append(s)
            word = self._offset_side(out, s)
            if word is not None:
                s["stopped"] = word
                return word
            if s["a_end"] == "no signal":   # LG6 b (plan 13.23.15): nothing more on this axis
                if side == 1:
                    out["sides"].append({"axis": axis, "side": -1, "dir": None, "levels": [],
                                         "a_end": "no signal", "skipped": True, "plateau": False,
                                         "echo": [], "c_end": None, "life": None, "stopped": None})
                return None
        return None

    def _offset_side(self, out, s):
        """Plan 13.23.14, one side: phase A (the whole coefficient ladder at OFFSET_A_SAT_RAW, every
        level kind 1; after a cleanly sighted level also held to kind 2's prediction, "cap"), the
        echo nulls, phase C (the saturation up at phase A's last coefficient, kind 2's prediction or
        "cap"), phase K (the coefficient up to under phase A's last, at the largest cleanly sighted
        saturation), phase B (the saturation low, kind 1, each level only when predicted visible,
        `_offset_b_pred`), then the life pair. Every level is played only when `offset_kind` names
        its kind. LG6 (plan 13.23.15): the side's first spring play not clean ends the side at once,
        `a_end` "no signal" (`_offset_stop`), and any later play not clean ends the step "late", so
        phase A never passes a silent level. Returns the stop word, or None."""
        before = None
        for c in OFFSET_COEF_RAWS:
            kind, pred = offset_kind(c, OFFSET_A_SAT_RAW, before, _offset_sighted_levels(s))
            if kind is None or (pred is not None and pred > OFFSET_PRED_MAX) or \
                    _offset_measured(before, c, "raw_c"):       # LG11 (plan 13.23.17)
                s["a_end"] = "cap"
                break
            before, word = self._offset_level(out, s, "A", c, OFFSET_A_SAT_RAW, before)
            if word == "no signal":         # LG6 b: no echo, phase C, K, B or life on this side
                s["a_end"] = "no signal"
                return None
            if word is not None:
                return word
        a = [lv for lv in s["levels"] if lv["phase"] == "A"]
        s["plateau"] = len(a) >= 2 and a[-1]["resolved"] and \
            a[-1]["T"] <= OFFSET_PLATEAU * a[-2]["T"]
        if not a:                           # no level played (offset_kind refused the first one):
            s["a_end"] = "no signal"        # nothing was sent, so nothing was seen
            return None
        s["a_end"] = s["a_end"] or "top"
        word = self._offset_echo(out, s)
        if word is not None:
            return word
        top_c, last = a[-1]["raw_c"], a[-1]
        before = a[-1]
        for raw_s in offset_sat_up() + (None,):
            if before is not a[-1] and before.get("grew") is False:
                s["c_end"] = "slope"
                break
            if raw_s is None:
                s["c_end"] = "top"
                break
            kind, pred = offset_kind(top_c, raw_s, before, _offset_sighted_levels(s))
            if kind is None or pred is None or pred > OFFSET_PRED_MAX or \
                    _offset_measured(before, raw_s, "raw_s"):   # LG11 (plan 13.23.17)
                s["c_end"] = "cap"
                break
            lv, word = self._offset_level(out, s, "C", top_c, raw_s, before)
            if word is not None:
                return word
            if lv.get("over_by"):           # LG12: the stick broke free; nothing larger here
                s["c_end"] = "place"
                break
            lv["grew"] = lv["T"] is not None and before["T"] is not None and \
                lv["T"] > OFFSET_PLATEAU * before["T"]
            before = last = lv
        word = self._offset_k(out, s, top_c)
        if word is not None:
            return word
        for raw_s in OFFSET_SAT_LOW_RAW:    # each kind 1, and only a level expected to show (R147)
            if offset_kind(top_c, raw_s, None, _offset_sighted_levels(s))[0] is None or \
                    _offset_b_pred(s, a[-1], raw_s) < OFFSET_VISIBLE_PCT:
                continue
            word = self._offset_level(out, s, "B", top_c, raw_s, None)[1]
            if word is not None:
                return word
        return self._offset_life(out, s, last)

    def _offset_echo(self, out, s):
        """LG5 b (R143): OFFSET_ECHO_NULLS null plays at the plays' own cadence, after phase A and
        before anything is raised on a sighting; a resolved reading (T_on or T_late) or a stick
        that moved SPRING_NEAR in one is a force with no play: "late" (`where` "echo")."""
        axis = s["axis"]
        foot = _offset_foot(out["nulls"], axis)
        for _ in range(OFFSET_ECHO_NULLS):
            rec = self._offset_play(axis, None, {"kind": "echo", "side": s["side"]}, s)[0]
            _offset_read_play(out["baselines"], axis, rec, foot)
            s["echo"].append(rec)
            if max(rec["T_on"] or 0.0, rec["T_late"] or 0.0) >= OFFSET_RESOLVED_PCT or \
                    abs(rec["peak_pct"] or 0.0) >= SPRING_NEAR:
                self._offset_raise("echo", T_on=rec["T_on"], T_late=rec["T_late"],
                                   peak_pct=rec["peak_pct"])
            if not rec["return"]["back"]:
                return self._offset_halt("not back")
        return None

    def _offset_k(self, out, s, top_c):
        """Phase K (plan 13.23.14): the coefficient's line, at the largest cleanly sighted
        saturation at phase A's last coefficient (`top_c`): OFFSET_COEF_RAWS from its first up while
        under `top_c` (each under that sighted level, kind 3), until a level's T reaches
        OFFSET_K_NEAR times the sighted level's T. None played when no such level is sighted."""
        seen = [lv for lv in s["levels"] if lv["phase"] in ("A", "C") and lv["raw_c"] == top_c
                and _offset_sighted(lv) and not lv.get("over_by")]     # LG12
        if not seen:
            return None
        top = max(seen, key=lambda lv: lv["raw_s"])
        for c in OFFSET_COEF_RAWS:
            if c >= top_c or offset_kind(c, top["raw_s"], None, _offset_sighted_levels(s))[0] \
                    is None:
                break
            lv, word = self._offset_level(out, s, "K", c, top["raw_s"], None)
            if word is not None:
                return word
            if lv["T"] is not None and lv["T"] >= OFFSET_K_NEAR * top["T"]:
                break
        return None

    def _offset_spring(self, s, raw_c, raw_s, duration_ms, before):
        """Every spring send of `offset` passes here: `offset_kind` again, right before the send, and
        a level that is none of the three kinds is never sent (R140)."""
        if offset_kind(raw_c, raw_s, before, _offset_sighted_levels(s))[0] is None:
            raise BenchStop("offset: raw_c %d raw_s %d is none of the three kinds" % (raw_c, raw_s))
        center = s["side"] * OFFSET_CENTER_RAW
        self.spring_raw(SLOT_SPRING, s["axis"], raw_c, raw_s, duration_ms, center=center)

    def _offset_level(self, out, s, phase, raw_c, raw_s, before):
        """A level: OFFSET_REPEATS plays of the spring (`raw_c`, `raw_s`, the side's center, one
        send of OFFSET_PLAY_MS each, through `_offset_spring`), each checked by `_offset_stop` as it
        is read. `before` is the level before in its phase (kind 2's), or None. Returns (the
        level's record, the stop word or None)."""
        axis = s["axis"]
        foot = _offset_foot(out["nulls"], axis)
        kind, pred = offset_kind(raw_c, raw_s, before, _offset_sighted_levels(s))
        plays = []
        lv = {"phase": phase, "raw_c": raw_c, "raw_s": raw_s, "kind": kind, "pred": _r(pred, 3),
              "plays": plays}
        s["levels"].append(lv)
        word = None
        for _ in range(OFFSET_REPEATS):
            rec = self._offset_play(axis, lambda: self._offset_spring(
                s, raw_c, raw_s, OFFSET_PLAY_MS, before),
                {"kind": "spring", "side": s["side"], "phase": phase, "raw_c": raw_c, "raw_s": raw_s},
                s, echo=True)[0]
            _offset_read_play(out["baselines"], axis, rec, foot)
            rec["clean"] = _offset_clean(rec)
            plays.append(rec)
            word = self._offset_stop(s, rec, phase, pred)
            if word is not None or rec.get("over_by"):     # LG12: a place over its line ends it
                break
        if any(q.get("over_by") for q in plays):
            lv["over_by"] = "place"
        lv.update(_offset_level_read(out["baselines"], axis, plays, foot))
        lv["cp_echo"] = plays[0].get("cp_echo")
        return lv, word

    def _offset_stop(self, s, rec, phase=None, pred=None):
        """The stops for a play just read (a spring play of phase A, C, K or B, or the life pair's
        spring or push, `phase` "life"), the first that applies, stop_all first: "tripped" (its live
        pull over OFFSET_TRIP_PCT); "over" (LG7, plan 13.23.15: a phase C play whose T_on, LG12 of
        plan 13.23.17, is over `pred` x (1 + OFFSET_OVER[1]) + OFFSET_OVER[0], `pred` the level's,
        unrounded; a phase C play inside that line by its T_on and over it by its live pull is
        marked `over_by` "place", no word: its level and phase C end with it); "late"
        (LG3, `where` "window": not clean yet showing force, `_offset_forced`); then LG6 for a play
        that is not clean: while no play of the side has been clean, the word "no signal" (the side
        ends, the step does not: `_offset_side` and `_offset_axis` send nothing more on the axis),
        else "late" (`where` "missing", in every phase); "flip" (a resolved play acting against the
        side's first resolved play); "not back" (its return). Sets the side's `dir` from its first
        resolved play. Returns the word, or None."""
        live = _offset_live(rec)
        if live > OFFSET_TRIP_PCT:
            return self._offset_halt("tripped")
        limit = None if phase != "C" or pred is None else \
            pred * (1.0 + OFFSET_OVER[1]) + OFFSET_OVER[0]
        if limit is not None and (rec.get("T_on") or 0.0) > limit:     # LG12: "over" on T_on
            lv = s["levels"][-1]
            s["over"] = {"raw_c": lv["raw_c"], "raw_s": lv["raw_s"], "live": _r(rec["T_on"], 3),
                         "pred": _r(pred, 3), "limit": _r(limit, 3)}
            return self._offset_halt("over")
        if limit is not None and live > limit:      # LG12: over by its place or T_against alone
            rec["over_by"] = "place"
        if _offset_forced(rec):
            self._offset_raise("window", T_on=rec["T_on"], T_late=rec["T_late"],
                               peak_pct=rec["peak_pct"])
        if not rec["clean"]:            # LG6: a send that was not seen
            if not any(q.get("clean") for lv in s["levels"] for q in lv.get("plays") or []
                       if q is not rec):
                return "no signal"
            self._offset_raise("missing", T_on=rec["T_on"], T_late=rec["T_late"])
        if live >= OFFSET_RESOLVED_PCT and rec["dir"] is not None:
            if s["dir"] is None:
                s["dir"] = rec["dir"]
            elif rec["dir"] != s["dir"]:
                return self._offset_halt("flip")
        if not rec["return"]["back"]:
            return self._offset_halt("not back")
        return None

    def _offset_life(self, out, s, last):
        """The life pair (plan 13.23.5, R135; LG13 c of plan 13.23.17, R165): whenever `last` (the
        last level of A or C without `over_by`) is resolved and the side's `dir` is known (no longer
        only when it left the stick MOVED out), that spring once more for limits.MAX_LIFE_MS
        (through `_offset_spring`:
        kind 3, or 1) and a constant push of its T (at most HANDS_OFF_PUSH_PCT) in the side's
        direction, each read for OFFSET_LIFE_READ_S, stop_all after each read, and each through
        `_offset_stop` with the phase "life" (plan 13.23.15, F3: a play not clean is "late", `where`
        "missing", the spring's before any push; the push also "tripped" or "late" / "window");
        `delta` is the spring's gone_ms less the push's. Over OFFSET_LIFE_MS: "life". With either
        gone_ms None (the stick did not move) the place's word is "not resolvable". On the reading
        (`_offset_by_reading`, a record, no stop): `spring_step_ms`, `push_step_ms`, `step_delta`,
        `by_reading`. Returns the stop word, or None."""
        axis = s["axis"]
        if last.get("over_by") or not last.get("resolved") or last.get("T") is None or \
                s["dir"] is None or \
                offset_kind(last["raw_c"], last["raw_s"], None, _offset_sighted_levels(s))[0] is None:
            s["life"] = {"raw_c": last["raw_c"], "raw_s": last["raw_s"], "word": "not resolvable"}
            return None         # LG13 c: no level for it (not only: the stick did not move)
        life = s["life"] = {"raw_c": last["raw_c"], "raw_s": last["raw_s"]}
        foot = _offset_foot(out["nulls"], axis)
        rec, samples, t0 = self._offset_play(axis, lambda: self._offset_spring(
            s, last["raw_c"], last["raw_s"], limits.MAX_LIFE_MS, None),
            {"kind": "life spring", "side": s["side"], "phase": "life", "raw_c": last["raw_c"],
             "raw_s": last["raw_s"]}, s, OFFSET_LIFE_READ_S)
        _offset_read_play(out["baselines"], axis, rec, foot)
        rec["clean"] = _offset_clean(rec)
        life["spring"] = rec
        word = self._offset_stop(s, rec, "life")    # LG6 c: not clean, "late" before any push
        if word is not None:
            return word
        size = round(min(last["T"], HANDS_OFF_PUSH_PCT), 3)
        prec, psamples, pt0 = self._offset_play(axis, lambda: self.constant(
            SLOT_A, axis, s["dir"] * push_size(size), limits.MAX_LIFE_MS),
            {"kind": "life push", "side": s["side"], "phase": "life", "push": size}, s,
            OFFSET_LIFE_READ_S)
        _offset_read_play(out["baselines"], axis, prec, foot)
        prec["clean"] = _offset_clean(prec)
        life["push_rec"] = prec
        life["push"] = size
        word = self._offset_stop(s, prec, "life")   # F3 (plan 13.23.15): LG6 d, the trip, LG3
        if word is not None:
            return word
        life["spring_gone_ms"] = _offset_gone_ms(samples, t0, axis, self.center)
        life["push_gone_ms"] = _offset_gone_ms(psamples, pt0, axis, self.center)
        life.update(_offset_by_reading(life))   # LG13 c: a record; no stop rests on it
        if None in (life["spring_gone_ms"], life["push_gone_ms"]):
            life["word"] = "not resolvable"
            return None
        life["delta"] = life["spring_gone_ms"] - life["push_gone_ms"]
        if life["delta"] > OFFSET_LIFE_MS:
            return self._offset_halt("life")
        return None

    # -- grip (plan 13.22, R113 to R120, R123 to R125): hands on ------------------------------
    def step_grip(self):
        """Plan 13.22.5: the user holds the stick at the end of its travel, in each direction of
        GRIP_MOVES, while a spring grows by the hold's own readings (`grip_rule`). The rest first
        (after the `hands_off` line and GRIP_OFF_WAIT_S more, the lead's R126: run() leaves it to
        this step), then per direction the reach, the
        off before, phases A, C (only with a plateau), the lapse, B, stop_all and the off after, and
        the way back (`_grip_direction`). A stop of the table (`GripStop`) sends stop_all first when
        in a hold; its words are report()'s, after it. The record is `grip_read`'s to read. Says
        only GRIP_WORDS (R124); reads no key (R125). First of all, before its first line to the user
        and before any command, `grip_refusal` (ruling T831, BL4; task T845): GateRefused when the
        largest raw spring it may send would count over the hard ceiling in the per-axis sum (run()
        says `bench: refused: ...`, exit 7)."""
        refusal = grip_refusal()
        if refusal is not None:
            raise GateRefused(refusal)
        con = self.grip_console()
        out = {"axes": [], "stopped": None, "end": None, "rest": None, "torque_rest": None,
               "info_same": None}
        self.grip_log = []
        con.line("intro")
        con.line("hands_off")
        self.sleep(GRIP_OFF_WAIT_S)             # R126: a hand still leaving the stick, then the rest
        try:
            self.open()
            self.start_ffb()                    # MOZA's session start: the one command before a hold
            out["rest"] = rest = self.rest()
            out["torque_rest"] = self._rest_record(self.measure_torque_rest())
            if max(rest["noise_pp_pct"].values()) >= GRIP_REST_PP_PCT:
                raise GripStop("not at rest")
            for axis, _ in GRIP_MOVES:
                out["axes"].append({"axis": axis, "side": None, "d_hold": None, "reach_s": None,
                                    "stopped": None, "off": [], "levels": [], "a_end": None,
                                    "plateau": False, "c_end": None, "lapse": None, "sweep": None,
                                    "t0": None, "phases": []})
                self._grip_direction(out["axes"][-1], con)
        except GripStop as e:
            out["stopped"] = e.word
            if out["axes"]:
                out["axes"][-1]["stopped"] = e.word
        out["end"] = GRIP_END.get(out["stopped"], "end_stopped")
        try:
            out["info_same"] = self.base.info() == (self.scale or {}).get("info")
        except base.BaseError:
            out["info_same"] = False
        out.update(grip_read(out))
        return out

    def _grip_phase(self, g, a, phase):
        t = self.clock()
        self.grip_log.append((g.axis, phase, t))
        a["phases"].append([phase, _r(t, 6)])

    def _grip_halt(self, g, word):
        """A stop of plan 13.22.5's table: stop_all first when in a hold (steps 3 to 8), then out."""
        if g.held:
            self.stop_all()
        raise GripStop(word)

    def _grip_pass(self, g):
        """One pass: the stall check, the torque read (tripped, away), the stick's newest sample
        (silence, left), each stop before anything else of the pass. Appends (t, reading, place)."""
        from .moza import FULL_TORQUE
        now = self.clock()
        if g.held and g.last_pass is not None and now - g.last_pass > GRIP_STALL_S:
            self._grip_halt(g, "stalled")
        g.last_pass = now
        tx, ty = self.base.torque_xy()
        t = self.clock()
        r = tx if g.axis == "x" else ty
        if g.held and g.B0 is not None:
            pull = g.toward * (r - g.B0) * 100.0 / FULL_TORQUE
            g.trip = g.trip + 1 if pull > GRIP_TRIP_PCT else 0
            if g.trip >= GRIP_IN_A_ROW:
                self._grip_halt(g, "tripped")
            if g.level_start is not None and t - g.level_start >= GRIP_SETTLE_S:
                low = -max(GRIP_AWAY_FLOOR_PCT, GRIP_AWAY_NOISE * g.noise)
                g.away = g.away + 1 if pull < low else 0
                if g.away >= GRIP_IN_A_ROW:
                    self._grip_halt(g, "away")
            else:
                g.away = 0
        s = self.stick.poll()
        ts = self.clock()
        if s is None:
            if ts - g.last_report > HID_SILENCE_S:
                self._grip_halt(g, "silence")
        else:
            g.last_report, g.sample = ts, s
            if g.held and abs(s[g.i] - g.c - g.d_hold) > GRIP_LEFT:
                self._grip_halt(g, "released")
        g.reads.append((t, r, None if g.sample is None else g.sample[g.i] - g.c))
        return s

    def _grip_pace(self, begun):
        if self.clock() - begun < POLL_S:
            self.sleep(POLL_S)

    def _grip_span(self, g, seconds, level=None, con=None):
        """The held loop for `seconds`: each pass, then the level's spring when it is due (at its
        start and every REFRESH_S, each MAX_LIFE_MS long, only on the held axis), then the count.
        Returns the span's reads."""
        start, first = self.clock(), len(g.reads)
        while self.clock() - start < seconds:
            begun = self.clock()
            self._grip_pass(g)
            if level is not None and (g.last_send is None or
                                      self.clock() - g.last_send >= limits.REFRESH_S - 1e-9):
                self.spring_raw(SLOT_SPRING, g.axis, level["raw_c"], level["raw_s"],
                                limits.MAX_LIFE_MS)
                g.last_send = self.clock()
            if g.held and con is not None:      # the seconds left rounded up, never under 1 (W1)
                n = max(1, GRIP_HOLD_S - int(self.clock() - g.t_hold))
                if n != g.last_n:
                    g.last_n = n
                    con.count(n)
            self._grip_pace(begun)
        return g.reads[first:]

    def _grip_off(self, g, con):
        """An off (nothing sent): (its record, B raw, noise in percent of torque)."""
        from .moza import FULL_TORQUE
        start = self.clock()
        rs = [r for _, r, _ in self._grip_span(g, GRIP_OFF_S, con=con)]
        b = _median(rs)
        mad = GRIP_MAD * _median([abs(r - b) for r in rs])
        return ({"t": _r((start + self.clock()) / 2 - g.t_hold, 3), "B": _r(b, 6),
                 "noise": _r(mad, 6), "n": len(rs)}, b, mad * 100.0 / FULL_TORQUE)

    def _grip_level(self, g, a, phase, c, raw_s, pred, con):
        """One level: sent at its start and refreshed, read for GRIP_LEVEL_S; T live against B0."""
        from .moza import FULL_TORQUE
        start = self.clock()
        g.level_start, g.last_send, g.away = start, None, 0
        self._grip_phase(g, a, phase)
        lv = {"raw_c": int(round(c * 100)), "raw_s": raw_s}
        reads = self._grip_span(g, GRIP_LEVEL_S, level=lv, con=con)
        g.level_start, g.level_last_send = None, g.last_send
        late = [r for t, r, _ in reads if t >= start + GRIP_SETTLE_S]
        med = _median(late)
        places = [d for _, _, d in reads if d is not None]
        a["levels"].append({"phase": phase, "c": c, "raw_c": lv["raw_c"], "raw_s": raw_s,
                            "t": _r(start - g.t_hold, 3), "pred": _r(pred, 3), "med": _r(med, 6),
                            "n": len(late), "d": _pct(sum(places) / len(places)) if places else None})
        T = None if med is None else g.toward * (med - g.B0) * 100.0 / FULL_TORQUE
        return {"c": c, "raw_s": raw_s, "T": T if T is not None else 0.0,
                "resolved": T is not None and T >= max(GRIP_RESOLVE_PCT, GRIP_NOISE_TIMES * g.noise)}

    def _grip_reach(self, g, a, con):
        """Step 2 (nothing sent): until the stick has been GRIP_AT_STOP out on the asked axis, still,
        for GRIP_HELD_S; the reminders; "not held" after GRIP_REACH_S."""
        t_move, said, run_from, side, window = self.clock(), 0, None, None, []
        while True:
            begun = self.clock()
            s = self._grip_pass(g)
            now = self.clock()
            if s is not None:
                d = s[g.i] - g.c
                if abs(d) >= GRIP_AT_STOP and (side is None or math.copysign(1.0, d) == side):
                    if run_from is None:
                        run_from, side = s[0], math.copysign(1.0, d)
                    window = [w for w in window + [(s[0], d)] if w[0] >= now - GRIP_HELD_S]
                    places = [w[1] for w in window]
                    if now - run_from >= GRIP_HELD_S and max(places) - min(places) < GRIP_STILL_PP:
                        g.d_hold, g.arrive = sum(places) / len(places), window[0][0]
                        a["side"], a["d_hold"] = int(side), _pct(g.d_hold)
                        a["reach_s"] = _r(now - t_move, 3)
                        return
                else:
                    run_from, side, window = None, None, []
            if said < len(GRIP_WAITING_S) and now - t_move >= GRIP_WAITING_S[said]:
                con.line("waiting", g.axis)
                said += 1
            if now - t_move >= GRIP_REACH_S:
                raise GripStop("not held")
            self._grip_pace(begun)

    def _grip_back(self, g):
        """Step 9 (nothing sent): reads until the stick is home and still, at most GRIP_BACK_S;
        (when it came 1 % off the held place, when it was back) or None for either."""
        t_done, window, left_at = self.clock(), [], None
        while self.clock() - t_done < GRIP_BACK_S:
            begun = self.clock()
            s = self._grip_pass(g)
            now = self.clock()
            if s is not None:
                d = s[g.i] - g.c
                if left_at is None and abs(d - g.d_hold) > GRIP_LEFT:
                    left_at = s[0]
                window = [w for w in window + [s] if w[0] >= now - STILL_SPAN_S]
                if now - t_done >= STILL_SPAN_S and \
                        abs(window[-1][1] - self.center[0]) <= STILL_NEAR and \
                        abs(window[-1][2] - self.center[1]) <= STILL_NEAR and \
                        _pp(window, 1) < STILL_MOVE and _pp(window, 2) < STILL_MOVE:
                    return left_at, now
            self._grip_pace(begun)
        return left_at, None

    def _grip_direction(self, a, con):
        """Plan 13.22.5, steps 2 to 9, for one direction (`a`, its record)."""
        from .moza import FULL_TORQUE
        axis = a["axis"]
        g = _GripHold(axis, 1 if axis == "x" else 2, self.center[0 if axis == "x" else 1],
                      self.clock())
        self._grip_phase(g, a, "reach")
        con.line("move", axis)
        self._grip_reach(g, a, con)                         # GripStop("not held") inside
        reach_end = len(g.reads)
        con.line("hold")
        g.held, g.t_hold = True, self.clock()
        a["t0"] = _r(g.t_hold, 6)
        self._grip_phase(g, a, "off")                       # step 3: nothing sent
        rec, g.B0, g.noise = self._grip_off(g, con)
        a["off"].append(rec)
        g.toward = 1.0 if g.B0 >= 0 else -1.0
        b_pct = abs(g.B0) * 100.0 / FULL_TORQUE
        if b_pct < GRIP_BASE_MIN_PCT or b_pct >= GRIP_HEADROOM_PCT or g.noise > GRIP_NOISE_MAX_PCT:
            raise GripStop("no base pull" if b_pct < GRIP_BASE_MIN_PCT else "motor full"
                           if b_pct >= GRIP_HEADROOM_PCT else "noisy")      # nothing was sent
        done = []                                           # step 4: phase A at raw 2,500
        for c in GRIP_COEFS + (None,):                      # None: after the last, "top" or "full"
            pred, end = grip_rule("A", c, done[-1] if done else None, g.noise, b_pct)
            if end is not None:
                a["a_end"] = end
                break
            done.append(self._grip_level(g, a, "A", c, GRIP_A_SAT_RAW, pred, con))
        last, top_c = done[-1], done[-1]["c"]
        # HR2: no plateau from a phase A that ended "full": a flat top there is the motor's
        a["plateau"] = bool(a["a_end"] != "full" and last["resolved"] and len(done) > 1 and
                            last["T"] <= GRIP_PLATEAU * done[-2]["T"])
        if a["plateau"]:                                    # step 5: phase C, only with a plateau
            for raw_s in GRIP_SAT_UP_RAW + (None,):
                pred, end = grip_rule("C", raw_s, last, g.noise, b_pct)
                if end is not None:
                    a["c_end"] = end
                    break
                lv = self._grip_level(g, a, "C", top_c, raw_s, pred, con)
                lv["grew"], last = lv["T"] > GRIP_PLATEAU * last["T"], lv
        self._grip_phase(g, a, "lapse")                     # step 6: the last level not sent again
        last_send, index = g.level_last_send, len(a["levels"]) - 1
        self._grip_span(g, GRIP_LAPSE_S, con=con)
        after = [(t, r) for t, r, _ in g.reads if t >= last_send]
        over = [t for t, r in after if g.toward * (r - g.B0) * 100.0 / FULL_TORQUE > last["T"] / 3.0]
        life_ms = round((over[-1] - last_send) * 1000) if over else 0
        a["lapse"] = {"level": index, "last_send": _r(last_send - g.t_hold, 3), "life_ms": life_ms,
                      "reads": [[round((t - last_send) * 1000), _r(r, 6)] for t, r in after]}
        if last["T"] >= max(GRIP_LIFE_FLOOR_PCT, GRIP_LIFE_NOISE * g.noise) and \
                life_ms > GRIP_LIFE_LATE_MS:
            self._grip_halt(g, "life")
        if a["a_end"] != "no signal":                       # step 7: phase B, low saturations
            for raw_s in GRIP_SAT_LOW_RAW:
                self._grip_level(g, a, "B", top_c, raw_s, None, con)
        self._grip_phase(g, a, "stop")                      # step 8
        self.stop_all()
        self._grip_span(g, GRIP_STOP_GAP_S, con=con)
        self._grip_phase(g, a, "off")
        a["off"].append(self._grip_off(g, con)[0])
        g.held = False                                      # step 9: the way back, nothing sent
        con.line("done", axis)
        self._grip_phase(g, a, "back")
        back_from = len(g.reads)
        left_at, back_at = self._grip_back(g)
        out_reads, in_reads = g.reads[:reach_end], g.reads[back_from:]
        t_out = next((t for t, _, d in out_reads if d is not None and abs(d) > GRIP_LEFT), None)
        out_s = None if t_out is None else _r(g.arrive - t_out, 3)
        in_s = None if left_at is None or back_at is None else _r(back_at - left_at, 3)
        a["sweep"] = {"out": _grip_bins(out_reads), "in": _grip_bins(in_reads),
                      "out_s": out_s, "in_s": in_s,
                      "out_fast": None if out_s is None else out_s < GRIP_FAST_S,
                      "in_fast": None if in_s is None else in_s < GRIP_FAST_S}


    def step_damper(self):
        """Plan 4.10 Z8, 4.11 C8: a push of DAMPER_PUSH % of torque on y without and with an SDK
        damper of saturation DAMPER_SATURATION % in the counted unit of 10000, sent as the fixed raws
        DAMPER_COEFFICIENT_RAW and DAMPER_SATURATION_RAW through the raw damper whatever
        FULL_SCALE["saturation"] holds (the lead's ruling A2 on stage G-B); the two return records
        are the result, no rule but the return."""
        from .moza import BenchBase
        size = push_size(DAMPER_PUSH)
        BenchBase._check_spring_raw(SLOT_SPRING, "y", DAMPER_COEFFICIENT_RAW,    # Refused: nothing
                                    DAMPER_SATURATION_RAW, limits.MAX_LIFE_MS)   # sent
        self.open()
        rest = self.measure_torque_rest()
        out = {"torque_rest": self._rest_record(rest), "failed": []}
        for label, damper in (("without", False), ("with", True)):
            self.wait_still()
            if damper:
                self.damper_raw(SLOT_SPRING, "y", DAMPER_COEFFICIENT_RAW, DAMPER_SATURATION_RAW,
                                limits.MAX_LIFE_MS)
                self.hold(SPRING_LEAD_S)
            p = self.push(size, "y", still=False)
            if damper:                              # live through the return
                self.damper_raw(SLOT_SPRING, "y", DAMPER_COEFFICIENT_RAW, DAMPER_SATURATION_RAW,
                                limits.MAX_LIFE_MS)
            ret = self._return("y", self.clock())
            out[label] = {"peak_pct": _pct(p["peak"] or 0.0), "end_pct": _pct(p["end"] or 0.0),
                          "return": ret}
            if not ret["back"]:
                out["failed"] = [_not_back(ret, "damper, the push %s the damper" % label)]
                return out
        return out

    def _life_play(self, slot, pct, floor, sends):
        """One play of `life` (plan 4.10 Z9, Z10) from a still stick: the square sent `sends`
        times, REFRESH_S of measure (with torque) after each but the last and LIFE_READ_S after the
        last, then its return. (record, reads over the floor, t0)."""
        self.wait_still()
        t0, samples, reads, sends_ms = None, [], [], []
        for n in range(sends):
            t = self.clock()
            t0 = t if t0 is None else t0
            sends_ms.append(round((t - t0) * 1000))
            self.periodic(slot, "square", "y", pct, LIFE_PERIOD_MS, limits.MAX_LIFE_MS)
            s, r = self.measure(limits.REFRESH_S if n < sends - 1 else LIFE_READ_S, torque=True)
            samples += s
            reads += r
        ret = self._return("y", self.clock())
        over = [r for r in reads if abs(r[2] - self.torque_rest["y"]) > floor]
        shown = [r for r in over if r[0] - t0 <= LIFE_SHOW_S]
        d = self.disp(samples, "y")
        rec = {"end_ms": round((over[-1][0] - t0) * 1000) if over else None, "reads": len(reads),
               "shown_reads": len(shown), "pp_pct": _pct(max(d) - min(d)) if d else None,
               "return": ret}
        if sends > 1:
            rec["sends_ms"] = sends_ms
            gaps = [b[0] - a[0] for a, b in zip(over, over[1:])]
            rec["gap_ms"] = round(max(gaps) * 1000) if gaps else None
        return rec

    def step_life(self):
        """Plan 4.6 E, 4.10 Z9, Z10 (R3, R51): a 25 ms square on y at the still share, timed by the
        torque reading (the stick does not show it): once on SLOT_A, ending MAX_LIFE_MS after its
        send; then re-sent LIFE_RESENDS times REFRESH_S apart on SLOT_B, with no stretch over
        LIFE_GAP_MS without a read over the floor and its end MAX_LIFE_MS after the last send."""
        share = still_share(self.axis_rows("y"))
        if share is None:
            return {"failed": ["no square of the scale step left y still: an Architect cuts this "
                               "step"]}
        pct = at(share)
        floor = life_floor(pct)
        self.open()
        rest = self.measure_torque_rest()
        life = limits.MAX_LIFE_MS
        out = {"share": share, "pct": pct, "floor": _r(floor), "end_ms": None,
               "torque_rest": self._rest_record(rest), "failed": []}
        once = out["once"] = self._life_play(SLOT_A, pct, floor, 1)
        out["end_ms"] = end = once["end_ms"]
        if not once["return"]["back"]:
            out["failed"] = [_not_back(once["return"], "life, the square sent once")]
        elif once["shown_reads"] < LIFE_MIN_READS:
            out["failed"] = ["the square does not show in the torque reading"]
        elif not life - LIFE_EARLY_MS <= end <= life + LIFE_LATE_MS:
            out["failed"] = ["the square did not end at %d ms (%s)" % (life, end)]
        if out["failed"]:
            return out
        again = out["resent"] = self._life_play(SLOT_B, pct, floor, LIFE_RESENDS + 1)
        last = again["sends_ms"][-1]
        if not again["return"]["back"]:
            out["failed"] = [_not_back(again["return"], "life, the re-sent square")]
        elif again["shown_reads"] < LIFE_MIN_READS:
            out["failed"] = ["the square does not show in the torque reading"]
        elif again["gap_ms"] is not None and again["gap_ms"] > LIFE_GAP_MS:
            out["failed"] = ["the re-sent effect cut out for %d ms" % again["gap_ms"]]
        elif not last + life - LIFE_EARLY_MS <= again["end_ms"] <= last + life + LIFE_LATE_MS:
            out["failed"] = ["the re-sent effect ended at %s ms, %d expected"
                             % (again["end_ms"], last + life)]
        return out

    def step_kill(self):
        """Plan 4.6 F, 4.10 Z11 (R3): the child holds a push at the home share on y, re-sent as the
        service re-sends; the stick must be held out before the kill (the mean of its last
        KILL_PP_S at least MOVED from the center), and back within 0.2 % of the center at most
        KILL_LIMIT_MS after it, watched for KILL_WATCH_S."""
        share = home_share(self.axis_rows("y"))
        if share is None:
            return {"share": None, "end_after_kill_ms": None,
                    "failed": ["no push of the scale step moved y 0.5 % of travel and was home "
                               "within 100 ms: an Architect cuts this step"]}
        out = {"share": share, "pct": at(share)}
        self.wait_still()
        child = self.child("push")
        try:
            before = self.hold(KILL_HOLD_S)
            tail = [s for s in before if s[0] >= before[-1][0] - KILL_PP_S] if before else []
            held = sum(s[2] - self.center[1] for s in tail) / len(tail) if tail else 0.0
            out["held_pct"] = _pct(held)
            if abs(held) < MOVED:
                t0 = before[0][0] if before else self.clock()
                out.update(end_after_kill_ms=None, before=_curve_at(
                    before, self.center[1], t0, range(0, round(KILL_HOLD_S * 1000) + 1, 100)),
                    failed=["the child's push does not hold the stick out: the kill cannot be "
                            "timed"])
                return out
            t_kill = self.clock()
            child.kill()
            child.wait(5)
            after = self.hold(KILL_WATCH_S)
            end = _vibration_end(after, self.center[1], t_kill)
        finally:
            _end(child)
        out["end_after_kill_ms"] = end
        # its 0 ms point is the stick at the kill: the last sample before it (on REAL_CLOCK no sample
        # after the kill shares its time, plan 13.17.4 V1)
        out["after"] = _curve_at(before[-1:] + after, self.center[1], t_kill, KILL_CURVE_MS)
        if end is None:
            out["failed"] = ["the stick was not out at the kill"]
        elif end > KILL_LIMIT_MS:
            out["failed"] = ["the push outlived the killed process"]
        else:
            out["failed"] = []
        return out

    def hold_file(self):
        """The hold the children take (plan 13.18 L7): in a --fake run a file beside the results
        (`--lock`; its note is `<stem>-hold.json`, never the results file), in a real run the
        machine's, `hold.path()`. Never written into a record (a real one is under the user's
        profile)."""
        return self.out.with_name(self.out.stem + "-hold.lock") if self.fake else hold.path()

    def step_second(self):
        """Plan 13.18 L8 (R79), no force sent: with a `hold` child holding the base, (1) a second
        `hold` child must answer "locked" (`second_hold`); (2) an `open` child, a reader in a real
        run, records the SDK's own answer to a second program (`sdk_second_open`, no rule); (3) after
        the holder is ended, `hold.held()` must read false within SECOND_FREED_S (`freed_ms`, from
        the kill). This process takes no hold and loads no SDK (NO_SDK_STEPS)."""
        out = {"second_hold": None, "sdk_second_open": None, "freed_ms": None, "failed": []}
        path = self.hold_file()
        holder = self.child("hold")
        try:
            for what, key in (("hold", "second_hold"), ("open", "sdk_second_open")):
                p = self.child(what, wait_ready=False)
                try:
                    out[key] = p.stdout.readline().strip() or "no answer"
                    if out[key] != "ready":             # a child that is ready runs until killed
                        try:
                            p.wait(30)
                        except subprocess.TimeoutExpired:
                            pass
                finally:
                    _end(p)
        except BaseException:
            _end(holder)
            raise
        t_kill = REAL_CLOCK()
        _end(holder)
        while True:
            if not hold.held(path):
                out["freed_ms"] = round((REAL_CLOCK() - t_kill) * 1000)
                break
            if REAL_CLOCK() - t_kill > SECOND_FREED_S:
                break
            time.sleep(SECOND_POLL_S)
        if out["second_hold"] != "locked":
            out["failed"].append("a second program was not held off (%s)" % out["second_hold"])
        if out["freed_ms"] is None:
            out["failed"].append("the hold was not freed by the holder's end")
        return out

    def step_reader(self):
        """Bench step J6 (plan 13.18, review T748's F4; T762): this process holds the base and plays
        one sine of READER_PLAY at HANDS_OFF_PCT, sent with MAX_LIFE_MS and re-sent every REFRESH_S,
        reading the torque, while a `--child reader` (`reader_child`) opens a reader base, reads
        what the probe reads and closes it, READER_CALLS times. Each call starts on this process's
        word ("open", "close"), written right after a send, and the next re-send waits
        READER_HOLD_OFF_S; the child answers each with its own times (REAL_CLOCK, which crosses
        processes) and its error's words, if any. The play: READER_LEAD_S alone first (its "before"),
        READER_SETTLE_S after each answer, READER_AFTER_S after the last; then it is left to end and
        the stick's return is recorded. Judged by `_reader_proof` on the record's `trace` and
        `rest`: no gap over READER_GAP_PERIODS periods without a read over a third of the command,
        and each window of a call within READER_AMP of the lead-in's amplitude. A call answered
        with an error fails the step with its words (a reader that cannot open); a call not answered
        within READER_WAIT_S, or a child that does not start or ends early, fails it too, and no
        more words are given. Real time only (REAL_TIME_STEPS)."""
        wave, axis, period = READER_PLAY
        m = bench_size(HANDS_OFF_PCT)
        out = {"wave": wave, "axis": axis, "period_ms": period, "bench_size": m,
               "duration_ms": limits.MAX_LIFE_MS, "hold_off_ms": round(READER_HOLD_OFF_S * 1000),
               "calls": [], "failed": []}
        self.open()
        child = self.reader_child()
        lines = _Lines(child.stdout)
        try:
            first = lines.get(READER_START_S)
            if first is None or first[1] != "ready":
                out["failed"].append("the reader did not start (%s)" % (
                    "no answer" if first is None or first[1] is None else first[1]))
                return out
            self.wait_still()
            rest = self.measure_torque_rest()
            samples, reads, sends = [], [], []
            due = [None]                        # the next re-send's time

            def send():
                self.periodic(SLOT_B, wave, axis, m, period, limits.MAX_LIFE_MS)
                now = self.clock()
                sends.append(now)
                due[0] = now + limits.REFRESH_S
                return now

            def play(seconds, answer=False):
                """Play on for `seconds`, re-sending when due; with `answer`, until the child's next
                line, which is returned ((time seen, line); None when the time runs out)."""
                end = self.clock() + seconds
                while True:
                    if answer:
                        got = lines.get()
                        if got is not None:
                            return got
                    now = self.clock()
                    if now >= end:
                        return None
                    if now >= due[0]:
                        send()
                        continue
                    s, r = self.measure(min(due[0], end) - now, torque=True)
                    samples.extend(s)
                    reads.extend(r)

            t0 = send()
            play(READER_LEAD_S)
            lead_end = self.clock()
            ended = None                        # why no more words are given
            for n in range(1, READER_CALLS + 1):
                for call in ("open", "close"):
                    word = send()
                    due[0] = word + READER_HOLD_OFF_S
                    try:
                        child.stdin.write(call + "\n")
                        child.stdin.flush()
                    except (OSError, ValueError):
                        ended = "the reader ended before its %d%s %s" % (n, _nth(n), call)
                        break
                    got = play(READER_WAIT_S, answer=True)
                    rec = _reader_call(n, call, got, word, t0)
                    out["calls"].append(rec)
                    if got is None or got[1] is None or rec.get("answer") is not None:
                        ended = rec["error"]
                        break
                    play(READER_SETTLE_S)
                if ended is not None:
                    break
            try:
                child.stdin.write("end\n")
                child.stdin.flush()
            except (OSError, ValueError):
                pass
            play(READER_AFTER_S)
            t_stop = self.clock()
            s, r = self.measure(limits.MAX_LIFE_MS / 1000.0 + PLAY_TAIL_S, torque=True)
            samples.extend(s)
            reads.extend(r)
            ret = self._return(axis, self.clock())
        finally:
            try:
                child.stdin.close()
            except OSError:
                pass
            _end(child)
            lines.close()
        out.update(rest={"x": _r(rest["x"]), "y": _r(rest["y"])},
                   sends_ms=[round((t - t0) * 1000.0, 1) for t in sends],
                   lead_ms=round((lead_end - t0) * 1000.0, 1),
                   stop_ms=round((t_stop - t0) * 1000.0, 1),
                   trace=[[round((q[0] - t0) * 1000.0, 1), round(q[1], 4), round(q[2], 4)]
                          for q in reads],
                   stick=_stick_list(samples, t0, self.disp(samples, axis)))
        proof = _reader_proof(out["trace"], out["rest"], axis, m, period, out["calls"],
                              out["lead_ms"], out["stop_ms"])
        k = 1 if axis == "x" else 2
        for rec, fig in zip(out["calls"], proof.pop("calls")):
            rec.update(fig)
            rec["around"] = [[q[0], _r(q[k] - out["rest"][axis])] for q in out["trace"]
                             if fig["window_ms"][0] <= q[0] <= fig["window_ms"][1]]
        out.update(proof)
        out["failed"] = [c["error"] for c in out["calls"] if c.get("error")] + proof["failed"]
        if ended is not None and ended not in out["failed"]:
            out["failed"].insert(0, ended)
        out["return"] = ret
        if not ret["back"]:
            out["failed"].append(_not_back(ret, "reader, the play"))
        return out

    def reader_child(self):
        """Bench step J6's reader (`--child reader`, `run_reader`), its stdin ours to give words on;
        under --fake it appends its calls to `reader_log()` (a FakeBenchBase's `readers`)."""
        cmd = [sys.executable, str(ENTRY), "bench", "--child", "reader"]
        if self.fake:
            cmd += ["--fake", "--trace", str(self.reader_log())]
        return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, bufsize=1)

    def reader_log(self):
        """The file a --fake reader child appends its calls to, beside the results."""
        return self.out.with_suffix(".readers")

    def step_after(self):
        info = self.open().info()
        first = self.result["steps"].get("smoke", {}).get("info")
        return {"info": info, "equals_smoke": None if first is None else info == first,
                "failed": ["info() differs from smoke's first reading"]
                if first is not None and info != first else []}

    # -- the gate (R43) ------------------------------------------------------------------------
    def gate(self, name):
        """Before a step but `scale` when this run has no passed scale step: the newest result file
        with a scale step must have it passed and, for a step that opens the SDK here, its `info`
        must equal the base's `info()` now (a read; nothing is sent). A NO_SDK step's force is its
        child's, which checks the info itself (`--expect`). GateRefused otherwise."""
        found = newest_scale(self.out.parent, self.fake, exclude=self.out)
        if found is None:
            raise GateRefused("no scale step on record (run --step scale first)")
        path, step = found
        info = None if name in NO_SDK_STEPS else self.open().info()
        why = gate_word(step, info)
        if why is not None:
            raise GateRefused("%s (%s)" % (why, path.name))
        self.scale, self.gate_file = step, path
        self.result["gate"] = path.name

    # -- children ------------------------------------------------------------------------------
    def child(self, what, wait_ready=True):
        cmd = [sys.executable, str(ENTRY), "bench", "--child", what]
        if self.gate_file is not None:
            cmd += ["--expect", str(self.gate_file)]
        if self.fake:
            cmd += ["--fake", "--lock", str(self.hold_file()),
                    "--trace", str(self.out.with_suffix(".trace"))]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if wait_ready:
            word = p.stdout.readline().strip()
            if word != "ready":
                _end(p)
                if word == "locked":                    # plan 13.18 L6: not ours to wait for
                    raise BenchStop("the base is held by another scffb program")
                raise BenchStop("the child did not start: %s (%s)" % (what, word or "no answer"))
        return p

    # -- the run -------------------------------------------------------------------------------
    def write(self):
        self.out.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.out.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.result, indent=1, default=str), encoding="utf-8")
        os.replace(str(tmp), str(self.out))

    def run(self, steps):
        failed_steps = []                   # plan 13.17.4 V6: the carry-on steps that failed
        self.user_run = "grip" in steps     # plan 13.22.6: the user reads only GRIP_WORDS
        try:
            for name in steps:
                # the later steps stop at a tenth of the travel (plan 4.10 Z3); scale has its line
                self.stop_travel = None if name in ("scale", "period") else LATER_STOP_TRAVEL
                if name not in ("scale", "period") and self.scale is None:   # period: its own
                    self.gate(name)
                # children run in real time (REAL_TIME_STEPS), and a NO_SDK step never where the
                # SDK was loaded: either in a fresh process of its own
                fresh = (name in REAL_TIME_STEPS and not self.realtime) or \
                    (name in NO_SDK_STEPS and self.sdk_loaded)
                if name in NO_SDK_STEPS or fresh:
                    self.close()
                if fresh:
                    self.result["steps"][name] = self.in_fresh_process(name)
                    self.write()
                    self.report(name)
                    if self.result["steps"][name].get("failed"):
                        raise BenchStop("%s failed" % name)
                    continue
                if name in NO_SDK_STEPS:
                    if self.center is None:
                        self.rest()
                elif self.center is None and name not in ("smoke", "scale", "period", "grip"):
                    self.open()
                    self.rest()
                key = "scale" if name == "period" else name     # period writes a scale record
                self.result["steps"][key] = step = getattr(self, "step_" + name)()
                self.write()
                if key == "scale" and step.get("passed"):
                    self.scale, self.gate_file = step, self.out
                self.report(key)
                if step.get("failed"):
                    if name in CARRY_ON and not step.get("halt"):      # V6: recorded, the run goes on
                        failed_steps.append(name)
                        self.result["failed_steps"] = list(failed_steps)
                        self.write()
                        continue
                    raise BenchStop("%s failed" % name)
            if failed_steps:
                self.say("bench: finished, failed: %s" % ", ".join(failed_steps))
                return EXIT_FAIL
            return EXIT_OK
        except GateRefused as e:
            self.result["stopped"] = "refused: %s" % e
            self.say("bench: refused: %s" % e)
            return EXIT_GATE
        except (BenchStop, base.BaseError) as e:
            self.result["stopped"] = "%s: %s" % (type(e).__name__, e)
            if not self.user_run:
                self.say("bench: stopped: %s" % self.result["stopped"])
            elif not self.grip_console().ended:     # plan 13.22.6: stop_all first, words after
                try:
                    if self.base is not None and self.sent_any:
                        self.stop_all()
                except base.BaseError:
                    pass
                self.grip_console().line("end_stopped")
            return EXIT_FAIL
        finally:
            try:
                if self.base is not None and self.sent_any:
                    self.stop_all()
            except base.BaseError:
                pass
            self.close()
            self.write()
            if self.fake:           # the children's trace, their hold and its note, the readers'
                lock = self.hold_file()
                for leftover in (self.out.with_suffix(".trace"), lock, lock.with_suffix(".json"),
                                 self.reader_log()):
                    try:
                        leftover.unlink()
                    except OSError:
                        pass

    def in_fresh_process(self, name):
        """A NO_SDK step in a new process that never loads the SDK; its results file is read back.
        That process runs the gate itself: it finds this run's file, whose scale step passed."""
        out = self.out.with_name(self.out.stem + "-" + name + ".json")
        cmd = [sys.executable, str(ENTRY), "bench", "--step", name, "--out", str(out)]
        if self.fake:
            cmd.append("--fake")
        code = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            r = json.loads(out.read_text(encoding="utf-8"))
            step = r["steps"][name]
        except (OSError, ValueError, KeyError):
            step = {"failed": ["the step's own process wrote no result (exit %d)" % code]}
        return step

    def report(self, name):
        r = self.result["steps"][name]
        if name == "grip":              # plan 13.22.6: the closing sentence only, after any stop_all
            self.grip_console().line(r.get("end") or "end_stopped")
            return
        if name == "scale":
            if r.get("passed"):
                def num(d, axis):               # finding D (review T844): never "None"
                    d = d if isinstance(d, dict) else {}
                    return "-" if axis not in d else ("not read" if d[axis] is None else d[axis])

                # a record from before ruling T836 has no E_fast, one from before T846 no E_unit
                pm, ef, eu, e40 = (r.get(k) for k in ("period_ms", "E_fast", "E_unit", "E"))
                self.say("scale: passed, found %s, E fast y %s x %s, unit y %s x %s (40 Hz y %s x "
                         "%s), period y %s x %s ms%s"
                         % (r.get("found") or "-", num(ef, "y"), num(ef, "x"), num(eu, "y"),
                            num(eu, "x"), num(e40, "y"), num(e40, "x"), num(pm, "y"),
                            num(pm, "x"),
                            ", the ladder from %s" % r["ladder_from"] if r.get("ladder_from")
                            else ""))
            else:
                self.say("scale: FAILED %s" % r.get("failed_rule"))
            return
        if name == "reader":            # bench step J6: its figures, not its reads
            self.say("reader: %s %s" % ("FAILED" if r.get("failed") else "ok", json.dumps({
                "calls": [[c.get("n"), c.get("call"), c.get("ms"), c.get("gap_ms"), c.get("amp")]
                          for c in r.get("calls") or []],
                "before": r.get("before"), "longest_gap_ms": r.get("longest_gap_ms"),
                "failed": r.get("failed")}, default=str)))
            return
        brief = {k: _brief(v) for k, v in r.items() if k not in ("rows", "info", "info_after_start",
                                                                 "info_end", "rest", "before")}
        self.say("%s: %s %s" % (name, "FAILED" if r.get("failed") else "ok",
                                json.dumps(brief, default=str)))


def _brief(v):
    """A say line's view of a result value: a return record (plan 4.8 U) as its back and ms."""
    if isinstance(v, dict):
        if "curve" in v and "back" in v:
            return {"back": v["back"], "ms": v.get("ms")}
        return {k: _brief(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_brief(x) for x in v]
    return v


def _pp(samples, i):
    vals = [s[i] for s in samples]
    return max(vals) - min(vals) if vals else 0.0


def _pp_rest(rest, axis):
    return rest["noise_pp_pct"][axis] / 100.0


def _back_words(ret):
    """The say line's end for a return record (plan 4.8 U)."""
    return ", back in %d ms" % ret["ms"] if ret["back"] else ", not back"


def _not_back(ret, where):
    """The scale step's failed rule for a return that was not back (plan 4.8 U, R47)."""
    rest = ret["rest"]
    return ("the stick did not come back within %s %% of travel in %s s, %s: it rests at y %+.2f %%, "
            "x %+.2f %%" % ("%g" % (100 * STILL_NEAR), "%g" % RETURN_WAIT_S, where,
                            100 * (rest["y"] or 0), 100 * (rest["x"] or 0)))


def _median(values):
    return statistics.median(values) if values else None


def _shake(axis, magnitude, period, d):
    return {"axis": axis, "magnitude": magnitude, "period_ms": period,
            "pp_pct": _pct(max(d) - min(d)) if d else None,
            "mean_pct": _pct(sum(d) / len(d)) if d else None}


def _smoke_agree(settled):
    """Plan 4.6 V4: each later push within the larger of SMOKE_SPREAD of the first and SMOKE_FLOOR
    of travel of the first (settled displacements, fractions of travel)."""
    first = settled[0]
    return all(abs(p - first) <= max(SMOKE_SPREAD * first, SMOKE_FLOOR) for p in settled[1:])


def _torque_flips(points, dead):
    """Plan 4.9 AB: the times of the sign flips of [(t seconds, reading minus rest)], in time order.
    A point's side is +1 over `dead`, -1 under `-dead`, else none (it changes nothing). The first
    side only sets the state (the square's start is not a flip); each later change of side is a
    flip, timed at the middle between its point and the point before it, whatever that one's side."""
    state, before, flips = None, None, []
    for t, v in points:
        side = 1 if v > dead else (-1 if v < -dead else None)
        if side is not None and side != state:
            if state is not None:
                flips.append((before + t) / 2.0)
            state = side
        before = t
    return flips


def _torque_period(points, dead, min_flips=PERIOD_MIN_FLIPS):
    """Plan 4.9 AB (R49): (period ms or None, flips) of a square's torque reading: twice the span
    from the first flip to the last over the flips less one, to 0.1 ms; None under PERIOD_MIN_FLIPS
    flips. The span, never a single gap: with a read every 19 ms one gap at 100 ms is 38 or 57 ms."""
    flips = _torque_flips(points, dead)
    if len(flips) < min_flips:
        return None, len(flips)
    return round(2000 * (flips[-1] - flips[0]) / (len(flips) - 1), 1), len(flips)


def _fit_period(points):
    """Ruling T836 S4 (R49): (period ms or None, R squared or None) of a period square's torque
    reads, `points` = [(t ms, reading minus rest)]. For each candidate period P from FIT_RANGE_MS[0]
    to FIT_RANGE_MS[1] by FIT_STEP_MS, the ordinary least squares of the values on cos(2 pi t / P),
    sin(2 pi t / P) and a constant, and its R squared, 1 - SSE / SST; a candidate whose equations
    cannot be solved (the cosine and sine columns, less their means, dependent) is skipped. The best
    candidate has the largest R squared, the smallest P on a tie. (None, None) under FIT_MIN_READS
    points, with every value equal, or with no candidate solved; (None, R squared) when the best is
    under FIT_MIN_R2 (compared before rounding) or is the grid's first or last candidate (no peak
    inside the range); else (P to 0.1, R squared to 0.001). A fit, not the flip count: the base's
    own centering, rebounding after each flip, crosses the flip counter's dead band inside a half
    period (Dec 14, 7:13 PM, x at 140 ms: flips 96.9 ms, the fit 136.5). Pure: no clock, no file."""
    from itertools import repeat
    from operator import mul
    n = len(points)
    if n < FIT_MIN_READS:
        return None, None
    ts = [float(t) for t, _ in points]
    ys = [float(v) for _, v in points]
    if max(ys) == min(ys):
        return None, None
    mean = sum(ys) / n
    yc = [v - mean for v in ys]
    sst = sum(map(mul, yc, yc))
    if sst <= 0:
        return None, None
    last = int(round((FIT_RANGE_MS[1] - FIT_RANGE_MS[0]) / FIT_STEP_MS))
    best = None                                     # (R squared, P, the candidate's index)
    for i in range(last + 1):
        p = FIT_RANGE_MS[0] + i * FIT_STEP_MS
        a = list(map(mul, repeat(2 * math.pi / p, n), ts))
        c, s = list(map(math.cos, a)), list(map(math.sin, a))
        sc, ss = sum(c), sum(s)
        # the centered sums: the constant's column is solved out, leaving two equations in a, b
        cc = sum(map(mul, c, c)) - sc * sc / n
        s2 = sum(map(mul, s, s)) - ss * ss / n
        cs = sum(map(mul, c, s)) - sc * ss / n
        cy, sy = sum(map(mul, c, yc)), sum(map(mul, s, yc))
        det = cc * s2 - cs * cs
        if cc <= 0 or s2 <= 0 or det <= 1e-12 * cc * s2:
            continue                                # cannot be solved: skipped
        r2 = (cy * (cy * s2 - sy * cs) + sy * (sy * cc - cy * cs)) / det / sst
        if best is None or r2 > best[0]:
            best = (r2, p, i)
    if best is None:
        return None, None
    r2, p, i = best
    if r2 < FIT_MIN_R2 or i in (0, last):
        return None, round(r2, 3)
    return round(p, 1), round(r2, 3)


def _period_checks(out):
    """Plan 4.9 AB (R49): `out["period_ms"]` per axis (the first square's period, or "not
    measured"), and the first failing rule's words over the axes in SCALE_AXES order and each
    axis's plays in order, or None: no period, a period outside a tenth of what was asked, the
    stick's mean beyond SCALE_MEAN. A play that is missing counts as one with no period. The
    period is `_fit_period`'s since ruling T836 S4; the words for none name the play's `fit_r2`."""
    out["period_ms"], why = {}, None
    for axis in SCALE_AXES:
        plays = {p.get("asked_ms"): p for p in ((out.get("period") or {}).get(axis) or {})
                 .get("plays", [])}
        first = plays.get(PERIOD_ASKED_MS[0]) or {}
        out["period_ms"][axis] = "not measured" if first.get("period_ms") is None \
            else first["period_ms"]
        for asked in PERIOD_ASKED_MS:
            p = plays.get(asked) or {}
            period = p.get("period_ms")
            if period is None:
                why = why or "period: none measured on %s, %d asked (fit %s)" % (
                    axis, asked, "none" if p.get("fit_r2") is None else p["fit_r2"])
            elif not asked * (1 - PERIOD_TOL) <= period <= asked * (1 + PERIOD_TOL):
                why = why or "period: %s ms on %s, %d asked" % (period, axis, asked)
            elif abs(p.get("mean") or 0) > SCALE_MEAN:
                why = why or "mean: the period square leaned on %s" % axis
    return why


def _equivalent_push(curve, disp_pct):
    """The baseline push that moves the stick as far as `disp_pct`, by a straight line between the
    baselines [(push, displacement %)] with 0 at 0; None when the baselines do not rise or the
    largest moved less than 0.5 % of travel ("not measurable", the breakout force); the line from
    its foot is `_spring_curve`'s (plan 13.18.5)."""
    if len(curve) < 2 or curve[-1][1] < _pct(MOVED) or \
            any(b[1] <= a[1] for a, b in zip(curve, curve[1:])):
        return None
    for (p0, d0), (p1, d1) in zip(curve, curve[1:]):
        if disp_pct <= d1:
            return round(p0 + (p1 - p0) * (disp_pct - d0) / (d1 - d0), 3)
    (p0, d0), (p1, d1) = curve[-2], curve[-1]
    return round(p0 + (p1 - p0) * (disp_pct - d0) / (d1 - d0), 3)


def _spring_curve(base_d):
    """Plan 13.18.5: the line of baselines [(push, d)], pushes rising, from its foot. When the
    lowest push moved the stick at least SPRING_NEAR the line starts at (0, 0); otherwise at the
    last baseline that moved it less than SPRING_NEAR, as it read, and the ones before it are left
    out (K3b: a 3.4 % push that left the stick at 0.0 had cost every row its T, J10)."""
    pts = sorted((float(q), float(d)) for q, d in base_d.items())
    if not pts:
        return []
    if pts[0][1] >= SPRING_NEAR:
        return [(0.0, 0.0)] + pts
    foot = max(i for i, (_, d) in enumerate(pts) if d < SPRING_NEAR)
    return pts[foot:]


def spring_read(rows):
    """Plan 13.7 steps 3 and 4 as amended by 13.18.5 (R82), from the rows alone (`axis`, `run`,
    `push`, `saturation`, `raw`, `d`): the live step and `bench --judge` both call it. On each axis
    with baselines, every spring row gets `T` (`d` at least SPRING_NEAR) or `T_at_least` (nearer),
    T = P - P0(max(d, SPRING_NEAR)) on `_spring_curve`'s line, three decimals, both None when no
    line can be made. Under the larger push each row gets `clip` = T_top - T (three decimals; None
    when either is unknown, and on the highest saturation's own row, the reference), T_top being
    that row's T, or its T_at_least when it has no T. A lower saturation has a level when its two
    pushes' T are known, within SPRING_LEVEL of each other, sum above 0, and its clip under the
    larger push is at least SPRING_CLIP; the highest never has one. Returns {"levels", "found",
    "why", "slopes", "base_slope", "foot"}: `found` by `_spring_found`; `why` "" when `found` is a
    band, else the first of "baselines" (an axis with no line, so no T), "no clip" (no lower
    saturation clipped on either axis), "one level", "disagree"; `slopes` per axis the median of
    T / d over the larger push's rows with a T, `base_slope` the baselines' top segment
    (P_last - P_before) / (d_last - d_before), each two decimals or None; `foot` the line's first
    point per axis, or None. The rows are changed in place; nothing else is read or written."""
    axes = []
    for r in rows:
        if r.get("axis") not in axes:
            axes.append(r.get("axis"))
    levels = []
    slopes, base_slope, foot = ({"y": None, "x": None} for _ in range(3))
    no_line = clipped = False
    for axis in axes:
        mine = [r for r in rows if r.get("axis") == axis]
        base_d = {r["push"]: r["d"] for r in mine if r.get("run") == "baseline"
                  and r.get("d") is not None}
        springs = [r for r in mine if r.get("run") == "spring" and r.get("d") is not None]
        curve = _spring_curve(base_d)
        line = _equivalent_push(curve, 0.0) is not None
        foot[axis] = list(curve[0]) if line else None
        pts = sorted(base_d.items())
        if len(pts) >= 2 and pts[-1][1] != pts[-2][1]:
            base_slope[axis] = round((pts[-1][0] - pts[-2][0]) / (pts[-1][1] - pts[-2][1]), 2)
        for r in springs:
            r["T"] = r["T_at_least"] = None
            eq = _equivalent_push(curve, max(r["d"], SPRING_NEAR))
            if eq is not None:
                r["T" if r["d"] >= SPRING_NEAR else "T_at_least"] = round(r["push"] - eq, 3)
        if springs and not line:
            no_line = True
        pushes = sorted({r["push"] for r in springs})
        if not pushes:
            continue
        larger = pushes[-1]
        by_s = {}
        for r in springs:
            by_s.setdefault(r["saturation"], {})[r["push"]] = r
        top = max(by_s)
        top_row = by_s[top].get(larger)
        t_top = None if top_row is None else \
            top_row["T"] if top_row["T"] is not None else top_row["T_at_least"]
        for s, at_s in sorted(by_s.items()):
            row = at_s.get(larger)
            if row is not None:
                row["clip"] = None if s == top or t_top is None or row["T"] is None else \
                    round(t_top - row["T"], 3)
            if s == top or row is None or row["clip"] is None or \
                    row["clip"] < SPRING_CLIP - 1e-9:
                continue
            clipped = True
            ts = [at_s[q]["T"] if q in at_s else None for q in pushes]
            if len(ts) < 2 or None in ts or max(ts) - min(ts) > SPRING_LEVEL + 1e-9 or sum(ts) <= 0:
                continue
            level = sum(ts) / float(len(ts))
            levels.append({"axis": axis, "saturation": s, "raw": row["raw"],
                           "level": round(level, 3), "unit": round(row["raw"] * 100.0 / level)})
        ratios = [r["T"] / r["d"] for r in springs if r["push"] == larger and r["T"] is not None
                  and r["d"] > 0]
        slopes[axis] = None if not ratios else round(statistics.median(ratios), 2)
    found = _spring_found(levels)
    if found != "not known":
        why = ""
    elif no_line:
        why = "baselines"
    elif not clipped:
        why = "no clip"
    elif len(levels) == 1:
        why = "one level"
    else:
        why = "disagree"
    return {"levels": levels, "found": found, "why": why, "slopes": slopes,
            "base_slope": base_slope, "foot": foot}


def raw_spring_share(raw_saturation):
    """A raw spring's count in the bench's per-axis sum (ruling T831, BL3): its raw saturation's
    share of full torque at the measured unit, raw x 100 / moza.FULL_SCALE["saturation"] read at
    use (raw 2,500 counts 7.63, raw 8,192 counts 25.0008 at 32767). A BenchStop when that unit is
    not a positive number (None, a bool, 0 or less, not finite): a raw spring that cannot be counted
    is not sent. `Bench.spring_raw` sends by it and `grip_refusal` judges by it, so the two count
    alike (task T845)."""
    from .moza import FULL_SCALE
    unit = FULL_SCALE.get("saturation")
    if isinstance(unit, bool) or not isinstance(unit, (int, float)) or \
            not math.isfinite(unit) or unit <= 0:
        raise BenchStop("the saturation's unit is not set: a raw spring cannot be counted")
    return raw_saturation * 100.0 / unit


def offset_sat_up():
    """`offset`'s raised saturations: OFFSET_SAT_UP_RAW's levels at or under
    moza.BENCH_SATURATION_CEILING (read at use). All twelve at 8,192; at the 6,553 of a 20 % hard
    ceiling without raw 7,209, which would have the whole step refused before it sent anything (task
    T1046). At the measured unit 32767 the raise stops at 3,277 (10 %) anyway (OFFSET_PRED_MAX)."""
    from .moza import BENCH_SATURATION_CEILING
    return tuple(raw for raw in OFFSET_SAT_UP_RAW if raw <= BENCH_SATURATION_CEILING)


def grip_largest_raw():
    """The largest raw saturation `grip` may send: phase A's GRIP_A_SAT_RAW, phase B's
    GRIP_SAT_LOW_RAW, and phase C's GRIP_SAT_UP_RAW up to its first level above
    moza.BENCH_SATURATION_CEILING (read at use), where `grip_rule` ends phase C "ceiling" (BL2) and
    nothing after it is asked for. 8,192 at the ceiling of 8,192 (6,144 at 6,553, the 20 % of T1046)."""
    from .moza import BENCH_SATURATION_CEILING
    up = []
    for raw in GRIP_SAT_UP_RAW:
        if raw > BENCH_SATURATION_CEILING:
            break
        up.append(raw)
    return max((GRIP_A_SAT_RAW,) + tuple(GRIP_SAT_LOW_RAW) + tuple(up))


def grip_refusal():
    """None, or why `grip` may not start (ruling T831, BL4, as the lead ruled on review T838's F-a,
    task T845): the share of the largest raw it may send (`grip_largest_raw`), counted as the
    per-axis sum counts it (`raw_spring_share`), is over limits.HARD_CAP_PCT by the sum's own test
    (more than the ceiling + 1e-9), or cannot be counted. `grip` sends only its one spring slot on
    the held axis, so that share is the most the sum ever holds there. Everything is read at the
    call. At a ceiling over 25.0008 %, what 8,192 counts, it never fires (so not as shipped, 30 % since
    Dec 19), nor under 25 %, where the bench's ceiling goes down with it; at a ceiling of exactly 25.0
    it does, where comparing GRIP_CAP_PCT (25.0) let `grip` start and stop in the middle of a hold
    (T838 F-a). Under such a ceiling `grip` would otherwise learn it there, from the per-axis sum."""
    raw = grip_largest_raw()
    try:
        share = raw_spring_share(raw)
    except BenchStop as e:
        return "grip's springs cannot be counted: %s" % e
    if share > limits.HARD_CAP_PCT + 1e-9:
        return ("grip's largest spring, raw %d, counts %s %% of torque, over the ceiling of %s %%"
                % (raw, round(share, 4), limits.HARD_CAP_PCT))
    return None


def grip_rule(phase, value, before, noise_pct, base_pct):
    """Plan 13.22.5, steps 4 and 5, and 13.22.15: THE one rule for every raised level of `grip`, and
    every end word of phases A and C. `phase` "A" (value a coefficient in percent, at raw saturation
    2,500) or "C" (value a raw saturation, at the top coefficient), None when the phase's list has
    run out; `before` the level just read ({"c", "raw_s", "T", "resolved"}, and in phase C "grew"),
    None only for phase A's first; `noise_pct` the off's noise; `base_pct` the size of B0 in percent
    of torque. Returns (the prediction in percent of torque, or None; None when the level is sent,
    else the phase's end word), the first that applies:
    - "full" (HR1): the level just read had B0 + T at or over GRIP_HEADROOM_PCT. A reading taken with
      the motor near full says how much room it had left, not what the spring asked for, so nothing
      larger is sent in that direction (the level itself was sent and stays in the record).
    - "slope" (phase C): the level just read did not grow (`grew` False).
    - "top": the list ran out (`value` None).
    - Phase A: the first level only at GRIP_COEFS[0]; after it, sent only when the level before is
      resolved or this coefficient is at most GRIP_BLIND_COEF ("no signal" otherwise), and its
      prediction max(T before, 0.3, 3 x noise) x c / c before is at most GRIP_PRED_MAX ("cap").
      Phase C: only after a resolved level, its prediction T before x raw / raw before at most
      GRIP_PRED_MAX ("cap" otherwise).
    - "ceiling" (phase C, ruling T831 BL2; the last check, after all the above): the level's raw
      saturation is above moza.BENCH_SATURATION_CEILING (read at use), which BenchBase.spring_raw
      would refuse in the middle of the hold. Nothing above the bench's ceiling is asked for: at the
      measured unit 32767 the ceiling (8,192) is GRIP_CAP_PCT's raw, so GRIP_SAT_UP_RAW's two upper
      levels are there only for a ceiling raised on an Architect's word."""
    if before is not None and base_pct + before["T"] >= GRIP_HEADROOM_PCT:
        return None, "full"
    if phase == "C" and before is not None and before.get("grew") is False:
        return None, "slope"
    if value is None:
        return None, "top"
    if before is None:
        return None, (None if phase == "A" and value == GRIP_COEFS[0] else "cap")
    if phase == "A":
        if not before["resolved"] and value > GRIP_BLIND_COEF:
            return None, "no signal"
        pred = max(before["T"], GRIP_RESOLVE_PCT, GRIP_NOISE_TIMES * noise_pct) * value / before["c"]
        return pred, ("cap" if pred > GRIP_PRED_MAX else None)
    if not before["resolved"]:
        return None, "cap"
    pred = before["T"] * value / before["raw_s"]
    if pred > GRIP_PRED_MAX:
        return pred, "cap"
    from .moza import BENCH_SATURATION_CEILING         # read at use (a test's patch reaches it)
    if value > BENCH_SATURATION_CEILING:
        return pred, "ceiling"
    return pred, None


def _grip_bins(reads):
    """A sweep (plan 13.22.5): the reads thinned into bins of GRIP_BIN % of travel by the distance
    from the center, [middle, median reading, count] for each bin with GRIP_BIN_MIN reads or more."""
    bins = {}
    for _, r, d in reads:
        if d is not None:
            bins.setdefault(int(round(abs(d) * 100.0 / GRIP_BIN)), []).append(r)
    return [[_r(k * GRIP_BIN, 1), _r(_median(v), 6), len(v)] for k, v in sorted(bins.items())
            if len(v) >= GRIP_BIN_MIN]


def _grip_band(unit):
    return next((name for name, low, high in UNIT_BANDS if low <= unit <= high), None)


def _grip_read_axis(a, scale):
    """Plan 13.22.7, one direction of a stored `grip` record; `scale` is 100 / FULL_TORQUE."""
    offs = a.get("off") or []
    bs = [o["B"] for o in offs]
    b_pct = [abs(b) * scale for b in bs]
    noise = max([o["noise"] * scale for o in offs] or [0.0])
    drift = b_pct[1] - b_pct[0] if len(b_pct) > 1 else None
    toward = 1.0 if bs and bs[0] >= 0 else -1.0

    def off_line(t):
        if len(offs) > 1 and offs[1]["t"] != offs[0]["t"]:
            return bs[0] + (bs[1] - bs[0]) * (t - offs[0]["t"]) / (offs[1]["t"] - offs[0]["t"])
        return bs[0]
    floor = max(GRIP_RESOLVE_PCT, GRIP_NOISE_TIMES * noise)
    levels = []
    for lv in a.get("levels") or []:
        t_pct = toward * (lv["med"] - off_line(lv["t"])) * scale
        levels.append(dict(lv, T=t_pct, resolved=t_pct >= floor,
                           near_full=b_pct[0] + t_pct > GRIP_HEADROOM_PCT))
    fall = max(GRIP_SHAPE_PCT, GRIP_NOISE_TIMES * noise)
    a_lv = [lv for lv in levels if lv["phase"] == "A"]
    at_top = sorted(a_lv[-1:] + [lv for lv in levels if lv["phase"] in ("B", "C")],
                    key=lambda lv: lv["raw_s"])
    shape = all(q["T"] >= p["T"] - fall for seq in (a_lv, at_top) for p, q in zip(seq, seq[1:]))
    t_top = max([lv["T"] for lv in at_top] or [None], key=lambda v: -1e9 if v is None else v)
    on = []
    for i, lv in enumerate(at_top):
        below = at_top[i - 1] if i and on and on[-1] is at_top[i - 1] else None
        on_line = lv["resolved"] and not lv["near_full"] and (
            t_top - lv["T"] >= max(GRIP_ON_LINE_PCT, GRIP_NOISE_TIMES * noise) or
            (below is not None and lv["T"] >= GRIP_ON_LINE_GROW * below["T"] * lv["raw_s"] /
             below["raw_s"]))
        if on_line:
            on.append(lv)
    units = [lv["raw_s"] * 100.0 / lv["T"] for lv in on]
    bands = {_grip_band(u) for u in units}
    if a.get("stopped"):
        why = a["stopped"]
    elif a.get("a_end") == "no signal":
        why = "no signal"
    elif drift is not None and abs(drift) > GRIP_DRIFT_PCT:
        why = "drift"
    elif not shape:
        why = "shape"
    elif len(on) < GRIP_ON_LINE_MIN and "full" in (a.get("a_end"), a.get("c_end")):
        why = "headroom"            # plan 13.22.15: the base's own pull left the ladder too little
    elif len(on) < GRIP_ON_LINE_MIN:
        why = "no clip"
    elif len(bands) > 1 or max(units) > GRIP_UNITS_SPREAD * min(units):
        why = "disagree"
    elif bands == {None}:
        why = "outside"
    else:
        why = ""
    slopes, before, first = [], None, False
    for lv in a_lv:
        if lv["resolved"] and not lv["near_full"] and (not first or (
                before is not None and before["T"] > 0 and
                lv["T"] >= GRIP_ON_LINE_GROW * before["T"] * lv["c"] / before["c"])):
            slopes.append(lv["T"] * 100.0 / (lv["c"] * abs(a["d_hold"])))
            first = True
        before = lv
    top = max(at_top, key=lambda lv: lv["T"]) if at_top else None
    lapse, life = a.get("lapse"), None
    if lapse is not None:
        t_life = levels[lapse["level"]]["T"]
        life = ("late" if lapse["life_ms"] > GRIP_LIFE_LATE_MS else "ok") \
            if t_life >= max(GRIP_LIFE_FLOOR_PCT, GRIP_LIFE_NOISE * noise) else "not resolvable"
    sweep = a.get("sweep") or {}
    out_b, in_b = ({b[0]: b[1] for b in sweep.get(k) or []} for k in ("out", "in"))
    base_rows = [[k, _r(abs((out_b[k] + in_b[k]) / 2.0) * scale, 3), "both"] if k in out_b and
                 k in in_b else [k, _r(abs(out_b.get(k, in_b.get(k))) * scale, 3),
                                 "out" if k in out_b else "in"] for k in sorted(set(out_b) | set(in_b))]
    return {"B_pct": [_r(v, 4) for v in b_pct], "noise_pct": _r(noise, 4), "drift": _r(drift, 4),
            "T": [_r(lv["T"], 4) for lv in levels], "near_full": [lv["near_full"] for lv in levels],
            "on_line": len(on), "units": [_r(u, 1) for u in units],
            "found": _grip_band(units[0]) if why == "" else None, "why": why, "shape": shape,
            "slope_at_100": _r(_median(slopes), 4) if len(slopes) >= 2 else None,
            "full_pull": None if top is None else {
                "T": _r(top["T"], 4), "raw_s": top["raw_s"],
                "by": "slope" if not a.get("plateau") or a.get("c_end") == "slope" else "saturation"},
            "life": life, "life_ms": None if lapse is None else lapse["life_ms"], "base": base_rows,
            "sat_raw_max": max([lv["raw_s"] for lv in levels] or [None],
                               key=lambda v: -1 if v is None else v)}


def grip_read(step):
    """Plan 13.22.7 (R118): a stored `grip` step read from its record alone; the live step calls it
    at its end and `bench --judge` on a file. Per direction (`_grip_read_axis`): the base and its
    drift, each level's T against the off line, `resolved`, `near_full`, the shape, the levels on
    the line and their units, `found` and `why`, `slope_at_100`, `full_pull`, `life`, `base`. For
    the step: `found` the band both directions found (else "not known" with `why` the first
    direction's word, or "axes disagree"), `unit`, `sat_raw_max`, `passed`, `failed`, `void`."""
    from .moza import FULL_TORQUE
    axes = step.get("axes") or []
    read = {a["axis"]: _grip_read_axis(a, 100.0 / FULL_TORQUE) for a in axes}
    finds = [read[a["axis"]]["found"] for a in axes]
    whys = [read[a["axis"]]["why"] for a in axes]
    stopped = step.get("stopped")
    if len(axes) == len(GRIP_MOVES) and finds[0] is not None and len(set(finds)) == 1:
        found, why = finds[0], ""
    else:
        found = "not known"
        why = "axes disagree" if len(axes) == len(GRIP_MOVES) and None not in finds else \
            next((w for w in whys if w), stopped or "")
    lives = [read[a["axis"]]["life"] for a in axes]
    sats = [read[a["axis"]]["sat_raw_max"] for a in axes]
    failed = [] if found != "not known" else ["not found: %s" % why]
    if "late" in lives:
        failed.append("life: late")
    elif "ok" not in lives:
        failed.append("life: not resolvable")
    if step.get("info_same") is not True:
        failed.append("info() is not the gate's")
    passed = found != "not known" and not stopped and "ok" in lives and "late" not in lives and \
        step.get("info_same") is True
    return {"read": read, "found": found, "why": why, "passed": passed,
            "unit": None if found == "not known" else int(found),
            "sat_raw_max": min(sats) if len(sats) == len(GRIP_MOVES) and None not in sats else None,
            "failed": [] if passed else failed,
            "void": stopped in GRIP_VOID and all(w in GRIP_VOID or w == "" for w in whys)}


def offset_bound(raw_c, raw_s):
    """LG1 (plan 13.23.14): the most a spring of raw coefficient `raw_c` and raw saturation `raw_s`
    can pull, in percent of torque, with the center at raw 32,767, on any base inside the envelope
    (OFFSET_ENV_ASK_PER_RAW, OFFSET_ENV_UNIT_MIN), whenever its force arrives."""
    return min(raw_c * OFFSET_ENV_ASK_PER_RAW, raw_s * 100.0 / OFFSET_ENV_UNIT_MIN)


def _offset_onset(values):
    """LG10 (plan 13.23.17, R160), the one reader of every play's onset window: `values`, the
    window's reads in order, each less the play's foot (reading units) -> (on, on_against). When
    the largest size is under the resolution (OFFSET_RESOLVED_PCT of FULL_TORQUE), `on` is that
    read, signed, as built, and `on_against` 0.0. Else `on` is the read of the largest size on the
    side of the window's FIRST read at or over the resolution, and `on_against` the read of the
    largest size on the other side (0.0 with none): a stick that broke free throws the reading to
    the other side inside the window, and that rebound is the base's, not our force (K7a #2).
    (None, None) with no read."""
    from .moza import FULL_TORQUE
    if not values:
        return None, None
    resolution = OFFSET_RESOLVED_PCT / 100.0 * FULL_TORQUE
    first = next((v for v in values if abs(v) >= resolution), None)
    if first is None:
        return max(values, key=abs), 0.0
    other = [v for v in values if v * first < 0]
    return max((v for v in values if v * first > 0), key=abs), \
        max(other, key=abs) if other else 0.0


def _offset_trace(reads, samples, t0, axis, pre, center):
    """LG13 a (plan 13.23.17, R163): a play's trace, one entry a torque read of its window: [ms
    from the send, the reading less `pre` in percent of full torque (3 decimals), the stick's place
    on `axis` in percent of travel (2 decimals, the sample nearest the read; None with none)]."""
    from bisect import bisect_left
    from .moza import FULL_TORQUE
    k, i, c = (1, 1, center[0]) if axis == "x" else (2, 2, center[1])
    times = [s[0] for s in samples]
    out = []
    for r in reads:
        j = bisect_left(times, r[0])
        near = min((n for n in (j - 1, j) if 0 <= n < len(samples)),
                   key=lambda n: abs(times[n] - r[0]), default=None)
        out.append([round((r[0] - t0) * 1000), round((r[k] - pre) / FULL_TORQUE * 100.0, 3),
                    None if near is None else round((samples[near][i] - c) * 100.0, 2)])
    return out


def _offset_step_ms(trace, on):
    """LG13 c (plan 13.23.17, R165): from a life play's `trace` and its `on` (reading units), the
    time from the send to the later read of the two back-to-back reads after the onset window
    between which the reading moved furthest against `on`, when that move is OFFSET_STEP_SHARE of
    `on`'s size or more; else None (also with no `on`). A pure function: a record, no rule."""
    from .moza import FULL_TORQUE
    if not on or not trace:
        return None
    on_pct = on / FULL_TORQUE * 100.0
    sign = 1.0 if on_pct > 0 else -1.0
    late = [e for e in trace if e[0] > OFFSET_ONSET_S * 1000.0]
    best = None
    for a, b in zip(late, late[1:]):
        move = -(b[1] - a[1]) * sign
        if best is None or move > best[0]:
            best = (move, b[0])
    if best is None or best[0] < OFFSET_STEP_SHARE * abs(on_pct):
        return None
    return best[1]


def _offset_by_reading(life):
    """LG13 c (R165): the life pair read on the reading, from its two plays' traces alone:
    {spring_step_ms, push_step_ms, step_delta, by_reading} ("ok": both seen and the spring's at
    most OFFSET_LIFE_MS after the push's; "late": the push's seen, the spring's not or later by
    more; "not resolvable": the push's not seen). {} when the record has no traces (from before)."""
    spring, push = life.get("spring"), life.get("push_rec")
    if not spring or not push or "trace" not in spring or "trace" not in push:
        return {}
    s_ms = _offset_step_ms(spring["trace"], spring.get("on"))
    p_ms = _offset_step_ms(push["trace"], push.get("on"))
    delta = None if None in (s_ms, p_ms) else s_ms - p_ms
    word = "not resolvable" if p_ms is None else \
        "late" if delta is None or delta > OFFSET_LIFE_MS else "ok"
    return {"spring_step_ms": s_ms, "push_step_ms": p_ms, "step_delta": delta, "by_reading": word}


def _offset_clean(play):
    """LG3: a play is a clean sighting when its T_on is resolved (its onset shows in
    OFFSET_ONSET_S) and nothing larger comes later in its window: T_late at most T_on + max(0.2,
    0.25 x T_on). (Its foot before the send, LG3 a, is the quiet check's: a play that failed it
    was never sent.)"""
    t_on, t_late = play.get("T_on"), play.get("T_late")
    if t_on is None or t_on < OFFSET_RESOLVED_PCT:
        return False
    return t_late is None or \
        t_late <= t_on + max(OFFSET_LATE_GROW[0], OFFSET_LATE_GROW[1] * t_on)


def _offset_forced(play):
    """LG3: a play that is not clean and yet shows force: a resolved T_late that its onset does
    not explain (over T_on + max(0.2, 0.25 x T_on), T_on taken as 0 when None), or a stick that
    moved SPRING_NEAR while T_on is not resolved; the step ends "late" (`where` "window"). (The
    plan's words are "a resolved T_late"; read literally, a level at the reading's resolution,
    T_on 0.19 and T_late 0.21, ends the step: phase B's raw 140 at unit 65535, every run. T779.)"""
    if _offset_clean(play):
        return False
    t_on, t_late = play.get("T_on") or 0.0, play.get("T_late") or 0.0
    return (t_late >= OFFSET_RESOLVED_PCT and
            t_late > t_on + max(OFFSET_LATE_GROW[0], OFFSET_LATE_GROW[1] * t_on)) or (
        t_on < OFFSET_RESOLVED_PCT and abs(play.get("peak_pct") or 0.0) >= SPRING_NEAR)


def _offset_sighted(lv):
    """A level cleanly sighted: it has plays and every one is clean (LG2, LG3)."""
    plays = lv.get("plays") or []
    return bool(plays) and all(_offset_clean(q) for q in plays)


def _offset_sighted_levels(s):
    """The side's cleanly sighted spring levels so far."""
    return [lv for lv in s.get("levels") or [] if _offset_sighted(lv)]


def _offset_measured(before, raw, key):
    """LG11 (plan 13.23.17, R161): True when the next level of phase A (`key` "raw_c") or C
    ("raw_s") must not be played: `before`, the level before it, was cleanly sighted and its live
    pull times the raw ratio (`raw` over `before`'s) is over OFFSET_MEASURE_PCT. The step measures
    under the breakout; `offset_kind` is not changed by it (this only refuses)."""
    return before is not None and _offset_sighted(before) and \
        (before.get("live") or 0.0) * raw / float(before[key]) > OFFSET_MEASURE_PCT


def offset_kind(raw_c, raw_s, before, sighted):
    """Plan 13.23.14, LG2 (R140): THE one function that says whether a spring level (`raw_c`,
    `raw_s`) may be played and as which kind; it runs before every spring send of `offset`.
    `before`, the level before it in its phase ({"raw_c", "raw_s", "live", "plays"}) or None;
    `sighted`, the side's cleanly sighted levels. Returns (kind, the prediction): kind 1 when
    `offset_bound` is at most OFFSET_PRED_MAX (safe before the send); 2 when `before` was cleanly
    sighted in every play and its live T times the larger of the two raw ratios is at most
    OFFSET_PRED_MAX (raised on a sighting); 3 when both raw values are at or under those of a
    cleanly sighted level (under a sighting); None: not played. The prediction (None unless `before`
    was cleanly sighted) is also each phase's "cap" (A and C). LG7 (plan 13.23.15, R148): for a
    saturation raise (the same raw coefficient as `before`, a larger raw saturation) the prediction
    is the larger of the ratio's and the saturation's line: through `before` and `under`, the
    cleanly sighted level of `sighted` at that coefficient with the largest raw saturation below
    `before`'s, `before`'s live + max(its T - under's T, 0) x (raw_s - its raw_s) / (its raw_s -
    under's raw_s); with no `under`, `before`'s live + (raw_s - its raw_s) x 100 /
    OFFSET_ENV_UNIT_MIN, the most a line inside the envelope can add. A coefficient raise keeps the
    ratio alone."""
    pred = None
    if before is not None and _offset_sighted(before):
        live = before.get("live") or 0.0
        pred = live * max(raw_c / float(before["raw_c"]), raw_s / float(before["raw_s"]))
        if raw_c == before["raw_c"] and raw_s > before["raw_s"]:
            under = [lv for lv in sighted
                     if lv["raw_c"] == raw_c and lv["raw_s"] < before["raw_s"]]
            if under:
                u = max(under, key=lambda lv: lv["raw_s"])
                line = live + max((before.get("T") or 0.0) - (u.get("T") or 0.0), 0.0) * \
                    (raw_s - before["raw_s"]) / float(before["raw_s"] - u["raw_s"])
            else:
                line = live + (raw_s - before["raw_s"]) * 100.0 / OFFSET_ENV_UNIT_MIN
            pred = max(pred, line)
    if offset_bound(raw_c, raw_s) <= OFFSET_PRED_MAX:
        return 1, pred
    if pred is not None and pred <= OFFSET_PRED_MAX:
        return 2, pred
    if any(raw_c <= lv["raw_c"] and raw_s <= lv["raw_s"] for lv in sighted):
        return 3, pred
    return None, pred


def _offset_b_pred(s, a_last, raw_s):
    """R147 (plan 13.23.15): phase B's prediction for raw saturation `raw_s` at phase A's last
    coefficient: the smaller of `a_last`'s T x raw_s / OFFSET_A_SAT_RAW and, when the side's phase
    C cleanly sighted raw 300 at that coefficient, the line through `a_last` and it carried down."""
    t = a_last.get("T") or 0.0
    pred = t * raw_s / float(OFFSET_A_SAT_RAW)
    c300 = [lv for lv in s.get("levels") or [] if lv["phase"] == "C" and
            lv["raw_c"] == a_last["raw_c"] and lv["raw_s"] == OFFSET_SAT_UP_RAW[0] and _offset_sighted(lv)]
    if c300:
        pred = min(pred, t - ((c300[0].get("T") or 0.0) - t) * (OFFSET_A_SAT_RAW - raw_s) /
                   float(OFFSET_SAT_UP_RAW[0] - OFFSET_A_SAT_RAW))
    return pred


def _offset_line(baselines, axis, dirn, key, foot=0.0):
    """One axis's and direction's baselines as [(push, size)] from (0, `foot`), pushes rising: `key`
    "on" (the reading's size) or "end_pct" (the place's); None when the sizes do not rise. `foot`
    is what a push of 0 reads: the null plays' `on` (`_offset_foot`) for a spring play, 0 for the
    null plays' own check (plan 13.23.5 step 2)."""
    pts = sorted((float(b["push"]), abs(float(b[key]))) for b in baselines
                 if b.get("axis") == axis and b.get("dir") == dirn and b.get(key) is not None)
    line = [(0.0, foot)] + pts
    if len(line) < 2 or any(q[1] <= p[1] for p, q in zip(line, line[1:])):
        return None
    return line


def _offset_through(line, value):
    """The push whose size reads `value` on `line` (straight lines from (0, 0), carried along the
    last segment past it: a value past the largest baseline reads past it, which the trip reads)."""
    if value <= line[0][1]:
        return 0.0                      # at or under what a push of 0 reads
    for (p0, d0), (p1, d1) in zip(line, line[1:]):
        if value <= d1:
            break
    return p0 + (p1 - p0) * (value - d0) / (d1 - d0)


def _offset_dir(baselines, axis, play):
    """The direction a play acted in (plan 13.23.5): of its place when it moved at least
    SPRING_NEAR, else of its `on` read; as the baselines' direction whose largest push moved the
    place (read) the same way (no sign is assumed). None when neither shows."""
    end, on = play.get("end_pct"), play.get("on")
    key, v = ("end_pct", end) if end is not None and abs(end) >= SPRING_NEAR else ("on", on)
    if not v:
        return None
    mine = [b for b in baselines if b.get("axis") == axis and b.get(key)]
    for dirn in (1, -1):
        rows = [b for b in mine if b["dir"] == dirn]
        if rows and (max(rows, key=lambda b: b["push"])[key] > 0) == (v > 0):
            return dirn
    return None


def _offset_foot(nulls, axis):
    """What a push of 0 reads on `axis`: the median size of its null plays' `on` (0.0 with none).
    The line from (0, 0) the plan names would read the reading's own noise as pull: on the fake's
    noise (0.06 % of torque) it read raw 125 at unit 65535 a quarter high (T776)."""
    ons = [abs(q["on"]) for n in nulls if n.get("axis") == axis for q in n.get("plays") or []
           if q.get("on") is not None]
    return _median(ons) if ons else 0.0


def _offset_pull(baselines, axis, play, foot=0.0):
    """(dir, T_on, T_d, T_late) of a play (plan 13.23.5, OF5; 13.23.14 LG3), like with like: T_on
    is the constant push of its direction whose `on` reads the same, T_late the one whose `on`
    reads as its `on_late` (the largest reading after the onset window, through the same line), T_d
    the one whose place (a SPRING_NEAR or more out) is the same (`_spring_curve`,
    `_equivalent_push`), all through that axis's and direction's baselines, played in the same run.
    A play with no direction reads T_on 0.0 and T_late through the direction its `on_late` acted
    in; T_on None when the baselines' reading does not rise. LG9 (plan 13.23.16, R156): a play with
    a direction, a T_on resolved (OFFSET_RESOLVED_PCT or more) and an `on_with` reads its T_late
    from `on_with` (the later reading on its onset's side) through the same line; a record without
    `on_with` reads as before."""
    dirn = _offset_dir(baselines, axis, play)
    late = play.get("on_late")
    line = None if dirn is None else _offset_line(baselines, axis, dirn, "on", foot)
    t_on = None if line is None else round(_offset_through(line, abs(play.get("on") or 0.0)), 3)
    t_late = None
    if dirn is not None and t_on is not None and t_on >= OFFSET_RESOLVED_PCT and \
            play.get("on_with") is not None:
        t_late = round(_offset_through(line, abs(play["on_with"])), 3)
    elif late is not None:
        d = dirn if dirn is not None else _offset_dir(baselines, axis, {"on": late})
        ln = None if d is None else _offset_line(baselines, axis, d, "on", foot)
        t_late = 0.0 if d is None else None if ln is None else round(_offset_through(ln, abs(late)), 3)
    if dirn is None:
        return None, 0.0, None, t_late
    t_d, end = None, play.get("end_pct")
    if end is not None and abs(end) >= SPRING_NEAR:
        curve = _spring_curve({b["push"]: abs(b["end_pct"]) for b in baselines
                               if b.get("axis") == axis and b.get("dir") == dirn
                               and b.get("end_pct") is not None})
        t_d = _equivalent_push(curve, abs(end))
    return dirn, t_on, t_d, t_late


def _offset_live(play):
    """A play's live pull: the largest of its T_on, T_d and T_against (plan 13.23.5; LG10 of plan
    13.23.17: the reading on the onset's other side counts toward the cap, the trip and the
    prediction of the next raise, never toward a level's T or "over")."""
    return max(play.get("T_on") or 0.0, play.get("T_d") or 0.0, play.get("T_against") or 0.0)


def _offset_read_play(baselines, axis, play, foot=0.0):
    """Every play's figures from its own reads, one path (`_offset_pull`'s): `dir`, `T_on`, `T_d`,
    `T_late` set on `play`, and LG10's `T_against` (plan 13.23.17, R160): its `on_against` read
    through the same line as its `T_on` (None when it is 0.0 or missing, or the play has no
    direction). Returns `play`."""
    play["dir"], play["T_on"], play["T_d"], play["T_late"] = \
        _offset_pull(baselines, axis, play, foot)
    against = play.get("on_against")
    line = None if play["dir"] is None or not against else \
        _offset_line(baselines, axis, play["dir"], "on", foot)
    play["T_against"] = None if line is None else round(_offset_through(line, abs(against)), 3)
    return play


def _offset_level_read(baselines, axis, plays, foot=0.0):
    """A level's figures from its plays, the live step's and `offset_read`'s alike: each play's
    dir, T_on, T_d, T_late and `clean` again; `T` the median T_on, `T_d` the median of the T_d there
    are (None with none), `live` the largest live pull, `resolved` (T at least
    OFFSET_RESOLVED_PCT), `sighted` (every play clean, LG3), the median `on` and `end_pct`."""
    for q in plays:
        _offset_read_play(baselines, axis, q, foot)
        q["clean"] = _offset_clean(q)
    t_on = [q["T_on"] for q in plays if q["T_on"] is not None]
    t_d = [q["T_d"] for q in plays if q["T_d"] is not None]
    t = _r(_median(t_on), 3) if t_on else None
    return {"T": t, "T_d": _r(_median(t_d), 3) if t_d else None,
            "live": _r(max([_offset_live(q) for q in plays] or [0.0]), 3),
            "resolved": t is not None and t >= OFFSET_RESOLVED_PCT,
            "sighted": bool(plays) and all(q["clean"] for q in plays),
            "on": _r(_median([q["on"] for q in plays if q.get("on") is not None]), 6),
            "end_pct": _r(_median([q["end_pct"] for q in plays if q.get("end_pct") is not None]), 3)}


def _offset_gone_ms(samples, t0, axis, center):
    """The life pair's gone_ms: from the send at `t0` to the last sample at least half the settled
    place out (the median place from OFFSET_LIFE_SETTLED_S[0] to [1]); None with no settled place."""
    i, c = (1, center[0]) if axis == "x" else (2, center[1])
    d = [(s[0] - t0, abs(s[i] - c)) for s in samples]
    mid = [x for t, x in d if OFFSET_LIFE_SETTLED_S[0] <= t <= OFFSET_LIFE_SETTLED_S[1]]
    settled = _median(mid)
    if not settled or settled < MOVED:
        return None
    out = [t for t, x in d if x >= settled / 2.0]
    return round(max(out) * 1000) if out else None


def _offset_read_side(s, baselines, foot):
    """Plan 13.23.6, one side of a stored `offset` record (`foot`, its axis's `_offset_foot`)."""
    levels = []
    for lv in s.get("levels") or []:
        r = _offset_level_read(baselines, s["axis"], [dict(q) for q in lv.get("plays") or []], foot)
        t = r["T"]
        split = t is not None and r["T_d"] is not None and \
            abs(r["T_d"] - t) > max(OFFSET_SPLIT[0], OFFSET_SPLIT[1] * t)
        levels.append(dict(lv, plays=None, split=split, **{k: r[k] for k in ("T", "T_d", "resolved")}))
    plays = [q for lv in s.get("levels") or [] for q in lv.get("plays") or []]
    dirs = []
    for q in plays:                     # the side's direction: its first resolved play's
        d, t_on, t_d, _ = _offset_pull(baselines, s["axis"], q, foot)
        if d is not None and max(t_on or 0.0, t_d or 0.0) >= OFFSET_RESOLVED_PCT:
            dirs.append(d)
    a_lv = [lv for lv in levels if lv["phase"] == "A"]
    at_top = sorted(([a_lv[-1]] if a_lv else []) + [lv for lv in levels if lv["phase"] in ("B", "C")],
                    key=lambda lv: lv["raw_s"])
    t_top = max([lv["T"] for lv in at_top if lv["T"] is not None] or [0.0])
    on = []
    for i, lv in enumerate(at_top):
        below = at_top[i - 1] if i and on and on[-1] is at_top[i - 1] else None
        if lv["resolved"] and not lv["split"] and not lv.get("over_by") and (   # LG12
                t_top - lv["T"] >= GRIP_ON_LINE_PCT or
                (below is not None and lv["T"] >= GRIP_ON_LINE_GROW * below["T"] * lv["raw_s"] /
                 below["raw_s"])):
            on.append(lv)
    units = [lv["raw_s"] * 100.0 / lv["T"] for lv in on]
    bands = {_grip_band(u) for u in units}
    if s.get("stopped"):
        why = s["stopped"]
    elif s.get("a_end") == "no signal":
        why = "no signal"
    elif len(on) < GRIP_ON_LINE_MIN:
        why = "no clip"
    elif len(bands) > 1 or max(units) > GRIP_UNITS_SPREAD * min(units):
        why = "disagree"
    elif bands == {None}:
        why = "outside"
    else:
        why = ""
    asks = []                           # phase K (plan 13.23.14): its resolved levels under the clip
    for lv in [lv for lv in levels if lv["phase"] == "K"]:
        top = [t["T"] for t in at_top if t["raw_s"] == lv["raw_s"] and t["T"] is not None]
        if lv["resolved"] and top and lv["T"] < OFFSET_K_NEAR * max(top):
            asks.append(lv["T"] * 10000.0 / lv["raw_c"])
    life = s.get("life") or {}
    delta = life.get("delta")
    word = None if not life else ("late" if delta > OFFSET_LIFE_MS else "ok") \
        if delta is not None else "not resolvable"
    by = _offset_by_reading(life) if life else {}     # LG13 c, from the traces (none before fix 5)
    return {"dir": dirs[0] if dirs else None, "T": [lv["T"] for lv in levels],
            "split": [lv["raw_s"] for lv in levels if lv["split"]], "on_line": len(on),
            "units": [_r(u, 1) for u in units],
            "found": _grip_band(units[0]) if why == "" else None, "why": why,
            "ask_per_c": _r(_median(asks), 3) if asks else None, "life": word, "life_delta": delta,
            "by_reading": by.get("by_reading"), "step_delta": by.get("step_delta"),
            "sat_raw_max": max([lv["raw_s"] for lv in on] or [None],
                               key=lambda v: -1 if v is None else v)}


def offset_read(step):
    """Plan 13.23.6 (R136): a stored `offset` step read from its record alone (its baselines and
    each side's levels and plays); the live step calls it at its end and `bench --judge` on a file.
    Per side (`_offset_read_side`, keyed "y+1", "y-1", "x+1", "x-1"): `dir` (of its first resolved
    play), each level's T again, `split`, the levels on the line and their units, `found`, `why`,
    `ask_per_c`, `life`. "one way" when both sides of an axis acted the same way. For the step:
    `found` the band all four sides found, else "not known" with the first side's `why`, or "sides
    disagree"; `unit`, `sat_raw_max` (the smallest over the sides of the largest raw saturation on
    the line), `passed`, `failed`, `void` ("no signal" on every side; a side `skipped` by LG6, plan
    13.23.15, reads "no signal"; a stop "over" fails as "tripped" does). A record the live step never
    writes says so in `why` (review T777, F5): a side twice ("doubled side y+1"), and, with no stop
    to explain it, no side ("no sides") or a side missing ("missing side x-1")."""
    baselines = step.get("baselines") or []
    sides = step.get("sides") or []
    nulls = step.get("nulls") or []
    keys = ["%s%+d" % (s["axis"], s["side"]) for s in sides]
    read = {"%s%+d" % (s["axis"], s["side"]): _offset_read_side(
        s, baselines, _offset_foot(nulls, s["axis"])) for s in sides}
    for axis in ("y", "x"):
        pair = [read.get("%s%+d" % (axis, side)) for side in (1, -1)]
        if None not in pair and pair[0]["dir"] is not None and pair[0]["dir"] == pair[1]["dir"]:
            for r in pair:
                if r["why"] not in OFFSET_STOPS:
                    r["why"], r["found"] = "one way", None
    order = [read["%s%+d" % (a, d)] for a, d in OFFSET_SIDES if "%s%+d" % (a, d) in read]
    finds = [r["found"] for r in order]
    stopped = step.get("stopped")
    named = ["%s%+d" % sd for sd in OFFSET_SIDES]
    cause = ["doubled side %s" % k for k in named if keys.count(k) > 1]
    if not stopped:
        missing = [k for k in named if k not in keys]
        cause += ["no sides"] if not keys else \
            ["missing side%s %s" % ("s" if len(missing) > 1 else "", " ".join(missing))] \
            if missing else []
    if cause:                           # a record the live step never writes (F5)
        found, why = "not known", ", ".join(cause)
    elif len(order) == len(OFFSET_SIDES) and finds[0] is not None and len(set(finds)) == 1:
        found, why = finds[0], ""
    else:
        found = "not known"
        why = "sides disagree" if len(order) == len(OFFSET_SIDES) and None not in finds else \
            next((r["why"] for r in order if r["why"]), stopped or "")
    lives = [r["life"] for r in order]
    readings = [r["by_reading"] for r in order]
    # LG13 d (plan 13.23.17): a record with traces (fix 5 on) passes with no "late" in either life
    # word; a record from before is read as it was (a life "ok" needed)
    traced = any("trace" in q for b in baselines for q in b.get("plays") or [])
    failed = [] if found != "not known" else ["not found: %s" % why]
    if stopped:
        failed.append("stopped: %s" % stopped)
    if "late" in lives:
        failed.append("life: late")
    elif "ok" not in lives and not traced:
        failed.append("life: not resolvable")
    if "late" in readings:
        failed.append("life by the reading: late")
    if step.get("info_same") is not True:
        failed.append("info() is not the gate's")
    passed = found != "not known" and not stopped and "late" not in lives and \
        "late" not in readings and (traced or "ok" in lives) and step.get("info_same") is True
    sats = [r["sat_raw_max"] for r in order]
    return {"read": read, "found": found, "why": why, "passed": passed,
            "unit": None if found == "not known" else int(found),
            "sat_raw_max": min(sats) if len(sats) == len(OFFSET_SIDES) and None not in sats else None,
            "failed": [] if passed else failed,
            "void": not stopped and len(order) == len(OFFSET_SIDES) and
            all(r["why"] == "no signal" for r in order)}


def period_error_ms(gap_ms, flips):
    """The most a period read from `flips` sign flips can be off with a read every `gap_ms` (the
    lead's ruling on plan 13.17.4 V5, Dec 13, T746): each flip is timed at the middle of the two
    reads around it, so up to half a gap off, and the period is twice the span over the flips less
    one: 2 g / (n - 1). Fewer than 2 flips read no period: infinite."""
    return 2.0 * gap_ms / (flips - 1) if flips >= 2 else float("inf")


def _own_flips(period, length):
    """Plan 13.21 BR4 (R101): the sign flips a play of `length` ms with `period` makes by itself,
    the half-period boundaries strictly inside it: ceil(2 L / p) - 1, at least 0 (a 50 ms play of
    70 ms makes 2, at 25 and 50 ms)."""
    return max(0, int(math.ceil(2.0 * length / period - 1e-9)) - 1)


def _still(stick):
    """Plan 13.21 BR4 3d (R102): the row's `stick` list ([t ms, % of travel], V3) is a non-empty
    list none of whose places is more than STILL_PCT from its first. False with no list."""
    return isinstance(stick, list) and len(stick) > 0 and \
        max(abs(s[1] - stick[0][1]) for s in stick) <= STILL_PCT + 1e-9


def _stick_after(stick, t_ms):
    """Plan 13.20 BR2 (R98): rule 3's tail, "; the stick up to P % of travel out after it", P the
    largest distance from the `stick` list's first entry ([t ms, % of travel], V3) among its entries
    later than `t_ms` (0.0 when none is later); "" with no `stick`."""
    if not stick:
        return ""
    p = max((abs(s[1] - stick[0][1]) for s in stick if s[0] > t_ms), default=0.0)
    return "; the stick up to %.1f %% of travel out after it" % p


def _tries_words(failed, tries):
    """Plan 13.20 BR3 (R99): the words of a burst played `tries` times. Over 1, "does not show in
    the torque reading" gains " (n plays)"; the live step (`_effect_plays`) and `judge` (from a
    stored row's `tries`) both say it here."""
    if not isinstance(tries, int) or tries <= 1:
        return list(failed)
    tail = " does not show in the torque reading"
    return [w + " (%d plays)" % tries if w.endswith(tail) else w for w in failed]


def _play_proof(trace, rest, axis, m, period, length, min_flips, name="", noun="play",
                mean_pct=None, first_ms=FIRST_TORQUE_S * 1000.0, stick=None):
    """Plan 13.7 (R62) and 13.17.4 V3 to V5 (R75): what the torque reading shows of one play of `m` %
    for `length` ms with `period`, from the row alone: `trace` ([t ms from the send, x, y], as read)
    and `rest` ({"x", "y"}, the play's own, read just before it); `stick`, the row's own V3 list
    ([t ms, % of travel]), optional, for rule 3's words and its part 3d. The one judge of a play:
    the live step and `bench --judge` both call it, and nothing else decides a verdict.

    The play's clock (plan 13.20 BR1, R97): every time rule and every window below counts from the
    play's onset `t_on` (`onset_ms`, at most ONSET_MAX_MS; 0 when the play does not show), not from
    the send, because a play starts 12 to 52 ms after its send (13.20 Y4). Every time recorded (`onset_ms`, `end_ms`,
    `quiet_ms`, `last_flip_ms`, `late_flips`, the words' times) stays a time from the send.

    Figures: the median size of (reading - rest) on the commanded and the other axis from
    max(`first_ms`, t_on) to t_on + length (`torque`, `torque_other`), `max_dev`, `reads`; with the
    floor a third of the command's own reading, `onset_ms` and `end_ms` (the first and last read over
    it off `rest`), `rest_after` (the median of the last REST_AFTER_MS), `rest_shift` (own axis,
    after less before), `quiet_ms` (the last read over the floor off `rest_after`); `last_flip_ms`
    (the last of R49's flips, dead band PERIOD_DEAD of a command, at or before t_on + length +
    LENGTH_LATE_MS) and `late_flips` (the flips with a dead band of LATE_DEAD later than that); the
    period by R49's flips over the same window: `period_check` "ok", "off" (outside PERIOD_TOL),
    "not read" (fewer flips than `min_flips`), or "not resolvable: ..." when the play holds fewer
    than `min_flips` flips, the reads' median gap g is over a READS_PER_PERIOD-th of the period, or
    the error the gap allows in a period read from the play's n flips, 2 g / (n - 1), is over
    PERIOD_TOL of it (V5 as the lead ruled on Dec 13: recorded, never failed).
    `failed`: the period's words, then the first of V4's rules that fails (it shows; not short:
    end_ms - t_on and last_flip_ms - t_on; not long, its words with the onset and, given `stick`,
    how far out the stick went after t_on + length (BR2, R98); quiet at last: quiet_ms - t_on),
    else the axis rule; then R4's mean (`mean_pct`, the stick's, when given). "Not long" (V4 3)
    has three parts, the first that fails giving the words (plan 13.21 BR4, R101, R102): 3b, a
    LATE_DEAD flip later than t_on + length + LENGTH_LATE_MS (`late_flips`); 3a, the count, more
    LATE_DEAD flips in the whole capture than the play's own (`_own_flips`) and HOLD_FLIPS for the
    spring's hold; 3d, the end, only with a `stick` list none of whose places is more than STILL_PCT
    from its first and where the window's median gap is None or over period / READS_PER_PERIOD:
    end_ms - t_on later than length + LENGTH_LATE_MS."""
    from .moza import FULL_TORQUE
    k, ko = (1, 2) if axis == "x" else (2, 1)
    other = "y" if axis == "x" else "x"
    own = m / 100.0 * FULL_TORQUE
    floor = own / 3.0
    pts = [r for r in trace if r[0] >= 0]
    dev = [(r[0], r[k] - rest[axis]) for r in pts]
    over = [t for t, v in dev if abs(v) > floor]
    # 13.20 BR1: the play's clock starts at its onset, at most ONSET_MAX_MS from the send (T757):
    # reads that alias a period near its zero crossings find the onset late (177 ms for a 35 ms
    # sine read every 17.7 ms), which would hide an over-play and fail a whole play as short.
    t_on = min(over[0], ONSET_MAX_MS) if over else 0.0
    win = [r for r in pts if max(first_ms, t_on) <= r[0] <= t_on + length]
    tail = [r for r in trace if r[0] >= trace[-1][0] - REST_AFTER_MS] if trace else []
    after = {"x": _r(_median([r[1] for r in tail])), "y": _r(_median([r[2] for r in tail]))} \
        if tail else None
    quiet = [r[0] for r in pts if abs(r[k] - after[axis]) > floor] if after else []
    in_time = [f for f in _torque_flips(dev, PERIOD_DEAD * own)
               if f <= t_on + length + LENGTH_LATE_MS]
    every = _torque_flips(dev, LATE_DEAD * own)    # 13.21 BR4: 3a counts these, 3b cuts `late`
    late = [round(f, 1) for f in every if f > t_on + length + LENGTH_LATE_MS]
    out = {"torque": _r(_median([abs(r[k] - rest[axis]) for r in win])),
           "torque_other": _r(_median([abs(r[ko] - rest[other]) for r in win])),
           "max_dev": _r(max((abs(r[k] - rest[axis]) for r in win), default=None)),
           "reads": len(win), "onset_ms": over[0] if over else None,
           "end_ms": over[-1] if over else None, "quiet_ms": quiet[-1] if quiet else None,
           "last_flip_ms": round(in_time[-1], 1) if in_time else None, "late_flips": late,
           "rest_after": after,
           "rest_shift": _r(after[axis] - rest[axis]) if after else None,
           "period_read_ms": None, "flips": None}
    interval = _median([b[0] - a[0] for a, b in zip(win, win[1:])])
    expected = int(2 * length / period) - 1
    resolvable = False
    if expected < min_flips:
        out["period_check"] = "not resolvable: %d flips in its length, %d needed" % (
            max(expected, 0), min_flips)
    elif interval is None or interval > period / float(READS_PER_PERIOD):
        out["period_check"] = "not resolvable: a read every %s ms" % (
            None if interval is None else round(interval, 1))
    elif period_error_ms(interval, expected) > PERIOD_TOL * period:
        out["period_check"] = "not resolvable: a read every %s ms, %d flips read the period to " \
            "%s ms, %s allowed" % (round(interval, 1), expected,
                                   round(period_error_ms(interval, expected), 1),
                                   round(PERIOD_TOL * period, 1))
    else:
        resolvable = True
        per, flips = _torque_period([(r[0] / 1000.0, r[k] - rest[axis]) for r in win],
                                    PERIOD_DEAD * own, min_flips)
        out["period_read_ms"], out["flips"] = per, flips
        out["period_check"] = "not read" if per is None else \
            ("ok" if period * (1 - PERIOD_TOL) <= per <= period * (1 + PERIOD_TOL) else "off")
    why, what = [], "the %s %s" % (name, noun)
    if out["period_check"] == "not read":
        why.append("%s's period was not read (%d flips)" % (what, out["flips"]))
    elif out["period_check"] == "off":
        why.append("%s's period is %s ms, %d asked" % (what, out["period_read_ms"], period))
    end, last = out["end_ms"], out["last_flip_ms"]
    flip_short = resolvable and expected >= 2 and \
        (last is None or last - t_on < length - period / 2.0 - LENGTH_EARLY_MS)
    shift = out["rest_shift"]
    mine = _own_flips(period, length)                                             # 13.21 BR4 3a
    unresolved = interval is None or interval > period / float(READS_PER_PERIOD)  # 13.21 BR4 3d
    if out["onset_ms"] is None:                                                   # V4 1
        why.append("%s does not show in the torque reading" % what)
    elif end - t_on < length - LENGTH_EARLY_MS or flip_short:                     # V4 2
        why.append("%s ended early (%s ms, %d expected)" % (
            what, end if end - t_on < length - LENGTH_EARLY_MS else
            ("no flip" if last is None else last), length))
    elif late:                                                                    # V4 3b
        why.append("%s went on past its length (a flip at %s ms, onset %s ms, %d expected%s)" % (
            what, late[0], out["onset_ms"], length, _stick_after(stick, t_on + length)))
    elif len(every) > mine + HOLD_FLIPS:                                          # V4 3a
        why.append("%s went on past its length (%d flips, %d its own and one for the spring; "
                   "flip %d at %s ms, onset %s ms, %d expected%s)" % (
                       what, len(every), mine, mine + HOLD_FLIPS + 1,
                       round(every[mine + HOLD_FLIPS], 1), out["onset_ms"], length,
                       _stick_after(stick, t_on + length)))
    elif unresolved and end - t_on > length + LENGTH_LATE_MS and _still(stick):  # V4 3d
        why.append("%s went on past its length (over the floor to %s ms, onset %s ms, %d expected; "
                   "the stick still)" % (what, end, out["onset_ms"], length))
    elif out["quiet_ms"] is not None and out["quiet_ms"] - t_on > length + QUIET_MS:  # V4 4
        why.append("the motor was not quiet after %s (%s ms)" % (what, out["quiet_ms"]))
    elif shift is not None and abs(shift) > REST_SHIFT * own:
        why.append("the motor was not quiet after %s (resting %.2f commands off)" % (
            what, shift / own))
    elif out["torque"] is None or out["torque"] < AXIS_RATIO * (out["torque_other"] or 0):
        why.append("%s shows on the other axis" % what)
    if mean_pct is not None and abs(mean_pct) > MEAN_LIMIT_PCT:
        why.append("%s left the stick leaning" % what)
    out["failed"] = why
    return out


def _stick_list(samples, t0, d):
    """Plan 13.17.4 V3: the commanded axis's place ([t ms from the send, % of travel to 0.1]) at the
    first sample, at each that differs from the one before, and at the last."""
    out = []
    for s, v in zip(samples, d):
        p = [round((s[0] - t0) * 1000.0, 1), round(100.0 * v, 1) + 0.0]
        if not out or p[1] != out[-1][1]:
            out.append(p)
        elif s is samples[-1]:
            out.append(p)
    return out


def _spring_found(levels):
    """Plan 13.7 step 4 (R61): the band of UNIT_BANDS ("10000", "32767", "65535") that the units of
    at least two saturations with a level (either axis) all fall in; "not known" with fewer than
    two, or when two disagree (other bands, or none). Each level gets its `band`."""
    for lv in levels:
        lv["band"] = next((w for w, lo, hi in UNIT_BANDS if lo <= lv["unit"] <= hi), None)
    words = {lv["band"] for lv in levels}
    if len({lv["saturation"] for lv in levels}) >= 2 and len(words) == 1 and None not in words:
        return words.pop()
    return "not known"


def _scale_e(rows, noise, key="square"):
    """(E, None) for one axis's values, or (None, why not). E is the raw value whose torque reading
    would be FULL_TORQUE, a line through zero; the values must rise, the top E_TOP of them (two low
    ones swapped places in the real runs, plan 4.7 O). `key` names the square read: "square", the
    40 Hz square, only on the rows that played one (`E`, plan 4.11 C2); "fast", the fast square,
    which every row has (`E_fast`, the one R44 judges since ruling T836 S1)."""
    from .moza import FULL_TORQUE
    q = [r for r in rows if r.get(key) is not None and r[key]["torque"] is not None
         and r[key]["torque"] >= E_NOISE_TIMES * noise]
    if len(q) < E_MIN_VALUES:
        return None, "fewer than %d values at 5 x the torque's rest noise" % E_MIN_VALUES
    if any(r[key]["reads"] < E_MIN_READS for r in q):
        return None, "a value had fewer than %d torque reads in its window" % E_MIN_READS
    ts = [r[key]["torque"] for r in q][-E_TOP:]
    if any(b <= a for a, b in zip(ts, ts[1:])):
        return None, "the square torques do not rise with the value"
    sxy = sum(r["raw"] * r[key]["torque"] / FULL_TORQUE for r in q)
    sxx = sum(r["raw"] ** 2 for r in q)
    if sxy <= 0:
        return None, "no torque"
    return round(sxx / sxy), None


def _top_check(rows, noise, axis):
    """Plan 4.11 C2 (R72): (record, the failing words or None) for one axis's ladder rows. The
    fast square's line through zero (reading per raw unit) is fitted over the rows where both
    squares read (each at E_NOISE_TIMES the rest noise, with E_MIN_READS reads); `g`, its ratio to
    the 40 Hz square's line, must be within FAST_GAIN; each row above SLOW_SQUARE_PCT (no 40 Hz
    square) must read by its fast square at most TOP_OVER times that line. `weaker`: a row under
    TOP_UNDER times the line, recorded and never failed. No row above: nothing to check."""
    def reads_well(s):
        return (s is not None and s.get("torque") is not None
                and s["torque"] >= E_NOISE_TIMES * noise and (s.get("reads") or 0) >= E_MIN_READS)
    both = [r for r in rows if reads_well(r.get("square")) and reads_well(r.get("fast"))]
    above = [r for r in rows if r.get("square") is None]
    rec = {"g": None, "on": len(both), "rows": [], "weaker": None}
    if not above:                                   # the 40 Hz square reached the cap
        return rec, None
    if len(both) < E_MIN_VALUES:
        return rec, "top: fewer than %d values where both squares read on %s" % (E_MIN_VALUES, axis)
    sxx = sum(r["raw"] ** 2 for r in both)
    fast_slope = sum(r["raw"] * r["fast"]["torque"] for r in both) / sxx
    slow_slope = sum(r["raw"] * r["square"]["torque"] for r in both) / sxx
    g = fast_slope / slow_slope if slow_slope > 0 else math.inf
    rec["g"] = round(g, 3) if math.isfinite(g) else None
    if not FAST_GAIN[0] <= g <= FAST_GAIN[1]:
        return rec, ("top: the fast square reads %s times the 40 Hz square on %s: it cannot carry "
                     "the line" % (round(g, 3), axis))
    for r in above:
        f = r.get("fast") or {}
        if f.get("torque") is None or (f.get("reads") or 0) < E_MIN_READS:
            return rec, "top: fewer than %d torque reads at %s %% on %s" % (E_MIN_READS,
                                                                         _r(r["pct"], 4), axis)
        ratio = f["torque"] / (fast_slope * r["raw"])
        rec["rows"].append({"share": r["share"], "pct": r["pct"], "raw": r["raw"],
                            "ratio": round(ratio, 3)})
        if ratio > TOP_OVER:
            return rec, ("top: at %s %% on %s the fast square reads %s times the line, over %s: "
                         "more torque per raw unit than the scale says"
                         % (_r(r["pct"], 4), axis, round(ratio, 3), TOP_OVER))
    rec["weaker"] = any(x["ratio"] < TOP_UNDER for x in rec["rows"])
    return rec, None


def _fast_reads_well(s, noise):
    """Ruling T846 2.1: a fast square reads well when its torque is a number above zero and at
    least E_NOISE_TIMES the rest noise, with at least E_MIN_READS reads. `_top_check`'s own test,
    with "above zero" added (a torque of 0 at a noise of 0 is no reading, and the ratio divides by
    it); `_top_check` keeps its own so that its behavior does not change."""
    t = s.get("torque") if isinstance(s, dict) else None
    return (isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0
            and t >= E_NOISE_TIMES * noise and (s.get("reads") or 0) >= E_MIN_READS)


def _scale_unit(rows, noise):
    """Ruling T846 D1 (R44-U): (E_unit, None) for one axis's ladder rows in ladder order, or (None,
    why not). E_unit is the median of the raw value whose fast square would read FULL_TORQUE,
    raw x FULL_TORQUE / torque, over the first UNIT_ROWS rows, the unit values (1.6, 2.4 and 3.6 %
    of torque at the cap of 40): the readings the base's own centering has not reached at any
    setting. Each must read well (`_fast_reads_well`); no other row stands in for one."""
    from .moza import FULL_TORQUE
    if len(rows) < UNIT_ROWS:
        return None, "fewer than %d values on the ladder" % UNIT_ROWS
    es = []
    for r in rows[:UNIT_ROWS]:
        s = r.get("fast")
        where = "the value at %s %%" % _r(r["pct"], 4)
        if not isinstance(s, dict):
            return None, "%s had no fast square" % where
        t = s.get("torque")
        if not isinstance(t, (int, float)) or isinstance(t, bool) or t <= 0:
            return None, "%s had no torque" % where
        if t < E_NOISE_TIMES * noise:
            return None, "%s read under %d x the torque's rest noise" % (where, E_NOISE_TIMES)
        if (s.get("reads") or 0) < E_MIN_READS:
            return None, "%s had fewer than %d torque reads in its window" % (where, E_MIN_READS)
        es.append(r["raw"] * FULL_TORQUE / t)
    return round(statistics.median(es)), None


def _row_ratios(rows, noise):
    """Ruling T846 D3 (R44-V): [(row, reading ratio)] in ladder order over the rows whose fast
    square reads well; the ratio is (torque / FULL_TORQUE) / (raw / the full scale), 1.0 as the
    scale says, unrounded."""
    from .moza import FULL_SCALE, FULL_TORQUE
    return [(r, (r["fast"]["torque"] / FULL_TORQUE) / (r["raw"] / FULL_SCALE["magnitude"]))
            for r in rows if _fast_reads_well(r.get("fast"), noise) and r.get("raw")]


def _scale_checks(out, noise):
    """The end checks of the scale step's ladder, and E, E_fast, E_unit, `row_max`, `found`,
    `share_at_cap`, `top` and `strength_scales_sdk` written into `out`. The first failing check's
    words, or None, in this order (ruling T846 D9): the cap reached, axis, sign, the 40 Hz squares'
    means; then R44 in four parts (ruling T846): the unit values, y then x (B when `E_unit` cannot
    be read, U when it is under E_BAND[0]); the fast squares' line, y then x (B when `E_fast`
    cannot be read, T when it is under E_BAND[0], with the unit values' E in its words); the top of
    the ladder (`_top_check`, R72); then V, y then x, lowest value first: a fast square reading over
    ROW_OVER times its value. `found` is "not known" when any R44 part raised its words on any axis
    (first or not), else read from `E_fast` ("32767" in the band on both axes, "weaker" above it):
    a passed step has "32767" or "weaker". No part falls back to the 40 Hz line. The period is
    `_period_checks`' (plan 4.9 AB). A row above SLOW_SQUARE_PCT has no 40 Hz square (`square`
    None): the cap's row is read by its fast square (plan 4.11 C1, C6). Ruling T836 (S1, S2): the
    axes' note and `strength_scales_sdk` read `E_fast`; `E`, the 40 Hz squares' line, is recorded
    and only noted in `E_note` when it is under the band (`_e_noted` gives the step's line for it).
    The base's own centering answers a free stick inside the torque reading, least at 100 Hz, and
    has not reached the three lowest values at any setting (ruling T846 1.2), which is why U reads
    them alone."""
    from .moza import FULL_SCALE, FULL_TORQUE
    vals = out["values"]
    by = {a: [v for v in vals if v["axis"] == a] for a in SCALE_AXES}
    out["push_positive_moves"], out["first_moving_pct"] = {}, {}
    out["E"], out["E_note"], out["share_at_cap"], out["top"] = {}, {}, {}, {}
    out["E_fast"], out["E_fast_note"] = {}, {}
    out["E_unit"], out["E_unit_note"], out["row_max"] = {}, {}, {}      # ruling T846
    ratios = {}
    why, top_why = None, None
    for axis in SCALE_AXES:
        rows = by[axis]
        if not rows or rows[-1]["share"] != SCALE_SHARES[-1]:
            return "the cap was not reached on %s" % axis
        top = rows[-1]
        at_cap = top.get("square") or top["fast"]
        out["share_at_cap"][axis] = _r((at_cap["torque"] or 0) / FULL_TORQUE, 4)
        pushed = [r for r in rows if r["push"] is not None]       # plan 4.8 X6
        hp = pushed[-1]["push"] if pushed else None
        cmd, oth = (abs(hp["end"] or 0), abs(hp["other"] or 0)) if hp else (0, 0)
        if max(cmd, oth) >= MOVED:
            if cmd < AXIS_RATIO * oth:
                why = why or "axis: at %s of the cap the push on %s moved the other axis %s, " \
                    "itself %s" % (pushed[-1]["share"], axis, oth, cmd)
        else:
            tq, to = at_cap["torque"] or 0, at_cap["torque_other"] or 0
            if tq < E_NOISE_TIMES * noise or tq == 0:
                why = why or "axis: no response on %s" % axis
            elif tq < AXIS_RATIO * to:
                why = why or "axis: at the cap the square torque on %s is %s, the other's %s" \
                    % (axis, tq, to)
        moving = [r for r in pushed if abs(r["push"]["end"] or 0) > MOVED]
        signs = {r["push"]["end"] > 0 for r in moving}
        if len(signs) > 1:
            why = why or "sign: a positive push moved %s both ways" % axis
        out["push_positive_moves"][axis] = None if not signs else ("+" if signs.pop() else "-")
        out["first_moving_pct"][axis] = next((r["pct"] for r in pushed
                                              if abs(r["push"]["end"] or 0) >= MOVED), None)
        bad = [r["pct"] for r in rows if r.get("square") is not None       # plan 4.11 C6
               and abs(r["square"]["mean"] or 0) > SCALE_MEAN]
        if bad:
            why = why or "mean: the square leaned on %s at %s %%" % (axis, bad[0])
        out["E"][axis], out["E_note"][axis] = _scale_e(rows, noise)
        out["E_fast"][axis], out["E_fast_note"][axis] = _scale_e(rows, noise, key="fast")
        out["E_unit"][axis], out["E_unit_note"][axis] = _scale_unit(rows, noise)   # ruling T846
        ratios[axis] = _row_ratios(rows, noise)
        if ratios[axis]:
            r_max, q_max = max(ratios[axis], key=lambda rq: rq[1])
            out["row_max"][axis] = {"pct": _r(r_max["pct"], 4), "ratio": round(q_max, 3)}
        else:
            out["row_max"][axis] = None
        if out["E"][axis] is not None and out["E"][axis] < E_BAND[0]:          # ruling T836 S2
            out["E_note"][axis] = "the 40 Hz line is under %d; the fast squares' line is the " \
                "judged one" % E_BAND[0]
        out["top"][axis], axis_why = _top_check(rows, noise, axis)
        top_why = top_why or axis_why
    r44 = []            # every R44 part's words, on any axis, first or not (ruling T846 D5)
    for axis in SCALE_AXES:                         # R44-B and R44-U: the unit values (T846 D1)
        e_unit = out["E_unit"][axis]
        if e_unit is None:
            r44.append("scale: not read on %s: the unit values (%s)" % (axis,
                                                                        out["E_unit_note"][axis]))
        elif e_unit < E_BAND[0]:
            r44.append("scale: unit: E %d on %s over the three lowest values, under %d: more "
                       "torque per raw unit than the scale says" % (e_unit, axis, E_BAND[0]))
    for axis in SCALE_AXES:                         # R44-B and R44-T: the line (T836 S1, T846 D2)
        e_fast, e_unit = out["E_fast"][axis], out["E_unit"][axis]
        if e_fast is None:
            r44.append("scale: not read on %s: the fast squares' line (%s)"
                       % (axis, out["E_fast_note"][axis]))
        elif e_fast < E_BAND[0]:
            r44.append("scale: the fast squares' E %d on %s, under %d, with the unit values at E "
                       "%s: more torque up the ladder than its values say"
                       % (e_fast, axis, E_BAND[0], "not read" if e_unit is None else e_unit))
    why = why or (r44[0] if r44 else None)
    why = why or top_why                                               # after E (plan 4.11 C2)
    for axis in SCALE_AXES:                         # R44-V: no single value (T846 D3), after `top`
        over = next(((r, q) for r, q in ratios[axis] if q > ROW_OVER), None)
        if over is not None:
            words = "scale: at %s %% on %s the fast square reads %s times its value, over %s" % (
                _r(over[0]["pct"], 4), axis, round(over[1], 3), ROW_OVER)
            r44.append(words)
            why = why or words
    ey, ex = out["E_fast"]["y"], out["E_fast"]["x"]
    if ey is None or ex is None:
        out["found"] = "not known"
    elif r44:                                       # a part of R44 failed (ruling T846 D5)
        out["found"] = "not known"
    elif all(E_BAND[0] <= v <= E_BAND[1] for v in (ey, ex)):
        out["found"] = "32767"
    elif all(v >= E_BAND[0] for v in (ey, ex)):
        out["found"] = "weaker"
    else:
        out["found"] = "not known"                        # under the band: the step has failed
    if ey is not None and ex is not None and abs(ey - ex) > E_AXES_APART * min(ey, ex):
        out["E_note"]["both"] = "the fast squares' E on the two axes differs by more than 25 % of " \
            "the smaller"
    strength = out["info"].get("strength") if isinstance(out.get("info"), dict) else None
    out["strength_scales_sdk"] = None
    if out["found"] != "not known" and isinstance(strength, (int, float)) and \
            not isinstance(strength, bool) and 0 < strength / 100.0 < STRENGTH_UNDER:
        scale, s = FULL_SCALE["magnitude"], strength / 100.0
        if all(abs(v - scale / s) <= STRENGTH_TOL * scale / s for v in (ey, ex)):
            out["strength_scales_sdk"] = True
        elif all(abs(v - scale) <= STRENGTH_TOL * scale for v in (ey, ex)):
            out["strength_scales_sdk"] = False
    return why


def _e_noted(out):
    """Ruling T836 S2: the step's lines for each axis whose 40 Hz line (`E`) is under the band after
    `_scale_checks`, in SCALE_AXES order: said, never failed (the fast squares' line judges)."""
    lines = []
    for axis in SCALE_AXES:
        e = (out.get("E") or {}).get(axis)
        if e is not None and e < E_BAND[0]:
            fast = (out.get("E_fast") or {}).get(axis)
            lines.append("scale: %s 40 Hz line E %d is under %d: noted, not judged (the fast "
                         "squares' line is %s)" % (axis, e, E_BAND[0],
                                                    "not known" if fast is None else fast))
    return lines


def _vibration_end(samples, center, t0, floor=0.002):
    """Ms from t0 to the last sample more than `floor` (0.2 % of travel, twice the HID reading's
    0.1 % step) from the center on y, or None when none was."""
    end = None
    for s in samples:
        if abs(s[2] - center) > floor:
            end = s[0]
    return None if end is None else round((end - t0) * 1000)


def _curve_at(samples, center, t0, times_ms):
    """[[ms, displacement on y in percent of travel]] at each of `times_ms` after `t0`: the last
    sample at or before it (plan 4.10 AM); a time after the last sample is left out."""
    out, j = [], -1
    for ms in times_ms:
        t = t0 + ms / 1000.0
        while j + 1 < len(samples) and samples[j + 1][0] <= t:
            j += 1
        if j >= 0 and (j + 1 < len(samples) or t <= samples[-1][0] + 0.05):
            out.append([ms, _pct(samples[j][2] - center)])
    return out


def _end(p):
    if p.poll() is None:
        p.kill()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        pass


# -- the `effects` step (plan 13.7's last paragraph, R63, K5) -------------------------------------
# The real governor (governor.Governor with the real effects) on the bench's base, its own cap at
# EFFECTS_CAP and `master` EFFECTS_MASTER, so every size (effects.SIZE_PCT, whatever it is) plays
# at EFFECTS_SIZE and no send passes HANDS_OFF_PCT; driven by a fixed script of invented Inputs and
# presses, one scene at a
# time (each effect alone, then the stacks), a fresh Governor and a fresh effects.State a scene,
# settings with only the scene's effects on (strength 100). A scene's Inputs are new every TICK_S
# (a fresh snapshot, age 0), the game in front, the knob on the scene's detent; its events start
# after the settle window. The step passes on the command log and the stick (plan 13.7): every
# send as EFFECT_SPEC, the bench's own copy of plan 13.4 and 13.10.4 (so that a change in
# effects.py fails it), each expected play there, each stack's order (13.5), and the stick within
# EFFECTS_TRAVEL of its center from a scene's start to its return.
# The step's own governor cap: 5.0 since task T828 (Dec 14, the lead's ruling A2 of about 5:50 PM),
# HANDS_OFF_PCT (7.5) before. With the sizes at 4.5 (below) a cap of 7.5 would leave 3.0 beside an
# event or a cadence, so the bed, the spring or gunfire beside it would play on lowered instead of
# being stopped, and the stack rules (_rule_cadence_over_bed, _rule_kick, _rule_cue, _beds_and_event)
# check that they are stopped. At 5.0 an event or cadence of 4.5 leaves 0.5, under the governor's
# MIN_LIVE_PCT (1.0), as 7.0 left 0.5 of 7.5 before: every stack stops what it stopped before and the
# rules stand; the spring's stack leaves boost 2.5 (5.0 less the spring's 2.5; 5.0 at the cap of 7.5).
# HANDS_OFF_PCT itself stays 7.5, the limit of any periodic the bench sends hands off.
EFFECTS_CAP = 5.0               # Governor(cap=5.0)
# Master 15 since task T823 (Dec 14): the effects' sizes went from 70 % to two thirds of it and the
# spring's cap from 25 to two thirds of it, so master 15 sends the sizes K5, K6c and K6d sent at master
# 10 (7.0, the spring's saturation 2.5) and every stack meets the bench's cap as it did; the
# coefficient at full load, which the 2/3 did not touch, goes from 10 to 15 % (raw 1,500 in the
# convention, under the raw 10,000 to 32,767 `coef` sent hands off).
# Master 15 kept when the sizes went to 30 % under the 40 % ceiling and the spring's cap stayed (task
# T828, Dec 14, the lead's rulings A and A2, both about 5:50 PM): one master scales both, so the
# sizes and the spring could no longer both stay as K5 to K6d sent them. Kept, the step sends every
# size at 4.5 (raw 1,475), less than any effects run before, the spring's saturation still 2.5 and its
# coefficient still 15, and no new raw; the step's cap went to 5.0 with it (EFFECTS_CAP above), so
# every stack stops what it stopped before.
# Since task T1063 (Dec 19, 2026) the master follows the size, so that a new size sends what master 15
# sent at 30 % (4.5, and the spring at 2.5, five ninths of it): 22.5 at 20 %, 45 at the 10 % of that
# morning (task T1046). The spring's coefficient, 100 x master % at full load, would go up with it, to
# more than the governor's slew (40 points a second) reaches in a scene: it is held at the 15 of every
# run since T823 by the G of the spring's scenes, EFFECTS_SPRING_G, which asks for that much and no more.
EFFECTS_SIZE = 4.5              # what every size plays at in the step
EFFECTS_MASTER = 100.0 * EFFECTS_SIZE / effects.SIZE_PCT        # 22.5 at a size of 20 %
EFFECTS_COEF = min(15.0, EFFECTS_MASTER)        # the spring's coefficient in its scenes, percent
# 14 G, over the 9 G gauge of EFFECTS_FLYING (full load), while the master is 15 or less; else the load
# between effects.LOAD_MIN and full that asks for EFFECTS_COEF: 6.75 G at 20 %, 4.5 G at 10 %.
EFFECTS_SPRING_G = 14.0 if EFFECTS_MASTER <= EFFECTS_COEF else 9.0 * (
    effects.LOAD_MIN + (1.0 - effects.LOAD_MIN) * EFFECTS_COEF / EFFECTS_MASTER)
EFFECTS_TRAVEL = 0.03           # the stick stays within 3 % of travel of its center
EFFECTS_BACK_MS = 100           # in a stack, what an event stopped is back within this of its end
EFFECTS_TOL = 0.005             # a size, in percent of torque
BUFFET_SPEED_MPS = 330.0       # the buffet scenes: q = 1.2 x 330^2 = 130,680, over effects.Q_MAX
                               # (120,000 since plan 13.19 T1; 250 m/s, q 75,000, gave only 25 of 70)
EFFECTS_FOLLOW_TOL = 0.1        # a size that follows a reading (thrust, buffet): its largest
EFFECTS_START_S = 0.6           # a scene's events: after the settle window (limits.SETTLE_S)
EFFECTS_CLASS = "BENCH_CLASS"   # an invented ship class, with an invented learned rest height
EFFECTS_REST_M = 1.6
# A scene's Inputs: a seated pilot in an invented spaceship in SCM, gear up, weapons powered and
# ready, every light NOMINAL; a scene's own values replace these.
EFFECTS_FLYING = dict(locomotion="SEATED", crew_role="PILOT", in_vehicle=True,
                      vehicle_type="SPACESHIP", vehicle_class=EFFECTS_CLASS, entity_changed=False,
                      landed=False, gear="RETRACTED", vtol="RETRACTED", boost_engaged=False,
                      boost_critical=False, speed_mps=100.0, vertical_speed_mps=0.0,
                      radar_altitude_m=500.0, g_force=1.0, g_limit=9.0, decoys=24, noise=12,
                      atmospheric_density=0.0, warn_hit="NOMINAL", warn_misl="NOMINAL",
                      power_engines=True, power_weapons=True, weapons_ready=True, master="SCM",
                      jump=False,
                      # plan 13.16.6's fields: ESP and G-safe on, every system powered, the lights
                      # and night vision off, the boost full, the hydrogen at 0.9
                      esp=True, g_safe=True, warn_prox="NOMINAL", warn_shld="NOMINAL",
                      power_powerplants=True, power_shields=True, power_sensors=True,
                      lights_on=False, lamp=False, boost_reserves=1.0, fuel_hydrogen=0.9)
# What plan 13.4 and 13.10.4 ask of each play, by its `why` word: (effect, slot, axis, wave, period
# ms, length ms or None for a continuous effect refreshed for MAX_LIFE_MS, size rule). Size rules:
# "fixed" EFFECTS_SIZE; "follows" at most EFFECTS_SIZE and reaching it within EFFECTS_FOLLOW_TOL
# (thrust's load, buffet's q); "spring" the saturation effects_spring() (slot by axis, STIFF). The
# engines' shudder is 40 ms x 400 ms (ten whole periods, the lead's change of Dec 13 to effects.py;
# plan 13.4 #14 still says 33 ms). The touchdown is §13.16.4's soft shape (its sink under 2 m/s).
STIFF = {"x": 7, "y": 8}
EFFECT_SPEC = {
    "thrust": ("thrust", 9, "x", "sine", 28, None, "follows"),
    "boost": ("boost", 1, "y", "sine", 50, None, "fixed"),
    "boost critical": ("boost", 1, "y", "square", 100, None, "fixed"),
    "boost kick": ("boost_kick", 17, "y", "square", 100, 100, "fixed"),
    "gunfire": ("gunfire", 12, "y", "square", 100, None, "fixed"),
    "gunfire 2": ("gunfire", 12, "y", "square", 60, None, "fixed"),
    "hit": ("hit", 10, "x", "square", 40, 80, "fixed"),
    "countermeasure DECOY": ("countermeasure", 5, "y", "square", 60, 60, "fixed"),
    "missile launch": ("missile_launch", 13, "x", "square", 60, 120, "fixed"),
    "missile warning": ("missile_warning", 11, "x", "square", 60, 60, "fixed"),
    "gear DEPLOYING": ("gear", 2, "y", "square", 50, 100, "fixed"),
    "gear DEPLOYED": ("gear", 2, "y", "square", 50, 100, "fixed"),
    "vtol DEPLOYING": ("vtol", 3, "x", "square", 50, 100, "fixed"),
    "vtol DEPLOYED": ("vtol", 3, "x", "square", 50, 100, "fixed"),
    "touchdown": ("touchdown", 4, "y", "square", 60, 120, "fixed"),
    "buffet": ("buffet", 6, "x", "sine", 70, None, "follows"),
    "quantum spool": ("quantum", 15, "x", "sine", 40, None, "fixed"),
    "quantum exit": ("quantum", 15, "x", "square", 100, 200, "fixed"),    # plan 13.19.11 V4
    "g_force": ("stiffness", None, None, None, None, None, "spring"),
    "engines on": ("engines", 16, "y", "sine", 40, 400, "fixed"),
    "engines off": ("engines", 16, "y", "square", 70, 70, "fixed"),       # plan 13.19.11 V4
    # plan 13.10.4 (stage E6): mining (knob 4) and salvage (knob 5); the laser's hum at the lever's
    # FULL (`flaps` 0.0, the raw reading there: 5 x round((60 - 35 x 1) / 5) = 25 ms)
    "laser": ("laser", 18, "x", "sine", 25, None, "fixed"),
    "module": ("module", 20, "x", "square", 30, 90, "fixed"),
    "tool mode": ("tool_mode", 21, "y", "square", 40, 40, "fixed"),
    "jettison": ("jettison", 22, "y", "square", 100, 200, "fixed"),
    "beam scrape": ("beam", 19, "x", "sine", 35, None, "fixed"),
    "beam field": ("beam", 19, "x", "sine", 90, None, "fixed"),
    "tractor throw": ("tractor", 23, "x", "square", 80, 160, "fixed"),
    # plan 13.16.4 (stage E7c, RW8): the cues on the one cue slot 24, the tunnel's bed on thrust's
    # slot 9 (its size follows the tunnel's own filtered G), the ground rush on gunfire's slot 12,
    # and the touchdown's firm and hard shapes (X6). Tuning round 1 (plan 13.20 SH1 to SH4, R100)
    # moved four off the free stick's own swing: `tunnel exit` 120 x 120 (was 150 x 150), `power on`
    # 100 x 400 (was 150 x 450), the ping 100 x 100 (was the lead's 200 x 400), `fuel` 120 x 360
    # (was 200 x 400).
    "tunnel entry": ("tunnel", 24, "y", "square", 120, 240, "fixed"),
    "tunnel": ("tunnel", 9, "x", "sine", 65, None, "follows"),
    "tunnel exit": ("tunnel", 24, "y", "square", 120, 120, "fixed"),
    "proximity": ("proximity", 24, "x", "sine", 30, 30, "fixed"),
    "proximity major": ("proximity", 24, "x", "square", 25, 50, "fixed"),
    "ground rush": ("ground_rush", 12, "y", "square", 35, None, "fixed"),
    "autopilot": ("autopilot", 24, "y", "sine", 80, 240, "fixed"),
    "shields up": ("shields", 24, "x", "sine", 25, 100, "fixed"),
    "shields down": ("shields", 24, "x", "square", 80, 240, "fixed"),
    "to nav": ("master_mode", 24, "y", "sine", 60, 180, "fixed"),
    "to scm": ("master_mode", 24, "y", "square", 25, 100, "fixed"),
    "power on": ("power", 24, "y", "sine", 100, 400, "fixed"),
    "air edge": ("air_edge", 24, "x", "sine", 45, 90, "fixed"),
    "liftoff": ("liftoff", 24, "y", "sine", 80, 80, "fixed"),
    "boost ready": ("boost_ready", 24, "y", "sine", 20, 40, "fixed"),
    "ping": ("ping", 24, "x", "sine", 100, 100, "fixed"),
    "lights": ("switch", 24, "y", "sine", 20, 20, "fixed"),
    "night vision": ("switch", 24, "y", "sine", 20, 20, "fixed"),
    "fuel quarter": ("fuel", 24, "y", "square", 120, 360, "fixed"),
    "fuel tenth": ("fuel", 24, "y", "square", 120, 360, "fixed"),
    "touchdown firm": ("touchdown", 4, "y", "square", 80, 160, "fixed"),
    "touchdown hard": ("touchdown", 4, "y", "square", 100, 300, "fixed"),
}
CUE_SLOT = 24           # the one cue slot (13.16.5): never two of its sends live at once
# One scene: `on` the settings' effects switched on; `length` s; `values(t)` the Inputs that differ
# from EFFECTS_FLYING at scene time t; `presses` ((device, button, down s, up s), ...); `knob` the
# held detent (17 guns ... 21 salvage); `flaps` the FLAPS lever's raw reading (1 at rest, 0 at FULL); `expect` the `why` words
# that must play (an alone scene plays nothing else); `rule` a stack's own check (EFFECTS_RULES).
EffectsScene = namedtuple("EffectsScene", "name on length values presses knob flaps expect rule",
                          defaults=((), 17, 0.0, (), None))
# The made flights of 13.16's scenes (scene times, s). Their thresholds are effects.py's, read by
# name at the call (`_made`), so a tuned threshold moves the scene with it.
TUNNEL_SPEED = 166.2            # the speed frozen in a made tunnel, m/s
TUNNEL_OPEN_G = 203.94          # the opening reading (13.16.2's), or just over TUNNEL_G if that is more
TUNNEL_G_RUN = (0.0, 25.0, 60.0, 25.0, 0.0)    # the alone tunnel's G over TUNNEL_G_S (the brief's)
TUNNEL_G_S = 10.0
TUNNEL_STACK_S = 2.0            # the stack's tunnel: open this long at G 20, then the speed moves
RUSH_DIVE_SHARE = 0.6           # the made descent: this share of its height's time, then level
CUE_STACK_AT = 1.2              # the stack's master_mode cue (to SCM) over boost and the spring


def effects_spring():
    """The stiffness spring's saturation in the step (plan 13.4 #13): limits.SPRING_CAP_PCT, read at
    use, x master EFFECTS_MASTER %: 2.5 % in every version of the step, since the cap is five ninths of
    the size (raw 819 at moza.FULL_SCALE["saturation"]'s measured 32767 since stage G-B, raw 250 at the
    counted unit of 10000 before; left as it is on the lead's ruling, BENCH.md K5)."""
    return limits.SPRING_CAP_PCT * EFFECTS_MASTER / 100.0


def _after(t, value, before):
    """A value that changes at EFFECTS_START_S."""
    return value if t >= EFFECTS_START_S - 1e-9 else before


def effects_scenes():
    """The script of the `effects` step, in order (plan 13.7): each effect of 13.4 alone, the six of
    13.10.4 alone (the knob on 4, Mining, or 5, Salvage: detents 20 and 21; the ship at rest, so no
    belief ends by its speed), then the four stacks of 13.7 and the fifth of 13.10.7 (K6). Every
    value is invented. A new effect is one more scene and its EFFECT_SPEC rows."""
    s0 = EFFECTS_START_S
    rest = lambda t: {"speed_mps": 0.0}             # noqa: E731  (in front of a rock)
    alone = [
        EffectsScene("thrust", ("thrust",), 1.5, lambda t: {"g_force": _after(t, 14.0, 1.0)},
                     expect=("thrust",)),
        EffectsScene("boost", ("boost",), 2.2,
                     lambda t: {"boost_engaged": _after(t, True, False),
                                "boost_critical": t >= 1.4}, expect=("boost kick", "boost",
                                                                     "boost critical")),
        EffectsScene("gunfire", ("gunfire",), 1.8, lambda t: {},
                     presses=(("ab6", 1, s0, 1.3), ("ab6", 6, 1.0, 1.3)),
                     expect=("gunfire", "gunfire 2")),
        EffectsScene("hit", ("hit",), 1.2,
                     lambda t: {"warn_hit": "MINOR_ON" if s0 <= t < 1.0 else "NOMINAL"},
                     expect=("hit",)),
        EffectsScene("countermeasure", ("countermeasure",), 1.2,
                     lambda t: {"decoys": _after(t, 23, 24)}, expect=("countermeasure DECOY",)),
        EffectsScene("missile_launch", ("missile_launch",), 1.2, lambda t: {},
                     presses=(("ab6", 2, 0.7, 0.8),), knob=18, expect=("missile launch",)),
        EffectsScene("missile_warning", ("missile_warning",), 1.6,
                     lambda t: {"warn_misl": "MINOR_FLASHING" if s0 <= t < 1.5 else "NOMINAL"},
                     expect=("missile warning",)),
        EffectsScene("gear", ("gear",), 1.6,
                     lambda t: {"gear": "RETRACTED" if t < s0 else "DEPLOYING" if t < 1.2
                                else "DEPLOYED"}, expect=("gear DEPLOYING", "gear DEPLOYED")),
        EffectsScene("vtol", ("vtol",), 1.6,
                     lambda t: {"vtol": "RETRACTED" if t < s0 else "DEPLOYING" if t < 1.2
                                else "DEPLOYED"}, expect=("vtol DEPLOYING", "vtol DEPLOYED")),
        EffectsScene("touchdown", ("touchdown",), 2.0, _touchdown_values, expect=("touchdown",)),
        EffectsScene("buffet", ("buffet",), 3.6,
                     lambda t: {"atmospheric_density": _after(t, 1.2, 0.0),
                                "speed_mps": BUFFET_SPEED_MPS}, expect=("buffet",)),
        # The spell starts on the drive's own mark (plan 13.19 T2): ESP and G-safe true before it
        # and after it, false inside, so `esp` was read true one snapshot before the start.
        EffectsScene("quantum", ("quantum",), 6.6,
                     lambda t: {"jump": s0 <= t < 6.0, "esp": not s0 <= t < 6.0,
                                "g_safe": not s0 <= t < 6.0},
                     expect=("quantum spool", "quantum exit")),
        # held from the start, and 2.0 s long (1.5 until T1046): the effects' low-passed G nears it
        # slowly, and the last send, up to REFRESH_S before the end, is within EFFECTS_FOLLOW_TOL
        EffectsScene("stiffness", ("stiffness",), 2.0, lambda t: {"g_force": EFFECTS_SPRING_G},
                     expect=("g_force",)),
        EffectsScene("engines", ("engines",), 2.2,
                     lambda t: {"power_engines": not s0 <= t < 1.8},
                     expect=("engines off", "engines on")),
        EffectsScene("laser", ("laser",), 1.8, rest, presses=(("ab6", 1, s0, 0.7),
                                                              ("ab6", 1, 1.5, 1.6)),
                     knob=20, flaps=0.0, expect=("laser",)),
        EffectsScene("module", ("module",), 1.2, rest, presses=(("ab6", 12, 0.7, 0.8),), knob=20,
                     expect=("module",)),
        EffectsScene("tool_mode", ("tool_mode",), 1.2, rest, presses=(("ab6", 24, 0.7, 0.8),),
                     knob=20, expect=("tool mode",)),
        EffectsScene("jettison", ("jettison",), 1.4, rest, presses=(("mtq", 1, s0, 1.2),),
                     knob=20, expect=("jettison",)),
        EffectsScene("beam", ("beam",), 2.0, rest, presses=(("ab6", 1, s0, 0.7),
                                                            ("ab6", 10, 1.2, 1.3)),
                     knob=21, expect=("beam scrape", "beam field")),
        EffectsScene("tractor", ("tractor",), 1.2, rest, presses=(("ab6", 2, 0.7, 0.8),), knob=21,
                     expect=("tractor throw",)),
    ]
    from . import effects as e
    fuel0 = e.FUEL_MARKS[0][0] + 0.01                # just over a quarter, falling to a tenth ...
    fuel_rate = e.FUEL_MARKS[0][0] - e.FUEL_MARKS[1][0]     # ... a second later (0.0075 a tick)
    firm, hard = (next(s[0] for s in e.TD_SHAPES if s[3] == w)
                  for w in ("touchdown firm", "touchdown hard"))
    cues = [           # plan 13.16.4's thirteen alone (E7c, RW8), and the touchdown's two shapes
        EffectsScene("tunnel", ("tunnel",), _tunnel_times(False)[1] + 0.5, _tunnel_alone,
                     expect=("tunnel entry", "tunnel", "tunnel exit")),
        EffectsScene("proximity", ("proximity",), 1.8,
                     lambda t: {"warn_prox": "MINOR_ON" if s0 <= t < 1.2 else "MAJOR_ON"
                                if 1.2 <= t < 1.5 else "NOMINAL"},
                     expect=("proximity", "proximity major")),
        EffectsScene("ground_rush", ("ground_rush",), _rush_times()[3] + 0.4, _descent,
                     expect=("ground rush",)),
        EffectsScene("autopilot", ("autopilot",), 1.4,
                     lambda t: {"esp": t < 0.8, "g_safe": t < 0.8}, expect=("autopilot",)),
        EffectsScene("shields", ("shields",), 1.9,
                     lambda t: {"warn_shld": "NOMINAL" if s0 <= t < 1.2 else "MAJOR_ON"},
                     expect=("shields up", "shields down")),
        EffectsScene("master_mode", ("master_mode",), 2.2,
                     lambda t: {"master": "NAV" if s0 <= t < 1.7 else "SCM"},
                     expect=("to nav", "to scm")),
        EffectsScene("power", ("power",), 1.4, lambda t: {"power_powerplants": t >= s0 - 1e-9},
                     expect=("power on",)),
        EffectsScene("air_edge", ("air_edge",), 1.2,
                     lambda t: {"atmospheric_density": _after(t, 2.5 * e.AIR_STEP, 0.0)},
                     expect=("air edge",)),
        EffectsScene("liftoff", ("liftoff",), 1.2, lambda t: {"landed": t < s0 - 1e-9},
                     expect=("liftoff",)),
        EffectsScene("boost_ready", ("boost_ready",), 1.2,
                     lambda t: {"boost_reserves": _after(t, 1.0, e.BOOST_ARM_BELOW / 2.0)},
                     expect=("boost ready",)),
        EffectsScene("ping", ("ping",), 1.6, lambda t: {}, presses=(("ab6", e.PING, 0.7, 0.8),),
                     expect=("ping",)),
        EffectsScene("switch", ("switch",), 1.2,
                     lambda t: {"lights_on": t >= s0 - 1e-9, "lamp": t >= 0.9},
                     expect=("lights", "night vision")),
        EffectsScene("fuel", ("fuel",), 2.4,
                     lambda t: {"fuel_hydrogen": max(0.0, fuel0 - fuel_rate * max(0.0, t - s0))},
                     expect=("fuel quarter", "fuel tenth")),
        EffectsScene("touchdown firm", ("touchdown",), 2.0, _touchdown((firm + hard) / 2.0),
                     expect=("touchdown firm",)),
        EffectsScene("touchdown hard", ("touchdown",), 2.0, _touchdown(hard + 1.0),
                     expect=("touchdown hard",)),
    ]
    stacks = [
        EffectsScene("stack boost gunfire", ("boost", "gunfire"), 1.8,
                     lambda t: {"boost_engaged": True}, presses=(("ab6", 1, s0, 1.3),),
                     rule="cadence over bed"),
        EffectsScene("stack kick spring", ("boost", "gunfire", "countermeasure", "stiffness"), 2.2,
                     lambda t: {"boost_engaged": True, "g_force": EFFECTS_SPRING_G,
                                "decoys": 23 if t >= 1.2 else 24},
                     presses=(("ab6", 1, 0.4, 2.0),), rule="kick over spring and cadence"),
        EffectsScene("stack thrust buffet hit", ("thrust", "buffet", "hit"), 3.6,
                     lambda t: {"g_force": 14.0, "atmospheric_density": 1.2,
                                "speed_mps": BUFFET_SPEED_MPS,
                                "warn_hit": "MINOR_ON" if 3.0 <= t < 3.3 else "NOMINAL"},
                     rule="hit over beds"),
        EffectsScene("stack spring boost", ("stiffness", "boost"), 1.5,
                     lambda t: {"boost_engaged": True, "g_force": EFFECTS_SPRING_G},
                     rule="bed under spring"),
        EffectsScene("stack laser thrust module", ("laser", "thrust", "module"), 2.6,
                     lambda t: {"g_force": 14.0, "speed_mps": 0.0},
                     presses=(("ab6", 1, s0, 0.7), ("ab6", 12, 2.0, 2.1)), knob=20, flaps=0.0,
                     rule="zap over hums"),
        # plan 13.16's three (E7c): 13.16.5's example at bench size (the cue to SCM over boost's
        # bed and the y spring); the ground rush taking slot 12 from a live gunfire and giving it
        # back; a tunnel opening over a live thrust and closing (silently: under 20 s)
        EffectsScene("stack cue boost spring", ("stiffness", "boost", "master_mode"), 1.8,
                     lambda t: {"boost_engaged": True, "g_force": EFFECTS_SPRING_G,
                                "master": "NAV" if t < CUE_STACK_AT - 1e-9 else "SCM"},
                     rule="cue over spring and bed"),
        EffectsScene("stack rush gunfire", ("gunfire", "ground_rush"), _rush_times()[3] + 0.5,
                     _descent, presses=(("ab6", 1, s0, 60.0),), rule="rush over cadence"),
        EffectsScene("stack tunnel thrust", ("thrust", "tunnel"), _tunnel_times(True)[1] + 0.5,
                     _tunnel_stack, rule="tunnel over thrust"),
    ]
    return alone + cues + stacks


def _touchdown(sink):
    """Gear down, 3 m up (armed, over the rest height + 1 m), down at `sink` m/s from
    EFFECTS_START_S to the rest height, landed 0.2 s after arriving (13.4 #10, 13.16.4's three
    shapes by the sink rate, X6)."""
    def values(t):
        alt = max(EFFECTS_REST_M, 3.0 - sink * max(0.0, t - EFFECTS_START_S))
        arrive = EFFECTS_START_S + (3.0 - EFFECTS_REST_M) / sink
        return {"gear": "DEPLOYED", "radar_altitude_m": alt, "landed": t >= arrive + 0.2,
                "vertical_speed_mps": -sink if EFFECTS_START_S <= t < arrive else 0.0}
    return values


def _touchdown_values(t):
    """A soft touchdown at 1.5 m/s (13.4 #10; 13.16.4's shape under 2 m/s)."""
    return _touchdown(1.5)(t)


def _tunnel_times(stack):
    """(the time the made tunnel's speed moves, the time it closes: the TUNNEL_MOVED_N-th moved
    snapshot), s. The alone tunnel stays open past TUNNEL_EXIT_AFTER_S (so it closes with the exit
    thump: a tunnel of TUNNEL_G_S closes silently, 13.16.4 #21); the stack's after TUNNEL_STACK_S."""
    from . import effects as e
    move = EFFECTS_START_S + (TUNNEL_STACK_S if stack else e.TUNNEL_EXIT_AFTER_S + 0.2)
    return move, move + (e.TUNNEL_MOVED_N - 1) * limits.TICK_S


def _tunnel_opening_g():
    from . import effects as e
    return max(TUNNEL_OPEN_G, e.TUNNEL_G + 1.0)


def _tunnel_g_run(age):
    """The alone tunnel's G `age` s after its opening: TUNNEL_G_RUN in straight lines over
    TUNNEL_G_S (its peak raised to a third over TUNNEL_G_FULL should that be more, so that the bed
    reaches its full size), then 0."""
    from . import effects as e
    top = max(TUNNEL_G_RUN)
    run = [g * max(top, e.TUNNEL_G_FULL * 4.0 / 3.0) / top for g in TUNNEL_G_RUN]
    if age >= TUNNEL_G_S:
        return 0.0
    step = TUNNEL_G_S / (len(run) - 1)
    i = min(int(age // step), len(run) - 2)
    return run[i] + (run[i + 1] - run[i]) * (age - i * step) / step


def _tunnel_made(t, stack):
    """A made tunnel in NAV at TUNNEL_SPEED: G 1 (the stack: 9, thrust at its full load) before
    EFFECTS_START_S, the opening reading on that snapshot, then the alone tunnel's G run (the stack:
    G 20); from its move the speed is 10 x TUNNEL_MOVED_MPS faster (the stack: G 30, as RW10's)."""
    from . import effects as e
    s0, (move, _close) = EFFECTS_START_S, _tunnel_times(stack)
    v = {"master": "NAV", "speed_mps": TUNNEL_SPEED}
    if t < s0 - 1e-9:
        v["g_force"] = 9.0 if stack else 1.0
    elif t < s0 + limits.TICK_S / 2.0:
        v["g_force"] = _tunnel_opening_g()
    elif t < move - 1e-9:
        v["g_force"] = 20.0 if stack else _tunnel_g_run(t - s0)
    else:
        v.update(speed_mps=TUNNEL_SPEED + 10.0 * e.TUNNEL_MOVED_MPS,
                 g_force=30.0 if stack else 0.0)
    return v


def _tunnel_alone(t):
    return _tunnel_made(t, False)


def _tunnel_stack(t):
    return _tunnel_made(t, True)


def _rush_times():
    """The made descent (13.16.4 #23): (its sink, m/s: twice RUSH_SINK_ON; its height at the start,
    m: 1.25 x RUSH_TIME_ON_S of that sink; the time the alarm comes on, s: the height then is
    RUSH_TIME_ON_S of the sink; the time it clears: the level-off, RUSH_DIVE_SHARE of the height's
    time after EFFECTS_START_S, + RUSH_CLEAR_S)."""
    from . import effects as e
    sink = 2.0 * e.RUSH_SINK_ON
    alt0 = 1.25 * e.RUSH_TIME_ON_S * sink
    s0 = EFFECTS_START_S
    return sink, alt0, s0 + alt0 / sink - e.RUSH_TIME_ON_S, \
        s0 + RUSH_DIVE_SHARE * alt0 / sink + e.RUSH_CLEAR_S


def _descent(t):
    """The made descent's radar altitude and vertical speed at `t` (`_rush_times`): level before
    EFFECTS_START_S, sinking until the level-off, level again after (the sink 0, under RUSH_SINK_OFF)."""
    from . import effects as e
    sink, alt0, _on, clear = _rush_times()
    s0, level = EFFECTS_START_S, clear - e.RUSH_CLEAR_S
    if t < s0 - 1e-9:
        return {"radar_altitude_m": alt0, "vertical_speed_mps": 0.0}
    if t < level - 1e-9:
        return {"radar_altitude_m": alt0 - sink * (t - s0), "vertical_speed_mps": -sink}
    return {"radar_altitude_m": alt0 - sink * (level - s0), "vertical_speed_mps": 0.0}


def _effects_rig(scene, t):
    """The rig at scene time `t` from the scene's presses (as the tests' fixtures.presses): a button
    is held from its down until before its up, and pressed on the first tick at or after its down."""
    from .sources import RigNow
    held, down = {"ab6": set(), "mtq": set()}, {"ab6": [], "mtq": []}
    for device, button, t_down, t_up in scene.presses:
        if t_down <= t + 1e-9 < t_up:
            held[device].add(button)
        if t - limits.TICK_S < t_down <= t + 1e-9:
            down[device].append(button)
    return RigNow(frozenset(held["ab6"]), tuple(down["ab6"]), frozenset(held["mtq"]),
                  tuple(down["mtq"]), (0.5, 0.5), scene.flaps, 0.0)


def _effects_settings(names):
    """settings.DEFAULTS at master EFFECTS_MASTER with only `names` on, each at strength 100."""
    from . import settings as st
    return st.DEFAULTS._replace(master=EFFECTS_MASTER, effects=tuple(
        (n, st.EffectSetting(n in names, 100.0)) for n in st.NAMES))


class EffectsBase:
    """What the governor of the `effects` step calls: its sends go through the bench's own (the sum
    guard at the hard cap), and its own guard refuses, before anything is sent, a periodic above
    HANDS_OFF_PCT or a send that would make an axis's live sum pass EFFECTS_CAP (a record live as
    the governor counts it: a one-shot one TICK_S past its end). The governor's clock is `clock`,
    which reads `now`, set by the step to the bench's clock just before each tick: so a record is
    dated by the tick's time on both sides, as the governor dates its own. Every call is logged in
    order: [ms from the scene's start (the tick's), call, slot, axis, size, period, length, wave,
    coefficient, why]."""

    def __init__(self, bench, t0):
        self.bench, self.t0, self.log, self.refused, self.now = bench, t0, [], None, t0
        self._live = {}             # slot -> (axis, size, end)
        self._tick = []             # the log rows of this tick's sends, to name by the governor's

    def open(self):
        return self.bench.open().info()

    def info(self):
        return self.bench.base.info()

    def torque(self):
        return self.bench.base.torque()

    def close(self):
        self.bench.close()

    def clock(self):
        """The governor's clock: the scene's time on the bench's clock (s from its start), the frame
        of the Inputs' own `t`. effects.py meets the two in the cue chooser's `cue_busy` and the
        ping's gap (13.16.5 rule 6), so they must share one frame (E7c)."""
        return self.now - self.t0

    def _ms(self, t):
        return round((t - self.t0) * 1000.0, 1)

    def _guard(self, slot, axis, size, duration_ms, continuous, kind):
        now = self.now
        self._live = {s: v for s, v in self._live.items() if v[2] > now + 1e-6}   # governor.EPS
        if kind == "periodic" and size > HANDS_OFF_PCT + 1e-9:
            self.refused = "a periodic of %s %% on %s (slot %s), over %s %%" % (
                _r(size, 4), axis, slot, HANDS_OFF_PCT)
        else:
            total = size + sum(v[1] for s, v in self._live.items() if v[0] == axis and s != slot)
            if total > EFFECTS_CAP + 1e-9:
                self.refused = "the sends on %s would sum to %s %%, over the step's cap %s %%" % (
                    axis, _r(total, 4), EFFECTS_CAP)
        if self.refused is not None:
            self.log.append([self._ms(now), "refused", slot, axis, _r(size, 4)])
            raise base.Refused(self.refused)
        end = now + duration_ms / 1000.0 + (0.0 if continuous else limits.TICK_S)
        self._live[slot] = (axis, size, end)
        return now

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        now = self._guard(slot, axis, abs(magnitude), duration_ms,
                          duration_ms == limits.MAX_LIFE_MS, "periodic")
        self.bench.periodic(slot, wave, axis, magnitude, period_ms, duration_ms)
        row = [self._ms(now), "periodic", slot, axis, _r(magnitude, 4), period_ms, duration_ms,
               wave, None, None]
        self.log.append(row)
        self._tick.append(row)

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        now = self._guard(slot, axis, abs(saturation), duration_ms, True, "spring")
        self.bench.spring(slot, axis, coefficient, saturation, duration_ms)
        row = [self._ms(now), "spring", slot, axis, _r(saturation, 4), None, duration_ms, None,
               _r(coefficient, 4), None]
        self.log.append(row)
        self._tick.append(row)

    def stop(self, slot):
        self.bench.base.stop(slot)
        self.bench._live = [c for c in self.bench._live if c[0] != slot]
        self._live.pop(slot, None)
        self.log.append([self._ms(self.now), "stop", slot])

    def stop_all(self):
        self.bench.stop_all()
        self._live = {}
        self.log.append([self._ms(self.now), "stop_all"])

    def name(self, sent):
        """Name this tick's sends by the governor's Sent records (the same calls, in order)."""
        for row, s in zip(self._tick, sent):
            row[9] = s.why
        self._tick = []


def _sends(log, why=None, slot=None):
    return [r for r in log if r[1] in ("periodic", "spring") and (why is None or r[9] == why)
            and (slot is None or r[2] == slot)]


def _send_words(row, alone):
    """What is wrong with one send by EFFECT_SPEC (`alone`: the size rule holds whole)."""
    spec = EFFECT_SPEC.get(row[9])
    if spec is None:
        return ["a play %r that plan 13.4 does not name, at %s ms" % (row[9], row[0])]
    effect, slot, axis, wave, period, length, rule = spec
    out = []
    if rule == "spring":
        if row[1] != "spring" or row[2] != STIFF.get(row[3]):
            out.append("%s: a %s on slot %s (%s)" % (row[9], row[1], row[2], row[3]))
        spring = effects_spring()
        if abs(row[4] - spring) > EFFECTS_TOL and (alone or row[4] > spring):
            out.append("%s: saturation %s, not %s" % (row[9], row[4], _r(spring, 4)))
        if row[8] is None or row[8] > EFFECTS_COEF + EFFECTS_TOL:
            out.append("%s: coefficient %s over %s" % (row[9], row[8], EFFECTS_COEF))
        return out
    want = (slot, axis, wave, period, limits.MAX_LIFE_MS if length is None else length)
    got = (row[2], row[3], row[7], row[5], row[6])
    if row[1] != "periodic" or got != want:
        out.append("%s: slot, axis, wave, period, length %s, not %s" % (row[9], list(got),
                                                                         list(want)))
    if row[4] > EFFECTS_SIZE + EFFECTS_TOL:
        out.append("%s: size %s, over %s" % (row[9], row[4], EFFECTS_SIZE))
    elif alone and rule == "fixed" and abs(row[4] - EFFECTS_SIZE) > EFFECTS_TOL:
        out.append("%s: size %s, not %s" % (row[9], row[4], EFFECTS_SIZE))
    return out


def _effects_alone(scene, log):
    """An alone scene: every send as EFFECT_SPEC at its size, each expected `why` played, nothing
    else, and a following size reaching EFFECTS_SIZE."""
    sends = _sends(log)
    out = []
    for row in sends:
        out += _send_words(row, True)
        if row[9] not in scene.expect:
            out.append("%s played in the %s scene, at %s ms" % (row[9], scene.name, row[0]))
    for why in scene.expect:
        mine = _sends(log, why)
        if not mine:
            out.append("%s did not play" % why)
            continue
        rule = EFFECT_SPEC.get(why, (None,) * 7)[6]
        top = max(r[8] if rule == "spring" else r[4] for r in mine)
        aim = EFFECTS_COEF if rule == "spring" else EFFECTS_SIZE
        if rule in ("follows", "spring") and top < aim - EFFECTS_FOLLOW_TOL:
            out.append("%s reached %s, not %s" % (why, top, aim))
    gap = 0.4 * 1000 - 1.0          # the missile warning plays once per its gap (13.4 #7)
    times = [r[0] for r in _sends(log, "missile warning")]
    if any(b - a < gap for a, b in zip(times, times[1:])):
        out.append("missile warning played inside its gap: %s ms" % times)
    return out


def _effects_order(log, event, stopped, back, name):
    """A stack's event (`event`, its `why`): each slot of `stopped` stopped, or a spring lowered to
    what the event leaves, before the event's send in the same tick; each slot of `back` sent again
    within EFFECTS_BACK_MS of the event's end."""
    idx = [i for i, r in enumerate(log) if r[1] == "periodic" and r[9] == event]
    if not idx:
        return ["%s: the %s did not play" % (name, event)]
    i = idx[0]
    t, size, length = log[i][0], log[i][4], log[i][6]
    same = [r for r in log[:i] if r[0] >= t - TICK_MS_SLACK]
    out = []
    for slot in stopped:
        lowered = any(r[1] == "stop" and r[2] == slot for r in same) or any(
            r[1] == "spring" and r[2] == slot and r[4] <= EFFECTS_CAP - size + EFFECTS_TOL
            for r in same)
        if not lowered:
            out.append("%s: slot %s was not stopped or lowered before the %s" % (name, slot, event))
    end = t + length
    for slot in back:
        again = [r for r in log[i + 1:] if r[1] in ("periodic", "spring") and r[2] == slot
                 and r[0] >= end - TICK_MS_SLACK]
        if not again or again[0][0] > end + EFFECTS_BACK_MS:
            out.append("%s: slot %s not back within %d ms of the %s's end (%s)"
                       % (name, slot, EFFECTS_BACK_MS, event,
                          "at %s ms" % again[0][0] if again else "never"))
    return out


TICK_MS_SLACK = 1.0     # rows of one tick: within this many ms of each other


def _rule_cadence_over_bed(log, name):
    """boost with gunfire (13.5 rules 2 and 3): gunfire at its size, boost stopped while it holds."""
    out = []
    gun = _sends(log, "gunfire")
    if not gun:
        return ["%s: gunfire did not play" % name]
    if any(abs(r[4] - EFFECTS_SIZE) > EFFECTS_TOL for r in gun):
        out.append("%s: gunfire at %s, not %s" % (name, sorted({r[4] for r in gun}), EFFECTS_SIZE))
    first = log.index(gun[0])
    if not any(r[1] == "periodic" and r[9] == "boost" for r in log[:first]):
        out.append("%s: boost was not live before gunfire" % name)
    if not any(r[1] == "stop" and r[2] == 1 for r in log[:first]):
        out.append("%s: boost was not stopped before gunfire" % name)
    held = [r for r in log[first:] if r[1] == "periodic" and r[9] == "boost"
            and r[0] <= gun[-1][0] + TICK_MS_SLACK]
    if held:
        out.append("%s: boost sent while gunfire held its room (%s ms)" % (name, held[0][0]))
    if not any(r[1] == "periodic" and r[9] == "boost" for r in log[log.index(gun[-1]):]):
        out.append("%s: boost not back after gunfire" % name)
    return out


def _rule_kick(log, name):
    """The kick's stack (13.5 rule 1, plan 13.7): the y spring lowered (or stopped) and gunfire
    stopped before the countermeasure's kick, both back within EFFECTS_BACK_MS of its end."""
    out = _effects_order(log, "countermeasure DECOY", (STIFF["y"], 12), (STIFF["y"], 12), name)
    if not _sends(log, "gunfire"):
        out.append("%s: gunfire did not play" % name)
    return out


def _beds_and_event(event, beds):
    """Two beds on one axis and an event (thrust with buffet and a hit; 13.10.7's fifth stack: the
    laser with thrust and a module zap): the beds share (sum at most the cap, both live), then both
    are stopped before the event in its tick and back within EFFECTS_BACK_MS of its end."""
    def rule(log, name):
        out = _effects_order(log, event, beds, beds, name)
        at = [i for i, r in enumerate(log) if r[1] == "periodic" and r[9] == event]
        before = [r for r in log[:at[0]] if r[0] < log[at[0]][0] - TICK_MS_SLACK] if at else log
        last = {}
        for r in before:
            if r[1] == "periodic" and r[2] in beds:
                last[r[2]] = r[4]
            elif r[1] == "stop" and r[2] in beds:
                last.pop(r[2], None)
        if set(last) != set(beds):
            out.append("%s: the beds %s were not both live before the %s" % (name, beds, event))
        elif sum(last.values()) > EFFECTS_CAP + EFFECTS_TOL or \
                abs(last[beds[0]] - last[beds[1]]) > EFFECTS_FOLLOW_TOL:
            out.append("%s: the beds did not share the cap: %s" % (name, last))
        return out
    return rule


def _rule_spring_bed(log, name):
    """The spring with boost: once the y spring is live, boost plays in what it leaves (EFFECTS_CAP
    less effects_spring(): 2.5 since task T828, 5.0 before)."""
    spring = _sends(log, "g_force", STIFF["y"])
    if not spring:
        return ["%s: the spring did not play" % name]
    after = [r for r in log[log.index(spring[0]):] if r[1] == "periodic" and r[9] == "boost"]
    room = EFFECTS_CAP - effects_spring()
    if not after or any(r[4] > room + EFFECTS_TOL for r in after) or \
            abs(after[-1][4] - room) > EFFECTS_TOL:
        return ["%s: boost beside the spring at %s, not %s" % (name, [r[4] for r in after], room)]
    return []


def _rule_cue(log, name):
    """13.16.5's example at bench size: the y spring and boost's bed live, then the cue to SCM: the
    spring lowered (or stopped) and boost stopped before it in its tick, both sent again within
    EFFECTS_BACK_MS of its end."""
    out = _effects_order(log, "to scm", (STIFF["y"], 1), (STIFF["y"], 1), name)
    at = [r[0] for r in log if r[1] == "periodic" and r[9] == "to scm"]
    before = [r for r in log if r[0] < at[0] - TICK_MS_SLACK] if at else log   # before its tick
    for why, slot in (("g_force", STIFF["y"]), ("boost", 1)):
        if not _sends(before, why, slot):
            out.append("%s: %s was not live on slot %s before the cue" % (name, why, slot))
    return out


def _rule_rush(log, name):
    """13.16.4 #23 with X2: gunfire live on slot 12, the ground rush on slot 12 within
    EFFECTS_BACK_MS of the made descent's alarm, no gunfire on it until the alarm clears, then
    gunfire back on it within EFFECTS_BACK_MS of the clear and no ground rush after."""
    _sink, _alt0, on, clear = _rush_times()
    on, clear = on * 1000.0, clear * 1000.0
    gun = [r for r in _sends(log, slot=12) if r[9] in ("gunfire", "gunfire 2")]
    rush = _sends(log, "ground rush", 12)
    out = []
    if not [r for r in gun if r[0] < on - TICK_MS_SLACK]:
        out.append("%s: gunfire was not live on slot 12 before the alarm" % name)
    if not rush or not on - TICK_MS_SLACK <= rush[0][0] <= on + EFFECTS_BACK_MS:
        out.append("%s: the ground rush did not take slot 12 within %d ms of the alarm at %s ms (%s)"
                   % (name, EFFECTS_BACK_MS, _r(on, 1),
                      "at %s ms" % rush[0][0] if rush else "never"))
    held = [r for r in gun if rush and rush[0][0] - TICK_MS_SLACK <= r[0] < clear - TICK_MS_SLACK]
    if held:
        out.append("%s: gunfire sent on slot 12 while the alarm held it (at %s ms)" % (name,
                                                                                    held[0][0]))
    late = [r for r in rush if r[0] > clear + TICK_MS_SLACK]
    if late:
        out.append("%s: the ground rush sent after the alarm cleared (at %s ms)" % (name, late[0][0]))
    back = [r for r in gun if r[0] >= clear - TICK_MS_SLACK]
    if not back or back[0][0] > clear + EFFECTS_BACK_MS:
        out.append("%s: gunfire not back on slot 12 within %d ms of the alarm's clear at %s ms (%s)"
                   % (name, EFFECTS_BACK_MS, _r(clear, 1),
                      "at %s ms" % back[0][0] if back else "never"))
    return out


def _rule_tunnel(log, name):
    """RW3 and RW10 on the bench: thrust live on slot 9; at the opening the entry cue and slot 9
    stopped; no thrust inside; the bed on slot 9 from TUNNEL_ARM_S after the opening; at the close
    (silent, under TUNNEL_EXIT_AFTER_S) no bed after it and thrust back within EFFECTS_BACK_MS."""
    from . import effects as e
    s0, close = EFFECTS_START_S * 1000.0, _tunnel_times(True)[1] * 1000.0
    win = EFFECTS_BACK_MS
    thrust, bed, entry = _sends(log, "thrust", 9), _sends(log, "tunnel", 9), _sends(log,
                                                                                    "tunnel entry")
    out = []
    if not [r for r in thrust if r[0] < s0 - TICK_MS_SLACK]:
        out.append("%s: thrust was not live on slot 9 before the tunnel" % name)
    if not entry or not s0 - TICK_MS_SLACK <= entry[0][0] <= s0 + win:
        out.append("%s: the tunnel entry did not play within %d ms of the opening" % (name, win))
    if not [r for r in log if r[1] == "stop" and r[2] == 9 and s0 - TICK_MS_SLACK <= r[0] <= s0 + win]:
        out.append("%s: slot 9 was not stopped at the opening" % name)
    inside = [r for r in thrust if s0 - TICK_MS_SLACK <= r[0] < close - TICK_MS_SLACK]
    if inside:
        out.append("%s: thrust sent inside the tunnel (at %s ms)" % (name, inside[0][0]))
    arm = s0 + e.TUNNEL_ARM_S * 1000.0
    if not bed or not arm - TICK_MS_SLACK <= bed[0][0] <= arm + win:
        out.append("%s: the bed did not start within %d ms of %s ms (%s)" % (
            name, win, _r(arm, 1), "at %s ms" % bed[0][0] if bed else "never"))
    if [r for r in bed if r[0] > close + TICK_MS_SLACK]:
        out.append("%s: the bed sent after the close" % name)
    if _sends(log, "tunnel exit"):
        out.append("%s: a tunnel exit after %s s open" % (name, TUNNEL_STACK_S))
    back = [r for r in thrust if r[0] >= close - TICK_MS_SLACK]
    if not back or back[0][0] > close + win:
        out.append("%s: thrust not back on slot 9 within %d ms of the close at %s ms (%s)" % (
            name, win, _r(close, 1), "at %s ms" % back[0][0] if back else "never"))
    return out


EFFECTS_RULES = {"cadence over bed": _rule_cadence_over_bed,
                 "kick over spring and cadence": _rule_kick,
                 "hit over beds": _beds_and_event("hit", (9, 6)),
                 "zap over hums": _beds_and_event("module", (18, 9)),
                 "bed under spring": _rule_spring_bed,
                 "cue over spring and bed": _rule_cue,
                 "rush over cadence": _rule_rush,
                 "tunnel over thrust": _rule_tunnel}


def _cue_overlaps(log):
    """13.16.5: slot 24 never live twice at once: a send on CUE_SLOT that starts before the one
    before it has run its length."""
    cues = [r for r in log if r[1] == "periodic" and r[2] == CUE_SLOT]
    return ["%s at %s ms started inside %s (%s ms for %s ms) on slot %d" % (b[9], b[0], a[9], a[0],
                                                                          a[6], CUE_SLOT)
            for a, b in zip(cues, cues[1:]) if b[0] < a[0] + a[6] - 1e-6]


def effects_check(scene, log):
    """The failure words of one scene's command log (plan 13.7): every send as EFFECT_SPEC (in a
    stack, no size over EFFECTS_SIZE), the alone scene's plays or the stack's rule, and (13.16.5)
    no two cues live at once on slot 24."""
    if scene.rule is None:
        return list(dict.fromkeys(_effects_alone(scene, log) + _cue_overlaps(log)))   # each once
    out = []
    for row in _sends(log):
        out += _send_words(row, False)
    return list(dict.fromkeys(out + EFFECTS_RULES[scene.rule](log, scene.name)
                              + _cue_overlaps(log)))


# -- the children --------------------------------------------------------------------------------

class _Lines:
    """A child's standard output read on a thread of its own: each line, stripped, with the time it
    was seen (REAL_CLOCK); (time, None) at its end. `get(timeout)` returns the next one or None."""

    def __init__(self, stream):
        self._q, self._stream = queue.Queue(), stream
        self._thread = threading.Thread(target=self._read, args=(stream,), daemon=True)
        self._thread.start()

    def close(self):
        """After the child's end: the thread's end (it reads to the end of the stream), the stream."""
        self._thread.join(5)
        try:
            self._stream.close()
        except OSError:
            pass

    def _read(self, stream):
        try:
            for line in iter(stream.readline, ""):
                self._q.put((REAL_CLOCK(), line.strip()))
        except (OSError, ValueError):
            pass
        self._q.put((REAL_CLOCK(), None))

    def get(self, timeout=None):
        try:
            return self._q.get(timeout=timeout) if timeout else self._q.get_nowait()
        except queue.Empty:
            return None


def _nth(n):
    return {1: "st", 2: "nd", 3: "rd"}.get(n if n < 20 else n % 10, "th")


def _reader_call(n, call, got, word, t0):
    """One call's record from the child's answer `got` ((time seen, line) or None) to the word
    given at `word`: the word's and the answer's times, the child's own (`t0_ms`, `t_open_ms` for
    an open, `t1_ms`, `ms`), its `read`, and `error`: the call's own words, or why there is no
    answer (`answer` then holds what came, if anything). Times are ms from the play's `t0`."""
    rec = {"n": n, "call": call, "word_ms": round((word - t0) * 1000.0, 1), "seen_ms": None,
           "t0_ms": None, "t1_ms": None, "ms": None, "error": None}
    who = "the reader's %d%s %s" % (n, _nth(n), call)
    if got is None:
        rec["error"] = "%s was not answered within %d s" % (who, READER_WAIT_S)
        return rec
    rec["seen_ms"] = round((got[0] - t0) * 1000.0, 1)
    if got[1] is None:
        rec["error"] = "the reader ended before answering its %d%s %s" % (n, _nth(n), call)
        return rec
    try:
        a = json.loads(got[1])
        if not (isinstance(a, dict) and a.get("call") == call):
            raise ValueError
        t_a, t_b = float(a["t0"]), float(a["t1"])
    except (ValueError, KeyError, TypeError):
        rec["answer"] = got[1][:200]
        rec["error"] = "%s was answered with %r" % (who, got[1][:80])
        return rec
    rec.update(t0_ms=round((t_a - t0) * 1000.0, 1), t1_ms=round((t_b - t0) * 1000.0, 1),
               ms=round((t_b - t_a) * 1000.0, 1))
    if a.get("t_open") is not None:
        rec["t_open_ms"] = round((float(a["t_open"]) - t0) * 1000.0, 1)
    if a.get("read") is not None:
        rec["read"] = a["read"]
    if a.get("error"):
        rec["error"] = "%s failed: %s" % (who, str(a["error"])[:200])
    return rec


def _reader_proof(trace, rest, axis, m, period, calls, lead_ms, stop_ms):
    """Bench step J6 (T762): does the torque reading keep its play through each reader call? From
    the record alone: `trace` ([t ms from the play's first send, x, y]), `rest` ({"x", "y"}, read
    just before the play), the play's size `m` % and `period` ms, `calls` (each with `word_ms` and
    `seen_ms`, the word given and the answer seen), `lead_ms` (the first word's time) and `stop_ms`
    (the end of the judged play). The play's onset (its first read over the floor) must leave the
    lead-in at least one window. The floor is a third of the command's own reading, as
    `_play_proof`'s; a gap is the time between two reads over it (from the play's onset to
    `stop_ms`). The amplitude is the largest |reading - rest| in a READER_WINDOW_S window, windows
    a half window apart; `before` is the median of the lead-in's. Each call's window runs from its
    word to READER_TAIL_S past its answer (to `stop_ms` when unanswered). Returns `onset_ms`,
    `floor`, `before`, `gap_limit_ms`, `longest_gap_ms`, per call `window_ms`, `gap_ms` and `amp`
    ([lowest, highest] window over `before`), and `failed`: the play not showing in the lead-in;
    per call a gap over the limit, a window under or over READER_AMP; and a gap over the limit
    outside every call's window."""
    from .moza import FULL_TORQUE
    k = 1 if axis == "x" else 2
    own = m / 100.0 * FULL_TORQUE
    floor = own / 3.0
    limit = READER_GAP_PERIODS * period
    w = READER_WINDOW_S * 1000.0
    dev = [(q[0], abs(q[k] - rest[axis])) for q in trace if 0 <= q[0] <= stop_ms]
    over = [t for t, v in dev if v > floor]
    out = {"onset_ms": over[0] if over and over[0] <= lead_ms - w else None, "floor": _r(floor),
           "before": None, "gap_limit_ms": limit, "longest_gap_ms": None, "calls": [],
           "failed": []}

    def windows(a, b):
        starts, t = [], a
        while t + w <= b:
            starts.append(t)
            t += w / 2.0
        if not starts or starts[-1] + w < b:
            starts.append(max(a, b - w))
        return [max((v for t2, v in dev if s <= t2 <= s + w), default=0.0) for s in starts]

    for c in calls:
        end = stop_ms if c.get("seen_ms") is None else min(c["seen_ms"] + READER_TAIL_S * 1000.0,
                                                          stop_ms)
        out["calls"].append({"window_ms": [c["word_ms"], round(end, 1)]})
    onset = out["onset_ms"]
    if onset is None:
        out["failed"].append("the play does not show in the torque reading before the first "
                             "reader call")
        return out
    lead = windows(onset, lead_ms)
    before = out["before"] = _r(_median(lead))
    if not before or before <= floor:
        out["failed"].append("the play does not show in the torque reading before the first "
                             "reader call")
        return out
    pts = [onset] + [t for t in over if t > onset] + [stop_ms]
    gaps = [(a, b) for a, b in zip(pts, pts[1:])]
    out["longest_gap_ms"] = round(max(b - a for a, b in gaps), 1)
    seen = set()
    for c, fig in zip(calls, out["calls"]):
        a, b = fig["window_ms"]
        mine = [(p, q) for p, q in gaps if q > a and p < b]
        seen.update(mine)
        fig["gap_ms"] = round(max((q - p for p, q in mine), default=0.0), 1)
        amps = [v / before for v in windows(a, b)]
        fig["amp"] = [round(min(amps), 2), round(max(amps), 2)]
        who = "reader %d's %s" % (c["n"], c["call"])
        if fig["gap_ms"] > limit:
            p, q = max(mine, key=lambda g: g[1] - g[0])
            out["failed"].append("%s: the play cut out for %s ms (from %s ms), over %d" % (
                who, fig["gap_ms"], round(p, 1), limit))
        if fig["amp"][0] < READER_AMP[0]:
            out["failed"].append("%s: the play fell to %s of its own before" % (who, fig["amp"][0]))
        if fig["amp"][1] > READER_AMP[1]:
            out["failed"].append("%s: the play rose to %s of its own before" % (who, fig["amp"][1]))
    for p, q in gaps:
        if (p, q) not in seen and q - p > limit:
            out["failed"].append("the play cut out for %s ms (from %s ms) outside the reader "
                                 "calls, over %d" % (round(q - p, 1), round(p, 1), limit))
    return out


def run_reader(fake, trace=None, inp=None, out=None):
    """`--child reader`: bench step J6's reader beside the playing bench (T762). It answers "ready"
    (nothing loaded yet), then takes words from `inp` (default: standard input), one a line: "open"
    makes a reader base and opens it, then reads what the probe reads (`_reader_reads`); "close"
    closes it; each is answered with one JSON line {"call", "t0", "t1" (REAL_CLOCK at the call's
    start and end), "error" (the words of what it raised, else null)}, an open also with "t_open"
    (the open's own end) and "read". "end", or the end of `inp`, ends it, the base closed first.
    A real reader is `moza.MozaBase(reader=True)`, the probe's and `tools/cockpit_preset.py`'s: it
    takes no hold and sends nothing. Under --fake a FakeBenchBase stands in, and each call is
    appended to `trace` as "<call> <t0> <t1>" (what a parent FakeBenchBase's `reader_cut` reads).
    Its answers go to `out` (default: this process's standard output, kept ours under quiet())."""
    if inp is None:
        inp = sys.stdin
    if out is None:
        out = os.fdopen(os.dup(1), "w", buffering=1)
    out.write("ready\n")
    out.flush()
    b = None
    try:
        while True:
            word = inp.readline()
            if not word or word.strip() == "end":
                break
            call = word.strip()
            if call not in ("open", "close"):
                continue
            answer = {"call": call, "error": None}
            answer["t0"] = REAL_CLOCK()
            try:
                if call == "open":
                    if b is not None:
                        b.close()
                    b = _reader_base(fake)
                    b.open()
                    answer["t_open"] = REAL_CLOCK()
                    answer["read"] = _reader_reads(b)
                else:
                    b, was = None, b
                    if was is not None:
                        was.close()
            except Exception as e:                  # the class and its words, as the probe's
                answer["error"] = "%s: %s" % (type(e).__name__, e)
            answer["t1"] = REAL_CLOCK()
            if fake and trace is not None:
                with open(str(trace), "a", encoding="utf-8") as f:
                    f.write("%s %.6f %.6f\n" % (call, answer["t0"], answer["t1"]))
            out.write(json.dumps(answer, default=str) + "\n")
            out.flush()
    finally:
        if b is not None:
            try:
                b.close()
            except Exception:
                pass
    return EXIT_OK


def _reader_base(fake):
    """The reader's base: under --fake a FakeBenchBase on REAL_CLOCK; else `moza.MozaBase(reader=
    True)`, as `probe.py` and `tools/cockpit_preset.py` make it (no hold; it sends nothing)."""
    if fake:
        return FakeBenchBase(REAL_CLOCK)
    from .moza import MozaBase
    return MozaBase(reader=True)


def _reader_reads(b):
    """What the probe reads of an open base beyond `info()` (`probe._read_base`): the SDK's version,
    its device list and the base's parameter list, here as their counts; every one a read. A stand-in
    with no `sdk` gives `info()` alone."""
    out = {"info": b.info()}
    sdk = getattr(b, "sdk", None)
    if sdk is not None:
        out.update(sdk_version=sdk.version(), devices=len(sdk.devices()),
                   parameters=len(sdk.parameters(b.handle)))
    return out


def run_child(what, fake, lock=None, trace=None, expect=None, out=None):
    """`--child push|hold|open`: hold the base for the parent (push: a constant push on y at the
    home share of the `expect` file's scale record, re-sent every REFRESH_S with MAX_LIFE_MS, as
    the service re-sends; plan 4.10 Z11). A child that sends force (push) or holds the base for one
    (hold) first checks the gate against the result file `expect` names, with the base's info()
    now, and answers "refused" otherwise (also when that record gives no home share). Its answers
    go to `out` (default: this process's standard output, kept ours under quiet()).

    The machine's hold (plan 13.18 L6, L7; R81): a real `hold` or `push` child opens a sending
    `BenchBase`, which takes the hold before anything loads; another holder is "locked" and exit
    EXIT_LOCKED (`base.BaseHeld`, caught before the plain BaseUnavailable it subclasses). A real
    `open` child is a reader (`BenchBase(reader=True)`): it takes no hold, so its "opened" or
    "unavailable" is the SDK's own answer to a second program. Under --fake a `hold` or `push` child
    takes the real `hold` on the `lock` file (`--lock`) before its base opens and keeps it until it
    ends ("locked" and EXIT_LOCKED on `hold.Held`); with no `lock` it takes none; `open` takes
    nothing and answers "opened"."""
    if out is None:
        out = os.fdopen(os.dup(1), "w", buffering=1)
    taken = None
    if fake and what != "open" and lock is not None:
        try:
            taken = hold.take("bench", Path(lock))
        except hold.Held:
            out.write("locked\n")
            return EXIT_LOCKED
        except hold.Unusable:
            out.write("unavailable\n")
            return EXIT_FAIL
    b = FakeBenchBase(REAL_CLOCK, trace=trace) if fake else _real_base(reader=what == "open")
    try:
        b.open()
    except base.BaseHeld:
        if taken is not None:
            taken.release()
        out.write("locked\n")
        return EXIT_LOCKED
    except base.BaseUnavailable:
        if taken is not None:
            taken.release()
        out.write("unavailable\n")
        return EXIT_FAIL
    try:
        if what == "open":
            out.write("opened\n")
            return EXIT_OK
        why = "no result file named" if expect is None else _expected(expect, fake, b.info())
        pct = None
        if why is None and what == "push":
            step = json.loads(Path(expect).read_text(encoding="utf-8"))["steps"]["scale"]
            share = home_share([v for v in step.get("values") or []
                                if isinstance(v, dict) and v.get("axis") == "y"])
            if share is None:
                why = "no home share"
            else:
                try:
                    pct = push_size(at(share))
                except BenchStop:
                    why = "above the hands-off limit"
        if why is not None:
            out.write("refused\n")
            return EXIT_GATE
        if what == "push":
            b.constant(SLOT_B, "y", pct, limits.MAX_LIFE_MS)
        out.write("ready\n")
        while True:                                     # until the parent kills this process
            time.sleep(limits.REFRESH_S)
            if what == "push":
                b.constant(SLOT_B, "y", pct, limits.MAX_LIFE_MS)
    finally:
        try:
            b.close()
        finally:
            if taken is not None:               # after the base, as MozaBase gives its hold back
                taken.release()


def _expected(path, fake, info):
    try:
        r = json.loads(Path(path).read_text(encoding="utf-8"))
        step = r["steps"]["scale"]
    except (OSError, ValueError, KeyError, TypeError):
        return "no scale step in the result file"
    if r.get("fake") is not fake or not isinstance(step, dict):
        return "the result file is of the other kind" if r.get("fake") is not fake \
            else "no scale step in the result file"
    return gate_word(step, info)


def _holder_words(note):
    """(what, pid) from the hold's note for the refusal's line, each "?" when missing or not a
    short lower-case word and a whole number (the note is another process's file, never trusted;
    the same rule as moza's refusal)."""
    note = note if isinstance(note, dict) else {}
    what, pid = note.get("what"), note.get("pid")
    if not (isinstance(what, str) and 0 < len(what) <= 16 and what.isascii() and what.isalpha()
            and what.islower()):
        what = "?"
    if not (isinstance(pid, int) and not isinstance(pid, bool) and 0 < pid < 1 << 32):
        pid = "?"
    return what, pid


def _real_base(reader=False):
    """The real base: a sending BenchBase, which takes the machine's hold at its open, or with
    `reader` one that takes none and sends nothing (the `open` child, plan 13.18 L6)."""
    from .moza import BenchBase
    return BenchBase(reader=reader)


def judge(path, say=print):
    """Plan 13.17.4 V7 (R76): `bench --judge FILE`. No device, no gate, nothing written: every row of
    `periodic` and `bursts` in the result file that has a `trace` is judged again from the row alone
    (`trace`, `rest`, `axis`, `bench_size`, `period_ms`, `duration_ms`, the stick's `mean_pct`, and
    since plan 13.20 its `stick` list for rule 3's words, BR2) by `_play_proof`, the function the
    live step calls; a burst's `tries` over 1 gives its "(n plays)" (`_tries_words`, BR3). A line a play, then "judge: ok" (exit 0) or
    "judge: FAILED, n plays" (exit 1); exit 2 for a file that cannot be read, a row with a trace
    that cannot be judged, or a file whose rows hold no trace and that has no `spring` step to read.
    After the plays, a `spring` step with rows is read again (`judge_spring`, plan 13.18.5, R82),
    which never changes the exit code; with no play and a spring read, exit 0. Then a `grip` step
    (`judge_grip`), a `coef` step (`judge_coef`) and an `offset` step (`judge_offset`), plan
    13.22.7, 13.22.8 (R119) and 13.23.6 (R136), likewise never the plays' exit code; with no play, 0
    when each is read and 2 when one cannot be."""
    try:
        steps = json.loads(Path(path).read_text(encoding="utf-8"))["steps"]
        if not isinstance(steps, dict):
            raise TypeError("steps")
    except (OSError, ValueError, KeyError, TypeError) as e:
        say("judge: cannot read %s (%s)" % (path, type(e).__name__))
        return EXIT_USAGE
    plays = failed = 0
    for step, min_flips, noun in (("periodic", PERIODIC_FLIPS, "play"),
                                  ("bursts", BURST_FLIPS, "burst")):
        rows = steps.get(step).get("rows") if isinstance(steps.get(step), dict) else None
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or not row.get("trace"):
                continue
            try:
                proof = _play_proof(row["trace"], row["rest"], row["axis"], row["bench_size"],
                                    row["period_ms"], row["duration_ms"], min_flips,
                                    row.get("name"), noun, row.get("mean_pct"),
                                    stick=row.get("stick"))
            except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as e:
                say("judge: %s, %s cannot be judged (%s)" % (step, row.get("name"),
                                                             type(e).__name__))
                return EXIT_USAGE
            words = _tries_words(proof["failed"], row.get("tries"))      # plan 13.20 BR3 (R99)
            plays += 1
            failed += bool(words)
            say("%s, %s: %s" % (step, row.get("name"), "; ".join(words) or "ok"))
    if plays:
        say("judge: FAILED, %d plays" % failed if failed else "judge: ok")
    spring = steps.get("spring")
    spring_rows = spring.get("rows") if isinstance(spring, dict) else None
    spring_judged = bool(spring_rows) and isinstance(spring_rows, list) and \
        judge_spring(spring_rows, say, failed=_stored_failure(spring))
    grip = steps.get("grip")            # plan 13.22.7 (R119): read again, never the plays' exit code
    grip_judged = judge_grip(grip, say) if "grip" in steps else None
    coef = steps.get("coef")            # plan 13.22.8 (R119): read again, the same way
    coef_judged = judge_coef(coef, say) if "coef" in steps else None
    offset = steps.get("offset")        # plan 13.23.6 (R136): read again, the same way
    offset_judged = judge_offset(offset, say) if "offset" in steps else None
    if not plays:
        judged = [j for j in (grip_judged, coef_judged, offset_judged) if j is not None]
        if judged:          # a file judged for its grip, coef or offset: 0 when read, 2 when not
            return EXIT_OK if all(judged) else EXIT_USAGE
        if spring_judged:               # plan 13.18.5: a file judged for its spring alone
            return EXIT_OK
        say("judge: no row of periodic or bursts in %s holds a trace" % Path(path).name)
        return EXIT_USAGE
    return EXIT_FAIL if failed else EXIT_OK


def _judge_word(v):
    return "-" if v is None else str(v)


def _stored_failure(step):
    """A stored step's `failed` texts (ruling T831, BL5): a non-empty list, each as text, else []."""
    f = step.get("failed") if isinstance(step, dict) else None
    return [str(x) for x in f] if isinstance(f, list) and f else []


def judge_spring(rows, say=print, failed=None):
    """Plan 13.18.5 (R82): a stored `spring` step read again from its rows' `d` values by
    `spring_read`, the live step's own function; a line an axis (its foot, T under each push by
    saturation, ">=" for an "at least", the clips, the levels, the slope and the baselines' slope),
    then "spring: found <word>, why <word>" (why "" printed as ""), or, for a step whose stored
    `failed` (`failed`, judge's `_stored_failure`) is not empty, "spring: failed (<its texts joined
    by "; ">)" in its place (ruling T831, BL5: a word read from a failed step's finished rows is one
    the live step never gave). Prints only; True when read,
    False (and one line) when the rows cannot be read. It never decides judge's exit code but for
    a file with no play (judged for the spring alone)."""
    try:
        rows = [dict(r) for r in rows]
        r = spring_read(rows)
        for axis in ("y", "x"):
            springs = [q for q in rows if q.get("axis") == axis and q.get("run") == "spring"
                       and q.get("d") is not None]
            if not springs and r["foot"].get(axis) is None:
                continue
            raws = sorted({q["raw"] for q in springs})
            parts = ["foot %s" % ("-" if r["foot"].get(axis) is None
                                  else "(%s, %s)" % tuple(r["foot"][axis])),
                     "raw %s" % " ".join(str(x) for x in raws)]
            for push in sorted({q["push"] for q in springs}, reverse=True):
                at = {q["raw"]: q for q in springs if q["push"] == push}
                parts.append("T under %s %%: %s" % (push, " ".join(
                    _judge_word(at[x]["T"]) if at[x]["T"] is not None or at[x]["T_at_least"] is None
                    else ">=%s" % at[x]["T_at_least"] for x in raws if x in at)))
                if "clip" in next(iter(at.values())):
                    parts.append("clip %s" % " ".join(_judge_word(at[x].get("clip"))
                                                      for x in raws if x in at))
            lv = [q for q in r["levels"] if q["axis"] == axis]
            parts.append("levels %s" % (", ".join("raw %s %s (unit %s, band %s)" % (
                q["raw"], q["level"], q["unit"], _judge_word(q.get("band"))) for q in lv)
                if lv else "none"))
            parts.append("slope %s, base slope %s" % (_judge_word(r["slopes"].get(axis)),
                                                      _judge_word(r["base_slope"].get(axis))))
            say("spring, %s: %s" % (axis, "; ".join(parts)))
    except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError) as e:
        say("spring: cannot be judged (%s)" % type(e).__name__)
        return False
    if failed:
        say("spring: failed (%s)" % "; ".join(failed))
    else:
        say("spring: found %s, why %s" % (r["found"], r["why"] or '""'))
    return True


def coef_read(rows):
    """Plan 13.22.8 step 3 (R121), from the rows alone (`axis`, `run`, `push`, `coefficient`, `d`):
    the live `coef` step and `bench --judge` both call it. On each axis every spring row gets `T`
    (`d` at least SPRING_NEAR) or `T_at_least` (nearer) on the baselines' line from its foot, as
    `spring_read` gives them (`_spring_curve`, `_equivalent_push`; both None with no line).
    `slopes[axis][str(raw)]` is T / d under the axis's larger push (percent of torque per percent of
    travel, three decimals; a raw coefficient with no T there has none); `ratio_20[axis]` and
    `ratio_32[axis]` are the slopes at COEF_RAWS[1] and COEF_RAWS[2] over the one at COEF_RAWS[0]
    (two decimals; None when either is missing or the first is not above 0). `word`: "linear" when
    ratio_32 >= COEF_LINEAR[1] and ratio_20 >= COEF_LINEAR[0] on both axes (a straight line gives
    3.28 and 2.0), "clamped" when both ratios are at most COEF_CLAMPED on both axes, else "not
    clear". The rows' T are set in place; nothing else is read or written."""
    slopes, ratio_20, ratio_32 = {}, {}, {}
    first, mid, top = (str(c) for c in COEF_RAWS)
    for axis in ("y", "x"):
        mine = [r for r in rows if r.get("axis") == axis]
        base_d = {r["push"]: r["d"] for r in mine if r.get("run") == "baseline"
                  and r.get("d") is not None}
        curve = _spring_curve(base_d)
        springs = [r for r in mine if r.get("run") == "spring" and r.get("d") is not None]
        for r in springs:
            r["T"] = r["T_at_least"] = None
            eq = _equivalent_push(curve, max(r["d"], SPRING_NEAR))
            if eq is not None:
                r["T" if r["d"] >= SPRING_NEAR else "T_at_least"] = round(r["push"] - eq, 3)
        larger = max((r["push"] for r in springs), default=None)
        s = slopes[axis] = {str(int(r["coefficient"])): round(r["T"] / r["d"], 3) for r in springs
                            if r["push"] == larger and r["T"] is not None}
        ok = s.get(first) is not None and s[first] > 0
        ratio_20[axis] = round(s[mid] / s[first], 2) if ok and mid in s else None
        ratio_32[axis] = round(s[top] / s[first], 2) if ok and top in s else None
    known = [(ratio_20[a], ratio_32[a]) for a in ("y", "x")
             if ratio_20[a] is not None and ratio_32[a] is not None]
    word = "not clear"
    if len(known) == 2:
        if all(r32 >= COEF_LINEAR[1] and r20 >= COEF_LINEAR[0] for r20, r32 in known):
            word = "linear"
        elif all(max(r20, r32) <= COEF_CLAMPED for r20, r32 in known):
            word = "clamped"
    return {"slopes": slopes, "ratio_20": ratio_20, "ratio_32": ratio_32, "word": word}


def judge_coef(step, say=print):
    """Plan 13.22.8 (R119): a stored `coef` step read again from its rows by `coef_read`, the live
    step's own function: a line an axis with a row (the three slopes, the two ratios, each rest
    proof's larger peak to peak), then "coef: <word>", or, for a step whose stored `failed` is not
    empty, "coef: failed (<its texts joined by "; ">)" in its place (ruling T831, BL5). Prints only;
    True when read, False (and one line) when the rows cannot be read. It never decides judge's exit
    code but for a file with no play."""
    try:
        rows = [dict(r) for r in step["rows"]]
        r = coef_read(rows)
        lines = []
        for axis in ("y", "x"):
            if not any(q.get("axis") == axis for q in rows):
                continue
            s = r["slopes"][axis]
            rests = [q for q in rows if q.get("axis") == axis and q.get("run") == "rest"]
            lines.append("coef, %s: slope %s; ratio %s at raw %d, %s at raw %d; rest %s" % (
                axis, ", ".join("%s at raw %d" % (_judge_word(s.get(str(c))), c)
                                for c in COEF_RAWS),
                _judge_word(r["ratio_20"][axis]), COEF_RAWS[1],
                _judge_word(r["ratio_32"][axis]), COEF_RAWS[2],
                ", ".join("%s at raw %d%s" % (_judge_word(max(q["pp_pct"].values())),
                                              q["coefficient"], "" if q["rested"] else " (moved)")
                          for q in rests) or "none"))
        failed = _stored_failure(step)
        lines.append("coef: failed (%s)" % "; ".join(failed) if failed else "coef: %s" % r["word"])
    except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError, IndexError) as e:
        say("coef: cannot be judged (%s)" % type(e).__name__)
        return False
    for line in lines:
        say(line)
    return True


GRIP_SIZING_AT = (5, 10, 25, 40)        # percent of travel: plan 13.22.9's sizing line


def _f(v, fmt="%.1f"):
    return "-" if v is None else fmt % v


def _grip_judge_line(a, r):
    """Plan 13.22.7's first line for one direction."""
    b = r["B_pct"]
    parts = ["held at %s, the base %s -> %s %% (noise %s)" % (
        _f(a.get("d_hold")), _f(b[0] if b else None), _f(b[1] if len(b) > 1 else None),
        _f(r["noise_pct"], "%.2f"))]
    levels = list(zip(a.get("levels") or [], r["T"]))
    for phase, name in (("A", "A c"), ("C", "C raw"), ("B", "B raw")):
        rows = [(lv, t) for lv, t in levels if lv["phase"] == phase]
        if not rows:
            continue
        text = "%s %s: T %s" % (name, " ".join("%g" % (lv["c"] if phase == "A" else lv["raw_s"])
                                               for lv, _ in rows), " ".join(_f(t) for _, t in rows))
        if phase == "A":
            text += ", end %s, %s" % (a.get("a_end"), "plateau" if a.get("plateau") else "no plateau")
        elif phase == "C":
            text += ", end %s" % a.get("c_end")
        parts.append(text)
    units = r["units"]
    parts.append("on the line %d%s" % (r["on_line"], ", units %d to %d (%s)" % (
        round(min(units), -2), round(max(units), -2), r["found"] or "-") if units else ""))
    parts.append("slope at 100 %s" % _f(r["slope_at_100"], "%.2f"))
    fp = r["full_pull"]
    parts.append("full pull %s" % ("-" if fp is None else "%.1f at raw %d (%s)" % (
        fp["T"], fp["raw_s"], fp["by"])))
    parts.append("life %s" % ("-" if r["life"] is None else "%s ms %s" % (r["life_ms"], r["life"])))
    return "grip, %s: %s" % (a["axis"], "; ".join(parts))


def _grip_sizing_line(a, r):
    """Plan 13.22.9's line for one direction: the base's own pull at GRIP_SIZING_AT, the spring's
    at full load (coefficient 100) and at the field's top coefficient, and the gain of each."""
    from .moza import BENCH_COEFFICIENT_CEILING
    at = {row[0]: row[1] for row in r["base"]}
    slope = r["slope_at_100"]

    def pulls(times):
        vals = [None if slope is None else min(times * slope * d, limits.SPRING_CAP_PCT)
                for d in GRIP_SIZING_AT]
        gains = [None if v is None or not at.get(float(d)) else v * 100.0 / at[float(d)]
                 for v, d in zip(vals, GRIP_SIZING_AT)]
        return "%s (%s %% more)" % (" ".join(_f(v) for v in vals),
                                    " ".join(_f(g, "%.0f") for g in gains))
    return "grip, %s: the base at %s %% of travel %s; the spring at full load %s; at raw %d %s" % (
        a["axis"], " ".join(str(d) for d in GRIP_SIZING_AT),
        " ".join(_f(at.get(float(d))) for d in GRIP_SIZING_AT), pulls(1.0),
        BENCH_COEFFICIENT_CEILING, pulls(BENCH_COEFFICIENT_CEILING / 10000.0))


def judge_grip(step, say=print):
    """Plan 13.22.7 (R119): a stored `grip` step read again by `grip_read` and printed: a line a
    direction, the step's line, then the sizing line of plan 13.22.9 a direction. Prints only; True
    when read, False (and one line) when the record cannot be read."""
    try:
        r = grip_read(step)
        axes = step.get("axes") or []
        lines = [_grip_judge_line(a, r["read"][a["axis"]]) for a in axes]
        lines.append('grip: found %s, why "%s", %s, unit %s, largest saturation sent raw %s' % (
            r["found"], r["why"], "passed" if r["passed"] else
            "not passed (%s)%s" % ("; ".join(r["failed"]), ", void" if r["void"] else ""),
            _f(r["unit"], "%d"), _f(r["sat_raw_max"], "%d")))
        lines += [_grip_sizing_line(a, r["read"][a["axis"]]) for a in axes]
    except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError, IndexError) as e:
        say("grip: cannot be judged (%s)" % type(e).__name__)
        return False
    for line in lines:
        say(line)
    return True


def _offset_judge_line(s, r, center_raw):
    """Plan 13.23.6's line for one side; a side not played (LG6, `skipped`) says so."""
    if s.get("skipped"):
        return "offset, %s, center %+d: not played: the other side of this axis showed nothing" % (
            s["axis"], s["side"] * center_raw)

    def t_word(lv, t):
        return "-" if t is None or t < OFFSET_RESOLVED_PCT else "%.1f" % t
    levels = list(zip(s.get("levels") or [], r["T"]))
    parts = []
    for phase, name in (("A", "A raw_c"), ("C", "C raw"), ("K", "K raw_c"), ("B", "B raw")):
        rows = [(lv, t) for lv, t in levels if lv["phase"] == phase]
        if not rows:
            continue
        text = "%s %s: T %s" % (name, " ".join("%d" % (lv["raw_c"] if phase in ("A", "K")
                                                       else lv["raw_s"])
                                               for lv, _ in rows),
                                " ".join(t_word(lv, t) for lv, t in rows))
        if phase == "A":
            text += ", end %s, %s" % (s.get("a_end"), "plateau" if s.get("plateau") else "no plateau")
        elif phase == "C":
            text += ", end %s" % s.get("c_end")
        elif phase == "K":
            text += ", at raw %d" % rows[0][0]["raw_s"]
        parts.append(text)
    units = r["units"]
    parts.append("on the line %d%s" % (r["on_line"], ", units %d to %d (%s)" % (
        round(min(units), -2), round(max(units), -2), r["found"] or "-") if units else ""))
    if r["split"]:
        parts.append("split at raw %s" % " ".join("%d" % v for v in r["split"]))
    parts.append("ask at raw 10000 %s" % _f(r["ask_per_c"]))
    parts.append("life %s" % ("-" if r["life"] is None else r["life"] if r["life_delta"] is None
                              else "%+d ms %s" % (r["life_delta"], r["life"])))
    if r.get("by_reading") is not None:     # LG13 c (plan 13.23.17)
        parts.append("life by the reading %s" % (r["by_reading"] if r["step_delta"] is None
                                                 else "%+d ms %s" % (r["step_delta"], r["by_reading"])))
    if r["why"] not in ("", "no clip", "disagree", "outside"):
        parts.append("why %s" % r["why"])
    return "offset, %s, center %+d: acted toward %s, %s" % (
        s["axis"], s["side"] * center_raw, {1: "+", -1: "-"}.get(r["dir"], "?"), "; ".join(parts))


def _offset_late_line(late):
    """R138's line: the play whose window the stick left behind, and where and how far it went."""
    p = late.get("play") or {}
    what = " ".join(str(v) for v in (
        p.get("kind"), "%s%s" % (p.get("axis", "?"), "%+d" % p["side"] if "side" in p else ""),
        "dir %+d" % p["dir"] if "dir" in p else None, "phase %s" % p["phase"] if "phase" in p else None,
        "raw_c %d" % p["raw_c"] if "raw_c" in p else None,
        "raw_s %d" % p["raw_s"] if "raw_s" in p else None,
        "push %s" % p["push"] if "push" in p else None) if v is not None)
    words = {"baseline": "its onset not in the onset window",
             "window": "a force in its window with no clean onset",
             "before": "the reading or the stick not quiet before its send, nothing sent",
             "echo": "a force in a null play after phase A",
             "missing": "a play that had to show was not cleanly sighted"}
    before = {"moving": "the reading did not come to rest before its send, nothing sent",   # LG8
              "level": "the reading rests outside the base's own band before its send, nothing sent",
              "stick": "the stick not at rest before its send, nothing sent"}
    if late.get("where") in words:      # plan 13.23.14's cases (LG3 to LG5)
        figures = ", ".join("%s %s" % (k, late[k]) for k in (
            "T_on", "T_late", "on_pct", "onset_ms", "peak_pct", "quiet_pct", "quiet_far_pct",
            "quiet_ms") if late.get(k) is not None)
        said = before.get(late.get("quiet_why")) if late["where"] == "before" else None
        return "offset: late, %s: %s%s" % (what, said or words[late["where"]],
                                           "; %s" % figures if figures else "")
    return ("offset: late, %s: the stick %s %% of travel out %s ms after its send, %s; its peak in "
            "the window %s %%, the line %s %%" % (
                what, _f(late.get("far_pct"), "%.2f"), _f(late.get("ms"), "%d"),
                {"return": "in its return"}.get(late.get("where"), "after its return"),
                _f(late.get("peak_pct"), "%.2f"), _f(late.get("line_pct"), "%.2f")))


def judge_offset(step, say=print):
    """Plan 13.23.6 (R136): a stored `offset` step read again by `offset_read` and printed: a line a
    side, R138's line when the step ended "late" (`_offset_late_line`), then the step's line.
    Prints only; True when read, False (and one line) when the record cannot be read."""
    try:
        r = offset_read(step)
        center_raw = step.get("center_raw", OFFSET_CENTER_RAW)
        lines = [_offset_judge_line(s, r["read"]["%s%+d" % (s["axis"], s["side"])], center_raw)
                 for s in step.get("sides") or []]
        if step.get("late"):
            lines.append(_offset_late_line(step["late"]))
        for s in step.get("sides") or []:       # LG7 (plan 13.23.15): the level read over its line
            if s.get("over"):
                o = s["over"]
                lines.append("offset: over, %s%+d raw_c %d raw_s %d: read %.2f %% against a "
                             "prediction of %.2f, at most %.2f; the spring does not grow as a line"
                             % (s["axis"], s["side"], o["raw_c"], o["raw_s"], o["live"], o["pred"],
                                o["limit"]))
        lines.append('offset: found %s, why "%s", %s, unit %s, largest saturation on the line raw %s'
                     % (r["found"], r["why"], "passed" if r["passed"] else
                        "not passed (%s)%s" % ("; ".join(r["failed"]), ", void" if r["void"] else ""),
                        _f(r["unit"], "%d"), _f(r["sat_raw_max"], "%d")))
    except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError, IndexError) as e:
        say("offset: cannot be judged (%s)" % type(e).__name__)
        return False
    for line in lines:
        say(line)
    return True


# -- the command ---------------------------------------------------------------------------------

def register(subparsers):
    p = subparsers.add_parser("bench", help="the hands-off bench runs")
    p.add_argument("--step", choices=STEPS + EXTRA_STEPS)
    p.add_argument("--from", dest="from_step", choices=STEPS[1:],
                   help="run this step and every later one, under the gate, without scale")
    p.add_argument("--fake", action="store_true", help="FakeBase and a simulated stick (tests)")
    p.add_argument("--judge", metavar="FILE", help="judge the plays of a result file again, from "
                   "its rows alone: no device, no gate, nothing written (plan 13.17.4 V7)")
    p.add_argument("--out", help="the results file (default ffb/data/bench/bench-<stamp>.json)")
    p.add_argument("--child", choices=("push", "hold", "open", "reader"),
                   help="(internal) hold the base, or read it beside the bench (reader)")
    p.add_argument("--expect", help="(internal) the result file whose scale step opens the gate")
    p.add_argument("--lock", help="(internal, --fake) the hold file the fake children take")
    p.add_argument("--trace", help="(internal, --fake) the child's effects' ends")
    p.add_argument("--fake-unit", type=int, default=32767,
                   help="(--fake, --step offset) the fake spring's saturation unit (plan 13.23)")
    p.set_defaults(func=cmd_bench)


def cmd_bench(args):
    if getattr(args, "judge", None):
        if args.child or args.step or getattr(args, "from_step", None):
            print("bench: --judge goes alone")
            return EXIT_USAGE
        return judge(args.judge)
    if args.child == "reader":
        return run_reader(args.fake, args.trace)
    if args.child:
        return run_child(args.child, args.fake, args.lock, args.trace,
                         getattr(args, "expect", None))
    from_step = getattr(args, "from_step", None)
    if args.step and from_step:
        print("bench: --step and --from do not go together")
        return EXIT_USAGE
    if not args.fake:
        missing = scales_missing()
        if missing:
            print("bench: refused, a full scale is not set: %s (plan section 4.5 sets each; "
                  "ffb/BENCH.md quotes the sources)." % ", ".join(missing))
            return EXIT_SCALE
        from .probe import GAME_PROCESS, process_names
        if GAME_PROCESS in process_names():
            print("bench: refused, the game is running")
            return EXIT_FAIL
        if hold.held():                         # plan 13.18 L6 (R81): before anything is loaded
            print("bench: refused, another scffb program holds the base (%s, pid %s)"
                  % _holder_words(hold.note()))
            return EXIT_LOCKED
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = Path(args.out) if args.out else DATA / ("bench-%s.json" % stamp)
    steps = (args.step,) if args.step else \
        STEPS[STEPS.index(from_step):] if from_step else STEPS          # plan 4.10 Z12, R54
    say_out = os.fdopen(os.dup(1), "w", buffering=1)    # stdout stays ours under the SDK's quiet()
    if args.fake:
        real_time = steps[0] in REAL_TIME_STEPS and len(steps) == 1
        clock = SimClock()
        clock_fn, sleep = (REAL_CLOCK, time.sleep) if real_time else (clock, clock.sleep)
        trace = out.with_suffix(".trace")
        holder = {}

        def make():
            holder["b"] = holder.get("fit", lambda b: b)(FakeBenchBase(clock_fn))
            stick.fake = holder["b"]
            return holder["b"]
        stick = SimStick(clock_fn, trace=trace if real_time else None)
        bench = Bench(make, stick, clock_fn, sleep, out, fake=True,
                      say=lambda s: say_out.write(s + "\n"), realtime=real_time)
    else:
        stick = HidStick()
        bench = Bench(_real_base, stick, REAL_CLOCK, time.sleep, out,
                      say=lambda s: say_out.write(s + "\n"))
    if "grip" in steps:                 # plan 13.22.6: the user's console; a sound in a real run
        bench.console = GripConsole(stream=say_out, beep=None if args.fake else _beep)
        if args.fake:                   # a clean hold in each direction (FakeHand's default)
            holder["fit"] = fake_grip(bench, stick)[1]
    if "coef" in steps and args.fake:   # plan 13.22.8: the fake's spring at H3's slopes
        stick.spring_k = COEF_FAKE_K
    if "offset" in steps and args.fake:     # plan 13.23: the fake's spring takes a moved center
        unit = getattr(args, "fake_unit", None) or 32767

        def fit_offset(b):
            b.offset = OffsetSpring(unit=unit)
            # plan 13.23.16 (the lead's ruling on T801): a read costs the base's own time, as in
            # grip; at no cost the quiet run is ~13 reads whose median (LG8 d) errs by up to the
            # fake's +-0.06 % noise, and a null play then reads "noisy"
            b.read_s = GRIP_FAKE_READ_S
            return b
        holder["fit"] = fit_offset
    try:
        code = bench.run(steps)
    finally:
        if hasattr(stick, "close"):
            stick.close()
    if "grip" not in steps or code == EXIT_GATE:        # a grip run: the record says it (13.22.6)
        say_out.write("bench: %s, results in %s\n" % ({EXIT_OK: "done", EXIT_GATE: "refused"}.get(
            code, "stopped"), out.name))
    return code
