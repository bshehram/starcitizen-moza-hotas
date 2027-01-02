# Known limits and open points, and what waits on evidence from play

Moved word for word from this folder's old long notes file: lines 461 to 762, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Known limits and open points · The service and the logic · The page · The rig reference · The window and the logon task · Tests · Tools and reference · Star Citizen 5.0 · Waiting on evidence from play.

### Known limits and open points

None of these blocked a commit. Grouped by the part they are in.

**The service and the logic:**

- **The rig's inputs are on in the live config since 2026-12-02, about 9:20 PM** (the user's approval, 6:58 PM: "if the new rig reader is optimized and ready to go, we can turn it switching on", read as on once H1 and H2 are reviewed and on `main`): the HID backend (stage H1, `32d7d43`) at 0.18 to 0.25 % of one core by the PC's load, game closed (T174, review T188), and stage H2 (`9b856a6`, a press made while another window is in front shown as unknown). Seen with the game running since the flight of 2026-12-03 (7:41 to 8:11 AM): with the mode knob and the NAV key, "when i switched modes the dashboard updated" (the user's report; *Settled since stage 5* above), the reader logged "reading (MTQ found, AB6 found)" at 7:41:27 AM and "idle" at 8:11:52 AM in `data/service.log` **[seen, T208]**, and `status --json`'s `rig_input.outside` read 0 after the session (read by the lead at 8:14 AM **[seen]**; the first game-running run's counters). Still open: the missile toggle in the MODE cell (at some point in many knob and toggle presses the cell did not reflect the game [user], the case not pinned down: task T216; *Only the user can check* above), and presses made outside the game in real use beyond that one session (`data/flight-checklist.md`).
- **Liveness costs a little at idle** (T141, measured by its review T143 **[seen]**): about 3 more
  wake-ups a second, 0.16 % of one core quiet against 0.08 % before, within "effectively zero". One
  timer doing both jobs would take one back ("Liveness follows the main loop").
- Rare disk writes still run under the main lock (`unmapped.json`, a session summary, `run.json`, a
  damaged file's rename): none was measured. A change in flight at the moment of a stop is saved,
  but its client may see a dropped connection (read in the code, not seen).
- Documented limits of the name hiding: an overlapping pair of names still reads "another
  player-Jones" (in a text with no gap character; in one with a gap character overlapping names
  are hidden together, T391); duplicate keys in `plan.json` are not counted; in a contract against
  a player, every objective outside the known tables is withheld (it fails closed, by design); a
  name glued to a word with no character between them is not a whole word and shows
  ("EscortBob_Pilot"). And, stated with T391 (none changes what the user sees today):
  - **L2, a text already cleaned when the name is learned.** `unmapped.json` keeps cleaned contract
    titles and scrubs them again at every write, and the summaries on disk (with the ledger made
    from them) were cleaned in an earlier session. If a dropped character stood beside a name the
    scrubber did not know yet, the kept text has the name glued to its neighbor, and the later
    scrub does not find it. Leaving a U+200B where dropped characters sat between two word
    characters would close it, but would make the published text differ from `clean_text` of the
    text, and change a title's `contract_key`; not done (the Architect's call in T391, for the lead
    to confirm).
  - **L3, a character that shows as nothing and is not in `words.INVISIBLE_CHARS`.** The list is
    fixed (Unicode 15.0's default-ignorable code points less what `clean_text` drops). If
    `clean_text` is ever changed to drop more, `test_scrub_gaps.TheGapSet` makes it a gap character
    or fails. `catalog.cut` still takes out only the five zero-width ones.
  - **L4, the search's bound.** With seen names of more than 32 different lengths (a crafted flood
    of names) and a text of more than 200 characters that holds a gap character and is dense with
    places where a name may start and end (`. . . .`, or gap characters all through), the text from
    where the bound is reached reads "another player". It hides more, never less; in a held text
    the replaced tail does not come back.
  - **L5, dict keys** are cleaned and not matched, as before.
  - **L6, the seven white-space gap characters in a notice** (T416; L6, L7 and L8 are as before
    T416, apart from L8's marker-name part, which is new with it, as is L9).
    U+000B, U+000C, U+001C to U+001F and U+0085 are white space to `events.notice_text`, which makes
    each a space before any shape is tried, and the page shows that space. So in a notice they act
    as a typed space does: a name split by one is two words (`Bob _Pilot`), and one inside a fixed
    word breaks the shape (`Vic tim: Bob_Pilot` is a plain notice, shown), as any visible character
    put there would. Outside a notice (a marker's names) they are gap characters like the rest.
  - **L7, a gap character where a shape has its space.** `Rescue<U+200B>Bob_Pilot` reads bare as
    `RescueBob_Pilot`, which is no shape: in a player's contract it is withheld; in a contract not
    placed it is published as written, and the scrubber hides the name there only if it is seen. A
    notice is the same (`Bob_Pilot<U+0007>connected.` is published as written). Where a family's cue
    or a player's contract is there, the text is withheld. It is the limit of a name glued to a word
    ("EscortBob_Pilot") above.
  - **L8, lines other than notices, and the frame of a notice's line.** A gap character in a line's
    tag or in `Added notification "`: the line is not read, nothing is shown. In `MissionId: [..]`:
    the notice goes to the newest active contract, as a notice with no mission does. In a marker
    line's own words: the marker is not read and the contract stays not placed. In a marker's
    generator or contract name: read bare, with one bound: a name still longer than 200 characters
    after its runs of gap characters are cut to one character each is cut there, as a plain name of
    that length is, and what is behind the cut is not read (no real name is over 80). For such a
    name, what stood behind a long run, which was cut away before T416, is now part of the stored
    name and published where a marker name is (the 'Contract ended' line of a contract with no
    title), scrubbed as any kept text; and a name taken for a bounty only because the old cut fell
    right after `_PVP` is no longer one, as its plain name is not.
  - **L9, a notice that is one shape as written and another without its gap characters** (new with
    T416). `Con<U+200B>tract Accepted: Bob_Pilot has joined the party` is, as written, a party
    notice, which was withheld before T416; bare it is a contract titled `Bob_Pilot has joined the
    party`, and that is how it is read now: the title is published as written, and the name in it
    shows unless it is seen. The same for `Ent<U+200B>ered Bob_Pilot's party Jurisdiction`, and, in a
    contract of another kind, `New Obj<U+200B>ective: Bob_Pilot committed theft`. Each is read
    exactly as its plain text is, which publishes the same words, so nothing shows that the same
    notice without gap characters does not show. The class is narrow: the bare view must be a kind
    with a free-text field and the text as written a family's cue. `test_learn_gaps` C19 pins it.
- `timeline`, the local console tool, still prints shard names, by decision.
- Left by 6b-B's review (read from the code on
  2026-12-02, not run): a misspelled top-level key such as `"Telemetry"` in `config.json` is only an
  unknown setting, so the reader stays on (`config.telemetry_setting` looks for `"telemetry"`
  alone); and no test pins that the reader's reason is cleaned and cut to 120 characters before it
  is logged (`Service._ro_reason`; `tests/test_readouts_service.py` has no 120).
- **A list whose devices are all absent and no joystick line at all** (T207, read from the code):
  the check gives its verdict at the first event after the joystick lines, so a launch that logs no
  `Connected joystick` line keeps Preflight on "Waiting for the joystick list" and raises no alert.
  Unchanged from before; whether the game logs no line when no controller is connected is
  **[verify]**.
- **Two log lines for one MOZA device** (T207, read from the code; no sample has them): each listed
  joystick now stands for one entry at most (`state.match_joysticks`), so the second line reads
  "other device" on the Preflight view, where before T207 both read "Found".
- **The Liberator draws no VTOL row** (T265, 2026-12-04; T461 and DECISIONS TM-19, 2026-12-08): its
  `vtol` reading never moves. Four recordings of 2026-12-07 **[seen, read by T461]**: DEPLOYED after
  a retrieval and in flight, RETRACTED after a bed respawn (through the power-up, quantum travel and
  a landing); seven presses of the MTQ's VTOL switch in its DEPLOYED stays that day, and four at
  5:49:40 to 5:49:42 AM on 2026-12-05 while it read RETRACTED (recording `run-2026-12-05T13-24-39`)
  **[seen]**, moved neither. Its four VTOL thrusters are
  fixed maneuvering thrusters, always on, not a mode it switches (`FixedThruster`, `onlyActiveInVTOL`
  false **[game, Game2.dcb]**), unlike the Golem's turning nacelles, whose reading moves even at
  power-on **[seen 2026-11-27 and 2026-12-07, recordings]**. Until TM-19 a stay begun RETRACTED
  counted as a move, and on 2026-12-07 the band drew the row ("Out") from 8:14 PM for the rest of
  that service's run (the recording's check U1 read `differed`); since TM-19 only a change within one
  stay counts, so no rule read from the stream gives the Liberator a row ("When the VTOL row is
  drawn" above). Whether the VTOL switch does anything else in the Liberator is **[verify]**.
- **The faction "Salamanders"** keeps its tag words (`catalogs.FACTION_NAMES`): the game has no text of
  that name [game, build 4.10.201.48085], and its "Claw Salamanders"
  (`factions_clawsalamander_displayname`) is likely the same gang [verify]. "People's Alliance" rests on a
  match by key (the tag lacks the s) [verify], as the code's comment says.

**The page:**

- **A custom list's long Preflight title can still be cut, at three lines** (T211, 2026-12-03).
  Until T211 the verdict was clamped at two lines (app.js `t()`), and that cut the default words
  too: "Stick base and throttle connected" and "Stick base and throttle not detected" read "STICK
  BASE AND THROTTLE..." on the side monitor in portrait with the terminal off (112 px, three lines
  needed), and a default title was cut in 141 of 1,274 page shapes swept (760 to 2560 px wide, 720
  to 2100 high, terminal on and off). `style.css` now gives the title three lines (over `t()`'s
  two), steps it to 72 px in a tall region under 960 px wide (where 112 px needs four lines) or under
  1,300 px high (where three lines at 112 px beside a refused list's line made the view scroll), keeps
  "Do this" a step under it in a tall narrow region (both were 52 px there), and gives the notes
  under the head three lines too (a refused list's line needed three in narrow regions). In all
  1,274 shapes every default verdict and note is whole and the verdict is the view's largest text,
  and no shape scrolls that did not before (`tests/test_preflight_title.py` holds 14 of them).
  Since T210's fix round another list's title names one device or counts them ("8 devices not
  detected" fits), so only a single label long enough to need four lines can still reach the clamp,
  with the whole text as the tooltip. Older than T211 and left as it is (review T212): a one-word
  label of 24 characters (the most a label may have), such as "ThrustmasterWarthogThrot", is not
  clamped but breaks mid-word ("THRUSTMASTERW / ARTHOGTHROT") at 1080x1920 with the terminal off and
  five other shapes, from `.clamp2`'s `overflow-wrap: anywhere`; and the tooltip does not help on
  the side monitor, which has no touch.
- With three alerts and a hand pick, Idle (1080x1920, terminal on) scrolls by 11 px and Preflight
  (1920x1080, terminal on) by 4 px (review T100; scrolling is the designed fallback). At 760 to 820
  px wide with the longest names and no balance, the strip's ship takes a fourth row; nothing paints
  past its box (T142).
- The ship band's figures are tabular since T202 (2026-12-02), so the cells after Speed hold still
  while the speed's digits change within one length. A change of length still moves them: 999 to
  1,000 m/s by 14.36 px (a figure and a comma; 11.58 px with the proportional figures before).
- **The mockup's icons in the strip's place and ship cells** are not drawn, by T142's choice
  ([`STATE.md`](../STATE.md), "`strip`"), kept by the user on 2026-12-02 ([`DECISIONS.md`](../DECISIONS.md)
  PG-6).
- Fixed but not looked at again: nine quick timers in the panel (the list scrolls at 280 px), a
  change that is never answered (an 8 s limit).
- Salvage has no real data: no log of a salvage session exists, so it is seen only as a hand pick.
  No real mouse beyond the user's own use (which found the rig head's overlap, fixed in `6fa5dd9`).
- **The toast over the terminal band** [verify: seen in the design's mockup on Dec 9, not re-checked on
  the built page]: in portrait with the terminal's band on, the toast (bottom 24 px, right-aligned under
  the switcher's menu button) is drawn over the band, so its x sits a hand's width from the terminal's
  "Click to type". A near miss only gives the terminal the focus. Whether the toast should stand above
  the band is open (the design left it to the lead; no ruling is recorded).

**The rig reference:**

- Nothing seen on the real panel, and not shown to the user in both orientations; no real three-line band (a 48 px alert stood in). Since T144 (headless, band on): Grip
  front's rows are all in sight on the side monitor with the terminal on under Flight, Mining and
  Salvage (with 80 px or more less height, 19 to 22 of 22, beside the diagram: T150), and still
  scroll on the main screen with the terminal on (accepted); the small tabs (1280x720,
  820x1000) scroll as a whole with the diagram at its floor or larger.
- Left by review T148, low: on the main screen with the terminal off, a page's first layout at a new
  size takes 260 to 440 ms where the wide fallback searches widths (9 to 20 ms before; the side
  monitor 5 to 42 ms), so dragging a window's edge can stutter: stop the search once rows in sight
  fall, or search by halves. The scroll arrangement's scale is not monotonic with height (Right
  module larger at a 120 px alert than at 100). Tall's last fallback draws at exactly `p.least`
  where the width would allow more.
- Kept by decision: text inside the art stays raster (the device's own engravings; every fact is
  also in type at 18 px or more); diagrams at 2x stay soft; Grip front on the main screen with the
  terminal on scrolls by a few rows.

**The window and the logon task:**

- One case left by reasoning: between the last look at the process table and `WM_CLOSE`, the
  window's process could end and its id go to a new process with a window of the same handle value.
- **The dashboard's browser by its profile folder** (T452): that Chromium titles its singleton
  window with the profile folder exactly as given on its command line is seen for the default
  folder (T452's probe, 2026-12-07) and for a temporary one under headless Edge
  (`test_headless_browser.ProfileSingleton`); for any other `window.profile` it is **[verify]**. A
  miss fails safe: the window this run opened is closed, else nothing (line L3), never a wrong one.
- **The launcher's children** (T452): that ending only the launcher's parent process takes its
  children with it is Chromium's behavior **[ref, not produced here]**. The exit is taken only when
  no process of the name is left, so a child that stayed would keep the launcher running ("A
  launcher that stays"); line E at the first real quit shows it.
- **A second live instance** (T452, case 22): an instance run from an export on another data
  folder, with the default profile, finds the user's dashboard window too and asks it to close at
  the launcher's exit (two requests, one window). Unreviewed code is not run that way while that
  window is open (`prompts/AGENTS.md`, the run-from-an-export routine).
- **Displays at other scales** (the side-screen fix's review T099, findings 6 and 7, left open by
  the lead: both of the user's displays are at 100 %). `_scaled_rect` places another display against
  the primary's near edge; Chromium's own rule [ref: `ui/display/win/scaling_util.cc`, fetched
  2026-11-30] keeps a display lined up by its far edge when the far edges meet and keeps the offset
  as a share of the edge. Under the code's estimate the window lies on the side in all 6,432 made-up
  layouts the reviewer ran; under Chromium's rule 6,414, with 18 ties (main 100 %, side 200 %, ends
  lined up) that a nearest-display tie-break could send to the main screen; with the main at 125 to
  200 %, full screen still lands on the side but the window after F11 runs off the side's bottom.
  Whether Chromium reads the switches in physical or scaled pixels is still open ("Stage 4: the window"): read in physical pixels, 1,440 layouts would go full screen on the
  main screen. If the user ever changes a display's scale: make `_scaled_rect` follow Chromium's
  rule, and check on the real displays.
- The task's accepted limits (T051): "Stage 4: the logon task", **Known limits**.

**Tests:**

- Flaky under load, each passing alone: `test_page_browser` "travel overflows its region by 15 px"
  (seen by four builders before the fit fix `48f769a`; not seen since),
  `test_page_rig.test_every_number_sits_on_its_mark` (before a wait fix landed), and
  `test_terminal_switch.OnAndOff.test_2_off_with_the_standin_running` ("the stand-in outlived the
  switch": once in a whole-suite run at -j 6 on 2026-12-01, 3 of 3 alone right after), and
  `test_task.StartThroughTheTask.test_the_stop_marker_is_removed_first` ("Started through the
  logon task" missing from the output: once in a whole-suite run at -j 10 on 2026-12-02 with LW
  applied, which touches neither `task.py` nor `scdash.py`; the class 13 of 13 alone and the next
  whole run OK), and
  `test_page_browser.PickerInTheBrowser.test_the_catalog_is_fetched_when_a_home_shows_and_after_another_revision`
  (its 20 s wait for `#layer .vfail`: once in a whole-suite run at -j 4 on 2026-12-07 beside another
  build's browser tests, T455; the class 25 of 25 alone right after)
  `PickerInTheBrowser.test_use_in_the_chooser_closes_it_once_the_message_carries_the_pick` ("Failed to fetch" in its
  setUp: once in the whole run at -j 10 of 2027-01-01; the class 28 of 28 alone right after), and
  `test_telemetry_sdk.Check.test_a_run_that_lasted_a_minute_clears_the_exits_and_a_shorter_one_does_not`
  ("restarting" not seen in its 3 s, `lasts=60.0`: in a whole-suite run and again beside 5 other test files on
  2026-12-23, T1135; the file 3 of 3 alone). And, fixed by T444 (2026-12-08):
  `test_wiring.PickGroupRoutes.test_guarded_refused_unchanged_then_accepted_over_http` read status
  0, the connection reset, for its 413 (once in a whole-suite run at -j 10 with the game running,
  2026-12-07; 3 of 3 alone): the server, not the test, was at fault (the request guard).

**Tools and reference:**

- Left by T014: `free_port()` in the test helpers closes its socket before the instance binds
  (narrow, never seen to fail); no test checks `_meta.generator`, which any edit of
  `build_reference.py` moves in every table (only `--check` says so); no real launch in the default
  suite takes the breakaway path (a mocked test covers it); the test run's job cannot hold what the
  Task Scheduler starts **[verify]**, so no test may use the real task (the seam `SCDASH_SCHTASKS`
  makes sure of it, `test_task.Net`); the catalog reader follows `gamedata.py`'s writer, not strict
  Markdown, for a backslash right before an escaped pipe (no row has one).
- The rig data's code hash agrees across Python versions by construction only: Python 3.12 is the
  one version it was run on.
- The guard, by its review (T035): a sub-agent can write its own `.wrote` record and so open any
  file at its cap; `check` never reads a transcript.
- The privacy scan helper does not catch text inside an APNG frame's image data, on purpose
  ([`../prompts/AGENTS.md`](../../prompts/AGENTS.md#how-a-crew-build-is-run)). It and
  `tests/test_privacy.py` learn the user's handle and ids from the local logs: on a PC with no logs
  they know only the Windows user and PC names. The test also learns other players' names, but
  never a word of the game's own text (`player_names`, T365: the game wrote one where a name stands,
  and 11 files quoting its notices failed). It finds the game's `LIVE` folder through its own
  `find_live` (T368): `SCDASH_LIVE`, else the checkout's place in the game install (the fifth folder
  above it), else, in a linked worktree under `.claude/worktrees/`, the main checkout's place, which
  `git rev-parse --git-common-dir` names. A common git folder not named `.git` (a repo made with
  `--separate-git-dir`) names no checkout, and nothing is found through it. A clone or export
  outside the game install still finds no log, and then its three log tests skip with the places
  looked at in the reason and on stderr (`*** test_privacy: the log tests SKIP, ... ***`).
- **The actions list during a game patch.** How the launcher holds `Data.p4k` and orders its writes
  while it patches, and whether the archive's last-write time moves while a writer still has it
  open, are not known [verify]. The builder's before / after check (exit 15) rests on that time: if
  it does not move, a read in the middle of a patch can pass the check, and opening the archive with
  full sharing is what is left.
- **The scan readings are not seen in a ship.** Each row rests on the sum rule (a cluster reads one
  rock's value times the rocks, Iron x4 = 17,080), which is [ref] (the Salvage readings' row in
  "Reference data: what a reader must know"). Also not known: whether a cluster someone has mined
  part of reads less; what a 1,700 to 3,000 "derelict" reading is when found; and the lone readings'
  values (a lone hull piece 2,000; a lone Legendary or Epic rock its bare value, Quantainium 3,170).
  A value read off the ship's scanner, in a screenshot or a report, settles each [verify].

**Star Citizen 5.0:**

- **What no 5.0 recording has shown yet:** the Liberator (two or four shield faces), the Golem OX's
  tractor view (its operator word), an accepted contract (the stream's tracked contract, the log's marker
  line and banner), a jump point, a station or a city as the place, and hull damage. Plan T1009's stage B0
  read the rest from the first whole capture (Dec 19, 5:37 to 6:26 AM, the Golem Teach's Special, Levski and
  Nyx I): what it corrected is [`DECISIONS.md`](../DECISIONS.md) VW-68, the whole answer
  `.claude/scbot/notes/T1044/FIELDS-5.0.md` (git-ignored).
- **A 5.0 destination logged as a bare entity id is named by what was learned of it** (T1109, "A quantum target given as a
  number" below), built and not seen on the live page yet. Two things a jump with the page open settles: whether the stream
  names the stop or the target on the first leg of a route with a stop, and whether it names a gateway as the table does [verify].
- **The stream's alerts are built, not seen** (stage EA, Dec 19): no value in a capture has crossed a limit,
  so each of the ten has its first real lighting still to be read from a recording: the page line's
  `alerts` (`Vitals:warn`, `Fuel:bad`, `Missile:bad`) beside the reading. The hunger and thirst limits (25 and
  10 percent) and hydrogen's red (10 percent) are ours [verify: the game's own HUD levels are not read].
- **The band's DOORS and G-SAFE rows are built, not seen** (stage EP2, Dec 19). What the one door state stands
  for on a ship with ramps (any door, or all) is not known [verify]. It follows toggle A both ways within a second
  [seen, Dec 19, 4:58 PM, the M80].
- **The stream's lock state is not shown, nor judged** (the user, Dec 19, 7:40 PM: the page said UNLOCKED in amber with everything locked). `vehicle.state.doors.lock_state` stood still in
  every recording on 5.0, UNLOCKED on the M80, M60 and Pisces and LOCKED on the Golem, through toggle A's lock too [seen]. The model and the recorder keep it; show it again only once a recording has it
  change (`views._sx_doors`, DECISIONS TM-32).
- **The IFCS row shows the pilot's switches since T1083** (`views.IFCS_BAND` = G-SAFE and LIMIT): both lamps read the stream's `.enabled` (`g_safe_available`, `speed_limiter_available`), which followed three presses each of js2 16 and js2 13 within a second, off, on and off [seen, Dec 19, the recording of 2:07 PM]. CIG's comment on `.enabled`, "installed and can be toggled", does not say that; for the other ten assists it is not known whether theirs is a switch too. `.active` is whether the assist acts now: G-safe's goes off in a jump, a boost and with the engines off; the limiter's is on through a jump with the switch off [seen]. DOORS and the two lamps are still not seen on the user's own screen.
- **What the page showed before:** G-SAFE dark with the switch on in every quantum jump, in each boost and on the ground with the engines off; with the switch off the whole IFCS row went away (Dec 19, 2:14 PM to the end of the flight). LIMIT never. The Ship tab's Assists had `N/I` ("not installed") for both once switched off; they read ON or OFF by the switch now.
- **No assist is ever said to be "not installed"** (review T1084, Dec 20): `coupled_available` read False for one second in flight (Dec 19, 10:47 AM, the Golem) [seen], so `.enabled` False does not say it; the ten that are no rig switch show `.active` alone, ON or OFF, and `N/I` is gone from the model and the page. `cruise_available` reads False in the Golem, M80 and Pisces all the time [seen]: what that says is not known.
- **5.0 changed the login line (T1083).** 4.10: `<Legacy login response> ... User Login Success - Handle[...]`; 5.0: `<CLoginSession> [CompleteAuthentication] {success} Fully authenticated : handle[...]` [seen, all five 5.0 logs]. `events.LOGIN_RE` reads both. With no handle read no name is the user's (`state._mine`); until T1083 every name was. `State.handle_missing()` (in a world, no handle) is warned of once a session in the service's log (`service._handle_look`, "the user's handle was not found ...") and is a `Handle` line in `scdash.py timeline`'s summary.
- **5.0 adds a thirteenth seat record,** `SalvageTurret` (two boarded Ironclads, Salvage alone) [game]: no
  operator mode is in every record now, so a press on foot or in a seat whose record is not known
  reads "?".

**Waiting on evidence from play.** None of these blocks anything: each shows as "?" or is not used
until its evidence comes. `python dashboard/scdash.py record --checks` prints what each check has
gathered.

| Open | What settles it |
| --- | --- |
| The unit of a contract's `expected` and `deadline` figures, and whether the delivery window counts from the accept [verify] | Check K8, from two timed-out contracts that agree on the unit and on counting from the accept. An Architect then writes the unit into `briefs.hand.json` `units` and turns `views.DEADLINE_CHECKED` true in the same change; until then no time figure is worded and nothing counts down. |
| Whether a timed-out contract's `<EndMission>` line prints the time-out text (`recordread.TIMEOUT_REASONS`) or a key [verify] | The first such line in a log; if it prints a key, an Architect corrects K8's list. |
| Whether a held contract outlives a launch [verify] | Check K9, from the logs of two launches with a contract held between them. |
| `ACCEPT_BURST_S` (60 s): that a contract's first objective always comes within it of the accept [verify] | Check K13's notes; the constant is set from what the recordings show. |
| Which ship classes answer a spawn option's tags (`briefs.json` `classes`, "tags, unverified") [verify] | Check K14's notes; no view names a class until an Architect has read them. |
| What a hauling order's `max_scu` of 0 means (read as "no upper bound") [verify] | Check K5's notes: the SCU a recorded haul asked for beside its record's least. |
| Whether a haul prints every drop at the accept or one at a time [verify] | Check K5's notes; until then the manifest's `short` keeps a total from reading whole. |
| Whether "You have joined channel '<ship> : <owner>'" marks walking aboard [verify] | Check K15's notes; if it does, an Architect adds it as evidence of boarding. |
| The site of the 32 on-foot contracts whose search finds no site (a parent location or produced tags) [verify] | A further read of the game's files, when a family the user picks has such contracts. |
| That an interior type tag means indoors, and that a site group's faction is read rightly [verify] | Narrowed by the sites' review (Dec 6); the hand entries of `site_places.py` read the rest from the level data. |
| The med bed's surgery line [ref: another tool's parser] | The first log of the user's that holds one; nothing is built on it before. |
| What a race logs | A recording of one race, if the user flies one. |

Seen so far [seen, Dec 10]: K9's, K13's and K15's notes came up (one held contract named again by a
marker line, five accepts each followed within 1 ms by its first objective notice, five own-ship
channels joined before the pilot's seat); none settles its point yet.
