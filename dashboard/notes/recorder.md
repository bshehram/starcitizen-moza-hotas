# The session recorder: the writer and the file (stage R1)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 6162-6419. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

The recorder is in five files: this one, `recorder-rig.md` (the rig reader's part, R2), `recorder-service.md` (in the service, R3), `recorder-reader.md` (`scdash.py record` and `last`, R4) and `recorder-checks.md` (the reader's checks). Where an opening says "not yet run with the game", read it by its date: recordings of the game exist since 2026-12-04 (`recorder-reader.md`, "T278").

Sections:

- The switch (`record.enabled`); the calls
- The closing state (T539)
- `status()`; the writer; the file (`data/record/run-<UTC start>Z.jsonl`)
- What a line may hold (the writer judges every line)
- Bounds and rotation
- For R3 and R4; closed by T256; measured

## The session recorder (stage R1, 2026-12-04)

The writer and its setting, built by T225 from T220's design (`.claude/scbot/notes/T220/DESIGN.md`,
git-ignored, §4.2 to §4.8, §5, §6; reviewed by T223), reviewed by T232, fixed by T239, confirmed by
T254, its low findings fixed by T256 and reviewed by T257. Why it exists:
[`DECISIONS.md`](../DECISIONS.md) TM-15 and DP-10. The rig reader's sink is stage R2 ("The
recording" above); the service's emits, the open and close by run of the game, the live look of
the switch and `status.record` are stage R3 ("The session recorder in the service" below); the
reader (`scdash.py record`) is stage R4 ("The session recorder's reader" below).

**The switch.** `record.enabled`, `false` in `config.DEFAULTS` and `config.example.json`, so a clone
and every test instance record nothing; the user's own `data/config.json` turns it on (their answer
of 2026-12-03, as `rig_input`). `config.record_setting` judges the block alone and fails closed: a
`record` that is not an object, a key other than `enabled` (a `_` comment aside), an `enabled` that is
not true or false, or a `config.json` that cannot be read or is damaged at the start gives
`{"enabled": false, "refused": <fixed words>}` (the words name no value from the file); no
`record`, or none with `enabled`, is the default. `load_settings` adds no note of its own for it.
Not in the settings pop-up (the user, the same day).

**The calls.** `Recorder(data_dir, log, clock=time.time, mono_ns=time.monotonic_ns)`. `emit(kind,
mono_ns, fields)`, `open(why, head_fields)` and `close(why)` each take the recorder's own lock, append
one entry to a deque and return: none blocks, none raises (a fault is counted in `errors`). `open()`
reads the two clocks for the recording's anchor; it starts the writer thread the first time; a
recording still open is closed first. An emit is refused at the door, counted in `dropped`, when no
recording is asked for (no `open()` since the last `close()`, or the open failed, or the recording
ended at a bound or after three failed writes: a generation number keeps a failure from refusing a
later open). Past `RECORD_QUEUE` (4,000) queued entries an emit is counted in `dropped`, and a
`drop` line ("queue full") says how many, placed where the first was lost, once the writer gets to
them; opens and closes have `RECORD_COMMANDS` (100) of room past that, and past it are refused and
counted in `errors`. `stop()` is a flag: the writer runs what is queued, closes a recording still
open ("service stopped") and ends; nothing is taken after it. `join(timeout)` waits at most
`timeout` (`RECORD_JOIN_SECONDS`, 2 s, by default) and, when the writer is still alive (a stalled
disk), says once in the log "the recorder's writer did not end within 2 s; its recording is left
without an end line" and returns False.

**The closing state** (T539, Dec 9; plan `.claude/scbot/notes/T539/PLAN.md` §5.4, §5.5). The writer
gives each line it wrote (the dict that was encoded, after the filters: the head, `tel`, `page`, the
rig's and the service's kinds, `sync`, `drop`, and the `end` line once written) to a
`closing.Closing` (`scdash/closing.py`, one fold shared with the readers), which keeps the last known
value of each item with the time it last held: each `tel` reading under its name, and the page line's
`state`, `where`, `ship`, `view`, `mode`, `master` and `op` as `page.<key>`. Since stage K2 an entry
also carries `s`, since when its value holds: kept while lines repeat the value (the same value of the
same type; a `full` line every 300 s does not move it), set anew when the value changes or holds again
after it stopped; an entry of a `last.json` written before K2 has `s` null. So the fuel last sent and
the ship last sat in can be told apart when they are two ships' (`closing.glance`, "The closing state
on the page" below). At most `closing.MAX_ITEMS` (1024) names are kept; since review K1's finding F1 a
new name past it takes the place of the oldest name carried from an earlier recording that this one
has not seen (the smallest `t`, then the first by name), so a recording's own names, the balance among
them, always reach `last.json` however full the carried state was; with no carried name left, a new
name is ignored. A line the disk refused is
not given to it, so nothing reaches the closing state that is not in the recording. It is kept in
`data/record/last.json` (`closing.Closing.as_dict`: `{"v", "written", "recording", "items"}`), through
`service.atomic_write`, never through a link (a junction there is said once and left), at the first
beat after a "game gone" mark, at the close after the `end` line (and at an abandon after a fault),
and every `RECORD_LAST_SECONDS` (30 s) while a recording is open and its state changed. A write that
fails is counted in `errors`, said once ("the recorder: the closing state could not be written
(<class>)"), closes nothing, and is tried again at the next beat. At the first open the writer reads
`last.json` (at most `LAST_MAX_BYTES`, 1 MiB, a plain file reached through no link, judged by
`closing.load`) and the new recording starts from its items; later opens start from the items of the
recording before, so an item a recording never sees keeps its old value and time. With
`RECORD_CLOSINGS` (True: the user's answer to plan Q2, Dec 9, keeps each session's closing state for
good; DECISIONS TM-21) each recording also gets one line in `data/record/closings.jsonl` at its end, before
`last.json` is written: the same object with only the items whose time is at or after the recording's
start; at the first open, the recording a stopped service died in (`last.json`'s `recording.end`
null) gets its line first, as it stood, once: since review K1's finding F5 it is not appended again
when the file's last line is already that recording's at that `written` (`_closing_kept`, which reads
only the file's tail), as after a service that died again before `last.json` was written anew. The
file is appended as a recording is (`O_APPEND`, a plain file, the same file as its name, never through
a link). Since finding F3 it is cut before an append when the file and the new line together would be
over `CLOSINGS_MAX_BYTES` (32 MiB, the readers' limit too): its newest half by lines is written back
through `atomic_write`, less its oldest lines while the new line would still not fit, so the file never
ends over the limit; a line that alone is over it is not kept (said once, "a closing line could not be
kept (ValueError)"). A reader takes the last line of a name. Neither file fits the recordings' name pattern, so the rotation never touches them.
`Recorder.closing()` hands over the object as last written, or None. No value of an item goes into
`status`, `service.log` or any message. With the switch off nothing of it is read or written.

**`status()`:** `open`, `file` (the open recording's path, or the last one's, as a full path: R3
passes it through `service.shown_path`), `lines` and `bytes` (that recording's), and since the
recorder was made `dropped` (entries lost: the queue full, no recording to take them, past a bound,
a failed write's lines), `errors` (faults only: a call that raised, an open, close or command the
queue refused, a failed open, write, fsync, close or index, an emit the writer could not judge),
`refused` (fields the filters refused; an emit of no known kind counts one, the head's fields too)
and `wakeups` (the writer's returns from its wait), and since T539 `closing_written` (the `written`
of the last closing state this recorder wrote to `last.json`, UTC epoch ms, or None: no value of an
item is in `status`). Each kind of refusal and fault is said once in
the log: "the recorder refused a field of a line of kind <kind> (later ones of this kind are only
counted: status refused)", "the recorder: a write failed (<class>)", "... could not be flushed
(<class>)", "... could not be closed (<class>)", "the recorder could not judge an emit (<class>); it
is lost", "the recorder: a recording could not be opened (<class>)", "the recorder: the index could
not be written (<class>)".

**The writer** (`scdash-record`, a daemon). With nothing open and nothing queued it waits on its
condition with no timeout: no wake-up without a recording. With a recording open it wakes once a
`RECORD_WRITE_SECONDS` (1 s) beat, or at once for an open, a close or the stop (an emit does not
wake it), and writes every line queued since the last beat in one `os.write`. It is the only code
that touches `data/record/`: the folder made, the link checks, the name, the open, every write,
`fsync`, the rotation and the index. A fault in one emit's judging loses that emit alone; any other
fault closes the recording as it stands, with no `end` line and `why` "fault" in the index, said
once ("the recorder's writer met a fault (<class>); the recording is closed").

**The file.** `data/record/run-<UTC start to the ms>Z.jsonl`, the start being the `open()` call's
wall time; a name that exists already (a file, a junction, anything) is passed over for `-1`, `-2`
and so on, and the file is opened with `O_WRONLY | O_CREAT | O_EXCL | O_APPEND | O_BINARY |
O_NOINHERIT`, then checked plain (`server._plain`) and the same file as its name (`fstat` against
`lstat`). The folder is refused when it, or anything on the way below the data folder, is a junction
or a link (`service.link_on_the_way(..., include_self=True)`), before and after `mkdir`. Python's
`os.open` shares read and write, so a recording can be read while it is written
(`TheFolder.test_a_recording_can_be_read_while_it_is_written`) [seen 2026-12-03, the test].
UTF-8, one JSON object a line, `\n` endings; every line starts `t` (UTC epoch ms), `m` (ms since the
anchor), `k`. The `head` line carries `v` 1, `why`, the head fields and `tz`, the PC's offset from
UTC at the start ("-08:00"); the `end` line `why`, and the `lines`, `bytes` and `dropped` before it.
An emit's `t` is the latest `sync` pair's wall time (or the anchor's) plus its `mono_ns` less that
pair's; a `sync` line every `RECORD_SYNC_SECONDS` (60 s) carries a fresh pair, and the lines after it
are re-based on it: a step of the wall clock shows as a `sync` whose `t` and `m` disagree with the
line before.

**What a line may hold.** The writer judges every line, whatever its emitter sent; a field it does
not take is dropped and counted in `refused`, never written. What the filters judge is shape, names
and, for words and page texts, that they do not read as a path (`PATH_RE`: a drive letter, `C:/` or
`C:\`; `//` or `\\`; `%NAME%`; `~/`; a part named `Users`, `home` or `Documents and Settings`, in any
case, so a bare "home" or "users" text is refused too). They cannot tell a place name or a ship's
name from a player's handle in the same shape: for `page` and the service's kinds, keeping such text
out is the emitter's (R3: the board's scrubbed words, fixed words in `svc`).

- the rig reader's kinds (`found`, `lost`, `held`, `btn`, `axis`, `rigstat`, `mute`, `drop`): exactly
  the design's §4.4 fields (`RIG_FIELDS`): `d` MTQ or AB6, buttons 1 to 128 (`held`'s list sorted, no
  repeats), 0 or 1, counts, the axis names, `pos` 0 to 1 to 0.001 or null, `why` "rate"; `fg` one of
  game, dash, other, none, unknown, and anything else (a process id) written "unknown" and counted;
- `tel`: `{"r": readings}`, the readings of the design's §4.5 only (`recorder.TEL_ENUMS`,
  `TEL_BOOLS`, `TEL_FRACTIONS`, `TEL_COUNTS`, `speed_mps`, `vehicle_class`, `weapon_preset`,
  `shield_level`, `shield_faces`): enum words only when the game's schema names them [game: T164's
  read of build 4.10.201's descriptors; `master_mode`'s from CSR's 5.0 notes, ref], bools as bools,
  fractions to 0.001, `speed_mps` to 0.1, `vehicle_class` only as `[A-Za-z0-9_]{1,64}` (else "?"),
  `weapon_preset` only as 8 hex digits of SHA-256 over a salt made at each open (`os.urandom(16)`,
  never written) and the text. Since T539 (Dec 9, the user's request: the game's state for after the
  game) also: `balance_auec` as a whole number from 0 to 2**53 (`_count`; a bool, a float, a negative
  or a larger one is no reading), the four other power flags (`power_coolers`, `power_life_support`,
  `power_gravity_generators`, `power_sensors`), and the stepped readings of `TEL_STEPS`
  (`{name: (digits, step, relative)}`: `health`, `hunger`, `thirst` to 0.1 by 1; `oxygen_frac` to
  0.001 by 0.01; `body_temperature_c` to 0.1 by 0.5; `g_force`, `g_limit` to 0.01 by 0.5;
  `altitude_m`, `radar_altitude_m` whole, by 5 m or 2 % of the value last written when that is more;
  `vertical_speed_mps` to 0.1 by 1; `heading_deg` whole, by 5 measured around the circle,
  `TEL_CIRCLE`; `hull_health` (5.0) to 0.001 by 0.01): a stepped reading is written again only when it
  moved by its step from the value last written (`rec.tel_last`, which holds the written value, so a
  slow drift is written each time it has moved a step), and always to or from 0 or null; a number not
  finite, or `TEL_MAX` (1e15) or more in size, is no reading (`_stepped_moved`). And beside `r`, the
  snapshot's `other` tree as `o` (`{"r": readings, "o": other}`): `keep_other` puts its numbers and
  flags in the same `r` under `o.` names (`o.actor.vitals.heart_rate`, a list of messages as
  `name[0]`, as `telemetry_readings.flatten` names them): a key must be `[a-z][a-z0-9_]{0,47}`
  (`OTHER_PART_RE`), a path at most 120 characters without the prefix, a leaf at most 8 steps deep,
  at most 256 leaves and 4,096 items looked at; a bool as it is, an int under 2**53 in size as it is,
  a finite float under 1e15 to 4 significant digits; **every string, an enum's word too, is dropped,
  and so is a text used as a key, null, and a list that is not a list of messages** (the writer cannot
  tell a word from a text by its value). An `o.` float is written again when it moved by 5 % of the
  value last written, at least 0.01 (`TEL_OTHER_STEPS` gives `o.actor.vitals.heart_rate` an absolute
  10), an int or a flag on any change; a dropped leaf is not counted in `refused`. Still dropped: the
  entity, the seat, the manufacturer (texts with ids, or always empty), the stream's events and every
  text of `other`. An enum word outside the
  schema's list is written as null, the same as a reading that is gone (a new game build's word reads
  null until `TEL_ENUMS` is updated). A line holds what changed since the last one written (a reading
  gone as null; `speed_mps` alone only by 1 m/s or more, or to or from 0), `r` null when the readings
  went, and a whole one (`full` 1) at the first, after a null, and every `RECORD_KEYFRAME_SECONDS`
  (300 s);
- `page`: the service's projection (the design's §4.6), only its keys (`PAGE_KEYS`: view, auto, rule,
  picked, state, where, ship, mode, master, op, stale, verified, balance, band, alerts, clients,
  scan, and since stage RC1 the twelve contract and cargo keys of "The session recorder in the service" (its `page`
  emit); any other key, a window title say, is refused). `scan` is the name the fix round gave the scan
  readings' figures (the design names no key): R3 emits them under `scan`.
  `balance` only a bool or null (shown or not, never the figure). `band` is the one key that may hold
  an object: of `BAND_KEYS` (fuel, qt, dash, gear, vtol, flight, lights, lamp, power, decoys, noise;
  any other key refuses the whole band field), up to 40 keys, each a plain value or a list (a dict
  inside it refuses the whole field, so `band.power` must be a list). A `band` that is neither an
  object nor null (a text, a list, a number, a bool) is refused (T256). Values: null, a bool, a number
  (rounded to 0.001), a text (cleaned of control and bidi characters, cut to 120 characters, refused
  when it reads as a path), or a list of up to 64 of those. `alerts` only as `kind:level` texts
  (cleaned of control and bidi characters first), the kind up to 40 characters and refused when it
  reads as a path (`PATH_RE`, T256), the level bad, warn or ok (an alert's id never fits). An emit's top-level
  keys update the projection, so `{"clients": 2}` alone is a change of `clients` only; an object value
  replaces the one before whole, and the line holds only its keys that changed (a key gone as null).
  A whole line (`full` 1) first and every 300 s;
- the service's kinds (`rule`, `master`, `reset`, `log`, `svc`) and the head's fields: names
  `[a-z][a-z0-9_]{0,23}` (not `t`, `m`, `k`, `full`), at most 16; values null, a bool, a number, a
  word of ASCII letters, digits, spaces and `_.,:;/()+%#=?!'-` up to 80 characters (no backslash) that
  does not read as a path, or a list of up to 16 of those. A `log` line with `what` "session" names
  its `first` in the index (at most 50 a recording).

**Bounds and rotation.** A recording ends with an `end` line ("bound") before it passes
`RECORD_MAX_BYTES` (64 MB, its end line included) or `RECORD_MAX_LINES` (1,000,000). After three
failed writes in a row (`RECORD_FAILED_WRITES`) it is closed with no `end` line (its index entry
says "write failed"), said once: "the recorder: 3 writes in a row failed; the recording is closed
until the next run". Either way nothing more is taken until the next `open()`. After each open:
closed recordings older than `RECORD_MAX_AGE_DAYS` (30, by their modified time), then the oldest
while there are more than `RECORD_KEEP` (200, the open one counted) or they hold more than
`RECORD_MAX_TOTAL` (512 MB), are removed: only names of the pattern that are plain files, never the
open one, never through a link (`os.remove` of the name). A file that cannot be removed (a reader
holds it) is left, the next oldest taken instead, and it is tried again at the next open. Then
`data/record/index.json` is written (`{"v": 1, "recordings": [{name, start, end, lines, bytes,
dropped, why, sessions}]}`, every recording on disk, through `atomic_write`, never through a link; a
junction there is said once and left), and again at each close. (The design's order was head, index,
rotation; the index after the rotation never names a removed file.)

**For R3 and R4** (rules of the design and of the reviews that the next stages must keep; R3 as
built keeps them, with one change: the reader's sink is the service's `_rec_sink`, which forwards
to `Recorder.emit` only while a recording is asked for, "The session recorder in the service"
below):

- R3: the rig reader's sink is `Recorder.emit` itself, and its `say=` the service's `log.warning`;
  `page` emits merge by top-level key, so send a whole projection each time, `None` for a value that
  is absent, and `{"clients": n}` alone when only that changed; `head_fields` takes the service kinds'
  rules (`{"rig": "on", "tel": "on"}` as words); `vtol` is in the stream snapshot's `withheld`, not its
  `readings`, so `Readouts.readings()` must put it in the dict it hands over; `status()["file"]` goes
  through `service.shown_path` before it reaches `status`; `atomic_write`'s temporary files in
  `data/record` are swept by the service's start-up sweep; `RECORD_TAIL_SECONDS` (330) is defined
  here for the close after the game is gone.
- With a stalled writer (review T232 note 11): a `close()` the full queue refuses leaves the
  recording open on disk until the next `open()` or the stop ends it, so an `end` line's `why` may
  come later than the service asked; a `drop` line's `n` may include emits refused after the next
  `open()` was queued; a writer fault leaves the file with no `end` line and its index entry with
  `end` null.
- R4: an axis span or a mute still open at a `lost` line, at the next `found` of the same device, or
  at the file's `end` (or its last line, for a cut file) is cut: no end position, no unmute count.

**Closed by T256 (2026-12-04):** an alert's kind goes through `PATH_RE` (`/Users/x:bad`,
`%USERPROFILE%:warn`, `~/x:ok` are refused; a bare `home` kind too, as a bare page text is: the bare
form of `PATH_RE`, which takes a bare `users` or `documents and settings` as well; `alerts.py`'s kinds
are fixed words, none of them one of these), and a `band` that is neither an object nor null is
refused. The fix round's rules that had no test (T254 finding 3; the rig part's are in "Closed by
T256" above) have one each in `test_recorder.py`: every `PATH_RE` form in a page text and in an
alert's kind (`~/` shows only there: `~` is outside `WORD_RE`), "documents and settings" in a word,
an emit of no known kind counted in `refused` and said once, an emit that cannot be judged (counted
in `errors` and `dropped`, said once), and a failed fsync and close at a recording's end (each an
error, said once; the test's fakes fail only on the open recording's own descriptor, because the
index's atomic write fsyncs too). Review T257 found two more rules without a test, now covered: the
bare form (`home` in `ThePrivacy.PAGE_PATHS`, as a page text and as an alert's kind) and an alert's
kind losing its bidi characters (`test_an_alert_kind_loses_its_bidi_characters`; that rule is older
than T256).

**Measured** [seen 2026-12-03, 1:13 to 1:31 PM, the game not running, on the code before the fix
round]: with `os.open` held on an event in the writer (`.claude/scbot/notes/T225/held_timing.py`):
1,002 calls (1,000 emits, an open, a close) from two threads, median 0.5 us, the 99th percentile 2
to 25 us, the longest 0.48 ms at the default switch interval and 0.14 ms at 0.1 ms; the first
`open()`, which starts the thread, 0.51 ms. `stop()` then `join(2.0)`: 2.013 s, the writer still
alive, the line logged once; it ended at once when the open was let go. T225's mutation run
(`.claude/scbot/notes/T225/mutate.py`, 2026-12-03 and again 2026-12-04, 10:25 to 10:32 AM): 30 of 30
caught by `test_recorder.py`. Review T254's run on the confirmed copy (R1 and R2 together): 83
mutations, 68 caught (one of them only on a rerun, its anchor first missed), T232's four real gaps
among them; of the 15 that live, 4 are harmless and 11 were rules with no test of their own (the two
"Closed by T256" paragraphs; T254's notes said 84, 16 and 12, a miscount of the one rerun). T256's
rerun of those 11 and of 2 that undo its fixes (2026-12-04): 13 of 13 caught. Review T257's rerun
of T254's whole run on T256's code: those 11 caught, the 4 harmless still live; of its own 11
mutations two lived (the bare form of `PATH_RE`, an alert's kind not cleaned), which now have tests,
and one changes nothing (dropping `encodable` on an alert, after `clean_text`). T260's rerun of
T256's 13 and T257's 11 on T256's code with the tests added after review T257 [seen 2026-12-04,
1:29 to 1:34 PM, game closed]:
13 of 13 and 10 of 11 caught, the one alive that `encodable`. `test_recorder.py`: 53 tests in 8.8 s
and `test_riginput_record.py`: 112 tests in 5.7 s [seen 2026-12-04, 1:28 PM, game closed, T256's
worktree].
