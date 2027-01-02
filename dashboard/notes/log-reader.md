# The log reader: interfaces from stage 1 (what the service calls)

Moved word for word from this folder's old long notes file: lines 1137 to 1287, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Interfaces from stage 1 (what the service calls).

## Interfaces from stage 1 (what the service calls)

- `LogReader(path, names, opener=open_shared)`:
  - `.poll(budget=None)` once a second returns `'missing'`, `'waiting'`, `'idle'` or `'read'`.
  - `.state` is the current `State`.
  - `.take_lines()` gives the feed lines new or changed since the last call, each once, scrubbed
    as `to_dict(private=False)` scrubs (other players' names read "another player", the
    handle "you"), as copies. About 13 µs a line with 1,000 names held, 40 µs after a
    forgetting pass (the builder's measurement, 2026-11-28). The scrub alone, 1,000 names held
    (T391's `checks/timing.py`, best of three runs each, 2026-12-06, the game possibly running):
    a plain line 7.4 µs (7.0 before T391), after a forgetting pass 19.2 µs (18.7); a line with a
    gap character, searched in code since T391, 26 µs with a BEL (7.6 before, when it could leak),
    30 µs with a zero-width character beside a name (7.9), 42 µs with a BEL after a forgetting
    pass (19.5); a crafted 10,000-character text at most 42 ms (5.9 ms before). Lines of a session that ended in
    the same file are scrubbed with that session's names before its state is replaced. The
    service uses the call only as a signal that something changed; the page's feed comes from
    `State.to_dict(private=False)`.
  - `.take_finished()` gives summaries of sessions that ended because a new one began in the
    same file (to write to `data/sessions/`).
  - `.summary(complete)` is the current session's summary. A session that simply stops (a game
    crash) never reaches `take_finished()`: when the game process is gone, stage 2 calls
    `.summary(complete=True)`, which ends the session at the time of its last line.
- **Feed lines** have `id`, `rev`, `t`, `session`, `offset`, `kind`, `level`
  (`alert`/`major`/`minor`) and `text`.
  - `id` is unique within the session and stable across rereads: the event's offset and a small
    index, so a recovery line and its event's own line differ.
  - A line can change after it was handed out: a jump's line gets its route and fuel a
    millisecond later. It then comes out of `take_lines()` again with the same `id` and a higher
    `rev`; the page replaces the line it has.
- `State.to_dict(private=False)`: the state as JSON, with every other player's name the session
  has seen replaced by "another player" in every text (contract titles included). The user's own
  handle is replaced by "you" the same way. **In a text that holds a gap character** (T391:
  `words.GAP`, a character `clean_text` drops or one a page shows as nothing and `clean_text`
  keeps, `words.INVISIBLE_CHARS`, Unicode's default-ignorable code points; 6,284 in all), every run
  of them is read both ways, as nothing (the characters on its two sides touch) and as the edge of
  the text, and every seen name (a known one, a forgotten one, the handle) that is a whole word in
  either reading is hidden in whole. Put without readings: in the text without its gap characters,
  a seen name is hidden when each of its sides is the edge of the text, a character that is not a
  word character (`[A-Za-z0-9_]`), or a place where gap characters sat. Seen names that overlap
  are hidden together, as one "another player"; "you" only for the handle overlapping no other
  name. Nothing else is replaced, and outside the replaced spans the text is exactly `clean_text` of
  it (a kept invisible character stays in its place, beside a replaced name too). Names and the
  handle are held without gap characters (`state.norm_name`). The search is in code
  (`state._gap_replace`), compiles nothing, and is bounded: max(32 lookups a character + 256,
  20,000) a text, reached only with seen names of more than 32 different lengths and a dense text
  of more than 200 characters; past it the rest of the text is replaced (fails closed). A text with
  no gap character takes the names pattern exactly as before. **What is learned from a text that
  holds a gap character** (T416): a name is seen once a notice, an objective or a contract title of
  a known shape is read and its slot passes the handle test (`law.learnable`, `law.guessable`).
  Every shape test and the handle test read the text's **bare view** (`words.bare`: its gap
  characters out, and the spaces this leaves side by side or at its sides made as `notice_text`
  leaves them; for a whole notice also the own characters of markup that a gap character had split,
  and a trailing colon), so the same names are learned as from the text without gap characters, and
  held without them (`law.token` takes them out of every word). What is kept stays **as written**:
  a plain or nameless notice's text, a contract's title, an objective's text and the other kept
  fields of a notice (`events.KEPT_FIELDS`) are cut from the notice, by an index map from the bare
  view, from their first character to their last with the gap characters between them, so the
  scrubber still reads every run both ways; of split markup only its own characters are taken out,
  its gap characters stay (the notice's "cut text"). The bare reading is asked first and stands when
  it is a shape; when the bare view is no shape at all, the notice text is read again as written,
  exactly as before T416, so nothing hidden then for want of a shape is newly shown. A notice that
  is no shape in either reading is a tip, never shown, when the tip test says so for its bare view
  or for the text as written (T438). A contract is a player's when its title or a marker name says
  so as written or bare; a marker name over 200
  characters with gap characters in it has each run of them cut to one character before it is cut
  to 200 (`events._marker_name`). A text with no gap character takes the code it took before
  (`bare` gives back the same object). Tests: `tests/test_scrub_gaps.py`, and for what is learned
  `tests/test_learn_gaps.py` (the T416 design's cases C1 to C19, and C20 of T438);
  what this does not reach: *Known limits*, "Documented limits of the name hiding". `private=True`
  keeps them and adds `me` (handle, player id), for memory only. `build_summary` scrubs the same
  way. Either way, and in everything `timeline` and `status` print or dump, no text carries a C0 or C1
  control character or a bidi control (U+202A-202E, U+2066-2069, U+200E/200F/061C):
  `words.clean_text` takes them out where text leaves the state, so nothing in the log can steer a
  console or reorder the page's words.
- `LogReader.all_lines` (only with `keep_events=True`, for `timeline` and the tests) is a
  property: names forgotten since it was last read are taken out of it when it is read, in one
  pass, instead of at every forgetting pass. Its lines of the current session are as read
  (`timeline` scrubs each one it prints); lines of a session that ended are scrubbed when the
  session ends.
- `session.withheld` in `to_dict()` (and `withheld` in the summary) counts notices and contract
  objectives of a family that can name a player (law, comms, party, money transfer, beacon, a
  beacon's or a player bounty's objectives) in a shape the parser does not read, and one-word
  notices that can be a handle; each was shown as a neutral text. `session.withheld_tips` (and
  `withheld_tips`) counts the tip-shaped ones, which are never shown. `status --json` carries
  both; its text form prints `withheld` when it is above zero.
- `to_dict()`'s `server` is `{joined, count}`; `to_dict(private=True)` adds `shard` and
  `shards`.
- `State.unmapped()`: location codes with no name, for `data/unmapped.json`.
- `clock_facts(state, now)`: everything that needs "now" (session length, time in the world,
  hangar queue waited and stuck). The state itself never reads the clock; a test walks the source
  of records, events, state, summary, words and names for clock calls.
- `State.apply(event)` is for log events only. Telemetry readings never enter `State`; they are
  an input of `board.build` (T029's design: the service hands it the stream's model beside the
  state, "Stage 6 in the service" below), so they cannot move the session's last-event time or
  event count.
- **No line can stop or stall the reader.** A line that cannot be read becomes an `unreadable`
  event, counted in `state.session["unreadable"]` (for `status`); a failure while applying an
  event is counted there too. A time outside 2015-2099, and a number that is not finite or longer
  than 30 characters, also make a line unreadable. The follower settles its offset before handing
  lines on. `to_dict()` carries the count as `session.unreadable`, and `status` reads it there.
- **The preflight check** (`state.preflight`: `ok`, `text`, `order` "usual" or "differs",
  `missing`; and `"off": true` only while the check is off). The devices are a setting since T207,
  `joysticks.expected` in `config.json` (`config.example.json` explains it; read when the service
  starts, as `timeline` reads it), the AB6 and the MTQ by default. The check passes when every
  device of the list appears in the `Connected joystick` lines, in any order: a different order is
  a note, not an alert. The keyboard, MTQ, AB6 order worked on 2026-11-27 by the user's report; why
  is seen since 2026-11-28 (root `AGENTS.md` §1: the saved profile keeps each instance on its
  device by Product GUID). It fails red only when a device is missing, as in the twelve AB6-missing
  launches in logbackups. Each listed joystick stands for one entry at most (`match_joysticks`), so
  two identical sticks take two entries. With the MOZA pair every word is the one before T207
  (`tests/test_joysticks.py` pins it); another list names one missing device by its label and
  counts two or more, and its order note makes no claim (review T210 S1, S2); a refused list falls
  back to the MOZA pair, and the Preflight view says so in one quiet line (N1). An empty list turns
  the check off: `ok` null until the first joystick line and true from it (so the rig reader's
  gate, which waits for `ok`, still opens), no failure, no alert, the Preflight view's verdict
  "off". The board builds the red alert and the Preflight view from it; the page's strip shows Pass
  or Fail from `ok`, a quiet "Off" with the check off, and a quiet "other order" when `order` is
  "differs".
- **The preflight's gamepad row** (T630, Dec 11; [`DECISIONS.md`](../DECISIONS.md) VW-57). The Preflight
  view also says whether the Xbox controller (the user's on foot and in ground vehicles) is
  connected, and how: "Connected by USB cable", "Connected over Bluetooth", "A gamepad is
  connected; how is not known" (an XInput pad with neither, such as an emulated one), or "Not
  connected. Only needed off the ship" with a quiet dashed "Not found". A notice, never a failure:
  the row is added after the verdict is decided, never read by it, raises no alert and moves no
  strip word. It is read live from Windows, not from `Game.log`: the log's `Connected xinput0:
  Gamepad` line comes at start-up and on a later connect, but there is no disconnect line, no link,
  and the Razer keyboard's emulated pad took a line of its own while it was enabled [seen, every log
  Nov 27 to Dec 11]. `scdash/gamepad.py` reads, every `process_check_seconds` and outside the lock
  (`Service._refresh_gamepad`, about 2 ms, the first read about 14 ms): USB = a started USB node with
  the Xbox One / Series pad's driver (`dc1-controller`, `xboxgip`; never by Microsoft's vendor id
  alone, which the Razer's disabled "Xbox 360 Controller for Windows" child also has); Bluetooth = a
  present HID collection `HID\{00001812-...}&Dev&VID_045E...&IG_`, made only while the pad talks over
  Bluetooth; else an XInput slot (xinput1_4) = connected with the link not known; else not found.
  USB is judged first, so the Bluetooth pairing Windows keeps listing while the pad is on its cable
  never makes it read "Not found". Each state was seen on Dec 11 with the user's pad (Series X|S, USB
  PID 0B12, Bluetooth LE PID 0B13): on the cable, over Bluetooth after it paired by itself, switched
  off (the Xbox button held about 10 s), and plugged in while off (it switched itself on over USB).
  No battery figure: XInput gives none on either link, and Windows' 79 % does not move on the pad's
  regulated lithium cells (the user's word). The reading reaches the board as `board_hints["gamepad"]`
  (`{"link": ...}` or null) and the model as `gamepad` (STATE.md, "`preflight`"); with no reading (a
  replay, another platform, a failed read, the tests' fence) the view has no row and its model no
  key, so every model pinned before is unchanged. Under the fence a spawned instance can be given a
  reading as JSON in `SCDASH_TEST_GAMEPAD` (the captures use it). Tests:
  `python -m unittest discover -s dashboard/tests -p "test_gamepad.py"` (26 tests: the link rule on
  the ids seen, the words, the notice rule over three samples, the service's pace, the fence).
- Stage 3 slots: `state.plan`, `state.timers`, `state.alerts`, `state.view` exist and are empty.

Every event is a frozen dataclass with `session` (the backup name the game gives the log) and
`offset` (byte offset of its first line): together its identity. `Event.to_dict()` and
`events.event_from_dict()` round-trip.
