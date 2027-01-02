# `ffb/`: the earlier ceilings, the bench and the flights

The evidence: what was built, benched, tuned and flown, the `grip` and `offset` steps, each flight read.

Moved word for word out of the always-loaded notes of `ffb/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `ffb/`; only the targets of relative links were rewritten for this folder.

Sections:
- Where it stood: the earlier ceilings, what was built, benched, tuned and flown
- The bench's later rulings

## Where it stood: the earlier ceilings, what was built, benched, tuned and flown

- **The ceiling was 40 % and every effect 30 % from about 5:45 PM on Dec 14 to Dec 19 (task T828), and for an hour that day;
  `scale` passed at 40 % at 6:32 PM (`ffb/data/bench/bench-20261214-183200.json`: `found` 32767, E y
  33,071 x 28,299, periods 101.5 / 100.7 ms) `[seen]`, and its record is `moza.UNITS_CONFIRMED`.**
  After the user raised Adaptive Centering to 40 / 20 (about 7:12 PM), `scale` failed at 7:13 PM ("E
  25226 on x, under 26000", `bench-20261214-191335.json`) `[seen]`, which led to ruling T836.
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
  The user's words on the spring that evening: "i think the spring main setting should stay constant
  i enjoy the auto centering feel when i let go of the stick" `[told, through the lead]`. That
  centering is the base's own Spring, which the service never writes; our `stiffness` cap stayed at
  16.67 % then. The `effects` step went to its own cap of 5.0 (`EFFECTS_CAP`, 7.5 before) so that
  every stack stops what it stopped before (the lead's ruling A2).
- **The ceiling was 50 % and every effect 46.67 % from about 4:25 PM on Dec 14 (task T823) until
  T828 that evening:** after their first flight with every effect, at 70 % under 75 %, the user found
  it "super intense ... it was making my desk shake too much" and picked "Scale all by 2/3" `[told,
  through the lead]`; `scale` passed there at 5:17 PM (`bench-20261214-171719.json`) `[seen]`. The same
  change opened the governor's `pilot` key for a crew seat (`limits.SEAT_ROLES`; the safety table has
  the user's words).
- **Built:** the service with 33 effects, the bench, the flight reader and the logon task's code
  (stages B1 to E6 and E7a/b of the plan, each with its tests). The effects are the 14 of plan
  §13.4 (flight and combat), the 6 of §13.10.4 (mining and salvage) and the 13 of §13.16 (the radar
  ping, eleven cues on the shared slot 24, the jump tunnel, the ground rush); the names are
  `effects.EFFECTS` and `settings.NAMES`. Every effect was 70 % of the base's full torque (raw
  22,937) under a 75 % ceiling (raw 24,576), the user's numbers of about 6:28 PM on Dec 13 `[told]`,
  until the changes above.
  **`stiffness` plays since stage G-B (T812, Dec 14), not yet flown:** the spring's unit was measured
  hands on by `grip` (K7, 2:13 PM, `ffb/data/bench/bench-20261214-141337.json`, passed: `found` 32767,
  `sat_raw_max` 8,192) `[seen, BENCH.md]`, so `moza.FULL_SCALE["saturation"]` is 32767,
  `SATURATION_CEILING` 8,192 (a true quarter of torque, `SPRING_CAP_PCT` 25.0; 5,461 and 16.67 from
  T823; since Dec 19 five ninths of the size, 3,641 and 11.11 now) and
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
  sender harmless. Nothing at an effect's full size (70 % then, 20 % now): the bench stays at 7.5 % hands off.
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
  16,384 before, and less only under a ceiling of less than 25 %); stage G-B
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
  below. Flown at 30 % from the evening of Dec 14 to Dec 18 (the reads below; root `AGENTS.md` section 6,
  item 37). Flown at 10 and again at 30 % on the
  morning of Dec 19. **Not flown at 20 %.** Benched is not flown, and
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

## The bench's later rulings

- **The bench's leftover safety items (ruling T831, task T833, Dec 14, about 7:10 PM): built on the
  fakes, reviewed (T838, Dec 15: pass, three low findings, F-a fixed by T845), never run on the
  base.** The bench's raw saturation ceiling went to 8,192 (16,384
  before) and `grip`'s phase C ends "ceiling" rather than ask for more; a raw spring counts its true
  share of torque in the bench's per-axis sum; `grip` refuses to start under a ceiling its largest
  send would cross (exit 7, the next bullet); `--judge` prints a stored failure of `coef` and `spring`; `spring` and `coef`
  stop at the first spring play over 1.25 times its baseline and 0.5 % of travel more (BENCH.md).
  It changes nothing a bench step sends at the measured unit (the five steps' fake send logs equal
  call for call before and after) and nothing of the service.
- **`grip`'s refusal judges its largest send since task T845 (Dec 15; the lead's ruling on review
  T838's F-a): built on the fakes, not reviewed, never run on the base.** `grip_refusal` refuses
  (exit 7, before any line or command) when the largest raw saturation `grip` may send
  (`grip_largest_raw`: 8,192, 25.0008 %, at the bench's ceiling) counts over `limits.HARD_CAP_PCT` by the
  per-axis sum's own count and test (`raw_spring_share`, which `Bench.spring_raw` now sends by), or
  when the saturation's unit is not set. It refuses at a ceiling of exactly
  25.0 %, and not as shipped: under 25 % the bench's ceiling goes down with the hard one (BENCH.md, the
  `grip` section).
