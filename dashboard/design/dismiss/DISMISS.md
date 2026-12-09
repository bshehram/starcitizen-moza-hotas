# DISMISS: the x that dismisses a box (design, stage DX-D)

Designer, task T515, Dec 9, 2026. A private draft (git-ignored): the user chooses from its captures,
then the lead files the chosen design under `dashboard/design/dismiss/`. Drawn, rendered and measured
in a mockup; **not built, and not seen on the real panel.**

## What it is for, and the brief it answers

The user, Dec 9: "a small x or something in the upper right hand corner" of the boxes the page shows,
to dismiss them; a dismissed box stays hidden until it changes. Brief:
`.claude/scbot/notes/DX/briefs/DX-D.design.brief.md`; plan `.claude/scbot/notes/DX/PLAN.md` §4, §5.8.
The boxes with an x: an alert of the band (in full or as a line), the toast, the plan note. No x on
"+N more", `#offline`, the fit note, notes inside a screen, or a box whose data has no key.

The x is clicked with a mouse from the seat, between other things, so it must be easy to hit (44 by 44
px at least) and take no room from the view (PG-15): **no box grows and no word moves to another line.**

## The design in one paragraph

One new button, `.dismiss`: the page's own x glyph (`#i-x`, 24 px box, 2 px stroke, as the settings
pop-up's close button `.set__x`) in `--c-text-3`, in the box's top-right corner, with a 44 px wide hit
area placed where no text of the box is. At rest only the gray glyph is drawn (**option A, my pick**);
under the mouse a cell appears behind it (`--c-pane-2` fill, `--c-br` 1 px line) and the glyph turns
`--c-text`. The x is gray on every box, so on a red alert it reads as a control and not as a second
alarm. Nothing of the box moves: the x sits in room the box already has (above the title, at a line's
end, in the toast's corner, at the note's end), and where words reach that room they end where the x
begins (a cut line title gives up 20 px, the toast is 20 px wider at most so its words wrap as today).

## Where the x sits on each box (all frames)

Measured in the rendered mockup at main 06d1f4c's stylesheet (`built.css`); px of the frame.

| Box | Hit area | Glyph center (from the box's right, top edge) | What the x's room comes from |
| --- | --- | --- | --- |
| Alert in full (any level) | 44 x 44: from 8 px above the box's top edge to 36 px inside it, against the right edge | 22, 18 | The box's top padding and kind line: the title starts 37.6 px under the top (45.6 on a red alert), so the hit area ends above it. The 8 px above lie in the band's gap (12 px between alerts, 24 px above the first). In landscape the "do" column gets `margin-right: 20px`, so its words end where the hit area begins (in portrait "do" is under the body and nowhere near). |
| Alert as a line | 44 wide x the line's height + 2 px above and below (40.1 px line: 44.1) | 22, the line's middle | The line's right padding grows from 24 to 44 px: the title, already cut at the row's end, gives up 20 px. |
| Toast | 44 x 44, 5 px under the toast's top edge, against its right edge | 23, 27 (on the first line of words) | The toast's right padding grows from 24 to 44 px and its max-width from 620 to 640 px, so its words keep today's width and lines. |
| Plan note | 44 x 44: from 20 px above the note's top (8 px above the feed's top edge, in the view's empty bottom padding, `--s-5`) to 24 px under it; from 24 px inside the note's right edge to 20 px out into the feed's side padding (`--pad`, 36 or 40 px) | 2, 10 (on the note's first line, at its right edge) | The note has no frame and its words may fill two lines, so its x takes room from neither line's height nor the second line's width: the hit area ends above the second line's letters (a line is 23.4 px), and only the first line of words ends 24 px sooner (a float one line high in the words' box). A note whole today stays whole unless its first line's last words no longer fit the second line: D2 in L-on, the tightest case measured, is whole with the x and its second line still has 15 px to spare. |

### Measured (rendered mockup, every screen in the four frames)

Each figure is the box's height in px, the same with and without the x (where they differ both are given, today/with the x). Every row, the glyphs, the words lost, the smallest text and the states: `measured.md` in this folder (a copy of `.claude/scbot/notes/DX-D/measured.md`, made by summ.py; the raw figures `measured.json` and the scripts cap.py, measure.js, summ.py are there).

| Screen | Band today = with the x (P-on, P-off, L-on, L-off) | Toast | Note | View region | x's (hit areas) |
| --- | --- | --- | --- | --- | --- |
| A1 | 177.2 · 177.2 · 153.2 · 129.8 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 752 · 1232 · 661 · 684 | full 44x44 |
| A2 | 106.9 · 106.9 · 106.9 · 106.9 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 823 · 1303 · 707 · 707 | full 44x44 |
| A3 | 158.3 · 158.3 · 110.9 · 110.9 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 771 · 1251 · 703 · 703 | full 44x44 |
| A4 | 113.4 · 113.4 · 113.4 · 113.4 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 816 · 1296 · 700 · 700 | full 44x44 |
| A5 | 177.2 · 177.2 · 153.2 · 129.8 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 752 · 1232 · 661 · 684 | full 44x44 |
| B1 | 281.5 · 281.5 · 257.5 · 234.1 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 648 · 1128 · 556 · 580 | full 44x44, line 44x44.1 |
| B2 | 281.5 · 281.5 · 257.5 · 234.1 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 648 · 1128 · 556 · 580 | full 44x44, line 44x44.1 |
| B3 | 165.5 · 165.5 · 165.5 · 165.5 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 764 · 1244 · 648 · 648 | full 44x44, line 44x44.1 |
| C1 | 0 · 0 · 0 · 0 | 59 · 59 · 59 · 59 | 0 · 0 · 0 · 0 | 954 · 1434 · 838 · 838 | toast 44x44 |
| C2 | 0 · 0 · 0 · 0 | 80.8 · 80.8 · 80.8 · 80.8 | 0 · 0 · 0 · 0 | 954 · 1434 · 838 · 838 | toast 44x44 |
| C3 | 281.5 · 281.5 · 257.5 · 234.1 | 59 · 59 · 59 · 59 | 0 · 0 · 0 · 0 | 648 · 1128 · 556 · 580 | full 44x44, line 44x44.1, toast 44x44 |
| D1 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 23.4 · 23.4 · 23.4 · 23.4 | 922 · 1402 · 806 · 806 | note 44x44 |
| D2 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 46.8 · 46.8 · 46.8 · 46.8 | 899 · 1379 · 783 · 783 | note 44x44 |
| D3 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 954 · 1434 · 838 · 838 | none |
| E | 281.5 · 281.5 · 257.5 · 234.1 | 80.8 · 80.8 · 80.8 · 80.8 | 46.8 · 46.8 · 46.8 · 46.8 | 593 · 1073 · 502 · 525 | full 44x44, line 44x44.1, note 44x44, toast 44x44 |
| A1-nokey | 177.2 · 177.2 · 153.2 · 129.8 | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | 752 · 1232 · 661 · 684 | none |

Checks (summ.py): the hit areas 44 wide and 44 high (a line: its height + 4), the glyph 24 px, no painted text under a hit area or a glyph, no text painted past its box, every text whole today whole with the x (same lines, not cut), a cut text losing at most 44 px, no x on "+N more" or the keyless alert, nothing under 18 px in the boxes. Failed:

- none


## Each element, each state

The glyph is 24 by 24 px (PG-2's floor is 18). What each state draws, on every box:

| State | Glyph | Cell behind it (`::before`, the part of the hit area inside the box) |
| --- | --- | --- |
| At rest | `--c-text-3` | none (option A); a 1 px `--c-line-2` frame (option B) |
| Under the mouse | `--c-text` | `--c-pane-2` fill, 1 px `--c-br` line |
| Pressed | `--c-text` | `--c-line-2` fill, 1 px `--c-text-3` line |
| Busy (the click was sent; up to 2.5 s, the box still drawn) | as at rest, the whole button at opacity .55, `cursor: progress` | as at rest |
| Keyboard focus | as at rest | a 2 px `--c-accent` outline drawn inside the cell (`outline-offset: -2px`), so it never crosses the box's edge or its bracket |

Busy is the page's own busy (`[aria-busy="true"]` dims `.pbtn`, `.sw__b` the same way): nothing moves,
the glyph only dims, and `change()` already sets `aria-busy` on the control it was given. The cell is
inset 1 px from the box's top and right edges (2 px on a red alert, inside its 2 px frame), so the
corner bracket and the red frame stay whole under the mouse.

**A line alert's x needs one thing a full alert's does not:** its room. A full alert has empty room
above the title; a line has none, so the line's right padding becomes the x's 44 px and the title,
already cut at the row's end, ends 20 px sooner. Its hit area is the line's height plus 2 px of the gap
above and below (44 px for a 40 px line).

**Signal surfaces.** Alerts and the toast keep the dark look in both looks (ST-9, ST-10): inside them
the x's tokens resolve to their dark values, so the x is the same in the light look. The plan note is on
the feed's ground and follows the look.

**On a red base color (ST-4)** the alerts keep their exact colors (border, mark, hatching); the x is
gray and draws no fill at rest, so it is not read as part of the stop sign or the hatching. The focus
ring uses the accent, which is pale on a red rig (ST-3).

## Markup and CSS for the builder

The button is the **last child** of the box it closes, built as app.js builds its other buttons:

```js
// app.js: one helper; the click is the plan's (PLAN §5.8: change("/api/dismiss", {key}, btn, ..., e))
function dismissButton(label) {
  const b = h("button", "dismiss", icon("x"));
  b.type = "button";
  b.setAttribute("aria-label", label);       // "Dismiss: " + the alert's title; the note: "Dismiss: the plan's note"
  b.title = "Dismiss";
  return b;
}
```

- **Alert in full** (`renderAlerts`, the `box`): `h("div", "alert alert--" + tone, icon, body, do, dismissButton(...))`,
  only when the alert has a `key`.
- **Alert as a line** (the `line`): `h("div", "alert alert--... alert--line", icon, kind, title, dismissButton(...))`,
  only with a `key`. The "+N more" line never gets one.
- **Toast** (`toast(text)`): after `ui.toast.append(icon("warn"), h("span", "", text))`, append
  `dismissButton("Dismiss the message")`. A click on it hides the toast as a click anywhere on it does today.
- **Plan note** (`#plan-note`, a `<p>`): `renderPlanNote` appends the button after the `<span id="plan-note-t">`
  when `notice_key` is a text, and removes it otherwise.
- `#offline`: no button (the band's CSS below is scoped to `.alerts > .alert`, so the banner is untouched).

The CSS is `dismiss.css` in this folder, all of it, except its last two rules (option B, mockup only).
It needs nothing else from the page: every value is a token of `web/style.css` or a length named
there. The rules that matter most:

```css
.dismiss { position: absolute; z-index: 1; display: flex; align-items: center; justify-content: center;
           width: 44px; height: 44px; margin: 0; padding: 0; border: 0; border-radius: 0;
           background: transparent; color: var(--c-text-3); cursor: pointer; }
.dismiss .i { position: relative; font-size: 24px; stroke-width: 2; color: inherit; margin: 0; }
.alerts > .alert { position: relative; }
.alerts > .alert > .dismiss { top: -8px; right: 0; padding-top: 8px; }
.alerts > .alert--line:has(> .dismiss) { padding-right: 44px; }
.alerts > .alert--line > .dismiss { top: -2px; bottom: -2px; height: auto; padding: 2px 0; }
.toast:has(> .dismiss) { padding-right: 44px; max-width: min(640px, calc(100cqw - 16px)); }
.toast > .dismiss { top: 5px; right: 0; }
.plan-note:has(> .dismiss) { position: relative; }
.plan-note > .dismiss { top: -20px; right: -20px; padding-top: 16px; }
.plan-note:has(> .dismiss) > span::before { content: ""; float: right; width: 24px; height: 1lh; }
```

Rules a build could get wrong:

- `.dismiss .i` must say `color: inherit; margin: 0`: the boxes' own icon rules (`.toast .i`,
  `.plan-note .i`) would otherwise color the x amber and move it.
- The full alert's `top: -8px` is what keeps the hit area off the title; `padding-top: 8px` keeps the
  glyph inside the box. Neither may be dropped for a "cleaner" `top: 0`, which puts 6.4 px of the hit
  area over a warn alert's title.
- The landscape `margin-right: 20px` on `.alert__do` is undone in the portrait container query, which
  must be the same query as the built `.alert` one.
- The plan note's x is placed from the feed's paddings: `top: -20px` is the feed's top padding (`--s-3`,
  12 px) and 8 of the view's 24 px bottom padding (`--s-5`), `right: -20px` is inside the feed's side
  padding (`--pad`, 36 or 40 px). If one of those paddings shrinks, these follow it. The float is a
  `::before` of the note's `<span>`: `setText(ui.planNoteT, ...)` keeps it, as it changes only text.
- The toast's `max-width` grows only with the x (`:has(> .dismiss)`), so a toast built without one is
  as today.

## What is new to the system, and what is reused

- **New:** one button style, `.dismiss` (PG-3). No new color, type size, line or spacing value.
- **Reused:** the `#i-x` glyph and its 24 px / 2 px size (`.set__x`), the text tokens `--c-text-3` and
  `--c-text`, the cell's `--c-pane-2` / `--c-br` (the page's hover pair), `--c-line-2`, the busy
  dimming (.55, `cursor: progress`), the accent focus ring.

## Captures

All in `captures/`, named `<screen>_<frame>[_light|_red].png`; frames P-on, P-off (portrait
1080x1920, terminal band on, off), L-on, L-off (landscape 1920x1080).

Look at these first: `E_P-on.png` (everything at once), `B2_P-on.png`, `A1_P-on_options.png`, `B1_P-on_options.png`, `E_P-on_options.png`, `B2_P-on_red.png`, `A1-hover_P-on_zoom.png`.

- **Every screen in the four frames, the design (option A), dark** (64): `A1-nokey_L-off.png`, `A1-nokey_L-on.png`, `A1-nokey_P-off.png`, `A1-nokey_P-on.png`, `A1_L-off.png`, `A1_L-on.png`, `A1_P-off.png`, `A1_P-on.png`, `A2_L-off.png`, `A2_L-on.png`, `A2_P-off.png`, `A2_P-on.png`, `A3_L-off.png`, `A3_L-on.png`, `A3_P-off.png`, `A3_P-on.png`, `A4_L-off.png`, `A4_L-on.png`, `A4_P-off.png`, `A4_P-on.png`, `A5_L-off.png`, `A5_L-on.png`, `A5_P-off.png`, `A5_P-on.png`, `B1_L-off.png`, `B1_L-on.png`, `B1_P-off.png`, `B1_P-on.png`, `B2_L-off.png`, `B2_L-on.png`, `B2_P-off.png`, `B2_P-on.png`, `B3_L-off.png`, `B3_L-on.png`, `B3_P-off.png`, `B3_P-on.png`, `C1_L-off.png`, `C1_L-on.png`, `C1_P-off.png`, `C1_P-on.png`, `C2_L-off.png`, `C2_L-on.png`, `C2_P-off.png`, `C2_P-on.png`, `C3_L-off.png`, `C3_L-on.png`, `C3_P-off.png`, `C3_P-on.png`, `D1_L-off.png`, `D1_L-on.png`, `D1_P-off.png`, `D1_P-on.png`, `D2_L-off.png`, `D2_L-on.png`, `D2_P-off.png`, `D2_P-on.png`, `D3_L-off.png`, `D3_L-on.png`, `D3_P-off.png`, `D3_P-on.png`, `E_L-off.png`, `E_L-on.png`, `E_P-off.png`, `E_P-on.png`
- **The light look (A1, B2, C2, D2) and a red base color (A1, B2)** (24): `A1_L-off_light.png`, `A1_L-off_red.png`, `A1_L-on_light.png`, `A1_L-on_red.png`, `A1_P-off_light.png`, `A1_P-off_red.png`, `A1_P-on_light.png`, `A1_P-on_red.png`, `B2_L-off_light.png`, `B2_L-off_red.png`, `B2_L-on_light.png`, `B2_L-on_red.png`, `B2_P-off_light.png`, `B2_P-off_red.png`, `B2_P-on_light.png`, `B2_P-on_red.png`, `C2_L-off_light.png`, `C2_L-on_light.png`, `C2_P-off_light.png`, `C2_P-on_light.png`, `D2_L-off_light.png`, `D2_L-on_light.png`, `D2_P-off_light.png`, `D2_P-on_light.png`
- **The x's states on A1 (in full) and B1's first line, P-on, dark and red (with a 3x crop, _zoom)** (40): `A1-busy_P-on.png`, `A1-busy_P-on_red.png`, `A1-busy_P-on_red_zoom.png`, `A1-busy_P-on_zoom.png`, `A1-focus_P-on.png`, `A1-focus_P-on_red.png`, `A1-focus_P-on_red_zoom.png`, `A1-focus_P-on_zoom.png`, `A1-hover_P-on.png`, `A1-hover_P-on_red.png`, `A1-hover_P-on_red_zoom.png`, `A1-hover_P-on_zoom.png`, `A1-press_P-on.png`, `A1-press_P-on_red.png`, `A1-press_P-on_red_zoom.png`, `A1-press_P-on_zoom.png`, `A1-rest_P-on.png`, `A1-rest_P-on_red.png`, `A1-rest_P-on_red_zoom.png`, `A1-rest_P-on_zoom.png`, `B1-busy_P-on.png`, `B1-busy_P-on_red.png`, `B1-busy_P-on_red_zoom.png`, `B1-busy_P-on_zoom.png`, `B1-focus_P-on.png`, `B1-focus_P-on_red.png`, `B1-focus_P-on_red_zoom.png`, `B1-focus_P-on_zoom.png`, `B1-hover_P-on.png`, `B1-hover_P-on_red.png`, `B1-hover_P-on_red_zoom.png`, `B1-hover_P-on_zoom.png`, `B1-press_P-on.png`, `B1-press_P-on_red.png`, `B1-press_P-on_red_zoom.png`, `B1-press_P-on_zoom.png`, `B1-rest_P-on.png`, `B1-rest_P-on_red.png`, `B1-rest_P-on_red_zoom.png`, `B1-rest_P-on_zoom.png`
- **Options A (my pick) and B, P-on; _options is the two side by side, A on the left** (9): `A1_P-on_opt-A.png`, `A1_P-on_opt-B.png`, `A1_P-on_options.png`, `B1_P-on_opt-A.png`, `B1_P-on_opt-B.png`, `B1_P-on_options.png`, `E_P-on_opt-A.png`, `E_P-on_opt-B.png`, `E_P-on_options.png`
- **Today's page (no x), for comparison: every screen in P-on, E in the four frames** (19): `A1-nokey_P-on_today.png`, `A1_P-on_today.png`, `A2_P-on_today.png`, `A3_P-on_today.png`, `A4_P-on_today.png`, `A5_P-on_today.png`, `B1_P-on_today.png`, `B2_P-on_today.png`, `B3_P-on_today.png`, `C1_P-on_today.png`, `C2_P-on_today.png`, `C3_P-on_today.png`, `D1_P-on_today.png`, `D2_P-on_today.png`, `D3_P-on_today.png`, `E_L-off_today.png`, `E_L-on_today.png`, `E_P-off_today.png`, `E_P-on_today.png`

## What is not proven

- **Drawn, not built.** The boxes are drawn by `dx.js`, which mirrors `renderAlerts`, `toast` and
  `renderPlanNote` of `web/app.js` at 06d1f4c line for line, on that commit's stylesheet; "today" in every
  measurement is that mirror with no x, not the built page itself. The view behind the boxes is the picks
  mockup's Mining view (an older mirror), there only to give the band and the feed their places.
- No real pointer has touched the x, and nobody has seen it on the side monitor.
- The hover, pressed and focus states were forced in a headless browser (mouse events, `focus()`), not
  reached by a hand.
- The keyboard focus ring on a red rig uses the pale accent next to a red alert; judged from one capture.
- The smallest text on the mockup's page is 12 to 14 px, never in a box: the backdrop's controls block at
  its type steps (PG-14's exception) and the picks shell's strip date under the current stylesheet. In the
  boxes nothing is under 18 px in any screen or frame.
- **Found, not this design's to change:** in portrait with the terminal's band on, the toast (`bottom:
  24px`, right-aligned under the switcher's menu button) is drawn over the terminal band, so its x sits a
  hand's width from the terminal's "Click to type" (`E_P-on.png`, `C1_P-on.png`). A near miss only gives
  the terminal the focus. Whether the toast should sit above the band is a question for the lead.
- **Before filing:** screen A1's words name a keyboard model ("Joystick (Razer Huntsman V3 Pro)"), taken
  from the brief's data, and the backdrop's strip shows a balance and a ship from the picks mockup's
  invented shell. Check them in the privacy scan before any of this goes under `dashboard/design/`.

## Decisions

| # | Question | Recommendation (first) and the other option | What each costs | Answer |
| --- | --- | --- | --- | --- |
| D1 | How the x looks at rest | **A: the gray glyph alone; its cell shows under the mouse.** B: a framed cell at rest (as the settings close button). | A is the quietest: nothing on the box but a small gray x in the corner bracket. B reads as a button from farther away, but adds a frame to every alert, line, toast and note, next to the alert's own bracket. | the user's |
| D2 | Where on a full alert | The top-right corner, above the title (the user's words). Mine, open. | The only room a full alert has without moving words; in landscape the "do" words end 20 px sooner. | mine |
| D3 | The toast's width | 20 px wider when it has an x, so its words do not re-wrap. Mine, open. | The toast covers 20 px more of what is under it for its 7 s. | mine |
| D4 | The line's title | Ends 20 px sooner (padding 24 to 44). Mine, open. | About two characters less of a title that is cut already. | mine |
