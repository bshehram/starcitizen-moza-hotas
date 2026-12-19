"""The ONLY module that loads or calls MOZA_SDK.dll (plan T693 R16). Stage M1: the loader and the
reads. Stage M2: the effect commands of MOZA's guide (`COMMANDS`), in the units of plan sections 4.5
and 4.7 (`FULL_SCALE`, `PERIOD_RAW_PER_MS`), under raw ceilings (`RAW_CEILING`, `SATURATION_CEILING`,
`COEFFICIENT_CEILING`), and, for the service's `MozaBase`, under the bench's confirmation of those
units (`UNITS_CONFIRMED`).

- **The load** (R14, R15): `load()` holds every file the manifest lists through `sdkfile.held`
  (no write or delete sharing, hashed through that handle) and, while they are held, loads
  `MOZA_SDK.dll` by its absolute path with `sdkfile.LOAD_FLAGS` (the dependencies looked for in the
  DLL's own folder and System32 only). A relative path is refused before any loader is called.
  Under the tests' fence (`SCFFB_TEST`) the real loader raises `sdkfile.Fenced` (R19); a test hands
  in a stand-in loader.
- **The calls:** `FUNCTIONS` is every function this module looks up in the DLL: the reads (the
  SDK's start and end, the device list, opening and closing a device, the parameter list and a
  parameter's value) and, since stage M2, the two command senders and the list maker they need.
  There is no function here that writes a device parameter (R1), and `COMMANDS` holds only MOZA's
  effect commands.
- **The effect commands** (stage M2, plan section 5.3): every effect method calls
  `base.check_command` first (R2, R3), then converts our units to MOZA's raw fields (`raw`,
  `raw_period`); a command that is refused makes no DLL call at all. MOZA's documents state no full
  scale for `magnitude`, the coefficients and the saturations, and no unit for `period` [seen
  2026-12-13, T700: the command guide, the API reference, the developer guide, the headers, the
  examples and the command repository inside the DLL; T701: the Chinese package too]. So the units
  are partly measured: a `magnitude`'s full scale is 32767, measured on this base with its own
  torque limiter (plan section 4.7 W1); a saturation's is 32767 too, measured on this base by the
  bench's hands-on `grip` step (plan 13.22, R122; ffb/BENCH.md row K7); a coefficient's is still the
  community's convention, 1 % = 100 raw units (plan section 4.5 U1, `[ref]`; `ffb/BENCH.md` quotes
  each source), and a period is in ms. Three things hold whatever the true scales are: no raw
  `magnitude` above `RAW_CEILING`, no saturation above `SATURATION_CEILING` and no coefficient above
  `COEFFICIENT_CEILING` reaches the DLL, checked on the integer that would be sent (U2, R2's raw half,
  plan section 4.7 W3); `MozaBase` sends no effect unless `UNITS_CONFIRMED` is the record of a passed
  `scale` step at the present full scale and raw ceiling (U3, R42, R45), and no spring unless
  `SPRING_CONFIRMED` is the record of a passed `grip` step at the present saturation scale and at or
  above the present `SATURATION_CEILING` (plan 13.7 R61, 13.22.4 G8, R122); and `BenchBase`, the
  bench's, is held by neither gate (the bench has its own, R43, R46). A full scale set back to None
  refuses every send that needs it (`ScaleUnset`).
- **The FFB session** starts at the first effect (or at `start_ffb()`): `MainCtrl_FfbControl(2)`
  then `(1)`, as MOZA's guide section 4 gives it. `open()` and `info()` stay reads only, and
  `close()` sends `stop_all` first only when a session was started.
- **Quiet:** the DLL logs to standard output from its own threads, between calls too [seen
  2026-12-13: the probe's second run printed its lines, from other thread ids, after the JSON]. So
  `MozaBase` points the process's standard output and error at the null device (`quiet()`) for the
  whole SDK session, from the load to `Moza_Shutdown`, and every call runs inside `quiet()` as
  well. A long-lived user of the SDK (the service) keeps its own output in its log files and its
  console at the null device. No log callback is registered: by MOZA's API reference the SDK then
  exposes no logs to the application.
- **One sender on the machine** (plan section 13.18, L2 to L4): MOZA's SDK lets a second program
  open the base [seen 2026-12-13, K3b's `second` step], so `MozaBase` keeps the rule itself. A
  sending base takes the machine's hold (`hold.py`) in `open()` before the load and gives it back
  in `close()` after the SDK's end; `_send` refuses every command while no hold is held; a
  `MozaBase(reader=True)` (the probe, `tools/cockpit_preset.py`) takes none and sends nothing: its
  `sdk`, which those readers use directly, refuses `command()` as well.
- **MOZA's C API** (`moza.h` of SDK 1.0.0.6 [seen 2026-12-13]): the structures from `MOZA_VALUE`
  to `MOZA_COMMAND_INFO` are packed to 1 byte; `MOZA_ERRNO` is an int, 0 = no error.

What the AB6 says is read with `MozaBase.open()` / `info()` (the base protocol, plan section 5.3);
`MozaBase.torque_xy()` reads the motor's torque (a read; `torque()` hands it to the service as plan 13.6 words it, only with --trace). `BenchBase` adds a
constant push and a damper for the bench alone (R4: only `bench.py` names it), and reads more of the
base's settings in `info()` (`BENCH_PARAMETERS`).
"""
import ctypes
import math
import os
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from . import base, hold, limits, sdkfile

# Every DLL function this module may call: the reads, and the command senders for COMMANDS. No
# Moza_DeviceParameterSetValue* (R1).
FUNCTIONS = (
    "Moza_Initialize", "Moza_Shutdown", "Moza_GetSdkVersionString",
    "Moza_DeviceGetList", "Moza_DeviceOpen", "Moza_DeviceClose",
    "Moza_DeviceParameterGetIdByName", "Moza_DeviceParameterGetList",
    "Moza_DeviceParameterFetchSync", "Moza_ValueDestroy",
    "Moza_ValueCreate", "Moza_DeviceCommandSend", "Moza_DeviceCommandSendSync",
)

# The commands this module sends, by MOZA's command id: MOZA's effect commands and nothing else
# (FlightBase_Force_Feedback_Command_Guide.md section 2 [seen 2026-12-13]). 605 (ramp) and 608
# (envelope) are not used.
CMD_NEW, CMD_CONSTANT, CMD_PERIODIC, CMD_CONDITION, CMD_OPERATION, CMD_CONTROL = (
    603, 604, 606, 607, 609, 610)
COMMANDS = {CMD_NEW: "MainCtrl_FfbNewEffect", CMD_CONSTANT: "MainCtrl_FfbConstant",
            CMD_PERIODIC: "MainCtrl_FfbPeriodic", CMD_CONDITION: "MainCtrl_FfbCondition",
            CMD_OPERATION: "MainCtrl_FfbEffectOperation", CMD_CONTROL: "MainCtrl_FfbControl"}
# MainCtrl_FfbNewEffect's `type` (guide section 3): 1 Constant Force, 3 Square, 4 Sine, 8 Spring,
# 9 Damper.
EFFECT_TYPES = {"constant": 1, "square": 3, "sine": 4, "spring": 8, "damper": 9}
# MainCtrl_FfbEffectOperation's `operation` (guide 6.1) and MainCtrl_FfbControl's `control` (6.2).
OP_STOP, OP_START, OP_FREE = 0, 1, 2
CONTROL_START, CONTROL_RESET, CONTROL_STOP_ALL = 1, 2, 3
# THE AXIS FIELDS (plan section 4.5 U7, section 5.3) [ref: SC FFB, measured 2026-12-02: "every
# effect acts on ONE axis, picked by its direction"; pinadesignjp: "pitch force = magnitude x
# cos(directionY / 100 deg)", "roll force = magnitude x sin(directionX / 100 deg)"]. MOZA's guide
# shows only a Y force (its 604 example: field0 X, field1 Y, field2 DirectionEnable = 0, 1, 1 with
# both directions 0). The bench's `scale` step checks this encoding on this base before anything
# else plays on an axis (its axis and sign checks).
# 606 and 607: (enableAxis, directionX, directionY); enableAxis is one uint8, X 1 + Y 2 + direction 4.
AXIS_FIELDS = {"y": (7, 0, 0), "x": (7, 9000, 9000)}
# 604: (X, Y, DirectionEnable, directionX, directionY), the fixed struct's fields in order
# (c_api_example.c: "Fixed Struct/BitSet fields follow the documented flattened wire order").
CONSTANT_AXIS_FIELDS = {"y": (0, 1, 1, 0, 0), "x": (1, 1, 1, 9000, 9000)}
COMMAND_TIMEOUT_MS = 100            # the guide's example: sendSync(..., 100)

# THE UNITS (plan section 4.5 U1, section 4.7 W1; section 5.3 "Units"; section 5.4). MOZA's documents
# state no full scale for these fields and no unit for `period` [seen 2026-12-13, T700 and T701: the
# English and the Chinese SDK 1.0.0.6, the headers and the command repository inside the DLL give
# only each type's own range].
# - `magnitude`: raw 32767 is 100 % of the base's full torque, MEASURED [seen 2026-12-13, plan
#   section 4.7: the base's own limiter at Max torque 2 cuts the torque reading at 164 counts, 2 % of
#   8192, which the reading's slope at Max torque 100 reaches at raw 646 to 651, so 100 % is raw
#   32,290 to 32,550 on y; ffb/data/bench/bench-20261213-151539.json, -151626.json, -153703.json].
#   A percent of a magnitude is a true percent of full torque.
# - `saturation`: raw 32767 is 100 % of the base's full torque, MEASURED (stage G-B, plan 13.22 R122)
#   [seen 2026-12-14: the bench's hands-on `grip` step, run K7 at 2:13 PM with the user's hand
#   holding the stick at the end of its travel, ffb/data/bench/bench-20261214-141337.json, passed;
#   `bench --judge` on it: found 32767, unit 32767, the largest saturation sent raw 8192; on the line
#   8 levels on each axis, units 28,100 to 32,900 on y and 32,200 to 32,700 on x; the spring's full
#   pull 24.7 % of torque on y and 24.9 % on x at raw 8,192]. A percent of a saturation is a true
#   percent of full torque. Until then it was 10000, the community's convention below, and a
#   saturation's percent was counted as its raw value / 100, the worst case of its candidate units
#   (plan 4.7 W4).
# - `coefficient`: 10000, the community's CONVENTION, NOT measured as a full scale [ref: SC FFB
#   (Subs-Curated-Bindings/SC-FFB) moza.py: "magnitude / coefficients: 0..10000 (10000 = full
#   force)"; pinadesignjp/starcitizen-moza-ffb docs/TUNING.md: "±10000 is presumably full scale";
#   torobucks/ACE8FFBMozaDirect bridge/AceBridge/MozaSdk.cs: "coeff scale: 0..10000 = 0..100% of the
#   base's effect strength", saturations sent as 10000]. The bench's `coef` step read raw 10,000 to
#   32,767 "linear" (Dec 14, 7:40 AM); moving it is stage G-C's, only on an Architect's word.
# Changing an entry is an Architect's (U5).
FULL_SCALE = {"magnitude": 32767, "coefficient": 10000, "saturation": 32767}
# MainCtrl_FfbPeriodic's `period` (uint32): raw units per millisecond, i.e. ms [ref:
# torobucks/ACE8FFBMozaDirect README.md: "the sine period is in milliseconds (DirectInput's
# microsecond convention was wrong for this SDK and made rumble play a multi-second cycle)"; the
# other two programs send ms too]. The bench's `scale` step measures it (its period check).
PERIOD_RAW_PER_MS = 1
# THE RAW CEILINGS (plan section 4.5 U2, section 4.7 W3, R2's raw half), one per field, each the
# largest raw value of that field ever handed to the DLL, in size, checked on the integer that would
# be sent, after the conversion and before any DLL call; none follows FULL_SCALE.
# RAW_CEILING is a `magnitude`'s alone: the raw value of limits.HARD_CAP_PCT, from 0 to 10 above what
# the cap converts to (40 % of 32767 is 13,106.8, sent as 13,107), written as a literal. It is
# changed only together with HARD_CAP_PCT, on the user's word (8192 at 25 % of full torque from the
# user's answer to N2, Dec 13, about 3:56 PM; 24576 at 75 % from about 6:28 PM; 16384 at 50 % from
# Dec 14, about 4:25 PM, task T823; 13107 at 40 % since Dec 14, about 5:45 PM, task T828); a test pins
# the two together, so either one raised alone raises nothing.
RAW_CEILING = 9830      # 30 % of full torque, the user's word of Dec 19, 11:37 AM
# (that morning 6553 at 20 %, then 13107 at 40 %; 13107 from Dec 14, about 5:45 PM; 16384 at 50 % from
# about 4:25 PM that day, 24576 at 75 % from Dec 13 about 6:12 PM, 26214 at 80 % for minutes at 6:28 PM,
# 8192 at 25 % before)
# A saturation's raw limit in size (plan 4.7 W3, 13.22.10 R122): the raw value of limits.SPRING_CAP_PCT
# at the measured unit (at a size of 20 %, 11.111... % of 32767, 3,640.8, sent as 3,641), and no
# more than the largest raw saturation the passed `grip` record sent on both axes (`sat_raw_max` 8,192,
# the `ceiling` of SPRING_CONFIRMED below; plan 13.22.4 G8: nothing is sent in flight that the bench
# has not sent). limits.SPRING_CAP_PCT is the most it lets through; a test pins the two
# together. It was 2500 until stage G-B (Dec 14), while the unit was not measured (at a unit of 10000
# raw 2,500 is a quarter; at the measured 32767 it is 7.6 % of full torque); 8192, a true quarter of
# full torque, from stage G-B to Dec 14, about 4:25 PM, when the spring's cap went to two thirds of 25
# with the ceiling (task T823). It stayed at 5,461 when the ceiling went to 40 % (task T828): the
# spring's cap did not move with it (limits.SPRING_CAP_PCT, the user's words there).
# Since Dec 19 the spring's cap follows the size (five ninths of it): 1,820 that morning at 10 %, 5,461
# again at 30 %, 3,641 at 20 %.
SATURATION_CEILING = 3641
# A coefficient's raw limit in size (U2): 100 % of ours, in the convention.
COEFFICIENT_CEILING = 10000
# THE BENCH'S OWN RAW CEILINGS FOR A SPRING (plan 13.22.4 G7, R120): `BenchBase.spring_raw` and
# `damper_raw` alone are held to them, never `raw()` and never MozaBase. The `grip` step sends
# saturations above raw 2,500, each only as the hold's own readings allow (plan 13.22.5), and `coef`
# coefficients above raw 10,000. The service's ceilings above do not move with them (stage G-B moved
# SATURATION_CEILING to 8,192 after the passed real `grip` of Dec 14, 2:13 PM; task T823 lowered it
# to 5,461 with the 50 % ceiling, and these two stayed).
# BENCH_SATURATION_CEILING is a true quarter of torque at the measured unit (8,192 of 32767, 25.0008
# %): the raw of the bench's GRIP_CAP_PCT 25, and the largest raw saturation the passed `grip` run of
# Dec 14 sent (`sat_raw_max` 8,192). It was 16,384 until task T833 (ruling T831, Dec 14), while the
# unit was not known (plan G7: a quarter at a unit of 65535). `grip` asks for no level above it (its
# end "ceiling"). Both ceilings move only on an Architect's or the lead's word, with a reason, but for
# one way down: the saturation's is never above the hard ceiling's share, so under a hard ceiling of
# less than 25 % it is RAW_CEILING (the lead's ruling, task T1046: 6,553 on the morning of Dec 19, at
# 20 %, `grip`'s largest level then raw 6,144); a test pins it to GRIP_CAP_PCT and to that share.
BENCH_COEFFICIENT_CEILING = 32767
BENCH_SATURATION_CEILING = min(8192, RAW_CEILING)
# The `offset` step (plan 13.23, OF2, R131): a raw spring's center, `centerPointOffset`, in the
# unit of the stick's place (MOZA's parameter 246 reads -32,767 to 32,767, P9), the bench's alone:
# `BenchBase.spring_raw` takes it, `_condition` (the service's) keeps its literal 0.
BENCH_CENTER_MAX = 32767
# THE SERVICE'S GATE (plan section 4.5 U3, section 4.7 W5, R42, R45): None, or the record of the
# bench's passed `scale` step on this base: {"stamp": "<the result file's stamp>", "full_scale":
# 32767, "raw_ceiling": <RAW_CEILING then>}. `MozaBase.periodic` and `.spring` are refused before any
# DLL call unless it is such a dict, its stamp a non-empty string, its full scale equal to the present
# FULL_SCALE["magnitude"] and its raw ceiling a whole number (an int, not a bool) at least the present
# RAW_CEILING (so a raised ceiling closes the service until the bench has run at it; a lowered one does
# not since task T1046, Dec 19, the lead's ruling: the passed ladder sent every size up to its own
# ceiling, so a lower one sends nothing the bench has not sent, as SPRING_CONFIRMED's gate reads);
# `BenchBase` is not held by it. Set by stage M2's Worker only after the lead's passed real `scale` run
# with a period on both axes and `found` "32767" (ffb/BENCH.md quotes it). Until T1046 every change of
# the ceiling set it back to None; now the gate itself refuses a raised one, and a ceiling at or under
# the record's needs no new record. Set Dec 13, 2026, from the passed
# real run of 5:44 PM (`bench --step period`, carrying the 5:07 PM ladder; ffb/BENCH.md *Results*).
# Set again Dec 13, 2026, from the passed real run of 7:00 PM at the 75 % ceiling (`bench --step scale`, plan
# 4.11's fast square to 75 %: torque 77.2 % on y and 81.1 % on x at 75 %, top g 0.984 / 0.903, periods
# 105.5 / 103.5 ms; ffb/BENCH.md *Results*). The 25 % record before it: stamp 20261213-174420, raw_ceiling 8192.
# Set back to None on Dec 14 (task T823), in the commit that lowered the ceiling to 50 % (RAW_CEILING
# 16,384): the service sends nothing until the lead's `bench --step scale` has passed at the new
# ceiling and its record is set here. The 75 % record before it: stamp 20261213-190022, raw_ceiling 24576.
# Set Dec 14, 2026, from the passed real run of 5:17 PM at the 50 % ceiling (`bench --step scale`,
# bench-20261214-171719.json: found 32767, E y 30576 x 30762, periods 101.6 / 101.9 ms).
# Set back to None on Dec 14 (task T828), in the change that lowered the ceiling to 40 % (RAW_CEILING
# 13,107): the service sends nothing until the lead's `bench --step scale` has passed at the new
# ceiling and its record is set here. The 50 % record before it: stamp 20261214-171719, raw_ceiling 16384.
# Set Dec 14, 2026, from the passed real run of 6:32 PM at the 40 % ceiling (`bench --step scale`,
# bench-20261214-183200.json: found 32767, E y 33071 x 28299, periods 101.5 / 100.7 ms).
# It covers every ceiling of Dec 19, 2026 (20, 40 and 30 %).
UNITS_CONFIRMED = {"stamp": "20261214-183200", "full_scale": 32767, "raw_ceiling": 13107}
# THE SPRING'S GATE (plan section 13.7, R61; 13.22.4 G8, 13.22.10 R122): None, or the record of the
# bench's passed `grip` step on this base: {"stamp": "<the result file's stamp>", "unit": <its `found`
# as a number: 10000, 32767 or 65535>, "ceiling": <its `sat_raw_max`, the largest raw saturation it
# sent on both axes>}. `MozaBase.spring` is refused before any DLL call unless it is such a dict, its
# stamp a non-empty string, its unit equal to the present FULL_SCALE["saturation"] (so a saturation's
# scale changed after that run closes the service's spring until the bench has run at it) and its
# ceiling a whole number (an int, not a bool) at least the present SATURATION_CEILING (so a raised
# ceiling closes it too: nothing is sent in flight that the bench has not sent); a record without a
# ceiling is refused. `BenchBase` is not held by it (the bench measures the unit). Set only from a
# passed real `grip` run (stage G-B: ffb/BENCH.md row K7 quotes it). With it None the service sends no
# spring: `stiffness` is refused at the base (skipped, not a fault), and every other effect plays.
# Set Dec 14, 2026, from the passed real `grip` run of 2:13 PM (K7, the user's second try; the first,
# 2:12 PM, was void, "released" on x): ffb/data/bench/bench-20261214-141337.json, `found` 32767, unit
# 32767, `sat_raw_max` 8192. The hands-off `offset` step (K7a) has no passed record yet; when one
# passes, its unit must equal this one (plan 13.23.7 R137), which the lead checks.
SPRING_CONFIRMED = {"stamp": "20261214-141337", "unit": 32767, "ceiling": 8192}
# The raw fields' own ranges (the generated header's types).
RAW_RANGE = {"magnitude": (-32768, 32767), "coefficient": (-32768, 32767),
             "saturation": (0, 65535), "period": (1, 0xFFFFFFFF), "duration": (1, 65535)}
# SDK errors that mean the base is gone or not open, not a failed command.
UNAVAILABLE_CODES = (1, 7, 8, 9)    # service not found, device not found, not open, invalid handle

# The parameters `open()` and `info()` read, by MOZA's names, looked up with the SDK's
# GetIdByName. The names are MOZA Cockpit 2.0.0.132's for the AB6 [seen 2026-12-13, Cockpit's
# app]; `Main_CtrlFfbEnable` is also in MOZA's command guide (id 312). SC FFB's ids for the others
# (86 to 89, plan F8) are [ref]: the probe prints the ids the SDK gives these names.
READ_PARAMETERS = (("mode", "Main_CtrlModeSet"), ("work_mode", "Main_BaseWorkMode"),
                   ("strength", "Main_Steer_AllStrengthCoefficient"),
                   ("spring", "Main_Steer_SpringCoefficient"),
                   ("damper", "Main_Steer_DampCoefficient"),
                   ("inertia", "Main_Steer_InertiaCoefficient"),
                   ("ffb_on", "Main_CtrlFfbEnable"))
# Main_CtrlModeSet is Cockpit's "force feedback mode" (`forceFeedbackMode`): 1 直接输入 DirectInput,
# 0 遥测力反馈 telemetry force feedback, 2 综合力反馈 integrated ("composite") force feedback
# [seen 2026-12-13, Cockpit 2.0.0.132's app]. SDK effects work in telemetry and integrated, not in
# DirectInput [ref: SC FFB, plan F8].
MODE_WORDS = {0: "telemetry", 1: "directinput", 2: "integrated"}
# The rest of the base's settings that change how far an SDK effect moves a free stick, read by
# `BenchBase.info()` so that every bench result records them and the bench's gate compares them
# (T702: parameters 63, 79, 86 to 90, 98, 132 to 139, 146; the names are those the SDK listed for
# these ids [seen 2026-12-13, T700's read of all 385]; 86 to 89 are READ_PARAMETERS already).
BENCH_PARAMETERS = (("game_ffb", "Main_Steer_GameForceFeedbackCoefficient"),             # 63
                    ("torque_max", "Main_Steer_TorqueMax"),                               # 79
                    ("friction", "Main_Steer_FricCoefficient"),                           # 90
                    ("temp_protect", "Main_Steer_TempProtectMode"),                       # 98
                    ("centering_hands_off", "Main_Steer_StartForceHandsOffEnable"),       # 132
                    ("centering_on", "Main_Steer_StartForceEnable"),                      # 133
                    ("centering_all", "Main_Steer_StartForceCoefficient_ALL"),            # 134
                    ("centering_x", "Main_Steer_StartForceCoefficient_X"),                # 135
                    ("centering_y", "Main_Steer_StartForceCoefficient_Y"),                # 136
                    ("centering_zone_all", "Main_Steer_StartForceTransitionZone_ALL"),    # 137
                    ("centering_zone_x", "Main_Steer_StartForceTransitionZone_X"),        # 138
                    ("centering_zone_y", "Main_Steer_StartForceTransitionZone_Y"),        # 139
                    ("advanced", "Main_Steer_AdvancedSettingEnable"))                     # 146
# The motor's output torque, read-only (SDK parameters 95 and 96): MOZA's command repository
# inside the DLL, `MainGet_Steer_TorqueOutX`: "Return X-axis motor output torque, scaled up by
# 10000 ... ∈[-16940,16940]"; the SDK hands it back divided by 10000 [seen 2026-12-13, T700: -0.0076
# and 0.0014 at rest]. Which motor X and Y are (our "x" roll and "y" pitch, as the HID axes) is
# [verify]: the `scale` step's axis check reads it.
TORQUE_PARAMETERS = (("torque_x", "Main_Steer_TorqueOutX"), ("torque_y", "Main_Steer_TorqueOutY"))
# The reading at 100 % of the base's torque: the limiter's 2 % is 164 counts (plan section 4.7), so
# 100 % is 8192 counts, 0.8192 as the SDK hands it back; on y the reading is raw / 4 counts. x reads
# 12 % higher per raw unit (taken as up to 13 % stronger, [verify], plan 4.7 W9).
FULL_TORQUE = 0.8192
# MOZA's stated range of the reading (the repository's 16940), about 2.07 x FULL_TORQUE: for this
# comment and nothing else (what its upper half is for is not known).
TORQUE_RANGE = 1.694
# Main_BaseWorkMode: Cockpit reads 0 as "force_feedback" and 1 as "force_induction"
# [seen 2026-12-13, Cockpit 2.0.0.132's app].
WORK_MODE_WORDS = {0: "force_feedback", 1: "force_induction"}

NO_ERROR = 0
ERROR_WORDS = {
    -1: "unknown", 1: "service not found", 2: "service version mismatch", 3: "invalid argument",
    4: "not initialized", 5: "already initialized", 6: "buffer too small", 7: "device not found",
    8: "device not open", 9: "invalid handle", 10: "busy", 11: "timeout", 12: "not supported",
    13: "parameter read error", 14: "parameter write error", 15: "index out of bounds",
    16: "pending",
}
CATEGORY_AS = 2                         # MOZA_DC_AS
TYPE_AS_FLIGHTBASE = 1 << 0             # MOZA_DT_AS_FLIGHTBASE
AS_TYPE_WORDS = {1 << 0: "flight base", 1 << 1: "throttle", 1 << 2: "rudder", 1 << 3: "motor",
                 1 << 4: "stick", 1 << 5: "throttle panel", 1 << 6: "accessory",
                 1 << 7: "force feedback throttle", 1 << 8: "control panel", 1 << 11: "display"}
CATEGORY_WORDS = {0: "unknown", 1: "racing", 2: "aircraft"}
STATE_WORDS = {0: "unknown", 1: "normal", 2: "disconnected"}
READ_TIMEOUT_MS = 500
# After Moza_Initialize the device list fills a moment later [seen 2026-12-13: empty at once]:
# `open()` asks again every DEVICE_POLL_S for at most DEVICE_WAIT_S.
DEVICE_WAIT_S = 5.0
DEVICE_POLL_S = 0.2
MAX_DEVICES = 64
MAX_PARAMETERS = 4096

# MOZA_VALUE_TYPE
VT_INVALID, VT_NULL, VT_INT, VT_UINT, VT_DOUBLE, VT_BOOL, VT_STRING, VT_BINARY, VT_LIST = range(9)


class _Buf(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("data", ctypes.c_void_p), ("size", ctypes.c_uint32)]


class _ValueData(ctypes.Union):
    _pack_ = 1
    _fields_ = [("intValue", ctypes.c_int64), ("uintValue", ctypes.c_uint64),
                ("doubleValue", ctypes.c_double), ("boolValue", ctypes.c_uint8), ("buf", _Buf)]


class Value(ctypes.Structure):
    """MOZA_VALUE: 16 bytes, packed."""
    _pack_ = 1
    _fields_ = [("type", ctypes.c_int), ("data", _ValueData)]


class DeviceInfo(ctypes.Structure):
    """MOZA_DEVICE_INFO: 349 bytes, packed. `portName` is read by nobody here (it is a USB path)."""
    _pack_ = 1
    _fields_ = [("id", ctypes.c_uint32), ("name", ctypes.c_char * 64),
                ("portName", ctypes.c_char * 256), ("vendorId", ctypes.c_uint16),
                ("productId", ctypes.c_uint16), ("category", ctypes.c_int), ("type", ctypes.c_int),
                ("state", ctypes.c_int), ("hidDeviceCount", ctypes.c_uint8),
                ("reserved", ctypes.c_void_p)]


class ParameterInfo(ctypes.Structure):
    """MOZA_PARAMETER_INFO: 78 bytes, packed."""
    _pack_ = 1
    _fields_ = [("id", ctypes.c_int32), ("name", ctypes.c_char * 64), ("readable", ctypes.c_uint8),
                ("writable", ctypes.c_uint8), ("reserved", ctypes.c_void_p)]


_P = ctypes.POINTER
_SIGNATURES = {
    "Moza_Initialize": ([], ctypes.c_int),
    "Moza_Shutdown": ([], None),
    "Moza_GetSdkVersionString": ([], ctypes.c_char_p),
    "Moza_DeviceGetList": ([_P(DeviceInfo), _P(ctypes.c_uint32)], ctypes.c_int),
    "Moza_DeviceOpen": ([ctypes.c_uint32, _P(ctypes.c_void_p)], ctypes.c_int),
    "Moza_DeviceClose": ([ctypes.c_void_p], ctypes.c_int),
    "Moza_DeviceParameterGetIdByName": ([ctypes.c_void_p, ctypes.c_char_p, _P(ctypes.c_int32)],
                                        ctypes.c_int),
    "Moza_DeviceParameterGetList": ([ctypes.c_void_p, _P(ParameterInfo), _P(ctypes.c_uint32)],
                                    ctypes.c_int),
    "Moza_DeviceParameterFetchSync": ([ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32, _P(Value)],
                                      ctypes.c_int),
    "Moza_ValueDestroy": ([_P(Value)], None),
    "Moza_ValueCreate": ([ctypes.c_int, _P(Value), ctypes.c_uint32], ctypes.c_uint8),
    "Moza_DeviceCommandSend": ([ctypes.c_void_p, ctypes.c_int32, _P(Value)], ctypes.c_int),
    "Moza_DeviceCommandSendSync": ([ctypes.c_void_p, ctypes.c_int32, _P(Value), ctypes.c_int32,
                                    _P(Value)], ctypes.c_int),
}


class SdkCallError(base.BaseFault):
    """A DLL call returned an error; the text is MOZA's error in fixed words."""

    def __init__(self, function, code):
        self.function, self.code = function, code
        super().__init__("%s: %s" % (function, ERROR_WORDS.get(code, "error %d" % code)))


class ScaleUnset(base.Refused):
    """A send that needs a full scale that is None (FULL_SCALE or PERIOD_RAW_PER_MS): refused
    before any DLL call. The text names the field."""


class UnitsUnconfirmed(base.Refused):
    """A service effect while UNITS_CONFIRMED is not the record of a passed `scale` step at the
    present full scale and at or above the present raw ceiling (R42, R45; T1046): refused before any DLL call."""


class SpringUnconfirmed(base.Refused):
    """A service spring while SPRING_CONFIRMED is not the record of a passed `grip` step at the
    present saturation scale and at or above the present SATURATION_CEILING (plan 13.7 R61, 13.22.4
    G8, R122): refused before any DLL call. `not_a_fault`: the governor takes it as a skipped
    command, not a fault (the lead's ruling, Dec 13: while SPRING_CONFIRMED does not hold,
    `stiffness` must not latch the service)."""
    not_a_fault = True


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _same(a, b):
    """Two numbers, equal (a bool is not a number here)."""
    return _number(a) and _number(b) and a == b


def raw(field, percent):
    """Our percent of the base's force as MOZA's raw `field`, by FULL_SCALE; ScaleUnset while that
    full scale is None; Refused when the integer is outside the field's own range, or above its
    field's ceiling in size: RAW_CEILING for a magnitude, SATURATION_CEILING for a saturation,
    COEFFICIENT_CEILING for a coefficient (R2's raw half, plan 4.7 W3: the integer that would be sent
    is checked, not the percent, and no ceiling uses FULL_SCALE)."""
    scale = FULL_SCALE.get(field)
    if scale is None:
        raise ScaleUnset("full scale not set: %s" % field)
    value = int(round(percent / 100.0 * scale))
    low, high = RAW_RANGE[field]
    if not low <= value <= high:
        raise base.Refused(field)
    ceiling = {"magnitude": RAW_CEILING, "saturation": SATURATION_CEILING,
               "coefficient": COEFFICIENT_CEILING}[field]
    if abs(value) > ceiling:
        raise base.Refused(field)
    return value


def raw_period(period_ms):
    """A period in ms as MOZA's raw `period`, by PERIOD_RAW_PER_MS; ScaleUnset while it is None."""
    if PERIOD_RAW_PER_MS is None:
        raise ScaleUnset("full scale not set: period")
    value = int(round(period_ms * PERIOD_RAW_PER_MS))
    low, high = RAW_RANGE["period"]
    if not low <= value <= high:
        raise base.Refused("period")
    return value


# -- quiet ---------------------------------------------------------------------------------------

@contextmanager
def quiet():
    """Standard output and error at the null device for the length of the block, for the process's
    file descriptors and, on Windows, its standard handles; put back afterwards."""
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except (AttributeError, OSError, ValueError):
        pass
    try:
        saved = [os.dup(1), os.dup(2)]
    except OSError:
        yield
        return
    nul = os.open(os.devnull, os.O_WRONLY)
    handles = None
    try:
        os.dup2(nul, 1)
        os.dup2(nul, 2)
        if os.name == "nt":
            import msvcrt
            k32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
            k32.GetStdHandle.restype = ctypes.c_void_p
            k32.GetStdHandle.argtypes = [ctypes.c_uint32]
            k32.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
            out, err = ctypes.c_uint32(-11).value, ctypes.c_uint32(-12).value
            handles = (k32, out, err, k32.GetStdHandle(out), k32.GetStdHandle(err))
            h = msvcrt.get_osfhandle(nul)
            k32.SetStdHandle(out, h)
            k32.SetStdHandle(err, h)
        yield
    finally:
        _flush_c_streams()                            # the DLL's buffered lines go to the null device
        if handles is not None:
            k32, out, err, old_out, old_err = handles
            k32.SetStdHandle(out, old_out)
            k32.SetStdHandle(err, old_err)
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        for fd in saved + [nul]:
            os.close(fd)


def _flush_c_streams():
    """fflush(NULL) in the C runtime the DLL writes through (the UCRT it imports, shared with
    Python 3.5+ on Windows). The DLL logs through C stdio, which buffers fully when the output is a
    file or a pipe: without this its lines were written at the process's exit, after `quiet()` had
    put the console back [seen 2026-12-13, the probe's second run]."""
    if os.name != "nt":
        return
    try:
        ctypes.CDLL("ucrtbase.dll").fflush(None)
    except (OSError, AttributeError):
        pass


# -- the load ------------------------------------------------------------------------------------

def _ctypes_loader(path, flags):
    return ctypes.WinDLL(path, winmode=flags)


def load_path(path, loader=None):
    """Load the DLL at `path`, which must be absolute, with sdkfile.LOAD_FLAGS. Refused for a
    relative path and Fenced for the real loader under the tests' fence, both before any load."""
    text = os.fspath(path)
    if not Path(text).is_absolute():
        raise sdkfile.Refused("relative path")
    if loader is None:
        if sdkfile.fenced():
            raise sdkfile.Fenced("no SDK load under the tests' fence")
        loader = _ctypes_loader
    with quiet():
        return loader(text, sdkfile.LOAD_FLAGS)


def load(manifest=None, sdk_dir=None, loader=None):
    """The SDK's DLL, loaded while every listed file is held and has matched the manifest (R14);
    raises sdkfile.Missing, Mismatch, Refused or Fenced, loading nothing, otherwise."""
    with sdkfile.held(manifest, sdk_dir) as paths:
        return load_path(paths[0], loader)


# -- the calls -----------------------------------------------------------------------------------

class Sdk:
    """The DLL's functions in FUNCTIONS, signed, each called inside `quiet()`. A reader's (`reader`
    True, made by `MozaBase(reader=True)`) refuses `command()` before any DLL call: a reader's
    `sdk` is handed around (the probe, `tools/cockpit_preset.py`), so its own sending path is shut
    too, not only `MozaBase._send` (plan 13.18 L3, L4; review T748 F1)."""

    def __init__(self, lib, reader=False):
        self.reader = bool(reader)
        self._fn = {}
        for name in FUNCTIONS:
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = _SIGNATURES[name]
            self._fn[name] = fn
        self.started = False

    def _call(self, name, *args):
        with quiet():
            return self._fn[name](*args)

    def _check(self, name, *args):
        code = self._call(name, *args)
        if code != NO_ERROR:
            raise SdkCallError(name, code)

    def version(self):
        raw = self._call("Moza_GetSdkVersionString")
        return raw.decode("utf-8", "replace") if raw else None

    def start(self):
        self._check("Moza_Initialize")
        self.started = True

    def end(self):
        if self.started:
            self._call("Moza_Shutdown")
            self.started = False

    def devices(self):
        """Every device the SDK lists: {id, name, vendor_id, product_id, category, type, state,
        hid_devices}. The USB path is not read."""
        count = ctypes.c_uint32(MAX_DEVICES)
        infos = (DeviceInfo * MAX_DEVICES)()
        self._check("Moza_DeviceGetList", infos, ctypes.byref(count))
        out = []
        for info in infos[:min(count.value, MAX_DEVICES)]:
            out.append({"id": info.id, "name": info.name.decode("utf-8", "replace"),
                        "vendor_id": info.vendorId, "product_id": info.productId,
                        "category": info.category, "type": info.type, "state": info.state,
                        "hid_devices": info.hidDeviceCount})
        return out

    def open(self, device_id):
        handle = ctypes.c_void_p()
        self._check("Moza_DeviceOpen", ctypes.c_uint32(device_id), ctypes.byref(handle))
        if not handle.value:
            raise SdkCallError("Moza_DeviceOpen", -1)
        return handle.value

    def close(self, handle):
        self._check("Moza_DeviceClose", ctypes.c_void_p(handle))

    def parameter_id(self, handle, name):
        pid = ctypes.c_int32()
        self._check("Moza_DeviceParameterGetIdByName", ctypes.c_void_p(handle),
                    name.encode("utf-8"), ctypes.byref(pid))
        return pid.value

    def parameters(self, handle):
        """The device's parameter list as the SDK holds it: [(id, name, readable, writable)]."""
        count = ctypes.c_uint32(0)
        code = self._call("Moza_DeviceParameterGetList", ctypes.c_void_p(handle), None,
                          ctypes.byref(count))
        if code not in (NO_ERROR, 6):
            raise SdkCallError("Moza_DeviceParameterGetList", code)
        n = min(count.value, MAX_PARAMETERS)
        infos = (ParameterInfo * max(n, 1))()
        count = ctypes.c_uint32(n)
        self._check("Moza_DeviceParameterGetList", ctypes.c_void_p(handle), infos,
                    ctypes.byref(count))
        return [(i.id, i.name.decode("utf-8", "replace"), bool(i.readable), bool(i.writable))
                for i in infos[:min(count.value, n)]]

    def command(self, handle, command_id, values, wait=False):
        """One of COMMANDS with its fields in MOZA's order, as a list of integers (the C API's
        argument list, guide section 7); with `wait`, sent synchronously and its reply returned.
        Any other command id, and any command on a reader's Sdk, raises base.Refused before any DLL
        call."""
        if self.reader:
            raise base.Refused("no hold: a reader sends nothing")
        if command_id not in COMMANDS:
            raise base.Refused("command")
        args = Value()
        if not self._call("Moza_ValueCreate", VT_LIST, ctypes.byref(args), len(values)):
            raise SdkCallError("Moza_ValueCreate", -1)
        try:
            items = ctypes.cast(args.data.buf.data, _P(Value))
            for i, v in enumerate(values):
                items[i].type = VT_INT
                items[i].data.intValue = int(v)
            if not wait:
                self._check("Moza_DeviceCommandSend", ctypes.c_void_p(handle),
                            ctypes.c_int32(command_id), ctypes.byref(args))
                return None
            reply = Value()
            self._check("Moza_DeviceCommandSendSync", ctypes.c_void_p(handle),
                        ctypes.c_int32(command_id), ctypes.byref(args),
                        ctypes.c_int32(COMMAND_TIMEOUT_MS), ctypes.byref(reply))
            try:
                return decode(reply)
            finally:
                if reply.type in (VT_STRING, VT_BINARY, VT_LIST):
                    self._call("Moza_ValueDestroy", ctypes.byref(reply))
        finally:
            self._call("Moza_ValueDestroy", ctypes.byref(args))

    def read(self, handle, parameter_id, timeout_ms=READ_TIMEOUT_MS):
        """A parameter's value fetched from the device now (a read command, never a write)."""
        value = Value()
        self._check("Moza_DeviceParameterFetchSync", ctypes.c_void_p(handle),
                    ctypes.c_int32(parameter_id), ctypes.c_int32(timeout_ms), ctypes.byref(value))
        try:
            return decode(value)
        finally:
            if value.type in (VT_STRING, VT_BINARY, VT_LIST):
                self._call("Moza_ValueDestroy", ctypes.byref(value))


def decode(value, depth=0):
    """A MOZA_VALUE as a Python value."""
    t = value.type
    if t == VT_INT:
        return value.data.intValue
    if t == VT_UINT:
        return value.data.uintValue
    if t == VT_DOUBLE:
        return value.data.doubleValue
    if t == VT_BOOL:
        return bool(value.data.boolValue)
    if t in (VT_STRING, VT_BINARY):
        buf = value.data.buf
        raw = ctypes.string_at(buf.data, buf.size) if buf.data and buf.size else b""
        return raw.decode("utf-8", "replace") if t == VT_STRING else raw.hex()
    if t == VT_LIST and depth < 4:
        buf = value.data.buf
        if not buf.data:
            return []
        items = ctypes.cast(buf.data, _P(Value))
        return [decode(items[i], depth + 1) for i in range(min(buf.size, 256))]
    return None


def flight_bases(devices):
    return [d for d in devices if d["category"] == CATEGORY_AS and d["type"] & TYPE_AS_FLIGHTBASE]


def describe(device):
    """A device's category and type in words."""
    if device["category"] == CATEGORY_AS:
        kind = ", ".join(w for bit, w in sorted(AS_TYPE_WORDS.items()) if device["type"] & bit)
    else:
        kind = "type %d" % device["type"]
    return "%s: %s" % (CATEGORY_WORDS.get(device["category"], str(device["category"])), kind or "?")


def _held_words(note):
    """(what, pid) from a hold's note for a refusal's words: a short lower-case word and a whole
    number, each "?" otherwise (the note is another process's file and is never trusted)."""
    note = note if isinstance(note, dict) else {}
    what, pid = note.get("what"), note.get("pid")
    if not (isinstance(what, str) and 0 < len(what) <= 16 and what.isascii() and what.isalpha()
            and what.islower()):
        what = "?"
    if not (isinstance(pid, int) and not isinstance(pid, bool) and 0 < pid < 1 << 32):
        pid = "?"
    return what, pid


class MozaBase(base.Base):
    """The AB6 through MOZA's SDK: open, info and close (reads, stage M1) and the effect methods of
    the base protocol (stage M2). Every effect method runs `base.check_command`, then converts its
    units (`raw`, `raw_period`), and only then calls the DLL: a refused command, or one that needs a
    full scale not set, makes no DLL call. An SDK error becomes BaseFault with the error's name;
    "service not found", "device not found", "not open" and "invalid handle" become BaseUnavailable.

    **The machine's hold** (plan 13.18, L2 to L4; `hold.py`): a sending base (the default) takes the
    hold in `open()` before the DLL is loaded, as HOLD_WHAT; another holder gives `base.BaseHeld`
    and a hold file that cannot be used `base.BaseUnavailable`, with nothing loaded either way. It
    gives the hold back last, after the SDK's end, in `close()` (which every failure of `open()`
    after the take runs or mirrors). `_send`, the one path of every command, refuses
    (`base.Refused`, no DLL call) while no hold is held. `MozaBase(reader=True)` takes no hold: it
    opens and reads beside a holder (the probe, `tools/cockpit_preset.py`) and sends nothing; its
    `sdk` is a reader's `Sdk`, whose `command()` is refused too."""

    READ = READ_PARAMETERS              # the parameters open() looks up and info() reads
    HOLD_WHAT = "service"               # the word in the hold's note

    def __init__(self, manifest=None, sdk_dir=None, loader=None, sleep=time.sleep,
                 wait_s=DEVICE_WAIT_S, reader=False, hold_path=None):
        self._manifest, self._sdk_dir, self._loader = manifest, sdk_dir, loader
        self._sleep, self._wait_s = sleep, wait_s
        self.reader = bool(reader)      # True: no hold, reads only (L4)
        self._hold_path = hold_path     # None: hold.path(), read at the open
        self._hold = None               # the hold.Hold while a sending base is open
        self.devices_seen = None        # the last device list open() read (for the probe)
        self._session = None            # the session's quiet(), from the load to the shutdown
        self.sdk = None
        self.handle = None
        self.device = None
        self.ids = {}                   # READ_PARAMETERS' key -> the id the SDK gives its name
        self.started = False            # the FFB session (MainCtrl_FfbControl 2 then 1) was started
        self._types = {}                # slot -> the effect type registered there this session

    def _take_hold(self):
        """The machine's hold, before anything is loaded (L2)."""
        try:
            return hold.take(self.HOLD_WHAT, self._hold_path)
        except hold.Held as e:
            raise base.BaseHeld("held by another scffb program (%s, pid %s)"
                                % _held_words(e.note)) from None
        except hold.Unusable:
            raise base.BaseUnavailable("the hold file cannot be used") from None

    def _release_hold(self):
        h, self._hold = self._hold, None
        if h is not None:
            h.release()

    def open(self):
        if self.handle is not None:
            return self.info()
        if not self.reader and self._hold is None:
            self._hold = self._take_hold()          # before the session's quiet() and the load
        try:
            self._session = ExitStack()
            self._session.enter_context(quiet())
            sdk = Sdk(load(self._manifest, self._sdk_dir, self._loader), reader=self.reader)
            sdk.start()
        except BaseException as e:
            try:
                if self._session is not None:
                    self._session.close()
            finally:
                self._session = None
                self._release_hold()                # nothing was started: the hold goes back
            if isinstance(e, SdkCallError):
                raise base.BaseUnavailable(str(e)) from None
            raise
        self.sdk = sdk
        try:
            waited = 0.0
            while True:
                self.devices_seen = sdk.devices()
                found = flight_bases(self.devices_seen)
                if found or waited >= self._wait_s:
                    break
                self._sleep(DEVICE_POLL_S)
                waited += DEVICE_POLL_S
            if not found:
                raise base.BaseUnavailable("no flight base listed")
            self.device = found[0]
            self.handle = sdk.open(self.device["id"])
            self.ids = {}
            for key, name in self.READ:
                try:
                    self.ids[key] = sdk.parameter_id(self.handle, name)
                except SdkCallError:
                    self.ids[key] = None
            return self.info()
        except BaseException:
            self.close()
            raise

    def info(self):
        if self.handle is None:
            raise base.BaseUnavailable("not open")
        raw = {}
        for key, _ in self.READ:
            pid = self.ids.get(key)
            raw[key] = self.sdk.read(self.handle, pid) if pid is not None else None
        out = {"model": self.device["name"], "mode": MODE_WORDS.get(raw["mode"]),
               "mode_value": raw["mode"], "work_mode": WORK_MODE_WORDS.get(raw["work_mode"]),
               "work_mode_value": raw["work_mode"]}
        for key in ("strength", "spring", "damper", "inertia"):
            out[key] = raw[key]
        out["ffb_on"] = None if raw["ffb_on"] is None else bool(raw["ffb_on"])
        for key, _ in self.READ[len(READ_PARAMETERS):]:         # BenchBase's more (none here)
            out[key] = raw[key]
        return out

    def torque(self):
        """The base protocol's read (plan 13.6): {"x": .., "y": ..}, the motor's torque reading per
        axis as `torque_xy` reads it, or None when the SDK does not give the parameters. The service
        calls it only with --trace, through `Governor.torque()` (R60)."""
        try:
            tx, ty = self.torque_xy()
        except base.BaseUnavailable:
            raise
        except base.BaseFault:
            return None
        return {"x": tx, "y": ty}

    def torque_xy(self):
        """(x, y): the motor's output torque now, as the SDK hands it back (FULL_TORQUE at 100 % of
        the base's torque), read with SDK parameters 95 and 96 through `Sdk.read`: a read, never a
        write (R1). Their ids are looked up by name at the first call (BenchBase's at its open). The
        bench reads it (plan 4.6 A). BaseFault when the SDK does not give the parameters."""
        if self.handle is None:
            raise base.BaseUnavailable("not open")
        for key, name in TORQUE_PARAMETERS:
            if key not in self.ids:
                try:
                    self.ids[key] = self.sdk.parameter_id(self.handle, name)
                except SdkCallError:
                    self.ids[key] = None
        ids = [self.ids.get(key) for key, _ in TORQUE_PARAMETERS]
        if None in ids:
            raise base.BaseFault("torque not readable")
        out = []
        for pid in ids:
            value = self.sdk.read(self.handle, pid)
            if not _number(value):
                raise base.BaseFault("torque not readable")
            out.append(float(value))
        return tuple(out)

    # -- the effect commands (stage M2) ---------------------------------------------------------

    def _send(self, command_id, values, wait=False):
        """One command to the open base; SDK errors as BaseUnavailable or BaseFault. The one path
        of every command: without the machine's hold (a reader, or a base not open) it is refused
        before any DLL call (plan 13.18 L3)."""
        if self._hold is None:
            raise base.Refused("no hold: a reader sends nothing")
        if self.handle is None or self.sdk is None:
            raise base.BaseUnavailable("not open")
        try:
            return self.sdk.command(self.handle, command_id, values, wait)
        except SdkCallError as e:
            if e.code in UNAVAILABLE_CODES:
                raise base.BaseUnavailable(str(e)) from None
            raise

    def start_ffb(self):
        """MOZA's session start (guide section 4): MainCtrl_FfbControl(2), reset and free every
        effect, then (1), start the FFB calculation. Every slot must be registered again after it."""
        self._types = {}
        self._send(CMD_CONTROL, [CONTROL_RESET], wait=True)
        self._send(CMD_CONTROL, [CONTROL_START], wait=True)
        self.started = True

    def _register(self, slot, kind):
        """The slot registered with `kind`'s type this session (MainCtrl_FfbNewEffect, sent and
        checked synchronously as the guide asks); a slot that held another type is freed first."""
        if not self.started:
            self.start_ffb()
        if self._types.get(slot) == kind:
            return
        if slot in self._types:
            self._send(CMD_OPERATION, [slot, OP_FREE])
            del self._types[slot]
        reply = self._send(CMD_NEW, [EFFECT_TYPES[kind], slot], wait=True)
        if reply != slot:                   # 0 is a failure; 1 to 80 the index registered
            raise base.BaseFault("MainCtrl_FfbNewEffect: not registered")
        self._types[slot] = kind

    def _play(self, slot, kind, command_id, fields):
        """Register if needed, update the slot's parameters, then start it: an update does not
        extend a running effect's duration [ref: plan F8], so every send is followed by a start."""
        self._register(slot, kind)
        self._send(command_id, fields)
        self._send(CMD_OPERATION, [slot, OP_START])

    def _units_gate(self):
        """R42, R45: the service's effects wait for the bench's confirmation of the units, made at
        the present full scale and at or above the present raw ceiling (T1046)."""
        u = UNITS_CONFIRMED
        ceiling = u.get("raw_ceiling") if isinstance(u, dict) else None
        if not (isinstance(u, dict) and isinstance(u.get("stamp"), str) and u["stamp"].strip()
                and _same(u.get("full_scale"), FULL_SCALE.get("magnitude"))
                and isinstance(ceiling, int) and not isinstance(ceiling, bool)
                and RAW_CEILING <= ceiling):
            raise UnitsUnconfirmed("units not confirmed by the bench at this ceiling")

    def _spring_gate(self):
        """Plan 13.7 R61, 13.22.4 G8, R122: the service's spring waits for the bench's `grip` step,
        made at the present saturation scale, and sends no saturation ceiling the bench has not
        sent: the record's `ceiling` is a whole number (an int, not a bool or a float) at least the
        present SATURATION_CEILING. A record without one is refused."""
        s = SPRING_CONFIRMED
        if not (isinstance(s, dict) and isinstance(s.get("stamp"), str) and s["stamp"].strip()
                and _same(s.get("unit"), FULL_SCALE.get("saturation"))):
            raise SpringUnconfirmed("the spring's unit not confirmed by the bench")
        ceiling = s.get("ceiling")
        if not (isinstance(ceiling, int) and not isinstance(ceiling, bool)
                and SATURATION_CEILING <= ceiling):
            raise SpringUnconfirmed("the spring's ceiling not confirmed by the bench")

    def periodic(self, slot, wave, axis, magnitude, period_ms, duration_ms):
        base.check_command("periodic", slot, axis, magnitude, period_ms, duration_ms, wave=wave)
        self._units_gate()
        enable, dx, dy = AXIS_FIELDS[axis]
        fields = [slot,                              # effectBlockIndex
                  raw("magnitude", magnitude),       # magnitude (int16)
                  0,                                 # offset: always 0, zero-mean (plan A3)
                  0,                                 # phase
                  raw_period(period_ms),             # period (uint32)
                  int(round(duration_ms)),           # duration, ms (guide 5.1: "Duration in ms")
                  enable,                            # enableAxis (uint8): X 1 + Y 2 + direction 4
                  dx, dy]                            # directionX, directionY: angle * 100 (U7)
        self._play(slot, wave, CMD_PERIODIC, fields)

    def _condition(self, kind, slot, axis, coefficient, saturation, duration_ms):
        c, s = raw("coefficient", coefficient), raw("saturation", saturation)
        enable, dx, dy = AXIS_FIELDS[axis]
        fields = [slot,                              # effectBlockIndex
                  0,                                 # parameterBlockOffset
                  0,                                 # centerPointOffset: the base's own center
                  c, c,                              # positiveCoefficient, negativeCoefficient
                  s, s,                              # positiveSaturation, negativeSaturation
                  0,                                 # deadBand
                  int(round(duration_ms)),           # duration, ms
                  enable,                            # enableAxis (uint8): X 1 + Y 2 + direction 4
                  dx, dy]                            # directionX, directionY: angle * 100 (U7)
        self._play(slot, kind, CMD_CONDITION, fields)

    def spring(self, slot, axis, coefficient, saturation, duration_ms):
        base.check_command("spring", slot, axis, saturation, None, duration_ms,
                           coefficient=coefficient)
        self._units_gate()
        self._spring_gate()
        self._condition("spring", slot, axis, coefficient, saturation, duration_ms)

    def stop(self, slot):
        if not (isinstance(slot, int) and not isinstance(slot, bool) and slot in limits.SLOTS):
            raise base.Refused("slot")
        if self.handle is None:
            raise base.BaseUnavailable("not open")
        if self.started:                    # no session: nothing of ours plays
            self._send(CMD_OPERATION, [slot, OP_STOP])

    def stop_all(self):
        """MainCtrl_FfbControl(3), stop all effects (guide 6.2), sent and checked synchronously."""
        self._send(CMD_CONTROL, [CONTROL_STOP_ALL], wait=True)

    def close(self):
        """stop_all when a session was started, then release the device and end the SDK, and
        last give the machine's hold back (none on a reader); idempotent. Each release happens
        whether or not the step before it worked."""
        sdk, handle, session = self.sdk, self.handle, self._session
        try:
            try:
                if self.started and handle is not None:
                    self.stop_all()
            except base.BaseError:
                pass
            finally:
                self.started = False
                self._types = {}
            self.handle = None
            self.sdk = None
            self._session = None
            try:
                if sdk is not None:
                    try:
                        if handle is not None:
                            sdk.close(handle)
                    finally:
                        sdk.end()
            finally:
                if session is not None:
                    session.close()
        finally:
            self._release_hold()                    # after the SDK's end, whatever raised (L2)


def check_constant(slot, axis, magnitude, duration_ms):
    """The refusals of a constant push (the bench's alone, R4): base.check_command's, on the
    magnitude's size; its sign is the direction."""
    if not _number(magnitude):
        raise base.Refused("magnitude")
    base.check_command("periodic", slot, axis, abs(magnitude), limits.PERIOD_MS[0], duration_ms,
                       wave="sine")                     # the same limits; wave and period unused


class BenchBase(MozaBase):
    """MozaBase with what the bench needs to measure the stick and no service may play (R4): a
    constant push and a damper (the torque reading is MozaBase's; its ids are looked up here at the
    open). Only `bench.py` names this class (a text test holds it). The push and the damper pass the
    same refusals as every other command (`base.check_command`) and the same conversion and raw
    ceilings (`raw`). It is not held by UNITS_CONFIRMED (R42): the bench has its own gate, its
    `scale` step (R43, R46). Its `info()` also reads BENCH_PARAMETERS."""

    READ = READ_PARAMETERS + BENCH_PARAMETERS
    HOLD_WHAT = "bench"

    def open(self):
        out = super().open()
        if self.handle is not None:
            for key, name in TORQUE_PARAMETERS:
                if key not in self.ids:
                    try:
                        self.ids[key] = self.sdk.parameter_id(self.handle, name)
                    except SdkCallError:
                        self.ids[key] = None
        return out

    def _units_gate(self):
        """The bench sends whatever UNITS_CONFIRMED holds (its `scale` step is its gate)."""

    def _spring_gate(self):
        """The bench sends a spring whatever SPRING_CONFIRMED holds: the bench measures the unit,
        by its hands-on `grip` step (plan 13.22; the record SPRING_CONFIRMED names is a passed
        `grip` run, stage G-B), `offset`, its hands-off cross-check, was closed unpassed on the user's word (plan 13.23.18). The
        hands-off `spring` step (plan 13.7) could not find it (plan 13.18.5)."""

    def constant(self, slot, axis, magnitude, duration_ms):
        """A constant push on one axis; the sign of `magnitude` is its direction."""
        check_constant(slot, axis, magnitude, duration_ms)
        fx, fy, enable, dx, dy = CONSTANT_AXIS_FIELDS[axis]
        fields = [slot,                                  # effectBlockIndex
                  raw("magnitude", magnitude),           # magnitude (int16, signed)
                  int(round(duration_ms)),               # duration (guide 5.1: "Duration in ms")
                  fx, fy, enable,                        # enableAxis: field0 X, field1 Y,
                                                         # field2 DirectionEnable (guide 5.1)
                  dx, dy]                                # directionX, directionY: angle * 100 (U7)
        self._play(slot, "constant", CMD_CONSTANT, fields)

    def damper(self, slot, axis, coefficient, saturation, duration_ms):
        """A damper on one axis, as `spring` with MOZA's Damper type (guide section 3, type 9)."""
        base.check_command("spring", slot, axis, saturation, None, duration_ms,
                           coefficient=coefficient)
        self._condition("damper", slot, axis, coefficient, saturation, duration_ms)

    @staticmethod
    def _check_spring_raw(slot, axis, coefficient, saturation, duration_ms, center=0):
        """The refusals of a raw spring (plan 13.22.4 G7, R120), before anything is sent: a
        coefficient that is not an int from 0 to BENCH_COEFFICIENT_CEILING, a saturation that is not
        an int from 0 to BENCH_SATURATION_CEILING (a bool or a float is refused), a `center` that is
        not an int from -BENCH_CENTER_MAX to BENCH_CENTER_MAX (plan 13.23, R131; a bool or a float is
        refused), and a slot, axis or duration base.check_command refuses."""
        for name, value, ceiling in (("coefficient", coefficient, BENCH_COEFFICIENT_CEILING),
                                     ("saturation", saturation, BENCH_SATURATION_CEILING)):
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= ceiling:
                raise base.Refused(name)
        if not isinstance(center, int) or isinstance(center, bool) or \
                not -BENCH_CENTER_MAX <= center <= BENCH_CENTER_MAX:
            raise base.Refused("center")
        base.check_command("spring", slot, axis, 0, None, duration_ms, coefficient=0)

    def spring_raw(self, slot, axis, coefficient, saturation, duration_ms, center=0):
        """A spring on one axis with its `coefficient` and `saturation` as MOZA's RAW integers, both
        signs equal, no dead band (plan 13.22.4 G7, R120): the bench's `grip`, `coef` and `offset`
        steps, which send values the service's `raw()` ceilings refuse. `center` is the raw
        `centerPointOffset` (plan 13.23, OF2, R131): 0, the base's own center, unless the `offset`
        step moves it; with it left out the fields are those of `grip` and `coef`. Held to the
        bench's own ceilings by _check_spring_raw before any DLL call; not held by SPRING_CONFIRMED.
        Its arguments are named as test_hold.py's table names them (a reader is refused at the send)."""
        self._check_spring_raw(slot, axis, coefficient, saturation, duration_ms, center)
        enable, dx, dy = AXIS_FIELDS[axis]
        fields = [slot,                                  # effectBlockIndex
                  0,                                     # parameterBlockOffset
                  center,                                # centerPointOffset: 0, the base's own center
                  coefficient, coefficient,              # positiveCoefficient, negativeCoefficient
                  saturation, saturation,                # positiveSaturation, negativeSaturation
                  0,                                     # deadBand
                  int(round(duration_ms)),               # duration, ms
                  enable,                                # enableAxis (uint8)
                  dx, dy]                                # directionX, directionY: angle * 100 (U7)
        self._play(slot, "spring", CMD_CONDITION, fields)

    def damper_raw(self, slot, axis, coefficient, saturation, duration_ms):
        """A damper on one axis with its `coefficient` and `saturation` as MOZA's RAW integers, both
        signs equal, no dead band, the base's own center: `damper` with MOZA's Damper type (guide
        section 3, type 9) on `spring_raw`'s raw path (the lead's ruling A2 on stage G-B, Dec 14).
        The bench's hands-off `damper` step sends through it so that G-B's measured scale
        (FULL_SCALE["saturation"] 32767) does not move the raw it was benched and reviewed with
        (R52, R62). Held to the same refusals as `spring_raw` (_check_spring_raw, the bench's own
        ceilings) before any DLL call; MozaBase has none. Its arguments are named as test_hold.py's
        table names them (a reader is refused at the send)."""
        self._check_spring_raw(slot, axis, coefficient, saturation, duration_ms)
        enable, dx, dy = AXIS_FIELDS[axis]
        fields = [slot,                                  # effectBlockIndex
                  0,                                     # parameterBlockOffset
                  0,                                     # centerPointOffset: the base's own center
                  coefficient, coefficient,              # positiveCoefficient, negativeCoefficient
                  saturation, saturation,                # positiveSaturation, negativeSaturation
                  0,                                     # deadBand
                  int(round(duration_ms)),               # duration, ms
                  enable,                                # enableAxis (uint8)
                  dx, dy]                                # directionX, directionY: angle * 100 (U7)
        self._play(slot, "damper", CMD_CONDITION, fields)
