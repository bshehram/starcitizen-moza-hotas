"""Every safety constant of the force-feedback service, in one file (plan T693 section 5.4).

A Reviewer reads the limits here and nowhere else. Settings can only lower strengths (plan A4): no
value here is read from a file, and raising HARD_CAP_PCT or MAX_LIFE_MS is a code change on the
user's word. The modules that use these read them as `limits.NAME` at the moment of use, so a test
that patches one sees every user follow it.
"""

# The user's cap for the bench (M2) and the first flights, in percent of the base's full torque (a
# true percent since plan section 4.7: raw 32767 is 100 % of a magnitude, measured): no command, and
# no axis's sum of live effects, may ask for more (R2, R5). 25.0 is the user's answer to N2 (Dec 13,
# about 3:56 PM): a quarter of full torque, raw 8,192, about 7 N (1.6 lbf) at the grip by plan 4.7's
# estimate. It moves only together with moza.RAW_CEILING (a test pins the two) and SPRING_CAP_PCT,
# a code change on the user's word, after the bench (plan A4, 4.7 W3, W7).
# Raised to 75.0 on the user's word after their first flight (Dec 13, about 6:12 PM: "it does not
# feel strong at all, we should go full max"; then 75 % of torque, about 21 N at the grip).
# Then 80.0, and minutes later 75.0 again (both about 6:28 PM): "lets set the ceiling to be the full hard
# raw 24,576 75% and set the cap to be 70%" (moza.RAW_CEILING 24,576; every effect at 70 %, raw 22,937).
# Lowered to 50.0 on the user's word after their first flight with every effect and `stiffness` (Dec 14,
# about 4:25 PM: "super intense ... the absolute top highest now is 50% instead ... it was making my desk
# shake too much"), with everything scaled by 2/3, their pick "Scale all by 2/3": moza.RAW_CEILING
# 16,384, every effect at 70 x 2/3 % (effects.SIZE_PCT, raw 15,291), SPRING_CAP_PCT 25 x 2/3 (task T823).
# Lowered to 40.0 on the user's word the same evening (Dec 14, about 5:45 PM, task T828): "lets change
# "hard" ceiling percent to be 40% and the "soft" ceiling percent to be 30% across the board":
# moza.RAW_CEILING 13,107, every effect at 30 % (effects.SIZE_PCT, raw 9,830). SPRING_CAP_PCT did not
# move with it this time (below): "i think the spring main setting should stay constant".
# Lowered to 20.0 on the user's word (Dec 19, about 6:39 AM, task T1046): "lets go ahead and cut that hard
# cap into 20% and trhe soft cap to 10%": moza.RAW_CEILING 6,553, every effect at 10 % (effects.SIZE_PCT,
# raw 3,277), and SPRING_CAP_PCT a third of what it was, as the sizes (below).
# Back to 40.0 the same morning, their word in flight at 20 / 10 (about 10:35 AM): "the ffb is too weak now.
# lets revert the max cap percent to be 40% and the soft cap to now be 30%".
# 30.0 after that flight (Dec 19, 11:37 AM): "lets adjust the force feel to 30 / 20 instead of 40 / 30
# percents": moza.RAW_CEILING 9,830, SIZE_PCT 20 (below).
# How to change this one and SIZE_PCT, and what to run: ffb/CLAUDE.md, "Changing the two caps".
HARD_CAP_PCT = 30.0

# THE SIZE (plan section 13.4), the user's "soft" cap: what every effect asks for at strength and master
# 100, in percent of full torque, one size for all (effects.py and flight.py read it here, at their
# import). 20.0 (raw 6,553) since Dec 19, 11:37 AM (the words above), under the cap of 30. Before: 30 under
# 40 for an hour that morning and from Dec 14, about 5:45 PM ("30% across the board", task T828); 10 under
# 20 for the minutes between them ("the soft cap to 10%", task T1046); 46.67, two thirds of 70, for an
# hour on Dec 14 ("Scale all by 2/3", task T823); 70 under 75 from Dec 13 ("set the cap to be 70%").
SIZE_PCT = 20.0

# The dead-man: every effect command carries a duration of 1 to this many ms, so no force can
# outlive the service by more than this (R3). SC FFB uses 600 [ref: SC FFB].
MAX_LIFE_MS = 500

# A continuous effect is sent again this often (s), each time with MAX_LIFE_MS.
REFRESH_S = 0.2

# A snapshot older than this (s) closes the gate: four missed snapshots at 67 ms (F1, R6).
FRESH_S = 0.3

# The stream's `crew_role` words that open the gate's `pilot` key (R6, R7): seated in a spaceship in a
# pilot's seat or a crew seat; any other word, or none, keeps it closed. "PILOT" alone until the user's
# word of Dec 14, about 4:30 PM, after the force cut out for the 47 s they were in the Golem OX's
# tractor view, where the stream reads "CREW" [seen, the service's trace of that flight]: "i dont want
# it disabled via the rig even if its automatic to help with the tractor beam id ratgher keep it on".
SEAT_ROLES = ("PILOT", "CREW")

# The loop while the game runs; the look while it does not; a missing source looked for again (s).
TICK_S = 0.05
IDLE_S = 10
RETRY_S = 10

# A budget on calls into the base (the DLL) in any one second; over it, refreshes are skipped and
# continuous effects lapse by their own duration (R13).
MAX_CMDS_PER_S = 60

# The most of HARD_CAP_PCT an added spring's saturation may take on an axis (plan 5.4, G3): the
# governor counts a live spring by its saturation as sent, whole, whatever its coefficient (it may
# ask for all of it at a deflection the governor does not read), and no other effect changes that
# saturation, so the periodic effects of the axis share what is left. A saturation's percent is a true
# percent of full torque since stage G-B (Dec 14): its unit, raw 32767 = 100 %, was measured by the
# bench's hands-on `grip` step (plan 13.22 R122; moza.FULL_SCALE["saturation"], ffb/BENCH.md row K7);
# before that it was counted as its raw value / 100, the worst case of its unmeasured unit (plan 4.7
# W4). It was 40 % of the cap, the user's "10 of the 25" (Dec 13, about 2:08 PM): 10.0 at a cap of 25
# (raw saturation 1,000). 25.0 since Dec 13 ~6:21 PM (the user: every effect as close to the 75 % cap
# as possible): then the most moza's SATURATION_CEILING (raw 2,500) allowed at the worst-case unit;
# since stage G-B a true quarter of full torque, raw 8,192 at the measured unit, which the `grip`
# record sent on both axes (moza.SATURATION_CEILING 8,192). Tests pin it at most the cap, its raw
# saturation at most SATURATION_CEILING, and 0.1 more refused (no longer a share of the cap).
# Two thirds of 25 since Dec 14, about 4:25 PM (task T823), with the cap and every effect: the user's
# "Scale all by 2/3" (HARD_CAP_PCT above). 16.67 % of full torque, raw 5,461 at the measured unit
# (16.666... % of 32767 is 5,461.17), moza.SATURATION_CEILING 5,461; the `grip` record's ceiling 8,192
# is above it, so SPRING_CONFIRMED still holds. The spring kept the same share of the cap as before
# (a third), so the periodic effects of an axis with a live spring shared the same share of it.
# Kept at two thirds of 25 when the cap went to 40 (Dec 14, about 5:45 PM, task T828), the user's word
# on the spring: "i think the spring main setting should stay constant i enjoy the auto centering feel
# when i let go of the stick and i also like the resistance and desire of the stick to want to spring
# back to center ... i dont mind that resistance and desire for stick to be centered to be strong".
# That centering is the base's own Spring (MOZA Cockpit's preset, 75), which this service never
# writes; this cap is our `stiffness` spring's, added on top in flight, and the lead kept it unscaled.
# It is under the 40 % cap, but now takes 16.67 of the 40 (no longer a third): on an axis where it is
# live at full, the periodic effects share the 23.33 % left, so a size of 30 % plays there at 23.33 %
# (governor rule 3: the room left, when that is at least half its size).
# Since Dec 19 it follows the size, five ninths of SIZE_PCT, the share it has had since T828 (16.67 of
# 30): 5.56 at the 10 of that morning (raw 1,820), 11.11 at 20 (raw 3,641). Kept at 16.67 under the cap
# of 20 it would have left 3.33 on its axis while it played at full: under half a size of 10, so every
# cadence there would have stopped (governor rules 3 and 4; an event takes the spring's room). At five
# ninths a full size still fits beside it at 20 / 10 (14.44 left), and nearly does at 30 / 20 (18.89). The
# lead's reading, the same balance at every size; the base's own Spring, the centering, is not touched.
# Never over 25 %, the most the bench's `grip` has sent (SPRING_CONFIRMED's ceiling, raw 8,192).
SPRING_CAP_PCT = min(25.0, SIZE_PCT * 5 / 9)

# The effect slots, one per effect (plan section 5.5), all inside the range F8 reports working: 1 to 8
# until plan section 13.4 added thrust (9), hit (10), missile_warning (11), gunfire (12),
# missile_launch (13), quantum (15), engines (16) and boost's kick (17); 14 is not used (F8). Section
# 13.10.4 added laser (18), beam (19), module (20), tool_mode (21), jettison (22) and tractor (23),
# and the radar ping takes 24, the last slot F8 reports working (M14).
SLOTS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24)

# A periodic effect's period in ms, smallest and largest: 100 to 5 Hz.
PERIOD_MS = (10, 200)

# The added spring's coefficient never changes faster than this, in percent points a second, on
# the way down too, except at a stop (R18).
STIFF_SLEW_PCT_PER_S = 40

# After a vehicle part appears or the vehicle changes, no one-shot fires for this long (s): the
# first snapshot of a vehicle part read both countermeasure counts as 0 (F4, R28).
SETTLE_S = 0.5

# Base faults in a row before the governor latches `fault` (R12).
FAULT_LATCH = 10

# The MTQ mode knob's five detents (js2 buttons 17 to 21, positions 1 to 5), and those that mute the
# service: none. Scan, Mining and Salvage muted (plan A2, R9; the user's answer to Q2, Dec 13) until the
# user's word of Dec 13: about 6:25 PM "i am also fine with effects for salvage and mining", then about
# 6:27 PM "the effects switch should be in SC Dashboard only and not in the rig" (AskUserQuestion: no
# rig mute at all). With none, the knob mutes nothing, "not seen" included (governor._muted_why).
KNOB_DETENTS = (17, 18, 19, 20, 21)
MUTED_DETENTS = ()

# The rig control that means "on", as (device, button), or None for no rig switch. None since the
# user's answer to Q1 (Dec 13, about 12:50 PM): "Dashboard only". On and off is then the settings'
# own switch (`enabled`) and the service's commands, and R8's rig gate is off.
SWITCH = None
