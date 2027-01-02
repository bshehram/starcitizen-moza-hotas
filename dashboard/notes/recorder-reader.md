# The session recorder's reader (`scdash.py record`) and the closing state's (`last`)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 6653-6726, 7011-7106. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- `python dashboard/scdash.py record`: what it reads
- T278: the first recordings' faults, fixed (the log, open not cut short, dates)
- Time; a file's faults; the log; captures; the text; `--json`
- What R3 emits for the reader; tests
- The closing state's reader (`scdash.py last`): no RUN, the times, the groups, the log's part, `Problem:` lines, `--json`, `--list`, exit code, `record`'s text

## The session recorder's reader (stage R4, 2026-12-04)

Built by T228 from T220's design (§5, §7, §8), reviewed by T258, with T262's rulings (rounds 1 to
3) built by T261, T270 and T273, and review T272's findings fixed by T273 [built and tested on an
invented recording and a recording made by `recorder.Recorder`; not yet run on a recording of the
game]. The code is `scdash/recordread.py` (the reader and the text) and `scdash/recordcheck.py`
(the checks), with `cmd_record` in `scdash.py`.

`python dashboard/scdash.py record [RUN] [--list] [--json] [--all] [--checks] [--no-validator]
[--captures FOLDER] [--live LIVE] [--data DATA]` reads `<DATA>/record/` (default `dashboard/data`),
the matching log under the LIVE folder (found as `timeline` finds it, T222), and the Game Bar
captures folder (default the Videos known folder's `Captures`, through `SHGetKnownFolderPath`). Read
only; console only.

**T278 (2026-12-05): the first recordings' faults, fixed** (the four recordings of 2026-12-04 read
right since [seen, the game closed]):
- **The log** (`log_for`): a recording's `log` line counts only when its session's span (first line
  to last, `timeline.list_sessions`) overlaps the recording's, so a stale first line (the last run's
  session, which a recording opened at "game appeared" carried before T278) is passed over; by time,
  the session overlapping the recording most wins (one that ended within `LOG_SLACK_MS`, 60 s, before
  it still counts, its gap against it).
- **Open, not cut short:** a recording with no `end` line is `open` (`Recording.open`) when the index
  does not have it closed (no `end`, no `why`) and its last line is at most `OPEN_FRESH_S` (2.5 min)
  old: the writer writes a `sync` line every 60 s while a recording is open, through the service's
  tail too. The last line is the last in file order, so a clock set back during a recording does not
  make an open one read cut short, and a last line in the future (the clock set back since, no sync
  after it) reads cut short until a sync comes (T299). No `Problem` line then (a torn last line is the write in hand); the list's Ended column
  says "open", the header "open: its last line so far at ...", `--json`'s `recording.open` is true,
  and a window past its last line "is still open, not yet past it". Older and silent: cut short, as
  before.
- **Dates:** every date printed is the local date of the time beside it. Evidence lines open with the
  local date of the recording's start (the name's date is UTC), a moment on another local date
  carries its own (`Context.at`; a line that opens with one is not prefixed); the text's header gives
  the end's date when it differs, and the timeline a line with the new date at local midnight.
- Items 12, 26 and 27: their bullets below.

- **Time.** The reader orders lines and measures every duration (a hold, a check's window) by `m`,
  the recording's monotonic clock, never by `t`. Each line is shown at `m` plus the offset of the
  latest `sync` at or before it (what the writer stamps). A `sync` whose wall offset moved more than
  1 s (`STEP_MS`) is a step of the PC's clock: a `Problem` line and an SVC line, and the times after
  it are re-based. Log entries and captures (wall-clock times) are placed on the recording's clock
  through the segment whose wall range holds them. A step back makes a later segment's wall range
  overlap an earlier one's, so the segments are cut into epochs at each backward step: a log's
  entries, taken in their order, move to the next epoch when their own times jump back by more than
  1 s; a capture goes to the first epoch whose range holds it. A recording's length is on its own
  clock, and a capture is inside it when a segment's wall range holds it.
- **A file's faults:** a torn last line, unreadable lines and lines whose values are not of their
  kind's type (a list where a button number goes, an int beyond 2**53, a float that is not finite,
  nesting past four levels) are skipped and said, never fatal; no `end` line is said with the index's
  `why` when it has one, printed only when it is one of the writer's words ("write failed", "fault",
  a close word), else as "other"; a span or mute still open at a `lost`, at the next `found` or at
  the end is cut (no position, no unmute count); a press with no release says so; a release with no
  press says so unless its button was in the device's `held`.
- **The log** comes only as `LOG_FIELDS`: kind, time, and for a joystick its number and AB6, MTQ or
  "other device"; a profile as "MOZA" or "another"; a vehicle class only as `[A-Za-z0-9_]{1,64}`;
  the session start's build number. Never a handle, shard, address, session id, location code, id or
  text (the canary test plants a handle, a shard, an address and another player's name).
- **Captures:** `<title> M_D_YYYY H_MM_SS AM.png` (and `.jxr`, counted once), the form seen on this
  PC; local time turned to UTC with the PC's zone; a file time more than 120 s from the name's is
  said. The title is printed only when it is "Star Citizen" or "SC Dashboard", and the file name only
  then; any other is "another window". Folders as `%USERPROFILE%\...`.
- **The text:** a header (start, end and why, length, rig and telemetry, lines, how the log was
  matched, the captures folder, each problem), then one line per entry: `SRC  HH:MM:SS.mmm  text`.
  A press shows its hold (`AB6 4  held 142 ms  game`); TEL and PAGE show what changed (speed only
  moves of 5 m/s or more, or to or from 0, unless `--all`); a rule whose order differs from its
  presses' times beyond their error bounds is marked. An `svc` line of a word in `SVC_WORDS` is
  printed with all its fields; any other word alone, without its fields.
- **`--json`:** `{"recording", "entries", "captures", "checks", "bindings", "stats"}`; each capture
  inside the recording with the page and readings then, the presses of the 10 s before and the log
  entries within 30 s; `stats` per button (count, shortest, median, longest hold), per device
  (`rigstat` sums and maxima), knob skips and knob moves not judged, unexplained master flips and
  flips not judged, and `vtol`: per vehicle class the `vtol` words seen, its outgoing moves (the ship
  powered at both values), its moves to DEPLOYED without power (`to_deployed_unpowered`) and whether
  the page drew the VTOL row (what the first recordings holding `vtol` are read for, T262 M1 and M2).

*(The list's next bullets, from "The checks" to "`record --checks` prints at most ...", old lines 6727 to 7010, are in `recorder-checks.md`. The list goes on here.)*

- **What R3 emits for the reader:** the `svc` words of `SVC_WORDS` ("game appeared", "game gone",
  "service started" with `fg`, "service stopped", "rig" and "stream" with `cond`, "setting" with
  `key` and `value`, "actions" with `took_ms`, "keys", "window opened", "window close asked", "window
  close held", "window closed", "launcher gone", "launcher post", "terminal on", "terminal off",
  "terminal started", "terminal ended" with `code` and `job_empty`; T1243's "window minimized" and "window
  covered" with `by`, "window shown", "window brought back" with `ok`, "window left down"; R3 also gives "window close
  asked" `why` and `windows` (since T452 also `own`, the record was the window this run opened, and
  `in_use`, the terminal was in use, false for the game's close), "launcher gone" `waited` (T452: the
  look was the one the wait on the launcher's end asked for; items U12 and 27 read `in_use` and
  `waited`), "window closed" `after_s` and "terminal started" `resume`, which the
  text prints as fields of a known word); `master` lines as `{"master": word}`; `reset` with `why`
  ("seat", "entry", "game gone"). A word changed in R3 changes `SVC_WORDS` and the checks that read
  it (3, 4, 27, U11, U12).
- **Tests:** `python -m unittest discover -s dashboard/tests -p test_recordread.py` (126 tests, about
  2 s; the module map's `tests/` row lists what they cover; `FirstUseFaults` holds T278's, each failing
  on the code before it; `ReviewFixes` holds T299's, for review T289's findings, each failing on T278's
  code or under the review's mutation it names; `QuitAfterTL12` holds T452's, items U12 and 27 after
  TL-12, failing on the code before T452 but for three that pin what did not change: `test_u12_not_yet`,
  `test_27_the_sample_recording_as_it_is`, `test_the_54_stay_54`). T273's mutation run on its final files
  (review T272's run, adapted, and 17 new mutations): 75 of 77 caught; the two that live (K14, K50)
  no recording can tell apart from the code [seen 2026-12-04, T273, the game closed]. Stage RC1's:
  `RC1PageKeys` (series, old recordings, shapes) here, and `tests/test_recordcheck_k.py`: per check agrees,
  differs, never comes, page not open (and stale, and closed inside the window); K2 with the notice alone,
  the push alone, both, all three; K3 a push no notice named; K6 a hand-picked view and a plan run; the
  seven `not yet` on a recording without the keys and on the pre-RC1 sample; the log kinds over an
  invented log (and nothing private in the entries or their text); `run` in the projection and the
  writer; item 9's line order and cut. The pinned counts moved with it: `test_recorder` (29 keys,
  `fullest` has `run`), `test_recorder_service` (RC1_KEYS and `run`), `test_recordread` (54 + `K_CHECKS`).

## The closing state's reader (`scdash.py last`, plan T539 stage K1, 2026-12-09)

Built by K1A from plan T539 §5.4 and §5.6 (`.claude/scbot/notes/T539/PLAN.md`, git-ignored) [built
and tested on invented recordings, a recording made by `recorder.Recorder` and the sample of
`tests/samples/record/`; run once on this PC's recordings, the shape looked at]. The code is
`scdash/closing.py` (the fold, shared with the writer) and `scdash/lastread.py` (the reader and the
text), with `cmd_last` in `scdash.py`.

`python dashboard/scdash.py last [RUN] [--list] [--all] [--json] [--data DATA]` prints what is known
of the game's state now, each value with the time it was last known, for after the game. Read only;
console only.

- **No RUN:** `closing.merge` of `last.json`'s items and the newest recording's own fold (the lines
  `recordread.load` reads, a torn last line skipped); the recording named is the newest one. With
  RUN (a name or a piece of one, as `record` takes it): that recording's fold alone, no base, and
  `last.json` is not read.
- **The times** (`closing`, "Times"): an item current at the quit has the "game gone" mark's time;
  one that went earlier (hydrogen fuel with the engines off) the line that took it away; in a
  recording cut short, its last line's. Local, from the PC's zone; another day than today carries
  its date ("Dec 8, 8:03 PM"); an item older than the recording's start ends with "(an earlier
  recording)" (carried forward in `last.json`).
- **The groups:** You (balance, seat, the vitals), Ship (class, type, fuels, gear, VTOL, landed,
  lights, LAMP, the power flags, each `warn_*` that is not NOMINAL, decoys, noise), Flight (speed,
  altitudes, vertical speed, heading, g, boost), The page (`page.state` to `page.op`). The rest (the
  `o.` names, other readings) only with `--all`, under Other; without it, a line counts them. A
  fraction prints as a percent to 0.1, the balance with thousands separators. **VTOL** (T555): the
  Ship group draws it only when the recording read shows the VTOL word of the closing state's class
  changing within one stay (`lastread.vtol_moved`, the band's rule, DECISIONS TM-19); otherwise the
  reading, which the stream sends for a ship without VTOL too (the C8R Pisces read DEPLOYED all
  through Dec 9's 3:06 PM recording [seen]), is listed under Other as `vtol` with `--all`, and kept
  as it came in the recording, `last.json` and `--json`. Tests: `test_lastread.TheVtol` over
  `tests/samples/pisces_vtol.jsonl`, that recording cut to six readings.
- **The log's part:** from the session summary in `data/sessions/` whose `start` is within 60 s of
  one of the recording's `log` lines' `first` (the newest first), and whose `end` is not more than
  60 s before the recording's start (a recording opened at "game appeared" can carry the run before
  as its first `log` line, T278 fault A): how and when it ended, the last place, the ships, the
  contracts still open (count and titles, which the summary has scrubbed already), refinery orders,
  trade totals. None found: a line says so.
- **`Problem:` lines**, each once: `last.json` missing, unreadable, or reached through a link or a
  second name (`server._plain`, the folder too); the recording cut short (no `end` line and not
  open, as `recordread` judges it); and the self-check: when the newest recording has its `end` line
  and `last.json` names it, each item of the fold must be in `last.json` with the same value, type
  and time, else "last.json and the recording disagree on N items (a, b, c)" with at most three
  names. A `Problem:` line never holds a value, nor a path beyond a file's name.
- **`--json`:** `{"recording", "items", "summary", "problems"}`, the items with their raw times (UTC
  ms).
- **`--list`:** one line a recording, newest first: its start, its end (else its "game gone"), its
  `why`, and the balance at its close: from `closings.jsonl` when that file exists (the last line of
  a name wins; a recording not in it yet, the open one, is not listed), else by folding each
  recording on disk.
- **Exit code** 0; 1 with "no recording yet" when there is neither a recording nor a `last.json`.
- **`record`'s text** (plan T539 §5.6, last bullet): a TEL line shows only the names of
  `recordread.TEL_SHOWN` (the 44 the writer kept before this plan, fixed in the reader); every other
  name, the balance among them, only with `--all`. `--json` holds every name (its speed changes are
  filtered as before unless `--all`). So a timeline pasted as evidence holds no balance unless asked
  for.

Tests: `tests/test_closing.py` (32: each rule of `take`, the three cases of "Times", `base`,
`MAX_ITEMS`, `as_dict` and `load` round trip, `load` dropping each bad part alone, `merge`, hostile
input of every JSON kind at every key, ints as bools, a `t` of 2**70 and a float `t`, NaN, a
10,000-character text, 5,000 names, a dict that raises, the name pattern equal to `recorder`'s, the
module's two imports), `tests/test_lastread.py` (17: the text's groups and lines, the date on another
day, "(an earlier recording)", each `Problem:` line, the self-check naming no value, exit 1 with an
empty folder through the real command line, `--json`'s four keys, `--list` both ways, RUN, the
sample recording of `test_recordread.py` and a recording made by `recorder.Recorder` folding), and
`TelShownNames` in `tests/test_recordread.py` (3).
