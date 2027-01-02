# The session recorder's reader: the checks (`record --checks`)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 6727-7010. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The checks: DESIGN §8's 54 items with their buckets
- The rules (`BINDINGS`, DESIGN §7.2)
- The page's RC1 keys; the log's new kinds (stage RC1 part R)
- The checks K1 to K7; checks K8 to K15
- Which K checks have come up; the names; `record --checks` prints at most `CHECK_LINES` evidence lines

*(These bullets belong to the list in `recorder-reader.md`, "The session recorder's reader (stage R4, 2026-12-04)".)*

- **The checks** (`--checks`, or in `--json`): DESIGN §8's 54 items with their buckets, and since stage RC1
  part R the seven K checks after M13 (61 items in all; "The checks K1 to K7" below); over several
  recordings an item's verdict is differed if any run differed, else agreed, consistent, noted, seen,
  not yet. `noted` (T262 R8): an observation item came up and its evidence line is the answer; items
  7 and U2 give it. Item 28 reads the validator's result (`--checks` runs it): `agreed` on exit 0
  with MISMATCH, INPUT-DIFF and LEFTOVER all 0; `differed` only when its counts line shows one of
  them above 0 and it printed no NOTE (`MOZA.xml` edited after the game last wrote its export);
  `seen`, with the reason, when it was not run, did not finish, printed no counts line or printed the
  NOTE. A multi-part item's headline is `differed` when any part differed, else its least settled
  part; item 20 (T262 round 3) has a part per control, decoy and noise, and is `not yet` while one of
  them has not come up; over several recordings each part is combined first (`ALL_PARTS`), so decoy
  in one run and noise in another can make it `agreed`. A capture item's ask falls away when a
  capture of the game's window ("Star Citizen") is named from the moment the ask names to 10 s after
  it (a capture named before the moment does not count: names are to the second); the evidence then
  names the capture.
  - Items 17 (Coupled), 19 and U3's stick part take the same preconditions as the rules, and rest on
    a reading not changing, so they are watched as a no-change verdict is (T262 R9): 17's Coupled
    part is `agreed` only with `coupled` steady and the page fresh and the recording unbroken to 8 s
    after the tap (a change inside the window is `differed`, a later one `seen`); U3's stick part
    needs the speed 0 to 5 s after the span and the page fresh to then; item 19 is never `differed`
    (no move of 1 m/s in 2 s is `seen`: a short push or the speed cap looks the same), and its
    `agreed` needs the speed steady (no change recorded) in the second before the press (T262 round
    3).
  - M1 and U3's MODE part read the page's word only when page lines exist and the page was fresh
    with the band drawn at the moment read (review T272); else `seen`. M1 reads at 2 s after the
    knob press, or just before the next press: SCN is `agreed`, any other word `seen` with the word
    in the evidence, never `differed` (the MODE rule shows "?" by design, and a seat may refuse Scan;
    a `differed` would need the operator rule's own word). U3's MODE part is the page's:
    `consistent` when it shows no MODE word, `differed` when it shows one.
  - U1 (a ship without VTOL, T262 R2) comes up for a stay begun inside the recording (a spell of
    `in_vehicle` in one class; one already running at the first reading does not count) with the
    pilot's seat, a recorded `vtol`, every value of it DEPLOYED, the engines on and off the ground at
    some moment, in a class never seen going out: `consistent` when the page drew no VTOL row,
    `differed` when it drew one, the class named (whether it has VTOL is the fleet table's fact); no
    `vtol` recorded is `not yet`, and a row drawn for a class never seen going out in a stay that does
    not qualify is `not yet` with that line. R3 records `vtol` in its `tel` lines (T262 L1, "The
    session recorder in the service" above); a recording without it reads U1 `not yet` and the VTOL
    rules `seen`.
  - Item 4 is `seen` for an Off whose end says `job_empty` null, or whose 30 s the recording did not
    see. Item 10's key part, like every toggle rule, is `agreed` only both ways; item 10's "SHD off in
    NAV" is `seen` on 4.10, where the master word comes from the rule that reads the shield flags
    itself (it is checked only with 5.0's `master_mode` reading); U13 (a contract) is `seen`
    (the log's own checks are read with `timeline`); M2 to M5 are the toggle from GUN or SCN (verify 2),
    from MSL (3), from MINE (4), from a MSL the knob set (5).
  - Item 12 (T278, T299): the page shows the master alone from a seat reset to the first knob press,
    the first master switch (`master_switch_after`, which gives its moment and new word: the `master`
    lines, the first word after a reset, in the reset's own turn too, no switch; a later reset starts
    the count again) or the recording's end, whichever comes first. A "/" word in that span is
    `differed`, except one naming the switch's new master at most `SWITCH_SLACK_MS` (1 s) before its
    `master` line, which is the switch's own (in the four recordings of Dec 4 every switch's page
    line came at its `master` line's own moment or 15 to 16 ms after it, never before [seen, T299]).
    The word after a switch follows the operator rule (TM-12: "NAV/?" when no press settled the
    operator) and is given in the evidence, not judged. A reset whose span is empty (the knob, a
    switch or the end inside the page's 2 s) is listed with what ended it and how long after the reset;
    with no reset judged the item is `seen`, else `consistent`.
  - Item 26 (T278; on readouts' jump rule since T317, 2026-12-05): a jump is a spell in which
    readouts' jump rule (`readouts._jump` over `readouts.JUMP_RULE`, the rule the page's speed dash
    follows: `jump_spells`), with the drive's mark at its start since T761 (`readouts.JumpMark`,
    walked over the readings at each change and a turn, `recordcheck.TURN_MS` 1 s, before it, the
    class as the vehicle's key: Arena Commander's NAV with ESP off all flight is no jump), reads true, with or without a quantum arrival in the log.
    Since stage B2 (DECISIONS TM-29) a recording that holds 5.0's `qt_state` takes that word instead
    (TRAVELING to its end), as the page does. FOLLOW_MS into
    the spell the page must show the speed dash and MODE NAV (`agreed`, else `differed`; its stale
    mark and QT given), the band drawn and the spell longer than FOLLOW_MS (else `seen`). A quantum
    arrival in the log of the ship the readings say the pilot is in, within `JUMP_NEAR_MS` (10 s) of
    a jump, is named in its line. In the recordings of 2026-12-04 and 05 the rule held through 13
    jumps and none of the other 23 spells of the old `speed_limiter` and `esp` pair (seated in a dark
    ship, powering up or down, landing in SCM with the gear down) [seen, T292]; 5 of the 13 logged an
    arrival, two were a route's first leg, one ended when the pilot left the seat in the middle of a
    jump that the next spell, from their return to the seat, saw arrive, and five were short hops to
    a marker, which log none (jumps by the frozen speed and the location streaming [inferred,
    T292]); over those recordings
    `scdash.py record --checks` judges the 13, each `agreed` [seen, T317]. What the reader cannot settle is `seen` and judges
    nothing, as item 12 does: a spell in which the rule reads null (not known: one of its readings
    not sent; listed with the readings' names), an arrival with no jump around it (one by a spell of
    null names what is not sent), naming no ship, or at a moment the readings give no ship (the
    stream off, T299); an arrival naming another ship than the readings' is not counted. The dash
    alone is no jump: it shows whenever the speed is not sent (a power-off, a seat change). An
    arrival is matched by class alone (the log's whitelist keeps no vehicle id), so another ship of
    the pilot's class arriving during a jump would be named; in all 32 logs with arrivals, every
    arriving vehicle had also selected a quantum target in that log [seen, review T289].
  - Item 27 (T452 PLAN §7, ruling 3; T278 before it) reads the marks as `window.py` writes them since
    T452: "launcher post" P (LW's WM_CLOSE), "launcher gone" G the launcher's end itself, with
    `waited` true when the wait on its process saw it and false when a look did (up to
    `LAUNCHER_LOOK_MS`, 5 s, after the end; held equal to `GameWindow.LAUNCHER_LOOK_SECONDS` by a
    test), and the launcher's "window close asked" A (`why` "launcher", or none), looked for from P.
    P, G or A missing: `seen`, naming which came. A G without the `waited` key is a recording from
    before T452, whose G was the exit taken 5 to 10 s after the launcher's end: the whole item `seen`
    ("recorded before T452"), so nothing rests on that old 5 s. Two parts. The launcher, g = G - P:
    `agreed` when g <= `LAUNCHER_MS` (3 s), whatever `waited` says; past that `seen`, never
    `differed` (the plan review's F5: how long the launcher takes to close is not the dashboard's
    doing, and nothing measured yet rules out 3.1 s for a healthy quit). The window, a = A - G:
    a < 0 `seen` (the marks out of order); a "window close held" mark from G to
    min(A, G + `QUIT_WINDOW_MS`) `differed` (a busy terminal held the launcher's close, U12's
    signature); a > `QUIT_WINDOW_MS` (1 s) `differed`; else `agreed` with `waited` true and `seen`
    with it false (the end seen by a look, up to 5 s late). A held mark later than 1 s after G is
    not that hold: the part is judged by a alone. `waited` is read by key and as a bool (`is True`).
    `QUIT_WINDOW_MS` is the plan's `WINDOW_MS`, renamed because `WINDOW_MS` is the presses' 3 s.
  - U12 ("Quit while the panel works", T452 PLAN §7, ruling 2): since TL-12 the window closes with
    the launcher whether the terminal is in use or not, and that is what it checks. The first that
    fits: a "window close held" mark 0 to `QUIT_WINDOW_MS` after a "launcher gone" mark with no
    launcher ask from G to just before it is `differed` (the launcher's close was held: how a
    recording from before T447 reads); else the first launcher ask with `in_use` true (read by key,
    `is True`) is `agreed` when a "window closed" mark follows it, `seen` when none does; else not
    yet. A hold later than that second (the launcher closed by hand in play, then the game's own
    close held by a busy terminal, which TL-9 keeps) is neither U12's nor item 27's (F5, C-R6).
  - M11 (T262 R7): a knob move is judged when it ends on a press and the recording watched the knob
    since the last position (no `lost` or `found` of the MTQ, no `drop` line, no mute of 17 to 21; a
    `held` position is compared from, never to); at least one judged move and no skip is `agreed`, no
    judged move `not yet` (the moves not judged listed), a skip `seen` while `KNOB_SKIP_CONFIRMED` is
    False (a fast turn may send no detent), `differed` once the lead sets it.
  - M12 (T262 R6): a flip is the master word going from SCM to NAV or back, a spell of no word under
    3 s between them part of it; it is judged only with the page fresh, the band drawn, the recording
    unbroken and the pilot seated from 8 s before it, and explained by a NAV key press from 3 s
    before it; every judged flip explained is `agreed` ("N master flips, each with its NAV key
    press"), one unexplained is `seen` with the ask "did you switch it from the keyboard?", never
    `differed`; no judged flip is `not yet` (flips not judged listed). M13 is `seen` with its ask
    marked "only if a capture or you report a wrong word".
- **The rules** (`BINDINGS`, DESIGN §7.2): every precondition as the design lists it, and the
  window observed whole (the recording does not end, stop or tear inside it, and no `drop` line falls
  from the press to 2 s after the window: `seen` naming why); no other control of the table pressed
  from 3 s before the press to the window's end (an earlier control's own window is still open); no
  change of the power plants and no master flip from 8 s before the press (`SLOW_MS`) to the window's
  end, and no press of power off, Flight Ready or the NAV key in those 8 s, unless that reading is the
  rule's own (power off and Flight Ready own the power plants, the NAV key the master word: T262 R10,
  round 3; how long a power-up keeps moving readings is [verify]: raise `SLOW_MS` if a recording shows
  longer). The recording's first value of the power plants counts as a change, so a press in the
  stream's first 8 s is `seen`; no mute of a listed control there; the `scm` precondition at the
  press and at the window's end.
  - The same control pressed again inside one window (T262 R5): a press whose previous one (within
    3 s) had not shown its change by 1 s before it is `seen`; a change recorded before the next press
    is the first press's own, one recorded at or after it `seen`; with a next press and no change, a
    set or count rule is `differed` and a toggle rule `seen`.
  - A verdict that rests on nothing changing (`differed`, `not taken`, `agreed` for the cleared gear
    toggle) also needs, to 8 s after the press (`WATCH_MS`: the window plus `telemetry.STALE_S` plus
    2 s), the reading unchanged, the page fresh and the recording unbroken, and the rule's
    `differed_ok` (False on boost: its no-change is unconfirmed). Boost is `agreed` only when the
    change is recorded while the button is down, and needs the engines powered. The evidence line
    gives the reading's change as "from X to Y". A toggle's binding verdict (`--json`'s `bindings`) is
    `agreed` only when presses from both of its states agreed; one way only is `seen`, with a `note`.
  - The VTOL rules (T262 R1) need the ship powered (both power flags true at the press and the
    window's end, neither changing from 1 s before); VTOL off counts only a DEPLOYED the recording saw
    being entered (from RETRACTED or RETRACTING, the pilot in one class with power since); VTOL on's
    `differed` alone needs the class to have gone out before (an outgoing move, RETRACTED or
    RETRACTING to DEPLOYING or DEPLOYED with both power flags true at both values, in an earlier
    recording or earlier in this one; the power-on move and an unpowered move to DEPLOYED do not
    count); "not in a quantum jump" is the page's `band.dash` not true.
  - Flight Ready (`js2_button24`) is `confirmed` False [verify]: every verdict `seen` once its
    preconditions hold (a failed precondition is the why), naming what it would give. **The lead
    clears the mark** (`confirmed=True` in `recordcheck.BINDINGS`) once a recording shows
    `power_engines` flip at a press. The speed limiter (`js2_button13`) and G-safe (`js2_button16`)
    are judged by the pilot's switches, `speed_limiter_available` and `g_safe_available` (the stream's
    `.enabled`), and confirmed since T1083 (Dec 19), with one precondition, the engines on: the switches do
    not move in a jump or a boost by themselves [seen, two recordings]. A recording from before that day has
    no such reading, so a press there would read `seen`.
- **The page's RC1 keys:** the reader's `SHAPES["page"]` knows the twelve keys of stage RC1 (a value of
  another type skips the line, said as the other shapes are); a recording from before RC1 has none of them
  and reads each as null.
- **The log's new kinds (stage RC1 part R).** `recordread.log_entries` reads the log with `_FactReader`, a
  `pipeline.LogReader` that wraps each new state's `apply` and keeps, per event, facts read from the state
  just before and just after it (the plain reader's state is the one after the whole log). It reads the
  log as `timeline.run` does (a `PSOCacheGen` log refused the same way). `LOG_FIELDS` gained, each a
  bool, a word of a fixed list or a small number, never an id, a title, a handle, an amount or a place:
  - `contract_accepted`: `new` (the number of active contracts rose by one; a re-accept raises nothing).
  - The end lines (`contract_complete`, `contract_failed`, `contract_withdrawn`, `mission_ended`,
    `mission_ended_push`, `mission_left`): `ends` (the active count fell by one on this line), `end` (the contract's end
    word after it, `END_WORD`, views.END_WORDS's, else "other"), and on the line that ended it `lines`
    (the families of end line that came for that contract in the whole log: "notice", "end_mission",
    "push", "left", grouped in memory by mission id, which is never written). The push also has `state`.
  - The objective notices: `cargo` (the contract's view is "cargo"); `objective_complete` also `up` (it
    completed an objective still open: a push may have done it first).
  - `objective_upserted`: `state` ("completed", "in progress", else "other"), `notice` ("open": a notice
    named that objective and it is still open, so the push completes it; "done": named, no longer open;
    "none": no notice named it), `cargo`.
  - `commodity_buy`, `commodity_sell`: no field.
  - `vehicle_destroyed`: `vehicle_class` as before, `by_user` (the line raised the tally's kill side:
    the state's own test, its destroyed or crippled count rose), `own` (the user's vehicle, the state's
    test read before the line), `level` (the level it went to, 0 to 9), `reason` (`REASONS`: Combat,
    Collision, SelfDestruct, GameRules, Ejection, else "other").

  These print in the timeline as other log fields do, except the `objective_upserted` lines, which the
  plain `record` printout leaves out (`recordread.PLAIN_HIDDEN`, the lead's ruling on review T591 G1:
  1,356 of them over the 48 recordings on this PC on Dec 10); they stay in `--json`'s entries and in
  the checks' log.
- **The checks K1 to K7 (stage RC1 part R).** `recordcheck.CHECKS` has seven rows after M13, bucket
  "Auto" (61 items in all; the pinned 54 are the rest). Each comes up at a log entry and reads the page's
  projection within `K_MS` (5,000 ms of the recording's clock) after its moment. Not judged (`not yet`):
  a recording whose page lines never held the key the check reads (one from before RC1; a key always null
  is not kept as a series either), a window the recording did not observe whole (`unseen`, asked first,
  as the older checks ask it: the recording ends inside the window, or lines were dropped there; review
  T591 F1), and a moment with no page line yet, no page open (`clients` not a positive whole number) or
  the readouts stale (`stale` true), at the moment or at any change through the window (`k_why`). Counts
  moved by entries less than 5 s apart are judged together (`_clusters`): the
  count after the last against the count before the first plus their moves. Evidence names times and
  counts only.
  - **K1** (`held`): an accept with `new` raises `held` by one; `noted` when `held` was null before; an
    accept and an end within 5 s are `noted`, not judged one by one.
  - **K2** (`held`, `ended`): the line with `ends` lowers `held` by one; on the tracker (view
    "contracts" in the window) the newest ended row's word is the line's `end`, judged on a change: a
    word that did not change and already read the end's (an earlier end's) is `noted`, not judged, since
    a page line repeating a value writes nothing (review T591 S4); always a `noted` line naming the end
    lines that came (`lines`).
  - **K3** (`obj`, first number): a completed push with `notice` open raises the done count (counted
    with an `objective_complete` that has `up`); judged only with `held` 1 through the window; a push
    with `notice` none or done is `noted`.
  - **K4** (`tally`): a `vehicle_destroyed` with `by_user` raises the destroyed count (level 2) or the
    crippled count (level 1, not judged with a destroying line within 5 s); a `noted` line with the
    reason word.
  - **K5** (`manifest`, third number): an `objective_complete` with `cargo` raises the done stops,
    counted with the cargo push that completed it first: a notice with `up` false logged within 5 s
    after a cargo push that completed an open objective joins that push's group, moving nothing itself
    (review T591 F2; the entries carry no id, so the time ties them); `noted` instead of `differed` when the stop
    count moved or exceeds 16 (`MANIFEST_ROWS`, views.MAX_MANIFEST_STOPS: rows can be cut); `noted`
    lines: whether a `reward` line followed within 60 s, and the stops before and after (S7, S8).
  - **K6** (`run`, `held`, `picked`, `view`, `rule`): a `commodity_buy` with `held` 0 or null and `run`
    false shows view "cargo" by rule "bought"; `not yet` with `run` true, a view picked by hand, or
    `held` above 0; `noted` when a rule above `bought` (`ABOVE_BOUGHT`, rules.RULES's order) held the
    view, or `run` null at the buy; only `else` there is `differed`.
  - **K7** (`pinned`, the `svc` marks): a "pin set" mark is followed by `pinned` true within 5 s, and
    `pinned` is not false at any later page line (with a page open) from the first true until a
    contract's end (`ends`), a "pin cleared" or another "pin set"; a null `pinned` throughout is `noted`.
    Only the pinned contract's own block counts (review T591 F3a, `_pin_read`): Now, Mission and the
    tracker draw the leading contract, the pinned one while its pin stands (`LEAD_VIEWS`); Mining,
    Salvage, Combat and Cargo (`OWN_VIEWS`) draw it only when it is of their kind (views.own_contract),
    so a false there is no answer either way unless `pinned` read true in that view during the watch or
    `held` reads 1. A false from 5 s (`K_MS`) before a contract's end on, that end being from 5 s before
    the pin set on, is the end's: `noted`, no verdict (F3b). The watch stops 2 s (`DROP_SLACK_MS`) before
    a `drop` line (F1).

  **What K6 can and cannot tell:** with `run` recorded it knows whether a plan run was current; it
  cannot see the rule's other inputs (the game state, `BOUGHT_HOLD_S`), so any rule above `bought` after
  the buy is `noted`, not `differed`. Recordings from part P alone (no `run`) are `not yet`.
- **Checks K8 to K15 (stage RC2, `c8685df`).** Five gather evidence and answer
  `noted` only, whatever they see (K8, K9, K13, K14, K15); three compare the page with the log (K10,
  K11, K12). Every one is `not yet` on a recording without RC1's `held` key (`_rc1`), and for any
  moment whose window `k_why` refuses (the recording did not observe it whole, no page open, the page
  stale).
  - Their facts are `recordread.K_FIELDS`, read from the state before and after each event like RC1's,
    but they go only into the checks' log (`log_read`'s third value, merged by `_context`):
    `log_entries`, `record --json` and the plain printout keep RC1's entries (the lead's ruling, option
    (b): [`DECISIONS.md`](../DECISIONS.md) TM-23). One new log kind is printed: `channel_joined` with
    `own` (the state's `_mine` test; the ship's name and owner are never kept).
  - K8: an `<EndMission>` line whose Reason text is one of `recordread.TIMEOUT_REASONS` ("Delivery
    Window Expired", global.ini `haulcargo_fail_timeout`; "Time expired",
    `hexpenetrator_incursion_failure_outoftime` [game]): the event time since its accept beside the
    record's `deadline` (briefs.json by the contract's internal name, held in memory) read as minutes
    and as seconds. Another reason never comes up. The reason text is never kept, only "timeout" or
    "other".
  - K9: the mission ids active at the end of the session log before the recording's (`_log_before`,
    `held_at_end`, memory only), and when and how each was first named again in the recording's log
    (`again`: "accepted anew", "an objective notice", "an objective push", "an end line", "a marker
    line"). Never an id.
  - K10: a knob press to 4 or 5 in the pilot's seat of a ship whose refdata job is null (`_ship_info`
    on the stream's class): the page's view of the operator word by rule `operator` within 3 s; the
    MODE word (`op`) "?" is `seen`; a rule above `operator` holding the view is `noted`. No ship of the
    Dec 10 fleet qualifies (the Hyūn left on Dec 7).
  - K11: a law notice that raised an alert (`alert`, its `kind:level` word from
    `alerts.EVENT_ALERTS`: "Law:warn", "Attacked:bad"): that word once more in the page's `alerts`
    within 5 s; `noted` when the list was at `alerts.MAX_ALERTS`.
  - K12: rule `contracts`'s own condition (`recordread._tracker_now`, which calls `rules._tracker`
    and `rules._worked_since_accept` on the reader's state, with no pin) turning true, then the first
    objective event that works a contract while it holds (`worked`, the contract's view word). First
    half: `view` "contracts" within 5 s; second half: the worked contract's view by rule `contract`
    within 5 s of the event. Each half is judged on its own window and named. `not yet` with `pinned`
    true, a `pin set` mark in the span, `pinned` never false, or a hand-picked view.
  - K13: each accept that raised the count, the event time to its contract's first objective notice
    (`first_ms`) or that none followed; then the longest, beside `ACCEPT_BURST_S`.
  - K14: a vehicle destroyed by you while the leading contract (no pin) has an encounter with
    `classes` in briefs.json (read whole by `load_briefs`, since RefData's slim loader drops them,
    ruling U36): whether the class is in a group's list.
  - K15: an own ship's channel joined: the rig's presses and the stream's locomotion, crew_role and
    class in the 3 minutes after.
- **Which K checks have come up** [seen, the reader over the 48 recordings on this PC, Dec 10 and
  11]: only in the two recordings of Dec 10 that hold RC1's keys (5:18 PM and 6:08 PM): K3 agreed;
  K1, K2, K13 and K15 noted; K9 noted in the 6:08 PM one. The rest are `not yet`.
- **The names.** A K name in this file is a check: `recordcheck.CHECKS` ids "K1" to "K15", functions
  `k1` to `k15`, beside the ids "1" to "28", "U1" to "U13" and "M1" to "M13". Plan T539 named its two
  build stages K1 and K2 (the closing state; *The closing state's reader* below), and code comments
  still say "stage K2": in words, "check K5" is a check and "plan T539's stage K1" a stage (ruling
  U117).
- **`record --checks` prints at most `CHECK_LINES` (8) evidence lines** of an item and then "... N more
  lines (--json lists them)"; a multi-part item lists its firm part's lines first, and over several
  recordings a recording's firm verdict's lines come first (the parts are merged as before). Found on
  Dec 10: item 9 of the 3:21 PM recording read "page differed" with its page line thirteenth, unprinted.
