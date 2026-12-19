# `ffb/` - working notes for Claude

The AB6 force-feedback service, `scffb`: a Python process of its own, beside the dashboard, that
reads the game's telemetry stream (through the dashboard's reader, by import) and the rig's HID
state, and adds short-lived effects to the AB6 base through MOZA's Flight SDK. The base's own Spring
stays the centering; a dead service leaves the stick as it is without one. The human guide is
[`README.md`](README.md). The plan, with every requirement (R1 to R82) and the reasons, is
`.claude/scbot/notes/T693/PLAN.md` (git-ignored; its header lists each amendment and the lead's
rulings); the bench's units, steps and results are [`BENCH.md`](BENCH.md). The dashboard's side (the
band's `FFB` row, the settings part and its window, `POST /api/ffb`) is in
[`../dashboard/CLAUDE.md`](../dashboard/CLAUDE.md), "Force feedback".

Labels as everywhere here: `[seen]` read on this PC (with the date), `[told]` the user's word (as
relayed by the lead), `[ref]` a source named, `[verify]` reasoning or open.

## Where it stands (2026-12-14, about 12:20 AM, `main` at `77ee01e`; the ceilings of 4:25 PM, T823, and 5:45 PM, T828)

- **The ceiling is 40 % and every effect 30 % since about 5:45 PM on Dec 14 (task T828); `scale`
  passed at 40 % at 6:32 PM (`ffb/data/bench/bench-20261214-183200.json`: `found` 32767, E y 33,071
  x 28,299, periods 101.5 / 100.7 ms) `[seen]`, and its record is `moza.UNITS_CONFIRMED`.** After
  the user raised Adaptive Centering to 40 / 20 (about 7:12 PM), `scale` failed at 7:13 PM ("E 25226
  on x, under 26000", `bench-20261214-191335.json`) `[seen]`: the bench is closed until a ruling
  (T836) and a pass; the service still plays (its gate is `UNITS_CONFIRMED` alone) `[seen]`.
  Since ruling T836 (task T839, reviewed by T844; run on the base on Dec 15 at 7:26 AM, at Adaptive
  Centering 60 / 30, passed) `scale` judges `found` by the fast squares' line `E_fast`, records the
  40 Hz line `E` and only notes it when under 26,000, and reads each period square's period by a
  least-squares fit (`_fit_period`, `fit_r2`), keeping the flip count as `flips_ms` (BENCH.md, "The
  steps"). **Since ruling T846 (task T847, Dec 15; built on the fakes, not reviewed) R44 has four
  parts:** U, the median E of the three lowest values' fast squares (`E_unit`, which the base's
  own centering has not reached) under 26,000; T, `E_fast` under 26,000, its words carrying
  `E_unit`; V, one fast square over 1.4 times its value, judged after `top` (`row_max` records the
  largest); B, `E_unit` or `E_fast` not read, with no fall back to the 40 Hz line. Any of them gives
  `found` "not known"; a passed step has "32767" or "weaker", and `gate_word` opens on no other.
  The 7:26 AM record judged again by the four parts passes (BENCH.md's top note).
  The user's words `[told, through the lead]`: "lets change "hard" ceiling percent to be 40% and the
  "soft" ceiling percent to be 30% across the board": `limits.HARD_CAP_PCT` 40.0 with
  `moza.RAW_CEILING` 13,107 (40 % of 32767 is 13,106.8); `effects.SIZE_PCT` 30.0 (raw 9,830), one size
  for all, and the flight reader's copy (`flight.SIZE_PCT`); `moza.UNITS_CONFIRMED` the 40 % record
  (the 50 % record of 5:17 PM no longer matched). **The spring stays:** "i think the spring main setting should stay
  constant i enjoy the auto centering feel when i let go of the stick and i also like the resistance
  and desire of the stick to want to spring back to center ... i dont mind that resistance and desire
  for stick to be centered to be strong". That centering is the base's own Spring (MOZA Cockpit's
  preset, 75), which the service never writes; our `stiffness` cap `limits.SPRING_CAP_PCT` stays
  16.67 % (raw 5,461, `SATURATION_CEILING` unchanged), the lead's reading. It is under the 40 % cap but
  now takes 16.67 of it: on an axis where it is live at full, the other effects share the 23.33 % left
  (a size of 30 plays there at 23.33). The bench keeps its own sizes (the lead's rulings A and A2,
  Dec 14, about 5:50 PM): the `effects` step's master stays 15, so it sends every size at 4.5 (7.0
  before), the spring at 2.5 and the coefficient at 15 as before, no new raw, and its own governor
  cap `EFFECTS_CAP` goes from 7.5 to 5.0 so that every stack stops what it stopped before
  (`HANDS_OFF_PCT` stays 7.5); `scale`'s ladder of shares now lands on 1.6 to 40 % of torque.
- **The ceiling was 50 % from about 4:25 PM on Dec 14 (task T823), and `scale` passed there at 5:17 PM
  (`bench-20261214-171719.json`, found 32767); the service played at it until T828.** After their first flight with every effect and `stiffness` the user found
  it "super intense ... it was making my desk shake too much" and chose a top of 50 %, every effect
  scaled by two thirds with the same balance (their pick, "Scale all by 2/3") `[told, through the
  lead]`: `limits.HARD_CAP_PCT` 50.0 with `moza.RAW_CEILING` 16,384; every effect at
  `effects.SIZE_PCT`, 70 x 2/3 = 46.67 % (raw 15,291); `limits.SPRING_CAP_PCT` 25 x 2/3 = 16.67 %
  with `moza.SATURATION_CEILING` 5,461 (`SPRING_CONFIRMED`'s ceiling, 8,192, still covers it).
  `moza.UNITS_CONFIRMED` was `None` from the change until the lead's `bench --step scale` passed at
  50 % (5:17 PM, found 32767, E y 30,576 x 30,762, periods 101.6 / 101.9 ms) and its record was set
  (`{"stamp": "20261214-171719", "full_scale": 32767, "raw_ceiling": 16384}`) [seen]. The bench keeps its own sizes (the lead's rulings, Dec 14, about 4:55 PM): the
  7.5 % hands-off cap, the `scale` step's absolute limits, the spring and damper raws, `grip`'s
  `GRIP_CAP_PCT` 25.0, and the `effects` step's sends (its master 10 -> 15 keeps them at 7.0 and a
  spring of 2.5); the ladder's shares of the cap now land on 2 to 50 % of torque. The governor's
  `pilot` key opens for a seated `PILOT` or `CREW` (`limits.SEAT_ROLES`; the Golem OX's tractor
  view reports the seat as crew, and the force cut out there), the user's words of about 4:30 PM:
  "i dont want it disabled via the rig even if its automatic to help with the tractor beam id
  ratgher keep it on" `[told, through the lead]`.
- **Built:** the service with 33 effects, the bench, the flight reader and the logon task's code
  (stages B1 to E6 and E7a/b of the plan, each with its tests). The effects are the 14 of plan
  §13.4 (flight and combat), the 6 of §13.10.4 (mining and salvage) and the 13 of §13.16 (the radar
  ping, eleven cues on the shared slot 24, the jump tunnel, the ground rush); the names are
  `effects.EFFECTS` and `settings.NAMES`. Every effect was 70 % of the base's full torque (raw
  22,937) under a 75 % ceiling (raw 24,576), the user's numbers of about 6:28 PM on Dec 13 `[told]`,
  until the changes above (46.67 % under 50 %, then 30 % under 40 %).
  **`stiffness` plays since stage G-B (T812, Dec 14), not yet flown:** the spring's unit was measured
  hands on by `grip` (K7, 2:13 PM, `ffb/data/bench/bench-20261214-141337.json`, passed: `found` 32767,
  `sat_raw_max` 8,192) `[seen, BENCH.md]`, so `moza.FULL_SCALE["saturation"]` is 32767,
  `SATURATION_CEILING` 8,192 (a true quarter of torque, `SPRING_CAP_PCT` 25.0; 5,461 and 16.67 since
  T823) and
  `SPRING_CONFIRMED` `{"stamp": "20261214-141337", "unit": 32767, "ceiling": 8192}`. Until then
  `MozaBase.spring` refused with no DLL call (`SpringUnconfirmed`, not a fault): the unit could not be
  found hands off (plan §13.18.5). The gate still refuses a record of another unit, or whose
  `ceiling` (an int) is under `SATURATION_CEILING` or missing (R122).
- **Benched on the real base, hands off, the game closed** `[seen, BENCH.md and its result files]`:
  `scale` at the 75 % ceiling passed at 7:00 PM (its record was `moza.UNITS_CONFIRMED`, the gate
  that lets `MozaBase` send at all, until the 50 % ceiling set it back to `None`); `life` and `kill` passed at 7:03 PM (an effect ended at 531 ms
  for 500 asked; with the sender killed mid-push the stick was at center 359 ms later); K3b at
  7:56 PM (ten steps `ok`, `second` failed: a second program could open the base, which led to the
  hold below); K5 at 8:20 PM, exit 0: the real governor at a bench cap of 7.5 % and master 10
  played the 14 flight effects and the 6 mining and salvage effects alone and five stacks, every
  scene ok. **All 33 benched since:** K6 (9:30 PM) and K6b (9:40 PM) failed six plays on the free
  stick's own swing and the bench's clock; after tuning rounds 0 and 1 and the review fixes, K6c
  (10:12 PM) and K6d (11:45 PM) passed `bursts` and `effects` (every effect alone and every stack,
  no scene with the free stick over 3 % out), and J6 (10:43 PM) showed a reader beside a playing
  sender harmless. Nothing at an effect's full size (70 % then, 46.67 % from T823, 30 % since T828): the bench stays at 7.5 % hands off.
- **Tuned without the user (plan §13.9 rounds 0 and 1):** round 0 from a no-force replay of 60 of
  the user's recorded sessions (K0; plan §13.19, `10eda36`): buffet starts near a Golem's top speed
  at sea level, a quantum spell needs the drive's mark (no false spools in Arena Commander), the
  ground rush clears at a radar altitude of 0 or below, proximity is quiet 5 s after a lift-off,
  autopilot outranks the proximity knock, and the quantum exit and engines-off thumps got shapes of
  their own. Round 1 from the bench (plan §13.20, `e937c69`): nothing plays above 120 ms (ping,
  fuel, tunnel exit, power on reshaped). The reviews' fixes (plan §13.21, `fecb3c3`, `efc47cf`,
  `77ee01e`): the bench counts flips to catch an over-play; a tunnel goes quiet on a seat change
  instead of letting thrust shake; autopilot waits 0.2 s. Rounds 2 and 3 are the user's flights.
- **The hands-on spring step `grip` (plan §13.22, stage G-A, T769, Dec 14): ran on the base as K7
  on Dec 14 (2:12 PM void, "released"; 2:13 PM passed, unit 32767).** It finds the spring's unit with the user holding the stick at
  the end of its travel (BENCH.md, "The steps" and K7), through the bench's raw spring
  (`BenchBase.spring_raw`, ceilings of its own: coefficient 32,767, saturation 8,192 since T833,
  16,384 before); stage G-B
  (T812) set the service's saturation scale, ceiling and `SPRING_CONFIRMED` from the passed run. The
  hands-off `spring` step (K3's) sends fixed raws since (250 to 2,500, `SPRING_SATURATION_RAWS`, the
  lead's ruling): the new scale moves nothing the hands-off bench sends there. Its hands-off partner **`coef` (G-A part 2, T770): ran on the base on Dec 14 at 7:40 AM,
  exit 0, "linear" (BENCH.md row K-coef; x a straight line, y not a spring's numbers)**: is a spring coefficient above raw 10,000 taken, and does a free stick
  rest under it (raw 10,000, 20,000 and 32,767; `coef_read`'s word "linear", "clamped" or "not
  clear"). Since T770 `grip` also waits 3 s after its `hands_off` line before the rest (the lead's
  R126). Since T772 (the fix round of review T771, plan §13.22.15, R127 to R129) a level read with
  the base's own pull plus ours at 95 % of torque or more is that phase's last raise ("full", and no
  plateau or phase C after a phase A that ended so), a direction left with too few levels by it
  reads "headroom", the count says "1 second left" and never 0, its line on a console is padded
  (no "leftt"), and two closing lines are worded for either part. Not yet reviewed again.
- **The hands-off `offset` step (plan §13.23, stage G-O, T776, Dec 14): built and tested on the fakes
  only, never run on the base; reviewed (T777: pass after fixes), and its fix round (T778, plan
  §13.23.13) on `main` as `342a460`.** A raw spring whose center is moved to the end of
  the travel (`BenchBase.spring_raw`'s `center`, the raw `centerPointOffset`, refused past
  `moza.BENCH_CENTER_MAX` 32,767; the service's `_condition` keeps 0) is read as a push, through the
  same run's constant pushes (BENCH.md, "The steps"). Since T778: R138's stop "late" (a stick further
  out after a play's window than its own peak there by `MOVED`, held from each window's end to the
  next send, `stop_all` at once), R139's tests (a reading that shows 2/3 of the pull, or none), a test
  each for the rulings the review found untested, and `why` words for a record with a side missing,
  doubled or none. Since T779 (plan §13.23.14, R140 to R145; built on the fakes, not yet on `main`,
  not reviewed): no level is raised on silence. `offset_kind` decides every spring level before its
  send (kind 1 safe by `offset_bound`'s envelope, 2 raised on a clean sighting, 3 under one); phase
  A climbs at raw saturation 200, then echo nulls, phase C (raw 300 to 7,209), the new phase K (the
  coefficient's line, `ask_per_c`) and phase B (raw 50 to 140); a quiet check before every send and
  `stop_all` after every window; "late" names a `where`. The lag grid (onsets 0 to 5 s) is in
  BENCH.md. Its run is K7a, the lead's, before K7. **Since T794 (plan §13.23.15, R146 to R153, the
  ruling on review T782; built on the fakes, never run on the base, this round not reviewed):**
  LG6, nothing is sent on an axis after a force send that was not seen (a side's first spring play
  not clean ends the side "no signal" and the axis, its other side `skipped`; any later play not
  clean, in any phase and the life pair's two, ends the step "late" `where` "missing"; every
  baseline size held to LG5 a); the ladder plays no level it cannot expect to see (phase A and K from
  raw 250, phase B only a level predicted at 0.4 % or more); LG7, a saturation raise is predicted by
  the larger of the ratio and the saturation's line, and a phase C play read over its prediction x
  1.15 + 0.3 ends the step "over". What LG6 costs (a slope under about 0.16 % of torque per percent
  of travel at raw 10,000 reads "no signal") is in BENCH.md. **Ran once on the base (K7a, Dec 14, 11:37 AM): it
  stopped "late" `where` "before" at its second play by its own quiet check**, nothing wrong on the
  base: the reading rested, steady, 0.92 % of torque off the rest read once at the axis's start
  `[seen]`. **Since T801 (plan §13.23.16, R154 to R159; built on the fakes, never run on the base,
  not reviewed):** LG8, each play is read from its own foot, the median of a quiet run before its
  send (steady within 0.1 % plus capped noise over 0.24 s, given 3 s; within 3 % of torque of zero;
  the stick at rest; else "late" "before" with `quiet_why` "moving", "level" or "stick"); LG9, after
  a seen onset only a later reading on the onset's side counts as force (`on_with`). The fake has two
  knobs for it (`rest_walk`, `rest_give`), and `--fake`'s offset reads at the base's 17.7 ms (at no
  read cost the median foot errs by the fake's +-0.06 % noise and the null plays read "noisy").
  On `main` as `a804c58` (four offset tests still fail on the fake's noise; their re-cut is T808).
  **Ran on the base again with it (K7a #2, Dec 14, 12:44 PM): through six baseline plays (pushes of
  2.0 and 3.4 %), then "late" at push 5.0's first play, its onset not in the onset window**; no
  spring sent, `check --base` 0 differences before and after `[seen, BENCH.md]`. The rest level
  wandered from -0.78 to +1.66 % of travel between plays, and the onset's reading changed sign with
  the side of center the stick rested on `[seen]`. An Architect read both records (T810, plan
  §13.23.17): the 5.0 % push showed on time at 92 % of its size, then the stick broke free and the
  base's rebound, larger and on the other side inside the onset window, became `on`. **Since T813
  (plan §13.23.17, LG10 to LG13, R160 to R168; built on the fakes, never run on the base, not
  reviewed):** `on` is read on the side of the onset window's first resolved read, the other side's
  largest read is `on_against` (its `T_against` in the live pull only); phases A and C raise only to
  an expectation of 3.5 % of torque (`OFFSET_MEASURE_PCT`: phase C's top raw saturation 300, 1,000
  and 2,000 at units 10000, 32767 and 65535; a unit under about 5,700 gives none; `sat_raw_max` about
  3 %; on the fakes one cell, unit 65535, slope 2.5, lag 0.05 s, ends "not known" "disagree", which
  the lead accepted as LG11's cost at that cell only, BENCH.md); a phase C play over its line by its place or `T_against` alone ends phase C "place" ("over"
  is on `T_on`); every play keeps its `trace`; the quiet check waits up to 8 s; the life pair is
  always played and also read on the reading (`by_reading`, no stop rests on it), and `passed` needs
  no life "ok", only no "late". The fake's third knob is `rest_rebound`. Since the user's Q-G (2:11
  PM) `grip` ran first and passed (unit 32767, 2:13 PM); `offset` became its hands-off cross-check
  (R137) `[told, the lead]`. **The cross-check was closed on the user's word (Q-H, Dec 14, about 3:50
  PM) after K7a #3** ("noisy" at the first null, the base still settling after the 11 % pushes;
  plan §13.23.18): `offset` never sent a spring on this base, the unit rests on `grip`'s record, and
  the step stays in the bench, run only by name. A fourth run would need plan §13.23.18's LG14
  (`.claude/scbot/notes/T819/fix6.brief.md`, unqueued).
- **Flown twice:** Dec 13, 6:04 to 6:16 PM, Arena Commander, the M80, with the first seven effects
  at far smaller sizes than today's under the 25 % ceiling of then; the user found it "almost non
  existent" `[told]`. Dec 14, before about 4:25 PM, at 70 % under the 75 % ceiling: the user's first
  flight with every effect and `stiffness`, "flew around a bit and shot the guns and missles and it
  felt great", but "super intense" `[told, through the lead]`, which led to the 50 % ceiling.
  A flight at 46.67 % in the session the game started at 5:20 PM on Dec 14 (the user asked to lower
  the force again at about 5:45 PM): its effect log has every event at 46.67 `[seen, T830]`, read
  below. **Not flown
  at 30 %, nor after tuning.** Benched is not flown, and
  no effect is tuned (plan §13.9: each is "at its starting shape" until a flight after its last
  change shows no false and no missing play and the user's word on it is on record).
- **The 46.67 % flight read (T830, Dec 14, about 6:50 PM; `trace-20261215-012018.jsonl`):** its 6
  false plays and 1 missing were all the reader's, none the service's `[seen, the trace and the
  effect log]`. Two false quantum spools were the exit's thump plus the end line the service logged
  for `quantum` after it (`_log_effects` kept continuous effects by name until T837, the next
  bullet); two false thrust plays
  and the missing thrust came from judging at today's 30 % instead of the flight's 46.67 % (the
  missing one is "no room" at 46.67: a 46.67 % event and the spring filled the axis); two false
  `stiffness` plays were springs at loads of 0.253 to 0.256, which the governor plays (no
  coefficient floor) and the reader expected only from 0.2575. Fixed in `flight.py` (the flight's
  own size by `flight_size`, stiffness over LOAD_ZERO, a one-shot's end line); the flight now
  reads no false and no missing play.
- **The effect log's `end` lines follow the governor's records since T837 (Dec 14, about 7:30 PM;
  T834's ruling, section 4, L1 to L4).** `governor.Result` has a last field `continuous`: the names
  with a live continuous record after the tick (default `frozenset()`); `service._log_effects`
  writes an `end` line on the tick a name leaves it, and a `start` for every one-shot and for a
  continuous send unless its name was live last tick or got one this tick. So the quantum exit's
  thump and the tunnel's cues (one-shots sharing a bed's name) get no `end` line and hold no bed's
  back, and a one-shot never hides a bed's `start`. No force, size, order or timing changed: log
  lines only; `playing` (and `status.json`'s) still shows a one-shot while it plays. The flight
  reader keeps T830's rule for the logs written before (kept 14 days). Tests: `test_service.py`
  `EffectLogByRecord`, `test_governor.py` `ContinuousRecords`, `test_flight.py`
  `test_T837_lines_as_the_fixed_service_writes_them`; on the fakes only, not flown.
- **The 40 % / 30 % flight read (T842, Dec 15, about 6:10 AM; `trace-20261215-033620.jsonl`):** of
  its 6 missing and 1 false plays, 6 were the reader's (fixed in `flight.py`, each with a `test_T842`
  test: a line's state ends FRESH_S after it in a stream stall, a press carried over a stall is
  "stale", a trigger pressed between two lines may play gunfire, and a bed's "no room" widens the
  higher plays by TOL_S) and the seventh, thrust at +1594.594 s, is the governor's shared bed factor
  under the 40 % cap putting it under 1 % beside a full buffet and the spring, which the reader
  still reads missing (no log records the cap) `[seen, the trace and the effect log; the factor
  worked out from them]`; it now reads 1 missing and 0 false, and the 46.67 % flight stays clean.
- **The trace's load at 5 places and the shared bed factor in the reader (T852, Dec 15, about 10:30
  AM; built on the fakes and the recorded flights, not reviewed; T850's findings).** The service
  writes a trace line's `load` to `service.LOAD_PLACES` (5) places, 3 before: a line of 0.275,
  thrust's floor, was 0.2745 to 0.2755, and the reader read a thrust the governor rightly left out
  as missing. Every effect log `start` line carries `cap`, `spring_cap` and `size`
  (`limits.HARD_CAP_PCT`, `limits.SPRING_CAP_PCT`, `effects.SIZE_PCT`, read at use), log lines
  only. `flight.py` expects `thrust` and `stiffness` only where a line clears the floor by half a
  unit of the trace's last place (0.0005 for a 3-place trace, `load_band`), excuses a stretch at
  the floor within it "at the floor" and plays there are not false; and it excuses a bed gap
  "shared" where `governor.Governor._plan` itself, run on the restated thrust and buffet asks and
  the spring, gives the bed under 1 % on every line (`_starver`), under the log's cap, or today's
  limits for a log with none when the flight's size is today's. Read again `[seen]`: the flight of
  Dec 15 at 8:34 AM (`trace-20261215-163434.jsonl`) 0 missing, 0 false (shared at +691.672 and
  +4954.094 s, at the floor at +3035.266 and +3273.656 s); the 40 % / 30 % flight of Dec 14 0 and 0
  (shared at +1594.250 and +1594.594 s); the 46.67 % flight still clean. A replay of both 40 %
  traces through the service's code onto a fake base sends the same, call for call. Tests:
  `test_flight.py` `test_T852_*`, `test_service.py` `test_T852_start_lines_carry_the_sizes_in_force`
  and `test_R60_the_effects_state_and_q_as_written`.
- **One sender at a time** (HOLD-A, commit `2bded44`): `moza.MozaBase.open()` takes a machine-wide
  hold (`hold.py`) before MOZA's DLL loads and gives it back after the SDK's end. The probe and
  `python tools/cockpit_preset.py check --base` are readers, take no hold, and work beside the
  service (plan §13.18). **Reviewed (T748, Dec 13, 8:51 PM): passed;** its fix round is on `main` (a reader's `sdk` refuses `command()` too). A reader beside a sender that is PLAYING force leaves its effects alone: the bench step `reader` (J6, T762) on the base, Dec 13, 10:43 PM, three opens and closes beside a 50 ms sine, longest gap 62.1 ms (100 allowed), amplitude 0.92 to 1.15 of the lead-in [seen, one run]; so the probe and `check --base` may run during a flight with force. HOLD-B (14c5fcd) and K3c (9:04 PM) are done.
- **The logon task `scffb`** was installed at 6:01 PM on Dec 13 by the lead, on the user's OK
  `[told]`. Read at 8:43 PM `[seen]`: `python ffb/scffb.py status` printed "scffb: no service is
  running" (exit 0, expected: the service was stopped); `schtasks /query /tn scffb` listed `scffb`,
  status Ready, next run N/A (exit 0); its verbose listing gives the last result 267011 (the
  scheduler's "has not yet run": the five-minute repetition begins at the next sign-in) and the
  action `pythonw.exe ffb\scffb.py run --background`, started in the main checkout.
  **Since Dec 14 the task passes `--trace`** (the user's choice, about 6:05 AM: every flight
  recorded for the tuning). **The five-minute relaunch starts only at a sign-in:** a `stop` (as
  before a bench) leaves the service down until the next sign-in or `schtasks /Run /TN scffb`.
  On Dec 14 the user flew a Hornet at 5:33 AM with no force for that reason: the service was
  stopped for the night's benches at 6:17 PM and came back only at their 5:37 AM sign-in
  (`log/scffb-20261214.log`) `[seen]`. After a bench, start it again, or tell the user before
  they fly.
- **The bench's leftover safety items (ruling T831, task T833, Dec 14, about 7:10 PM): built on the
  fakes, reviewed (T838, Dec 15: pass, three low findings, F-a fixed by T845), never run on the
  base.** The bench's raw saturation ceiling is 8,192 (16,384
  before) and `grip`'s phase C ends "ceiling" rather than ask for more; a raw spring counts its true
  share of torque in the bench's per-axis sum; `grip` refuses to start under a ceiling below its cap
  of 25 % (exit 7); `--judge` prints a stored failure of `coef` and `spring`; `spring` and `coef`
  stop at the first spring play over 1.25 times its baseline and 0.5 % of travel more (BENCH.md).
  It changes nothing a bench step sends at the measured unit (the five steps' fake send logs equal
  call for call before and after) and nothing of the service.
- **`grip`'s refusal judges its largest send since task T845 (Dec 15; the lead's ruling on review
  T838's F-a): built on the fakes, not reviewed, never run on the base.** `grip_refusal` refuses
  (exit 7, before any line or command) when the largest raw saturation `grip` may send
  (`grip_largest_raw`, 8,192 at the bench's ceiling) counts over `limits.HARD_CAP_PCT` by the
  per-axis sum's own count and test (`raw_spring_share`, which `Bench.spring_raw` now sends by), or
  when the saturation's unit is not set. So at the measured unit it refuses under any ceiling
  below 25.0008 %, 25.0 included, where the bullet above's comparison with its cap of 25 % let it
  start and stop in the middle of a hold. At today's 40 % `grip` starts and sends as before
  (BENCH.md, the `grip` section).

## The stream on 5.0: its port, the passphrase, and why it is missing (plan T981 stage A5, Dec 18)

Built on the fakes; run on 5.0 LIVE since its first session (Dec 18: streaming with the passphrase, 245
plays, 0 missing, 0 false **[seen]**; the user: "working well" **[told]**).

- **The passphrase.** 5.0's stream wants a passphrase that the game keeps in its own files
  `[seen on LIVE, Dec 18]`, and is switched on in the game's Options ("Game Telemetry"). `sources.Stream` makes the reader with
  `auth=sources.game_auth()`: a callable that calls `telemetry_auth.read_game_side(live, data)` at each
  call (a file is opened only when `os.stat` shows it changed since this process's last kept read of
  it, R16), `live` being the LIVE folder `config.live_folder()` gives (the one
  `telemetry.default_exe` uses) and `data` the dashboard's data folder `config.DATA_DIR` (its rescue
  file `telemetry/passphrase.txt`, plan T981 5.5, so one file serves both); no LIVE folder, no
  `auth`: today's request. The reader (`dashboard/scdash/telemetry.py`) alone uses the text, inside
  the one request's header. `sources.py` hands the callable on and reads only a GameSide's `port`:
  it never looks at a candidate or calls `reveal()`, and nothing of the game's side but the word
  below reaches `status.json`, the logs, the trace or a replay (`test_service.StreamWhy.
  test_R3_the_passphrase_reaches_no_file`, a canary through a whole fake run). Under the fence no
  real reader and no `game_auth` are made. `test_sources.FreshProcess`, the one test that makes a
  real reader (in a child process, the game gate closed), now also reads the game's side once for
  the port: read only, nothing printed.
- **The port:** the settings' `stream_port` when set, else the game side's `port` (1024 to 65535,
  from `user.cfg` or the environment `[PTU build 13461600, provisional]`), else 2942. The game's side
  is asked when the stream is made (at each game launch, after `_to_idle`) and when the settings are
  read again (`Stream.set_port`), not every tick; the reader is told only when the port in use
  changes.
- **`status.json`'s `sources.stream_why`:** `refused` or `off in game` (the reader's own state,
  `sources.STREAM_WHYS`: the game refused the passphrase, or asked to slow down; its telemetry
  service is off), else null. Asked of `Stream.why()` (one `status()` call, never raising) at most
  every `service.WHY_S` (1 s) and only while the state is `waiting` / `stream`; null in every other
  state. A changed word is written at once and logged (`stream why=refused`, `stream why=-`).
  **No new state, no gate, nothing that mutes or scales an effect:** the state stays `waiting`,
  `why` stays `stream`, and force feedback stays on (the user, Dec 14). `python ffb/scffb.py status`
  prints it on the line under `stream_age_ms`. The dashboard (`dashboard/scdash/ffb.py`,
  `STREAM_WHY_TEXTS`) words `waiting` / `stream` by it: "The game refused the telemetry
  passphrase.", "Game Telemetry is off in the game's options.", else (null, an unknown value, or a
  status without the key, from a service older than this) "Waiting for the game's telemetry
  stream."; the word stays "No stream".
- **A cached layout of another build** (A3's gate in the reader, `c915ed1`): `ffb/data/schema.json`
  written under 4.10 is not used to connect once the program file changed; the reader is then
  `no-schema` ("the cached layout is not known to be this program file's") until it has read the new
  file, which shows here as `waiting` / `stream` with `stream_why` null, today's sentence. No word
  of its own: only the two above have one (plan T981 5.7).

## Which reader: `stream_source` (plan T1009 stage S4b, Dec 18)

Built and tested on stand-ins, not reviewed, never run against a bridge or a game. The plan is
`.claude/scbot/notes/T1009/PLAN.md` (4.3 to 4.7; R-S10, R-S11 in T1000's 7.6).

- **The setting:** `stream_source` in `data/settings.json`, one of `settings.STREAM_SOURCES`:
  `own` (the default, and the reader of every section above), `both`, `sdk`. Missing, or any other
  value (another case, a number, null), is `own`, as a wrong `stream_port` is null: not counted as
  unknown, and the file stays "ok". `to_obj` writes the key only when it is not `own`, so a default
  file is the file of before the stage, and `python ffb/scffb.py set` (the dashboard's settings
  page runs it, `dashboard/scdash/ffb.py` `Writer.set`) keeps a `both` or `sdk` through its rewrite
  (`test_settings.StreamSource`). An unknown top key does not survive that rewrite, as before. `set`
  does not take `stream_source` itself (nor `stream_port`): edit the file by hand, at the lead's
  step S6 of plan T1009.
- **`own`:** `sources.Stream` as in the sections above, byte for byte: no SDK module imported, no
  key in `status.json`, no log line of the stage. The existing tests run unedited.
- **`sdk`:** one `SdkReader` of the dashboard's (`dashboard/scdash/telemetry_sdk.py`: CIG's client,
  run as `scsdk/bin/scbridge.exe`, which reads the passphrase itself) feeds `latest()`, made with the
  LIVE folder `config.live_folder()` gives, `fields=False` and the port rule's port. The port rule
  is the one above, but the game's side is `telemetry_auth.read_switches(live)` (plan T1000 stage
  S4a: the switches and the port, never a passphrase), through `sources.switches_side`. Nothing in
  this mode calls `read_game_side` or `game_auth`, and no `TelemetryReader` is made (plan R-P7;
  `test_sources.StreamSource` patches both to raise). With no LIVE folder known no reader is made: a
  `sources.NoBridge` stands in (no process, no thread, no reading, state `no bridge`).
- **`no bridge`** (plan R-S11, R-P9): the SDK reader's state when the bridge is not built, its hash
  or its SDK pin differs from `scsdk/bin/build.json`, its layout fails, or it exits three times in a
  minute. `sources.WHY_WORDS` (`STREAM_WHYS` and `NO_BRIDGE`, so `STREAM_WHYS` itself stays as it
  was) are the words `Stream.why()` passes on, so `status.json`'s `stream_why` can be `no bridge`
  and the log says `stream why=no_bridge`. **No fallback:** in `sdk` such a reader gives no
  snapshot, the service waits on `stream` and nothing older plays. The dashboard's force feedback
  block has no sentence for the word yet (it shows today's "Waiting for the game's telemetry
  stream."): `dashboard/scdash/ffb.py`'s `STREAM_WHY_TEXTS` is not this folder's.
- **`both`:** today's reader feeds `latest()` exactly as in `own` (with its `auth`, its port rule
  and its cache); an `SdkReader` runs beside it at the same port (a `NoBridge` without a LIVE
  folder), and `set_port` and `close` reach both. The dashboard's `Comparer` is stepped from
  `latest()` at most every `sources.COMPARE_S` (1 s), after the snapshot is taken, inside a guard:
  an exception counts in `compare()["errors"]` and is never raised. Its difference files go to
  `data/compare/` (this service's data folder, never the dashboard's: R20). `why()` is the old
  reader's word only. `status.json`'s `sources` gains `stream_source` (outside `own`) and in `both`
  `stream_compare` (`paired`, `same`, `differ`, `missed`, `no_bridge`, `diff_paths`, `errors`; null
  while no stream is open); absent means `own`. Each time the stream is closed (the game gone, the
  service's stop, a changed `stream_source`) the comparer's line is logged first:
  `stream compare: paired=... same=... differ=... missed=... bridge_frames=... bridge_gap=...
  no_bridge=... first_s=...` (plan 4.4), which step S6 reads.
- **A changed `stream_source`** is logged (`stream source=sdk`) at the settings' read that sees it
  (every 2 s); an open stream is closed then and made again with the new word in the same step's
  tick. With the game closed nothing is made until it runs.
- **The fence:** under `SCFFB_TEST` a real `SdkReader` is refused (`Fenced`) as a real reader is;
  in `both` a test hands in a `shadow` stand-in beside the `reader` one, and `Stream(clock=...)`
  paces the comparer. `test_sources.RealComparer` runs the dashboard's own `Comparer` through
  `Stream.latest()` on stand-ins.
- **Not done here:** no test starts a bridge (every reader is a stand-in), `both` has not run
  beside the old reader against a game, and `read_switches` is stage S4a's: until S4a is on `main`
  the tests create a stand-in for it.

## Module map

| File | What it does | Pure? |
| --- | --- | --- |
| `scffb.py` | The entry script: a dispatcher that imports only the module of the command asked for (`run --dry` never imports `moza.py`). Exit 0 done, 2 usage, 3 lock held, 4 SDK file mismatch. | - |
| `scffb/limits.py` | Every safety constant (below). Read as `limits.NAME` at the moment of use, so a test's patch reaches every user. | constants |
| `scffb/base.py` | The base protocol, `check_command` (the single list of refusals: the cap, the duration), `FakeBase`. | yes |
| `scffb/moza.py` | The only module that loads MOZA's DLL (`ctypes`): `MozaBase` (the service's), `BenchBase` (the bench's, the one class with a constant push and a damper, R4), `raw()` (each field's raw ceiling), the reads (`info()`, `torque()`), the gates `UNITS_CONFIRMED` and `SPRING_CONFIRMED`. | no |
| `scffb/hold.py` | The machine's one hold for a sending base (`%LOCALAPPDATA%\scffb\hold.lock`, or `SCFFB_HOLD`). | no |
| `scffb/sdkfile.py` | The pinned manifest, the hash check through the handle that is loaded, `sdk fetch` and `sdk verify`. | no |
| `scffb/model.py` | A stream snapshot to the `Inputs` the effects and the gate read. Since stage B2 of plan T1009 (Dec 18) 5.0's own master mode and quantum state decide `master` and `jump` when the stream sends them (`master_field`, `jump_field`; `master_from` and `jump_from` say "stream" or "rule"), the rules when it does not, as in the dashboard (`../dashboard/DECISIONS.md` TM-29). | yes |
| `scffb/effects.py` | Inputs, the rig's state and the settings to the wanted commands, one function per effect; the rig stand-ins (gunfire, missile launch, mining and salvage beliefs, the ping), the cues' chooser. Sends nothing, keeps no clock. | yes |
| `scffb/governor.py` | The gate, the caps, the per-axis stacking by rank, the refresh, the call budget, the fault latch; the only caller of a `Base` (bench aside). | yes |
| `scffb/sources.py` | The game's and MOZA device service's processes, the rig's HID (every press of both devices), the telemetry stream (`stream_source`: today's reader, the SDK reader, or both with a comparer). | no |
| `scffb/settings.py` | `data/settings.json`: defaults, validation, clamping, the whole-file write; `stream_source`. | no |
| `scffb/service.py` | The loop and its states, the lock, `status.json`, the logs, the trace, the replay; `run`, `status`, `stop`, `set`, `replay`. | no |
| `scffb/task.py` | The logon task (`install`, `uninstall`), `schtasks` by full path, the account by its SID. | no |
| `scffb/probe.py` | Reads the SDK's devices, the base's settings and the rig once; refuses while the game runs. | no |
| `scffb/bench.py` | The bench (`bench --step NAME`, `--from`, `--judge`): hands off, but for `grip`, the one step with the user's hand on the stick (plan §13.22, run only by name, as its hands-off partners `coef` and `offset`, §13.23). | no |
| `scffb/flight.py` | A flight's trace and effect log to each effect's plays, false and missing plays, the stick's movement. No device. | no |
| `scffb/centering.py` | How the stick returns to center (`centering`): bench records' `scale` step and traces' stick lines to the pull by deflection, the returns' times and the hands-off center, before and after. No device (T835). | no |
| `sdk/`, `sdk_manifest.json` | `MOZA_SDK.dll` 1.0.0.6, committed unchanged (nothing of MOZA's forbids it, `sdk/MOZA-TERMS.txt`), and its pin. | - |
| `tests/` | The suite; `scffb_testlib.py` sets the fence. | - |

## The safety properties (plan §9, as they hold on `main`)

| Property | Enforced in | Shown by |
| --- | --- | --- |
| No force above the ceiling, from any caller. | `base.check_command` (percent at most `limits.HARD_CAP_PCT`, duration 1 to `MAX_LIFE_MS`) in `FakeBase` and in `MozaBase` before any DLL call (R2); `moza.raw()` on the integer sent, per field (`RAW_CEILING` 13,107 since T828, Dec 14, 16,384 from T823 and 24,576 before; `SATURATION_CEILING` 5,461 since T823, from 8,192; `COEFFICIENT_CEILING` 10,000); the governor's per-axis sum (R5, §13.5). | `test_moza_effects.py` (the shipped ceilings, the raw ceiling with the cap), `test_governor_stack.py` (2,000 random sets), `test_fence.py` (the plan's constants). |
| A percent is never more force than it says. | `moza.FULL_SCALE["magnitude"]` 32767, measured on the base (plan §4.7); the gate `UNITS_CONFIRMED` (a record whose numbers equal the present constants, else `UnitsUnconfirmed` before any DLL call, R42, R45); `None` since T828 until `scale` passes at 40 %, so nothing is sent. | The 5:17 PM `scale` record of Dec 14 (at 50 %; none yet at 40 %); `test_moza_effects.py` (`test_T823_the_shipped_gate_refuses_with_no_dll_call`). |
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

- **The ceiling** (`limits.HARD_CAP_PCT` 40.0 with `moza.RAW_CEILING` 13,107, which a test pins
  together; 50.0 and 16,384 from T823, 75.0 and 24,576 until Dec 14) and **the life**
  (`MAX_LIFE_MS` 500): the user's word only. A changed ceiling needs `moza.UNITS_CONFIRMED` set back
  to `None`, and the service sends nothing until the lead's `bench --step scale` has passed at the
  new one (BENCH.md, "Running it"). It is `None` since T828: no `scale` has passed at 40 % yet.
- **The sizes** (`effects.SIZE_PCT`, 30 % (raw 9,830) since T828, the user's "soft" ceiling, on
  every effect in `effects.py`; 46.67 % from T823, 70.0 before), and the spring's `SPRING_CAP_PCT`,
  25 x 2/3 = 16.67 % (raw 5,461; 25.0 until T823), kept when the ceiling went to 40 % on the user's
  words about the spring (above): the user's default; one moves only with a reason the lead puts to
  the user (plan §13.9).
- **An effect's shape and timing** (period, length, gap, threshold): changed in tuning, each change
  a row in BENCH.md's "Tuning" with its evidence and the user's words (plan §13.9); a third change
  of the same value on the same effect goes back to an Architect.
- **The spring's scale, ceiling and gate** (`moza.FULL_SCALE["saturation"]` 32767,
  `SATURATION_CEILING` 5,461 since T823 (8,192 before), the raw of `SPRING_CAP_PCT`, `SPRING_CONFIRMED` with `stamp`, `unit` and `ceiling`): set only from
  a passed real `grip` record (stage G-B, plan §13.22 R122); the gate refuses unless the record's
  unit is the present scale and its `ceiling` at least the present `SATURATION_CEILING` (plan
  §13.22.4 G8), so either one changed alone closes the service's spring until the bench has run at
  it. The coefficient's scale (10000, the convention) moves only in stage G-C, on an Architect's word.
- **The bench's raw ceilings** (`moza.BENCH_COEFFICIENT_CEILING` 32,767 and
  `moza.BENCH_SATURATION_CEILING` 8,192, which hold only `BenchBase.spring_raw` and `damper_raw`):
  move only on an Architect's word, with a reason, and the saturation's never above the hard
  ceiling's share (`limits.HARD_CAP_PCT`). The saturation's is a true quarter of torque at the
  measured unit, `grip`'s `GRIP_CAP_PCT` 25 and what its passed run sent; 16,384 until T833 (ruling
  T831), while the unit was not known. A test pins it to both.
- **No rig mute, no rig switch, no hands-off guard, no heat or duty limit of ours:** the user's
  words of Dec 13 (about 6:26 PM, 12:50 PM, 6:36 PM and 6:25 PM) `[told]`. Do not add one unasked.
- **Off by default:** `tractor` (`settings.DEFAULT_OFF`), until the throw on js1 2 is reported
  working in the Golem OX. `enabled` defaults to true (the user, about 2:08 PM) `[told]`.
- **A new effect** touches `effects.py`, `settings.NAMES`, `limits.SLOTS` if it needs a slot, the
  bench's lists and `flight.py`, and the table in [`README.md`](README.md). The dashboard holds no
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

## Measuring the centering

- `python ffb/scffb.py centering [FILE ...]`, or `--before FILE ... --after FILE ...`, with `--json`
  for one JSON object: bench records (their `scale` step) and traces (their stick lines), told apart
  by content; with no file, the newest `scale` record and the two newest traces. No device: anyone.
- Units: deflection is (stick - 0.5) x 200 and the bench's fractions of the range x 200; torque is
  the trace's reading / 0.8192, the same SDK reading the bench takes (`MozaBase.torque_xy`), not a
  share; the pull is positive toward center. Every rule and limit is in `centering.py`'s docstring.
- After a change of the base's centering, `scale` passes again first (the bench's gate), then a
  flight with `--trace`; compare with `--before` (the old record, traces) `--after` (the new ones).

## The files under `ffb/data/` (git-ignored)

`lock` (held for the process's life), `stop` (the `stop` command's request), `status.json` (written
whole every 2 s and at each change, removed at the end; the dashboard reads it), `settings.json`
(written by `set`, which the dashboard runs), `learned.json` (touchdown's rest heights per ship
class), `schema.json` (the stream reader's cache), `compare/` (with `stream_source` `both`: the
comparer's first 20 differing frame pairs, `<UTC stamp>-<sequence>.json`: each side's `readings`,
`withheld` and `other`, after `Readings.build()`'s privacy drop; local only), `log/scffb-YYYYMMDD.log` and
`log/effects-YYYYMMDD.jsonl` (UTC dates, kept 14 days and 20 MB), `trace/` (with `run --trace`,
which the logon task passes since Dec 14: since T767 one file per game launch,
`trace-YYYYMMDD-HHMMSS.jsonl` by the UTC time the service saw the game start, opened at the log's
`game running` and closed at `game gone` and at the service's end, none while the game is closed;
trimmed by `service.trim_traces` at the start and at each open to 14 UTC days by the name's date
and 500 MB in all, oldest first, never the open file nor a file not named as a trace; the files
from before T767 are one per service start and read the same; `test_service_trace.py`),
`bench/bench-<stamp>.json` (each bench run's record, with the lead's `.out` captures beside some).
Outside the repo: the hold, `%LOCALAPPDATA%\scffb\hold.lock` with its note `hold.json`. Nothing
personal is written in any of them.

## What is open (2026-12-14, about 12:20 AM; the ceiling's item, 5:45 PM)

**Next: the user's first flight at 40 % / 30 %,** read with `python ffb/scffb.py flight`. `scale`
passed at 40 % at 6:32 PM on Dec 14, and its record is `moza.UNITS_CONFIRMED` (it passed at 50 % at
5:17 PM the same day). Not flown at 40 %; a flight at 50 % is likely but not read (*Where it stands*).

1. **Not flown at today's sizes (30 %, since Dec 14, T828) or after tuning;** flown once at 70 % with
   every effect (Dec 14). Rounds 2 and 3 of plan §13.9 are
   the user's flights (F1 to F4 of §13.8), read with `python ffb/scffb.py flight` on the service's
   trace: the logon task starts the service with `--trace` since Dec 14, so every flight after a
   sign-in is recorded. Since T767 a trace file holds one game launch, so `flight` with no argument
   reads the newest launch (an earlier one by its file name); traces are trimmed to 14 days and
   500 MB (the data files below). A launch that never got a snapshot (the telemetry stream off)
   leaves an empty file, the newest: name the flight's file to `flight` then.
2. **`stiffness` plays since stage G-B (Dec 14), flown once at its cap of 25 % (Dec 14), not at
   16.67 %.** (a) **R137** was never put to work: the
   hands-off cross-check was closed on the user's word (Q-H, Dec 14, about 3:50 PM) with no passed
   `offset` record. Were one ever to pass, a unit other than 32767 goes to an Architect with both
   records before the next flight.
   (b) Since T816 (the lead's ruling A2) the `damper` step sends the fixed raws 10,000 and 1,000
   (`DAMPER_COEFFICIENT_RAW`, `DAMPER_SATURATION_RAW`) through `BenchBase.damper_raw`, whatever the
   saturation scale; `test_bench.FullSet.test_R62` passes unchanged. (c) G-C only if plan
   §13.22.9's second row holds. History: the user
   chose, on Dec 14 about 6:05 AM, to measure the unit hands on (plan Q-S, R82). The user
   chose, on Dec 14 about 6:05 AM, to measure it hands on (plan Q-S): planned as plan §13.22; its
   steps `grip` (T769) and `coef` (T770) are built (stage G-A); `coef` ran on the base on Dec 14
   (7:40 AM, "linear"), `grip` never. Review T771 found `grip`'s motor-full fault and four build
   faults; T772 fixed them (plan §13.22.15, on `main` as 4823e55). The user then chose (about
   7:50 AM, plan §13.23) a hands-off `offset` step first (a spring whose center is moved to the
   end of the travel; stage G-O, built by T776 on the fakes, reviewed by T777, its fix
   round T778, T779's re-cut of its ladder for any onset lag, plan §13.23.14, reviewed by T782, and
   T794's fix round, plan §13.23.15), its run K7a (once on Dec 14, 11:37 AM: stopped at its second
   play by its own quiet check, plan §13.23.16), T801's fix round (LG8, LG9, `a804c58`: built on the
   fakes, not reviewed, the lead's check with the grids and T782's probes passed), K7a again (12:44
   PM: "late" at its seventh play; T810 read both records, plan §13.23.17), T813's fix 5
   (LG10 to LG13: built on the fakes, not reviewed), K7a again, then K7
   with the user, then stage G-B (R137:
   `grip`'s unit equals `offset`'s), and G-C only if `coef` reads "linear" and plan §13.22.9's second
   row holds.
3. **Watch in the first flights** (each [verify] in plan §13.19 to §13.21): `ping` at 100 ms on a
   held stick (J3); `gunfire` stage 1 and `boost critical` at the stick's edge; AP1's 0.2 s
   against an airborne power-off; two continuous-spell cases `flight` cannot see (a bed near its
   1 % floor stopped by shared room, one the call budget skipped).
4. **`install` reads nothing back after `/Create`** and has no fallback when the scheduler refuses
   (T1's note). `status` with no service running prints whether the logon task is installed
   (`service.task_word`).
