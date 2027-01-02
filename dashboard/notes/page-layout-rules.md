# The layout rules a design works inside, the keys beside the controls, the hands block

Moved word for word from this folder's old long notes file: lines 2998 to 3079, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: The layout rules a design works inside · The keys beside the controls (plan T781 stage P1, Dec 14; DECISIONS PG-29 to PG-31) · The hands block (plan T781 stage P2, Dec 14; DECISIONS VW-58).

### The layout rules a design works inside

Every view and every change to one is designed inside these rules. Most are decisions with an
entry of their own; the rest are stated here.

- **A glance from the seat.** The page is read at arm's length and beyond, by someone whose hands
  are on a stick and throttle: if a view cannot be read in about two seconds, it has too much on
  it. The numbers the user acts on (scan readings, quality figures, countdowns) get the largest
  type (DECISIONS PG-5).
- **The regions** are the strip, the alerts, the view, the feed and the terminal's region, laid out
  as *The arrangements* above says; alerts sit across the top of the view and timers live inside
  the views (VW-6); the terminal takes a column in landscape and a band in portrait (TL-9).
- **Portrait first** on the 1080x1920 side monitor, terminal band on and off; landscape kept
  working (PG-9, PG-4). Type sizes are set per layout, never scaled with the window (PG-5).
- **Nothing under 18 px** (PG-2), but for a forced layout drawn smaller (ST-8).
- **What a view may carry:** what fits whole. A view drops its least important blocks first and
  says how many rows it cut (PG-5); its main words are never cut (PG-15). The live views do not
  scroll by design: scrolling is only a fallback when nothing else fits. The rig reference is the
  one section built to be operated with the mouse, so it may scroll, page and filter (RG-2, RG-4).
- **One design system:** colors, type and spacing come from the stylesheet's tokens, and no view
  names a color of its own (PG-3; `tests/test_page_static.py`, `COLOR_LITERAL`). Red, amber and
  green always come with a shape and a word (PG-1). The faces are Bahnschrift for the page and
  Cascadia Mono, then Consolas, for the terminal (`--f-ui` and `--f-mono` in `web/style.css`).
- **Nothing that asks for attention by itself:** no sound (PG-8), nothing moving while idle (PG-3),
  and the window never takes the focus (WN-8).
- **Times are local, dates month first**, in American spelling, as everywhere in the project.
- **Looked at, not only tested.** Every view a change touches is captured in both orientations,
  with the terminal on and off, and looked at by its builder and its reviewer: alignment, spacing,
  hierarchy, nothing clipped. A view that works but looks rough is not done.

**The keys beside the controls (plan T781 stage P1, Dec 14; DECISIONS PG-29 to PG-31).** With the
controls block's `keys` "ok" or "old" (stage K4's payload, `STATE.md`), a row whose actions hold other
inputs gains one key line under its job (`.kl`, made by `rowKeys`), one group (`.kg`) per action with a
press, labeled by the action's label when its part has more than one action, else by the part's job when
the item has more than one part. A press is `keyPress(input)` (`.kp`: the `dev`'s icon `#i-pad`, `#i-kb`
or `#i-mouse` from the sprite, one `.kc` cap per word joined by "+", the tag; `.kp--yours` with "was" and
dashed `.kc--old` caps for a changed key, `.kp--cleared` with "removed" for a cleared one, nothing for a
cleared one that replaced nothing; `.kp__tag--shared` boxed); `keyPresses(inputs)` looks at the first `KEYS_SCAN` (64) inputs, orders them
controller, keyboard, mouse, and then keeps `KEYS_MAX.inputs` (six; ordered first, so a controller press late in the payload is drawn: review T803 F4; the hands block passes its items' inputs the same way), and `keyLine(inputs)` makes one group of them (the keyboard-only list's rows,
and stages P2 and P3). The keyboard-only list (`keysList`, `.ctl__extra`, its own "+N more" scope, a
sub-head `h3.ctl__sub` with "+N more in the rig reference") (N at most `KEYS_MORE_MAX`, 9,999, plus the rows the fit drops: an absurd `total` prints a plain figure) sits under the rows, in two columns, three in
a view region 1,500 px wide or more. Each new part is drawn in a guard of its own and only from the
payload's shape (a malformed part is left out, the row and the block still drawn); `KEYS_MAX` bounds what
is drawn. With `keys` "none", absent or unknown the block is the one drawn before. **The fit's levels**
are named beside `CTL_SHRINK`: the list's rows `CTL_LIST_AT` 8.5 (before the type steps), a keyed block's
rows past the sixth `CTL_KEYED_ROWS_AT` 7.95 (a view's own `rowAt` kept: Mining's 2.45), and every key
line at once `CTL_KEYS_AT` 7.9, as one empty element `i.ctl__keysunit`, made only when the block draws a
key line; while it is dropped the stylesheet hides every key line, the list and the "old" note and shows
"keys in the rig reference" in the head. A block with no key line keeps rows past the sixth at
`CTL_ROWS_AT` 7. The list's box and its sub-head are hidden by the stylesheet while no row of it is drawn,
so the fit's second pass cannot leave a sub-head alone. `fit()` is unchanged. A keyed row wraps only while
its line is drawn, and its job keeps the box it has without the line (KY-V7). Tests:
`tests/test_page_keys.py` (the fifteen row states, the list, the crowded scenes of the five views in the
four shapes at the design's regions, hostile shapes, `keys` none and absent against main's page; that test reads main's page from git (commit a647275) and, in a copy with no `.git`, skips saying KY-V8 was NOT checked; `KEYS_MAIN_GIT` naming a git directory (the main checkout's `.git`) lets it run there, read by that test alone as `git --git-dir` (never set GIT_DIR for the suite); the real-service test `KeysFromTheService` (and `test_page_hands.HandsFromTheService`) runs a service with an invented actions list in its data folder and picks views from a page of its own, since TRK_FEED answers POST /api/view in the page; about
6 min); captures of the built page in the git-ignored `data/design/keys/built/`.

**The hands block (plan T781 stage P2, Dec 14; DECISIONS VW-58).** With "Rig controls" on and the
message's top-level `hands` (stage K4, `STATE.md`) of `context` "ground", "tool" or "foot", one block
(`handsBlock`, `div.ctl.hands.frame`, key `hands`) shows the controller's and the keyboard's controls in
hand: the head (`#i-pad`, `title`, "+N more in the rig reference" counting `total` (at most `KEYS_MORE_MAX`, 9,999, as the keyboard-only list's) less the rows drawn plus
the rows the fit drops, `keys may be out of date` for "old"), the name line (`.hands__name`, the
multi-tool's head after it in `.hands__head`), then each group (`.hands__g`: `h3.ctl__sub`, a
`dl.ctl__list` of rows made as the keyboard-only list's, with `keyLine`), or "?" (`.hands__q`) with `keys`
"none" or unknown or no group. `handsData` reads the payload into a clean copy (a shape not §4.7's: no
block; at most `HANDS_MAX` 2 groups and 16 rows; `since_s` left out, so a message that changes only it
rebuilds nothing). **Where:** `handsHere(prio, rowAt)` at each of the five activity views' strip call
sites (`m.controls ? controlsBlock(...) : handsHere(...)`, the strip's block level and row level; Combat
not when downed), and `footHands` in `renderView`, which appends it once after the own blocks of
`HANDS_FOOT_VIEWS` (Now, Mission, Contracts, Refinery, Crafting, Selling), never with an `otab`, a `.ctl`,
or a view drawn as its frame only; never on Preflight, Idle or the reference. **How it gives way:** in the
strip's place the type steps at `CTL_SHRINK`, a later group's rows at `HANDS_LATER_AT` 7.5, the first
group's rows past `CTL_KEEP` at the view's `rowAt` or 7; on the six other views every unit is in
`HANDS_BAND`, above every `data-cut` of the views' own: steps 9.8 (the block's `data-shrink`), later rows
9.5, first-group rows past the sixth 9.3, the head timer chip 9.2 while the block is in the view (6,
`CHIP_AT`, otherwise), the block 9.1. The first group's first six rows have no level. A group with no drawn
row is hidden by the stylesheet. **The held height:** `fit()` calls `handsBeforeFit()` first (every chip's
level, both ways; the block's `min-height` from `handsHold` only while the view, the region's border box,
`ctlWord` and every other block's JSON are as at the last fit, else cleared and forgotten) and
`handsAfterFit()` last (keeps the block's height on the layout's 1/64 px grid, `HANDS_GRID`, or forgets it
when no block is drawn or the fit dropped it). A head's timer chip is known by the property `__chip`, not an
attribute, so with no hands block the page is as it was before P2. Tests: `tests/test_page_hands.py`.
