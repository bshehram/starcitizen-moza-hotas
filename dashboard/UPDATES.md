# Dashboard updates: every activity

The plan for what the side-screen dashboard still has to learn: hand choices, views, trackers, alerts
and timers for every activity in Star Citizen, not only mining, and a contract tracker. It is the
dashboard's work queue from 2026-12-05 on, the way [`BUILD-HISTORY.md`](BUILD-HISTORY.md) was for the
first build. What was decided before it is in [`DECISIONS.md`](DECISIONS.md); how the code works today
is in [`CLAUDE.md`](CLAUDE.md), and what the page is sent in [`STATE.md`](STATE.md).

*Written 2026-12-05 by an Architect (queue task T295) and revised the same day (T304) after a second
Architect's review, the user's answers and the reads the review asked for; §15 says what the review
changed. Nothing in it is built. Labels: `[game]` read
from the installed build's files (4.10.201.48085, Alpha 4.10.3); `[seen]` read on the user's PC on the
date given; `[ref]` a community source, named, second-hand until checked; `[verify]` reasoning or an
open point; `[user]` the user's word; `[5.0, provisional]` read from a test build or reported about
it, to be read again on LIVE. Every example is invented. "T277" is the plan this one builds on,
"the dashboard without a game plan" (its files are git-ignored notes under `.claude/scbot/notes/T277/`;
`CLAUDE.md`'s opening says where its build stands).*

A Claude doc: a `README.md` may name it and does not link to it.

## 1. What it is for, and what it is not

The user, 2026-12-05, with T277's picks for Mining being built [user]:

> "make sure we provide this kind of comprehensive customization of game plan choices and other
> dashboard related things to the other modes like combat which i have not done yet"
>
> "yes including cargo delivery runs and all that too"
>
> "ideally some sort of contract or mission tracker or type of dashboard screen as well"
>
> "a complete comprehensive and fully fleshed out plan that covers all these [updates] and
> [improvements] we want to do to the dashboard to cover all the diff game plays and styles and
> features and [capabilities] for each role"

**For.** Every activity the game offers gets what Mining gets from T277: with no game plan run
current, the user says with the mouse what they are after, the dashboard shows what the game's own
records and the log know about it, and the game plan stays the default wherever it speaks. Combat
first, then cargo delivery and hauling, then the rest. One new screen lists every contract held.

**Not for.** A second look (the Avionics system stands, PG-1). Anything operated while flying beyond
a pick made with the mouse on the side monitor. A checklist of any kind: every check in this plan is
read from the log, the dashboard's recordings and the user's captures. A guess: what no source on the
PC can say shows as "?" or is absent (VW-5); the one estimate the user asked for, a contract's
pay, is always worded as an estimate (§11, Q6). A new source that touches the game: the dashboard stays
read-only toward it (SV-6, SP-6). Content that needs a group is listed, ranked low, and gets no work
of its own: the user plays alone.

## 2. Where it stands

- **2026-12-05:** written (T295); reviewed by a second Architect (T301: ready after changes); the
  user answered its seven questions and two more the review raised (§11); a Worker did the reads the
  review asked for, with the game closed (T303); revised (T304). Every finding of the review is
  answered in place, and §15 lists where. Confirmed by T301 round 2 (ready to commit after small
  text changes, made by T308); committed on 2026-12-05.
- **2026-12-06:** phase 1 is on `main` whole: FW4, FW1, FW2a, FW2e, FW5, FW6, FW3, FW3b, FW2b,
  FW2c, FW2c-b and FW2d, the last (`3dab06e`). Its follow-up FW2d-b (the fit's turrets and the law
  table's `lifetime`, rulings U56 to U62) is on `main` (`fb13df4`), and TR1 is being built. The user
  answered one more question, raised by FW2d's review (§11, Q8). Phase 2's stage
  briefs (TR1, TR-D, TR2) are written and reviewed (`.claude/scbot/notes/UPD2/`); TR-D, the
  tracker's design, was drawn, reviewed and fixed (rulings U73 to U76), and the user chose it on
  2026-12-06 (`DECISIONS.md` VW-19, VW-20; §6.10): it is filed in `design/updates/tracker/`. No page
  stage of this plan had begun then. (When this plan was committed, on 2026-12-05, nothing was built and no
  brief written.)
- **2026-12-08:** phase 2 is on `main` whole: TR1, the tracker's model (`6d98497`, on
  2026-12-06), and TR2, the page that draws it (the tracker, the pin, dismiss, the contract line
  on every view, and the pin's row of the desk panel's "Picked"), which turned the view on:
  `contracts` is in `plan.VIEWS` and `rules.TRACKER_ON` is true. By the lead's rulings TR2 also
  carries model keys (T456's `obj_n`, `obj_of`, `progress` and the waiting pin's title; a held
  row's `pinnable`) and the pin route's 400 words without the contract id (review T453): §9's
  TR2 row lists its files. Phase 3's stage briefs (CB1, CB-D, CB2) are written and reviewed
  (`.claude/scbot/notes/UPD3/`: rulings U82 to U96, `briefs/`); CB1, Combat's model, is on `main`
  (`72beb83`), and the user chose CB-D's design (`6b3a961`; `DECISIONS.md` VW-36); their answer on
   Combat's cautions is VW-37.
- **2026-12-09:** phase 4's stage briefs (CG1a, CG1b, CG-D, CG2) are written
  (`.claude/scbot/notes/UPD4/`: `ORDER.md`, `RULINGS.md` U97 to U115, `briefs/`) and reviewed (T492;
  revised the same day, `RULINGS.md` "Revision 1"). Of phase 4, CG1a, Cargo's model for contracts,
  is on `main` (`512361f`; reviewed T501, rulings U116 and F-C in §7.3 and §7.11), and so is CG1b's
  part L, the trade lookups (`88643b3`); the user chose CG-D's design (`DECISIONS.md` VW-41, with
  PG-17 widened and PG-19), filed in `design/updates/cargo/` (`ac9f95c`). Of phase 3,
  CB2's part A, Combat's blocks (reviewed T489, fixed in round T499; the lead's rulings on it are
  `DECISIONS.md` VW-40), is on `main`; parts B1 and B2 are next.
- **T277 is built** and this plan stands on it: P1 (the picks in the service, `428d3ef`), PC (the
  crafting table, `e6ccf96`), PR, P2, PG, P3, P4a and P4b (`5e2e79e`) are on `main`, with the design
  the user chose on 2026-12-05 and amended on 2026-12-06 (`DECISIONS.md` PG-10 to PG-12, then PG-13
  and PG-14; filed in `design/picks/`); P5 (the other
  views' new blocks, `dc7fef3`) and P6 (its docs: `CLAUDE.md`, "The dashboard without a game plan") were built
  on 2026-12-07. §9 says which stage here waits on
  which stage there. §12 lists what this plan asked of T277 and what T277 took.
- **The reads are in.** What the first version called PENDING-1 to PENDING-3 is settled as far as
  the game's records go and written into §5.3 as data; PENDING-4 (each ship's stock fit) is settled
  by FW2d (§5.3.10). What is still open is in §14: none of it blocks a stage.
- **2026-12-10:** phases 3 and 4 are on `main` whole. Phase 3: CB2's parts B1 (`44bb081`) and B2
  (`2ef88de`), on 2026-12-09. Phase 4: CG1b's DK2, DK3 and part M (`c5818c3`), then CG2's parts A1
  (`b1ee5c7`), A2 (`8560336`), B1 (`9e98dd3`) and B2 (`451396d`, on 2026-12-10). Phases 5 and 6 were
  briefed by an Architect (task T576: `.claude/scbot/notes/UPD5/`, `ORDER.md`, `RULINGS.md` U117 to
  U129, `briefs/`). Phase 5 is on `main` whole the same day: AC1 (`57285f3`) and AC2b
  (`f720a92`) side by side, the user's choice of AC-D's design (`5ad06d8`; `DECISIONS.md` VW-44,
  VW-45, PG-17 widened), AC2a (`09a599d`), and AC3 in three parts, T (`0d9efc7`), V (`23254b0`,
  which turned `crafting` on) and L (`30147ed`); the user's choice on Idle's tight frame is VW-46.
  Phase 6's RC1 is on `main` (part P `f5b3b0f`, part R `b0c429c`), reviewed (T591) and fixed
  (`210c431`; `DECISIONS.md` TM-22).
- **2026-12-11:** RC2 is on `main` (`c8685df`; `DECISIONS.md` TM-23), and stage DOC brought the docs
  up to date (task T601), correcting in place the nine lines of this plan that T576 found stale (§2,
  §7.6, §7.10, §7.12, §7.13, §8, §9, §12). Every stage of the plan is built. Built is not seen: the Crafting view, the
  blueprint table, Now's two lines and Idle's fleet block are tested in a browser and not yet seen in
  a session; of the fifteen checks K1 to K15, six came up in the two recordings of 2026-12-10 that
  hold RC1's keys (§8).
- **Next:** nothing of this plan's stages is left. Its follow-ups are on main too: AC3's page tests
  (task T595, `7b77c9d`; Idle's 11 px in landscape at a balance of a billion aUEC or more accepted by
  the user, `DECISIONS.md` VW-46) and the fix of the older check c9 (task T600, `3b3ab45`). What the plan still waits on is §14's evidence, which the checks gather in play.

## 3. The facts it rests on

The survey behind this section is `.claude/scbot/notes/T294/SURVEY.md` (git-ignored; made 2026-12-05
from the code, the tracked tables and reads of `Data.p4k`) and the reads made for the review,
`.claude/scbot/notes/T303/READS.md` (git-ignored; every contract template and every mission site, one
row each, beside it). What the log holds per activity is in
[`SURVEY.md`](SURVEY.md) (2026-11-27), referred to as "the log survey".

### 3.1 What the dashboard does today

| Fact | Source |
| --- | --- |
| Twelve views: now, travel, mining, salvage, combat, cargo, mission, refinery, selling, preflight, idle, reference. A table of rules picks one, the first that fits: `no_game`, `menu`, `downed`, `travel`, `leg`, `sell`, `contract`, `ship`, `else`. T277 adds `sold_here` and `refinery_here` directly above `else`, only with no plan run current. | `scdash/rules.py`, `RULES` [seen 2026-12-05]; T277 §4.9 |
| A view picked by hand is kept under a context key and dropped when the key changes (VW-1). | the same |
| The state keeps at most 30 contracts with at most 20 objectives each, classified at once from `reference/contracts.json` (kind, view, setting, giver, mission type). The leading contract is the most recently touched active one: "the log does not say which one the user is tracking". | `scdash/state.py` [seen 2026-12-05] |
| The page shows one contract in full and names up to four others (Mission view). Every activity view shows only its own first contract. | `scdash/views.py`, `mission_view`, `contract_block` [seen] |
| The state is rebuilt from `Game.log` at every service start and reset at every game session; session summaries (`data/sessions/*.json`) keep each session's contracts, tally, rewards and trades, and nothing reads them back. The user block of `data/state.json` (quick timers, the hand-picked view, T277's `picks`) survives restarts. | the same; T277 §3 |
| Combat holds a tally of ships destroyed, crippled and lost (the kill side never yet seen in a log of the user's), the contract, the law pane, decoys and noise from the telemetry stream, and the rig's combat controls. Cargo holds the first cargo contract's stops, the seated ship's grid against the SCU asked, the last commodity buy of the session and the plan's sell line. | `views.combat_view`, `cargo_view` [seen] |
| The plan (`data/plan.json`) gives Combat only a ship note and Cargo only a `trade` block and legs; it has no contract field. | `scdash/plan.py` [seen] |
| T277's `picks` hold ores and a mining spot only; it leaves out "a pick of salvage, cargo or contract things" on purpose (its §4.8). This plan moves that line. | T277 §4.8 |
| The telemetry stream gives the balance, vitals, seat, vehicle class, speed, fuel, gear, VTOL, flight flags, ten warning lights, nine power flags, the weapon preset's name and the decoy and noise counts. It gives no position, shields, hull, cargo, contract or other player. No stream value may enter the state (TM-5). | `scdash/telemetry_readings.py` [seen]; TM-1 to TM-17 |
| The session recorder writes rig presses, stream readings, a projection of the page (the board's own words, at most 40 fields) and service marks; its reader merges a recording with the log (a fixed list of kinds and fields) and the Game Bar captures and gives a verdict per check: agreed, differed, consistent, noted, seen, not yet. | `scdash/recorder.py`, `recordread.py`, `recordcheck.py` [seen]; DP-10, TM-15, TM-16 |

### 3.2 What the game's files hold that no table has yet

Read from `Game2.dcb` on 2026-12-05, with the game closed, by the survey (T294) and by the reads the
review asked for (T303) [game]. **The counting base:** the contract generators hold 3,006 contract
entries; **2,276 are released top-level contracts**: 1,874 on a template and 402 "legacy" ones (a
mission broker entry and no template; every one a Covalex haul). Inside them are 2,068 released
sub-contracts, none with a template. `reference/contracts.json` keys the same contracts by internal
name and adds a row for each sub-contract that changes the type or the title: 2,343 rows [seen, the
table]. Counts below are over the 2,276 unless they say otherwise.

| Record | What it says | Use here |
| --- | --- | --- |
| Handler `factionReputation` | lawful or unlawful, and for which giver: Lawful 1,131, Unlawful 398, none 747 (722 without the field, 25 a story giver's own). A template flag (`IsMissionLawful_BP`) on 113; the two disagree on 58. Legacy: `lawfulMission`, true on all 402. | the brief (§5.3) |
| `reputationScope`, `minStanding`, `maxStanding` | the rank ladder a contract sits on and the band of ranks it is offered to: a band on 1,542; legacy rows name a hauling rank | the brief's rank requirement |
| Prerequisites | a locality on 1,480, a CrimeStat band on 946 (0 to 2 on 945), a location on 468, a reputation band on 245 | the brief |
| `MissionLocality` (20 records, all read) | where a contract is offered. "RegionA" to "RegionD" are four parts of Pyro (§5.3.6) | the brief's "offered in" |
| `contractResults.difficulty` | a profile and four 7-step scales the designers set (mechanical skill, mental load, risk of loss, game knowledge), on 1,733; the mental load's top step is named "not soloable" (114) and the sixth "extremely hard to manage alone" (102); the risk scale's top step reads "without help player and ship die" and the skill scale's "large group action" (§5.4 counts the three over the brief table's rows, sub rows included: 133). The 402 legacy rows carry only an integer (2 or 3) | the brief; the solo filter |
| `contractResults.contractResults[]` | reputation gained (2,006), a blueprint pool with its chance (968: 1.0 on 962, 0.25 on 6), items (295), a fixed aUEC reward (7). **A calculated reward (1,728 contracts) has no amount in the record**: the server computes the pay. **Every legacy haul carries a fixed pay figure** (33,250 to 711,750). | the brief's rewards; pay (§5.3.9) |
| `contractResults.timeToComplete` | above 0 on all 1,728 contracts with a calculated reward and on 48 others; 0 on 488, -1 on 12. It follows the work (patrols 14.9 to 39.85, bounties 5 to 45). **It is the expected duration the pay calculation uses, not a deadline** [game, inference]. Its unit is stated nowhere; minutes fit `[verify]`. | §5.6 |
| `MissionDeadline` (a template's objective, or the legacy broker entry) | completion time, auto-end, the result after the timer ("Failed"), when the game shows its timer, and the end reason. **Set to auto-end only on contracts with a hauling objective**: 584 templated at 300 with the timer shown at 15, 402 legacy at 300 to 540, and one satellite contract at 7200. The end reason's text is "Delivery Window Expired". Unit stated nowhere: minutes fit the hauls, seconds fit the satellite `[verify]`. | §5.6 |
| Templates (497; 277 used by a released contract) | the flags and tokens of §5.3.2 | the brief |
| Spawn descriptions | **Targets are chosen by tags, not by ship class**: a group ("Target", "Defenders", "Wave1") of slots, each with weighted options of tags: a faction, a combat class ("VeryEasy" to "VeryHard"), a pilot skill ("HumanPilot40" to "100"), and a count. Filled for ships on 837 contracts and for people on 168. Which ship classes answer a tag set is decided at spawn time by a rule that is not in the client's files. | the brief's encounter (§5.3.8) |
| Hauling orders | 2,012 orders on 889 hauls (487 templated, 402 legacy): the commodity or item, the least and most SCU, the largest box. A most of 0 occurs on 125 templated orders and reads as "no upper bound given" `[verify]`. | the haul brief |
| `MissionLocationTemplate` (2,106 sites) | a site's tags (surface or space, lawful or not, a type such as bunker or cave) and its own people (on 858 sites: groups with a faction tag). **No field says in the open or indoors**, and no site marks its own people as allies (the marker is false on every group of every site). A contract finds its site by a tag search. | the sites (§5.3.7) |
| `Faction` records | each faction's default reaction to the player (`defaultReaction`) [game, read 2026-11-29 on this build] | whether a site's own people are hostile |
| `BlueprintPoolRecord` | a pool's blueprints with their weights; `tools/gameplan_catalog.py` already reads them | a picked blueprint's contract families (§7.9) |
| `InfractionDefinition` (43), `Jurisdiction` (13) | each crime's name, felony flag, fine multiplier and lifetime; which crimes a jurisdiction enforces | the law table (§7.1) |

### 3.3 What the log gives and withholds

| Fact | Source |
| --- | --- |
| Per contract the log gives: accepted (title and mission id), a marker naming the generator and the contract, objectives added and completed, the contract's end with its completion type, and pay only for the legacy contracts. | the log survey §1 [seen] |
| Two more lines are in 4.10.3 logs and the dashboard reads neither yet: `<ObjectiveUpserted>` (67 lines: a mission id, an objective id, a state) and `<MissionEnded>` (2 lines, both a completion). Their exact shapes are in §6.3. 49 of the 67 share both ids with an objective notice in the same log; the 18 others are mostly hidden objectives. No push came for any of the 4 abandoned contracts. | [seen 2026-12-05, the user's 51 logs since Nov 27] |
| No failed, withdrawn or timed-out contract is in those logs: the shapes of those lines are second-hand. | [seen]; [ref: the log survey] |
| All 10 "New Objective" notices in those logs name a place ("Go to <place>", "Clear <site> near <place>", "Return to <place>", "Deliver <commodity> To <place>"). The place is the site's name text with the server's filler, and 60 site records share one such name, so the text names a kind of site and a landmark, not one site record. | [seen]; [game] |
| No contract in those logs was accepted in one launch and seen again in a later one. Other tools report that a held contract is announced again after a relog with the same mission id. So whether contracts outlive a launch is not seen. | [seen, 7 contract ids]; [ref: the log survey] |
| The log never gives: which contract is tracked, the pay of a generated contract, reputation, a deadline or time left, kill counts in a contract, kills on foot, damage, shields, a missile warning, hostiles nearby, cargo aboard, the pickup place of a haul, what was mined, scraped or crafted. | the log survey, "What the log cannot show" [ref, several tools agree] |
| The log is silent on crafting, and holds no line about a med bed, surgery or healing. | [seen 2026-12-05, the same 51 logs, in which an item was crafted] |
| The log has no line for taking a seat, only for leaving the pilot seat. A notice "You have joined channel '<ship> : <owner>'" (127, every one for an own ship) fits walking aboard; that is not proven. | [seen]; `[verify]` (check K15) |
| A commodity buy logs its price, quantity, box sizes and shop; a sale logs its amount and shop (its quantity unit is unproven). | the log survey §6 [seen] |
| Law notices (CrimeStat up, a crime committed, a crime against the user, a fine, an impound, monitored space down) are parsed from the game's own text; none has been seen in a log of the user's. | the log survey §4 [game] + [ref] |

### 3.4 Settled by the reads, and still to check

The first version of this plan waited on one read of the records and listed eight things to check.
Where each stands (the open ones are in §14 with how they are settled):

| Was | Stands |
| --- | --- |
| PENDING-1, the ships a combat contract spawns | **Settled as tags** [game]: groups, counts, faction, combat class and pilot skill are in the records and go in the brief (§5.3.8). Ship class names are not: the rule that turns tags into classes is assumed, so no class name is drawn (check K14 gathers the evidence). |
| PENDING-2, a haul's orders | **Settled** [game]: §5.3.2, over all 889 hauls. |
| PENDING-3, the people an on-foot contract adds, and a site's own people | **Settled in part** [game]: the people groups, the site's own people by faction, each faction's default reaction. The search that ties a contract to its sites found sites for 109 of 141 on-foot contracts; the other 32 have no site list (§5.3.7). |
| PENDING-4, the entity records behind a ship's stock fit | **Settled** [game] (FW2d, FW2d-b): a loadout nests items by port; an item's kind and size are its own record's `AttachDef`; a turret is told by a seat or an interaction link on its record (§5.3.10). |
| T1, T2: the time figures' unit, and whether a deadline counts from acceptance | The records and the game's text state no unit (§3.2). A recording settles both (§5.6, check K8). |
| T3: whether a held contract outlives a launch | Open (check K9). |
| T4: pushed objective ids and notices | **Settled** [seen]: the ids are the notices' ids (§3.3). |
| T5: the regions | **Settled** [game]: §5.3.6. |
| T6, T7, T8 | Measured by the stages that build the things (§14). |

## 4. The activities

Every activity and play style in the game as it is on LIVE (4.10.3), in the order this plan serves
them: the user's order first (combat, then cargo), then by how much a solo player with this fleet
(root `CLAUDE.md` §11) is likely to play them. "Contracts" counts are rows of
`reference/contracts.json` (2,343 released contracts) [game]. "Served by" names the view after this
plan; §7 has each activity's entry under the same number.

| # | Activity | What it is today, and how known | Served by | Rank |
| --- | --- | --- | --- | --- |
| 1 | **Ship combat**: bounties, patrols, ambushes, defense, wave attacks, cargo recovery, bombing runs | 791 contracts set in a ship across all kinds; Combat's view takes 888 (combat 769, bounty 119). Givers by count: Headhunters, Citizens for Prosperity, Foxwell Enforcement, Eckhart Security, Bounty Hunters Guild, InterSec and others [game]. Not yet played by the user on this install. | Combat (ship) | first |
| 2 | **On-foot combat and missions**: eliminate all, eliminate a target or a boss, facility and station assaults, boarding, hunting; long-range sniping in the open | 240 contracts set on foot [game]. The log has no kill on foot since 4.3 [ref]. A site spawns its own people and a contract adds the attackers; some contracts mark enemies only when a third are left [game]. | Combat (on foot) | first |
| 3 | **Cargo hauling contracts** | 705 hauling contracts: Covalex 418, Red Wind 208, Dead Saints, Ling Family; local, planetary, solar and interstellar [game]. Drop-offs are logged on about half the hauls, pickups never [ref]. Not yet played on this install. | Cargo | second |
| 4 | **Delivery, courier and item recovery** | 197 delivery contracts, and recover-item contracts filed under delivery or collection [game]. Courier pickups and drop-offs are logged [seen]. | Cargo | second |
| 5 | **Commodity trading runs** (no contract) | Buy at one terminal, sell at another. Buys and sales are logged [seen]; prices come from one dated UEX fetch [ref]. | Cargo | second |
| 6 | **Mining**: ship, ROC, hand | 178 mining contracts; 39 ores, 79 spots [game]. T277's subject. | Mining | T277 |
| 7 | **Refining** | 9 methods [game], yield bonuses per station [ref]. An order's start is not logged, its completion is [seen]. | Refinery | T277 + small |
| 8 | **Selling** what was mined, salvaged or hauled | Commodity terminals 37, shops 310 [game]; sales logged [seen]. | Selling | T277 + small |
| 9 | **Crafting and the fabricator** | 1,635 blueprints, 37 resources [game]; blueprints come from contract reward pools [game]. Nothing about crafting is logged [seen]. | Crafting (new, by hand) | high |
| 10 | **Salvage**: hull scraping, structural salvage, claims | 67 salvage contracts; 25 piece kinds, 56 spots with readings [game]. Nothing is logged while scraping [ref]. | Salvage | medium |
| 11 | **Travel and quantum** | Target, route, fuel, obstruction and arrival are logged [seen]. | Travel | T277 + small |
| 12 | **Carrier play**: the Liberator carrying the smaller ships | Ships parked aboard are not logged; leaving a seat, retrieving and losing a ship are [seen]. | Idle (a fleet block) | medium |
| 13 | **Medical and rescue**: the C8R Pisces's bed, the Ursa Medivac, service beacons | Downed, emergency services and injuries are logged [seen]; a med bed's surgery line is reported [ref] and is in none of the user's logs [seen]; where the user will wake is not logged [seen]. One "service beacon" contract kind [game]. | Now and Combat (a health block) | medium |
| 14 | **Exploration and scanning** | Scanning leaves nothing in the log or the stream [seen]. The scan readings of ores and salvage are tables [game]. | Mining and Salvage lists | low |
| 15 | **Refueling, repair and rearm** | 63 refueling contracts (one giver) [game]; station services are not parsed. Fuel is on the stream [seen]. | Mission; the ship band | low |
| 16 | **Investigation, maintenance, collection and other mission kinds** | investigation 48, maintenance 40, collection 95 [game]. | Mission, with the brief | medium |
| 17 | **Racing** | One race generator [game]; what a race logs is not known. | Mission | low |
| 18 | **Events and scenarios** | 59 event contracts, switched by 15 scenario records [game]. | Mission, with the brief | low |
| 19 | **Law, crime and prison** | 43 infractions, 13 jurisdictions, a prison generator [game]; notices parsed, none seen. | Combat's law pane; alerts | with 1 and 2 |
| 20 | **Ground vehicles** | The Ursa and any rover are driven on the Xbox controller; the rig is inert there (root `CLAUDE.md` §1). ROC mining is under 6. | as on foot | low |
| 21 | **Group content**: crewed turrets, escort for other players, shared contracts, player beacons, PvP, piracy | Contracts whose record rates them "not soloable" or as needing help (133 rows of the brief table, §5.4) [game]; shared-contract and party lines exist in the log [ref]. **Group content: ranked low, no work of its own.** | marked in the catalog | low |
| 22 | **Not served**: Arena Commander and Star Marine, engineering and damage control, insurance claims, shops and outfitting, looting, contested zones, smuggling, stealth | Each is in the game today; none leaves in the log or the stream what a view could stand on, or it belongs to the game plan. §13 says why, one by one. | nothing | not planned |

**What 5.0 is known to change** [5.0, provisional; the project's 5.0 watch, PTU build 5.0.203.25460]:
contract boards at guild halls and guild reputation; 361 more contracts and no new mission type, so
the contract table grows by rows; the contract banner may show only the contract's name, so the log's
marker may change; the telemetry stream is reported to add shields, hull, master mode, quantum state,
a named location, the jurisdiction and **the tracked contract** [ref, community]; the mining and
salvage HUD and missile lock change. Nothing here is built on a 5.0 value: each place that would use
one says what it shows until the value is read on LIVE.

## 5. The shared framework

One idea carries every activity, and it is T277's: **the user says what they are after; a table read
from the game says what is known about it; the view shows the two together; the plan wins where it
speaks.** T277 built it for ores. This section makes it general without renaming or reshaping
anything stage P1 built.

### 5.1 In short

| Part | For ores (T277, unchanged) | Added by this plan |
| --- | --- | --- |
| What is picked | up to 6 ores, a mining spot | **contract families** (each with an optional hardest tier), **goods** (commodities), **blueprints**, and a **pin** on one held contract. Not a rank: the user's rank with a giver stays out (§11, Q4) |
| The table picked from | the ore catalog, `GET /api/catalog` | three more catalogs, one static answer each |
| What the game's files add when nothing is picked | the place's ores | **the brief** of any contract the log shows accepted, from the game's records |
| The switch between plan and picks | `picks.over` for ores, by `POST /api/picks/show`: P1's, untouched | the same rule for goods, by a route of its own; the other groups have no rival in the plan |
| Rules that bring a view up | `sold_here`, `refinery_here` | `contracts` (the tracker; off until its page exists), `bought` (Cargo after a buy), `operator` (a ship with no single job) |

### 5.2 The pick groups

In the user block of `data/state.json`, the `picks` object keeps P1's four keys (`ores`, `ores_at`,
`over`, `place`) exactly as built, and gains four keys beside them. All times ISO 8601 UTC.

```json
"picks": {
  "ores": [{"ore": "Laranite", "min_quality": 600}], "ores_at": "2026-11-30T16:05:00.000Z",
  "over": null, "place": null,
  "contracts": {"items": [{"key": "bounty-hunters-guild/ship-bounty/ship/lawful", "up_to": "Hard"}],
                "at": "2026-11-30T16:10:00.000Z"},
  "goods":     {"items": [{"key": "Titanium"}, {"key": "Distilled Spirits"}],
                "at": "2026-11-30T16:11:00.000Z", "over": null},
  "crafts":    {"items": [{"key": "qdrv-s03-example-drive"}], "at": "2026-11-30T16:12:00.000Z"},
  "pin":       {"mission": "0f3a9c1e-0000-4000-8000-00000000c0de",
                "at": "2026-11-30T16:20:00.000Z", "at_event": "2026-11-30T16:19:58.120Z"}
}
```

| Group | Holds | Most | An item | Judged by (a table that was read) | `over` |
| --- | --- | --- | --- | --- | --- |
| `contracts` | the contract families the user is after (§5.3.5) | 6 | `{"key": <family key>}`, with an optional `"up_to": <tier word>` (the hardest tier wanted; only for a family whose contracts carry tier words) | `reference/briefs.json` `families` | no |
| `goods` | commodities to trade | 6 | `{"key": <commodity name>}` | `data/reference/prices.json` `commodities` | yes |
| `crafts` | blueprints to craft | 4 | `{"key": <blueprint key>}` | `reference/blueprints.json` | no |
| `pin` | the one held contract that leads (§6.4) | 1 | not a list: `{"mission", "at", "at_event"}`; the key is absent with nothing pinned | the state's contracts and the ledger's carried rows | no |

Rules for every group, each one P1's own rule for ores carried over:

- **A list is set whole** by one request (an empty list clears it); the service stamps `at`.
- **Read with bounds, judged by a table later.** At the file read only shape and bounds count: a wrong
  type, an item past the most, a key named twice (as `names.norm()` compares), a key over 120
  characters, an `up_to` that is not one of the seven tier words are left out and counted in the
  service's one log line. Whether a key exists is judged when the board is built, by a table that was
  read; a key the table lacks is left out of the payload and counted in that group's `left_out`, and
  the stored list is not rewritten. **A missing table judges nothing**: the group is kept and not
  shown.
- **Nothing deletes a list but the user.** The one exception is `pin`, which names a thing that ends
  (§6.4): the board reports `picks.pin.dropped` and the service removes it, as it does for the place
  pick.
- **`over` (goods only)** is P1's rule for ores, on the goods group's own `over`: the plan key is
  `"run:<id>"` when the current run has a `trade` block naming a commodity, else null; picked goods
  show when the key is null or equals `over`. `POST /api/picks/group/show` sets it (§5.8). P1's
  `POST /api/picks/show`, with its body of exactly `{"show"}`, stays the ores' switch and is not
  touched.
- **A build that does not know a group.** P1's fix round already carries a key of `picks` it does not
  know through a save [seen 2026-12-05, P1's worktree]: the key's name a text of at most 64
  characters, its value an object nested at most 16 deep, and all such keys together at most 32 keys
  and 16 KB of JSON, in the file's order (the service's own rule for the user block's other keys).
  Two things follow for this plan and are FW1's to keep: **every group's stored value is an object**
  (so `pin` is absent, never null), and **the four groups together stay far under 16 KB** (the
  fullest block is measured in FW1's test; by the bounds above it is under 4 KB).

New module `scdash/pickgroups.py`: the group table above as data (`GROUPS`), `clean_group(name,
raw)`, `set_group(name, items, now)`, `judge(name, items, ref)`, and `block(ctx, picks)` which words
the payload keys of §5.5. `scdash/picks.py` calls it where it reads and words the block; nothing else
in P1's functions changes.

### 5.3 The brief: what the game's records say about a contract

A new tracked table, **`dashboard/reference/briefs.json`**, built by
`dashboard/reference/build_reference.py` from `Game2.dcb` beside
`contracts.json`, which keeps its shape. It is the contracts' counterpart of `ores.json`: the facts a
contract's record holds, for the tracker's rows, the activity views and the contract catalog. Every
path and count in this section is from the reads of 2026-12-05 [game], but one, labeled where it
stands: the factions' default reaction (§5.3.7), which is T074's read and was not re-read. The
Worker who builds the table works from this section and from the two data files beside the reads
(every template, every site), not from a search of its own.

#### 5.3.1 The shape

```json
{"_meta": {"build": "4.10.201.48085", "units": {"expected": null, "deadline": null},
           "counts": {"rows": 2343, "top_level": 2276, "legacy": 402, "sub_rows": 61, "also": 6,
                      "families": 212, "lawful_disagree": 58, "no_site_list": 32}},
 "scales": {"skill":  ["Hands free", "...", "PvE and PvP, large group"],
            "mental": ["AFK", "...", "Extremely hard to manage alone", "Insane complexity, not soloable"],
            "risk":   ["Safe and sound", "...", "Without help, player and ship die"],
            "knowledge": ["...", "..."]},
 "tiers": ["Intro", "VeryEasy", "Easy", "Medium", "Hard", "VeryHard", "Super"],
 "shapes": {"ship-bounty": "Ship bounty", "haul-a-b": "Haul A to B"},
 "ladders": {"bounty-hunters-guild": {"name": "Bounty Hunters Guild", "scope": "Bounty hunting",
             "ranks": ["Applicant", "Trainee", "Journeyman", "Tracker", "Hunter", "Master Hunter"]}},
 "families": {
   "bounty-hunters-guild/ship-bounty/ship/lawful": {
     "giver": "Bounty Hunters Guild", "shape": "ship-bounty",
     "kind": "bounty", "view": "combat", "setting": "ship", "lawful": true,
     "ladder": "bounty-hunters-guild", "contracts": 76,
     "tiers": {"VeryEasy": 12, "Easy": 14, "Medium": 18, "Hard": 16, "VeryHard": 10, "Super": 6},
     "systems": ["Pyro", "Stanton"], "offered": ["Stanton"],
     "rank": [0, 5], "crimestat": [0, 2],
     "skill": [2, 5], "mental": [2, 4], "risk": [3, 6], "knowledge": [2, 3],
     "expected": [5, 45], "deadline": null, "buy_in": null,
     "rep": [25, 250], "pay": null, "pay_kind": ["calculated"],
     "blueprints": {"pools": 2, "chance": [0.25, 1.0]}, "items": 0,
     "marks": {"from_start": "all", "at_percent_left": null},
     "do_not_harm": null,
     "waves": [1, 3], "escape": "some", "partial_pay": "none", "has_deadline": "none",
     "site": null}},
 "contracts": {
   "BHG_ShipBounty_Example_Hard_03": {
     "family": "bounty-hunters-guild/ship-bounty/ship/lawful", "system": "Stanton",
     "tier": "Hard", "rank": [2, 5], "crimestat": [0, 2],
     "skill": 4, "mental": 3, "risk": 5, "knowledge": 3,
     "expected": 30, "deadline": null, "buy_in": null,
     "rep": 100, "pay": null, "pay_kind": "calculated",
     "blueprints": [{"pool": "Example_Pool", "size": 12, "chance": 0.25}], "items": 0,
     "marks": {"from_start": true, "at_percent_left": null},
     "do_not_harm": null,
     "waves": 2, "escape": 600, "partial_pay": null,
     "encounter": null, "haul": null, "sites": null}},
 "sites": {},
 "encounters": {}}
```

(Invented names and figures in the shapes of the real ones; the counts in `_meta` are the builder's
to fill, and only `top_level`, `legacy`, `lawful_disagree` and `no_site_list` are known ahead. The
scale words are the records' own, with underscores as spaces. `encounter`, `haul` and `sites` are
shown filled in §5.3.2, §5.3.7 and §5.3.8. `"encounter": null` (a key of `encounters`). `"marks":
{"from_start": true, "at_percent_left": null}` or null when the record gives neither, and the same
for `do_not_harm`.)

#### 5.3.2 Each field and the record it is read from

`h.` is the generator's handler, `c.` the contract entry, `b.` a legacy contract's broker entry,
`tpl.` the contract's template, and "prop X" a mission property named X, read as the game layers it:
the contract's override, else the handler's, else the template's. Counts are over the 2,276 and are
this build's; the builder's check pins them (UP-R50). A result counts where it pays on Completed (a
blueprint pool: on Completed or InProgress); `missionResults` holds one flag for each of
`EMissionResult`'s five outcomes.

| Field of a contract row | Read from | Counts on this build [game] |
| --- | --- | --- |
| `family`: `giver` | as `contracts.json` reads it today: `h.contractParams.stringParamOverrides[Contractor]`, the contract's own override, legacy `b.missionGiver` | none on 15 |
| `family`: `kind`, `view`, `setting` | the row of `contracts.json`, unchanged | |
| `family`: `shape` | the template's name, legacy the title key, through §5.3.4 | every contract falls in a shape |
| `family`: `lawful` | the name of `h.factionReputation` (`..._Lawful_<giver>` true, `..._Unlawful_<giver>` false); prop `IsMissionLawful_BP`; legacy `b.lawfulMission`. The handler's side stands; with no side on the handler, the flag; **where both are present and disagree, null** | Lawful 1,131, Unlawful 398; the flag on 113; 58 disagree; legacy true on all 402 |
| `ladder` (on the family) | `h.reputationScope`; legacy the scope of `b.reputationRequirements` | a scope on 1,554; legacy Hauling on all 402 |
| `rank` | `c.minStanding`, `c.maxStanding`, each as a step on the contract's own ladder (`h.reputationScope`; legacy the scope the requirement names) counted from 0; legacy `b.reputationRequirements` (a standing with "=" gives `[n, n]`, with ">=" gives `[n, top]`) | a band on 1,542; legacy on all 402 |
| `crimestat` | `ContractPrerequisite_CrimeStat` (`minCrimeStat`, `maxCrimeStat`) among `h.defaultAvailability.prerequisites[]` or `c.additionalPrerequisites[]`; legacy `b.reputationPrerequisites.wantedLevel` | 946 (0 to 2 on 945); legacy 0 to 2 |
| `system` | prop `System` when it has a value, else the system of the locality (§5.3.6) when it is one system, else null | `System` valued on 262 |
| `offered` (on the family) | `ContractPrerequisite_Locality.localityAvailable`; legacy `b.localityAvailable` or `b.locationMissionAvailable`; worded by §5.3.6 | a locality on 1,480 |
| `skill`, `mental`, `risk`, `knowledge` | `c.contractResults.difficulty`: `mechanicalSkill`, `mentalLoad`, `riskOfLoss`, `gameKnowledge`, each the step number its word ends in | 1,733; null on the 402 legacy rows (their integer `missionDifficulty` is not one of the scales and is left out) |
| `tier` | one of the seven tier words as a whole part of `c.debugName`: between underscores, digits allowed after the word (the longest word that fits, so "VeryHard" is not "Hard") | Medium 119, Hard 101, Easy 95, Super 83, VeryHard 83, VeryEasy 82, Intro 53; none 1,660 |
| `expected` | `c.contractResults.timeToComplete` when above 0, else null | above 0 on 1,776 |
| `deadline` | `MissionDeadline.missionCompletionTime` where its `missionAutoEnd` is true: `tpl.contractClass.autoFinishSettings.contractDeadline`; legacy `b.missionDeadline` | 987: 584 templated (300), 402 legacy (300 on 262, 360 on 62, 480 on 62, 420 on 13, 540 on 3), 1 at 7200 |
| `buy_in` | `c.contractResults.contractBuyInAmount` when not 0 | 59 |
| `rep` | the amounts paid on Completed to the handler's own faction and scope, added: each the amount of the record named by `ContractResult_LegacyReputation.contractResultReputationAmounts.reward`; legacy `b.missionResultReputationRewards` | on 1,427 templated contracts (two results on 62) and all 402 legacy; 482 results on other ladders are left out |
| `pay`, `pay_kind` | `ContractResult_Reward.contractReward.reward`: `"fixed"` with the figure; legacy `b.missionReward.reward`: `"fixed"` with the figure; `ContractResult_CalculatedReward`: `"calculated"` and `pay` null; none of them: both null | fixed 7 (134,500 twice, 40,000 four times, 3,000) and all 402 legacy (33,250 to 711,750); calculated 1,725 |
| `blueprints` | every pool that pays on Completed or InProgress, in the records' order: `BlueprintRewards.blueprintPool` (the pool record's name; `size` is its entries that name a blueprint) and `.chance` | 968 pools on 709 contracts (1.0 on 962, 0.25 on 6) |
| `items` | the number of `ContractResult_Item` results | 292 results on 284 contracts |
| `marks.from_start` | prop `MarkTargets_BP` | 141 (true 105, false 36) |
| `marks.at_percent_left` | prop `PercentageRemainingToMark_BP` | 59 (34 on 54, 40 on 4, 50 on 1) |
| `do_not_harm.allies`, `.civilians` | props `BP_DontHarmAllies`, `BP_DontHarmCivs` (1 true, 0 false) | 129 each (true on 54 and on 55) |
| `waves` | prop `NumberOfWaves_BP` when above 0 | 93 (3 on 44, 2 on 41, 1 on 4, 0 on 4) |
| `escape` | prop `TimeBeforeTargetEscape_BP` when above 0 | 3 (600.0); 0 on 110 |
| `partial_pay` | `tpl.partialRewardPayout.percentageThresholds[]` as `[[least %, most %, share of pay], ...]`, rows that pay nothing left out; legacy `b.partialRewardPayout` | 284 templated, all `[[76, 99, 0.76], [51, 75, 0.45], [26, 50, 0.15]]`; legacy that ladder on 394 and `[[33, 99, 0.76]]` on 8 |
| `haul.route` | prop `CargoRouteToken` (a text key ending in Local, Planetary, Solar or Interstellar), else the mission type `Hauling_<route>`; legacy in `b.properties[]` | templated 283 valued; legacy all 402 |
| `haul.grade` | prop `CargoGradeToken` | templated 302 valued; legacy 402 (Small 176, Supply 140, ExtraSmall 65, Bulk 21) |
| `haul.max_box_scu` | prop `MissionMaxSCUSize` (`@FreightElevator_<n>SCU`) | templated 441 valued, 336 of them with a haul; the 105 without are recover-cargo contracts, all 32; legacy 402 |
| `haul.drops`, `haul.pickups` | the properties so named, compared without case: templated: the number of destination properties (`Destination`, `Destination1`, `DropoffLocation_BP<n>`) or of `HaulingOrderForDropoff<n>`; legacy: the number of `DropoffLocation<n>_BP` and of `PickupLocation<n>_BP` in `b.properties[]` | templated: 1 drop on 647, 2 on 34, 3 on 24, 4 on 18, 5 on 1; legacy drops: 1 on 235, 2 on 69, 3 on 55, 4 on 43 |
| `haul.orders` | the properties of type `HaulingOrders` (`HaulingOverride`, `HaulingOrderContent`, `HaulingOrderForDropoff<n>`), their `haulingOrderContent[]`; legacy `b.objectiveTokens[0].objectiveHandler.haulingOrders[]` | 2,012 orders on 889 contracts (templated 1,074, legacy 938) |

A filled `haul` (invented figures):

```json
"haul": {"route": "Interstellar", "grade": "Bulk", "max_box_scu": 32, "drops": 2, "pickups": 1,
         "orders": [{"what": "Titanium", "min_scu": 48, "max_scu": null, "max_box_scu": 16},
                    {"what": "Hydrogen", "min_scu": 8, "max_scu": 24, "max_box_scu": 2}],
         "orders_more": 0}
```

`what` is the resource's name as `resources.json` has it for a resource order, the item's name for a
mission item or an entity class, and "one of <n> items" for a list or a choice. An item order is
`{"what", "min_count", "max_count"}`. `max_scu` is null
where the record has 0 (no upper bound given `[verify]`), `max_box_scu` null where it has -1. At most
8 orders are kept; `orders_more` counts the rest. A contract has a `haul` when it has an order or a
route token.

#### 5.3.3 Rows without a template, and rows of sub-contracts

- **Legacy rows** (402, every one a Covalex haul) have no template and no result list. Each field's
  legacy source is in the table above; the row carries `"legacy": true`, null for the four scales,
  `tier` and `expected`, a fixed `pay`, and a full `haul`. So the haul brief is filled for every haul
  that has orders, and pay is a record's figure on these rows.
- **A row of `contracts.json` with `sub_of`** (a sub-contract that changes the type or the title)
  takes its parent's brief row whole, with `"sub_of": <parent>`: a sub-contract has no template and
  no figure of its own [game].
- **A name `contracts.json` holds with `also`** (one name under two generators) takes the figures of
  the entry `contracts.json` kept; `_meta.counts.also` counts them.
- A row for which the record gives nothing still exists, with its family and nulls: **`briefs.json`
  has exactly the keys of `contracts.json`'s contracts.**

#### 5.3.4 The shapes

The records name no "shape", so it comes from the template's name (legacy: the title key) through
this list, the first match winning. The list is data in **`dashboard/reference/briefs.hand.json`**
`shapes` (`[{"id": "bombing-run", "word": "Bombing run", "match": "^DestroyItems_BombingRun",
"legacy": null}, ...]`), in this order. **The id is what a family's key holds** and never changes;
the word is only what the page prints and may be reworded freely.

| # | id | Word | Matches a template name (legacy: a title key) | Contracts |
| --- | --- | --- | --- | --- |
| 1 | `bombing-run` | Bombing run | `^DestroyItems_BombingRun` | 13 |
| 2 | `destroy` | Destroy items | `^(DestroyItems\|DestroySatellite)` | 67 |
| 3 | `courier-fight` | Courier with a ship fight | `^Courier_Goto_ShipCombatEncounter` | 67 |
| 4 | `courier-goto` | Courier, go and collect | `^Courier_Goto` | 17 |
| 5 | `courier` | Courier | `^Courier` | 82 |
| 6 | `haul-many-one` | Haul many to one | `^HaulCargo_.*Multi\d?ToSingle`; legacy `@Covalex_HaulCargo_MultiToSingle` | 66 + 42 |
| 7 | `haul-one-many` | Haul one to many | `^HaulCargo_.*SingleToMulti`; legacy `@Covalex_HaulCargo_SingleToMulti` | 53 + 167 |
| 8 | `haul-a-b` | Haul A to B | `^HaulCargo_`; legacy `@Covalex_HaulCargo_AToB` | 165 + 193 |
| 9 | `delivery-run` | Delivery run | `^DeliveryPilot_` | 48 |
| 10 | `gather` | Gather and deliver | `^(ItemResourceGathering\|TheCollector)` | 300 |
| 11 | `recover-cargo` | Recover cargo | `^RecoverCargo` | 109 |
| 12 | `ship-bounty` | Ship bounty | `^Bounty` | 105 |
| 13 | `defend-ship` | Defend a ship | `^(SupportAttackedShip\|AssistShipInCombat\|DefendShip_\|MissingPerson_Space_ShipDefence)` | 117 |
| 14 | `defend-place` | Defend or escort | `^(DefendLocationSpace\|DefendDestructibleEntities\|Defend$\|DefendEntitesAndEscort\|EscortShip)` | 122 |
| 15 | `ambush` | Ambush | `^(ShipAmbush\|ShipRefuellingAmbush)` | 55 |
| 16 | `patrol` | Patrol | `^SecurityPatrol` | 54 |
| 17 | `wave-attack` | Wave attack | `^ShipWaveAttack` | 43 |
| 18 | `heist` | Ship heist | `^(ShipHeist\|HijackedShip)` | 25 |
| 19 | `destroy-ships` | Destroy ships | `^MultiKillShip` | 4 |
| 20 | `eliminate-boss` | Eliminate a boss | `^(EliminateBoss\|MultiEliminateAllAndBoss)` | 19 |
| 21 | `eliminate-target` | Eliminate a target | `^(EliminateSpecific\|ChainEliminateAll_.*EliminateSpecific)` | 57 |
| 22 | `eliminate-all` | Eliminate all | `^(EliminateAll\|ChainEliminateAll)` | 64 |
| 23 | `board-ship` | Board a ship | `^BoardShip` | 3 |
| 24 | `hunt` | Hunt animals | `^KillAnimals` | 5 |
| 25 | `missing-person` | Missing person | `^MissingPerson` | 12 |
| 26 | `refuel` | Refuel a ship | `^(ShipRefueling\|RefuelBeacon)` | 66 |
| 27 | `maintenance` | Maintenance | `^(Handyman\|InteractionOrStateMachineCheck\|RepairO2Kiosk)` | 48 |
| 28 | `salvage` | Salvage | `^Salvage` | 36 |
| 29 | `scan` | Scan | `^ScanEntities` | 10 |
| 30 | `pvp` | PvP | `^PVP_` | 4 |
| 31 | `revive` | Revive beacon | `^ReviveBeacon` | 1 |
| 32 | `story` | Story or one-off | `^(Tutorial\|Phase[23]\|Battaglia_Story\|SOO2\|TSG_\|RCD_\|DataDownload\|RecoverEncryptedData\|CreateUplink\|SandboxCriminalKills)`, and the one template named by a GUID | 37 |

The counts add up to 2,276 and are the reads' [game]. **They are the test**: the builder's per-shape
counts equal this column on this build (UP-R11). Where an expression as written here gives another
count, the count stands and the Worker reports the expression it needed. On a later build a template
no row fits takes the id `other` ("Other"); the builder counts them in `_meta`, and its check fails
when they pass 2 % of the released contracts.

#### 5.3.5 Families

**A family** is the pickable unit: every contract of one giver, one shape, one setting (ship, foot,
vehicle or none) and one side of the law. Its key is
`<giver>/<shape id>/<setting or "-">/<lawful, unlawful or "-">`, the giver through `names.norm()` with
spaces as hyphens, `-` for no giver and for a side of the law that is null.

- **A figure of a family is the span over its contracts**, `[lowest, highest]`, nulls passed over;
  null when no contract has the figure.
- **A flag of a family** (`marks.from_start`, `do_not_harm.*`, and whether a contract has an
  `escape`, a `partial_pay`, a deadline: `has_deadline`) is `"all"`, `"some"` or `"none"` over the
  contracts that carry the field, null when none carries it. A page words "some" as "some", never as
  yes.
- **`pay_kind`:** a family's `pay_kind` is the sorted list of its contracts' kinds, null with none.
- **`tiers`** counts the family's contracts by tier word; empty when none carries one. A pick's
  `up_to` narrows a family to its contracts at or below that tier in the order of `tiers`; the
  contracts with no tier word are then left out. `RefData.family_span(key, up_to)` gives the family's
  figures over that part, so a card for "Ship bounty, up to Hard" reads the ranks, the risk and the
  reputation of those contracts and not of the whole ladder. Three things stay the whole family's
  on such a card, because no contract row carries them: `ladder`, `offered`, and `site` (a summary
  of the sites table). `RefData.family_group(key, up_to)` counts, over the same part, the contracts
  the record rates not soloable (§5.4).
- **`site`** is the family's summary of §5.3.7, null for a family with no on-foot contract.

#### 5.3.6 Where a contract is offered

`offered` and `system` come from the 20 locality records, worded by this table (data in
`briefs.hand.json` `localities`); a locality the table lacks is left out and counted in `_meta`.

| Locality record | System | Worded |
| --- | --- | --- |
| `Stanton`; `Stanton1` to `Stanton4` | Stanton | "Stanton"; "Stanton 1" to "Stanton 4", each with the body's name from `locations.json` |
| `Nyx` | Nyx | "Nyx" |
| `Pyro`; `Pyro1`, `Pyro2`, `Pyro3`, `Pyro5`, `Pyro6` | Pyro | "Pyro"; "Pyro 1" and so on |
| `RegionA` | Pyro | "Pyro A: Pyro 1, Pyro 2, their L-points and Pyro 3's L3 to L5" (27 members) |
| `RegionB` | Pyro | "Pyro B: Pyro 3 and its L1, L2 and L4" (21 members) |
| `RegionC` | Pyro | "Pyro C: Pyro 4, Pyro 5 and its moons" (32 members) |
| `RegionD` | Pyro | "Pyro D: Pyro 6 and its L1 and L2" (15 members) |
| `PyroAndNyx`, `StantonAndNyx`, `StantonAndPyro`, `StantonPyroNyx` | each system named | the systems, joined |

#### 5.3.7 Sites: in the open or indoors, and who stands there

The user asked to know, before taking an on-foot contract, whether it is in the open and whether
people who are not enemies stand at the site [user]. The records answer by **site**, not by
contract: a family spans many sites, and the server picks one for each place a contract sends the
player to (one for most contracts, two to four for a chain or a contract in waves) `[verify]`.
So the facts are keyed by site, a family says only how many of its sites share a fact, and a held
contract shows a fact only when every site it can still be at agrees.

```json
"sites": {
  "Example_Outpost_Site_001": {
    "name": "Remote Outpost near ~mission(NearbyLocation)", "system": "Stanton",
    "setting": "surface", "types": ["Bunker"],
    "where": "indoors", "where_src": "type tag",
    "own": {"groups": 7, "factions": {"Unlawful_Outlaws": 7}, "not_hostile": false}}}
```

- **A site row** is one `MissionLocationTemplate` an on-foot contract can pick (227 on this build),
  keyed by the record's name. `name` is its name text with the server's filler left in; `setting` is
  "surface", "space" or null from its `LocationSetting` tag; `types` its type tags.
- **`where`** is `"indoors"` when the site carries an interior type tag (`"where_src": "type tag"`).
  The interior tags are data, `briefs.hand.json` `interior_tags`, paths under `Missions/LocationType/`
  with a tag below one counting: `Bunker`, `DrugBunker`, `Cave`, `Station`,
  `DistributionCentres/Sublocations/Interior_SurfaceRooms` and `RockcrackerDungeon/Sublocations`
  [game for the tags; that such a tag means indoors is a method, `[verify]`]. On this build 34 of the
  227 sites carry one (`Bunker` 20, of which `DrugBunker` 9; the distribution centers' interior rooms
  9; the Rockcracker sublocations 5; `Cave` and `Station` none), and the count of sites under each tag
  is pinned (`sites_by_interior_tag`), so a tag that gains its first site shows after a patch.
  **A distribution center's other sublocations are not interior:** the records file them apart, under
  `Exterior_Wings` (20 sites; four are named "Exterior Zone 2") and `FOB` (3 sites, "Security
  Compound") [game]. Nor is a tag that only says a cave or bunker is near (`HasCaveNearBy`,
  `Outpost/HasMissionCaves`, `Outpost/HasXSBunkers`).
  `where` is `"open"`, `"indoors"` or `"mixed"` from **`briefs.hand.json` `sites`** where an entry
  matches the site's key (`{"match": "^Example_Outpost_XS_[0-9]{3}$", "where": "open", "src": "[game]
  <the source, in words>", "n": 54}`, `"where_src": "hand"`), the hand entry winning; any other word
  stops the run. Every `match` is closed (`^...$`), no two entries reach one key and none reaches a
  site with an interior tag, so the order of the list never matters; `src` starts with `[game]`,
  `[seen <date>]`, `[told <date>]` or `[ref <source>]`, an "open" entry's with `[game]` or `[seen
  <date>]`; `n` is the number of keys the entry matches on the build it was read on (the builder
  ignores it; the tests `SiteEntries` in `tests/test_reference.py` compare it and hold the rest). So a
  site's `where` is one of three words, or null. **`"mixed"`, shown "Partly indoors"** (the user's
  word, 2026-12-08), is open ground and an enclosed part of the place's own, enclosed meaning cut off
  from that ground (reached through a shaft, an elevator, an airlock or a cave mouth, or a building
  complex); one enclosed container is enough, and the word does not say how much of the place is
  enclosed (T468's plan, section 3). **Otherwise it is null, with a null `where_src`**, and every
  reader treats null as unknown: a family counts the site under none of the three words, a held
  contract that can be at it says "?", and the page shows "Site: ?". **"Surface" is not "in
  the open"** (a bunker is a surface site), a site with no interior tag is not thereby open, and
  neither is an exterior wing: its tag puts it outside the main building, which does not say the
  fight is under open sky. "Open" needs a source that says it of the place.
- **`own`** is the site's own people, from `locationData.autoSpawnSettings[]`: `groups`, the number
  of spawn groups; `factions`, the groups by faction, keyed by the Faction record's short name
  (`Unlawful_Outlaws`; the display names collide and some are placeholders), with `"?"` for a group
  whose faction does not resolve; and `not_hostile`. **A group's faction** is its `factionOverride`
  when it has one; else the one faction (`SEntityComponentHostilityParams.factionSC`) shared by every
  entity class with that component whose tags hold all of the group's `positiveCharacterTags` and
  none of its `negativeCharacterTags`; else it does not resolve. The `AI/Faction/<x>` tag by its name
  gives no record (there is no Faction record named Outcasts, Pirates or Salamanders) [game]; that
  the server draws a group's people this way is a method `[verify]`. On this build 231 of the 1,829
  groups on the 227 sites have an override and 16 do not resolve [game, the review's read].
  **`not_hostile`** is true when any group's faction has a default reaction to the player other than
  Hostile (`Faction.<x>.defaultReaction`: 60 factions, 15 of them Hostile [game, read by stage FW2b
  and pinned]), false when every group's is Hostile, and null otherwise (no group is known to be
  other than Hostile, and one does not resolve). It is the faction's default, not the contract's
  word on who the enemy is: a contract can send the player against people whose faction is Neutral
  by default. `own` is null for a site with no own people (21 of the 227).
- **A contract row's `sites`** is the sorted list of site keys its location searches can pick. A
  **mission-location property** is one whose value is a location and whose name, without regard to
  case, contains `missionlocation` or is `location` (`BP_MissionLocation`, `MissionLocation_BP`,
  `BP_MissionLocation_Wave1`, ...); its value holds `matchConditions[].tagSearch[]` with positive and
  negative tags, matched against each site's tags. **The list is the union over every
  mission-location property that has a search**: a chain or a contract in waves has one per place
  and the player goes to each (29 contracts have several, 15 of them with different lists). It is
  filled for the contracts that spawn people and no ships (141 on this build). **It is null**, and
  the contract says "?" for its site, **when any of those searches finds no site** (32 of the 141,
  in each of which every search finds none: their site comes from a parent location or produced
  tags, which the read did not follow `[verify]`), and when the contract has no searched
  mission-location property (none on this build). The contract's other location properties (the
  nearby place its text names, a parent location, a drop-off, a pick-up) are not its site and are
  not read. A mission-location property with **no search** (an empty slot, on 6 contracts) names no
  site and has no people of its own in the records; it adds nothing and is counted
  (`site_slots_no_search`) `[verify: what the server puts in it]`. By size the 109 lists are counted
  in the buckets 1, 2, 3, 4-9, 10-49 and 50+ (`site_lists`): 24, 4, 1, 25, 55 and none on this build.
- **A family's `site`**: `{"sites": 37, "indoors": 5, "mixed": 3, "open": 0, "own_not_hostile": 37,
  "no_list": 4}`: over the different sites of all its contracts' lists, how many are indoors, how
  many partly indoors (`"mixed"`), how many open, how many have own people who are not hostile.
  `no_list` counts **every contract of the family whose
  list is null, sub rows included** (as the family's `contracts` count includes them), whether or
  not the read considered it. It is null for a family none of whose contracts spawns people and no
  ships. The contract table words each as all, some or none, or "?" ("Indoors at 5 of 37 sites"), by
  §5.4's flag rule, in which a contract with a null list is a member whose site is unknown.
- **A held contract's site** is one lookup, `RefData.site_for(internal, text)`: of the contract's
  `sites`, those whose `name` fits the place the objective names (§6.2's `where.text`; the filler
  `~mission(...)` fits any text; compared through `names.norm()`), or all of them while no objective
  has named a place. It answers `{"candidates": 12, "where": "indoors", "mixed", "open" or None,
  "own_people": True or False or None, "own_not_hostile": True or False or None}`, **each fact only
  when every candidate has the same non-null value** (candidates "open" and "mixed" give None).
  `own_people` is whether the site has people of
  its own (its `own` is not null); a site with none has nobody who is not hostile, so its
  `own_not_hostile` is False, a known fact, and `own_people` is what tells "nobody of its own" from
  "its own people are hostile". With a null `sites` it answers None.

The stage that builds this (FW2b) also **fills the hand file**: an entry only where a source the
Worker reads and names says a site kind is in the open or indoors (the game's own location records,
a wiki page read and cited, a note in this repo's docs); nothing from a guess at a name. FW2b left
`sites` empty, so every site without an interior tag read "?". **T468 filled it** (build
4.10.201.48085, read 2026-12-08): 15 entries, each reading a class of sites from what the place is
built of, the containers placed at the site's template in the level data (open-air modules,
ground-level rooms and headquarters, a cellar, a cave, a bunker, an underground facility, a
station-kit interior), read by `reference/site_places.py`. An outpost's headquarters and its other
ground-level buildings never count as enclosed; a data center's lab building and a distribution
center's outer wing buildings do [told 2026-12-08, the user's answer to the plan's Q2]. On this
build `where` is "open" on 128 sites, "mixed" on 55, "indoors" on 37 (34 by type tag, 3 by hand)
and null on 7 (templates with no placed place to read); 186 read by hand. The four counts are pinned
(`expect.counts` `sites_open`, `sites_mixed`, `sites_indoors` and `sites_hand`). A held contract
whose candidate sites disagree, or that can be at one of the 7, still reads "?" ("Site: ?").

No site marks its own people as allies, so the brief never says "allies stand here" from a site. It
says what the records hold: the site's own people and whether their faction is hostile by default,
and the contract's own do-not-harm flags (§5.3.2).

#### 5.3.8 The encounter: who a contract brings

Filled from the spawn description properties (stages FW2c and FW2c-b). For ships (`MissionTargets_BP`,
`TargetSpawnDescriptions_BP`, `HostileShipSpawnDescriptions_BP`, `ShipsToSpawn_BP`, `AcePilot_BP`,
`DefendingShips_BP` and the other properties of type `ShipSpawnDescriptions`: each a list of groups
with a `Name`, each group a list of ship slots, each slot a list of weighted options with `tags`,
`negativeTags` and `concurrentAmount`):

```json
"encounter": {"groups": [{"name": "Target", "ships": [1, 1], "faction": ["Criminal"],
                          "class": ["VeryEasy", "Easy"], "skill": [40, 60]},
                         {"name": null, "ships": [2, 4], "faction": null, "class": null,
                          "skill": null}],
              "groups_more": 0,
              "classes": [["EXMP_Bomber_PU_AI_CRIM", "EXMP_Fighter_PU_AI_CRIM"], null],
              "classes_src": "tags, unverified"}
```

- `ships` is the span of the group's count (per slot, the least and the most `concurrentAmount`
  among its options, added over the slots); `faction` the `AI/Faction/<x>` tags among its options,
  sorted; `class` the `AI/Ship/CombatClass/<x>` tags, in the scale's order (VeryEasy to VeryHard,
  then Super and EndGame, which the options also carry [verify: the records give those two no
  place]); `skill` the span of the `AI/SkillDefinitions/Description/HumanPilot<nn>` tags. `faction`,
  `class` and `skill` are null with no such tag, and `name` is null when the record's is empty. A slot
  with no option is no slot, and a group with no slot is left out. At most 6 groups are kept, the
  first as the records order them; `groups_more` counts the rest (a contract has at most 18 on this
  build, and 166 contracts have more than 6).
- **`classes` is kept and never drawn.** It is a list beside `groups`, one entry per kept group in
  the same order (group names repeat within a contract and some are empty, so a map by name cannot
  hold them). An entry is the group's ship classes as keys of `ships.json` (the class codes the log
  prints; display names repeat across variants), sorted, at most 12, or null. The rule behind it is
  an assumption, since the spawner's own rule is not in the client's files:
  - An option's **selecting tags** are its positive tags outside five families that tell the spawner
    what to do with the ship and not which ship: `AI/CargoManifest/`, `AI/Ship/SpawnFlags/`,
    `AI/Spawning/Identifier/`, `AI/SkillDefinitions/`, `AI/CrewManifest/`. The same five are ignored
    among its negative tags.
  - An option **resolves** to the classes whose entity tags hold every selecting tag and none of the
    negative tags. It does not resolve when it has no selecting tag, when a selecting tag is carried
    by no class, or when no class fits.
  - A group's entry is the union over its options when every option resolves and the union has at
    most 12 classes, and null otherwise. It is never an empty list: an option the rule cannot
    resolve is the rule's failure, not a statement that nothing spawns, and a list without that
    option's ships would read as complete.
  - `classes` and `classes_src` stand only when at least one kept group has a list.

  On this build 583 of 606 different tag sets resolve, 18 fit no class and 5 name a tag no class
  carries; 1,413 of the 2,542 kept groups have a list. The table carries it so that check K14 can
  compare the lists with the ships the log shows destroyed (only against groups that have a list); a
  view words a class name only after `views.ENCOUNTER_CLASSES_CHECKED` is turned true by an Architect
  who has read K14's notes.

For people (the properties of type `NPCSpawnDescriptions`: `BP_SpawnDescriptions`,
`NPCSpawnDescriptions_BP`, ...; each a list of groups, each group a list of weighted options with an
`autoSpawnSettings`): `"encounter": {"people": {"groups": 6, "most": 18, "at_once": 12, "factions":
["Example Gang"]}}`.

- `groups`: the groups with at least one option.
- `most`: no more than this many people come from the contract's own groups over its whole course:
  per group the largest `maxSpawns` among its options (one option is picked), added over the groups.
- `at_once`: no more than this many of them are alive at one time: the same with
  `maxConcurrentSpawns`.
- Both count people, and `minGroupSize` / `maxGroupSize`, which say how many arrive together, are in
  neither [game: the records' own group names, "CQC x 3", agree with `maxSpawns` on 2,449 of 2,612
  named options and with the product only where `maxSpawns` is 1; verify: the spawner's code is not
  in the client's files].
- A figure counts only as a whole number from 0 up (a `maxSpawns` of -1 is none). An option whose
  own figures contradict each other gives neither figure: `maxConcurrentSpawns` above `maxSpawns`,
  or a `minGroupSize` of 1 or more above either. A total with an option that gives no figure is null
  and reads "?". So where both stand, `at_once` is never above `most`.
- `factions`: the `AI/Faction/<x>` tags among the options' character tags, sorted; null with none.
- The people a site itself holds (§5.3.7, `own`) are not in these figures.

On this build both figures stand on 150 of the 168 contracts with people and are equal on every one;
`most` is null on 18 and `at_once` on 17.

A contract with both kinds carries both keys. Filled on 837 contracts for ships and 168 for people
on this build, 27 of them with both.

Each different encounter is written once in the table's `encounters`, under a key made from its
content ("e" and the first 10 hex digits of the SHA-1 of the object as JSON with sorted keys); a
contract row's `encounter` is the key, and a sub row carries its parent's. On this build 377
encounters: 290 with ship groups (in 256 different group lists) and 87 with people only.

#### 5.3.9 Pay

What a contract pays comes from the first of these that has it; the page says which:

| Order | Source | Worded | On this build |
| --- | --- | --- | --- |
| 1 | the log's own "Awarded" line for the held contract [seen] | "15,250 aUEC" | legacy hauls |
| 2 | the record's fixed figure (`pay_kind` "fixed") [game] | "50,250 aUEC" | 409 contracts |
| 3 | **SCMDB's estimate**, fetched to this PC (§11, Q6: the user's decision) [ref] | "est. 15,000 aUEC", with "est.: SCMDB, Dec 5" once on the block | where SCMDB has the contract |
| 4 | nothing | "?" | the rest |

The estimates are a local table, **`dashboard/data/reference/pay.json`** (git-ignored, like the
prices), written by `python dashboard/reference/build_reference.py --fetch-pay` (stage FW2e), the
second step of the builder that goes online, and only with that flag:

```json
{"_meta": {"source": "SCMDB", "fetched": "2026-12-05", "build": "4.10.201.48085",
           "change": "13220821", "file": "merged-4.10.3-live.13220821.json",
           "join": "internal name", "joined": 1759, "of": 1763},
 "pay": {"BHG_ShipBounty_Example_Hard_03": 15000}}
```

- The step reads `https://scmdb.net/data/game-versions.json`, takes the dataset whose change number
  equals the installed build's (`build_manifest.id`), saves both files as received under
  `dashboard/data/reference/scmdb/`, and writes one figure per contract it can join [ref: the
  project's notes on SCMDB's files, Nov 2026; the stage reads the files' shapes again before it
  builds on them]. With no dataset for the installed build it writes nothing and says so; it never
  falls back to another build's.
- **The join** is by the contract's internal name, which SCMDB's rows carry (`debugName`, and a
  `debugNames` list on a row that stands for several), and by nothing else: a row that does not join
  that way gets no figure. A title is not a key (many contracts share one), and the game-side tables
  hold no record id to join on. `of` counts every row of `briefs.json` whose `pay_kind` is
  "calculated" (1,763 on this build, sub rows included), `joined` those that got a figure. On the run of 2026-12-06,
  1,759 joined: 2 are named by no row of SCMDB's and 2 by rows that disagree with each other, and
  those 4 show "?" [seen].
- **The floor.** With fewer than 95 % of `of` joined (`PAY_FLOOR`) the step writes nothing, leaves
  the earlier `pay.json` as it is, says why and exits non-zero: a changed shape of SCMDB's file must
  not replace good figures with none.
- **A figure** counts only as a whole number from 0 to 100,000,000 aUEC (`PAY_MAX`); anything else
  is no figure for that row.
- The test that reads this PC's own `pay.json` skips when the file is absent or of another change,
  and fails, not skips, when the file is there and its `_meta` has no `change`.
- `RefData.pay_estimate(internal)` answers a figure only when `pay.json`'s `change` equals
  `contracts.json`'s: **after a patch the old estimates go quiet** until the step is run again.
- Nothing of SCMDB's is ever tracked: its license text contradicts itself, which is why DP-6 kept its
  rows out of git. This use is DP-6 widened by the user for one thing, the way UEX's prices are used:
  local, dated, named on the page. The request carries a generic client name and nothing else.
- A family's `pay` in the contract table is the span of its contracts' figures by this order
  without the log, each contract giving the record's figure, else the estimate; "?" with none. **The
  span is worded "est." when any figure in it is an estimate** ("est. 12,000 to 45,000 aUEC"), and
  only then: a span speaks for every contract of the family and is as known as its least known
  part, so it carries "est." even where a record's figure is one of its ends (three families on
  this build [seen]). A single contract's figure from the log or the record never carries it. The
  same holds for a card's `pay` over a family's part.

#### 5.3.10 The law table, the size, the lookups

- A second small table, **`dashboard/reference/law.json`**, from the same build (stages FW2d and
  FW2d-b). `infractions`, keyed by the crime's English name, the name a "Crime Committed: <name>"
  notice prints: `{"name", "felony", "fine_x", "lifetime", "record", "src"}`. The 43
  `InfractionDefinition` records carry 40 names: records that share one ("Trespassing (Second
  Degree)" is three records) are one entry with `record` null, each record in `same_name`, and a
  figure they disagree on null. `felony` is the record's `isFelony`: true, false, or null where the
  record does not set it (15 records, 13 names). `fine_x` is its `escalatedPaymentFineMultiplier`, by
  that name the multiplier of an escalated fine. `lifetime` is its `lifetime`, **in a unit neither
  the records nor the game's text name**: 168 on 40 of the 43 records, a week if it is hours
  `[verify]`, so no view words it (ruling U58). `jurisdictions`, keyed by the name an "Entered <name>
  Jurisdiction" notice prints (inferred: none has been seen in a log): `{"name", "enforces",
  "parent", "respects_parent", "record", "src"}`. `enforces` is the crimes the jurisdiction's own
  record lists, sorted; the crimes of a parent it respects are not merged in `[verify]`. What a
  jurisdiction overrides on a crime's figures is not kept, only counted by field in
  `_meta.counts.overrides` (two on this build, both Klescher's fine multipliers): an override of
  `isFelony` would make `felony` wrong inside that jurisdiction, and a check that runs on every build fails when one
  appears. A jurisdiction's `infractionSets` are empty on all 13 and counted in
  `_meta.counts.infraction_sets`; a check on every build holds the count at 0, since a set would be
  crimes `enforces` does not list.
- **`ships.json`'s `fit`** (stages FW2d and FW2d-b): where a class's default loadout puts its stock
  weapons and shields. It says where each sits, which the records give, and never who fires it,
  which they do not (rulings U56 to U61):

  ```json
  "fit": {"guns": [], "racks": [{"size": 4, "n": 4}], "shields": [{"size": 3, "n": 2}],
          "turrets": {"guns": [{"size": 5, "n": 2}, {"size": 3, "n": 4}], "racks": [], "unlisted": 2}}
  ```

  Each list is `{size, n}`, the largest size first, `[]` for none. `guns` and `racks` are the guns
  and the missile racks (a ground vehicle's missile launcher among them) on mounts outside every
  turret; that such a gun is the pilot's is an inference `[verify]`. `turrets` holds the same two
  kinds inside a turret (its record has a seat, or an interaction link), and `unlisted`: how many
  items that are a turret or sit inside one the loadout lists with nothing under them while their own default loadout holds guns
  (point-defense turrets, door guns), whose guns are in no list. `shields` is every shield
  generator; a ground vehicle's is size 0. Rocket pods, bomb racks, mining and salvage tools and
  everything under a carried vehicle are in none of them. The rule is the same for a ship and a
  ground vehicle and looks at neither the crew nor the kind. **A row has no `fit`** where the class
  has no default loadout, or where the walk cannot say: an XML loadout, an item with no record, a
  counted item with no size, an item listed with nothing under it whose own default loadout holds a
  counted item (for a turret or an item inside one: a rack or a shield), or a loadout that nests
  deeper than the walk reads (FW2d-b's review, T423). On this build 1,008 of the 1,099 rows have one; `_meta.counts` holds `fit` and `no_fit`
  by reason. The example is the Anvil Liberator.
- Size (T6): each builder stage measures the file and what `RefData` gains in memory with it read,
  and sets the table check's bound from the measurement: the bound is the stage's measured size plus
  15 %, rounded up to 50,000, and never above 2,500,000; the estimate is under 2.5 MB on disk with
  the sites and encounters `[verify]`. `RefData` reads it once per service run, as every table.
- Memory (T6): the service reads the brief table at its start, for the contract catalog, and keeps
  it. Measured by FW3's review on 2026-12-06, as the service's **private working set**, steady in a
  `scdash.py run` with this PC's tables and no game followed: 32.3 MB on `main` before the stage,
  35.9 to 37.0 MB with it (the slim table 2.1 to 2.7 MB, the two catalogs' bytes 0.25 MB, and what
  the allocator keeps of the read's peak) [seen by the review]. That cost is accepted, and the read
  is not put off to the first lookup: the catalog's `rev` belongs in the first payload, a picked
  family or a held contract asks for the table within seconds of a start anyway, and a read of 0.2
  to 0.4 s would land inside a board build. The build history's 30 MB for the service (its §9, of
  2026-11-27) was passed before FW3: `main` stood at 32.3 MB with this plan's FW4, FW1 and FW2a
  already in it. **The line for this plan's stages is 45 MB of private working set** (§11, M19), as
  `/api/status` reports it, read 10 s after the start of such a run. A service stage that reads a
  new table or builds a catalog measures before and after and reports both, says where more than 2
  MB went, and stops and reports if it would pass the line (UP-R61).
- `RefData` gains: `brief(internal)` (the contract row joined with its family, or None),
  `family(key)`, `family_span(key, up_to)`, `family_group(key, up_to)`, `ladder(key)`,
  `site_for(internal, text)`,
  `families_awarding(blueprint_key)` (§7.9), `pay_estimate(internal)`, `infraction(name)`,
  `has_briefs()`, and from stage CB1 `stock_fit(cls)` (the class's `fit` as `ships.json` has it, a
  copy, or None; ruling U83). Each answers None for what the tables lack and never raises. A contract the brief
  table lacks has no brief; nothing is inferred from its name.

### 5.4 The catalogs

T277's ore catalog stays as it is. Three more, each built once at the service's start from the
tables, kept as bytes, with a short hash `rev` handed to the board in `hints` (T277 §4.4's way): new
module `scdash/catalogs.py`. Each answers 503 `{"error": "the catalog could not be built: <type>"}`
when it could not be built, and the page says so in the table's place.

**`GET /api/catalog/contracts`**: one row per family.

```json
{"schema": 1, "rev": "a41c07", "est_from": "SCMDB, Dec 5",
 "families_text": "170 families in this build's table",
 "rows": [{"key": "bounty-hunters-guild/ship-bounty/ship/lawful", "pickable": true,
           "giver": "Bounty Hunters Guild", "shape": "Ship bounty", "view": "combat",
           "setting": "Ship", "law": "Lawful", "contracts": "76", "systems": "Pyro, Stanton",
           "rank": "Applicant to Hunter", "rank_min": 0,
           "tiers": [{"tier": "VeryEasy", "word": "Very easy", "contracts": "12", "group": "none"},
                     {"tier": "Hard", "word": "Hard", "contracts": "16", "group": "none"}],
           "solo": {"text": "Manageable alone", "worst": 4},
           "group": "none", "group_text": null, "group_tone": null,
           "risk": {"text": "Ship could be lost", "worst": 6},
           "site": null, "marks": "From the start", "window": null,
           "rep": "+25 to +250", "pay": "est. 12,000 to 45,000 aUEC", "pay_from": "estimate",
           "blueprints": "2 pools, 25 to 100%", "harm": null}],
 "filters": {"view": ["combat", "cargo", "mission", "mining", "salvage"],
             "setting": ["Ship", "On foot", "Vehicle"], "law": ["Lawful", "Unlawful"],
             "system": ["Nyx", "Pyro", "Stanton"]}}
```

- `rank` is the band of ranks the family is offered to, in the ladder's words. **It is the
  requirement only**: nothing says whether the user meets it (§11, Q4).
- `tiers` lists the tier words the family's contracts carry, in order, each with its count; empty
  for a family with none. A picked row offers "up to: <word>" from this list, "any" first.
- `solo` is the word of the family's highest mental-load step and that step (`worst`); null when no
  contract of the family is rated.
- **Group content.** A contract is *not soloable* when its `mental`, its `risk` or its `skill` is
  step 7: each of the three scales names help or a group at that step in the record's own words
  ("Insane complexity NOT soloable", "Without help Player and Ship die", "PvE PvP large group
  action eg warzone"; the user plays alone and wants anything that says it needs help marked: the
  lead's ruling, 2026-12-06). The knowledge scale's step 7 ("Basically a Dev") names none and is not
  read. A contract none of whose three is at 7 is *rated* when all three are whole numbers from 1
  to 6 and *unrated* when any of them is null: a contract rated on one scale and null on another is
  unknown, not soloable only if a scale it does carry is at 7. A value outside 1 to 7 (the scales'
  eighth word, "No content like this yet", or a 0) is no rating and counts as null (the lead's
  ruling). (On this build the three are null together, on 572 rows, and no value is outside 1 to 7
  [game].) `group` says how much of the family is not soloable, by the flag rule below,
  and `group_text` words the share: "6 of 76 not soloable", and "1 of 12 not soloable, 3 not rated"
  where the family also has unrated contracts; null when none is not soloable. Each entry of
  `tiers` carries the same `group` over that tier's own contracts. A family that holds such
  contracts beside others reads `"solo": {"text": "Insane complexity NOT soloable", "worst": 7},
  "group": "some", "group_text": "6 of 76 not soloable"`, with `"group": "all"` on its "Super"
  tier. A family is **group content** exactly when its `group` is `"all"`: `"pickable": true`
  still, listed last, and hidden by the table's "Solo" filter, which is on when the table opens
  (§11, M4). A `"some"` family is never hidden or moved: the page marks its row with `group_text`,
  and the tier choices whose `group` is "all" or "some". **`solo.worst` is not the test**: `solo`
  is the mental scale's cell alone. On this build, of the 170 families, 2 are group content (each
  of one contract), 22 hold such contracts beside others, 133 hold none and 13 are "?"; 133 rows
  are not soloable (116 by `mental`; 17 more by `risk` or `skill`) [game]. The counts come from one
  lookup, `RefData.family_group(key, up_to)`: `{"of": 76, "at": 6, "unrated": 0, "tiers": {"Super":
  {"of": 6, "at": 6, "unrated": 0}}}` over exactly the contracts `family_span(key, up_to)` covers,
  None where that answers None. (Stage FW3 built all of this on `mental` alone; stage FW3b reads
  the three scales.)
- **The flag rule**, for every three-word flag of this catalog (`group`, and the site cell's
  four): over the members it is about, `"all"` when every member has the fact, `"some"` when at
  least one does and not all, `"none"` only when every member's fact is known and none has it, and
  `"?"` otherwise, which includes no member at all. An unrated contract, a site whose fact is null
  and a contract with no site list are members whose fact is unknown: one of them keeps "all" and
  "none" from being said.
- `site`, on a family with on-foot contracts: `{"sites": "37", "indoors": "some", "mixed": "none",
  "open": "none", "own_not_hostile": "all", "no_list": null, "text": "Indoors at 5 of 37 sites",
  "own_text": "The site's own people are not hostile by default at all 37 sites"}`
  (§5.3.7): the four words by the flag rule over the different sites its contracts' lists name,
  worked out from
  those lists and the sites table (the family's own `site` counts do not hold the unknowns; a test
  on the real table makes the two agree). `no_list` is the family's own `site.no_list` in words
  ("4"; null for 0): its on-foot contracts whose search found no site, each an unknown member for
  all four words. It is read from the family's record and never counted from the rows, because a
  contract that is not on foot has a null list too. A family whose on-foot contracts all lack a
  list still has a cell (`sites` "0", the four words "?", `text` "Site: ?"); `site` is null only
  for a family whose `site` in the table is null (no on-foot contract). (Stage FW3b; FW3's cell has
  no `no_list` and passes the unlisted contracts over.) `own_text` words `own_not_hostile` over the
  listed sites ("... at all 37 sites", "... at 22 of 43 sites", "The site's own people: ?"), null for
  "none" (stage CB1, ruling U89).
- `harm` is the family's do-not-harm flags in words ("Allies: do not harm", "Civilians: do not harm
  on some", allies first, joined by "; "), null with neither (stage CB1, ruling U89). `group_tone`
  is "warn" where `group` is "all" or "some" on a family whose setting is on foot
  (`catalogs.GROUP_WARN`; the user's choice of the Combat design, `DECISIONS.md` VW-36), else null:
  on this build no on-foot family is group content, so no row is toned [seen 2026-12-08]. The
  catalog's `families_text` says its size ("170 families in this build's table"). A Combat card
  (§7.1) is this row's wording over a part of the family, with its `contracts_text` ("41
  contracts", "1 contract").
- `window` is "Delivery window" where every contract of the family has a deadline, "Delivery window
  on some" where some do, null where none does. No figure (§5.6).
- `pay` and `pay_from` ("record", "estimate" or null) are §5.3.9's; `est_from` names the estimates'
  source and date once for the table, null when no estimate is loaded.

**`GET /api/catalog/goods`**: one row per commodity that has a price.

```json
{"schema": 1, "rev": "77b2e0", "prices_from": "UEX, newest Dec 3", "goods_text": "124 goods with a price",
 "rows": [{"key": "Titanium", "pickable": true, "legal": null,
           "buy": {"price": "7,100", "at": "Example Mining Outpost", "system": "Stanton", "date": "Dec 2", "value": 7100},
           "sell": {"price": "9,400", "at": "Example City", "system": "Stanton", "date": "Nov 26", "value": 9400},
           "margin": {"text": "+2,300 a SCU", "value": 2300},
           "at": {"examplecity": {"buy": null, "sell": "9,400", "sell_date": "Nov 26"}}}]}
```

`buy` is the lowest dated buy price anywhere and `sell` the highest dated sell price anywhere, each
null when the table has none; `margin` is their difference, absent when either is missing; `at` maps
each place key to that terminal's own prices (the page's "here" column), and beside each figure
that is there the day of that figure's own row (`buy_date` beside a `buy`, `sell_date` beside a
`sell`, in words such as "Dec 1", and neither beside a null figure; DK2, stage CG1b). `legal` is true, false, or
null when the price table does not say; on this build it is null on every row, the price table's
builder keeping neither stock nor a legal flag (T7). `prices_from` names the source and the newest
day among the figures, as the ore catalog words it: over every figure the catalog holds, the `at`
entries' with the rest. `goods_text`, after `prices_from`, is the table's top line, "124 goods with a
price" ("1 good with a price" for one row), null with no row (DK3, stage CG1b). With `prices.json` missing: 200 with no rows, and `prices_from` and `goods_text` null. "Sold here" keeps a row whose `at[<here>].buy` is not null, "Bought
here" one whose `at[<here>].sell` is not null (ruling U111; `<here>` is the picks block's
`goods.here`, §5.5).

**`GET /api/catalog/blueprints`**: one row per player blueprint, from `reference/blueprints.json`
(§7.9): `{"key", "name", "kind": "Ship component", "slot", "time": "28 min", "needs": "Agricium
4.28, Tungsten 1.7", "min_quality": "600", "value_time": 1710, "from": "3 contract families",
"from_n": 3}`; `from` counts the contract families whose reward pool holds the blueprint, "?" while
the brief table is missing. Built in stage AC1 (Dec 10). `time` under an hour is whole minutes
("28 min"); from an hour, hours and the minutes in two digits ("2 h 05 min", never "2:05", which beside
a clock reads as a time of day; T580, AK1).

### 5.5 The payload

P1's `picks` block keeps every key it has, `catalog_rev` (the ore catalog's) among them. It gains
three list groups, **never null** (an empty group is the shape below with `items: []`), `pin`, which
**is null with nothing pinned**, and `catalog_revs` for the three new catalogs:

```json
"picks": {"...": "P1's keys, unchanged",
  "contracts": {"items": [{"key": "bounty-hunters-guild/ship-bounty/ship/lawful",
                           "giver": "Bounty Hunters Guild", "shape": "Ship bounty",
                           "up_to": "Hard", "up_to_word": "up to Hard"}],
                "text": "Picked 4:10 PM", "left_out": 0, "max": 6},
  "goods":     {"items": [{"key": "Titanium"}], "text": "Picked 4:11 PM", "left_out": 0, "max": 6,
                "showing": "picks", "plan_goods": [], "can_switch": false,
                "here": "examplecity", "here_name": "Example City"},
  "crafts":    {"items": [{"key": "qdrv-s03-example-drive", "name": "Example Drive"}],
                "text": "Picked 4:12 PM", "left_out": 0, "max": 4},
  "pin":       {"mission": "0f3a9c1e-0000-4000-8000-00000000c0de", "title": "Verified Bounty: Example Target",
                "text": "Pinned 4:20 PM", "waiting": false, "dropped": false},
  "catalog_revs": {"contracts": "a41c07", "goods": "77b2e0", "blueprints": "c9d310"}}
```

`goods.here` is the user's place as the goods catalog's `at` keys it (the price table's place key),
null where the user is at no place the price table trades at; `here_name` its name. The goods
table's "here" columns and its two "here" filters read it (stage CG1b; ruling U111).

`pin.waiting` is true while the pinned contract is not held in this session and is still a carried
row (§6.4): it then leads nothing. A pick's `up_to` the family's tiers lack is dropped from the item
(the family stays picked) and counted in `left_out`. Every text goes through the scrubber and
`board.MAX_TEXT`; the build stays pure.

`view.name` gains `contracts` and `crafting`; `view.rule` gains `contracts`, `bought` and `operator`.
Each view's new model keys are in §6 and §7. No existing key is renamed or removed.

**A view name counts only once its page exists.** `contracts` and `crafting` are not in
`plan.VIEWS`, and rule `contracts` cannot fit (`rules.TRACKER_ON = False`), until the page stage that
draws the view lands and turns each on in the same commit (TR2, AC3). Until then no rule and no hand
pick can send the page a view it would draw with Now's renderer.

### 5.6 Time: two figures, and why nothing counts down yet

The records hold two different figures, and the first version of this plan took them for one
[game, §3.2]:

- **`expected`** (`timeToComplete`): how long the designers expect the work to take; the pay
  calculation uses it. Present wherever pay is calculated. **Not a deadline.**
- **`deadline`** (`MissionDeadline`, auto-end): the delivery window after which the contract fails
  by itself, with the game's reason "Delivery Window Expired". Present only on contracts with a
  hauling objective (986 on this build) and on one satellite contract. The game shows its own timer
  when 15 of the unit are left.

Neither figure's unit is stated anywhere in the records or the game's text, and the log has no
clock for either. Whether the window counts from acceptance (T2) is not known. So:

1. `briefs._meta.units` holds null for both. **While a unit is null no view words that figure.** A
   contract with a deadline says "Delivery window: ?" in the tracker's row and on Cargo; a contract
   without one says nothing about time. `expected` is not drawn at all until its unit is known.
2. **Check K8 is how the unit is learned** (§8). It comes up only when a contract's end line carries
   the time-out reason: the `Reason[...]` of the `<EndMission>` line equals the game's text for that
   contract's end reason ("Delivery Window Expired" for a haul) [verify: the reasons seen in the
   logs are English phrases, so the time-out should print as one; none has been seen]. K8 notes the
   event time since the contract's accept beside the record's figure read as minutes and as seconds.
   A contract that failed for any other reason does not come up.
3. A unit is written into `briefs.hand.json` `units` (and so into `_meta.units`) by an Architect,
   after reading K8's notes from **two** such ends that agree on the unit and on counting from the
   accept. The row then says "Delivery window: 300 min" with no clock.
4. A countdown ("ends about 5:12 PM") is built behind one constant, `views.DEADLINE_CHECKED =
   False`, turned true by the same hand at the same time. Until then `time.ends_ms` is null.

### 5.7 The rules, in order

`RULES` after T277 and this plan; new rows in bold. No existing row moves.

| Order | Rule | View | Fits when | Context key |
| --- | --- | --- | --- | --- |
| 1 to 6 | `no_game`, `menu`, `downed`, `travel`, `leg`, `sell` | as today | as today | as today |
| 7 | **`contracts`** | `contracts` | `rules.TRACKER_ON` is true; two or more active contracts whose views differ (at least two of combat, cargo, mission, mining, salvage among them); **no pin stands**; and **no active contract has been worked since the newest accept** (below) | `contracts:<the active mission ids, sorted, hashed>` |
| 8 | `contract` | the contract's view | any active contract; the leading one is **the pinned contract while the pin stands**, else **the contract worked last, when that was after the newest accept**, else the most recently touched | `contract:<mission id>` as today |
| 9 | `ship` | the ship's one job | as today | as today |
| 10 | **`operator`** | `mining` or `salvage` | seated in an own ship whose table job is null, and the band's MODE cell gives the operator word Mining or Salvage (never on "?", never on a stale or absent model) | `ship:<vehicle id>:<operator word>` |
| 11 | `sold_here` (T277) | `selling` | T277 §4.9 | `now:<here>` |
| 12 | `refinery_here` (T277) | `refinery` | T277 §4.9 | `now:<here>` |
| 13 | **`bought`** | `cargo` | in the game world; no plan run current; no active contract; the state's `bought` fact is set (§7.5: a successful commodity buy this session with no successful sale of the same commodity after it), at most `BOUGHT_HOLD_S` (7,200 s of event time) old | `now:<here>` |
| 14 | `else` | `now` | always | as today |

**When the tracker comes up by itself, and when it steps aside** (the user's decision, §11 Q1). It
comes up when contracts of different kinds are held and the log has not yet shown which one is being
worked. It steps aside by itself as soon as the log does: from then rule `contract` shows the worked
contract's own view. A pin is optional and does the same at once.

- **A pin stands** when `picks.pin` names a contract that is active in the state. A waiting pin
  (§6.4) does not stand.
- **A contract is worked** by an event on it that shows the user doing it: an objective notice (new,
  complete, failed, withdrawn) or an objective push whose state is completed. The state keeps each
  contract's `worked_t`, the event time of the last such event. **The accept's own first objectives
  are not work:** an event on a contract within `ACCEPT_BURST_S` (60 s of event time) after that
  contract's accept does not set its `worked_t`.
- The condition: no active contract has a `worked_t` later than the newest accept time among the
  active contracts. So accepting a haul while a bounty is held brings the tracker up; flying to the
  bounty and getting its next objective brings Combat; accepting a third contract brings the tracker
  again; finishing the worked contract while two of different kinds remain brings it again.
- The leading contract is the pin's, else the one worked last since the newest accept, else the most
  recently touched (`rules.leading`). The rule changes only when the tracker shows instead.
- A view picked by hand over the tracker stays until the set of held contracts changes (the key).
- That a first objective always comes within 60 s of its accept is `[verify]`: check K13 notes the
  gap for every accept, and `ACCEPT_BURST_S` is set from what the recordings show.

Why this order. `contracts` stands above `contract` because it answers the one case where `contract`
guesses. With every held contract of one view (three hauls), `contract` shows that view, which lists
them all (§7.3). `operator` stands below `ship` so a ship with a job keeps it. `bought` is a variant
of Now, like T277's two, and carries Now's key, so a view picked by hand survives it; it stands last
of the three because a sale or a refinery stop here is the newer evidence. The limits are counted in
the log's event time, never the wall clock, so a replay chooses the same views.

`operator` reads the model the rules already get for the seat (`Facts.readouts`), the one the band's
MODE cell is drawn from. Its operator word is the dashboard's own tracker's (`operatormode.py`): it
follows the rig's knob presses and the seat's list of modes, and reads "?" until a press is seen. It
is not a reading from the game, and nothing of it enters the state (§11, Q2).

### 5.8 The routes

Changing routes (each with the token, the `Origin`, one `Content-Type` and the exact-fields rule of
the existing ones; each an operation of `service.apply_user_op`; each refusal leaves the user block
byte for byte as it was). **P1's three routes are not touched**: `POST /api/picks/ores`,
`/api/picks/place` and `/api/picks/show` keep their bodies and answers.

| Route | Body, exactly | Does | 400s (`{"error": ...}`) |
| --- | --- | --- | --- |
| `POST /api/picks/group` | `{"group": "contracts" or "goods" or "crafts", "items": [...]}` | sets that group's whole list and stamps `at`; for goods sets the group's `over` to the current plan key | `no such group: <name>`; `items must be a list of at most <n>`; `no such <thing>: <key>` (the key cut to 40 characters and scrubbed); `<key> is listed twice`; `no such tier for <key>: <word>`; 409 `the <table> table is missing: nothing to pick from` |
| `POST /api/picks/group/show` | `{"group": "goods", "show": "picks" or "plan"}` | for the goods group what P1's `/api/picks/show` does for ores: `"picks"` sets the group's `over` to the current plan key, `"plan"` sets it to null | `no such group: <name>` (any group but goods); `show must be one of: picks, plan` |
| `POST /api/picks/pin` | `{"mission": "<mission id>"}` or `{"mission": null}` | pins an active contract, or clears the pin; answers the existing 503 while the log is being caught up | `no such contract held` (no id: review T453) |
| `POST /api/contracts/dismiss` | `{"mission": "<mission id>"}` | takes a carried contract (§6.5) out of the tracker until the log names it again | `no such carried contract` |

Reading routes: `GET /api/catalog/contracts`, `GET /api/catalog/goods`, `GET /api/catalog/blueprints`
(no parameters, the form `GET /api/catalog` has). A crafting timer uses the existing quick-timer
route; no new one.

### 5.9 The game plan beside hand choices

The plan stays the default, and nothing here writes it (DP-7).

| Where | The plan speaks when | Then |
| --- | --- | --- |
| Mining's cards | T277: a run or objective gives targets | T277's switch |
| Cargo's goods | the current run has a `trade` block | the plan's trade line shows; picked goods show only after "Show my picks" (the goods group's `over`), one click back |
| Combat | the current run is of kind `combat` | its ship note shows above the ship's own facts; briefs and picked families show as without a plan |
| Legs and "next" | a run is current | as today: rule `leg` and the leg's `do` stand above everything this plan adds |
| `bought`, and T277's two rules | a run is current | they do not fit (T277's Q7 answer, kept for `bought`) |
| `operator` | a run is current | fits either way, as `ship` does |
| The tracker | never: the plan has no contract list | - |

### 5.10 The page's parts every activity shares

How they look is a Designer's; what they must do:

- **One catalog table, four catalogs.** T277's mockup now draws the ore table from one list of
  columns (§12, change 4, taken): a layer over the view region, a draft in the page sent in one
  request, sorting by a click on a head, filters, rows that cannot be picked shown and marked, a
  ticked row never hidden by a filter (T277 §4.6, all of it). The contract, goods and blueprint
  tables are that component with other columns.
- **The desk panel's "Picked" section** is a list of groups (§12, change 5, taken): ores and place
  (T277), contract families, goods, blueprints, the pin; each with a way to its table and a "Clear".
- **Cards of what is picked** follow T277's rule for giving way: a kind of line is dropped from every
  card at once, the first card's name and first figures never.
- **Every contract block on every view** gains one line, "Contract 1 of 3 · pinned" or "Contract 1
  of 3", which opens the tracker when clicked.
- **An estimate is always worded as one**: "est." before the figure, and the source with its date
  once on the block or the table.
- **A page that meets an older service** (no new keys, a 404 on a catalog) draws the views as today
  and offers no table for that group.

### 5.11 When something fails

| Failure | What happens |
| --- | --- |
| `briefs.json` missing or not JSON | every `brief` is null and no brief line is drawn; the contract catalog answers 503; picked families are kept, not shown; `POST /api/picks/group` for `contracts` answers 409. Contracts are still tracked from the log. |
| `briefs.json` without its `sites` or with null encounters (built before FW2b, FW2c) | the site and encounter lines are absent or "?"; nothing else changes. |
| `pay.json` missing, unreadable, or of another build | no estimate: pay shows the log's or the record's figure, else "?". |
| `law.json` missing | a crime notice shows as today, with no detail line. |
| `prices.json` missing | the goods catalog has no rows; every price line is absent; goods picks are kept, not shown. |
| `blueprints.json` missing | the blueprint catalog answers 503; the Crafting view says the table is missing. |
| A brief's field is null (the record has none, or a unit is not known) | that line is absent, or "?" where the Designer's brief gives it a fixed place. Never a zero. |
| A contract the brief table does not have (a new build's contract before the tables are rebuilt) | tracked from the log with no brief; counted once in `data/unmapped.json` as today. |
| The pinned contract ends | `picks.pin.dropped` true; the service removes the pin; the rules choose again. |
| A session starts and the pinned contract is not held in it | the pin waits while its mission id is a carried row (§6.4), and is dropped when it is neither held nor carried. |
| A push line with a state word this build does not know | counted under its word in the state's `unknown_states`; no contract or objective changes on it. |
| A summary that cannot be read (the ledger) | skipped and counted in one log line. |
| The telemetry model is stale or absent | `operator` does not fit; the views that read it show what they show today. |
| A model part raises | as today: the part is left empty and named in `problems`; each new block is built in its own guard. |

## 6. The contract tracker

### 6.1 What it is for

One screen with every contract held: what each asks next, how far it is, what it pays, where it
leads. At a glance from the seat: how many are held, which one the dashboard is following, and the
next thing each one wants. It is a new view, **`contracts`**, named "Contracts" in the page's list
of views (the desk panel's "Show a view", after "Mission").

### 6.2 The model

```json
{"view": "contracts",
 "head": {"held": 3, "text": "3 contracts held", "kinds": "2 hauling, 1 bounty", "pinned": true},
 "held": [
   {"id": "0f3a9c1e-0000-4000-8000-00000000c0de", "n": 1,
    "title": "Verified Bounty: Example Target With A Long Name at Example Mining Facility Tertiary Yard",
    "giver": "Bounty Hunters Guild", "kind_name": "Bounty", "view": "combat", "setting": "Ship",
    "status": "active", "leads": true, "pinned": true, "pinnable": true, "can_pin": true,
    "accepted": {"text": "Accepted 4:30 PM", "ms": 1795738200000},
    "objective": {"text": "Neutralize Example Target", "count": "Objective 2 of 3"},
    "no_objective": null,
    "progress": {"done": 1, "open": 2, "failed": 0, "text": "1 of 3 done"},
    "where": {"text": "Example Yard", "from": "objective"},
    "time": null,
    "payout": {"pay": "est. 15,000 aUEC", "pay_from": "estimate", "rep": "+100 with Bounty Hunters Guild",
               "blueprints": "25%: one of 12 in Example pool", "partial": null},
    "brief": {"law": "Lawful", "shape": "Ship bounty", "solo": "Manageable alone",
              "risk": "Ship could be lost", "group": null, "needs": "Journeyman or higher",
              "marks": "From the start", "site": null},
    "unmapped": false}],
 "more_held": 0,
 "est_from": "SCMDB, Dec 5",
 "note": null,
 "carried": {"text": "Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one.",
             "rows": [{"id": "7b20e1aa-0000-4000-8000-00000000beef", "title": "Direct Bulk Cargo Haul",
                       "giver": "Covalex Shipping", "kind_name": "Hauling", "progress": "0 of 2 done",
                       "pinned": false}],
             "more": 0},
 "last": null,
 "ended": {"rows": [{"title": "Courier Run", "giver": "FTL Courier", "end": "Complete",
                     "text": "4:52 PM", "pay": "15,250 aUEC"}], "more": 2},
 "history": {"text": "Last 7 days: 14 completed, 1 failed, 2 abandoned", "at_least": false,
             "by_giver": [{"giver": "Covalex Shipping", "done": 8}], "pay": "61,000 aUEC printed by the log"}}
```

- **`held`**: every active contract of the state, at most 8 rows (`more_held` counts the rest): the
  leading one first (the pinned one while its pin stands, §6.4), then the most recently touched.
  `leads` marks it: the one rule `contract` would follow, always the first row. `pinnable` is false
  for a contract held without a mission id (its id "title:<title>", which the pin route never
  takes; decided with the route's own test, review T453 finding 5), and the page draws no Pin on
  it; `can_pin` is false while the log is being caught up (`hints["caught_up"]`) and wherever
  `pinnable` is. The 8 is the most rows a frame draws, not a promise that every frame draws 8:
  §6.6, "When the region is short".
- **`objective`, `progress`** come from the objectives the state keeps from the log's notices and
  pushes (§6.3), as today's contract block does. `progress.text` is null with no objective seen.
  With no open objective the row's `no_objective` says which is true: "No objective in the log yet"
  when none of the contract's objectives has been seen (about half the hauls, §5.7), "No open
  objective in the log" when those seen are all done, failed or withdrawn; null beside an
  `objective`.
- **`where`** is the place an objective names, read by one fixed rule: the newest objective, open
  ones first, whose text is a stop the existing stop patterns parse (the stop's place), or begins
  with one of the lead-ins seen in the logs, "Go to ", "Return to " or "Clear " (the rest of the
  text) [seen 2026-12-05, 10 notices]. Else null. Nothing is taken from a marker or guessed from the
  giver; a new lead-in is added to the list when a log shows one.
- **`time`** is null for a contract with no deadline in its brief; with one it is `{"window": true,
  "text": "Delivery window: ?", "ends_ms": null}` until §5.6 gives a unit and a clock.
- **`payout.pay`** by §5.3.9's order, with `pay_from` "log", "record" or "estimate", and null (drawn
  "?") with none; `est_from` names the estimates' source once, null when no row shows one. `rep`,
  `blueprints` and `partial` are the record's, null without a brief. A contract block's own
  `reward` key (the log's printed amount, today's) is kept as it is.
- **`brief`** is null for a contract the brief table lacks. `needs` is the record's band of ranks in
  the ladder's words ("Journeyman or higher" only when the band reaches the ladder's top, else
  "Journeyman to Hunter", "Journeyman only"; null when every rank is offered it), the requirement
  only. `group` is "Not soloable" when the contract's mental load, risk or skill is step 7. `site`,
  on an on-foot contract, is §5.3.7's lookup in words: `{"where": "Indoors", "own": "The site's own
  people are hostile by default", "candidates": "12 sites"}`, each part "?" where the candidate
  sites do not agree on it; `own` is worded from the lookup's `own_people` and `own_not_hostile` by
  §7.2's five lines.
- **`ended`**: this session's ended contracts, newest first, at most 6; `end` is the log's completion
  type in a word: Complete, Failed, Abandoned, Withdrawn. `pay` is the log's printed amount only.
- **`carried`**, **`history`**: §6.5; each null when it has nothing.
- **`last`**: null while the game is live; with no game running, the state's still-active contracts
  in the carried row's shape (§6.6), the pin's row first, marked `pinned` (it stands, it does not
  wait: §6.4).
- **`note`** is the line "The contract table is missing: no briefs." while the brief table is
  missing, else null.
- The longest values: a title of `board.MAX_TEXT` characters (the game writes target and place names
  into titles), a giver of 32 characters ("Highpoint Wilderness Specialists"), 8 held rows, 6 ended,
  6 carried (the pin's row first).

### 6.3 What the state gains for it (stage FW4)

Two lines the dashboard does not read yet are in 4.10.3 logs [seen 2026-12-05]. Their shapes, with
invented ids (the third is read today and is shown because the first two are matched against it):

```text
<ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id 0f3a9c1e-0000-4000-8000-00000000c0de - objective_id 5d2b7a10-0000-4000-8000-0000000000a1 - state MISSION_OBJECTIVE_STATE_INPROGRESS - created 1 - flags=ShowInLog|ShowProgress| [Team_GameServices][Missions]
<MissionEnded> Received MissionEnded push message for: mission_id 0f3a9c1e-0000-4000-8000-00000000c0de - mission_state MISSION_STATE_COMPLETED [Team_GameServices][Missions]
<EndMission> Ending mission for player. MissionId[0f3a9c1e-0000-4000-8000-00000000c0de] Player[<handle>] PlayerId[<n>] CompletionType[Complete] Reason[Mission Ended] [Team_MissionFeatures][Missions]
```

They become two new events, `objective_upserted` (mission id, objective id, state word, the flag
words) and `mission_ended_push` (mission id, state word). **The `<EndMission>` line prints the
player's handle and id: no event, sample or test keeps either**; a sanitized sample line carries the
placeholders above.

| Line and word | Seen | What the state does |
| --- | --- | --- |
| `<ObjectiveUpserted>`, `MISSION_OBJECTIVE_STATE_INPROGRESS` | 64 | counts the objective id under `in_progress` |
| `<ObjectiveUpserted>`, `MISSION_OBJECTIVE_STATE_COMPLETED` | 3 | counts it under `completed`; **completes the objective of that id when a notice gave the state the id**, as an "Objective Complete" notice would; counts as work (§5.7) |
| `<ObjectiveUpserted>`, any other state word | 0 | counted under the word in `unknown_states`; nothing else |
| `<MissionEnded>`, `MISSION_STATE_COMPLETED` | 2 | the contract ends as completed, unless an end line already ended it |
| `<MissionEnded>`, any other state word | 0 | counted in `unknown_states`; **the contract does not end on it** (its `<EndMission>` line or its notice ends it) |
| `<EndMission>`, `CompletionType[Complete]` (reason "Mission Ended") | 2 | completed, as today |
| `<EndMission>`, `CompletionType[Abandon]` (reason "Player left") | 4 | abandoned, as today |
| `<EndMission>`, any other type | 0 | as today's parser maps it [ref]; its `Reason[...]` text is kept on the ended contract for K8 |
| any push naming a mission the state does not hold | | counted; nothing changes |

- **A contract ends once**, on whichever end line comes first. No push came for an abandon in the
  logs, so the `<EndMission>` line stays the one that ends those.
- Per contract the state keeps the pushes as counts by distinct objective id (`pushes:
  {"in_progress": 3, "completed": 1}`) and `worked_t` (§5.7). The pushes' ids are the notices' ids
  (49 of 67 share both ids with a notice in the same log); a push for an objective no notice named
  (a hidden one, mostly) is counted and not drawn.
- `unknown_states` (a word to a count, at most 20 words) goes into the session summary, so a new
  state word is seen in the first log that carries one.
- Nothing else changes in how a contract is opened, classified or trimmed.

### 6.4 The pin

The log does not say which contract the user is working [ref], so with several held the dashboard
follows the one worked last since the newest accept, else the most recently touched
(`rules.leading`). A click on a row's pin says it instead: `POST /api/picks/pin`.

- **The pin stands** while its contract is active in the state. It is then the leading contract for
  rule `contract`, for every activity view's contract block and for Travel's and Now's contract
  lines, and rule `contracts` does not fit.
- **The pin goes when its contract ends**: the log shows the end, `picks.pin.dropped` is true and the
  service removes it.
- **Across a launch the pin waits.** A new session starts with nothing active. While the pinned
  mission id is a carried row (§6.5) the pin is kept and `picks.pin.waiting` is true: it leads
  nothing, and it stands again the moment the log names that mission id as held. It is dropped when
  the id is neither active nor carried once the log is caught up (the carried row aged out, was
  dismissed, or the log showed the contract's end). So if contracts do outlive a launch (T3, not
  seen), the pin is not lost at each one.
- **With no game running the pin stands as it stood.** The state is still the last session's and
  the pinned contract is still active in it: `picks.pin.waiting` is false, and its row under "As the
  last session ended" is marked pinned and no more. The pin starts to wait when the next session
  starts (above). Only a carried row is ever marked as waiting, and the page takes the word from
  `picks.pin.waiting`, as the desk panel does.
- The carried ids reach the pick's code as a hint, `hints["carried_ids"]`, empty until the ledger
  exists (FW5); until then a pin is dropped at a session start, which nothing can show yet.
- The user can clear the pin at any time. A pin is the same kind of thing as a view picked by hand:
  it lasts while its subject does.

When 5.0's stream carries the tracked contract and that reading has been seen on LIVE
[5.0, provisional], the reading may lead where nothing is pinned; that is a later change, not built.

### 6.5 What survives a restart, and the ledger

- **A restart of the service** in a session loses nothing: the state is rebuilt from the session's
  log, and the pin is in the user block.
- **A new launch of the game** resets the state. Whether a held contract outlives a launch is not
  seen (T3). So the tracker says only what the files say: a new pure module, `scdash/ledger.py`,
  reads the earlier sessions' summaries when the service starts and when a session starts, newest
  first, **until it has passed one that ended more than 7 days before** or has read 200 files (each
  at most 1 MB; a larger or unreadable one is skipped and counted), and hands the board a `ledger`
  hint:
  - **carried**: the contracts still active at the end of the newest earlier session in which the
    user was in the game world, if that session ended less than 72 hours ago. They are drawn in
    their own group with the time that session ended, never among the held, and no rule reads them.
    One leaves the group when the current log names its mission id (it is then held, or ended), when
    the user dismisses it (`POST /api/contracts/dismiss`), or when a later session takes that
    session's place.
  - **dismissed** ids are kept in the user block as `tracker: {"dismissed": [<mission id>, ...]}`:
    at most 30; an id that is no longer a carried row is taken out when the carried rows change, and
    past 30 the oldest goes first.
  - **history**: contracts completed, failed and abandoned in the last 7 days, the four givers with
    the most completed, and the pay the log printed. **It counts the earlier sessions' summaries and
    the current session's own ended contracts**, which the board adds from the state, so a contract
    finished a minute ago is in it. When the files read do not reach back 7 days, `at_least` is true
    and the text says "Last 7 days, at least: ...".
  - **bought** and **ships**: §7.5 and §7.12.
- Summaries gain, per contract: the mission id, the internal name, the giver, the status at the
  session's end, the accept and end times and the objective counts; an older summary without them
  gives no carried rows and counts in the history by what it has.

### 6.6 States

| State | What shows |
| --- | --- |
| Nothing held, nothing carried | "No contract held", the history line when there is one, and the way to the contract table ("What I'm after"). |
| Held contracts | the rows, the leading one marked. |
| Only carried contracts | the carried group and the line that says they are not confirmed. |
| The brief table missing | rows from the log alone; one line: "The contract table is missing: no briefs." |
| Catching up on a large log | the rows so far; pins cannot be set (the existing busy mark). |
| No game running | the state's still-active contracts (the state is the last session's, as its summary has it), in the key `last`, under "As the last session ended, <time>"; `held` is empty and the head reads "No game running"; the carried group shows only when that session never reached the world. |
| A part failed | that part absent, named in `problems`, as on every view. |
| Unknown | pay, the delivery window, where, the site: "?" where the design gives the figure a fixed place, else absent. |

**When the region is short.** How many held rows a region draws differs by frame and by the lengths
of the titles and objectives (with 8 held at the longest values the mockup drew 8 in portrait with
the terminal's band off and 3 in landscape with the terminal's column and the hand-pick bar [seen in
the mockup, 2026-12-06]), so no limit of the model can be the fit. The page's fit decides, as on
every view. The head with its count and the leading contract (its marks, title and objective) are
always drawn. A held row is drawn whole, with its title and its objective line, or counted. A held
row is counted away only when the region cannot hold it with every other unit that may give way
dropped, the rows at the end of the model's order first (what still fits in the room left is then
put back, as on every view), and one line, "+N more held", says how many are not drawn: N is
`more_held` and the rows the fit put away, so the head's count is always the rows drawn and N
together. The carried group, the group of `last` and the ended group count the same way into their
own "+N more", and each is drawn with at least its first row or not at all (a carried group's first
row is the pin's while one waits, and that group is always drawn).

### 6.7 How it is reached, and when it comes up by itself

By hand: the desk panel's "Show a view" list (`VIEW_LIST` in `web/app.js`; the page has no other
list of views), the "Contract 2 of 3" line of any contract block, and the pin's row in the desk
panel's "Picked". By itself: rule `contracts` (§5.7): when contracts of different kinds are held,
nothing is pinned, and the log has not shown one being worked since the newest was accepted; it
gives way to that contract's own view as soon as the log does (§11, Q1). A view picked by hand over
it stays until the set of held contracts changes.

### 6.8 How it ties to the activity views

One function, `views.contract_row(ctx, c)`, makes a row; `views.contract_block` gains from it `n`,
`of`, `pinned`, `time`, `payout`, `brief`, `line` and `est_from`. The leading contract is one
function too, `views.leading_contract(ctx)`, which asks `rules.leading`: the pin while it stands,
else the contract worked last since the newest accept, else the most recently touched. Now and
Mission show it; Combat, Cargo, Salvage and Mining each show the leading contract when it is of
their kind, else the most recently touched of their kind, and the rest as the line that opens the
tracker.

### 6.9 Not shown

Offers on the contract board (the log has them as notices with no contract behind them); a
countdown (§5.6); reputation as a figure the game holds (never logged); the user's rank (§11, Q4);
shared and party contracts' other members.

### 6.10 The design to build

The user chose the tracker's design from stage TR-D's captures on 2026-12-06 [user]: the leading
contract is one full card whose next objective is the view's largest text, and every other held
contract is a row of one pane (`DECISIONS.md` VW-19); a row that does not lead carries a short
brief on one line (VW-20). The design is tracked in `design/updates/tracker/`: `TRACKER.md` (the
layout, what wins and what gives way, how many rows fit each region, the rules a build could get
wrong, the markup), `tracker.css` and the captures. Drawn and measured in a mockup: nothing of it
is built or seen on the panel. No count of the model was lowered: 8 held, 6 carried, 6 ended.

In the model's keys, the short brief is `brief.law`, `brief.shape`, then `brief.group` when it is
set, else `brief.solo`; the card's brief, and a block's on another view, is `law`, `shape`, `solo`,
`group`, `risk`, `needs`, `marks`. A null part is left out; the page joins the parts and words
none.

The page marks by a key, never by comparing a word of the model: `brief.unlawful` and
`brief.group` say which parts of a brief are drawn strong, and an ended row's `tone` gives its end
word its color (§6.2).

## 7. Activity by activity

Each entry: the hand choices; the views and rules; trackers, alerts and timers; the data with its
label; what shows as "?"; what the recorder checks (the K numbers are in §8); questions for the user
(answered, in §11). Numbers follow §4.

### 7.1 Ship combat

- **Hand choices.** Contract families from the contract table (view Combat, setting Ship), each
  with an optional hardest tier, and the pin. With a combat run current in the plan, its ship note
  stays on top.
- **View: Combat, in a ship.** New model keys:
  - `brief`, for the combat contract the view shows: a key of Combat's model beside the contract
    block, null without a brief row (ruling U85). The block's own `brief` (TR1's) is the one-line
    brief; this one adds `caption` ("From the game's records"), `group` (`{"text": "Not soloable",
    "tone": "warn"}` or null: the block's word on a line that never gives way; toned on an on-foot
    contract only, plain in a ship, the user's choice of the Combat design, `DECISIONS.md` VW-36),
    `expect` (ruling U86), and on foot `site`, `marks` and `harm` (§7.2, ruling U88). Every line is
    an object with its `tone`, null or "warn", set from the record's fact through one table,
    `views.COMBAT_WARN` (ruling U87, `DECISIONS.md` VW-37); a "?" is never toned, but for the on-foot
    site line's (§7.2).
  - `expect`, the lines the record supports, each `{"kind", "name", "text", "tone"}`: the wave line
    ("3 waves"), the escape line ("The target can escape"), one line per kept encounter group in the
    records' order ("Target: 1 ship, Criminal, Very easy to Easy, pilot 40 to 60", §5.3.8; **no ship
    class is named**), on foot the people line, the partial-pay line last ("Partial pay for partial
    work"); at most 10 (`views.MAX_EXPECT`), `expect_more` the groups the table did not keep. The
    page's fit counts what a region cannot hold. A group's own name is the record's, in the tag's
    words; a faction reads by the game's own name where its text has one ("XenoThreat",
    "Headhunters"), in the tag's words where it has none (`catalogs.faction_words`, `DECISIONS.md`
    VW-36). An `expect` line is never toned.
  - `after`, with no combat contract and families picked: up to 3 cards `{"key", "giver", "shape",
    "setting", "up_to", "law", "unlawful", "contracts", "contracts_text", "needs", "solo", "group",
    "group_text", "risk", "rep", "pay", "pay_from", "blueprints", "systems", "offered", "marks",
    "encounter", "site", "harm"}` with four tone keys (`group_tone`, `site_tone`, `site_own_tone`,
    `harm_tone`), and `after_more`, each figure over the part of the family the pick's `up_to`
    leaves (§5.3.5), but `offered`, which is the whole family's. `catalogs.family_card` makes a card
    with the catalog row's own wording functions, so a card and its row never differ in a word, and
    sets no tone; Combat's model adds `up_to` and the tones (ruling U89). `needs` is "Needs <rank>",
    that part's lowest rank ("Needs Tracker"), null at the ladder's first step: the requirement,
    with nothing about the user's own rank (§11, Q4). `group` and `group_text` are §5.4's two over that part, from
    `RefData.family_group(key, up_to)` and the catalog's own two wording functions: the word ("all",
    "some", "none" or "?") and the share ("5 of 41 not soloable"; null when none of the part is so
    rated). Beside `solo`, the part's worst word, they keep a family that is mostly soloable from
    reading only "NOT soloable". `offered` is whole pieces joined by "; ", at most 160 characters,
    then "; +N more". `encounter` is one line over the part: the factions and the classes' span for
    ships, the largest count and the factions for people, never a count of ships; a count of the
    part that is unknown is said ("People: up to 20, some ?", "People: ?"). `site` and `harm` are
    the catalog row's (§5.4). A card is toned only on a family whose `setting` is on foot:
    `site_tone` where its site cell's `indoors` is "all" or "some", `site_own_tone` where its
    `own_not_hostile` is, `harm_tone` where `harm` is not null, `group_tone` where `group` is (ruling
    U87, `DECISIONS.md` VW-36 and VW-37); a card's `marks` and a "Partly indoors" site are never
    toned.
  - `after_est_from`: the estimates' source and day ("SCMDB, Dec 5") when a card shows an
    estimate, else null.
  - `tally.recent`: the last 3 of `{"what": "Destroyed", "ship": "Cutlass Black", "text": "4:41 PM",
    "tone": null}` (Destroyed, Crippled, Lost; `tone` "bad" on "Lost"), from the log's vehicle lines
    and the ship table (`State.tally_recent`, ruling U90).
  - `ship.fit`: the class's stock fit, from `ships.json`'s `fit` (§5.3.10): `{"guns": "2x S5, 2x
    S4", "missiles": "4 racks", "shields": "2x S2", "from": "stock, from the game's records"}`;
    **null** for a vehicle whose row has no `fit` (the key is always there in a ship; ruling U90). `guns` and `missiles` word the row's `guns` and
    `racks`, the mounts outside turrets. An empty `guns` reads **"none"** when the class's turrets
    hold no guns either (`turrets.guns` empty and `turrets.unlisted` 0) and **"turrets only"** when
    they do, with no figures: the user's answer (§11, Q8), on the Liberator and on a Tumbril Storm
    alike. An empty `missiles` reads "none", or "turrets only" when `turrets.racks` is not empty (an
    Anvil Ballista): the same two words, carried over to missiles by this plan (§11, M22). The
    turrets' own figures are not shown, and nothing on the page says who fires a turret. `shields`
    reads "none" for an empty list, and a size is worded as the record gives it: a ground vehicle's
    shield generator of size 0 reads "1x S0" (the Ursa Medivac). What is fitted now is not known:
    the stream names only the weapon preset.
  - `law.crime`, after a crime notice, on Combat's `law` only (ruling U90; every other view's `law`
    is unchanged): `{"name": "Homicide", "text": "Felony", "felony": true, "when": "4:41 PM"}`, from
    the newest crime row of the state's law list and `law.json` [game], found by `RefData.infraction` with the name the notice prints. `text` is "Felony" where
    the record sets the flag, "Misdemeanor" where it clears it ("Operating a Stolen Vehicle"), and
    null where the record leaves it unset ("Battery (First Degree)"; 13 of the 40 names) or the
    table lacks the crime. How long a crime stays is not shown: the records give a `lifetime` of 168
    on 40 of 43 crimes and name no unit (§5.3.10).
- **Rules.** `contract` (with the pin) and `ship`, as today. The M80 has the job; the Corsair's pilot
  guns make it a combat ship too, but its table job is null, so Combat comes there by contract or by
  hand. The pilot seats of the Liberator, Perseus and Ironclad Assault have no guns (root `CLAUDE.md`
  §11).
- **Alerts.** Today's law alerts stand, and so does the one for entering hostile territory (amber,
  2 minutes; built with the first build's stage 3, the game's own notice text [game], never seen in
  a log; ruling U82). **Not built: alerts from the stream's hit,
  missile and shield lights** (the user's decision, §11 (b)). **Timers:** none.
- **Shows "?" or nothing.** Pay where no source has it; kills inside a contract; the targets' ship
  classes; hull and shields (no reading on 4.10; the cells stay absent until 5.0's are read on
  LIVE); missiles and ammunition aboard.
- **The recorder** gains the tally's three numbers, whether a brief is drawn, and the count of held
  contracts in the page's projection, and two words on a destroyed-vehicle log entry (`by_user`,
  `own`). Checks K4 (the first kill by the user settles the tally's unverified side), K11 and K14.

### 7.2 On-foot combat and missions

- **Hand choices.** Families with setting On foot. The table's columns answer what the user asked to
  know before taking one [user]: **in the open or indoors**, **when enemies are marked**, and **who
  stands at the site**. Each is read from the records by site (§5.3.7) and shown for a family as
  all, some or none of its sites: "Indoors at 5 of 37 sites", "Site: ? (18 sites)", "The site's own
  people are not hostile by default at all 37 sites", "Enemies marked when 34% are left", "Allies: do
  not harm", the catalog's own words (the site cell's `text` and `own_text`, the row's `harm`, ruling
  U89). A fact no record or cited source gives is "?". The site cell's `text` (§5.4) joins the
  counts that are not 0, in the order indoors, partly indoors, open, and says them seven ways:
  "Indoors at 5 of 37 sites", "Partly indoors at 3 of 37 sites", "Open at 4 of 37 sites", "Indoors
  at 5, partly at 3 of 37 sites", "Indoors at 5, open at 12 of 37 sites", "Partly indoors at 3, open
  at 12 of 37 sites", "Indoors at 6, partly at 13, open at 33 of 54 sites"; with no listed site's
  word known it is "Site: ? (37 sites)", and with no listed site "Site: ?".
- **View: Combat, on foot.** `brief` as in 7.1, with the held contract's own site lines, from
  `RefData.site_for` with the place its objective names (the same lookup and words as the block's
  `brief.site`; `where_tone` and `own_tone` beside them, read from the lookup and not from the words,
  ruling U87):
  - `site.where`: "Indoors", "Partly indoors", "In the open" or "?" (only when every site the
    contract can be at agrees). "Partly indoors" is never toned, on the held contract, a card or the
    table (the user's choice of the Combat design, DECISIONS VW-36). `where_tone` is "warn" on an
    on-foot contract for "Indoors" (the user's answer, VW-37) and for "?" (their choice of the
    design, VW-36: this line's "?" is the one toned "?");
  - `site.own`, from the lookup's `own_people` and `own_not_hostile` (§5.3.7): "The site's own
    people are hostile by default", "The site's own people are not hostile by default", "No people
    of the site's own" (no candidate has any), "The site's own people, if any, are hostile by
    default" (some candidates have none, and at none is anyone of its own not hostile), or "?".
    `own_tone` is "warn" on an on-foot contract when the lookup's `own_people` and `own_not_hostile`
    are both true ("not hostile by default"); its "?" is plain;
  - `site.candidates`: how many sites it can still be at ("1 site" once the objective names it and
    one fits);
  - `marks` (`{"text", "tone"}`) and `harm` (a list of such lines) from the contract's own flags
    [game], by ruling U88's table: "Enemies are marked when 34% are left", "Targets are marked from
    the start" or "Targets are not marked from the start"; "Allies at the site: do not harm";
    "Civilians at the site: do not harm". Toned only on a contract whose setting is on foot (the
    user's answer of 2026-12-08, ruling U87, VW-37): `marks` where the record does not mark from the
    start, each `harm` line. A ship contract's lines, when its record has them, are plain.
  - `expect` gains the people line, "Up to 18 people: Example Gang" (§5.3.8). ", 12 at once" follows
    the count only when `at_once` is a figure below `most` (no contract of this build has one). With
    `most` null the count reads "?" ("? people: Example Gang"), and a known `at_once` still follows
    it.
  Hunting contracts are the same view.
- **Rules, alerts, timers.** As today; the crime alerts already cover a friendly hit.
- **Shows "?" or nothing.** Kills on foot (never logged since 4.3); in the open or indoors wherever
  the site has no interior tag and no cited hand entry (most surface sites at first); the site of a
  contract whose search found no site list (32 on this build); whether the game marks anyone as an
  ally at the moment (the records hold flags, not the moment).
- **The recorder:** whether each site line was drawn and with which word; no new check (nothing in
  the log answers them).

### 7.3 Cargo hauling contracts

- **Hand choices.** Families (view Cargo: route and side of the law as filters), and the pin.
- **View: Cargo.** Today it reads only the first cargo contract. New model keys:
  - `manifest`: the stops of **every** active cargo contract, by place (ruling U100): `{"contracts":
    3, "places": [{"place": "Example Station", "here": true, "stops": [{"kind": "dropoff", "what":
    "Titanium", "scu": "12", "done": "0", "text": "Titanium 0 of 12 SCU", "contract": 2, "state":
    "now"}]}], "total": {"scu": "58", "at_least": true, "text": "at least 58 SCU"}, "left": {"scu":
    "46", "at_least": true, "text": "at least 46 SCU still to deliver"}, "grid": {"title", "big",
    "unit", "sub": "?", "fits": null, "tone": null}, "no_stops": 1, "short": 0, "unsized": 0,
    "no_pickup": 2, "notes": [{"kind": "no_stops", "text": "1 contract has no stop in the log yet"}],
    "more": 0}`. A place is told by the names table, else by its own text; a stop's `contract` is
    its contract's place in the tracker's order and its `state` one of "now" (the stop under way),
    "open", "done", "failed"; at most 16 stops over 8 places, `more` counting the rest; `notes` are
    the counts in words. **Every key Cargo had keeps its value** (ruling U98): `stops`, `this_stop`,
    `contract_total` and the top-level `grid` stay the shown contract's. The page shows the
    manifest by place, as here (the user's choice of the Cargo design, `DECISIONS.md` VW-41; filed,
    `design/updates/cargo/CARGO.md`): the stops by place in the pane beside the contract card, from
    one contract on, in the card's stop list's place, under three figures (this stop, still to
    deliver with "in all" under it, the grid's answer). Cargo's empty line reads as VW-41 has it.
  - **The total is only as whole as the log.** Drop-offs are logged on about half the hauls [ref].
    `no_stops` counts the held cargo contracts with no stop logged yet, `short` those whose record
    gives more drops than the log shows, and `unsized` those with an open drop-off whose SCU is not
    known: counted in boxes, or with no unit and no item (ruling U116, on review T501). While any is
    above 0 the total is worded "at least", and the manifest's `grid` says "?"
    and never "fits", or "at least N SCU more than the grid" where that much is already certain.
  - **The grid answers to what is still to deliver** (ruling U115, the lead's): `total` is the
    hauls' whole size, `left` the SCU of the open drop-offs not yet delivered, and the manifest's
    `grid` compares the seated ship's grid with `left`. More than the grid is the one fact Cargo
    tones (`views.CARGO_WARN`; the user, Dec 9: over the grid only, `DECISIONS.md` VW-38), and it
    goes once the load it warns about is delivered.
  - `brief`, a key of Cargo's model beside the contract block (ruling U101), for the shown haul,
    from its record [game]: `caption`, `lines` and `line` ("Interstellar · Bulk · boxes up to 32 SCU
    · 2 drops · partial pay from 26%"), and `orders` with `orders_line` ("Titanium 48 SCU or more,
    Hydrogen 8 to 24 SCU"). The delivery window stays the contract block's own line (§5.6).
  - `pickup`: `{"text": "Pickup: ?"}` whenever the shown contract has no pickup stop logged (ruling
    U102): for a haul the log names no pickup [ref] and the record's place is filled by the server.
- **Rules.** `contract` and `ship` (the Golem OX has the job). The larger holds (Corsair 72, Perseus
  96, Liberator 400, Ironclad Assault 1,440 SCU) have no table job; Cargo comes there by contract.
- **Alerts.** The cargo deck's notices, from the game's own text [game], none seen: "Cargo Transfer
  Complete" green 2 minutes; "Loading Area Obstruction" amber 2 minutes; "Cargo Repossessed" amber 10
  minutes. **Timers:** the delivery window, by §5.6: nothing counts down yet.
- **Shows "?" or nothing.** What is aboard; the pickup place; pay where no source has it (a legacy
  Covalex haul's pay is its record's fixed figure); time left.
- **The recorder:** the manifest's counts (contracts, stops, stops done, `no_stops`) in the
  projection. Checks K5, which also settles the log survey's hauling questions (drop-offs, partial
  delivery, pay), and K8.

### 7.4 Delivery, courier and item recovery

As 7.3. Courier pickups and drop-offs are in the log [seen], so the manifest has both ends. A
count of boxes is the record's item order ("3 items": the least, where the record gives no most);
nothing is read from a template's name (ruling U101: `RefData.brief_row`'s own rule), so the 50
cargo contracts whose record has no `haul` show none (46 of them carry a box count in their name).
Recover-item contracts with a combat
encounter keep their kind from the contract table.

### 7.5 Commodity trading runs

- **Hand choices.** Up to 6 goods from the goods table (buy low, sell high, each price dated). In
  the table (`design/updates/cargo/CARGO.md`) a place's own prices each carry their day; picks the
  price table lacks read as the caption "Not in the price table" with the count; the top line is
  the catalog's `goods_text` (§5.4).
- **The state's `bought` fact** (stage FW4), for the rule and the view: the newest successful
  commodity buy of the session with no successful sale of the same resource after it, `{"commodity",
  "resource", "scu", "price", "per_scu", "at", "t"}`, or None. Reset with the session. The ledger
  carries the last session's open buy as a line, not as the fact.
- **View: Cargo.** New model keys:
  - `goods`, the picked goods as cards (ruling U106; the page draws one to three as full cards
     and four to six as half cards, the user's choice of the Cargo design, `DECISIONS.md` VW-41 and
     PG-17): the goods catalog's row for each
    (`catalogs.goods_card`: `buy`, `sell`, `margin`, each entry with `here`), plus `for_ship` ("est.
    +147,200 for 64 SCU": the margin times the grid of the ship the log has the user in, null without
    one or with a margin of 0 or less) and `at_here` (the price at the terminal the user stands at,
    each figure with its own row's day); `goods_from` names the source and the newest day once;
    `goods_line`, beside `goods_from`, is the line over the cards, "Your picks · 4:11 PM", null exactly when `goods` is `[]` (as Mining's
    `ores_line`; DK1, stage CG1b part M). `for_ship`
    is arithmetic on dated crowd prices, so it is worded "est." like every estimate (§11,
    Q6).
  - `buy_here`, at a commodity terminal with nothing picked: up to 8 rows of what this terminal sells
    with the best margin elsewhere (ruling U107: `{"where", "rows", "more", "from"}`; a row's best
    sell is at another place; the lookup is `RefData.sells(place)`).
  - `trades`: the session's trades, `{"rows": [{"did": "Bought", "what": "Titanium", "scu": "64",
    "amount": "454,400", "at": "Example Mining Outpost", "text": "4:12 PM"}], "spent": "454,400",
    "earned": "601,600", "net": "+147,200", "open": [{"what": "Titanium", "text": "Bought 4:12 PM, no
    sale logged since"}], "last_session": null}`: the log's own figures, added up. A sale's quantity
    stays "as logged". `last_session`, when set, is `{"what", "text"}`, the `text` naming what was
    bought: "Last session: bought 64 SCU of Titanium at Example Mining Outpost, Dec 7, no sale
    logged", a piece left out where the ledger's hint has none (DK4, stage CG1b part M). (Named `trades`, not "ledger": the ledger is the cross-session module of §6.5.)
    The sums are over every counted trade of the session and are null when the state's list is at
    its cap; `rows` are the newest six with `more`; a sale's bare number is `logged` ("8 as logged")
    with `scu` null (ruling U108).
  - T277's `trade.best` stays. Travel gains `goods_there` and Selling gains `goods`, keys of their
    own beside `arrive` and `rows` (rulings U98, U109): the bought commodity and the picked goods in
    T277's words and row shape. `rows_from` keeps its three words.
- **Rule.** `bought` (§5.7): after a buy with no contract, Cargo shows where Now would, until the
  sale, the session's end or two hours (§11, Q3).
- **Shows "?" or nothing.** What is aboard (the trades say "bought, no sale logged", never
  "aboard"); a terminal's stock; whether a commodity is legal where the price table does not say
  (T7).
- **The recorder:** the trades' row count and whether `bought` is set; no amount (DP-10). Check K6.

### 7.6 Mining

T277's subject, unchanged here. One thing reaches it: rule `operator` brings Mining up in a ship
whose table job is null because one seat mines and salvages, as the Hyūn's did (§11, Q2). The Hyūn
left the fleet on 2026-12-07, and no ship of the fleet of 2026-12-10 has such a seat, so check K10
stays "not yet".

### 7.7 Refining

T277's rows stand, and this plan adds nothing. An order's start and content are not logged [seen]:
nothing is shown for them. (The first version had a quick timer that the "work order completed"
notice would clear; it is dropped, §13.)

### 7.8 Selling

T277's rows, plus `goods` (§7.5, ruling U109): the bought commodity's row and the picked goods'
rows, in T277's row shape with `why`, beside `rows`. Nothing else.

### 7.9 Crafting and the fabricator

- **The table.** `dashboard/reference/blueprints.json`, written by `tools/gameplan_catalog.py` (the
  tool that writes T277's crafting table; a new command): one row per player
  blueprint (1,627 [game]): `{"key", "name", "kind", "slot", "time_s": 1710, "needs": [{"resource":
  "Agricium", "ore": "Agricium", "amount": 4.28, "unit": "SCU", "min_quality": 600}], "stats":
  ["Fuel use", "Speed"], "pools": ["Example_Pool"]}`. `pools` names the reward pools that hold the
  blueprint, as the tool already reads them from the pool records. **Built** (stage AC1, Dec 10): 1,627
  rows, 1,038,277 bytes [game]; a run takes about 20 s (42 s seen on Dec 10 with the game running).
  Beside the plan's fields each row has `size` (the made item's size, a number or null: the kind word
  folds a component category's sizes into one) and `name_src` ("game" or "record": a name made from a
  record is not a name the game shows) (ruling U120). Every field is in the table's `_meta.lookup` and
  in `STATE.md`, "The blueprint catalog".
- **Where a blueprint comes from.** The lookup reads the rows (§5.3.2). `families_awarding(key)` takes the
  pools `blueprints.json` names for the blueprint, finds every contract row with an entry for one of
  them, and answers one row a family, from the entry with the highest chance among that family's
  contracts (the smaller pool on a tie): `{"family", "giver", "shape", "chance", "pool_size"}`.
  FW3's slim loader keeps each row's list for it; the lookup itself is AC1's (built). A picked blueprint
  thereby leads to the families to pick. It answers `None` when a table is missing or the key unknown,
  and `[]` when the tables were read and no family hands the blueprint out: the page draws the first
  as "?" or nothing and the second as a known "none" (ruling U120).
- **Hand choices.** Up to 4 blueprints.
- **View: `crafting`** (§11, Q5), reached by hand only: the log is silent on crafting [seen], so no
  rule can have evidence. Model: `{"view": "crafting", "cards": [{"key", "name": "Example Drive",
  "kind": "Ship component", "time": "28 min", "needs": [{"what": "Agricium", "amount": "4.28 SCU",
  "quality": "600+", "found": "Example Moon 5%", "refine": "+7% at Example Station (Nov 17)"}], "stats":
  "Quality moves: fuel use, speed", "from": {"rows": [{"family": "bounty-hunters-guild/ship-bounty/
  ship/lawful", "text": "Bounty Hunters Guild · Ship bounty", "chance": "25%: one of 12 in the
  pool"}], "more": 2}, "pick_ores": [{"ore": "Agricium", "min_quality": 600}], "timer_min": 29}],
  "more": 0, "table_missing": false}`. `from` holds at most 3 families and is null while the brief
  table is missing. Two actions on a card, each one existing request: **Pick its ores** (`POST
  /api/picks/ores`) and **Start a timer** (the quick-timer route, the blueprint's name, `timer_min`).
- **"Pick its ores" never drops a picked ore unseen.** The route sets the ore list whole, so the page
  sends the ores already picked followed by the card's `pick_ores` (the largest amounts first) while
  the list stays within 6; when it would not, the action is worded as replacing the picked ores and
  sends the card's alone.
- **States.** Nothing picked: the blueprint table in the view's place. Table missing: one line.
- **Now** gains a digest of the picked blueprints (at most 2 lines); Idle's "Picked" line names them.
- **Shows "?" or nothing.** Which blueprints the user owns and what materials they hold: no source
  outside the game plan's private state, so neither is shown.
- **The recorder:** the count of cards. No check: nothing is logged to compare with.

### 7.10 Salvage

- T277's place pick already serves it: all 56 spots of the salvage table are spots of the ore table
  [seen 2026-12-05], so the scan list takes the effective place where the log names none (§12,
  change 3: built by T277's P3, `19a6d48`; ruling U123).
- Rule `operator` brings Salvage up in a ship whose one seat mines and salvages (the Hyūn's did; no
  ship of the fleet of 2026-12-10 has one: §7.6). A salvage contract shows its brief. T277's sell
  block stands.
- **Shows "?" or nothing.** What is in the hold and how much was scraped. The one salvage line in
  the logs names other players' salvage heads, never the user's [seen], so it is no evidence of the
  user's work and is not read.

### 7.11 Travel and quantum

Two new keys beside `arrive`, for the destination: `stops_there`, the stops held cargo contracts
have there ("2 drop-offs here: 20 SCU"; ruling U104), whose figure never reads as the whole when a
drop-off counted in boxes is among them ("2 drop-offs here: at least 10 SCU"; review T501, F-C), and
`goods_there`, the goods lines of 7.5
(ruling U109). `arrive` itself does not change.

### 7.12 Carrier play

- **A fleet block on Idle only** (the user's decision, §11 (a): never during play, so it cannot read
  as a reminder to claim or fetch a ship). From the state and the ledger: the user's own ships the
  log has seen in the last sessions, each with the last thing seen of it: `{"ship": "Drake Golem",
  "text": "Seat left at Example Station, Nov 30, 3:05 PM", "state": "seen"}` (seen, retrieved,
  destroyed), at most 6, newest first. The rows it reads are built: FW4 gave each vehicle `own` and
  `last`, each summary ship row the same, and FW5's ledger its `ships` hint (ruling U123).
- **Two rules** (ruling U124; `DECISIONS.md` VW-47): one row for each class, by the newest thing seen
  of any ship of that class (the ledger keys by vehicle id, and two rows for one ship would read as two
  ships), and only a class the fleet table marks `fleet`, so a ship melted last week has no row.
  Built in AC2b (`f720a92`) and drawn in AC3 part L (`30147ed`); `STATE.md` has its shape.
- **Never said:** that a ship is aboard the carrier. The log does not record parking one inside
  another.

### 7.13 Medical and rescue

- Combat's on-foot health block also shows on Now while an injury stands.
- **Not built: a "treated" mark from a med bed** on the page. The state does read a med bed: since
  2026-11-27 `State._on_medical_bed` takes "The bed has restored your health" (it repeats every 120 s
  once a bed is used; its comment counts 34 such gaps [seen]) as the end of a downing, and a recovery
  in the state's incidents. What this plan dropped is a mark of it on the page (M18, §13). Another
  tool reports a surgery line [ref], which no log of the user's has shown (§14, W3).
- **Shows "?" or nothing.** Where the user will wake: not logged [seen], never guessed. Service
  beacons are other players' calls: group content.

### 7.14 to 7.21 The rest

| # | Activity | What this plan does | Why no more |
| --- | --- | --- | --- |
| 14 | Exploration and scanning | nothing new; Mining's and Salvage's reading lists stand | a scan leaves nothing in the log or the stream [seen]; naming a typed-in reading was turned down in T277 |
| 15 | Refueling, repair, rearm | a refueling contract shows its brief on Mission; fuel is on the ship band | station services are not in the log lines read; one giver's 63 contracts |
| 16 | Investigation, maintenance, collection | Mission gains the brief and the "Contract 2 of 3" line | the log gives them nothing an activity view could use |
| 17 | Racing | Mission, as today | what a race logs is not known (§14) |
| 18 | Events and scenarios | Mission, with the brief | event contracts come and go with scenario switches |
| 19 | Law, crime and prison | `law.json`'s detail on a crime (7.1); the alerts as today | prison contracts land on Mission |
| 20 | Ground vehicles | nothing | driven on the Xbox controller; the views follow contracts and places as on foot |
| 21 | Group content | marked in the contract table: a family's share of contracts the record rates not soloable, on its row and on the tier it sits in; a family that is all so rated is listed last and hidden by the "Solo" filter (2 of the 170 on this build, §5.4) | the user plays alone |
| 22 | The activities not served | nothing | §13, one by one |

### 7.22 For the Designer: states and longest values of the new blocks

Each new block follows its view's own stale and catching-up marks and adds no state of its own.

| Block | Empty | Its table missing | Unknown | The longest it gets |
| --- | --- | --- | --- | --- |
| Combat's `brief` | absent | absent; the tracker says why | a line with no source is absent | 10 `expect` lines over the brief's one line; a giver of 32 characters; "Extremely hard to manage alone"; an encounter line of 70 characters |
| Combat's on-foot site lines | absent with no brief | absent | "?" per line | "The site's own people are not hostile by default"; "37 sites" |
| Combat's `after` (picked families) | absent | absent | "?" per figure | 3 cards; a shape word of 26 characters ("Courier with a ship fight"); "up to Very hard" |
| Cargo's `manifest` | absent (null with no cargo contract); today's stops stand | - | "Pickup: ?"; "at least 58 SCU"; the total's, `left`'s and the grid's "?"; the `notes` lines | 16 stops over 8 places and "+4 more" (the usual fullest: 3 contracts, 8 stops over 5 places), a place of 40 characters, "1,440 SCU", "at least 1,376 SCU more than the grid" |
| Cargo's `brief` | absent | absent | a line with no source is absent | six lines; 8 orders and "+2 more"; "Recycled Material Composite 2,816 to 4,608 SCU" |
| Cargo's `goods` | absent | cards without figures | a card shows the side of the price it has | 6 cards; "Recycled Material Composite"; "est. +1,234,500 for 1,440 SCU" |
| Cargo's `buy_here` | absent | absent | - | 8 rows and "+N more" |
| Cargo's `trades` | absent | - | a sale's quantity "as logged"; the sums absent at the list's cap | 6 rows and "+N more"; amounts of 9 digits |
| Crafting's cards | the blueprint table in the view's place | one line | `from` absent | 4 cards of 5 materials; a name of 40 characters; 3 `from` rows |
| Idle's fleet block | absent | - | never "aboard" | 6 rows |
| The contract line on every block | absent with one contract | - | - | "Contract 12 of 30"; "Contract 1 of 30 · pinned" |
| Pay, wherever shown | "?" | "?" | "?" | "est. 1,234,500 aUEC" and, once per block, "est.: SCMDB, Dec 5" |
| The tracker's rows | §6.6 | §6.6 | §6.6 | 8 held rows, 6 ended, the carried group; §6.2's longest values |
| The contract table's group mark (§5.4), on a row, a tier choice and a picked family's card | no mark (`group` "none") | the table's own line | "?": none rated not soloable and some contract unrated | "1,000 of 1,234 not soloable, 234 not rated" (today's longest: "30 of 102 not soloable"); a tier choice whose `group` is "all" or "some" |

Cargo's design is chosen (`DECISIONS.md` VW-41) and filed, `design/updates/cargo/CARGO.md`: the
stops by place in the pane beside the contract card, from one contract on, in the card's stop list's
place; the three figures (this stop, still to deliver with "in all" under it, the grid's answer).
Cargo's empty line reads "Stops come from contracts and trades from the log; the log cannot see the
cargo grid." The page's one new giving-way rule is `DECISIONS.md` PG-19 (on Cargo the contract
card's title gives way last); half cards for goods are PG-17 as widened. Stage CG2 draws it.

## 8. Requirements

Each can be checked by running something. The ids do not change: UP-R1 to R48 are the first
version's, reworded where the review, the user's answers or the reads changed them; UP-R49 to R59
are new. T277's own requirements (NP-R1 on) stand beside them.

**The pick groups (stage FW1)**

- **UP-R1.** `POST /api/picks/group`, `/api/picks/group/show` and `/api/picks/pin` take exactly the
  bodies of §5.8, answer its 400s and 409, need everything the existing changing routes need, and
  each refusal leaves the user block byte for byte as it was. P1's three routes answer exactly as
  before: P1's own tests pass unchanged.
- **UP-R2.** Each is an operation of `apply_user_op`: made while `state.json` is unread it is in the
  next message, and applied on top of the file's block once the file is read.
- **UP-R3.** The block read from a file never raises; what §5.2 names is left out and counted; every
  group is stored as an object, and the fullest block of the four groups is under 16 KB, so P1's
  carry rule keeps all four in a build that does not know them (tested against P1's `clean`); P1's
  four keys read exactly as P1's own tests say.
- **UP-R4.** A missing table judges nothing: with the group's table renamed away, the stored group is
  byte for byte the same after a service run, the payload group is empty with `left_out` 0, and the
  group's route answers 409.
- **UP-R5.** Goods' `over` behaves as P1's for ores: picks made with no plan key show; a run with a
  `trade` block made current after the pick shows the plan; `"show": "picks"` shows the picks until
  that run stops being current.
- **UP-R6.** A pin is accepted only for an active contract. `picks.pin.dropped` is true when the log
  shows its contract's end, or when its mission id is neither active nor in `hints["carried_ids"]`
  once the log is caught up, and the service then removes it; never while it catches up on a large
  log. `waiting` is true while the id is carried and not active, and a waiting pin stands again when
  the log names the id as held.
- **UP-R7.** Every new payload key is present; the three list groups are never null and `pin` is null
  with nothing pinned (§5.5); the build is pure; every text is scrubbed and bounded.
- **UP-R8.** A user block without the new keys reads as nothing picked; a page from before this plan
  draws the new payload as it drew the old.
- **UP-R55.** A contracts pick may carry `up_to`. The route refuses a word that is not one of the
  seven tiers; a stored `up_to` the family's tiers lack is dropped from the item at the board's
  build and counted, the family staying picked; `RefData.family_span(key, up_to)` covers exactly the
  family's contracts at or below that tier (stages FW1 and FW3).

**The brief table (stages FW2a to FW2e)**

- **UP-R9.** `briefs.json` `contracts` has exactly the keys of `contracts.json`'s contracts; each
  row's family exists; a row with `sub_of` equals its parent's row but for that key.
- **UP-R10.** `tests/test_reference.py` pins rows against values that did not come from the builder:
  the interstellar haul the survey read (`HaulCargo_SingleToMulti_Interstellar_Bulk_AltUnpro_Trit`:
  a rank band of hauling rank 1 to 6, `expected` 42, risk step 5, route Interstellar, two orders of
  at least 48 SCU in boxes up to 16 and at least 8 SCU in boxes up to 2, each with `max_scu` null);
  `Foxwell_Legal_DestroySatellite` with `deadline` 7200; and a ship bounty and an on-foot eliminate
  the Worker dumps and saves beside the fixture.
- **UP-R11.** On this build each shape's contract count equals §5.3.4's and no contract is without a
  shape; a template no row fits takes `other`, is counted in `_meta`, and fails the check past 2 %.
- **UP-R12.** Nothing is invented: a figure the record lacks is null in the row; `_meta.units` are
  null unless `briefs.hand.json` `units` gives them; `where` is "open" only from a hand entry that
  carries a `src`; `classes` never reaches a payload or a catalog.
- **UP-R49.** Every legacy row carries `legacy` true, a fixed `pay` between 33,250 and 711,750, a
  `deadline` of 300, 360, 420, 480 or 540, `lawful` true, a `haul` with at least one order, and null
  for the four scales, `tier` and `expected`.
- **UP-R50.** The counts of §5.3.2 hold on build 4.10.201.48085: lawful 1,131 and unlawful 398 by
  the handler, 58 rows null by disagreement; a rank band on 1,542 templated rows and all 402 legacy;
  a CrimeStat band on 946 and all 402 legacy; the scales on 1,733; the tier words as listed;
  `expected` on 1,776; `deadline` on 987; fixed pay on 409, calculated on 1,725; 968 blueprint pools
  on 709 contracts; marks on 141 and 59; the do-not-harm flags on 129 each; 2,012 orders on 889 contracts. They
  are data in `briefs.hand.json` `expect`, with the build they are for: `--check` fails on a
  difference on that build, and on another build prints the differences for the after-patch routine.
- **UP-R51.** (FW2b) `sites` holds the sites on-foot contracts can pick (227 on this build: 34 with
  an interior tag and own people, 172 with own people and no such tag, 21 with no own people); a
  contract's `sites` is the union of what the searches of its mission-location properties pick, null
  for the 32 where a search finds none; `where` is "indoors" only from a type tag of the hand file's
  `interior_tags` or a hand entry, "open" only from a hand entry, and null for every other site, a
  distribution center's exterior wings and security compounds among them; `not_hostile` only from
  the faction records, whose path FW2b confirms first and whose count it
  pins (T074's read, not re-read); `RefData.site_for` gives a fact only when every
  candidate has the same non-null value (two candidates that differ give None).
- **UP-R52.** (FW2c, FW2c-b) Ship groups are filled on 837 contracts and people on 168 on this build; a
  group's figures are the spans §5.3.8 defines, pinned for two contracts the survey read
  apart from the builder: a Bounty Hunters Guild certification bounty of the VeryEasy tier (a group
  "Target" of one option with the faction tag Criminal and a count of 1; its empty group "Defenders"
  left out) and a Headhunters intro ambush in Stanton (a group "Wave1" of three options, each tagged
  VeryEasy and Criminal). `classes` is present only beside `classes_src`, with one entry per kept
  group, each null or a sorted list of 1 to 12 `ships.json` keys and never an empty list; the rule's
  counts on this build are pinned (of 606 tag sets 18 fit no class, 5 name a tag no class carries and
  none is without a selecting tag; 1,129 of the 2,542 kept groups are null). A people total is null
  when an option gives no figure, and `at_once` is never above `most` (`most` null on 18 contracts,
  `at_once` on 17). Six contracts read apart from the builder pin both rules (ruling U53).
- **UP-R13.** (FW2d, FW2d-b) `law.json` holds the game's 43 infraction records under the 40 names
  the log's notice prints (the game's own text; two names are shared, each record kept in
  `same_name`) and the 13 jurisdictions. An entry's `lifetime` is the record's number with no unit
  named, and no key or text of the table or of `RefData.infraction` calls it hours. A
  jurisdiction's `enforces` is sorted, by code a test catches unsorted in every run.
  `_meta.counts.overrides` is pinned on this build (`{"escalatedPaymentFineMultiplier": 2}`), and on
  every build `isFelony` is not among its keys and `_meta.counts.infraction_sets` is 0.
- **UP-R53.** (FW2d, FW2d-b) For four ships, `ships.json`'s `fit` gives outside the turrets what
  root `CLAUDE.md` §11 states from the game's files: the M80 (2x S5 and 2x S4 guns, 4 missile racks,
  2x S2 shields), the Golem (2x S1 guns, 2x S1 missile racks, 1x S1 shield), the Salvation (2x S1
  guns, 2x S1 shields, no racks) and the Liberator (no guns, 4x S4 missile racks, 2x S3 shields).
  Their `turrets` are pinned from the walk of the records (ruling U56), not from §11: nothing in a
  turret on the first three; on the Liberator 2x S5 and 4x S3 guns and two unlisted items, with §11
  (one manned S5 turret, two remote S3 turrets) and the Wiki API's extract [ref] agreeing as far as
  each goes. Every `fit` has `turrets` with `guns`, `racks` and `unlisted`. A gun or a rack inside
  a turret is in `turrets` and in no other list; a ground vehicle's missile launcher is a rack. A
  row whose loadout cannot be walked has no `fit`: an item with no size, and a turret or an item
  inside one, listed empty, whose own loadout holds a rack or a shield, are two of the reasons. The
  counts on this build are pinned (1,008 rows with a fit; 91 without: 81, 8 and 2 by reason; 480
  with guns in a turret, 24 with racks in one, 110 with unlisted items, 630 of those in all), and
  seven rows read apart from the builder pin the rule (ruling U56's walk). Every other key of
  `ships.json` is as it was.
- **UP-R54.** (FW2e, FW3, TR1) `--fetch-pay` is the only code that requests SCMDB; it writes only
  under `dashboard/data/reference/`, which git ignores (a test asks `git check-ignore` for both
  paths); it joins by the contract's internal name and by nothing else; with no dataset of the
  installed build it writes nothing; with fewer than 95 % of the calculated-reward rows joined it
  writes nothing, keeps the earlier file and exits non-zero; a figure that is not a whole number
  from 0 to 100,000,000 is no figure. `RefData.pay_estimate` answers None when `pay.json` is
  missing, malformed or of another change number. Every estimate that reaches a payload or a
  catalog is worded "est." and its block or table names the source and its date. A single
  contract's figure from the log or the record is never worded "est."; a span over several
  contracts is worded "est." when any figure in it is an estimate (§5.3.9), and never otherwise.

**Lookups and catalogs (stage FW3)**

- **UP-R14.** Every lookup of §5.3.10 answers None for what the tables lack, and never raises on a
  table that is missing or malformed, or on a `briefs.json` built before the sites and encounters.
- **UP-R15.** Each catalog is built once per service run, carries a `rev` that changes when its bytes
  do, answers 503 when it could not be built, is under a bound the stage sets from its measurement,
  and leaves no figure for the page to format.
- **UP-R16.** (FW3 on `mental` alone; FW3b as written here) Every row of the contract catalog
  carries `group` and `group_text`, and every entry of its `tiers` a `group`, by §5.4's flag rule
  over the contracts `RefData.family_group` counts. A contract is not soloable when its `mental`,
  `risk` or `skill` is 7, whatever the other two hold; with none of the three at 7 it is unknown
  when any of them is null or outside 1 to 7. So "all" needs every contract at 7 on one of the
  three, and "none" needs every contract rated on all three. A family whose `group` is "all" is
  listed last in the contract catalog and is the only kind the "Solo" filter hides; `solo.worst`
  decides neither. On this build: all 2, some 22, none 133, "?" 13 of the 170 families.
- **UP-R60.** (FW3) Every three-word flag of the contract catalog follows §5.4's flag rule.
- **UP-R62.** (FW3b) In the contract catalog's site cell the family's `site.no_list` contracts are
  unknown members and are worded in `no_list`, read from the family's record and not counted from
  the rows; a family whose `site` is not null and whose contracts name no site has a cell of three
  "?"; on the real table the cell agrees with the family's `site` counts (that test skips while
  the table holds no sites).
- **UP-R63.** (TR1) `RefData.site_facts` and `site_for` give `own_people` (True, False or None;
  in `site_for` agreed over the candidates), a site with no people of its own gives
  `own_not_hostile` False, and `site.own` is worded from the two by §7.2's five lines.
- **UP-R61.** (FW3, FW3b, AC1, and any other service stage that reads a new table or builds a
  catalog) The service's private working set as `/api/status` reports it, read 10 s after the start
  of a `scdash.py run` with this PC's tables and no game followed, stays under 45 MB (§5.3.10);
  the stage's report gives the figure before and after.
- **UP-R17.** In the goods catalog `buy` is the lowest dated buy price and `sell` the highest dated
  sell price; `margin` is absent when either is; with no price table the answer is 200 with no rows.

**The state and the summaries (stage FW4)**

- **UP-R18.** `objective_upserted` and `mission_ended_push` are parsed from the line shapes of §6.3,
  and each word of its table does what the table says: an unknown state word changes no contract and
  is counted; a contract ends once, on whichever end line comes first. No event, sample or test
  holds the handle or the player id an `<EndMission>` line prints.
- **UP-R19.** `state.bought` is set by a successful commodity buy, kept through a sale of another
  commodity, cleared by a successful sale of the same resource and by a new session, and never set
  by a refused buy.
- **UP-R20.** The cargo deck's three notices and the hostile-territory notice raise the alerts of
  §7.1 and §7.3, counted from the event's own time, so a reread raises nothing old.
- **UP-R21.** A session summary carries the contract fields of §6.5, `unknown_states`, the session's
  open buy and the ships last seen; a summary without them is read without error.
- **UP-R22.** Every sanitized sample replays to the state it gave before, but for the new keys (SV-10).
- **UP-R59.** A contract's `worked_t` is set by an objective notice on it and by a completed push,
  not by an in-progress push, and not by any event within `ACCEPT_BURST_S` of that contract's accept.

**The ledger (stage FW5)**

- **UP-R23.** Carried contracts are those active at the end of the newest earlier session with a
  spawn, ended less than 72 hours before; an 18-second launch that never reached the world is passed
  over.
- **UP-R24.** A carried contract leaves the group when the current log names its mission id, when it
  is dismissed, and when a later session takes its session's place; it is never in `held`, and no
  rule's choice changes because of it. `POST /api/contracts/dismiss` takes exactly §5.8's body, with
  every check the changing routes have.
- **UP-R25.** The history counts equal hand-worked figures over invented summaries **plus the
  current session's own ended contracts**; `at_least` is true when the files read do not reach back
  7 days. (The first version's count "since a rank was set" is withdrawn with the rank: §11, Q4.)
- **UP-R26.** A summary that cannot be read or is over 1 MB is skipped and counted; reading stops
  after the first summary that ended more than 7 days before, or after 200 files; the ledger is part
  of `Service._board_inputs()`; `hints["carried_ids"]` holds the carried rows' mission ids;
  `tracker.dismissed` never holds more than 30 ids, nor an id that is no longer a carried row once
  the rows have changed.

**The rules (stage FW6)**

- **UP-R27.** With `rules.TRACKER_ON` true, `contracts` fits with two active contracts of different
  views, no pin standing and no `worked_t` after the newest accept. It does not fit with two of one
  view, with a pin standing (a waiting pin does not count), or once an objective event outside the
  accept's burst has come on either. It fits again when a third contract is accepted, and when the
  worked contract ends and two of different views remain.
- **UP-R28.** `operator` fits in an own ship with a null table job and the operator word Mining or
  Salvage; never on "?", a stale or absent model, or a ship that has a job.
- **UP-R29.** `bought` fits after a buy with no contract and no plan run current, carries Now's key
  (a view picked by hand at that place survives it), and stops fitting at the sale, at the session's
  end and 7,200 s of event time after the buy.
- **UP-R30.** Over every sanitized sample, the view chosen at each event is the one chosen before
  this stage, except at an event where the state then holds a `bought` fact, rule 10's condition, or
  (with `TRACKER_ON` true) two active contracts of different views. The stage's report lists every
  differing event with which of the three it had; a test fails on a difference that has none.
- **UP-R31.** Every limit is counted in the log's event time; two replays of one log choose the same
  views.
- **UP-R58.** Until stage TR2, `rules.TRACKER_ON` is False and `contracts` is not in `plan.VIEWS`;
  until AC3, `crafting` is not in `plan.VIEWS`. As committed by any earlier stage, no replay of any
  sample chooses either view and the hand-view route refuses both names. TR2 and AC3 each turn
  theirs on in the commit that draws the view, with a test that the view is chosen and drawn
  (TR2: a service test on an invented log, `test_view_rules.TrackerInTheServiceTest`, and the
  page's browser tests, by the lead's brief). In `scdash/` such a commit changes only the one name
  in `plan.py` and, in `rules.py`, the constant and the docstrings that said the view was off,
  apart from what a lead rules into it (TR2: T456's keys and `pinnable` in `views.py` and
  `pickgroups.py`, and the pin route's 400 words without the contract id in `service.py`, review
  T453).

**The models (stages TR1, CB1, CG1a, CG1b, AC1, AC2a, AC2b)**

- **UP-R32.** The tracker's model holds every active contract (8 rows and a count of the rest), the
  leading one first; `pay`, `time`, `where` and `site` are null unless §6.2 names their source.
- **UP-R33.** Every view's contract block gains `n`, `of`, `pinned`, `leads`, `time`, `payout`,
  `brief`, `line` and `est_from` and keeps every key it had, each with the value it had; the leading
  contract is the same one on every view.
- **UP-R34.** The tracker's states of §6.6 each have a test, the brief table missing among them.
- **UP-R57.** While a unit of `_meta.units` is null, no text of any payload holds that figure: a
  contract with a deadline says "Delivery window: ?", and `time.ends_ms` is null while
  `views.DEADLINE_CHECKED` is False.
- **UP-R35.** Combat's `brief`, `after`, `tally.recent`, `ship.fit` and `law.crime` are as §7.1;
  `after`'s figures follow the pick's `up_to`; nothing in the model states or compares the user's
  rank; with the brief table missing the model equals today's but for null keys.
- **UP-R36.** On foot, each site line comes only from `RefData.site_for` and the contract's own
  flags; a fact on which the candidates differ gives "?", and `site.own` words only what they
  agree on (§7.2); a null stays a present key with null, never a default word.
- **UP-R37.** Cargo's `manifest` holds the stops of every active cargo contract by place; every
  key Cargo's model had is unchanged; while any held cargo contract has no stop logged, fewer
  drop-offs logged than its record gives, or an open drop-off whose SCU is not known (counted in
  boxes, or with no unit and no item: ruling U116), `total.at_least` is
  true and the manifest's `grid` gives no "fits"; the grid is compared with what is still to deliver
  (`left`), not with the hauls' whole size.
- **UP-R38.** Cargo's `goods`, `buy_here` and `trades` are worked only from logged figures and dated
  prices; `for_ship` is null without a ship's grid and is worded "est."; no line says what is aboard.
  A goods card's `buy`, `sell` and `margin` equal the goods catalog's row for that commodity.
- **UP-R39.** Travel's `goods_there` and Selling's `goods` carry the bought commodity and the
  picked goods in T277's words and row shape; `arrive`, `rows` and `rows_from` are unchanged.
- **UP-R40.** `blueprints.json` equals the tool's source for five blueprints worked by hand, each
  with its `pools`, and its `--check` answers 0 after a build.
- **UP-R56.** `RefData.families_awarding(key)` gives the families whose contracts hand out a pool
  that holds the blueprint, the highest chance first, each family once, and nothing while the brief
  table is missing; the blueprint catalog's `from` counts them (shown with two invented pools that
  share one blueprint).
- **UP-R41.** The Crafting view's cards carry `from` (at most 3 families), `pick_ores` (at most 6,
  the largest amounts first) and `timer_min`; with nothing picked the model says so; with the table
  missing it says that. Now's model carries at most 2 lines of the picked blueprints, and Idle's
  "Picked" line names them.
- **UP-R42.** The fleet block is in Idle's model and in no other view's, and no row of it says a ship
  is aboard another. Now's model carries the health block while the state holds an injury and not
  otherwise. Salvage's scan list takes the effective place where the log names none: built before
  this plan's stages by T277's P3 (`19a6d48`, its NP-R43; §12 change 3, ruling U123).

**The page (stages TR2, CB2, CG2, AC3)**

- **UP-R43.** The tracker draws every state of §6.6; a click on a row's pin sends one request and the
  next message shows it; a held row the region cannot hold is counted into "+N more held", never the
  leading one, and the head's count is the rows drawn and N together; a carried, `last` or ended
  group is drawn with its first row or not at all; in the four frames of T277's design brief nothing
  is under 18 px, nothing is painted past its box, and nothing scrolls but what the chosen design
  marks as a list.
- **UP-R44.** The contract, goods and blueprint tables are the catalog component T277's ore table
  uses; a draft survives messages and a view changing under the layer.
- **UP-R45.** Each activity view draws its new blocks, gives way in the chosen design's order, and
  draws as today against a service from before this plan. "Pick its ores" never sends a list that
  drops a picked ore unless its wording says it replaces them.

**The self-checks and the docs (stages RC1, RC2, DOC)**

- **UP-R46.** The page projection gains only counts, bools and the board's own words; never an
  amount, a mission id or a contract's title; the writer's field bound holds, or is raised in the
  same stage with the writer's own tests.
- **UP-R47.** Checks K1 to K15 give the verdict words the reader has today, and never a confident
  one the recording does not support.
- **UP-R48.** The docs name every new module, route, key, rule, fact and table; `tests/test_privacy.py`
  passes.

**The self-checks (what a recording settles, with no step for the user to follow)**

A K name in this table is a check: `recordcheck.CHECKS` has the ids "K1" to "K15" (functions `k1` to
`k15`) beside its older "1" to "28", "U1" to "U13" and "M1" to "M13". Plan T539 named its two build
stages K1 and K2 (the closing state, `scdash.py last`), and code comments still say "stage K2": in
words, "check K5" is a check here and "plan T539's stage K1" a stage (ruling U117).

| Check | Comes up when the log shows | Compared with | Settles |
| --- | --- | --- | --- |
| K1 | a contract accepted | the page's held count rising by one within 5 s | the tracker follows accepts |
| K2 | a contract's end (either line) | the count falling, the ended row's word | the end words; whether both end lines come |
| K3 | an objective pushed as completed | the contract's done count rising within 5 s when a notice named that objective id; a push for an id no notice named is `noted` | the push as a source of an objective's state |
| K4 | a vehicle destroyed by the user | Combat's tally rising within 5 s | the tally's kill side, never seen yet; `noted`: the reason word of a gun kill |
| K5 | an objective completed on a cargo contract | the manifest's stops done | drop-offs; `noted`: partial delivery, pay printed or not |
| K6 | a commodity buy, no contract, no plan run | the view Cargo by rule `bought` | the rule |
| K7 | a pin set (a service mark) | the leading contract until it ends | the pin |
| K8 | a contract's end whose `Reason[...]` is the game's time-out text for it | the event time since its accept, beside the record's `deadline` read as minutes and as seconds | `noted` only: the unit, and whether the window counts from the accept (T1, T2). Two that agree let an Architect set the unit and the countdown's constant (§5.6) |
| K9 | a mission id held at an earlier session's end, named again in a later log | read from the logs themselves | `noted`: T3 |
| K10 | a knob press to Mining or Salvage in a ship with no table job | the view by rule `operator` within 3 s | the rule; "?" reads `seen`. No ship of the fleet of 2026-12-10 has a seat with both a mining and a salvage mode and no table job (the Hyūn left on 2026-12-07), so K10 stays "not yet" |
| K11 | a law notice | the alert's kind and level on the page | the law notices, none seen yet |
| K12 | two contracts of different views active, no pin, none worked since the newest accept; then the first objective event outside the accept's burst | the view `contracts`; then that contract's own view within 5 s | the tracker's rule, both ways |
| K13 | a contract accepted | the event time to its first objective notice | `noted`: the evidence for `ACCEPT_BURST_S` |
| K14 | a vehicle destroyed by the user while the leading contract's brief has an encounter with `classes` | whether the destroyed ship's class is in a group's list | `noted`: the evidence for naming ship classes (§5.3.8) |
| K15 | a "You have joined channel" notice for an own ship | the rig's presses and the stream's seat reading in the 3 minutes after | `noted`: whether the notice marks walking aboard (W2) |

**Built** (stages RC1 and RC2; `CLAUDE.md`, "The session recorder's reader", has each check's rule).
Every check is "not yet" on a recording whose page lines never held RC1's `held` key, and for a
window the recording did not see whole, with no page open or the page stale (review T591 F1). After
the review (T596, `DECISIONS.md` TM-22): K2 judges the tracker's word only when it changes, K5 counts
a "complete" notice logged with no objective left open with the cargo push that completed it, and K7
reads the pin only on the pinned contract's own block. K8 to K15 read their facts into the checks'
log alone (`recordread.K_FIELDS`; `DECISIONS.md` TM-23); K8, K9, K13, K14 and K15 only gather
evidence ("noted"). **Came up** [seen, the reader run over the 48 recordings on this PC on
2026-12-10 and 2026-12-11]: in the two recordings of 2026-12-10 that hold RC1's keys, those of
5:18 PM and 6:08 PM (`run-2026-12-11T01-18-41-169Z`, `run-2026-12-11T02-08-19-289Z`), K1 and K2
noted, K3 agreed, K13 and K15 noted, and in the second K9 noted. K4 to K8, K10, K11, K12 and K14 have
not come up.

## 9. Stages

Each stage is one Worker in one context, in a worktree. Until 2026-12-09 a Reviewer followed every
stage; since then the lean routine holds (`../SCBOT.md`): a Reviewer only for a stage that writes the
user's data or is otherwise risky, one round after the commit (of phases 5 and 6, RC1 alone, ruling
U128). **A stage's tests,
its browser runs and its reads of `Data.p4k` run beside the game** (the user's rule since 2026-12-05,
in place of the rule this plan was written under); no stage opens a visible window, and none starts
or stops the game. The stages marked **reads the game** read `Data.p4k`, about a minute a build. A
stage brief is written by an Architect when its phase is next: phase 1's are in
`.claude/scbot/notes/UPD1/briefs/`, phase 2's in `UPD2/briefs/`, phase 3's in `UPD3/briefs/`,
phase 4's in `UPD4/briefs/`, phases 5 and 6's in `UPD5/briefs/`.

**No two stages that share a file run side by side.** The stages form four chains. Inside a chain
each stage starts when the one before it is on `main`; the chains run beside each other, and a wait
across chains is in the stage's row.

| Chain | Owns | Order |
| --- | --- | --- |
| **Builder** | `dashboard/reference/build_reference.py`, the tables it writes, `tests/test_reference.py`, the reference folder's two docs | FW2a, FW2e, FW2b, FW2c, FW2c-b, FW2d, FW2d-b |
| **Service** | everything under `dashboard/scdash/`, the tests of those modules, `STATE.md` | FW4, FW1, FW3, FW3b, FW5, FW6, TR1, CB1, CG1a, CG1b, then AC1 and AC2b side by side, AC2a, RC1, RC2 (ruling U122: AC2b reads nothing AC1 builds; RC1 waits on AC1, which edits `service.py` too) |
| **Design** | drafts under `dashboard/data/design/updates/`, then `dashboard/design/updates/` once chosen | TR-D, CB-D, CG-D, AC-D, each after the user's choice of the one before |
| **Page** | `web/app.js`, `web/style.css`, `web/index.html`, `tests/test_page_browser.py`, `tests/test_page_static.py`; for TR2 and AC3 also the one name in `scdash/plan.py`, for TR2 the one constant in `scdash/rules.py` (and, by the lead's rulings in T453, that file's docstrings that said the view was off, the tracker's model keys in `scdash/views.py` and `scdash/pickgroups.py`, and the pin route's 400 words in `scdash/service.py`, all named in TR2's row), and the tests that hold a view off as committed (`tests/test_wiring.py`, `tests/test_view_rules.py`): no service stage edits those lines; each part of CB2 and CG2 adds a browser test file of its own (rulings U94, U112) | TR2, CB2, CG2, AC3 |

`STATE.md` is the service chain's, edited by each of its stages in turn for its own keys. DOC comes
last, after all four. CG1b's part L (the lookups) shares no file with CG1a and may run beside it
(ruling U105).

**Phase 0: T277** (built: P1 to P4b on `main` by 2026-12-06, P5 and P6 built on 2026-12-07). P1 and
PC with their fix rounds, PR, P2, PG, P3, then D1's choice, P4a, P4b, P5, P6. This plan's chains touch T277's files, so each waits for T277 to leave them: the builder chain
for PC's fix round, the service chain for P3, the design chain for D1's chosen design, the page
chain for P5.

**Phase 1: foundations.** No page change; no design needed.

| Stage | What | Owns | Must not touch | Waits on | Done when (each can fail) |
| --- | --- | --- | --- | --- | --- |
| **FW2a** (reads the game) | The brief table without sites and encounters: `briefs.json` (`_meta`, `scales`, `tiers`, `shapes`, `ladders`, `families`, `contracts`) and `briefs.hand.json` (`shapes`, `localities`, `units`, `expect`), from §5.3.1 to §5.3.6 | the builder chain's files; the two new tables | `contracts.json`'s shape, every other table, `scdash/` | T277 PC's fix round on `main` | UP-R9 to R12, R49, R50; `--check` answers 0 after the build; the file's size and `RefData`'s memory with it, measured, in the report |
| **FW2e** (online; no `Data.p4k`) | The pay estimates (§5.3.9): `--fetch-pay`, the saved files, `data/reference/pay.json`. Its first step reads the shapes of SCMDB's files and finds the join key; with no key that joins, it stops and reports | the builder chain's files (the fetch and the pay builder, their checks with an invented file as the fixture) | everything tracked but those; nothing of SCMDB's in a tracked file | FW2a | UP-R54's first two sentences, tested; the fetch run once for real, with the join key, the joined count and the check's floor in the report |
| **FW2b** (reads the game) | The sites (§5.3.7): `sites`, each contract's `sites`, each family's `site`, the faction reactions, and `briefs.hand.json` `sites` filled from cited sources. Its first step confirms the factions' record path to the default reaction (`Faction.<x>.defaultReaction`, T074's read, not re-read) and pins the count of factions it reads | the builder chain's files | as FW2a | FW2e | UP-R51; every hand entry carries its `src`; `--check` answers 0 |
| **FW2c** (reads the game) | The encounters (§5.3.8): ship groups, people, `classes` | the builder chain's files | as FW2a | FW2b | UP-R52; `--check` answers 0; the table's size measured again |
| **FW2c-b** (reads the game) | The encounters' class rule and people figures as rulings U51 to U53 have them (§5.3.8) | the builder chain's files | as FW2a | FW2c | UP-R52 as amended; `--check` answers 0; the table's size measured again |
| **FW2d** (reads the game) | `law.json` (§5.3.10) and the ships' stock fit: `ships.json`'s new key `fit`. Its first step walks the default loadouts of UP-R53's four ships to find how mounts, turrets, racks and shields nest (the one read still pending, §3.4) | the builder chain's files; `reference/law.json`, `reference/ships.json` (the one new key) | every other key of `ships.json` | FW2c | UP-R13, R53 |
| **FW2d-b** | The fit and the law table as rulings U56 to U62 have them: `fit.turrets`, the ground rack, "no size", the turret item with its own loadout, `lifetime` for `hours`, the two new counts, the jurisdiction's crimes sorted without a set | the builder chain's files; of the service chain, named parts only: `scdash/refdata.py` (`_law_hook`, `infraction`), `tests/test_catalogs.py` (the law fixture and its one check), `STATE.md` (the `infraction` row) | every other key of `ships.json`; everything else under `scdash/` | FW2d; it runs before TR1 and CB1 (TR1 edits `refdata.py` and `test_catalogs.py` too) | UP-R13, R53 as amended; `--check` answers 0; `ships.json`'s size measured |
| **FW4** | The state's new events and facts (§6.3: the two events, the mapping, `pushes`, `worked_t`, `unknown_states`; §7.5: `bought`); the alerts (§7.1, §7.3); the summaries' new fields (§6.5, §7.12) | `scdash/events.py`, `scdash/state.py`, `scdash/summary.py`, `scdash/alerts.py`, their tests, new sanitized sample lines, `STATE.md` | `web/`, `scdash/rules.py`, `scdash/views.py` | T277 P3 on `main` | UP-R18 to R22, R59 |
| **FW1** | The pick groups: storage, three changing routes (group, group/show, pin), the payload keys (§5.2, §5.5, §5.8) | `scdash/pickgroups.py` (new), `scdash/picks.py` (the calls), `scdash/service.py` (the three routes and their operations), `tests/test_pickgroups.py` (new), `tests/test_wiring.py`, `STATE.md` | `web/`, `scdash/rules.py`, `scdash/state.py`, `reference/`, P1's three routes | FW4 | UP-R1 to R8 and R55's first two clauses, each with a test that fails on the old code; each route refuses a missing token, a doubled field and a 65 KB body; the whole suite passes |
| **FW3** | `RefData`'s lookups (§5.3.10, all but `families_awarding`); the contract and goods catalogs and the three reading routes (§5.4; the blueprint route answers 503 until AC1) | `scdash/refdata.py` (new methods), `scdash/catalogs.py` (new), `scdash/service.py` (three reading routes, the build at start, the hints), `tests/test_catalogs.py` (new), `STATE.md` | `web/`, `scdash/picks.py`, T277's `scdash/catalog.py` | FW1; FW2a on `main` (the later builder stages' parts are read through fixtures in the plan's shapes when they are not in yet) | UP-R14 to R17 (R16 on `mental` alone), R60, R61, R55's last clause, R54's lookup; each answer's size measured and its bound set |
| **FW3b** | FW3's follow-up, from the rulings on its review: group content read from three scales (UP-R16 as written); the site cell's unlisted contracts and `no_list` (UP-R62); two tests made able to fail (the "est." test against a span worded by its ends only; the unrated test against a `mental` of `true` or `"7"` read as a rating) | `scdash/refdata.py` (`family_group`'s counting), `scdash/catalogs.py`, `tests/test_catalogs.py`, `STATE.md` (the contract catalog and the lookups) | `web/`, `scdash/service.py`, `scdash/views.py`, `dashboard/reference/` | FW3 on `main`; it runs before TR1 and CB1 (TR1 edits `refdata.py` and `test_catalogs.py` too) | UP-R16, R62; each of the two tests fails on the build it is aimed at; the contract catalog measured and its bound set to 130,000 (room for the site cells FW2b fills); UP-R61's figures |
| **FW5** | The ledger and its route (§6.5); the hints `ledger` and `carried_ids` | `scdash/ledger.py` (new), `scdash/service.py` (reading the summaries, the hints, the dismiss route and the user block's `tracker` key), `tests/test_ledger.py` (new), `STATE.md` | `web/`, `scdash/state.py` | FW3 | UP-R23 to R26; UP-R6's waiting pin shown with a real carried row |
| **FW6** | The three rules (§5.7), `contracts` behind `rules.TRACKER_ON = False` | `scdash/rules.py`, the one place that builds the rules' facts (the brief names it), the rules' tests | `web/`, `scdash/state.py`, `scdash/views.py`, `plan.VIEWS` | FW5 | UP-R27 to R31 (R27 with the constant patched true in the test), R58; UP-R30's list in the report |

**Phase 2: the tracker.**

| Stage | What | Owns | Waits on | Done when |
| --- | --- | --- | --- | --- |
| **TR1** | The tracker's model, `contract_row`, `leading_contract`, the brief on every contract block (§6), pay by §5.3.9's order | `scdash/views.py`, `scdash/board.py` (the new view's dispatch), `tests/test_views.py`, `tests/test_views_tracker.py` (new), `STATE.md`; for `own_people`: `scdash/refdata.py` (`site_facts` and `site_for` only) and `tests/test_catalogs.py` (`SiteFor` only) | FW2d-b; FW3, FW3b, FW5, FW6; FW2e on `main` | UP-R32 to R34, R57, R63, R54's wording; the sanitized samples' models, with this stage's new keys taken out, are those of the build before it (digests pinned from `main`), except at an event where the leading contract is not the most recently touched one |
| **TR-D** | The design: the tracker in every state of §6.6, the contract block's new line, pay with and without "est.", the desk panel's "Picked" groups. A Designer; portrait 1080x1920 first, with the terminal's band on and off, then landscape | the design chain's folders | T277 D1's chosen design (it sets the table's and the cards' look) | a Reviewer's check against §6 and §7.22, and the user's choice from captures. **Done 2026-12-06:** drawn (T410), reviewed (T413), fixed (T421), chosen by the user (`DECISIONS.md` VW-19, VW-20), filed in `design/updates/tracker/` (§6.10). |
| **TR2** | The page: the tracker, the pin, dismiss, the contract line on every view; of the desk panel's "Picked", the pin's row (the other groups come with their tables: CB2, CG2, AC3). **Turns the view on**: adds `contracts` to `plan.VIEWS` and sets `rules.TRACKER_ON` true, in the same commit | the page chain's files; `scdash/plan.py` (the one name), `scdash/rules.py` (the one constant and the docstrings that said the view was off), `tests/test_wiring.py` (the turned-on case, and the pin route's 400 words); by the lead's rulings (T453): `scdash/views.py` and `scdash/pickgroups.py` (the keys `obj_n`, `obj_of`, `progress` and the waiting pin's title, T456; a held row's `pinnable`, review finding 5) and `scdash/service.py` (the pin route's 400 words, without the contract id: review T453), with `tests/test_views_tracker.py`, `tests/test_pickgroups.py`, `tests/views_baseline.py` and `STATE.md` | TR1 with §6.10's three keys; TR-D (chosen, §6.10); T277 P5; the page stages queued before it | UP-R43, R58's last sentence; captures of each state beside the chosen design's (`design/updates/tracker/`), in the four frames |

**Phase 3: combat** (CB1 on `main` and CB-D chosen, 2026-12-08; CB2's parts A, B1 and B2 on
`main`, 2026-12-09: `e3baf56`, `44bb081`, `2ef88de`. Complete).

| Stage | What | Owns | Waits on | Done when |
| --- | --- | --- | --- | --- |
| **CB1** | Combat's model in a ship and on foot (§7.1, §7.2). Two parts, L and M, one commit (ruling U84): L the lookups (`RefData.stock_fit`, `family_contracts`' `up_to`; the catalogs' card and its wording functions; `State.tally_recent`), M the model | `scdash/views.py` (Combat's parts), `scdash/refdata.py` (`stock_fit`, `family_contracts`' `up_to`), `scdash/catalogs.py` (`pay_cell`'s `up_to`, `family_card`, `tag_words`, `faction_words`, `own_text`, `harm_text`, `offered_text`; the row's `harm` and `group_tone`, the site cell's `own_text`, the catalog's `families_text`, the card's `contracts_text`), `scdash/state.py` (`tally_recent`), `tests/test_views.py`, `tests/test_views_combat.py` (new), `tests/test_catalogs.py`, `tests/test_state.py`, `tests/views_baseline.py` (the strip table), `tests/test_views_tracker.py` (the strip table's assertion), `STATE.md` (ruling U83) | TR1; FW3b; FW2d-b on `main` (the builder chain whole) | UP-R35, R36 |
| **CB-D** | The design: Combat with a brief, with picked families, on foot with the site lines; the contract table with its tier choice | as TR-D | TR-D chosen | as TR-D, against §7.1, §7.2 and §5.4 |
| **CB2** | The page: Combat's blocks; the contract table as the catalog component's second use; the way from the tracker's empty state to the contract table; the contract families' row of "Picked". Three parts, A, then B1, then B2, each reviewed (ruling U94): A Combat's blocks; B1 the contract table as a layer, with one door in "Picked"; B2 "Picked"'s CONTRACTS group and the other ways in | the page chain's files; a new test file a part: `tests/test_page_combat.py`, `tests/test_page_contracts_table.py`, `tests/test_page_contracts_ways.py` | CB1, CB-D, TR2, T277 P4 | UP-R44 for the contract table, UP-R45 for Combat; captures in the four frames |

**Phase 4: cargo and trade** (CG1a and CG1b's part L on `main` and CG-D chosen, 2026-12-09; DK2,
DK3 and part M on `main` (`c5818c3`), then CG2's parts A1 `b1ee5c7`, A2 `8560336`, B1 `9e98dd3` and
B2 `451396d`, the last on 2026-12-10. Complete).

| Stage | What | Owns | Waits on | Done when |
| --- | --- | --- | --- | --- |
| **CG1a** | Cargo's model for contracts: the manifest with its total and its own grid, Cargo's own `brief` for the haul, the pickup line; Travel's `stops_there` (§7.3, §7.4, §7.11). One Worker | `scdash/views.py` (Cargo's contract part, Travel's one key), `tests/test_views_cargo.py` (new), `tests/views_baseline.py` (the strip table), `tests/test_views_tracker.py` (the strip table's assertion), `STATE.md` | CB1; task T484 | UP-R37. **Built** (T497, review T501; on `main` 2026-12-09, `512361f`): the brief's "The model" as written, rulings U98 to U104, U115 and U116; Travel's `stops_there` reads "at least" with a drop-off in boxes (F-C). Not drawn (CG2) |
| **CG1b** | Cargo's model for trade, two parts, L and M, one commit: L the lookups (`RefData.sells`, `trades_at`; `catalogs.goods_row`, `goods_card`, `prices_from`) and the picks block's `goods.here` with its name; M the goods cards, buy-here, the trades, Travel's `goods_there`, Selling's `goods` (§7.5, §7.8, §7.11) | L: `scdash/refdata.py`, `scdash/catalogs.py`, `scdash/pickgroups.py` (two keys), `tests/test_catalogs.py`, `tests/test_pickgroups.py`. M: `scdash/views.py`, `tests/test_views_trade.py` (new), `tests/views_baseline.py` (the strip table), `tests/test_views_tracker.py` (the strip table's assertion), `STATE.md` | CG1a (part M; part L may run beside CG1a) | UP-R38, R39; the goods catalog's bytes unchanged but for its `rev`, which moves once at this stage's landing, for DK2 and DK3 (the design's model keys, ruled in `.claude/scbot/notes/UPD4/RULINGS.md`, "THE DESIGN filled (T513)": DK1 `goods_line` and DK4 `last_session.text`, part M's; DK2 the `at` entries' days and DK3 `goods_text`, part L's files). Part L on `main` 2026-12-09 (`88643b3`), without DK2 and DK3 |
| **CG-D** | The design: Cargo with several hauls, with goods cards, buy-here and the trades; Travel's and Selling's new lines; the goods table; "Picked"'s goods group | as TR-D | CB-D chosen | as TR-D, against §7.3 to §7.5, §7.8, §7.11 |
| **CG2** | The page, four parts, A1, A2, B1, then B2, each reviewed: A1 Cargo with contracts and Travel's stops; A2 Cargo with trade, the plan-or-picks switch, Travel's and Selling's goods; B1 the goods table as a layer; B2 "Picked"'s goods group and the ways in. "THE DESIGN" is filled (`.claude/scbot/notes/UPD4/briefs/CG2.brief.md`); the page's one new giving-way rule is `DECISIONS.md` PG-19, and half cards for goods are PG-17 as widened | the page chain's files; a new test file a part: `tests/test_page_cargo.py`, `tests/test_page_cargo_trade.py`, `tests/test_page_goods_table.py`, `tests/test_page_goods_ways.py` | A1: CG1a, CG-D, CB2. A2: CG1b (with DK1 and DK4 on `main`), A1. B1: A2 (with DK2 and DK3 on `main`). B2: B1 | UP-R44 for the goods table, UP-R45 for Cargo, Travel and Selling |

**Phase 5: the other activities** (on `main` whole, 2026-12-10: AC1 `57285f3` and AC2b `f720a92`,
built side by side; AC-D chosen and filed, `5ad06d8`; AC2a `09a599d`; AC3's parts T `0d9efc7`, V
`23254b0` and L `30147ed`. The order is ruling U122's, not the one first planned. Built and tested;
not yet seen in a session).

| Stage | What | Owns | Waits on | Done when |
| --- | --- | --- | --- | --- |
| **AC1** (reads the game) | `blueprints.json` with each blueprint's `pools` (the command `python tools/gameplan_catalog.py blueprints`), its loader, `families_awarding`, the blueprint catalog (§7.9) | `tools/gameplan_catalog.py`, its test and fixture, `dashboard/reference/blueprints.json`, `dashboard/reference/crafting.json` (regenerated: only `_meta.generator` and `generated` moved), `scdash/refdata.py` (the loader and the one lookup), `scdash/catalogs.py` (the blueprint catalog and its route's body), `scdash/service.py` (three places: `_build_catalogs`, `_api_catalog_blueprints`, `board_hints["catalog_revs"]`; ruling U121), `tests/test_reference.py` (the table's check), `tests/test_catalogs.py` | CG1b; FW2d on `main` | UP-R40, R56, R61; the table's size and the tool's run time in the report |
| **AC2a** | The Crafting view's model; Now's digest of the picked blueprints; Idle's "Picked" line (§7.9) | `scdash/views.py` (those parts), `scdash/board.py` (the view's dispatch), `tests/test_views_crafting.py` (new), `tests/views_baseline.py` (the strip table) and its assertion, `STATE.md` | AC1 and AC2b (ruling U122) | UP-R41 |
| **AC2b** | Idle's fleet block; the health block on Now (§7.12, §7.13). Salvage's scan list from the effective place is T277's P3's (`19a6d48`, §12 change 3), not this stage's (ruling U123) | `scdash/views.py` (those parts), `tests/test_views_fleet.py` (new), `tests/views_baseline.py` (the strip table) and its assertion, `STATE.md` | nothing (beside AC1, ruling U122) | UP-R42 |
| **AC-D** | The design: Crafting, the blueprint table, Now's and Idle's new lines | as TR-D | CG-D chosen | as TR-D, against §7.9 and §7.12 |
| **AC3** | The page: Crafting, the blueprint table, the new lines, in three parts one after the other, each with a browser test file of its own (ruling U129): **T** the blueprint table as the catalog component's fourth spec and "Picked"'s BLUEPRINTS group (`tests/test_page_blueprints_table.py`); **V** the Crafting view and its two actions (`tests/test_page_crafting.py`), which **turns `crafting` on** in `plan.VIEWS`, in the same commit; **L** Now's `crafts` and `health` and Idle's `fleet` (`tests/test_page_now_idle_lines.py`) | the page chain's files; `scdash/plan.py` (the one name) | AC2a, AC2b, AC-D, CG2 (part T needed only AC1 and the design; ORDER.md in `UPD5/`) | UP-R44 for the blueprint table, UP-R45, R58's last sentence |

**Phase 6: self-checks and docs** (RC1 on `main` 2026-12-10, part P `f5b3b0f` and part R `b0c429c`,
reviewed by T591 and fixed in `210c431`; RC2 on `main` 2026-12-11, `c8685df`; DOC, task T601. Built and
tested over invented recordings and the 48 real ones on this PC; §8 says which checks came up).

| Stage | What | Owns | Waits on | Done when |
| --- | --- | --- | --- | --- |
| **RC1** | The recorder's projection, the reader's new log kinds, checks K1 to K7; two parts in one worktree, P (the projection's keys and the pin's marks) then R (the log kinds and the checks), then one review round after the commit (ruling U128) | `scdash/service.py` (`page_projection`, the pin route's mark), `scdash/recorder.py` (the page keys), `scdash/recordread.py`, `scdash/recordcheck.py`, their tests, `tests/test_recordcheck_k.py` (new) | AC1 (both edit `service.py`, ruling U121) | UP-R46; UP-R47 for K1 to K7, each on an invented recording made by the recorder itself |
| **RC2** | Checks K8 to K15 | `scdash/recordread.py`, `scdash/recordcheck.py`, their tests | RC1 | UP-R47 for K8 to K15, the same way |
| **DOC** | `dashboard/CLAUDE.md`, `DECISIONS.md` (whatever §11's entries still lack), this file's §2, the after-patch lines for the new tables and for `--fetch-pay` in the root `CLAUDE.md` §7 and `tools/CLAUDE.md`, `README.md` if the set-up changes | those files | everything | UP-R48 |

**Rules that are easy to break,** for every stage's brief:

- The payload is pure and worded: no clock, nothing left for the page to format, every text through
  the scrubber. A new input to the build goes into `Service._board_inputs()`.
- Nothing P1 built is renamed, reshaped or re-read differently. New keys and new routes only.
- A missing table judges nothing, and a null from a table is drawn as nothing or "?", never as a
  default word or a zero.
- **An estimate is worded "est." and names its source**; a single contract's figure from the log or
  a record never is, and a span over several contracts is when any figure in it is an estimate.
  Nothing of SCMDB's goes into a tracked file.
- **Nothing states or compares the user's rank.** A rank requirement is the record's, and that is all.
- **No ship class is named from tags**, and no time figure is worded while its unit is null.
- A view name the page cannot draw is never sent: `contracts` and `crafting` are turned on only by
  the page stages that draw them.
- No stream value enters the state. Limits are counted in the log's event time.
- Examples in tracked files are invented. A mission id, a title, an amount of the user's money or a
  place they were at exists only under `data/`; the handle and player id an `<EndMission>` line
  prints exist nowhere.
- Portrait first (PG-9): every page change is measured and captured at 1080x1920 with the terminal's
  band on and off before landscape, in the region the screen is met in (T277's design brief, "The
  frames").

## 10. What the Reviewer checks, and attacks first

Written as properties the design must hold, where each is enforced, and the test that shows it.

1. **The new changing routes are changing routes like the others.** Enforced by the server's change
   class and its exact-fields check. Shown by wiring tests that send each route without the token,
   with a foreign `Origin`, with an extra field, with `true` for a number, with a key of 10,000
   characters and with control and bidirectional characters in it: each is refused, the error text
   is bounded and scrubbed, and `state.json` is unchanged.
2. **Nothing a request carries reaches the page as text except through a table.** A family, a
   commodity, a blueprint or a tier is stored only as the table's own key. Shown by a pick that
   differs only by case, read back in the table's spelling.
3. **P1's picks are untouched.** P1's own tests pass unchanged after FW1; a block written by P1 reads
   the same before and after; `POST /api/picks/show` still takes exactly `{"show"}`.
4. **The brief never says more than the record.** UP-R10's pinned rows and UP-R50's counts; UP-R12;
   and a test that fails if any view words a null as a word. On foot: two candidate sites that
   differ give "?" (UP-R36), and "surface" never reads as "in the open".
5. **An estimate never passes as a fact.** Every figure from `pay.json` and every `for_ship` carries
   "est."; a `pay.json` of another build is ignored (UP-R54); no tracked file holds a row of
   SCMDB's.
6. **The tracker cannot mislead about what is held.** Carried contracts are never in `held` (UP-R24);
   a contract ended by either end line leaves `held`, and an unknown state word ends nothing
   (UP-R18); the leading contract is one function (UP-R33).
7. **The new rules cannot take over.** UP-R30's comparison, and states built to tempt them: two
   hauls and no pin (Cargo, not the tracker); a bounty and a haul with the haul pinned (Cargo); a
   bounty and a haul with a waiting pin on a third (the tracker); a haul accepted while a bounty is
   held, then the haul's first objective 10 s later (still the tracker: the accept's burst), then
   the bounty's next objective (Combat); a buy two hours and one second old; a buy with a plan run
   current; the Golem with the knob on Salvage (a ship with a job: Mining stays); an operator word
   of "?"; and, before TR2, any of these with `TRACKER_ON` as committed (never the tracker).
8. **A hand pick outlives `bought`**, as it does T277's two rules (UP-R29).
9. **Old and new meet without loss.** A user block with the four groups, saved by P1's build, keeps
   all four (P1's carry rule; UP-R3). A pin survives a new session while its contract is a carried
   row, and is dropped when it is neither held nor carried (UP-R6).
10. **Nothing private leaves the log.** No event, sample, summary field, recording field or test
    holds the handle or the player id of an `<EndMission>` line; the projection holds no amount, id
    or title (UP-R46).
11. **Where a build is most likely wrong:** the family key when a giver's name has punctuation or is
    missing; the span of a family with one contract; a family flag when the contracts differ
    ("some"); a shape expression that swallows a later row's templates (the counts catch it); a
    legacy row read as if it had a template; a haul with a drop-off at two places of one name; the
    manifest when one contract's objectives were withdrawn; `bought` after a sale whose result is
    not "Success"; the ledger when the newest summary is unreadable, and the history when the
    current session has ends of its own; a pin made on a contract that ends in the same second; a
    completed push for an objective a notice already completed (counted once); a catalog table
    re-sorted under the pointer between two clicks.

## 11. Decisions

### The user's (answered 2026-12-05; Q8 on 2026-12-06)

Put to the user by the lead on 2026-12-05, each with its recommendation; these are the user's
answers [user]. Each is also an entry of [`DECISIONS.md`](DECISIONS.md): Q1 to Q5 are VW-11 to
VW-15, Q6 is DP-11 (DP-6 amended with it), Q7 VW-16, (a) VW-17, (b) TM-18 and Q8 VW-18.

| # | Question | The user's answer | What it set here |
| --- | --- | --- | --- |
| **Q1** | When should the Contracts screen come up by itself? | **With contracts of different kinds held and none pinned, and it steps aside by itself once the log shows one of them being worked** (an objective update after the newest accept). Pinning stays optional. First answered as the plan recommended (up until a pin); asked again with the review's cost, that the screen would stay up instead of Combat or Cargo until a click in flight, the user chose the review's version. | §5.7's rule and its `worked_t`; §6.7; UP-R27; K12, K13 |
| **Q2** | In a ship with no single job (the Hyūn mines and salvages), should the view follow the mode knob? | **Yes, only when the band's MODE word is known.** | rule `operator` (§5.7); UP-R28 |
| **Q3** | After a commodity is bought with no contract, should Cargo come up until it is sold? | **Yes**: only where Now would show, for at most two hours. | rule `bought`; UP-R29 |
| **Q4** | Set your rank with a giver by hand, so the contract table can say what is open to you? | **No.** Rank stays out. The contract table shows each contract's rank requirement without saying whether the user meets it. (Against the plan's recommendation.) | the first version's `standing` group, its payload, the "yours:" comparison and the count "since" are gone (§5.2, §5.5, §6.2, §7.1, UP-R25, UP-R35) |
| **Q5** | Crafting as a screen of its own, reached by hand? | **Its own screen**: picked blueprints as cards with "Pick its ores" and "Start a timer". | §7.9; stages AC1 to AC3 |
| **Q6** | Pay is computed by the server and is in no game file. Show SCMDB's estimate? | **Yes, local "est."**: SCMDB's estimate fetched to the PC, kept out of git, worded "est." with its source. (Against the review's and the lead's recommendation of "?" until the log prints it. The user was told that SCMDB's license text is contradictory, which is DP-6's reason, and that no stage built the fetch yet.) The per-ship trade figure (`for_ship`) was named in the question and falls under the same answer. | §5.3.9; stage FW2e; UP-R54. **DP-6 is widened for this one use**, and VW-5 ("a gap rather than a guess") keeps its rule everywhere else: an estimate shows only worded as one |
| **Q7** | A last-7-days line on the Contracts screen? | **Yes.** | §6.5's history; UP-R25 |
| **(a)** | The fleet block: on Now and Idle, or on Idle only? (Raised by the review.) | **Idle only**: never during play, so it cannot read as a reminder to claim a ship. | §7.12; UP-R42 |
| **(b)** | The stream's warning lights (hit, missile, shields) as dashboard alerts? (Raised by the review.) | **No.** | §7.1; §13 |
| **Q8** | On a ship whose guns sit only in turrets, what should Combat's stock-fit line read? (Raised by FW2d's review; put to the user on 2026-12-06.) | **"turrets only"**: two words in place of "none", no figures, and the line keeps its three items. (As recommended; answered 2026-12-06, about 3:42 PM.) | §7.1 `ship.fit` |

**The tracker's design** (the Designer's two questions, put to the user from TR-D's captures on
2026-12-06): the leading contract as one full card and the rest as rows (`DECISIONS.md` VW-19); a row
that does not lead carries the short brief (VW-20). §6.10.

### Mine, open to change

- **M1.** The new picks live inside P1's `picks` object, as groups set whole by one generic route.
- **M2.** The pickable unit for contracts is a family (giver, shape, setting, side of the law), not a
  single contract: 2,343 rows cannot be picked from, and the game offers a family's contracts by
  place and rank. A family's key holds a shape id that never changes (§5.3.4).
- **M3.** A pin by mouse says which contract leads; without one the contract worked last since the
  newest accept leads, else the most recently touched (`rules.leading`, ruling U18). A pin waits across a launch while its contract is a carried row (§6.4).
- **M4.** The contract table opens with its "Solo" filter on, which hides only a family every
  contract of which the record itself rates as not to be done alone: step 7 of its mental-load,
  risk or skill scale (the three scales are the lead's ruling of 2026-12-06, for a user who plays
  alone). 2 of the 170 are on this build, each of one contract; the 22 families that hold such
  contracts beside others stay, marked with the share on the row and on the tier it sits in (§5.4).
- **M5.** No countdown, and no time figure at all, until two recordings agree on the unit (§5.6).
- **M6.** Carried contracts come from the last session in the world only, within 72 hours, in their
  own group, and drive no rule.
- **M7.** The limits: 6 families, 6 goods, 4 blueprints; `bought` holds two hours; 8 held rows; the
  history's 7 days over at most 200 summaries. The Designer's measurements (T8) may lower a count;
  for the tracker's rows a count is the most a frame draws, and the page's fit counts the rest
  (§6.6).
- **M8.** No view for medical, exploration, refueling or racing: their lines go where the user
  already looks.
- **M9.** The tracker's model is built before Combat's and Cargo's, though the user named Combat
  first: both stand on its contract rows and briefs. Combat's stages come first after it.
- **M10.** Site facts are keyed by site and read from the records' tags and faction records (the
  factions' default reaction [game, T074's read, not re-read], confirmed by FW2b's first step); "in the
  open" comes only from a hand entry with a cited source; a family says all, some or none of its
  sites; a held contract shows a fact only when every site it can be at agrees (§5.3.7).
- **M11.** A family pick may carry a hardest tier (`up_to`), from the tier words in the contracts'
  names. It says what the user is after, not what rank they hold: Q4 stands.
- **M12.** A contract counts as worked on an objective notice or a completed push, but not within 60
  s of its own accept (`ACCEPT_BURST_S`; K13 gathers the evidence for the figure).
- **M13.** A completed push completes the objective a notice named: the reads showed the ids are the
  same (§3.3). An in-progress push is only counted.
- **M14.** Pay's order is the log, the record, the estimate; an estimate of another build is not
  used (§5.3.9).
- **M15.** Target ships are described by the records' tags (faction, combat class, pilot skill); no
  ship class is named until K14's notes have been read (§5.3.8).
- **M16.** A new view's name, and the tracker's rule, are off until the page stage that draws the
  view turns them on (§5.5).
- **M17.** Four chains of stages, and no two stages that share a file side by side (§9).
- **M18.** The quick timer on Refinery and the med bed's "treated" mark are dropped (§13).
- **M19.** The service's memory line for this plan's stages is 45 MB of private working set, in
  place of the build history's 30 MB, which the service had passed before FW3 (32.3 MB on `main`);
  the brief table is read at the start and kept (§5.3.10). The user set no figure, only
  "performant as much as possible".
- **M20.** A ship's `fit` says where the stock weapons sit and never who fires them: a turret's guns
  and racks are apart, in `turrets`, on every row alike (§5.3.10; rulings U56, U57, U60).
- **M21.** A crime's lifetime is not worded while its unit is unknown; `law.crime`'s text is the
  felony word alone (§7.1; ruling U58).
- **M22.** An empty missiles list reads "turrets only" where the turrets hold racks: the user's answer
  about guns (Q8) carried over to missiles (§7.1). The user was asked about guns only.

## 12. What this plan asked of T277, and what T277 took

Each was for T277's owner to take or leave. Where each stands on 2026-12-05:

1. **`picks.clean` carries unknown keys through.** *Taken*: P1's fix round built it, with the
   service's own bounds for the user block's other keys (§5.2), on `main` since commit `428d3ef`, in
   `dashboard/scdash/picks.py` [seen, 2026-12-05]. FW1 builds on
   it and changes nothing in it.
2. **T277 §4.8's line "No pick of salvage, cargo or contract things".** *Stands as T277's own
   scope*: this plan adds the groups beside P1's keys, and T277's text needs no change beyond a
   pointer here, which is its owner's to add.
3. **Salvage's scan list takes the effective place** (T277's stage P3). *Taken*: stage P3 built
   Salvage's scan list by the effective place (T277's NP-R43, on `main` since `19a6d48`), so stage
   AC2b's clause about it is settled, and gone from §9 (ruling U123).
4. **The ore table is built as a component fed by a column list.** *Taken into the design*: D1's fix
   round draws the ore table from one list of columns; P4's brief, when written, carries it.
5. **The desk panel's "Picked" section is drawn to grow.** *Taken into the design*: D1's fix round
   draws it as a list of groups.
6. **Rule order.** T277's `sold_here` and `refinery_here` stay directly above `else`; this plan's
   `bought` goes between them and `else`. No change to T277's text is needed.

## 13. Not planned, and considered and rejected

**Not planned, and why**

- **Offers on the contract board.** The log's "Contract Available" notices carry a title and no
  contract behind it, and the board's content is the server's. The contract table says what exists
  and what it needs; it cannot say what is on offer now.
- **The user's rank with a giver.** Never logged, and the user decided against setting it by hand
  (§11, Q4). A contract's rank requirement is shown; whether the user meets it is not.
- **Missile, hit and shield warnings as alerts.** The stream has the warning lights; the user
  decided against alerts from them (§11 (b)). The game's own HUD and sound say them sooner and
  closer to the eye.
- **Hull and shields.** No reading on 4.10. The cells wait for 5.0's readings to be seen on LIVE.
- **What is aboard** (cargo, ore, salvage, materials): no source (VW-5).
- **A route planner** (stops in order, with fuel and time). That is the game plan's work; this plan
  serves the user who has none current.
- **Reputation as a figure.** Never logged.
- **Group content** beyond its mark in the table.
- **A map or positions.** The stream gives no position on 4.10.
- **Anything on the freight elevator.** Its log line carries a count of entities and nothing else.

**The activities not served** (§4, row 22). Each is in the game today; none gets a view, a rule or a
table of its own:

- **Arena Commander and Star Marine.** Game modes of their own, outside the persistent universe the
  dashboard's rules and tables describe. None of their log lines has been read `[verify]`; if the
  user plays them, the first log shows what they write.
- **Engineering and damage control** (fires, fuses, repairing a component). No line of it has been
  read in a log `[verify]`, and the stream's power flags are already on the ship band. Not planned
  until a log shows what it writes.
- **Insurance claims.** A claim's timer is the game's own, at its terminal; a claim line in the log
  is reported [ref] and not read. The fleet block is kept to Idle so that nothing reads as a
  reminder to claim (§11 (a)).
- **Shops and outfitting.** `shops.json` names 310 shops [game]. What to buy and fit is the game
  plan's work, and the parts a ship has fitted now are not known to the dashboard (§7.1).
- **Looting.** Nothing about loot is in the log lines read `[verify]`.
- **Contested zones**, and the hangars they lead to. Indoor, timed, and contested by other players
  [ref]; none of their timers is in the log lines read. Close to group content.
- **Smuggling.** The goods table's `legal` mark (T7) is all the data there is.
- **Stealth.** The stream carries no signature reading on 4.10 [seen]; there is nothing to show.

**Considered and rejected**

- **A second object beside `picks`** ("choices") for the new groups: two names for one idea, and a
  second "Picked" on the page.
- **One route per group:** three routes with one body shape; the generic route keeps the server's
  checks in one place.
- **Picking single contracts:** see M2.
- **A rank set by hand** (the first version's `standing` group, with a count of contracts completed
  since): the user's no (Q4).
- **Pay as "?" until the log prints it:** the review's and the lead's recommendation; the user chose
  the local estimate (Q6).
- **Committing SCMDB's estimates as a tracked table:** its license text contradicts itself (DP-6).
- **The tracker staying up until a pin:** the first version's rule. It would hold the screen instead
  of Combat or Cargo until a mouse click in flight; the user chose the rule that steps aside (Q1).
- **The tracker as a layer over the view** (as the tables are): it is something to look at while
  flying, so it is a view, with a rule and a hand pick like the others.
- **Carrying held contracts across launches as if held:** not seen in any log (T3); a row that says
  "held" for a contract the game dropped would be confidently wrong.
- **In the open or indoors per contract family, by hand** (the first version's M10): a family spans
  many sites and the server picks one, so a family-level word says more than any record does.
- **"Surface" read as "in the open":** bunkers are surface sites.
- **Naming target ships from the spawn tags:** the rule that turns tags into classes is assumed, and
  it fails on 23 of 606 tag sets (K14 gathers the evidence first).
- **A deadline counted from the record at once, marked "est.":** two unknowns stacked, the unit and
  the start (§5.6).
- **`timeToComplete` shown as the time allowed:** it is the pay calculation's expected duration, not
  a deadline (§3.2).
- **Estimating a rank from reputation per contract:** the record's amounts are known, the
  thresholds between ranks and any bonus are not read; and rank is out (Q4).
- **A rule that brings up Combat from the stream's hit or missile light:** a stream value choosing a
  view for a few seconds, then leaving; the views would flap in every fight.
- **A low-countermeasures alert:** the ship band shows both counts on every view.
- **The operator mode for a ship that has a job:** the Golem would leave Mining whenever the knob
  passed another detent.
- **Trading runs as a view of their own:** the same stops, grid and prices as Cargo, under another
  name.
- **A Crafting rule by place:** fabricators are the user's own items, in no table, and crafting
  leaves nothing in the log.
- **A fleet block on Now:** during play it could read as a reminder (the user, (a)).
- **A quick timer on Refinery that the "work order completed" notice clears:** a quick timer already
  ends at the time the user gave it, seconds from the notice, and marking it would need a third
  field on a built route that takes exactly two.
- **A "treated" mark from a med bed's surgery line:** the line is in none of the user's logs (W3).
- **The salvage line `SetSalvageRepairAmmoCount_NoTarget` as evidence of scraping:** every one of
  its 671 lines in the logs names another player's salvage head.
- **A "Solo" filter on a family's worst mental-load step:** it would hide 20 families in which 437
  of 553 contracts are not rated "not soloable" (§5.4).
- **Group content read from the mental-load scale alone** (as FW3 built it): 17 rows the mental
  scale rates lower are at step 7 of the risk scale ("Without help Player and Ship die") or of the
  skill scale ("PvE PvP large group action eg warzone"), and two families of one such contract each
  would read as soloable (§5.4).
- **The site cell's unlisted contracts counted from the rows:** a contract that is not on foot has
  a null `sites` too; the family's `site.no_list` is the count (§5.4).
- **"est." only where an end of a family's pay span is an estimate, or before each end by its own
  source:** the first gives, as the record's, a range that estimated contracts are only believed to
  fall in; the second reads the same for one estimated end as for two (§5.3.9).
- **Reading the brief table at the first lookup instead of at the start:** the contract catalog
  needs it at the start, and the first pick or contract asks for it seconds later (§5.3.10).

## 14. Open points

What is not settled, who settles it and how. None blocks a stage: each either has a stage's first
step, a self-check that gathers its evidence, or shows as "?" until then.

| # | Open | How it is settled |
| --- | --- | --- |
| PENDING-4 | how a ship's default loadout nests mounts, turrets, racks and shields | **Settled by FW2d (2026-12-06)**: §5.3.10. |
| T1, T2 | the unit of `expected` and of `deadline`; whether the window counts from the accept | K8, from two timed-out contracts that agree; an Architect then sets the unit and the constant (§5.6) |
| T3 | whether a held contract outlives a launch | K9, from the logs of two launches with a contract held between them |
| T6 | the brief table's size and memory | The size: each builder stage measures. The memory: measured by FW3 and its review (§5.3.10); each later service stage measures against the 45 MB line (UP-R61) |
| T7 | stock and a legal flag in the price table | **Read by FW3:** the price table's builder keeps neither, so `legal` is null on every row; a later fetch may add them |
| T8 | how many rows and cards fit the portrait page | each design stage measures, in the region the screen is met in |
| S1 | the site of the 32 on-foot contracts whose search finds none (a parent location or produced tags) | a further read of the game's files, when a family the user picks is among them; "?" until then |
| S2 | that an interior type tag means indoors, and that a group's faction is read as §5.3.7 says | **Narrowed by FW2b's review (2026-12-06):** six interior tags, the sites under each pinned; the distribution centers' exterior wings and security compounds read "?" (since T468 "mixed" and "open", by hand entries). **Narrowed again by T468 (2026-12-08):** each tagged site's tag was compared with its place's containers: 33 of the 34 read a place (30 their own, 3 through an owner variant or the instances of their tags; `UGF_Outlaw_Stanton1` none), all 81 of those places hold an enclosed container and none reads open; 35 of the places read "mixed" by the place reader (a bunker or facility beside its surface outpost) where the tag reads the site "indoors", and the tag still decides. Still a method that the tag says where the fight is: no run of the user's has been compared with a site's reading. The first comparison is a run the user reports or captures; an Architect reads `sites_by_interior_tag` before CB1's brief |
| S3 | the shapes of SCMDB's files and the key that joins its contracts to the game's | **Settled by FW2e (2026-12-06):** the contract's internal name, and nothing else; 1,759 of 1,763 joined (§5.3.9) |
| S4 | whether a timed-out contract's `<EndMission>` line prints the time-out text | the first such line in a log; if it prints a key instead, an Architect corrects K8's match |
| S5 | `ACCEPT_BURST_S` (60 s) | K13's notes |
| S6 | which ship classes answer a spawn option's tags | K14's notes |
| S7 | what a hauling order's `max_scu` of 0 means | K5's notes: the SCU a recorded haul asked for beside its record's least |
| S8 | how a haul prints its stops: every drop at the accept, or one at a time | K5's notes; until then the manifest's `short` keeps a total from reading whole (ruling U100) |
| W2 | whether "You have joined channel '<ship>'" marks walking aboard | K15's notes; if it does, an Architect adds it as evidence of boarding (T277's mining evidence and the fleet block would both gain) |
| W3 | the med bed's surgery line [ref] | the first log of the user's that holds one; nothing is built before |
| W4 | what a race logs | a recording of one race, if the user ever flies one |

Since stage RC2 (`c8685df`) the checks this table names exist; `record --checks` prints what each has
gathered. K8's candidate time-out texts are `recordread.TIMEOUT_REASONS` (two `global.ini` strings
[game]); S4 is settled by the first `<EndMission>` line of a timed-out contract. Of these, only K9's
and K13's and K15's notes have come up (§8): one held contract named again by a marker line, five
accepts each followed within 1 ms by its first objective notice, and five own-ship channels joined
before the pilot's seat [seen, 2026-12-10]. None settles its point yet.

### Review T301 round 2, for the stage briefs

The confirming review (T301 round 2, 2026-12-05: "ready to commit after small text changes") left
five findings for the briefs of the stages they touch, not for this text. They are listed as the
review wrote them; whoever writes those briefs takes them in.

4. **§5.7, rule `contract` and its leading contract; stage FW6 (medium).** The text promises "the
   worked contract's own view", but the lead stays the most recently touched, and an accept or a
   notice on another contract touches it too (`state._touch`). The review's fix: with no pin, lead
   by `worked_t` when one is later than the newest accept.
5. **UP-R51's `site_for` clause; stages FW2b and FW3.** The clause is tagged FW2b, which may not
   touch `scdash/`; FW3 builds the lookup, but its "done when" (R14 to R17, R55, R54) does not list
   it. The review's fix: move the clause to FW3.
6. **§5.3.7's hand file; stage FW2b.** FW2b's "done when" passes with an empty hand file, so "In the
   open" may ship nowhere. The review's fix: name the earlier site research (memory
   `sc-sniping-sites`) in its brief as the first source, and ask for the count of entries in its
   report.
7. **§9's chain table; stages TR2 and AC3.** The table gives the service chain all of `scdash/`, yet
   TR2 and AC3 (page chain) edit `scdash/plan.py`, `scdash/rules.py` and `tests/test_wiring.py`. No
   later service stage lists those files, so it holds in fact; the review's fix: say the exception
   in the table.
8. **Small.** (a) §5.7 and §6.7 should say that for a haul whose objectives the log does not print
   (about half [ref]) the tracker does not step aside by itself (stages FW6, TR2). (b) §5.3.4's cells
   show `\|`, the table's escape; copied, it is a literal pipe (the counts catch it) (stage FW2a).
   (c) Three examples (§5.4's goods catalog, §7.5's Cargo model, §7.9's crafting card) named real
   places under "every example is invented": changed here to invented names (Example City, Example
   Station).

## 15. What the review changed

The second Architect's review (T301, 2026-12-05: "ready after changes") and where each finding is
answered. The user's answers are in §11; the reads behind the fixes are in §3.

| Finding | Answered in |
| --- | --- |
| H1: the brief could not be built from the text | §5.3.2 (every field's record path, with counts), §5.3.3 (legacy rows and sub rows), §5.3.4 (the shapes as data, their counts the test); UP-R10, R11, R49, R50 |
| H2: `site` sat on a family, with no stage to fill it | §5.3.7 (facts keyed by site; a family says all, some or none; a held contract only what its sites agree on); §7.2; stage FW2b; UP-R51, R36 |
| H3: rule `contracts` turned on before a page could draw it | §5.5 (view names and the rule off until the page stage); stages FW6, TR2, AC3; UP-R58 |
| M1: the switch's route read as P1's route changed | §5.2, §5.8: P1's `/api/picks/show` untouched; the goods switch is `/api/picks/group/show` |
| M2: the pin dropped at every session start | §6.4 (the pin waits while its contract is carried); UP-R6 |
| M3: the ledger left out today, could miss 7 days, and `dismissed` had no rule | §6.5; UP-R25, R26 |
| M4: the push lines' shapes and state words were not in the plan | §6.3 (the shapes, the mapping, unknown words counted); UP-R18 |
| M5: the manifest's total undercounted and the grid "fit" | §7.3 ("at least", and "?" for the grid); UP-R37 |
| M6: stages that collided or were too large; things with no owner; reads in no stage | §9's four chains; CG1 and AC2 each split in two, RC1 in two, FW2 in five; `ship.fit` has FW2d and UP-R53; the `treated` mark and the refinery timer are dropped (§13); the reads are done (§3.4) or are self-checks (§14) |
| M7: K8 fit any failed contract, and one could flip the countdown | §5.6; K8 comes up only on the time-out reason, notes only, and two must agree |
| Low: activities missing even as not planned | §4 row 22; §13 |
| Low: nothing linked a picked blueprint to the families that award it | §7.9 (`pools`, `families_awarding`, the card's `from`); UP-R56 |
| Low: a family pick had no difficulty bound | §5.2, §5.3.5 (`up_to`); UP-R55 |
| Its answer on §12 item 1 | taken by P1's fix round (§12) |
| The questions it found missing | asked: (a), (b), and the per-ship estimate under Q6 (§11) |
| From its notes: 2,276 against 2,343; a stable shape id in the family key; time figures of 0 and -1; "never null" against a null pin; "Pick its ores" replacing the list; Cargo's `ledger` beside the ledger module; UP-R42 without a verb; UP-R30's open exception; a family flag whose contracts differ; `catalog_revs` beside `catalog_rev`; where the MODE word comes from; `where` with no rule | §3.2; §5.3.4; §5.3.2; §5.5; §7.9 and UP-R45; §7.5 (`trades`); UP-R42; UP-R30; §5.3.5; §5.5; §5.7; §6.2 |