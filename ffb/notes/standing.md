# `ffb/`: where it stands and what is open

The ceiling and sizes as they are and how they came to be, how the mining hum, the operator mode and `touchdown` work, and the open list.

Moved word for word out of the always-loaded notes of `ffb/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `ffb/`; only the targets of relative links were rewritten for this folder.

Sections:
- What the folder is (the old file's opening)
- Where it stands (the ceiling and sizes: 2026-12-19, T1063; the rest 2026-12-14 to 12-19, as dated)
- What is open (2026-12-14, about 12:20 AM; the ceiling's item, Dec 19)

## What the folder is (the old file's opening)

The AB6 force-feedback service, `scffb`: a Python process of its own, beside the dashboard, that
reads the game's telemetry stream (through CIG's bridge and the dashboard's reader of it, by import) and the rig's HID
state, and adds short-lived effects to the AB6 base through MOZA's Flight SDK. The base's own Spring
stays the centering; a dead service leaves the stick as it is without one. The human guide is
[`README.md`](../README.md). The plan, with every requirement (R1 to R82) and the reasons, is
`.claude/scbot/notes/T693/PLAN.md` (git-ignored; its header lists each amendment and the lead's
rulings); the bench's units, steps and results are [`BENCH.md`](../BENCH.md). The dashboard's side (the
band's `FFB` row, the settings part and its window, `POST /api/ffb`) is in
[`../dashboard/AGENTS.md`](../../dashboard/AGENTS.md), "Force feedback".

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
