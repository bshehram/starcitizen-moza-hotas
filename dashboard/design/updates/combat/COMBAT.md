# Combat with the game's records, the picked families, and the contract table: the design to build

The tracked design of UPDATES phase 3's Combat (stage CB-D), for the builder of CB2 (filed Dec 8 2026, task T479). Chosen
by the user on Dec 8 (about 4:23 PM, through the lead): Q1 A (the caution band under the contract card), Q2 A (in a
ship, what the contract brings beside it, the tally after), "Not soloable" plain in a ship, "Partly indoors" plain
everywhere, the on-foot Site "?" toned as a caution, and the game's own faction names (`.claude/scbot/notes/UPD3/RULINGS.md`,
"The user's choice of CB-D's design"). Drawn by T470 (two Designers) from
`.claude/scbot/notes/UPD3/briefs/CB-D.design.brief.md`, reviewed and confirmed by CB-D's Reviewer
(`.claude/scbot/notes/CB-D-review/`), the user's choices applied by T479. Drawn in the built look
(`dashboard/web/style.css` at `2e0c937`) and `design/type/TYPE.md`'s rule; the data is CB1's "The model" (rulings U85
to U90, U92, U93). Drawn and measured in a mockup, which stays git-ignored in `dashboard/data/design/updates/combat/`
(its `build.py`, 34 screens and 272 captures, with the options not chosen); nothing is built, nothing seen on the panel.
Every text in it is invented, but for the game's faction names and words of the game's records.

## What it is for

From the seat, at a glance, in this order: **the next objective** (the view's largest type, VW-8, kept), **then what to be
careful of** (the lines whose `tone` is "warn"), **then what the contract brings** (`expect`). With no contract held, the
contract families the user picked, as cards. The contract table: where those families are picked, with the mouse.

## What wins, and the user's choices

The user chose on Dec 8 (about 4:23 PM, through the lead; `.claude/scbot/notes/UPD3/RULINGS.md`, "The user's choice of
CB-D's design"): Q1 A and Q2 A, three changes to the lead's calls, and the game's own faction names. What each changed is
in this section and in "Decisions".

- **The objective stays the lead** (`.obj--now .obj__t`, the built sentence lead: 44 px in P-on, 72 px in P-off, 60 px in
  L-off; it steps and takes a line by TYPE.md's rule). Nothing new moves it.
- **Second: the caution band** (`.cwarn`, Q1 A, the user's choice), directly under the contract card, in the card's own
  column. It holds exactly the lines whose `tone` is "warn" (`brief.group`, `site.where` with `where_tone`, `site.own`
  with `own_tone`, `marks`, each `harm` line), in that order, and it never gives way. Two to a row from 1000 px of view
  content when it holds four lines or more (a container query: one to a row, F1 lost a line in L-on with the bar and F5
  ran over); from 1050 px of content (every landscape frame; portrait's content is 1000 px) it flows instead, each line
  as wide as its words and each row filled edge to edge, 4 px apart and 6 px inside, so short lines share a row. **The
  band is an on-foot part:** since the user's choice nothing is toned on a ship contract, so in a ship the band is
  absent and every fact of the record stands in the records pane.
- **The on-foot Site line reading "?" is a caution** (the user's choice, "make site '?' louder"; the lead's reading):
  `site.where` "?" on an on-foot contract comes with `where_tone` "warn", so it stands in the band as "SITE ?" in the
  warn look the band's other lines use (`f2`, `f3`), the one "?" that is ever toned. The "Site's people ?" line stays
  neutral: the records pane's `.cln--site` line, held (`f2`). Neither gives way (the lead's ruling: on an on-foot
  contract the site line never gives way).
- **"Partly indoors" is plain everywhere** (the user's choice). On an on-foot contract it is a neutral Site line in the
  records pane, "SITE Partly indoors", held like "In the open" (`f3-partly`: nothing on that screen is toned). On a card
  the site line is toned only for the family's indoor sites (`site_tone` from `indoors` "all" or "some", never from
  "partly"): in `f4-partly` "Indoors at 5, partly indoors at 9 of 37 sites" is toned for its 5 indoor sites and
  "Partly indoors at 2 of 2 sites" is plain. In the table every site cell is plain (`t5`, "Example Wardens"). The
  card's and the table's wording is a stand-in: the MIX stage (T474) writes it. The page draws the tone from the key,
  never from the word.
- **"Not soloable" is plain in a ship and toned on foot** (the user's choice). On a ship contract it is a plain line,
  first in the records pane (`s2`); on a ship family's card a plain group line (`s3`); on an on-foot contract and an
  on-foot card it is toned as before (`f1`, `f4`). In the table the group mark (§5.4) is plain on a ship family's row
  (`.crow__mark--plain`: a muted dot and `--c-text-2`, `t2`, `t4`) and toned on an on-foot family's (`t5`). *The table's
  mark is my reading of the choice* (the catalog row has no tone key, so the page reads the row's `setting`): one class
  to take back if the lead reads it otherwise.
- **Third: the records pane** (`.cbr`, captioned with `brief.caption`, "From the game's records"): the untoned lines of
  the same kinds, then `expect`. In a ship it is the side column's first pane, beside the contract (the space the built
  layout left empty under the law pane); on foot it is the first pane of the ref row, two columns wide.
- **Q2 A, in a ship (the user's choice):** what follows the objective is the `expect` lines, beside the contract in the
  side column, then the tally (`s1`, `s2`). Measured against B (`s2-q2b`: the tally with its last rows right after the
  contract row, the records after it and giving way first): A draws 6 to 9 of S2's 13 records lines (the plain "Not
  soloable" first) in every frame, B none in any frame. The tally already gives way first in P-on with a contract (VW-8).
- **Q1 A, on foot (the user's choice):** the band (`f1`), not the toned lines in place inside the records pane
  (`f1-q1b`). Measured: A draws all six of F1's toned lines in all eight frames and never runs over; B runs over by
  72 px in L-on with the bar (5 of 6 in sight) and by 11 px in L-off with the bar.
- **Faction names are the game's own** (the user's choice, a change to U86's tag words): "XenoThreat", "Headhunters",
  "Nine Tails", "ASD", "People's Alliance", read from the build's `global.ini`; the split tag words stay only where the
  game has no text ("Kaboos Enemy", "Pyro Outlaw", "Salamanders"). The 18 with their sources: "Faction names" below.

## Layout

One column in every frame but the cards' two-to-a-row in L-off (a container query on the view region, 1500 px, as
PICKS.md). Top to bottom:

**In a ship, a contract held** (`s1`, `s2`, `s5`, `s7`): head (built) · the main row (built `act__main combat__lead`,
1.25fr / 1fr): left the contract column (`.combat__col`: the built `contract--normal` card; the band would follow it, and in a ship it
is always absent), right the
side column (`.act__ref frame`: the records pane, then the built law pane with the new crime line) · the tally (built,
`tally--minor`) with the new `tally__x` rows under its figures: FIT (`ship.fit`'s three words joined by " · ", then
`from`, muted) and RECENT (up to three `tally.recent` rows: `what` in `--c-text`, or `--c-bad` when its `tone` is
"bad", then `ship`, then `text` as a date) · the controls (built).

**On foot, a contract shown** (`f1` to `f5`, governed by "in a seat": U69): head · the built `act__main--foot`: the
contract column (the built `contract--full` card, the band) · the ref row (built auto-fit): the records pane (two
columns wide), Health, Your ship, Law (built).

**No contract, families picked** (`s3`, `f4`): head · the cards (`.fams`, a framed `act__hero`) above the tally in its
minor form, as a contract stands above it (VW-8) · the controls; on foot the ref row instead of tally and controls.
*Mine:* the cards come first; the built view put the tally first without a contract, and still does with nothing
picked (`s4`).

**No contract, nothing picked** (`s4`): the built view, the tally as hero, and the one quiet way to the table (U93): the
head's tool `.pbtn--sm.pbtn--quiet` "Contract table" (`i-find`), where Mining's "Ores" stands.

**The contract table** (`t1` to `t8`): the ore table's component as a layer over the view region (U93), `.otab
.otab--fam`. Line 1 by width: below 1040 px tick, Giver, Shape, Setting, Contracts, Pay; from 1040 px also Rank; from 1700
px also Law, Marked, Rep. On-foot rows: the site lines on a line of their own (`.crow__site`: the cell's `text`,
`own_text` and the row's `harm`, each whole, wrapping, never cut to one line) right under line 1: what this user picks
by. Then the labelled second line (Solo with the group mark, toned on an on-foot row and plain on a ship row, then Rank, Law, Marked, Rep as width allows, Blueprints,
Systems; wrapping). A ticked row adds "Up to" with the tier choice: the built `.seg` (the quality steps' control) with
"Any · 76" and one button per tier word with its count, and the group mark on a tier whose `group` is "all" or "some".
The top: Contracts (`i-flag`), "80 families in this build's table", "est.: SCMDB, Dec 5" once (`.asof`). The bar, two rows in every
frame (a break, `.otab__brk`, after the second group): view and setting, then Back at the row's right end; then law,
system (built `.seg`), Solo (a checkbox in a `.seg`), the count (at the right) and the send button. Back stays in the bar
as PICKS.md S2 has it (U93), moved from the bar's end to the end of its first row: last in the bar it wraps the bar to a
third row in portrait (about 52 px, half a table row). New: only that place in the bar. A ticked row with no tier choice made is ticked on "Any". It opens on the view
filter Combat, Solo on, sorted by Giver (`aria-sort`), the ticked rows first, group content last.

## Each element

| Element | Shows | States drawn |
| --- | --- | --- |
| `.cln` (new) | one line: an icon, an optional caption (`.cln__k`, cap style: "Site", "Site's people", "Can be at"), an optional group name (`.cln__n`, "Target:"), the text, `clamp2` with the whole in `title` | untoned (no bar, icon `--c-text-3`, text `--c-text-2`); toned "warn" (the built `.act__note` look: `--c-pane` fill, 4 px `--c-warn` bar, the warn icon, text `--c-text` 500); "bad" (bar and icon `--c-bad`); "?" is untoned, but for an on-foot contract's Site line |
| `.cwarn` (new) | the toned lines, at `--t-m` | absent with none (every ship contract: `s1`, `s2`; on foot `f3-partly`, `f3-open`); 1 line, "SITE ?" (`f2`, `f3`); 6 lines (`f1`, `f5`), two to a row in portrait, flowing in landscape |
| `.cbr` (new) | `brief.caption`; on foot the untoned site lines (Site, Site's people, Can be at); untoned `marks` and `harm`; `expect`; "+N more" (`expect_more` plus the fit's) | 5 lines (`s1`); 13 lines and "+12 more", the plain "Not soloable" first (`s2`); "Site's people ?" (`f2`); "In the open" (`f3-open`); "Partly indoors" (`f3-partly`); absent with `brief` null (`s5`) |
| `tally__x` (new) | FIT and RECENT rows | full (`s1`, `s2`, "Lost" in `--c-bad`); "turrets only" (`s8-liberator`); no fit: no FIT row (`s8-nofit`); "1x S0" (`s8-ground`); downed: no ship column, no FIT (`s7`) |
| `.law__crime` (new) | "CRIME" Homicide · Felony · 4:44 PM | `s2`; "Trespassing (Second Degree)" · "Misdemeanor" (`f5`); absent with `crime` null |
| `.fams` / `.fam` (new, on `.ore`'s head and `.ofacts`) | head: giver (`ore__name`), `up_to` as the tracker's tag, shape · setting · law · N contracts; the card's lines (`group_text`, site `text`, `own_text`, `harm`, each toned by its own key); facts NEEDS, SOLO, RISK, PAY / REP, BLUEPRINTS, MARKED, FACES (`encounter`) / SYSTEMS, OFFERED | the longest of every key (`s3` card 1); all "?" (`s3` card 3); on foot with both site lines toned, one toned and one "?", untoned "Site: ? (18 sites)" (`f4`) |
| `.fams__top` | "Picked contract families"; "est.: SCMDB, Dec 5" (`after_est_from`) once at the right | absent source when null |
| the table's row (`.orow` in `.otab--fam`) | as Layout | T1 to T8; the group mark toned on an on-foot row (`t5`), plain on a ship row (`t2`, `t4`); T3 drawn scrolled to the refused row (the four ticked rows above it out of sight, counted in "6 of 6 picked"): at the opening order the six ticked rows, each with its tier choice, fill the layer |

## The order of giving way (`data-cut`, the highest first; a kind leaves every card at once)

In a ship with a contract: the controls' type steps (8) · a control past the sixth (7) · the partial-pay line (6.6) ·
`expect` lines past the third, the last first, counted on "+N more" (6.5) · FIT (6.4) · RECENT rows, the oldest first
(6.3) · the tally and the law pane (4, built) · the controls (3, built) · the records pane (2.7) · the contract's one-line
brief (2.5, built) · the objective rows other than the current (2, built). Never: the head, the current objective, the
band (on foot; in a ship it is absent). Downed: the tally 3 (built). Q2's option B, not chosen, put the records pane at 4
and the tally at 2.8.
On foot: the same lines and the records pane (2.7) after the law pane (4); Health and Your ship are never dropped (built).
With cards: the controls' steps (8), a control past the sixth (7), then the card kinds: OFFERED 6.9, BLUEPRINTS 6.8, REP
6.7, SYSTEMS 6.6, RISK 6.5, FACES 6.4, MARKED 6.3, SOLO 6.2, NEEDS 6.1, PAY 6.0; then the untoned card lines (harm 5.3,
own 5.4, site and group 5.5); the tally (4); the controls (3); the cards after the first, the last first, counted (2.9).
Never: a toned line of a drawn card, the first card's head.

**The same fact twice (F1, S2).** The block's one line (TR1's brief) says "Not soloable" and "At 34% left"; on foot the
band says them again as lines of their own, and in a ship the records pane says "Not soloable" again, plain, as its first
line. When room is short the block's line goes at 2.5 and the band stays, so from the
tightest frame the pair reads as the band alone; with room, both show (F1, captures `f1_*`). In S2 the block's line is
long and its ellipsis comes before "Not soloable" in P-on and P-on with the bar, so there the records pane alone says it; in P-off
both show [seen, revision 1]. On foot the block's line is made from the same data as Combat's lines (U85): no "Not
soloable" without `group`, the marks word from `marks` (F2, F3, `f3-partly` have neither); in a ship S2's block has no
marks word, since the block has none for "not marked from the start" [verify, TR1].

## "?" and absent

"?" has a fixed place: the on-foot site's Site and Site's people lines (captioned, so "?" never stands alone), the
people count ("? people: Example Gang", the model's words), a card's figures (SOLO, RISK, REP, PAY, MARKED "?"), the
table's site cell ("Site: ?"). "?" is never toned, but for one line: an on-foot contract's Site line, toned "warn" by its
`where_tone` and drawn in the band (the user's choice, Dec 8). Absent: `brief` null (no band, no records pane: `s5`); `marks` null;
`harm` empty; a card's `group_text`, `own_text`, `harm` when null; `ship.fit` null (no FIT row); `law.crime` null;
`after_est_from` null (no source).

## Rules a build could get wrong

- A line is toned exactly when its `tone` is "warn" (or "bad"), and never by its words; a toned line never gives way.
- The band's place depends on the key: a toned line goes in the band, the same kind untoned in the records pane.
- `expect` past what fits is counted into "+N more" with `expect_more`; a drawn line is whole up to two lines (`clamp2`).
- A kind of card line, and a card fact, leave every card at once; a toned card line stays.
- The side column takes one column away when every pane in it is gone (`combat.css`), not by a class.
- The table never clamps a site line to one line where it is the reason to pick (`own_text` takes two).
- "est." is the model's text; the source is drawn once per view (the contract block's, or `after_est_from`), once on the table.
- Two cards to a row from a view region of 1500 px (a container query), never the window.
- The band's two layouts are by its own region's content width (1000 px two to a row, 1050 px flowing), never the window.
- The records pane is held while it holds a toned line (option B) or, on foot, an untoned site line (`.cln--site`); its
  other lines then give way one by one at 2.7, the last first, counted on "+N more".
- No text in the view is as large as the current objective (PG-15): the tally's figures and ship name, the contract
  title, Health and Your ship drop to the largest type token below the objective's size (the mockup's `type.js`,
  `capBelow`, after the text fit and again after the leads grow back).
- A card's "est.: SCMDB, Dec 5" shows only while an "est." figure is in sight (`[data-est]` on the PAY fact); a card whose
  facts are all "?" carries one held line in the neutral tone, "?: solo, risk, rep, pay, marked", so it never reads as
  all clear.
- The bare captures (`f1-bare`, `f2-bare`) are in PICKS.md's bare regions, 1080 x 1103 and 1583 (with the bar 1017 and 1497).
- "Partly indoors" is never toned: its `where_tone` is null (a contract), and a card's `site_tone` comes from its indoor
  sites alone ("Indoors at 5, partly indoors at 9" is toned for the 5); nothing in the page matches the word.
- An on-foot contract's Site line reading "?" is toned by `where_tone` "warn" and stands in the band; "Site's people ?"
  is not toned and stays in the records pane, held. The page tones neither by the "?".
- In a ship nothing is toned: the band is absent and "Not soloable" is the records pane's first line, plain. The table's
  group mark is plain on a ship family's row and toned on an on-foot family's, by the row's `setting`.
- A faction is drawn by the game's name ("Faction names"), and a list of factions is sorted A to Z by that name.
- The table's bar breaks after the setting group in every frame; Back ends the bar's first row.

## New to the system, and reused

New: `.cln` and `.cwarn` (a line of facts and the caution band: the built `.act__note` look, no new color), `.cbr` (a
`.ref` pane), `.combat__col`, `tally__x` (the tally's second row, `.ofact` rows), `.law__crime`, `.fams` / `.fam` (on
`.ore`, `.ore__head`, `.ofacts`), `.otab--fam` with `.crow__*`, `.crow__mark` and its plain form `.crow__mark--plain` (`--c-text-2`, a `--c-text-3` dot). No new color, type size, line width or
kind of container (the band is a list in the card's column; `.otab__brk` is a zero-height break in the table's bar). Reused: `.contract`, `.act__main`, `.act__ref`, `.ref`,
`.law`, `.mark`, `.tally`, `.fig`, `.ofact`, `.ctl`, `.trk__tag`, `.asof`, `.fdate`, `.otab`, `.orow`, `.colh`, `.tick`,
`.seg`, `.layer`, `.vfail`, `.pbtn`. "Picked" with the CONTRACTS group (TRACKER.md `c-full`) and the tracker's empty
state (`a1-empty`) stand as drawn there.

## Model keys the design needs that "The model" lacks

The user's choices change `COMBAT_WARN` (CB1's brief, U87), each one row:

- `group`: `("foot",)`, was `None` ("Not soloable" toned on foot only).
- `card.group`: `("foot",)`, was `None` (my reading: a ship family's card as a ship contract).
- `site.where`: "warn" on foot when the lookup's `where` is "indoors" **or unknown** (the line reads "?"): the one "?"
  that is toned. `site.own` unchanged: a "?" there is never toned.
- "Partly indoors" (`where` "mixed", the MIX stage's word, T474): never toned (`WHERE_WARN` and `CARD_PARTLY_WARN`
  leave "mixed" out, T468's MIX brief); a card's `site_tone` from `indoors` "all" or "some" alone.

Beside those: the faction names, a hand table of 18 words in one function (U86's fix; "Faction names"). The table's
group mark takes its tone from the row's `setting` (the page reads it; the catalog's row has no tone key). The site
lines are drawn untoned in the table for the same reason; if the user wants them toned there as on a card, the catalog
needs the card's tone keys (or the page reads the flags). The third `site.where` word and the card's and the table's
words for "Partly indoors" are MIX's (drawn here with stand-in wording).

## Faction names [game, global.ini of build 4.10.201.48085, read Dec 8 through `tools/gamedata.load_game_data`]

The 18 `AI/Faction/<tag>` words of this build's encounters, and the name each line draws. The encounter tags name no
Faction record by themselves (U86), so each name is the `global.ini` text whose key names the same faction; a match by
key is an inference where marked. A name the game has none for keeps U86's tag words. A to Z order is by the drawn name.

| Tag | Drawn | Source (`global.ini` key) | Changed |
| --- | --- | --- | --- |
| Advocacy | Advocacy | `factions_advocacy_displayname`, `vehicle_factionadvocacy` | no |
| AssociatedScienceandDevelopment | ASD | `factions_asd_displayname` ("ASD"; the long form is only in a placeholder, "PH Associated Science and Development", and a copyright line) | yes |
| CitizensForProsperity | Citizens For Prosperity | `citizensforpyro_repui_name` | no |
| Civilians | Civilians | `vehicle_factioncivilians` | no |
| ContestedZone | Contested Zone | `contestedzone` | no |
| Criminal | Criminal | `vehicle_factioncriminal` | no |
| FrontierFighters | Frontier Fighters | `ff_phase1_a_from` and the other `ff_*_from` keys | no |
| HeadHunters | Headhunters | `headhunters_repui_name` (also the jurisdiction's name in `reference/law.json`) | yes |
| Kaboos_Enemy | Kaboos Enemy | none: no faction text (the `kaboos_*` keys are a place's) | no, the tag words |
| Ninetails | Nine Tails | `factions_ninetail_displayname`, `ninetails_repui_name` | yes |
| PeopleAlliance | People's Alliance | `peoplesalliance_repui_name` (the tag lacks the s: the same faction [verify]) | yes |
| Pirates | Pirates | `vehicle_factionpirates` | no |
| PrivateSecurity | Private Security | `vehicle_factionprivate_security` (`privatesecurity_repui_name` says "Security") | no |
| PyroOutlaw | Pyro Outlaw | none (`outlaw_repui_name` "Outlaws" is another key) | no, the tag words |
| Salamanders | Salamanders | none of that name; `factions_clawsalamander_displayname` "Claw Salamanders" is likely the same gang [verify] | no, the tag words |
| UEE_Navy | UEE Navy | `factions_navy_displayname`, `pu_uee_navy_repui_name` | no |
| Vanduul | Vanduul | `vanduul_repui_name` | no |
| XenoThreat | XenoThreat | `factions_xenothreat_displayname`, `xenothreat_repui_name` | yes |

The mockup draws "XenoThreat" (`s2`'s first group, `s3`'s first card), "Nine Tails" and "Headhunters" (`s2`), and
"People's Alliance" (`f5`'s people line, which draws three of the longest names to show the
longest line). For CB1: a hand table of these 18 words in one function (U86's
"fix"), read from `global.ini` or written once with this table's sources.

## Turned down

- **Q1 B**, the toned lines in place inside the records pane (`f1-q1b`, `s2-q1b` in the mockup): it runs over by 72 px
  in L-on with the bar (5 of F1's 6 cautions in sight) and by 11 px in L-off with the bar; the band never does.
- **Q2 B**, the tally with its last rows right after the contract row, the records after it and giving way first
  (`s1-q2b`, `s2-q2b`): it draws none of S2's 13 records lines in any frame, A 6 to 9.
- **"Not soloable" toned in a ship**, **"Partly indoors" toned**, **the neutral Site "?"** (the lead's calls) and
  **U86's split faction words** (its rule): changed by the user (Decisions).

## This folder

- `COMBAT.md`, this file.
- `combat.css`: what is new to the stylesheet, against the built tokens (the chosen options only).
- `fit.js`: the mockup's stand-in for app.js `fit()` (`data-cut` levels, "+N more" with `data-base` and `data-word`).
  Not the page's code.
- `type.js`: the mockup's stand-in for the lead fit (TYPE.md), with `capBelow`: a text as large as the current
  objective drops to the type token below it (PG-15). Not the page's code.
- `captures/`, from the mockup, in a seat with the terminal band on (P-on), unless named; `_bar` adds the hand-pick
  bar, the tightest region. In a ship: `s1` (a bounty, usual lengths; and `_bar`), `s2` (the fullest: the plain "Not
  soloable" first in the records pane, no band; and `_bar`), `s3` (families picked, the cards), `s4` (nothing picked:
  the quiet way to the table), `s5` (a contract the tables do not know), `s7` (downed), `s8-liberator` (the fit's
  "turrets only"). On foot: `f1` (six cautions in the band; and `_bar`), `f2` (nothing known: the toned Site "?" in the
  band, the neutral "Site's people ?" in the records pane; and `_bar`), `f3` (only enemies, marked from the start; the
  toned Site "?"), `f3-open` (in the open: nothing toned), `f3-partly` ("Partly indoors", plain: nothing toned), `f4`
  (on-foot cards), `f4-partly` (a card toned for its indoor sites only, one plain), `f5` (the 300-character objective,
  Health, Your ship and a crime). The table: `t1` (as it opens), `t2` (two ticked, a tier choice open; the ship rows'
  plain group mark), `t3` (a seventh refused), `t5` (on-foot rows: the toned group mark, plain site cells), `t7` (a pick
  the table no longer has). Landscape: `f1_L-on_bar` (the band flowing in the tightest landscape), `f2_L-on_bar` (the
  toned Site "?" there), `s2_L-off` (Q2 A in landscape), `t2_L-off` (the table's widest columns). Every other screen and
  frame (`s6`, `s8-nofit`, `s8-ground`, `f1-bare`, `f2-bare`, `t4`, `t6-*`, `t8`, and the options not chosen) is in the
  git-ignored mockup.

## Not proven

Drawn, not built; nothing seen on the real panel or touched by a pointer. The portrait regions are the mockup's with its
band padded by 52 px to PICKS.md's measured seat regions (1006 / 1486): the built band's two rows were not reproduced.
The longest real group names are drawn as ruling U86 words them, the factions by the game's names; "People's Alliance"
and the kept "Salamanders" rest on a match by key [verify]. "Partly indoors" on a card and in the table uses stand-in
wording (MIX's). That the table's group mark is plain on a ship row, and that a ship family's card group line is plain, is
my reading of the user's choice.

## Decisions

| Question | Recommendation (mine first) | Other option and its cost | The user's answer |
| --- | --- | --- | --- |
| Q1. On foot, where the "warn" lines sit | A: one band under the contract | B: toned in place in the records pane; reads later, below the card; runs over in L-on and L-off with the bar | **A** (Dec 8) |
| Q2. In a ship, P-on, what follows the objective | A: the `expect` lines (beside it), the tally after | B: the tally with its last rows first; loses the groups first | **A** (Dec 8) |
| "Not soloable" in a ship (the lead's ruling, shown for the user to overrule) | toned in a ship as on foot (S2's band) | plain in a ship: the records pane's first line, giving way with it | **Plain in a ship, toned on foot** (Dec 8). Changed: S2's band gone, its records pane leads with the plain line; a ship card's group line and (my reading) a ship row's group mark plain |
| "Partly indoors" on an on-foot contract (the lead's ruling, shown for the user to overrule) | toned like "Indoors": in the band (`f3-partly`), and on a card by `site_tone` (`f4-partly`) | untoned: a plain "Site" line in the records pane; the band holds only the fully indoor case | **Plain everywhere** (Dec 8). Changed: `f3-partly` has no toned line, its Site line in the records pane, held; on a card toned only for indoor sites; the table as before |
| On foot the site line never gives way, toned or "?" (the lead's ruling, for the user to see) | held: the records pane stays while it holds an untoned site line, its other lines giving way one by one, counted; the neutral `.cln--site` look | the pane gives way whole and a "?" vanishes, which reads as all clear | **The Site "?" louder** (Dec 8): toned "warn" in the band (`f2`, `f3`); "Site's people ?" stays neutral; neither gives way (the lead's ruling stands) |
| Faction names | U86's tag words ("Xeno Threat") | the game's names, a hand table of 18 | **The game's names where it has them** (Dec 8); the tag words for the three it has none for |
| The cards above the tally (mine) | above, the tally minor | tally first as built; the cards lose about 150 px in P-on | stands (not asked) |
| The quiet way in only in S4 (U93) | as ruled; Mining shows "Ores" with picks too, a suggestion | the head's tool also in S3 | stands (not asked) |
| The band in landscape (mine) | flowing, short lines sharing a row, 4 px apart | two to a row as in portrait: F5 runs over in L-on and L-off with the bar | stands (not asked) |
| The table's bar (mine) | two rows, Back in the bar at the end of the first row (U93 keeps Back in the bar) | Back last in the bar: three rows in portrait, about 52 px fewer for rows | stands (not asked) |
| The table's group mark on a ship row (mine, T479, from the "Not soloable" answer) | plain (`.crow__mark--plain`) | toned on every row as drawn before | open to the lead |

## Measured [seen, the mockup, Dec 8, after the user's choices (T479)]

- **Smallest text:** 18 px in every screen and frame outside the controls block (whose PG-14 steps go to 12 px).
- **Painted past its box:** nothing, at the longest values (`s2`, `f5`, `s3`, `t2`, `t5`). No view runs over (the most:
  1 px of rounding in `s5` with the bar, which the fit does not count as over).
- **S1 and F1 show the objective and every "warn" line in all eight cases** (four frames, bar off and on), and F1 bare
  too. `f5` (the 300-character objective with Health, Your ship and a crime) fits in all eight. No text is as large as
  the current objective (PG-15). The only screen that loses a warn line is Q1's option B, not chosen (`f1-q1b`: 5 of 6 in
  sight in L-on with the bar, over by 72 px; over by 11 px in L-off with the bar).
- **Tones** (the table below, from the capture run; a line is toned exactly when its `data-tone` is "warn": 0 mismatches
  in 272 captures): no ship screen has a toned line (`s1` to `s8`: "Not soloable" is the records pane's first line in
  `s2`, plain, drawn in all eight frames, and the ship cards' group lines in `s3` are plain); the Site "?" is toned and
  drawn in all 8 frames of `f2`, `f3` and `f2-bare`, and no other "?" is toned; "Partly indoors" is toned nowhere
  (`f3-partly` has no toned line; in `f4-partly` the one toned site line is toned for its 5 indoor sites, "Indoors at
  5, partly indoors at 9 of 37 sites", and "Partly indoors at 2 of 2 sites" is plain; the table's site cells are plain);
  F1 6 toned, F3 1 (the Site "?"). The table's group mark: toned on no ship row in any table screen, on `t5`'s on-foot
  row; `t2`'s ship rows draw 5 plain marks (the row's and four tiers', counted in the HTML).
- **`expect` in S2:** 6 to 9 of its 13 records lines drawn in every frame (the plain "Not soloable", the `marks` and
  `harm` lines, then `expect`), the rest counted on "+N more" ("+19 more" in P-on, the model's 12 among them).
- **Table rows in sight** (whole rows): P-on 4 to 6, P-on with the bar 3 to 5, P-off 8 to 10, P-off with the bar 7 to
  9, L-on 3 to 4, L-on with the bar 2 to 3, L-off 4 to 6, L-off with the bar 3 to 4 (the second line kept at every
  width; the ore table's wide rule that hides line 2 is overridden for `.otab--fam` only, U93).
- How many `expect` lines, cards and table rows each frame draws: the measured table below.

### Tones, per screen (the options not chosen left out)

| Screen | Toned lines (P-on, in order) | Toned drawn, fewest of the 8 frames | Site "?" toned and drawn | A ship's "Not soloable" toned | "Partly indoors" toned | Table marks toned: ship rows / on-foot rows |
| --- | --- | --- | --- | --- | --- | --- |
| s1 | none | 0 of 0 | - | 0 | 0 | - |
| s2 | none | 0 of 0 | - | 0 | 0 | - |
| s3 | none | 0 of 0 | - | 0 | 0 | - |
| s4 | none | 0 of 0 | - | 0 | 0 | - |
| s5 | none | 0 of 0 | - | 0 | 0 | - |
| s6 | none | 0 of 0 | - | 0 | 0 | - |
| s7 | none | 0 of 0 | - | 0 | 0 | - |
| s8-liberator | none | 0 of 0 | - | 0 | 0 | - |
| s8-nofit | none | 0 of 0 | - | 0 | 0 | - |
| s8-ground | none | 0 of 0 | - | 0 | 0 | - |
| f1 | Not soloable; Site Indoors; The site's own people are not hostile by default; Enemies are marked when 34% are left; Allies at the site: do not harm; Civilians at the site: do not harm | 6 of 6 | - | 0 | 0 | - |
| f2 | Site ? | 1 of 1 | 8 of 8 frames | 0 | 0 | - |
| f3 | Site ? | 1 of 1 | 8 of 8 frames | 0 | 0 | - |
| f3-open | none | 0 of 0 | - | 0 | 0 | - |
| f4 | 5 of 41 not soloable; Indoors at 5 of 37 sites; The site's own people are not hostile by default at 22 of 37; Allies: do not harm on some; Indoors at 3 of 3 sites | 5 of 5 | - | 0 | 0 | - |
| f3-partly | none | 0 of 0 | - | 0 | 0 | - |
| f4-partly | 5 of 41 not soloable; Indoors at 5, partly indoors at 9 of 37 sites; The site's own people are not hostile by default at 22 of 37; Allies: do not harm on some | 4 of 4 | - | 0 | 0 | - |
| f5 | Not soloable; Site Indoors; The site's own people are not hostile by default; Enemies are marked when 34% are left; Allies at the site: do not harm; Civilians at the site: do not harm | 6 of 6 | - | 0 | 0 | - |
| f1-bare | Not soloable; Site Indoors; The site's own people are not hostile by default; Enemies are marked when 34% are left; Allies at the site: do not harm; Civilians at the site: do not harm | 6 of 6 | - | 0 | 0 | - |
| f2-bare | Site ? | 1 of 1 | 8 of 8 frames | 0 | 0 | - |
| t1 | none | 0 of 0 | - | 0 | 0 | 0 / 0 |
| t2 | none | 0 of 0 | - | 0 | 0 | 0 / 0 |
| t3 | none | 0 of 0 | - | 0 | 0 | 0 / 0 |
| t4 | none | 0 of 0 | - | 0 | 0 | 0 / 0 |
| t5 | none | 0 of 0 | - | 0 | 0 | 0 / 1 |
| t6-loading | none | 0 of 0 | - | 0 | 0 | - |
| t6-missing | none | 0 of 0 | - | 0 | 0 | - |
| t6-build | none | 0 of 0 | - | 0 | 0 | - |
| t7 | none | 0 of 0 | - | 0 | 0 | 0 / 0 |
| t8 | none | 0 of 0 | - | 0 | 0 | 0 / 0 |

## Captures and measurements

Every screen in P-on, P-off, L-on, L-off, bar off and on: `captures/<id>_<frame>[_bar].png` in the mockup (those filed here: "This folder"); `f1-bare`,
`f2-bare` in the bare region; `f3-partly` and `f4-partly` ("Partly indoors"). Made and measured by
`.claude/scbot/notes/CB-D/cap.py` with `measure.js`; the tables by `summ.py` (T479: the tones table, the Site "?" check,
and the checks of a ship's "Not soloable", "Partly indoors" and the table's mark). The measured table follows (written
by the capture run, 30 screens, 240 captures, the options not chosen left out, Dec 8, after the user's choices).

| Screen | Frame | Region | Smallest text | Painted past | Warn drawn / sent | Expect drawn / sent | Cards | Table rows in sight | Objective (px, lines) | Gave way |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| s1 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | - |
| s1 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | ctl__item, ctl__item, ofact; step 14 |
| s1 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 72, 3 | ctl__item, ctl__item; step 14 |
| s1 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 3 / 5 | 0 / 0 | - | 72, 3 | ctl__item, ctl__item, cln, cln, ofact; step 12 |
| s1 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | hero |
| s1 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | hero; step 16 |
| s1 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | ofact, ofact, ofact; step 14 |
| s1 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | hero |
| s2 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 6 / 13 | 0 / 0 | - | 32, 4 | ctl__item, ctl__item, cln, cln, cln, cln, cln, cln, cln; step 12 |
| s2 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 6 / 13 | 0 / 0 | - | 32, 4 | ctl__item, ctl__item, cln, cln, cln, cln, cln, cln, cln, ofact, ofact,; step 12 |
| s2 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 8 / 13 | 0 / 0 | - | 38, 4 | cln, cln, cln, cln, cln, hero; step 12 |
| s2 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 6 / 13 | 0 / 0 | - | 38, 4 | ctl__item, ctl__item, cln, cln, cln, cln, cln, cln, cln, hero; step 14 |
| s2 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 7 / 13 | 0 / 0 | - | 32, 4 | cln, cln, cln, cln, cln, cln, hero; step 14 |
| s2 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 6 / 13 | 0 / 0 | - | 32, 4 | ctl__item, ctl__item, cln, cln, cln, cln, cln, cln, cln, hero; step 14 |
| s2 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 9 / 13 | 0 / 0 | - | 32, 4 | ctl__item, ctl__item, cln, cln, cln, cln, hero; step 14 |
| s2 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 6 / 13 | 0 / 0 | - | 32, 4 | cln, cln, cln, cln, cln, cln, cln, hero; step 14 |
| s3 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | ctl__item, ctl__item, offered, blueprints, rep, systems, risk, ofact, ; step 12 |
| s3 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, ofact, encounter, ofact, mark; step 12 |
| s3 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | ctl__item, ctl__item, offered, blueprints, rep, systems, risk; step 14 |
| s3 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, ofact, ofact, ofact; step 14 |
| s3 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | ctl__item, ctl__item, offered, blueprints, rep, systems, risk, ofact, ; step 12 |
| s3 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs; step 14 |
| s3 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | ctl__item, ctl__item, offered, blueprints, rep, systems, risk, ofact, ; step 14 |
| s3 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 3 / 3 | - | - | ctl__item, ctl__item, offered, blueprints, rep, systems, risk, ofact, ; step 14 |
| s4 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s4 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s5 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 44, 3 | - |
| s5 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 44, 3 | ctl__item, ctl__item, ofact; step 14 |
| s5 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 72, 3 | - |
| s5 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 72, 3 | - |
| s5 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 44, 3 | hero |
| s5 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 44, 3 | hero; step 16 |
| s5 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 60, 3 | ofact, ofact, ofact; step 14 |
| s5 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | 60, 3 | hero |
| s6 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s6 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s7 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | - |
| s7 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | - |
| s7 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 72, 3 | - |
| s7 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 72, 3 | - |
| s7 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | - |
| s7 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 44, 3 | ofact, ofact |
| s7 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | - |
| s7 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | ofact |
| s8-liberator | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-liberator | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-nofit | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| s8-ground | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| f1 | P-on | 1080x1006 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f1 | P-on bar | 1080x920 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | ref law |
| f1 | P-off | 1080x1486 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 112, 3 | - |
| f1 | P-off bar | 1080x1400 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 112, 3 | - |
| f1 | L-on | 1140x838 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 60, 3 | ref law, ref cbr |
| f1 | L-on bar | 1140x752 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 60, 3 | ref law, ref cbr |
| f1 | L-off | 1920x838 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f1 | L-off bar | 1920x752 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | ref law |
| f2 | P-on | 1080x1006 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2 | P-on bar | 1080x920 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2 | P-off | 1080x1486 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 112, 3 | - |
| f2 | P-off bar | 1080x1400 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 112, 3 | - |
| f2 | L-on | 1140x838 | 18 | 0 | 1 / 1 | 1 / 3 | 0 / 0 | - | 60, 3 | cln, cln |
| f2 | L-on bar | 1140x752 | 18 | 0 | 1 / 1 | 1 / 3 | 0 / 0 | - | 60, 3 | ref law, cln, cln, contract__brief clamp1, obj obj--later |
| f2 | L-off | 1920x838 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2 | L-off bar | 1920x752 | 18 | 0 | 1 / 1 | 1 / 3 | 0 / 0 | - | 60, 3 | ref law, cln, cln |
| f3 | P-on | 1080x1006 | 18 | 0 | 1 / 1 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3 | P-on bar | 1080x920 | 18 | 0 | 1 / 1 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3 | P-off | 1080x1486 | 18 | 0 | 1 / 1 | 4 / 4 | 0 / 0 | - | 112, 3 | - |
| f3 | P-off bar | 1080x1400 | 18 | 0 | 1 / 1 | 4 / 4 | 0 / 0 | - | 112, 3 | - |
| f3 | L-on | 1140x838 | 18 | 0 | 1 / 1 | 1 / 4 | 0 / 0 | - | 60, 3 | cln, cln, cln |
| f3 | L-on bar | 1140x752 | 18 | 0 | 1 / 1 | 1 / 4 | 0 / 0 | - | 60, 3 | ref law, cln, cln, cln, contract__brief clamp1, obj obj--later |
| f3 | L-off | 1920x838 | 18 | 0 | 1 / 1 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3 | L-off bar | 1920x752 | 18 | 0 | 1 / 1 | 1 / 4 | 0 / 0 | - | 60, 3 | ref law, cln, cln, cln |
| f3-open | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3-open | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3-open | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 4 / 4 | 0 / 0 | - | 112, 3 | - |
| f3-open | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 4 / 4 | 0 / 0 | - | 112, 3 | - |
| f3-open | L-on | 1140x838 | 18 | 0 | 0 / 0 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3-open | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 2 / 4 | 0 / 0 | - | 60, 3 | cln, cln, contract__brief clamp1, obj obj--later |
| f3-open | L-off | 1920x838 | 18 | 0 | 0 / 0 | 4 / 4 | 0 / 0 | - | 60, 3 | - |
| f3-open | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 2 / 4 | 0 / 0 | - | 60, 3 | cln, cln |
| f4 | P-on | 1080x1006 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4 | P-on bar | 1080x920 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4 | P-off | 1080x1486 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems |
| f4 | P-off bar | 1080x1400 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk |
| f4 | L-on | 1140x838 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4 | L-on bar | 1140x752 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4 | L-off | 1920x838 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4 | L-off bar | 1920x752 | 18 | 0 | 5 / 5 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f3-partly | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | - |
| f3-partly | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | - |
| f3-partly | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 112, 3 | - |
| f3-partly | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 112, 3 | - |
| f3-partly | L-on | 1140x838 | 18 | 0 | 0 / 0 | 3 / 5 | 0 / 0 | - | 60, 3 | cln, cln |
| f3-partly | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 2 / 5 | 0 / 0 | - | 60, 3 | cln, cln, cln, contract__brief clamp1, obj obj--later |
| f3-partly | L-off | 1920x838 | 18 | 0 | 0 / 0 | 5 / 5 | 0 / 0 | - | 60, 3 | - |
| f3-partly | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 2 / 5 | 0 / 0 | - | 60, 3 | cln, cln, cln |
| f4-partly | P-on | 1080x1006 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4-partly | P-on bar | 1080x920 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4-partly | P-off | 1080x1486 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems |
| f4-partly | P-off bar | 1080x1400 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk |
| f4-partly | L-on | 1140x838 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4-partly | L-on bar | 1140x752 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4-partly | L-off | 1920x838 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f4-partly | L-off bar | 1920x752 | 18 | 0 | 4 / 4 | 0 / 0 | 3 / 3 | - | - | offered, blueprints, rep, systems, risk, encounter, marks, solo, needs |
| f5 | P-on | 1080x1006 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 32, 4 | ref cbr |
| f5 | P-on bar | 1080x920 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 32, 4 | ref law, ref cbr |
| f5 | P-off | 1080x1486 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 38, 4 | - |
| f5 | P-off bar | 1080x1400 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 38, 4 | - |
| f5 | L-on | 1140x838 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 32, 4 | ref law, ref cbr |
| f5 | L-on bar | 1140x752 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 32, 4 | ref law, ref cbr, contract__brief clamp1, obj obj--later, obj obj--don |
| f5 | L-off | 1920x838 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 32, 3 | ref law |
| f5 | L-off bar | 1920x752 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 32, 3 | ref law, contract__brief clamp1 |
| f1-bare | P-on | 1080x1103 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f1-bare | P-on bar | 1080x1017 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f1-bare | P-off | 1080x1583 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 112, 3 | - |
| f1-bare | P-off bar | 1080x1497 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 112, 3 | - |
| f1-bare | L-on | 1140x891 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f1-bare | L-on bar | 1140x805 | 18 | 0 | 6 / 6 | 0 / 2 | 0 / 0 | - | 60, 3 | ref law, ref cbr |
| f1-bare | L-off | 1920x891 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f1-bare | L-off bar | 1920x805 | 18 | 0 | 6 / 6 | 2 / 2 | 0 / 0 | - | 60, 3 | - |
| f2-bare | P-on | 1080x1103 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2-bare | P-on bar | 1080x1017 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2-bare | P-off | 1080x1583 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 112, 3 | - |
| f2-bare | P-off bar | 1080x1497 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 112, 3 | - |
| f2-bare | L-on | 1140x891 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2-bare | L-on bar | 1140x805 | 18 | 0 | 1 / 1 | 1 / 3 | 0 / 0 | - | 60, 3 | ref law, cln, cln |
| f2-bare | L-off | 1920x891 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| f2-bare | L-off bar | 1920x805 | 18 | 0 | 1 / 1 | 3 / 3 | 0 / 0 | - | 60, 3 | - |
| t1 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 80 | - | - |
| t1 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 80 | - | - |
| t1 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 of 80 | - | - |
| t1 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 of 80 | - | - |
| t1 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 80 | - | - |
| t1 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 80 | - | - |
| t1 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 80 | - | - |
| t1 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 80 | - | - |
| t2 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 83 | - | - |
| t2 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 83 | - | - |
| t2 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 of 83 | - | - |
| t2 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 of 83 | - | - |
| t2 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 83 | - | - |
| t2 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 83 | - | - |
| t2 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 83 | - | - |
| t2 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 83 | - | - |
| t3 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 13 | - | - |
| t3 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 13 | - | - |
| t3 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 of 13 | - | - |
| t3 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 of 13 | - | - |
| t3 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 13 | - | - |
| t3 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 2 of 13 | - | - |
| t3 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 13 | - | - |
| t3 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 13 | - | - |
| t4 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 15 | - | - |
| t4 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 15 | - | - |
| t4 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 of 15 | - | - |
| t4 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 of 15 | - | - |
| t4 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 15 | - | - |
| t4 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 15 | - | - |
| t4 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 15 | - | - |
| t4 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 15 | - | - |
| t5 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 38 | - | - |
| t5 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 38 | - | - |
| t5 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 of 38 | - | - |
| t5 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 7 of 38 | - | - |
| t5 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 38 | - | - |
| t5 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 38 | - | - |
| t5 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 38 | - | - |
| t5 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 38 | - | - |
| t6-loading | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-loading | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-missing | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t6-build | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | - | - | - |
| t7 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 81 | - | - |
| t7 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 81 | - | - |
| t7 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 of 81 | - | - |
| t7 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 8 of 81 | - | - |
| t7 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 81 | - | - |
| t7 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 81 | - | - |
| t7 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 81 | - | - |
| t7 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 81 | - | - |
| t8 | P-on | 1080x1006 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 6 of 12 | - | - |
| t8 | P-on bar | 1080x920 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 5 of 12 | - | - |
| t8 | P-off | 1080x1486 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 10 of 12 | - | - |
| t8 | P-off bar | 1080x1400 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 9 of 12 | - | - |
| t8 | L-on | 1140x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 12 | - | - |
| t8 | L-on bar | 1140x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 3 of 12 | - | - |
| t8 | L-off | 1920x838 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 6 of 12 | - | - |
| t8 | L-off bar | 1920x752 | 18 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 4 of 12 | - | - |

## The markup combat.css expects

Cut from the mockup's screens (`data-tone` is the mockup's hook for the capture script, not a key the page needs; the
built parts around these are app.js's).

### the caution band, under the contract card (`f2`: the toned Site "?")

```html
<ul class="cwarn">
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">
<span class="cln__k">Site</span>?</span></li></ul>
```

### the caution band with six lines (`f1`)

```html
<ul class="cwarn">
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">Not soloable</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">
<span class="cln__k">Site</span>Indoors</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">The site&#x27;s own people are not hostile by default</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">Enemies are marked when 34% are left</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">Allies at the site: do not harm</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">Civilians at the site: do not harm</span></li></ul>
```

### the records pane in a ship (`s2`: the plain "Not soloable" first, then `marks`, `harm`, `expect`)

```html
<section class="ref cbr" data-cut="2.7">
<h2 class="cap">From the game&#x27;s records</h2>
<ul class="cbr__list">
<li class="cln" data-tone=""><svg class="i"><use href="#i-dot"/></svg>
<span class="cln__t clamp2">Not soloable</span></li>
<li class="cln" data-tone=""><svg class="i"><use href="#i-eye"/></svg>
<span class="cln__t clamp2">Targets are not marked from the start</span></li>
<li class="cln" data-tone=""><svg class="i"><use href="#i-x"/></svg>
<span class="cln__t clamp2">Allies at the site: do not harm</span></li>
<li class="cln" data-tone=""><svg class="i"><use href="#i-target"/></svg>
<span class="cln__t clamp2">3 waves</span></li>
<li class="cln" data-tone=""><svg class="i"><use href="#i-jump"/></svg>
<span class="cln__t clamp2">The target can escape</span></li>
<!-- ... the other lines, the same shape -->
<span class="cln__t clamp2"><b class="cln__n">Defend Location Wrapper Enemy Ships:</b> 12 to 18 ships, Citizens For Prosperity, Private Security, XenoThreat,...
<span class="cln__t clamp2"><b class="cln__n">Wave1:</b> 2 to 4 ships, Pirates, Very easy to Medium, pilot 40 to 60</span></li>
<span class="cln__t clamp2"><b class="cln__n">Escort Reinforcements Wave01:</b> 2 ships, UEE Navy, Medium</span></li>
<span class="cln__t clamp2"><b class="cln__n">Ace Pilot Ship:</b> 1 ship, Nine Tails, Hard, pilot 80</span></li>
<span class="cln__t clamp2"><b class="cln__n">Hijacked890J:</b> 1 ship, Kaboos Enemy</span></li>
<span class="cln__t clamp2"><b class="cln__n">Reinforcments:</b> 3 to 6 ships, Headhunters, Salamanders, Vanduul, Medium to Hard</span></li>
<span class="cln__t clamp2"><b class="cln__n">Freelancer - Target:</b> 1 ship, Criminal, Easy</span></li>
<span class="cln__t clamp2">Partial pay for partial work</span></li></ul>
<p class="more cbr__more" data-more="below" data-base="12" hidden></p></section>
```

### the records pane on foot (`f2`: the held "Site's people ?")

```html
<section class="ref cbr">
<h2 class="cap">From the game&#x27;s records</h2>
<ul class="cbr__list">
<li class="cln cln--site" data-tone=""><svg class="i"><use href="#i-walk"/></svg>
<span class="cln__t clamp2">
<span class="cln__k">Site&#x27;s people</span>?</span></li>
<li class="cln" data-cut="2.7" data-row="" data-tone=""><svg class="i"><use href="#i-pin"/></svg>
<span class="cln__t clamp2">
<span class="cln__k">Can be at</span>37 sites</span></li>
<li class="cln" data-cut="2.7" data-row="" data-tone=""><svg class="i"><use href="#i-walk"/></svg>
<span class="cln__t clamp2">? people: Example Gang</span></li></ul>
<p class="more cbr__more" data-more="below" data-base="0" hidden></p></section>
```

### the tally's FIT and RECENT rows (`s2`)

```html
<dl class="tally__x">
<div class="ofact" data-cut="6.4"><dt>Fit</dt><dd>
<span>2x S5, 2x S4, 4x S3 · 4 racks · 2x S2</span>
<span class="tally__from">stock, from the game's records</span></dd></div>
<div class="ofact" data-cut="6.3"><dt>Recent</dt><dd>
<span class="trec trec--bad" data-tone="bad"><b class="trec__w">Lost</b>
<span>Origin M80</span>
<span class="fdate">4:52 PM</span></span></dd></div>
<div class="ofact" data-cut="6.3"><dt></dt><dd>
<span class="trec" data-tone=""><b class="trec__w">Crippled</b>
<span>Drake Golem Teach&#x27;s Special</span>
<span class="fdate">12:41 PM</span></span></dd></div>
<div class="ofact" data-cut="6.3"><dt></dt><dd>
<span class="trec" data-tone=""><b class="trec__w">Destroyed</b>
<span>Anvil Arrow</span>
<span class="fdate">4:41 PM</span></span></dd></div></dl>
```

### a family card (`f4-partly`, the first: toned lines by their keys)

```html
<div class="ore fam">
<div class="ore__head">
<h2 class="ore__name clamp1">Example Security</h2>
<span class="trk__tag fam__up">up to Hard</span>
<p class="ore__tier clamp1">Eliminate all · On foot · Lawful · 41 contracts</p></div>
<ul class="fam__lines">
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">5 of 41 not soloable</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">Indoors at 5, partly indoors at 9 of 37 sites</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">The site&#x27;s own people are not hostile by default at 22 of 37 sites</span></li>
<li class="cln cln--warn" data-tone="warn"><svg class="i"><use href="#i-warn"/></svg>
<span class="cln__t clamp2">Allies: do not harm on some</span></li></ul>
<dl class="ofacts">
<div class="ofacts__col">
<div class="ofact" data-cut="6.1" data-group="needs"><dt>Needs</dt><dd>
<span class="clamp1">Needs Trainee</span></dd></div>
<div class="ofact" data-cut="6.2" data-group="solo"><dt>Solo</dt><dd>
<span class="clamp1">Manageable alone</span></dd></div>
<div class="ofact" data-cut="6.5" data-group="risk"><dt>Risk</dt><dd>
<span class="clamp1">Player could die</span></dd></div>
<div class="ofact" data-cut="6.0" data-group="pay" data-est=""><dt>Pay</dt><dd>
<span class="clamp1">est. 12,000 to 45,000 aUEC</span></dd></div></div>
<div class="ofacts__col">
<div class="ofact" data-cut="6.7" data-group="rep"><dt>Rep</dt><dd>
<span class="clamp1">+25 to +250</span></dd></div>
<div class="ofact" data-cut="6.8" data-group="blueprints"><dt>Blueprints</dt><dd>
<span class="clamp1">2 pools, 25 to 100%</span></dd></div>
<div class="ofact" data-cut="6.3" data-group="marks"><dt>Marked</dt><dd>
<span class="clamp1">At 34% left</span></dd></div>
<div class="ofact" data-cut="6.4" data-group="encounter"><dt>Faces</dt><dd>
<span class="clamp2">People: up to 18, Example Gang</span></dd></div></div>
<div class="ofacts__col ofacts__col--wide">
<div class="ofact" data-cut="6.6" data-group="systems"><dt>Systems</dt><dd>
<span class="clamp1">Nyx, Stanton</span></dd></div>
<div class="ofact" data-cut="6.9" data-group="offered"><dt>Offered</dt><dd>
<span class="clamp2">Nyx; Stanton 1 (Hurston)</span></dd></div></div></dl></div>
```

### the table's group mark: plain on a ship row (`t2`), toned on an on-foot row (`t5`)

```html
<span class="crow__mark crow__mark--plain"><svg class="i"><use href="#i-dot"/></svg>1,000 of 1,234 not soloable, 234 not rated</span>
<span class="crow__mark"><svg class="i"><use href="#i-warn"/></svg>5 of 41 not soloable</span>
```

### the law pane's crime line (`s2`)

```html
<p class="law__crime">
<span class="cap">Crime</span><b>Homicide</b>
<span>Felony</span>
<span class="fdate">4:44 PM</span></p>
```
