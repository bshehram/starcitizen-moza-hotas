# The session recorder: the rig reader's part (stage R2)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 6028-6161. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

It stood under "The rig's inputs" (`rig-inputs.md`), which is the reader it adds to. "Not yet run with the game" in its opening is of 2026-12-04: see `recorder.md`'s first lines.

Sections:

- With a sink, and with none
- Every button, one finder; a device whose button field is not that run; numbering; the settle window; stamps; axes; the look; bounds; `rigstat`; faults and order; no new call to a device
- Measured; rules the code keeps, with the test that fails without each; closed by T256

### The recording (stage R2, 2026-12-04)

The session recorder's rig part, built by T226 from T220's design (`.claude/scbot/notes/T220/DESIGN.md`
§4.4, git-ignored; reviewed by T223), reviewed by T232, fixed by T239, confirmed by T254, its low
findings fixed by T256 and reviewed by T257 [built and
tested over the fakes; measured with the real devices, game closed, 2026-12-04, both recording all
their buttons and 8 axes; not yet run with the game; in a service with R1's recorder since stage
R3, over the fakes and a stand-in backend only]. With a sink (`RigReader(..., sink=, classify=,
say=)`; since stage R3 the service hands it `_rec_sink`, which forwards to the recorder's `emit`
while a recording is asked for, `_rec_classify` from the service's game ids and its own window, and
the service's `log.warning`: "The session recorder in the service" below) the
reader hands on every button's press and release of both devices, and the rest of the design's
§4.4 table. **With no sink nothing of this runs:** no span finder, no axis work, no extra look, the
recording's functions never looked up (`TheNoSinkPath`), and `take()` gives today's 3-tuples.

- **Every button, one finder.** `record_all()` (the reader calls it when it has a sink) makes the HID
  backend learn, at each open, where usages 1 to 128 of report id 1 sit: each usage's place found
  with `HidP_SetUsages` on a blank report, all 128 in **one run of 128 bits**, usage n at the run's
  bit n-1. `dev.span` is (first byte, end, shift): 16 bytes and shift 0 when the run starts on a
  byte, as the MTQ's does (usage 1 at bit 0 of byte 17), 17 bytes with a shift of 4 when it starts
  inside one, as the AB6's does (usage 1 at bit 4 of byte 17 [seen 2026-12-03, the AB6's own
  preparsed data, read only]; the 13:29 measurement that day, under a 16-byte rule, showed the AB6 as
  "no buttons"). The bits beside the run in its first and last byte are no button (`_ALL_BUTTONS`
  masks them). The design's text said "the 16-byte span"; the rule is the run of 128 bits
  (`TheAB6sRun`, `BothWays.test_the_ab6_s_run_starting_inside_a_byte`). Then every button report's
  span is compared with the one before (a batch of equal reports takes one comparison); each changed
  bit is an edge, in report order, the lowest button first within a report. The watched steps
  `buttons()` gives are taken from the same finder, and with a sink `take()`'s watched rising edges
  come from those edges, so each carries its `btn` line's `seq` (`OneFinder`). A backend without
  `changes()` (a stand-in) gives its edges from its masks, at the poll's time, `est` 0.
- **A device whose button field is not that run records no buttons:** no `btn` or `held` line, and
  `take()` follows today's rule for it (`NoSpan`). `status()["record"]` says what each device records:
  `{"mtq": {"buttons": "all buttons" | "no buttons", "axes": n, "why": null | words} | null, "ab6":
  ..., "errors": n}` (`null` before the device is found). `why` is null with all buttons, else fixed
  words: `_learn_span`'s three ("the buttons are not in report id 1", "the buttons 1 to 128 are not
  all in report id 1", "the buttons are not one run of 128 bits in report id 1"), "no button run was
  found", "not told" (a backend that gives edges and no `recorded()`), or `LEARN_FAULT` with the
  error's class ("the button field could not be read (ValueError)") for a raise while learning.
  `HidBackend.recorded(key)` gives `(words, axes, why)`; a backend that gives two has `why` null.
  `errors` is `record_errors`: a sink, `classify` or `recorded()` that raised, and a learning fault
  (once at each acquire). A learning fault is also said once per device and why through `say`, a
  callable `(fmt, *args)` ("rig reader: MTQ records no buttons: the button field could not be read
  (ValueError)"), at most 50 kinds (`say_once`); without `say` nothing is said, the words stay in
  `status`. The reader has no logger of its own: the service's logger does not propagate, so a
  module logger would never reach `service.log`.
- **Numbering.** `seq` counts every edge found after the settle window, both devices, MTQ first
  within a poll; it never starts again within one reader. An edge the mute or the rate bound keeps
  from the sink still uses its number (so a gap in the `btn` lines' numbers is an edge not written,
  counted in the `mute` and `drop` lines), and a watched press muted for the sink still reaches
  `take()` with its number. Without a sink the numbers count the watched rising edges only.
  `take(with_seq=True)` gives `(device, button, pid, seq)`.
- **The settle window holds for every button:** no edge of any button in it; at its end one `held`
  line with the buttons down (the MTQ at rest: 17, 22, 26, 28, 30, 43, 49), at every acquire, after
  a `found` line; a drop is a `lost` line.
- **Stamps** (the design's §4.3): a `btn` line's `mono_ns` is the poll's less the report's place back
  from the newest at the device's report period (`REPORT_NS`: 1.0 ms MTQ, 1.036 ms AB6), `est` 1; a
  read left pending at the last poll is anchored at that poll plus a period per report; `gap` 1 when
  the change is at a full batch's first button report. **Not as the design reckons [seen
  2026-12-03]:** `time.monotonic` on this PC's Python 3.12.10 is GetTickCount64, resolution 15.6 ms,
  so the poll's own time is known only to a tick, and the error bound of an estimate is that tick
  plus two report periods, not two periods. `clock_ns` is injectable (the tests' clock).
- **Axes.** At the open, each axis of the button report with a place of its own (one page-1 usage X
  to Dial in one cap, one field, its bytes found with `HidP_SetUsageValue`'s largest value on a blank
  report, in a row, away from the report id and the button run; a usage named twice, a field that
  sets nothing, fails, lands in the buttons or has no range is left out). Each poll, the newest
  report's axis bytes against the last poll's: a change starts a span (`axis` `s` 1, with `fg`), 1 s
  (`AXIS_QUIET_SECONDS`) without one ends it, and only then is the value read
  (`HidP_GetUsageValue`, scaled by the cap's logical range, a signed field and a maximum written
  short handled), `pos` to three decimals, **null when the value could not be read** (the writer's
  one form for it; -1.0, the form before T239, is refused there). Nothing while the span runs;
  nothing in the settle window.
- **The look** stays one a poll, now at a poll with any edge or an axis start; `fg` is
  `classify(pid)` if it is one of `FG_WORDS`, else "unknown" (also with no `classify`, and counted
  when it raises). The id goes to `take()` as before and nowhere else.
- **Bounds that never touch `take()`:** a button with more than `MUTE_EDGES` (120) edges in
  `MUTE_WINDOW` (2 s) is muted (`mute` `s` 1) until `MUTE_QUIET` (5 s) passes with none, then
  unmuted (`s` 0, `n` the edges not written); at most `RECORD_BTN_RATE` (100) edges a second a device
  reach the sink, the rest in a `drop` line (`why` "rate") when the second is over. An encoder spun
  at 20 clicks a second (40 edges) is never muted (`Bounds`).
- **`rigstat`** every `RIGSTAT_SECONDS` (10) a device: polls, full batches, reports, the largest
  unseen gap (the poll interval less the reports taken, for a full batch) and the poll interval's
  95th percentile, in ms.
- **Faults and order:** a sink or `classify` that raises is counted in `errors` and `record_errors`
  and never stops the thread; a fault in a device's edges falls back to today's rule for its watched
  edges. The `btn` lines of a poll go to the sink before its `take()` edges are queued, on purpose,
  so that the service's `rule` line follows its `btn` (`TheOrder`); the cost is that the sink and
  `classify` delay the MODE cell's edge by their own time, so both must stay cheap (R3's `classify`
  reads two references the service already holds and walks no process table; if it ever must,
  queue the edges first and change `TheOrder` with the reason).
- **No new call to a device:** the three functions (`HidP_GetValueCaps`, `HidP_SetUsageValue`,
  `HidP_GetUsageValue`, in `_RECORD_SIGNATURES`) parse a blank report or one received.

**Measured** [seen 2026-12-04, 10:59 to 11:04 AM, the game closed, hands off the rig] as H1 was:
three processes side by side for 300 s after 10 s of warm-up (`.claude/scbot/notes/T226/run_measure.py`
and `measure_rec.py`; a stand-in sink, a deque append under a lock, as R1's `emit`): the service with
no reader 0.0156 % of one core, the HID reader 0.2187 %, the same with a sink 0.2240 %, so the
recording costs 0.005 points (the target was at most 0.05), about one tick of the process clock
(15.6 ms over 300 s), which is as fine as this run resolves. 40 reads a second in each, no error,
both devices `"all buttons"` with 8 axes, every batch through the span finder, `held` lines for both.
An earlier run at 10:49 went under other crews' suites (up to 46 processes, 82 % load) and gave noise
of the same size. Over the fakes (no device, `bench_poll.py`), the recording adds 9 us a poll with
every report alike, 11 us with force-feedback reports between, and 27 us (0.053 points) when every
report differs, as when an axis moves in each: the in-flight case, which the measurement at rest does
not show. The Dec 3 measurement (13:29) is void: the AB6 then recorded no buttons. T239's fix round
changed no span code.

**Rules the code keeps, with the test that fails without each:** T226's mutation run
(`.claude/scbot/notes/T226/mutate.py` on a copy, 2026-12-04 10:17 to 10:25 AM, before the fix round;
23 mutations, each caught by the three rig files): the settle window for buttons that are not
watched (`Held`, `AxisSpans`); one finder, not two (`BothWays`); `seq` in `take(with_seq=True)`
(`BothWays`); the mute kept off `take()`, and the unmute
(`Bounds.test_a_chattering_button_is_muted_then_unmuted`); no pid in `fg` (`AxisSpans`, `BothWays`);
the no-sink path with no span finder (`TheNoSinkPath.test_nothing_of_the_recording_runs`); the rate
bound (`Bounds.test_over_100_a_second_on_a_device_is_a_drop_line`); the mute (`Bounds`,
`TheContract`); the `held` line (`Held`, `BothWays`); a pending read's anchor and the `gap` mark
(`EveryButton.test_the_stamps_est_and_gap`); a sink that raises (`ASinkThatRaises`); `classify` that
raises and a word not in `FG_WORDS` (`TheForegroundWord.test_the_words`); an axis span ended only
after 1 s quiet (`AxisSpans.test_a_span_and_its_end`); the run's place check and the axis-overlap
check (`NoSpan`, `TheAB6sRun`); and the run of 128 bits that starts inside a byte. After the fix round
(review T254's run on the confirmed copy, 2026-12-04): the span read by the axis learner (before T239
a three-field span raised there, the raise was swallowed and both devices recorded nothing; now
`TheAB6sRun.test_the_run_is_learned_with_its_shift` also asserts `errors` 0), the AB6's shift (4
tests), the hidden learning fault (`test_a_fault_while_learning_is_counted_named_and_said_once`), the
null `pos` (`AxisSpans.test_a_value_that_cannot_be_read_ends_its_span_with_null`) and the line order
(`TheOrder`) are each caught.

**Closed by T256 (2026-12-04):** the rules review T254 found without a test have one each in
`test_riginput_record.py`: `TheSayOnce` (each kind once, at most 50, and a `say` that raises is
swallowed, also end to end with a learning fault, where without the `except` the reader's thread
would end: `_run` holds `_loop` in a `try` with only a `finally`) and `TheRecordedWords` (a
`recorded()` of the older 2-tuple form reads `why` null; one that returns nothing, a 4-tuple or a
list reads "no buttons", 0 axes, "not told"; one that raises is counted). The comment on
`_rec_info` in `RigReader.__init__` now says three.
