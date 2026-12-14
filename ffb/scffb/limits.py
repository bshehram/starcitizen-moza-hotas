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
HARD_CAP_PCT = 75.0

# The dead-man: every effect command carries a duration of 1 to this many ms, so no force can
# outlive the service by more than this (R3). SC FFB uses 600 [ref: SC FFB].
MAX_LIFE_MS = 500

# A continuous effect is sent again this often (s), each time with MAX_LIFE_MS.
REFRESH_S = 0.2

# A snapshot older than this (s) closes the gate: four missed snapshots at 67 ms (F1, R6).
FRESH_S = 0.3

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
SPRING_CAP_PCT = 25.0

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
