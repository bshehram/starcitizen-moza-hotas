# The page: what was measured and replayed, and the open points settled

Moved word for word from this folder's old long notes file: lines 3389 to 3674, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Measured (the page, 2026-11-28) [seen] · Learned in stage C1 (2026-11-29, headless Edge) [seen] · Measured (the dashboard without a game plan on the page, stages P4a to P5, 2026-12-06 a... · Measured (the ship band, stage 6b-C, 2026-11-30, 9:48 to 9:53 AM, the game not running)... · Measured (the ship band, stage 6b-D, 2026-12-01, the game not running) [seen] · Measured (the ship band, stage M3, 2026-12-02, the game not running) [seen] · As built, with M3's rework (design AB), 6:05 to 6:25 PM · As first built (3:42 to 3:54 PM, by T173's builder; 960 probes over ten words) · Measured (the band's figures tabular, T202, 2026-12-02, the game not running) [seen] · The reason, measured · Measured (the band with no key while fresh, T221, 2026-12-03, 1:10 to 1:40 PM, the game... · Replayed with the page open (2026-11-28) [seen] · `samples/preflight_fail.log` · Open points (2026-11-28, brought up to date 2026-12-01).

### Measured (the page, 2026-11-28) [seen]

By the page's builder: headless Edge (`--headless=new`, a profile of its own) showing the page of
a real instance that follows `samples/run_a.log` moved to now (a countdown and the clock ticking,
the stream connected), 60 s, the whole Edge process tree read from Windows' process table before
and after (`data/handoff/session4/views/measure_idle.py`), with the game running on the PC and
other agents at work:

| View | CPU | Private working set, whole tree | Budget |
| --- | --- | --- | --- |
| Now | 0.41 s = 0.63% of one core | 132 MB (9 processes; 302 MB private bytes) | 250 MB |
| Mining | 0.59 s = 0.93% of one core | 133 MB | 250 MB |

The page review's own run (one tab, 60 s, game running): Now 133 MB and 0.8 to 1.6% of a core;
the rig reference 137 MB and 0.07%. All of these were taken before the review's fix round. Headless is
not the app window: the window's figures (stage 4) are still to take. The page loads three files
and nothing else until the reference is opened.

**Learned in stage C1 (2026-11-29, headless Edge) [seen]:**

- `Element.append(null)` writes the text "null" (`h()` and `add()` skip it): the first captures'
  keys read "NULL ALL 431" and a bound action's chip "null". Append through `add()` when a child
  can be missing; `test_page_static.ActionsList.test_no_null_appended` looks.
- `offsetWidth` is the layout width rounded (31.08 px reads 31, 55.58 px reads 56), so the
  floor check `SMALL_TYPE` (drawn size = computed size x the box's drawn width over its
  `offsetWidth`) read a 19.5 px wide count as type drawn at 17.5 px. It now takes a gap of half a
  pixel or less as that rounding (`tests/test_page_browser.py`; the counts' `min-width: 1.5em`
  that worked around it is gone, review T064);
  `test_page_rig.ActionsInTheBrowser.test_the_floor_check_reads_half_a_pixel_as_rounding` holds it.
- A click right after a change through the service is dropped: `change()` holds every control
  (`aria-busy`) until the service's answer and `MOVED_MS` more, and the view's class changes with
  the stream's message, which can come first. A test waits for no `[aria-busy]`, then `SETTLE`,
  before such a click (`RigInTheBrowser.unbusy`; the same race was in the test on `1858d1f`).
- A drag that ends on the element it started on is a click; `getSelection()` is not collapsed at
  that click, which is how a row tells the two apart.
- Resource Timing listed no entry for the two 404 answers to `fetch("/rig/actions.json")`; the
  test counts the fetches with a wrapper put in with `Edge.new_page(url, before=(...))`.
- The first page's image is fetched after `window.scdash.rig()` answers, when its page is drawn,
  so a resource list read at once can lack it on a slow answer: `RigInTheBrowser.setUpClass`
  waits up to 10 s for the `/rig/grip_front.png` entry, then `SETTLE`, then reads (review T064, round 2).

### Measured (the dashboard without a game plan on the page, stages P4a to P5, 2026-12-06 and 12-07) [seen]

- **The regions** [seen, measured in the built page through a test instance with a played stream,
  2026-12-05]. The view region is the part of the page a view draws in: below the strip and the ship
  band, above the feed and the terminal band. Its size in the four frames (width x height, in px):

  | Frame | Bare | Bare + hand-pick bar | In a seat | In a seat + bar |
  | --- | --- | --- | --- | --- |
  | P-on (1080 x 1920, terminal band on) | 1080 x 1103 | 1080 x 1017 | 1080 x 1006 | 1080 x 920 |
  | P-off (1080 x 1920, band off) | 1080 x 1583 | 1080 x 1497 | 1080 x 1486 | 1080 x 1400 |
  | L-on (1920 x 1080, terminal column on) | 1140 x 891 | 1140 x 805 | 1140 x 838 | 1140 x 752 |
  | L-off (1920 x 1080, column off) | 1920 x 891 | 1920 x 805 | 1920 x 838 | 1920 x 752 |

  Now's feed is one line longer in landscape (`SHORT_FEED`), so Now's landscape regions are 27 px lower
  (in a seat 811, in a seat + bar 725, bare + bar 778); a layer opened over Now is measured in Now's
  regions. A screen is checked in the region it is met in (its governing region) and again in its
  tightest: Mining with picks, Travel, Salvage, Cargo, the ore table, the place chooser, Now and the desk
  panel over Now are met in a seat (tightest: in a seat + bar); Selling and Refinery bare (tightest: bare +
  bar); Refinery with no place known only bare + bar (it is reached by hand only); Idle bare. The tests
  hold these as `PICK_REGIONS`, `NOW_REGIONS`, `P5_GOVERN` and `P5_TIGHT` in `tests/test_page_browser.py`.
- **Which kinds of line each frame keeps** (measured by stage P4a's fix round 2, 2026-12-06). The
  design's table, cards in sight, the kinds every card keeps and the controls' step for one to six
  picks in the four frames, was the design's "Measured" table. With one plan target and the mockup's card values
  set on the page, the built page keeps exactly what the design's table says in all eight frames (four, each with
  and without the bar, in a seat); with the test scene's own data in four of eight, because its CRAFTS
  line wraps to two lines (46.8 px against the mockup's 23.4). With three picks it matches in P-on, L-on
  and L-off, and differs in P-off (eight controls at their own 21 px, the design's 18) and in the four
  frames with the bar, where the test scene, unlike the mockup, has a plan (its line over the cards
  holds the switch: 48 px against 27). The table P4a's first build measured on Dec 6 predates PG-13
  and PG-14 and no longer holds.
- **Table rows wholly in sight as it opens** (measured by stage P4b, 2026-12-06; in a seat / in a seat
  with the bar; the page, then the design):

  | Case | P-on | P-off | L-on | L-off |
  | --- | --- | --- | --- | --- |
  | In Mining's place, place from the log, nothing picked | 9/8, 9/8 | 14/13, 14/13 | 7/6, 7/6 | 11/9, 11/9 |
  | A layer over Now, two picked | 9/7, 8/7 | 15/14, 14/13 | 6/5, 5/4 | 10/8, 9/7 |
  | A layer over Now, six picked and a seventh refused | 8/7, 6/5 | 14/13, 11/10 | 5/4, 4/4 | 9/7, 6/5 |

  The first row matches the design exactly. The layer shows one to three rows more than the mockup
  because the real catalog's order puts fewer picked rows, which are taller (their LOWEST line), at
  the top than the mockup's invented data. The test asserts only a floor of three rows and prints the
  table.
- **Refinery's rows in the tightest landscape region** (1140 or 1920 x 805, measured by stage P5's fix
  round, 2026-12-07): with six two-line rows three stand and "+ 3 more" counts the rest; with eight
  one-line rows six stand under "+ 2 more". In portrait the fit keeps all six.
- **The whole suite after stage P5** (P5's worktree after its fix round; the browser guard's count 0
  before and after; whether the game ran was not recorded): `python dashboard/tests/run_parallel.py` "Ran 3603 tests
  in 1593.953s", OK (9 skipped, 1 expected failure) [seen 2026-12-07, measured by stage P5's fix
  round].

### Measured (the ship band, stage 6b-C, 2026-11-30, 9:48 to 9:53 AM, the game not running) [seen]

By the stage's builder (T032): headless Edge on the Now view of a real instance that follows
`samples/run_a.log` moved to now, with a played stream (`Scene(stream=True)`) cycling 14 messages
at 15 a second, so the service's one sample a turn finds a new speed every second and the page
redraws the band once a second (59 and 60 redraws counted in the two windows); then the same page
with the stream silent past its hold (no band, no balance). 60 s each, two runs each, the whole
Edge process tree read with psutil (user plus system CPU, private working set as its USS), another
builder's tests running beside it:

| Page | CPU | Private working set, whole tree (private bytes) | Budget |
| --- | --- | --- | --- |
| Now, the band changing once a second | 0.77 s = 1.28%, then 0.55 s = 0.91% of one core | 135 MB, 139 MB (344, 347 MB) | 250 MB |
| Now, no readings | 0.23 s = 0.39%, then 0.36 s = 0.60% | 140 MB, 140 MB (352, 351 MB) | 250 MB |

The difference is a message a second rather than the band: each message is drawn whole (the
strip, the alerts, the feed, the view's blocks compared as JSON, and the view's fit), and with a
stream whose speed changes that is one a second. The script is in T032's notes
(`.claude/scbot/notes/T032/`).

### Measured (the ship band, stage 6b-D, 2026-12-01, the game not running) [seen]

By T135's builder, headless Edge on the Now view of a real instance on `samples/run_a.log` with a
played stream, each cell's box read with `getBoundingClientRect`; `drawnScale()` is 1 in all four
shapes (the root's zoom read as 1 and no frame transformed). The final layout was measured at 1:25 PM
(after review T136's fixes), the same values in the dark and the light look, the terminal on and off:
all four gave the same figures. The room is 1,880 px at 1920 (the band's padding 20 a side) and
1,056 at 1080. At 1920 every cell is 8 px narrower than with the 24 px padding; the fuel cell is as
wide with QT's row under it as without; the key takes what its line leaves. "Ring" is the key with its words dropped (45 to 142 px), "none"
the key shrunk away (44 or less).

| Values | 1920 x 1080: lines, cells, key | 1080 x 1920: lines, key |
| --- | --- | --- |
| Typical, no VTOL (gear up, coupled, 186 m/s) | 1, 53 px; 1,629 px; words, cut, 251 px | 2, 97 px; words, cut |
| The same with QT 0.42 under H2 | the same (nothing moved) | the same |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 1; 1,767; ring, 113 | 2; ring, 106 |
| VTOL Out, gear down, 12 m/s (landing) | 1; 1,787; ring, 93 | 2; ring, 106 |
| The same with Lights and LAMP on | 1; 1,770; ring, 110 | 2; ring, 123 |
| VTOL In, gear moving, 88 m/s | 1; 1,793; ring, 87 | 2; ring, 106 |
| Gear and VTOL moving, coupled, 187 m/s | 1; 1,849; none, 31 | 2; ring, 106 |
| The same at 1,236 m/s | 1; 1,863; none, 17 | 2; ring, 106 |
| VTOL Out, gear down, decoupled, 12 m/s | 1; 1,838; none, 42 | 2; ring, 106 |
| VTOL In, gear moving, decoupled, 88 m/s | 1; 1,843; none, 37 | 2; ring, 106 |
| The longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188), QT or not | 2, 105 px; 1,807 then Noise (137) with the key, words | **3, 145 px** (1,887 m/s: 2, 97 px, the first line 1,055 of 1,056) |

Before review T136's fixes (24 px padding, the key's base 44) the four VTOL states from "VTOL In,
1,236 m/s" to "gear and VTOL moving" took a second line holding the key alone at 1920 (T136's
`probe_lines.json`), and the key at 1080 in the longest state read a lone "N". Before stage 6b-D the
longest values took one line at 1920 (1,754 px of 1,888). With QT as a cell beside H2 (226 px; the
first build, replaced the same day) typical values with QT took two lines at 1920. The first cell's
words start at `--pad` (40 px at 1920, 36 in portrait) and the key's words end there. The captures
(both looks, both shapes, the terminal on and off) are in `data/design/band/6b-d/` (`index.html`
lists them with the band's height); the scripts are in T135's notes (`.claude/scbot/notes/T135/`).

### Measured (the ship band, stage M3, 2026-12-02, the game not running) [seen]

**As built, with M3's rework (design AB), 6:05 to 6:25 PM**, by the rework's builder, as 6b-D was
measured (headless Edge, `samples/run_a.log`, a played stream, each cell's box read with
`getBoundingClientRect`), in 6b-D's states, with each of the MODE cell's 16 words written into the
messages through the tests' EDIT hook (a test instance has no rig): the dash, SCM, NAV, GUN, MSL, SCN,
SCM/GUN, SCM/MSL, SCM/SCN, NAV/GUN, NAV/MSL, NAV/SCN, MINING, FRACTURE, EXTRACT, SALVAGE. 1,536 probes,
both looks, the terminal on and off: the looks and the terminal changed nothing, no cell was cut, the
first cell's words start at `--pad` (36 px in portrait, 40 at 1920) and the key's end there, and the
key never took a line of its own. "Room" is the least room left on a full line over all 16 words.
Portrait first:

| Values | 6b-D's (1080 / 1920) | 1080 x 1920: lines; room; key | 1920 x 1080: lines; room; key |
| --- | --- | --- | --- |
| A ship without VTOL, gear up, coupled, 186 m/s, QT or not | 2 / 1 | 2; 127 px; words | 1; 241 px; words |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 2 / 1 | 2; 114 px; words | 1; 222 px; words |
| VTOL Out, gear down, coupled, 12 m/s (landing) | 2 / 1 | 2; 109 px; words | 1; 217 px; words |
| The same, Lights and LAMP on | 2 / 1 | 2; 118 px; words | 1; 234 px; words |
| VTOL In, gear moving, coupled, 88 m/s | 2 / 1 | 2; 88 px; words | 1; 196 px; words |
| Gear and VTOL moving, coupled, 187 m/s | 2 / 1 | 2; 83 px; words | 1; 190 px; words |
| The same at 1,237 m/s | 2 / 1 | 2; 69 px; words | 1; 177 px; words |
| VTOL Out, gear down, decoupled, 16 m/s | 2 / 1 | 2; 68 px; words | 1; 176 px; words |
| VTOL In, gear moving, decoupled, 89 m/s | 2 / 1 | 2; 48 px; words | 1; 156 px; words |
| The longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188), QT or not | 3 / 2 | **2**; 16 px; words | **1**; 106 px; ring |

The first cell is 200 px at 1920 when coupled (SCM/SCN 201, SCM/MSL and SCM/GUN 202, FRACTURE 210)
and 251 when decoupled, whatever the word; 8 px more at 1080. Beyond the states above, with wide
digits in coupled states (gear and VTOL moving at 1,888 m/s with 96 / 96 and with 188 / 188; VTOL In
at 1,888 m/s, 188 / 188, Lights and LAMP on; no VTOL, gear moving, decoupled, 1,888 m/s, 188 / 188;
128 probes, the dark look, the terminal on): 1 line at 1920 and 2 at 1080 for every word, with 116 px
or more of room at 1920 and 26 or more at 1080. These are the figures T177 measured on its AB mockup
(the design's "Measured"), to the pixel. Review T187 (2026-12-02, evening) then found "4"
this face's widest digit (10.72 px against 10.43 for "8"): the longest with QT keeps 15 px at 1080
at 1,444 m/s (16 at 1,888), and the coupled states' least room in portrait is 66 px with H2 under 100 % (gear and VTOL
moving, 1,444 m/s, FRACTURE; 56.1 px with H2 at 100 %: T202); every count held, at 1,111, 1,236, 1,444 and 1,888 m/s, with counts
of 444, in both forced layouts and at 4K. The captures (both looks, both shapes, the
terminal on and off, portrait first, beside the mockup's) and the scripts are in the rework's notes,
`.claude/scbot/notes/T173/rework/` (`captures/index.html`, `measure-rework.json` and `.md`).

**As first built (3:42 to 3:54 PM, by T173's builder; 960 probes over ten words):** the MODE cell a
cell of its own, 116 px with the dash at 1920 to 195 with FRACTURE, 8 px more at 1080. A ship without
VTOL kept 6b-D's 1 / 2 and the longest values their 2 / 3, but every VTOL state took a second line at
1920 (Noise alone, 128 px, with the key) for every word, the dash included, and at 1080 most of them a
third: the user chose to redesign it to fit (above). T173's notes keep that measurement and its
captures (`.claude/scbot/notes/T173/`, `measure-after.json`, `captures/index.html`).

### Measured (the band's figures tabular, T202, 2026-12-02, the game not running) [seen]

Its rows are at H2 99 % unless they say 100 % (the longest rows are at 100 %). By T202's Worker, 9:03 to 9:38 PM, as M3's band was measured (headless Edge, `samples/run_a.log`, a
played stream, the 16 MODE words written in through EDIT, each cell's box read with
`getBoundingClientRect`), on two frozen copies side by side: 44208af as it was (proportional figures,
H2 and QT already tabular) and 44208af with the change. 21 states (M3's, and the wide-digit states of
T173's rework and of review T187), each with the 16 words, both looks, the terminal on and off: 2,688
probes a side. On both sides every state took 2 lines at 1080 and 1 at 1920, no cell or text was cut,
the key never took a line of its own and showed its words only at 87 px or more, the first cell's
words started at `--pad` and the key's ended there, and the looks and the terminal changed nothing;
after the change every figure shown read `tabular-nums`. "Room" is the least room left on a full line
(the first at 1080, the one at 1920) over the 16 words, proportional, then tabular. Portrait first:

| Values | 1080 x 1920: lines; room | 1920 x 1080: lines; room; key |
| --- | --- | --- |
| A ship without VTOL, gear up, coupled, 186 m/s, QT or not | 2; 128.0, 124.6 px | 1; 241.4, 239.3 px; words |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 2; 114.3, 110.2 | 1; 222.1, 215.0; words |
| VTOL Out, gear down, coupled, 12 m/s (landing) | 2; 109.2, 105.5 | 1; 217.0, 210.3; words |
| The same, Lights and LAMP on | 2; 117.6, 114.0 | 1; 233.9, 227.3; words |
| VTOL In, gear moving, coupled, 88 m/s | 2; 88.3, 89.1 | 1; 196.0, 193.9; words |
| Gear and VTOL moving, coupled, 187 m/s | 2; 82.7, 79.1 | 1; 190.5, 183.9; words |
| The same at 1,237 m/s | 2; 69.0, 64.8 | 1; 176.8, 169.5; words |
| The same at 1,888 m/s, 96 / 96 | 2; 66.9, 64.8 | 1; 174.7, 169.5; words |
| The same at 1,887 m/s, 188 / 188 | 2; 67.9, 64.8 | 1; 157.8, 149.5; words |
| The same at 1,444 m/s, 444 / 444, H2 at 100% | 2; 56.1, 54.8 | 1; 136.5, 139.5; ring or words |
| VTOL Out, gear down, decoupled, 16 m/s | 2; 68.1, 64.2 | 1; 175.9, 169.0; words |
| VTOL In, gear moving, decoupled, 89 m/s | 2; 47.7, 47.8 | 1; 155.5, 152.6; words |
| VTOL In, gear up, coupled, Lights and LAMP on, 1,886 m/s, 188 / 188 | 2; 121.6, 118.7 | 1; 220.1, 211.9; words |
| The same at 1,444 m/s, 444 / 444, H2 at 100% | 2; 110.0, 108.7 | 1; 198.9, 201.9; words |
| No VTOL, gear moving, decoupled, 1,885 m/s, 188 / 188 | 2; 25.8, 23.4 | 1; 115.8, 108.2; ring |
| The same at 1,444 m/s, 444 / 444 | 2; 24.8, 23.4 | 1; 105.2, 108.2; ring |
| The longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188), QT or not | 2; 15.6, 13.4 | 1; 105.6, 98.2; ring |
| The longest at 1,444 m/s, 444 / 444, QT or not | 2; 14.8, 13.4 | 1; 95.2, 98.2; ring |

Tabular figures cost the longest state 2.2 px of its room in portrait (1.4 at 1,444 m/s) and 7.4 px
at 1920; with them 1,444 and 1,888 m/s are as wide as each other, as are any two speeds or counts of
one length. The least room in portrait is now 13.4 px (the longest) and, in a coupled state, 54.8 px
(gear and VTOL moving with H2 at 100%, FRACTURE).

**The reason, measured** (T202's shift probe: an everyday state and the longest, both shapes, the dark
look, the terminal on): proportional, the cells after Speed moved up to 10.08 px between 1,000 and
1,111 m/s and 7.25 px between 100 and 111, and the cells after Decoy up to 14.50 px (the key, counts
100 to 111); tabular, 0.00 px in every step within one length. A change of length still moves them:
999 to 1,000 m/s by 14.36 px tabular (11.58 proportional). The scripts, the JSON and the two tables
(`matrix.md`, `shift.md`) are in T202's notes (`.claude/scbot/notes/T202/`).

### Measured (the band with no key while fresh, T221, 2026-12-03, 1:10 to 1:40 PM, the game not running) [seen]

`test_the_band_s_lines_at_1920_and_1080_nothing_cut` over its 11 pinned states, each with MODE's dash
and with FRACTURE, each stale and fresh, in the four shapes (1920x1080 and 1080x1920, the terminal on
and off): 1 line at 1920 and 2 at 1080 in every case, nothing cut, the first cell's words at `--pad`.
Fresh, no key is drawn and the band's line ends at its last cell; stale, the key never took a line
of its own, and it showed its words or the triangle alone: in no pinned state was it 44 px or less,
so "nothing" was not reached (before T202's tabular figures and M3's rework some VTOL states left it
17 to 42 px, the table above). The key had a base of 0 and never forced a line, so taking it out of
the fresh band could only leave the counts as they were. Captured (the band over Mining and Salvage,
the stale band, the rig reference, Combat, Cargo and Idle, at 1080x1920 off and 1920x1080 on) in
T221's notes (`.claude/scbot/notes/agent-a701e460b1b9dab2d/captures/`, git-ignored): the band 97 px
in portrait, 53 at 1920.

### Replayed with the page open (2026-11-28) [seen]

By the page's builder: `scdash.py replay` with headless Edge on its page, the views read from the
page's own DOM in order (`views/replay_page.py`):

| Log | The views the page drew |
| --- | --- |
| logbackups, 5:20 PM of 2026-11-27, `--plan dashboard/plan.example.json`, 20x | preflight, now, mining, travel, mining, idle (the example plan's legs are elsewhere: no Refinery) |
| `samples/run_a.log` with a plan written for it (`views/run_a_plan.json`), 30x | preflight, now, selling, travel, mining, travel, refinery, travel, cargo, idle |
| `samples/built_bounty.log` [built] | preflight, now, combat (the red "Attacked" alert), idle |
| `samples/built_hauling.log` [built] | preflight, now, cargo, travel, cargo, idle |
| `samples/built_onfoot.log` [built] | preflight, now, combat (on foot), idle |
| `samples/built_unknown.log` [built] | preflight, now, mission, idle |
| `samples/preflight_fail.log` | preflight (the red screen), idle |

### Open points (2026-11-28, brought up to date 2026-12-01)

Settled on 2026-12-01 by T142 and taken out: a view picked by hand cutting objectives without a
word (every list the fit cuts says how many now, "The fit" above); the five review mutations not
run again (each is caught by a test of its own now: `no-feed` and `no-plan-note` by
`NoLogInTheBrowser.test_the_feed_and_the_plan_notice_are_drawn`, `no-reconnect` by
`StaysAliveInTheBrowser.test_a_stream_refused_with_an_http_error_is_tried_again_after_5_s`,
`rig-mark-dropped` by `RigInTheBrowser.test_each_row_carries_the_mark_of_the_job_it_shows`,
`rig-fetch-on-load` by the fetch count in `test_fetched_only_when_opened_and_opens_on_the_live_mode`:
Resource Timing lists no entry for a fetch whose body is never read, so the fetches are counted by a
wrapper put in before the page's script); the payload's fields the page did not draw
([`STATE.md`](../STATE.md) now says for each whether and where it is drawn; `service.log_found` is
drawn in the feed's empty line).

Settled on 2026-12-02 and taken out: a hung main loop whose web server still runs looking live
(T141's change is on `main`, `bb4caad`: "Liveness follows the main loop", in "Stage 2"). The
points still open, this section's among them, are in "What is still open" at the top of this file
(since 2026-12-02).
