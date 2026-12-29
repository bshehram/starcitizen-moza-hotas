# `ffb/` - working notes for Claude

The AB6 force-feedback service, `scffb`: a Python process of its own, beside the dashboard, that
reads the game's telemetry stream (through CIG's bridge and the dashboard's reader of it, by import) and the rig's HID
state, and adds short-lived effects to the AB6 base through MOZA's Flight SDK. The base's own Spring
stays the centering; a dead service leaves the stick as it is without one. The human guide is
[`README.md`](README.md). The plan, with every requirement (R1 to R82) and the reasons, is
`.claude/scbot/notes/T693/PLAN.md` (git-ignored; its header lists each amendment and the lead's
rulings); the bench's units, steps and results are [`BENCH.md`](BENCH.md). The dashboard's side (the
band's `FFB` row, the settings part and its window, `POST /api/ffb`) is in
[`../dashboard/CLAUDE.md`](../dashboard/CLAUDE.md), "Force feedback".

Labels as everywhere here: `[seen]` read on this PC (with the date), `[told]` the user's word (as
relayed by the lead), `[ref]` a source named, `[verify]` reasoning or open.

## Where it stands (the ceiling and sizes: 2026-12-19, T1063; the rest 2026-12-14 to 12-19, as dated)

- **The ceiling is 30 % and every effect 20 % since Dec 19, about 11:35 AM: live on the service, flown
  twice that day** (2:07 to 3:04 PM, 684 plays, none missing; 4:44 to 6:09 PM, 463 plays, none missing,
  none false `[seen, flight]`), and settled: "i think 30/ 20 is good lets leave it at that" (6:20 PM `[told]`). Their words `[told, through the lead]`, three changes in one day:
  - 6:39 AM: "cut that hard cap into 20% and trhe soft cap to 10%" (T1046). Flown 10:32 to 10:36 AM.
  - About 10:35 AM, in flight: "the ffb is too weak now. lets revert the max cap percent to be 40% and
    the soft cap to now be 30%" (the numbers of Dec 14, T828). Flown 10:36 to 11:28 AM.
  - About 11:35 AM: "lets adjust the force feel to 30 / 20 instead of 40 / 30 percents".
  - **Our spring's cap follows the size** (the lead's ruling): `limits.SPRING_CAP_PCT` is five ninths of
    `limits.SIZE_PCT`, 11.11 % now (raw 3,641), never over 25 %. So a live spring leaves the other effects
    of its axis the same share at every size. The base's own Spring (75) and Adaptive Centering (40 / 20)
    are the user's Cockpit settings: not written by this service, not changed.
  - **No new `scale` run was needed** (the lead's ruling, T1046): `moza._units_gate` takes a record whose
    raw ceiling is a whole number at or above the present one, so a lowered ceiling leaves the service
    open and a raised one closes it. `UNITS_CONFIRMED` is the 40 % record of Dec 14, 6:32 PM, whose
    ladder sent 1.6 to 40 %. The bench's own gate after `scale` still wants the exact ceiling.
  - **The beds that follow a reading** start at `FLOOR_PCT`, 1 % of torque, a twentieth of a size now:
    `thrust` first plays at a load of 0.2875, `buffet` at q 53,500.
  - **The bench's own sizes follow the caps by formula** (T1063) and send at 30 / 20 what they sent
    before that day (BENCH.md's top note).
- **The mining hum ends when the rock breaks (rule 8 of the firing beliefs, Dec 22, 2026; on the recordings
  and the fakes, not flown).** The user: "the FFB kept going even if laser had stopped running and i had
  to switch modes to get it to stop", and "the laser does cut out on its own when rock breaks" `[told]`.
  Nothing the game sends says that a laser fires, in 5.0 either (`Game.log` neither; `force_feedback`
  still empty) `[seen, Dec 21]`, so `laser` follows a belief kept from the trigger, and the belief never
  heard of the break: on Dec 21 it hummed on for 13 s (1:13:53 PM) and 25 s (11:04:39 AM) after one, until
  a mode change `[seen]`. **The sign:** the burst reaches the shields, a fall of 0.004 to 0.072 with nobody
  shooting; of the 36 falls in Mining mode in the recordings of Dec 19 and 21 the laser's type switch came
  within 2 s after 12, and about 8 were gunfire or flight `[seen]`; that the rest are rocks is `[inferred]`. So `Inputs.shield_level` (new) falling by `BREAK_FALL` (0.003) or more under its highest
  since the belief came on, at 30 m/s or less and with the shields on, ends `laser`, why `broke`. Those
  recordings through the code, old and new: 8 spells end at the break, 0.8 to 25 s sooner, and no other
  spell of Dec 21 moves `[seen]`.
  - **Still missed:** a rock that breaks too far off to touch the shields, and a laser that stops as an
    extraction runs out (most likely Dec 21, 1:15 PM, up to 26 s `[inferred]`). The rocker center, the
    trigger or a mode change ends those. A hit from a gun while the laser fires reads as a break, and the
    hum is then turned over until the next ending.
  - **A pulse is timed to a report, not to the tick:** `RigNow.ab6_ages` / `mtq_ages` give each change's
    age from its place in the HID queue, and a hold timed at both ends is judged at the game's own 0.25 s
    (`SMART_HOLD_EXACT_S`); by the ticks alone it stays 0.30. The user fires both ways, a tap to latch and
    a light hold as a pulse `[told]`: a pulse of 265 ms (Dec 19, 2:42 PM) was taken for a tap and turned the
    hum over for the next presses `[seen]`. None did on Dec 21.
  - Look at first after the next mining flight: `python ffb/scffb.py flight`'s endings in Mining (`broke`).
- **The ship's own operator mode decides which tool the effects follow, not the knob (T1082, Dec 19,
  2026; flown that evening, 4:44 to 6:09 PM, no mining or salvage in it).** Until then the MTQ's mode knob alone decided. On Dec 19 at
  2:39 PM the knob passed 4 and stopped on 5 in the Golem Teach's Special, which has no Salvage mode:
  the ship stayed in MINING (the stream's `operator_mode` in the dashboard's recording) and the salvage
  `beam` played 13 times over 265 s in place of `laser` `[seen]`. Now `model.Inputs.op_mode` carries
  5.0's `actor.state.operator_mode` (one of its ten words, else None) and `effects.seat_mode` turns it
  into the mode: COMBAT and FLIGHT guns, MISSILE missiles, SCANNING scan, MINING, SALVAGE, and
  QUANTUM_NAVIGATION, REFUEL and INACTIVE no tool at all. With no word (not sent, unknown, on foot)
  the knob decides, as before; so it does for TURRET, which says the seat is in a turret's view and not
  what the turret has. What the Golem OX's tractor view sends, SALVAGE or TURRET, is not seen yet
  `[verify]`: either way `tractor` stays live with the knob on 5. A stale or lost stream plays nothing
  and ends every belief, as before. Seen on the recordings of Dec 18 and 19: the word follows a turn of
  the knob by about a tenth of a second, and it moves with no turn at all (MINING, MISSILE, COMBAT from
  the stick's button, 2:23 PM) `[seen]`. That day's trace fed to the new code with the recorded word laid
  in: the 13 `beam` plays are 13 `laser` plays at the same times, nothing else moves; three other
  flights of Dec 18 and 19 are the same with and without the word `[seen]`.

  | What rested on the knob | What it does since T1082 |
  | --- | --- |
  | `laser`, `module`, `jettison`; `beam`, `tractor`; `tool_mode` | Live in the ship's MINING or SALVAGE; the knob's 4 or 5 only with no word (or TURRET). |
  | The six firing beliefs (rules 1 and 5 of plan §13.10.5) | Kept, counted and ended by the seat's mode. A change the stick, the Stream Deck or the game made ends them too. |
  | A press of another detent ends a belief (§13.19.11 V1) | Still so with no word. Under the ship's word the other tool's detent ends nothing (no ship of the fleet has both tools, so the ship ignores it); detents 1 to 3 still end it at once, since a round trip through one inside a read is over before the word can show it. A ship with both tools would miss such a trip by the other tool's detent. |
  | The fire mode (`gunfire`, `missile_launch`) | The ship's word alone: guns in COMBAT or FLIGHT, missiles in MISSILE, neither elsewhere, wherever the knob is. With no word: the knob and js1 4, as before, starting from the ship's last word. |
  | The tractor view | No change by itself: see TURRET above. |
  | `laser`'s period (the FLAPS lever), the speed rule (30 m/s), the ping, the mute by a detent (`MUTED_DETENTS`, empty) | Not the knob's mode, or a rig matter: unchanged. |

  A press inside the tenth of a second before the word arrives is not counted (a trigger pressed that
  soon after a turn to 4): the belief is then off while the laser fires, until the next ending.
  The trace has `op_mode` in `inputs`, and beside `knob` `mode` (`guns`, `missiles`, `scan`, `mining`,
  `salvage`, `none`, or null) and `mode_from` (`stream` or `knob`). `flight` judges by the word and the
  knob, restated, never by the trace's `mode`; a trace from before has no word and is judged by its knob.
- **`touchdown` plays at the contact since T1082 (flown Dec 19, 4:44 to 6:09 PM: right at 4 landings of
  4 `[seen, flight]`); before, it played in the air at every landing.** The
  rule waited for the radar altitude to reach the height learned while `landed`. In the traces of Dec 17
  to 19 (21 landings: the Golem OX, the Golem Teach's Special, the Origin M60) the altitude reads 1.4 to
  2.7 m on the ground and goes on down to 0.0 to 0.5 m in the air before the gear touches, so the 17
  bumps that came before a landing came 0.5 to 3.0 s early, with the ship still sinking; 4 landings had
  none, and one bump had no landing within 8 s `[seen]`. And `landed` turns true while the ship still sinks, 0.06 to 0.53 s before it stops `[seen]`:
  the plan's F4, "2 to 3 s after contact" `[ref]`, does not hold here. So the bump now plays when
  `landed` goes from false to true with the gear DEPLOYED and a sink of 0.3 m/s or more in the last three
  snapshots; the shapes, the size, the slot and the 1 s gap are the same. No altitude is read, so a pad
  inside a station (-54 m while landed, Dec 18) and a ship's first landing bump too. The learned heights
  have no reader any more: the learning is gone, and `ffb/data/learned.json` is neither read nor written.
  `flight` called only some of those plays false because it started from the `learned.json` of now, which
  was written after them; it reads no such file now. A trace from before T1082 (no `mode`) is not judged
  on `touchdown`; a new one is judged at `landed`.
- **MOZA's SDK stays the way this service drives the base** (the user, Dec 19, about 6:40 AM: "we should
  absolutely contrinue to use Moza SDK as much as possible i dont thik CIG will ever supersede that
  unless iuts something super specific to SC that we missed") `[told, through the lead]`. CIG's SDK is
  our source of the game's telemetry; for force it is looked at only for something specific to Star
  Citizen.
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
  below. Flown at 30 % from the evening of Dec 14 to Dec 18 (the reads below; root `CLAUDE.md` section 6,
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

## The stream: CIG's bridge, its port, and why it is missing (plan T1009 stage S7, Dec 19)

CIG's Star Citizen SDK is the only way to the game's telemetry here, as in the dashboard
(`../dashboard/CLAUDE.md`, "How the stream reaches the page"; why: `../dashboard/DECISIONS.md` TM-30).
Nothing in this service connects to the game, decodes its messages or reads its passphrase. Flown on 5.0
LIVE on Dec 18 with our own reader of then (245 plays, 0 missing, 0 false **[seen]**; the user: "working
well" **[told]**); on Dec 19 the bridge ran beside that reader for a whole session, 1,983 pairs of
snapshots, every one the same **[seen]**, and the settings went to the bridge alone at 6:29 AM. Not yet
flown on the bridge alone.

- **The reader:** `sources.Stream` holds one `SdkReader` of the dashboard's
  (`dashboard/scdash/telemetry_sdk.py`: CIG's client, run as `scsdk/bin/scbridge.exe`, which reads the
  passphrase itself), made with the LIVE folder `_live_folder()` gives, `game_running` from `Game`,
  `fields=False` and the port rule's port; `latest()` passes through. The bridge is held in a job object, so
  it ends with the service however that ends (`../dashboard/CLAUDE.md`, "A bridge never outlives its
  service"); a job that fails is one `stream: ...` line in the log. With no LIVE folder found no reader is
  made: a `sources.NoFolder` stands in (no process, no thread, no reading, state `no game folder`; until
  T1155 a `NoBridge` with the state `no bridge`, which told nobody what was wrong).
- **The game's folder** (T1155, Dec 25): `sources._live_folder()`, the dashboard's one function
  `config.live_folder` with the settings of `dashboard/data/config.json`, so in the dashboard's order: `live`
  there, `SCDASH_LIVE`, the repo's place in the game install (no command of `scffb.py` has `--live`). Until
  then config.json was not read, so a clone outside the game folder found nothing. A folder that is not
  there, or holds none of `sources.LIVE_MARKS`, counts as not found: a typo, or `StarCitizen` for
  `StarCitizen\LIVE`. While it is missing it is looked for every `RETRY_S`, and the stream is made as soon
  as it is found, with no restart.
- **The port:** the settings' `stream_port` when set, else the game side's `port` (1024 to 65535,
  from `user.cfg` or the environment `[PTU build 13461600, provisional]`), else 2942. The game's side is
  `telemetry_auth.read_switches(live)` (the switches and the port, never the passphrase), through
  `sources.switches_side`; it is asked when the stream is made (at each game launch, after `_to_idle`) and
  when the settings are read again (`Stream.set_port`), not every tick; the reader is told only when the
  port in use changes, and then restarts its bridge once.
- **`status.json`'s `sources.stream_why`:** `refused`, `off in game` (`sources.STREAM_WHYS`: the game
  refused the passphrase, wants one and none was found, or asked to slow down; its telemetry service is
  off) or `no bridge` (plan R-S11: the bridge is not built, its hash or its SDK pin differs from
  `scsdk/bin/build.json` and the manifest, its layout fails, or it exits three times in a minute) or
  `no game folder` (above), else null; `sources.WHY_WORDS` is the four. Asked of `Stream.why()` (one
  `status()` call, never raising) at most every `service.WHY_S` (1 s) and only while the state is `waiting` / `stream`; null in every other
  state. A changed word is written at once and logged (`stream why=refused`, `stream why=no_bridge`,
  `stream why=-`). **No new state, no gate, nothing that mutes or scales an effect:** the state stays
  `waiting`, `why` stays `stream`, and force feedback stays on (the user, Dec 14). `python ffb/scffb.py
  status` prints it on the line under `stream_age_ms`. The dashboard (`dashboard/scdash/ffb.py`,
  `STREAM_WHY_TEXTS`) has a sentence for each of the four, and for null, an unknown value or a status
  without the key "Waiting for the game's telemetry stream."; the word stays "No stream".
- **No fallback:** with `no bridge` there is no snapshot, the service waits on `stream` and nothing older
  plays. `python tools/scsdk.py build` makes the bridge (game closed).
- **`stream_source`** chose between two readers until stage S7. A `settings.json` that still has it, with any
  value, loads as if it were not there (not counted as unknown), and the next `set` writes the file without
  it. `status.json`'s `sources.stream_source` is always `sdk`.
- **The fence:** under `SCFFB_TEST` a real `SdkReader` is refused (`Fenced`); a test hands in a stand-in as
  `reader`, and a game side as `side`.

**CIG's own force feedback data is empty.** The stream's messages have a `force_feedback` part; CIG's telemetry
page calls it "Not filled yet" `[ref, read Dec 19]`, and 0 of the 57,253 frames of that morning's capture had it
`[seen, Dec 19]`. So the effects stay worked out here, from the ship's readings. MOZA's SDK stays the way this
service drives the base; CIG's is looked at for force feedback only where it has something specific to Star
Citizen (the user, Dec 19, about 6:40 AM) `[told]`.

## A rig or a copy that is not the user's (T1155, Dec 25, 2026)

The repo was posted publicly that day, and two things stopped a stranger without a word of why. Tests:
`tests/test_stranger.py`.

- **No MTQ is needed.** `Rig.read()`'s `ready` needed the MTQ's knob, from when a detent muted; without
  the throttle the service said `waiting: rig` for good. Now it needs the knob only while
  `limits.MUTED_DETENTS` or `limits.SWITCH` is set (neither is), so if a rig mute comes back a knob that
  cannot be read is again not ready (fail closed). `waiting: rig` is left for a PC whose HID reader cannot
  be made. The seat's mode comes from the ship's own word (T1082), so what follows the AB6's buttons
  plays. What needs the MTQ does not: what the bindings have on it (on the user's rig the jettison thump,
  A1, and the `beam` hum of the left and right salvage heads, A2 and A3); the laser's hum keeps `LASER_PERIOD_UNKNOWN_MS` with no lever to read; and with
  no word from the ship and no knob (a turret's view) no tool is live. Unplugged in flight, a belief that
  came from an MTQ button ends (`beliefs` rule 3) and the rest plays on; plugged in, it is read within
  `RETRY_S`. Which buttons an AB6 without the MHG grip, or with another grip, gives is not known.
- **On an AB9** (two Reddit users told the user, by Dec 29, 2026, that it works on theirs, with the strength turned down further
  than on an AB6) **[told, second-hand]**: `moza.py` opens the first flight base the SDK lists, whatever its model, so the force
  plays. Its buttons are read since T1220 (next section); no AB9 owner has flown that yet. With no master strength set it
  starts at 50 (*An AB9 starts at 50*, below).
- **With both devices there nothing changed.** The six traces of Dec 24 and 25 (396,670 snapshots) through
  the whole service, before and after: every tick's state, every command and every stop the same **[seen,
  Dec 25]**; and with the MTQ taken out of them the same 25,004 sends, where the old code waited throughout.
- **`status` says what is not there and what to do:** `status.json`'s `notes`, a list of the fixed sentences
  of `service.NOTES` (a word for each thing waited for, and `no mtq`, which nothing waits for), empty when
  all is there. The folder and the bridge's file are looked at when the service starts, the game running or
  not (`sources.setup_missing`; again every `RETRY_S` only while one is missing), and `status` prints those
  two when no service runs. `sources.mtq` says whether the MTQ is read. Words only: no gate reads them.
- **`run` and `status` speak to a person** (T1158, the same day). `run` prints two lines before the console
  goes to the null device (`service.RUN_LINES`: it runs, what ends it, where to ask), flushed first, since a
  live run's console ends in `make_service`; with `--background` (the logon task) nothing, as before.
  `status` prints the state in a sentence (`service.SAYS`, one for each pair of the dashboard's `ROWS`, whose
  facts they are: `test_stranger.PlainWords` compares the pairs, so a new state needs both), its raw words in
  brackets (the ones the README's table lists), then that it is switched off when the state stands before that
  one (`idle`, `waiting`), then the `notes`. **`status --json` is the status file as `status` printed it until
  then**: nothing in the repo parsed it but three tests, and anything that will takes `--json`. The dashboard
  reads the file itself. Words only: no strength, gate, effect or timing changed.

## Which button does what (T1220, Dec 29, 2026)

Nine effects follow buttons. Until T1220 their numbers were the user's own, constants in `effects.py`, and only an
AB6 was read, so they were silent on any other rig. Now the service reads the player's bindings, and since stage S2 the
buttons of up to two more joysticks (*The other joysticks* below). Tests:
`test_bindings.py`, `test_effects_buttons.py`, `test_buttons.py`, and `test_riginput_watched.py` in `dashboard/tests/`.

- **The source** is the game's saved profile, `<LIVE>/user/client/0/Profiles/default/actionmaps.xml`, with the
  game's stock joystick inputs where it is silent (`bindings.STOCK`, held to the tracked catalog by a test: a
  patch that moves one fails it) **[game]**. The game writes the file at a profile load and at its quit
  **[seen]**; whether also after a rebind in the Options menu is not known **[verify]**. `sources.Bindings` looks at it
  with one `os.stat` at most every `BINDINGS_EVERY_S` (5 s) and reads it only when its size or time moved.
- **The user's own rig is unchanged:** `MOZA.xml` and their saved profile both give exactly `effects.BUILTIN`, the
  old constants (a test holds the first to it) **[seen, Dec 29]**; and the 11 traces of Dec 27 and 28 (384,347
  snapshot lines) through the whole service give the same decision at every tick and the same base calls as the
  commit before (`5c4fe8e`), with that profile, with none, and with the MTQ taken out **[seen, Dec 29]**. One rule is
  wider on purpose: guns group 2's button held alone plays `gunfire 2`; on the MHG it is the trigger's second stage,
  held without the first in none of those lines.
- **Which map is in force** (`service.button_map`, asked every tick right after the rig's read): the profile's;
  with none ever read, `BUILTIN` on an AB6 or with no base held, and the empty map on an AB9. A profile that reads
  but does not name the AB6 that is held, one that names no known device included, leaves `BUILTIN` on it (the
  lead's ruling; on an AB9 such a map is empty by itself). A file that goes or stops reading leaves the last good map.
- **Two bases in one profile:** both have the slot `ab6`, so the map is derived for the one that is held
  (`Rig.base`) with the other's id left out (`sources.slots_for`), and again when that changes; with none held both
  stay in. An AB6 is always the base when one is there.
- **The AB9** is 346E:1000 **[told, an owner's `Game.log` line]**. Its HID descriptor was never seen here **[verify]**: the
  reader watches the buttons the bindings have on it (`Bindings.ab9_buttons`, riginput's `watched`), so each press of those is
  seen in order even without a run of 128 buttons, and it gives no ages, its report period not being known. When that set
  changes the rig is closed and made again at the next tick. An AB6 and an MTQ are opened and read exactly as before.
- **Said where:** `status.json`'s `base` and `buttons` (words and role names, never an id, a number or a path: a test), the
  notes `no bindings` and `silent buttons`, one log line a change (`bindings read: 17 followed, 0 silent`), and `python
  ffb/scffb.py buttons`, which prints ids and numbers but no path, serial or device name. A role is silent only when none of
  its actions is followed. Under the fence `Bindings` looks at no file.
- **The game's write comes first:** the file is opened sharing read, write and delete (`scdash.winutil.open_shared`; no
  `ctypes` here, R16), and closed before it is parsed, about 0.06 ms in the middle case **[seen, Dec 29]**. While it is open the
  game can write it, or rename or delete it and put another there. What Windows refuses whatever we share is a rename over an
  open file (`MoveFileEx`, `os.replace`) **[seen]**; how the game writes the file is not known **[verify]**.
- **Not read:** a third other joystick, a hat, an axis, two inputs together, two devices of one id.
- **The flight reader judges by the user's profile only:** `flight.py` holds its own copy of the user's button numbers and
  takes gunfire from the trigger alone, and a jettison from a hold of 0.25 s; `replay` runs on `BUILTIN` and `BUILTIN_MODES`; the
  trace does not say which map or modes were in force. So on a trace from another rig the reader would call that player's gunfire,
  launches and laser false, and a replay would leave them out.

### The other joysticks (stage S2, Dec 29, 2026)

A button on another maker's throttle or on a second stick is followed too. **No stick of another maker was ever opened by
this reader:** everything here was run over stand-ins, and what a real one does is not known **[verify]**. Tests:
`test_bindings_extras.py`, `test_effects_more.py`, `test_rig_more.py`, `test_service_more.py`, and `test_riginput_loose.py` in
`dashboard/tests/`; `bindings_fixture/ab9_and_three_others.xml.txt` has the shape of the first tester's profile, its ids invented.

- **The slots** are `x1` and `x2` (`bindings.EXTRA`), beside `ab6` (the base's) and `mtq`. `bindings.extras` gives them to the two
  lowest joystick numbers of the profile that are another joystick: with an id, no base's and not the MTQ's (a base that is not
  held included, so it is asked with the whole of `sources.SLOTS`), that no other instance has, and with a button of a role on
  it as `derive` reads one, a stock button of joystick 1 included. A third is `another device`. Two sticks of one id get none
  and say `two devices of one id` (`bindings.doubled`): such an id never reaches the map, the plan or the reader.
- **The plan** is `Service._rig_plan()` and nothing else says it: (the buttons bound on an AB9, {slot: (id, its buttons in the map in
  force)}), the second half empty with the built-in map. The rig is made with it, and closed and made
  again when it changes, at most once in `RETRY_S`: where the map comes from can turn with a base that comes and goes, and nothing
  may open and close devices tick after tick beside the game.
- **The user's own rig:** `MOZA.xml` and their saved profile name the AB6 and the MTQ alone, so the second half is empty, the reader
  is made with the two tables it had, never hears a slot's name, and `RigNow.more` is None (R-U2, tests). The 12
  traces of Dec 27 to 29 (390,242 snapshot lines) through the whole service give the same decision at every tick and the same base
  calls as the commit before (`351ffb7`), five runs a trace **[seen, Dec 29]**.
- **The read:** each slot is read as the MTQ is, after the base, into `RigNow.more`: `{"x1": (held, pressed, changes, ages)}`, the ages
  always None (rule 6 then times a hold on the tick clock), all four None while the device is not readable. One read looks for
  one slot at most, since a look lists every HID device of the PC, and one not found is looked for again after `RETRY_S`. The
  order of a read's presses is the base's, the MTQ's, `x1`'s, `x2`'s (`effects.DEVICES`).
- **The loose reader:** riginput refuses a device that lacks one of its watched buttons, which cost an AB9 with one odd binding all of
  its buttons. For the names in `HidBackend(loose=)`, the AB9 and the slots, such a button is left out and the device opens with
  the rest: a button no cap declares, one in another report than the most of them, one with no single place in its report;
  with none left the device's lowest button is watched. `unwatched(key)` names them, and `Rig.left` keeps them. The AB6 and the MTQ are
  never loose, and the dashboard gives no `loose`.
- **Two words more** (`service.unread`), while a base is held, for a role the bindings follow of which no button is read:
  `device not read` (one of its buttons is on a joystick not held) and `no such button` (the devices are read and have none of
  them). They stand in `status.json`'s `buttons.silent` in the outcome's place, the role leaves `followed`, and the note `silent
  buttons` is said. `buttons` prints them too, a line for each joystick of the plan, and `not on this device: buttons 40, 41` under
  a device, the base included.
- **The trace** has `rig.more`, `{"x1": {"held": [...], "pressed": [...]}}`, only when the rig follows another joystick, and
  `rig_from_trace` gives it back: slots and button numbers, never an id. A line of a rig with none is the bytes it was.
- **Left out on purpose** (plan T1220 section 5.8): telling two devices of one id apart; two devices of one id of which the profile
  names one (the reader reads the first it finds, until the game's next write names both); a third other joystick (the reader holds
  four devices); and another rig's trace: `scffb.py replay` and `flight.py` stay on the built-in numbers, as the last point above says.
- **Whether the game's button number is the device's own** cannot be known here. If it is not, the wrong button plays, or none, and
  the player can name the right one (next section).

### A button the player names (stage S5, Dec 29, 2026)

For what the bindings cannot say: `set buttons.<role> <value>`. Tests: `test_settings_buttons.py` (the file) and
`test_service_own_buttons.py` (the service). The user's file names none, so his rig, his `settings.json` and what
`status` and `buttons` print are what they were.

- **In the file:** `"buttons": {"guns1": "base:3", "module": "js2:14,js2:15", "ping": "none"}`, a role of `settings.BUTTON_ROLES`
  each, written only when a role is named. A value is `none`, or one to eight pairs joined by commas, `base:N`, `mtq:N` or
  `js<K>:N` (N 1 to 128, K 1 to 64); one pair for a role of `ONE_PAIR_ROLES`. An entry of another shape is left out and
  counted as unknown, and the file stays valid. `set` refuses such a value and writes nothing; `auto` takes the entry out.
- **Over every map** (`service.with_own`, each tick right after `button_map`): a role named there gets exactly what its pairs come
  to, with a map from the bindings, the built-in one and the empty one; every other role keeps its own. The mode of a press stays
  the action's.
- **What a pair comes to** (`service._slot`): `base` is the slot `ab6`, whatever base is held and with none held; `mtq` the MTQ;
  `js<K>` is what the saved bindings say joystick K is (`Bindings.slot_of`): the base while it is the one held, the MTQ, or `x1` or
  `x2`. A joystick named there needs no action on it to get a slot (`Bindings.look`'s `also`), but there are still two, for the
  lowest numbers: naming a low one can push another out. Dropped: a `js<K>` with no bindings read, of no such joystick, with no id,
  of an id that two have, of a base that is not held, or past the two slots.
- **The reader's plan** (`service.rig_plan`): the first half has the buttons named on an AB9 too, as `base:N` or by its joystick
  number; the second half is the other joysticks that have a button in the map in force, whatever that map comes from, so a
  joystick is read for a setting alone and no longer read when a setting took its last button away.
- **The words:** such a role leaves what the bindings said of it. It is followed, or `device not read` / `no such button` as any
  role, or silent with `off by your setting` (given `none`; no note is about it) or `setting not followed` (nothing left of what
  was named; the note `silent buttons`). `buttons` prints one line for it, its source `your setting`, and takes `--data` to
  read another folder's settings; the log line ends in `, 2 by your settings`.
- **Within `RETRY_S` of another change of the plan** the map is the new one and the rig still the old: if the slots moved between two
  joysticks, a button of the wrong one can play for up to 10 s (the guard of stage S2, kept).

### How the press works (stage S3, Dec 29, 2026)

The seven roles of one action each whose effect goes by how the press works (`MODE_ROLES`: the mining laser, the five salvage
toggles, the jettison) follow the activation mode their binding has in the game: `Line.mode`, the rebind's own, else the stock one.
`bindings.modes(lines)` gives them, `effects.set_modes` puts them in force in `State.modes`, beside the map, and the service hands
them over with a map that comes from the bindings, `BUILTIN_MODES` with any other. The user's answer D2 (Dec 29): the salvage hums on
A2 / A3 follow the press. Tests: `test_effects_modes.py`.

| Role | Mode | What it does |
| --- | --- | --- |
| a toggle | `press`, `tap`, `double_tap`, `delayed_press` (`FLIP_MODES`) | each press flips it, and no release ends it |
| a toggle | `hold` | on from its press to its button's release, however short |
| a toggle | `smart_toggle`, none, any other word | rule 6 of `beliefs`, as before: a press flips it, and the release of a hold of 0.25 s or more that turned it on ends it |
| the jettison | `delayed_press` | once a hold, as it reaches 0.25 s, as before |
| the jettison | anything else, none too | at its press |

- **On the user's rig one thing moved:** A2 and A3 are on `press` since Dec 18, and until this stage a hold of one past 0.25 s ended the
  left or right salvage hum at its release; by the game's file the beam goes on there (`press` fires once, at the press) **[game]**, which
  nobody has watched on A2 / A3 yet (root `reference/ISSUES.md` item 40). The other five are as they were. `BUILTIN_MODES` is what
  `MOZA.xml` gives (a test). The 12 traces of Dec 27 to 29 (390,242 snapshot lines) through the whole service give the same decision at
  every tick and the same base calls as the commit before (`74e3823`), five runs a trace; neither key is held in any of them **[seen, Dec 29]**,
  so the change itself is shown by the tests alone and not yet flown.
- **Not modeled:** the 0.25 s of `tap` and `delayed_press`, and the second press of `double_tap`, on a toggle: each flips at its press.
- A changed mode ends that role's hum (why `lost`) and forgets a jettison's hold, as a moved button does. Nothing of the modes is in
  `status.json`, the trace or the `buttons` printout.

## An AB9 starts at 50 (T1220 stage S3, Dec 29, 2026)

The user's answer D1: "a new AB9 starts at 50", however the program was installed. By MOZA's figures the AB9 peaks at 12 N·m and the
AB6 at 6 **[ref, MOZA's support pages, Dec 29]**, and a strength is a percent of the base's own torque. While the settings name no master strength, the
master in force is the base's own start, `settings.BASE_START`: 50 on an AB9, 100 on anything else. A file that names one, 100 too, is
obeyed on every base; an invalid file is off as before. Tests: `test_master_start.py`.

- **"Name no master":** there is no `settings.json`, or its `master` is absent or not a number. `set` writes `"master": null` when it
  changes another key and none was named: it writes the whole file, and the dashboard's page writes through it, so a first
  `set gunfire.on false` would else have named 100 and doubled the force unasked. `set master N` names it. A file that names one is
  written byte for byte as before.
- **In memory only:** the service writes no file for it. `Service.settings` is always the settings in force (`settings.in_force`), made
  again after each look at the file and, before the governor's tick, after each look at the rig, so no tick goes out at 100 with an
  AB9 held. `status.json`'s `master` is the one in force. The log says `master 50: the AB9's start (none is set)`, and
  `master N: the AB9's start ends` when it no longer counts; nothing on a PC that never had an AB9.
- **Which base** (`settings.start_base`): an AB9 when it is held, was last held in this run, or was ever listed by Windows, beside an AB6
  too (review T1236: the reader may call the AB6 the base while the SDK opened the AB9); else the one held, else the one last held.
  `Rig.base` is the HID reader's word and the SDK plays without it, so a reader that refuses the AB9, or loses it for a moment, must
  not put it at 100. `sources.usb_seen` asks the registry for one key (`HKLM\SYSTEM\CurrentControlSet\Enum\USB\VID_346E&PID_1000`, read
  only, the installer's own test), at most every `SETTINGS_S` and only while no master is named; a yes is kept for the run, so a look
  that fails later changes nothing. Under the tests' fence the registry is not opened.
- **The flight reader** takes the master the same way, with no base held (`flight._settings_now`), so its sizes agree with the
  service's. `replay` does not: with no master named it runs at 100.
- **Known limit:** the dashboard's page shows 100 for a master that is not named while this service is not running; it has no
  status to read then.
- On the user's PC nothing moved: their file names master 100, and Windows never listed an AB9 there **[seen, Dec 29]**.

## Module map

| File | What it does | Pure? |
| --- | --- | --- |
| `scffb.py` | The entry script: a dispatcher that imports only the module of the command asked for (`run --dry` never imports `moza.py`). Exit 0 done, 2 usage, 3 lock held, 4 SDK file mismatch. | - |
| `scffb/limits.py` | Every safety constant (below). Read as `limits.NAME` at the moment of use, so a test's patch reaches every user. | constants |
| `scffb/base.py` | The base protocol, `check_command` (the single list of refusals: the cap, the duration), `FakeBase`. | yes |
| `scffb/moza.py` | The only module that loads MOZA's DLL (`ctypes`): `MozaBase` (the service's), `BenchBase` (the bench's, the one class with a constant push and a damper, R4), `raw()` (each field's raw ceiling), the reads (`info()`, `torque()`), the gates `UNITS_CONFIRMED` and `SPRING_CONFIRMED`. | no |
| `scffb/hold.py` | The machine's one hold for a sending base (`%LOCALAPPDATA%\scffb\hold.lock`, or `SCFFB_HOLD`). | no |
| `scffb/sdkfile.py` | The pinned manifest, the hash check through the handle that is loaded, `sdk fetch` and `sdk verify`. | no |
| `scffb/model.py` | A stream snapshot to the `Inputs` the effects and the gate read. Since stage B2 of plan T1009 (Dec 18) 5.0's own master mode and quantum state decide `master` and `jump` when the stream sends them (`master_field`, `jump_field`; `master_from` and `jump_from` say "stream" or "rule"), the rules when it does not, as in the dashboard (`../dashboard/DECISIONS.md` TM-29). `op_mode` (T1082) is the ship's own operator mode. | yes |
| `scffb/effects.py` | Inputs, the rig's state and the settings to the wanted commands, one function per effect; the seat's mode (`seat_mode`: the ship's word, else the knob, T1082), the rig stand-ins (gunfire, missile launch, mining and salvage beliefs, the ping), the cues' chooser. Which button of which device does each job is `State.buttons` (T1220): `BUILTIN`, the user's rig, until `set_buttons` puts another map in force; the button constants above it only build `BUILTIN`. Sends nothing, keeps no clock. | yes |
| `scffb/bindings.py` | The game's saved profile to the button map (T1220): the roles, the actions behind them, the stock inputs, `read`, `derive`, and which other joysticks get a slot (`extras`, `doubled`). Opens the one file it is given, no device; imports nothing of `scffb`. | no (one file) |
| `scffb/governor.py` | The gate, the caps, the per-axis stacking by rank, the refresh, the call budget, the fault latch; the only caller of a `Base` (bench aside). | yes |
| `scffb/sources.py` | The game's and MOZA device service's processes, the rig's HID (every press of each device; the MTQ may be missing; the base an AB6 or an AB9, `Rig.base`; up to two other joysticks, `RigNow.more`), the saved bindings (`Bindings`, T1220), the game's folder, the telemetry stream (`Stream`: one `SdkReader` over CIG's bridge, the port rule, the word for why it is missing). | no |
| `scffb/settings.py` | `data/settings.json`: defaults, validation, clamping, the whole-file write; whether a master is named, and the base's own start while none is (`load_named`, `in_force`); the buttons a player names (`parse_buttons`). | no |
| `scffb/service.py` | The loop and its states, the lock, `status.json` (its `notes`: what is not there and what to do), the logs, the trace, the replay; which button map is in force (`button_map`, `with_own`), and what the rig is made with (`rig_plan`); `run`, `status`, `stop`, `set`, `replay`, `buttons`. | no |
| `scffb/task.py` | The logon task (`install`, `uninstall`), `schtasks` by full path, the account by its SID. | no |
| `scffb/probe.py` | Reads the SDK's devices, the base's settings and the rig once; refuses while the game runs. | no |
| `scffb/bench.py` | The bench (`bench --step NAME`, `--from`, `--judge`): hands off, but for `grip`, the one step with the user's hand on the stick (plan §13.22, run only by name, as its hands-off partners `coef` and `offset`, §13.23). | no |
| `scffb/flight.py` | A flight's trace and effect log to each effect's plays, false and missing plays, the stick's movement. No device. | no |
| `scffb/centering.py` | How the stick returns to center (`centering`): bench records' `scale` step and traces' stick lines to the pull by deflection, the returns' times and the hands-off center, before and after. No device (T835). | no |
| `sdk/`, `sdk_manifest.json` | `MOZA_SDK.dll` 1.0.0.6, committed unchanged (nothing of MOZA's forbids it, `sdk/MOZA-TERMS.txt`), and its pin. | - |
| `tests/` | The suite; `scffb_testlib.py` sets the fence, holds the pins of the two caps and runs a test at fixed caps (`at_caps`, its child processes too, through `child_caps/`). | - |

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
     the trail here, in BENCH.md's top note, the README, root `CLAUDE.md` and `reference/ISSUES.md` item 37.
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
(written by `set`, which the dashboard runs), `log/scffb-YYYYMMDD.log` and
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

## What is open (2026-12-14, about 12:20 AM; the ceiling's item, Dec 19)

**The two caps are settled at 30 % / 20 % (the user, Dec 19, 6:20 PM `[told]`): don't propose another change. Next:**
a mining flight with rule 8 (the hum ends as the rock breaks, above). The tools by the ship's own word (T1082)
were flown in the mining of Dec 21 `[seen, the effect log]`.

1. **Flown twice at today's sizes (20 %, since Dec 19, about 11:35 AM) and kept by the user's word;** flown at 30 % from Dec 14 to 19,
   at 10 % for four minutes on Dec 19, and no
   effect tuned one by one. Rounds 2 and 3 of plan §13.9 are
   the user's flights (F1 to F4 of §13.8), read with `python ffb/scffb.py flight` on the service's
   trace: the logon task starts the service with `--trace` since Dec 14, so every flight after a
   sign-in is recorded. Since T767 a trace file holds one game launch, so `flight` with no argument
   reads the newest launch (an earlier one by its file name); traces are trimmed to 14 days and
   500 MB (the data files below). A launch that never got a snapshot (the telemetry stream off)
   leaves an empty file, the newest: name the flight's file to `flight` then.
2. **`stiffness` plays since stage G-B (Dec 14), flown at its caps of 25 and 16.67 %, not at
   11.11 %.** (a) **R137** was never put to work: the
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
