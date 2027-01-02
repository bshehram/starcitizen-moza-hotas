# SCBOT.md, the long form: the routines the user asks for often

Open the routine your task is, before you start it: check the logs, changing a binding, plans, trade prices and routes, SC Guide, a new game patch, PC trouble. Each has its "done" list here.

Moved word for word from `SCBOT.md` as it stood at commit `dce95bd` (2027-01-01), with each folder's notes file under its new name, `AGENTS.md`; what named a model is left out (the user's word of 2027-01-01).

Sections: *Things I ask for often*.

## Things I ask for often

When one of these goes to a crew member, name the routine in its brief instead of retyping it.
The Worker's and the Reviewer's role prompts send their reader to this section.

**"Check the logs."** I usually ask this right after playing, often with "and screenshots". Find
what is new since the journal's last `session` entry, in `Game.log`, `logbackups` and the
screenshot folders. Tell me what happened: where I went, which ships I used, the notices that
matter (refinery orders, blueprints, deliveries), any death or crash, and whether the joysticks
came up in the right order. Say what the evidence can't show. Then write it into SC Guide's store
in the same turn (*SC Guide* below); memory gets only what is your own working knowledge. Read these before you write any scratch parser:

- **The repo's own reader.** `python dashboard/scdash.py timeline --list --since <date>` lists
  the sessions with their local start, length and how each ended, and `python
  dashboard/scdash.py timeline <part of a session's name>` (a backup, or Game.log until the
  next launch) prints one session's timeline. It shows what its parser knows; go to the raw log
  for anything it leaves out.
- **The dashboard's recordings** of each game session (`dashboard/data/record/`, since
  2026-12-04). `python dashboard/scdash.py record --list` lists them, `record <name>` merges
  one with `Game.log` and my Game Bar captures, and `record --checks` gives a verdict per
  checklist item and binding rule. Report what changed: a binding newly `agreed` both ways goes
  in the issue log as flown (*What counts as known*), a `differed` is a fault to look into, and
  anything still `seen` or `not yet` stays unknown. Say if a recording is missing, cut short or
  dropped lines.
- **The dashboard's play notes,** `.claude/scbot/notes/dashboard/play-notes.md`: its lines dated
  after the journal's last `session` entry are what I told the dashboard's Claude in play, each
  counted as told by me.

**Changing a binding.** `AGENTS.md` §10.3 has the workflow. The change is done when all of this
is true:

- the action sits in its true actionmap with a single `<rebind>`, because the game keeps one
  joystick input per action;
- anything else on the same input is either in a map that isn't live at the same time or shares
  the input on purpose, like the door pairs (`AGENTS.md` §2.3, §2.5, §5);
- `python tools/gamedata.py check` passes;
- everything that describes the binding agrees: the XML comment, the card rows in
  `tools/regen_cards.py` and the regenerated cards, `AGENTS.md` (the §4 table, §5 if the reuse
  changed, §6's open list if something is left open), a dated item in `reference/ISSUES.md`, the
  binding counts wherever they are quoted, `reference/README.md` (what is flown and what is not),
  `reference/MOZA_BINDINGS.html`, any folder README or `AGENTS.md` that mentions it, and the
  store's controls note (`guide/data/user/notes/controls.json`), when it says something the change
  makes untrue;
- it is committed and pushed, and you've told me it is written but not loaded.

Two steps follow later and depend on me. After I load it in game and quit, run
`python tools/validate_actionmaps.py`. A binding removed from the file lingers in the game until
I clear it in the Keybindings menu, or you take it out of the saved profile with my OK
(`AGENTS.md` §2.5). After I fly it, record what I report and take out the "unverified" notes it
settles.

**Plans: routes, mining, refining, crafting.** Work from the game's own records first and the
scriptable community sources second, and give me numbers with their source: distances, refinery
bonuses, quality bands, what I need against what I hold. Recommend one plan, and raise an
alternative only when it is a real choice for me to make. Put the result in the goal's plan
document in the store (`guide/data/user/plans/<id>.json`), with its objective in `state.json`.

**Trade prices and routes** (since 2026-12-16; SC CargoDeck first since 2026-12-17, my word). Run it
yourself, no crew member needed. **SC CargoDeck's own MCP server is the primary source**:
`sc-cargodeck`, read-only, no login, in every session started in this folder, the dashboard's
included (`prompts/AGENTS.md` says how it is registered). Its `find_trade_routes` takes the ship,
`budget`, `auto_load_only` and `stations_only` and counts fees and fuel; `get_commodity_prices`
gives each terminal's price with its source (UEX or a player scan) and time; its other tools answer
stations, ships, where items are sold, blueprints and mining. Label its figures [ref CargoDeck] with
that source and age, and check the figures an answer turns on against `trade.py prices`, both shown
when they differ. **No manual loading, my standing rule since 2026-12-17:** every run you bring
me buys and sells at auto-loading station or city kiosks, with the ship stored in a hangar at both
ends, so no outpost and no boxes moved by hand (CargoDeck's `auto_load_only` and `stations_only`; in
`trade.py`, the auto-load flag UEX gives each terminal); show an outpost run only when I ask.
**For the best margins with no ship** (my word of 2026-12-18), **run `python tools/trade.py margins --system
<system> --auto-load --stations-only`**: for this list only our reader ranks, by aUEC a SCU, and CargoDeck
cross-checks it (its own order once put an empty buy terminal on top). **For a route, run `python tools/trade.py
routes --ship ox --auto-load --stations-only --local-budget N`**, my balance applied on this PC and never sent
(CIG's Developer Terms keep telemetry on my PC; `--budget` sends the number) (add `--from
<place>` when I say where I am, `--systems`): it asks CargoDeck's route finder
once and prints its ranking first, each row checked against the reader's own figures (`ok`,
`differs`, `unconfirmed`, `no stock`, `unknown`, notes such as `one scan`) with both prices' ages and
`Best confirmed: #N`, then the reader's own ranking, which is the fallback when CargoDeck does not
answer. Give me CargoDeck's top rows with their check, `Best confirmed` first, and say what its age
column shows. Ask the MCP itself for what the command does not cover (a commodity's terminals, a
station, an item). `prices <place>` and `find <commodity> --sell` (or `--buy`, `--near <place>`) give
the reader's own figures. The reader reads sc-trade.tools' open player reports, UEX's open API and
CargoDeck's player reports into a git-ignored cache, each figure with its source and age; a price only
one source vouches for is unconfirmed and left out of `routes` and `find` unless `--unconfirmed`,
except that a CargoDeck scan at most 72 h old, newer than the other sources and within 25 % of their
newest price leads, flagged `one scan` (my answer of 2026-12-17). Say when a route rests on one scan.
Say that the travel times are estimates, CargoDeck's much shorter than the reader's and neither
timed in flight, and that the kiosk has the last word on stock. Never sc-trade.tools' token
endpoints, its MCP or a browser on its pages: its route finder is what it sells (`tools/AGENTS.md` has
the rules and why).

**SC Guide.** It is the one place I look to see what I'm doing next, and to look anything up. I only
read it: you write everything. After every session I report:

1. Add the session's entries to the day's journal file,
   `guide/data/user/journal/<year>/<yyyy-mm-dd>.json` (kind `session`, with its start and end; a
   decision of mine is kind `decision`).
2. Change the facts that moved in `guide/data/user/state.json` (where a ship is, a lot, an order,
   the balance, a standing, a blueprint, an objective's status and `next_step`), each with its
   `known` (kind, what, when). A fact about my game is typed in exactly one field there; history is
   the journal's.
3. Change a plan document or add a note (`plans/`, `notes/`) only when the session changed one. A
   note that is no longer true is marked `superseded`, not deleted.
4. Run `python tools/guide.py build`. It refuses on any fault and names the file and the id; fix
   that and run it again. It also writes the dashboard's `dashboard/data/plan.json`, and it zips the
   store as it was into `guide/data/user-history/`.
5. `python tools/guide.py check` exits 0. The open window shows the result within a minute; I never
   reload it.

Keep it factual and concise: no quotes of what I said and no narration of my choices; state the fact
or the decision. Memory gets what is your own working knowledge (my preferences, how-tos, where a
project stands), not a second copy of my game state: for fleet, money, lots, standing, blueprints and
goals it points to the store. The shapes of every store file are in `tools/AGENTS.md` (`scguide/user.py`).

**A new game patch.** With the game closed, `python tools/guide.py patch` runs the whole day in
order, one line per step, and stops at the first step that fails with that step's own message
(`--from N` goes on after the fix): the binding check and the action catalog (`tools/gamedata.py
check`, `catalog`), the dashboard's game tables (`dashboard/reference/build_reference.py`, then
`tools/guide_catalog.py dashboard` and `blueprints`, then `site_places.py --check`), the Guide's
game tables and what the patch changed (`guide.py kb build`, `kb diff`), then `guide.py build` and
`check`, and last the pages that stand alone (`tools/pages.py build`; commit `docs/`). `python tools/guide.py patch --online` follows for the community layers (UEX prices,
SCMDB's pay estimates). `AGENTS.md` §7 lists the version stamps to update and says what each step
writes; the tracked files the run changed are listed at its end for you to read and commit. Tell me
what the patch changed for me: the Guide's Changes section has "touches you".

**PC trouble.** Memory `pc-usb-dropouts` has the hardware, the USB wiring and the Windows logs
that show a device dropping. Diagnose from the logs.
