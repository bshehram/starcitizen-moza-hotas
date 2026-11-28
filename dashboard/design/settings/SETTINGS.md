# The settings pop-up: base color, appearance, layout

The implementer's brief for the settings pop-up ([`../../PLAN.md`](../../PLAN.md), work queue
item 5), written by the design session of 2026-11-28. It also holds the light look and the forced
layout, because the pop-up's two new settings need them. Workers build from this file, in three
stages; a reviewer checks each build against it. It is an addition to the base color's design,
[`../theme/THEME.md`](../theme/THEME.md): read that file first.

## Where it stands

- **Designed and mocked up on 2026-11-28. Not built.** Nothing in `scdash/`, `web/` or `tests/`
  has changed for it.
- **It builds on THEME.md's stage A** (the base color), which is not built yet either. All three
  stages here go after it.
- The mockup is the real page: 20 screens frozen from a running test instance (both ways up,
  the terminal region on and off), shown through the page's own stylesheet after the changes this
  file asks for. It is in the git-ignored `dashboard/data/design/settings/` on the PC where it was
  made: `index.html` lists its 82 captures and 11 sheets. [`settings.css`](settings.css) beside
  this file is the mockup's stylesheet additions, tracked as the reference.
- The designer looked at every sheet, and at the pop-up, the gear, the light Mining view and the
  light rig page at full size. **The user has seen none of it.** No second Architect has reviewed
  it.
- Five questions are the user's ("Questions for the user", at the end); the fifth is THEME.md's
  open one, with the light look's captures added. Stage S1 is built to the first one's
  recommendation and stage S2 to the second one's; show the captures with them.

## What it is for, and what it is not

The user, 2026-11-28, about 11:03 AM: "id like a small gear icon for a settings pop up modal and
the settings i think we can put there that i can configure from the UI is putting in the 0,0,255
color code 'base' for example for the theme to use (while keeping our existing alert colors the
same across the themes) and also a setting for portrait or landscape mode and maybe even a
light/dark/system mode as well".

Their two answers of about 12:05 PM (PLAN §15): the layout has three choices, "Follow the window"
(the default, today's rule), "Landscape" and "Portrait", and a forced layout in a window of the
other shape "scales or scrolls; the design says which". And Light / Dark / System is wanted in the
first version.

So: **a gear in the status strip opens a modal pop-up with three settings.** The base color, as
THEME.md defines it. The appearance: Dark, Light or System. The layout: Follow the window,
Landscape or Portrait.

It is not:

- **A second store.** Each setting is one key of `data/config.json`, the file THEME.md already
  uses. The service writes it; the page never does.
- **A place for every setting.** The other keys of `config.json` (the port, the poll times) stay
  in the file. The terminal's switch is stage 4b's.
- **A way to move red, amber and green on an alert.** An alert, the failed-preflight screen and
  the "no connection" banner look the same in every theme and in both looks, to the pixel.
- **A rotation of the page.** "Portrait" picks the portrait layout. Turning the picture by a
  quarter turn is what Windows' own display setting does (question 3).

## The facts it rests on

- **[seen 2026-11-28, in the code]** The page's layout is chosen by 14 media queries in
  `web/style.css` (`orientation`, `max-width`, `max-height`), by `100vw` / `100vh` on `.app`, and
  by `vw` / `vh` in `--term-w`, `--term-h`, `.panel` and `.toast`. The view region is already a
  size container, `view`, and its arrangement follows its own shape. One rule zooms a window of
  3000 x 1700 or more (`:root { zoom: 1.5 }`), and `app.js` has `zoom()`, which divides positions
  measured on the screen by that zoom in three places (`openPanel`, `toast`, the rig reference's
  scroll into view).
- **[seen 2026-11-28, headless Edge 158]** A probe page (the designer's scratch folder):
  - `light-dark(<light>, <dark>)` held in an unregistered custom property is resolved by each
    element that uses it, from that element's own `color-scheme`. Under a root with
    `color-scheme: light`, text took the light value; inside an element with
    `color-scheme: dark` it took the dark one, in `color` and inside `linear-gradient()`.
  - `color-scheme: light dark` follows the emulated `prefers-color-scheme` with no script.
  - Container queries on a wrapper (`@container page (orientation: portrait)`, and
    `((orientation: portrait) or (max-width: 1499px))`) work, and `min(780px, 41cqw)` declared on
    `:root` resolves against the wrapper where it is used.
  - A wrapper of 1920 x 1080 with `transform: scale(0.5625)` in a 1080 x 1920 window keeps the
    landscape rules (its layout is untouched), and a `position: fixed` child stays inside it. A
    `<dialog>` outside the wrapper is drawn at full size in the middle of the window, and
    `showModal()` moves the focus into it.
- **[seen 2026-11-28]** The rewritten stylesheet against the real page: each of the mockup's 20
  frozen screens, drawn through `page.css` (the page's stylesheet after `build_css.py`'s 11
  rules), compared with the real page's own capture of the same screen (`shoot.py --verify`, run
  twice). In the second run 8 are identical; 11 differ on 2 to 803 pixels of 2 million, by at
  most 2 of 255; one (the rig reference, landscape, terminal off) differs on 57 pixels by up to
  12 of 255, most of them in a strip 7 pixels high. A screen that was identical in the first run
  differed on 2 pixels in the second, so part of this is the renderer's own noise. No block
  moved.
- **[seen 2026-11-28]** On the light look's ground (`#EFF4FC` under base `0,0,255`), the three
  status colors as they are have a contrast of 1.60 (green), 1.63 (amber) and 2.14 (red) to 1; on
  its raised pane 1.47, 1.49 and 1.96. The page's own rule for text is 7. THEME.md's review found
  1.77, 1.80 and 2.37 on white.
- **[seen 2026-11-28]** `Server.page_vars` is a dict copied when the server is made
  (`scdash/server.py`), so a placeholder of `index.html` filled from it does not follow a change
  by itself. `_locked_change()` in `scdash/service.py` runs a change under the main loop's lock,
  answers 503 before the first read and at a stop, and publishes before the answer.
  `atomic_write()` retries a rename for up to 2 s.
- **[seen 2026-11-28, in THEME.md as revised by its review]** `/theme.css` is the only carrier
  of the color tokens; `service.theme` holds `base`, `rev`, `accent`, `pale`; the page swaps the
  stylesheet link when the revision changes; `theme.derive(base, look=DARK)` takes a look's
  record; every fixed color is a token; one bounded reader of `config.json` serves the start and
  the live look.
- **[seen 2026-11-28]** Windows' app mode on this PC is dark (`AppsUseLightTheme` is 0), so
  "System" gives the dark look here today.
- **[verify]** `light-dark()` needs Chromium 123 or later: the designer's memory of Chromium's
  release notes, not looked up. What was seen is that the Edge on this PC, 158, has it. `open`
  can also use Chrome (`window.browser`); a browser older than that would draw every derived
  color as unset.
- **[verify]** That Edge's app window takes `prefers-color-scheme` from Windows' app mode. A
  fresh browser profile follows the system by default; the window's own profile is one. Stage
  S1's "done when" has the look at it.
- **[verify]** Nothing here has been seen on the side monitor, in the app window, or under a real
  mouse. The pop-up's script exists only in the mockup.
- **[verify]** The light look's figures come from one run over 1,445 bases (the same set as
  THEME.md's first run). The wider run of THEME.md's review (10,082 bases) has not been made for
  the light record.

## The design

### The three settings

| In the pop-up | Key in `config.json` | Values | Default | Applies to |
| --- | --- | --- | --- | --- |
| Base color | `theme.base` | what `theme.parse_base` accepts, kept as `"r,g,b"` | `"0,0,255"` | every open page |
| Appearance | `theme.appearance` | `"dark"`, `"light"`, `"system"` | `"dark"` | every open page; `"system"` is resolved by each browser |
| Layout | `page.orientation` | `"auto"`, `"landscape"`, `"portrait"` | `"auto"` | every open page; each fits it to its own window |

The defaults are today's page: dark, following the window. Nothing changes until the user
chooses.

### The gear

- **Where:** the last thing in the status strip, after the switcher, 10 pixels apart from it. It
  is in the strip's first row in both layouts, with the terminal region on and off (the strip
  spans the terminal's column in landscape). Captures: `sheets/matrix_landscape.png`,
  `sheets/matrix_portrait.png`.
- **What:** a square button, 44 x 44 like the switcher's cells, with a 22-pixel gear and no
  words; `title` and `aria-label` "Settings", `aria-haspopup="dialog"`, `aria-expanded`. It is
  quiet (`--c-text-3`) until hovered, and accent-colored while the pop-up is open.
- **Not in the switcher's group.** The switcher is a `<nav>` of views; the gear is not a view.
  In the markup the strip's last cell holds the `<nav>` and, after it, the gear.
- **The symbol** (`#i-gear`, drawn like the other icons): an eight-tooth outline and a hub.

  ```html
  <symbol id="i-gear" viewBox="0 0 24 24"><path d="M10.17 4.93L10.57 2.41L13.43 2.41L13.83 4.93L15.71 5.71L17.77 4.20L19.80 6.23L18.29 8.29L19.07 10.17L21.59 10.57L21.59 13.43L19.07 13.83L18.29 15.71L19.80 17.77L17.77 19.80L15.71 18.29L13.83 19.07L13.43 21.59L10.57 21.59L10.17 19.07L8.29 18.29L6.23 19.80L4.20 17.77L5.71 15.71L4.93 13.83L2.41 13.43L2.41 10.57L4.93 10.17L5.71 8.29L4.20 6.23L6.23 4.20L8.29 5.71Z"/><circle cx="12" cy="12" r="3.1"/></symbol>
  ```
- **While the connection is lost** the red banner takes the strip's place, as today, and the gear
  is under it. Nothing could be saved then anyway.

### The pop-up

A native `<dialog>`, opened with `showModal()`, 680 pixels wide (less in a window narrower than
712), in the middle of the window. It is a child of `<body>`, outside the frame ("The frame"), so
it is always drawn at full size, whatever the layout setting does to the page.

```html
<dialog class="set" id="settings" aria-labelledby="set-h">
  <header class="set__head">
    <h2 class="set__h" id="set-h" tabindex="-1" autofocus><svg class="i"><use href="#i-gear"/></svg>Settings</h2>
    <button class="set__x" type="button" id="set-x" aria-label="Close" title="Close (Esc)"><svg class="i"><use href="#i-x"/></svg></button>
  </header>
  <p class="set__gone" id="set-gone" role="alert" hidden><svg class="i"><use href="#i-stop"/></svg><span id="set-gone-t"></span></p>
  <section class="set__part" aria-labelledby="set-base-h">
    <h3 class="cap" id="set-base-h">Base color</h3>
    <div class="set__base">
      <span class="set__sw" id="set-sw" aria-hidden="true"></span>
      <input class="set__in" id="set-base" type="text" maxlength="32" autocomplete="off" spellcheck="false"
             aria-labelledby="set-base-h" aria-describedby="set-base-msg set-base-help">
      <button class="pbtn" type="button" id="set-apply">Apply</button>
    </div>
    <p class="set__msg" id="set-base-msg" role="alert" hidden><svg class="i"><use href="#i-stop"/></svg><span id="set-base-msg-t"></span></p>
    <p class="set__help" id="set-base-help">Red, green, blue, each 0 to 255, as MOZA Cockpit shows an LED color. The rig's blue is <b>0,0,255</b>. The hue and the saturation are used, not the brightness.</p>
    <div class="set__made">
      <span><i class="set__chip"></i><span id="set-made-t"></span></span>
      <span class="set__fixed"><svg class="i i--bad"><use href="#i-stop"/></svg><svg class="i i--warn"><use href="#i-tri"/></svg><svg class="i i--ok"><use href="#i-check"/></svg>Red, amber and green keep their meanings</span>
    </div>
  </section>
  <section class="set__part" aria-labelledby="set-app-h">
    <h3 class="cap" id="set-app-h">Appearance</h3>
    <div class="seg" role="radiogroup" aria-labelledby="set-app-h">
      <label class="seg__b"><input type="radio" name="appearance" value="dark"><span>Dark</span></label>
      <label class="seg__b"><input type="radio" name="appearance" value="light"><span>Light</span></label>
      <label class="seg__b"><input type="radio" name="appearance" value="system"><span>System</span></label>
    </div>
    <p class="set__msg" id="set-app-msg" role="alert" hidden><svg class="i"><use href="#i-stop"/></svg><span id="set-app-msg-t"></span></p>
    <p class="set__help" id="set-app-help"></p>
  </section>
  <section class="set__part" aria-labelledby="set-lay-h">
    <h3 class="cap" id="set-lay-h">Layout</h3>
    <div class="seg" role="radiogroup" aria-labelledby="set-lay-h">
      <label class="seg__b"><input type="radio" name="orientation" value="auto"><span>Follow the window</span></label>
      <label class="seg__b"><input type="radio" name="orientation" value="landscape"><span>Landscape</span></label>
      <label class="seg__b"><input type="radio" name="orientation" value="portrait"><span>Portrait</span></label>
    </div>
    <p class="set__msg set__msg--warn" id="set-lay-msg" hidden><svg class="i"><use href="#i-warn"/></svg><span id="set-lay-msg-t"></span></p>
    <p class="set__help" id="set-lay-help"></p>
  </section>
  <footer class="set__foot">
    <p class="set__where">Kept by the dashboard service in data/config.json. Every open dashboard window follows.</p>
    <button class="pbtn" type="button" id="set-done">Done</button>
  </footer>
</dialog>
```

Its look is [`settings.css`](settings.css), part 4: the desk panel's surface (`--c-pane-2`, a
1-pixel border, the accent line along the top), 48-pixel fields and cells, nothing under 18
pixels. The three-way choices are native radio buttons drawn as joined cells like the switcher's
(the checked one has the accent bar), so the arrow keys move within a group with no script.

**Opening and closing.**

- The gear opens it; so does the "Settings" button of the note beside a forced layout ("The
  frame"). Opening it closes the desk panel.
- It closes with the X, with Done, with Escape (the dialog's own `cancel`), and with a click on
  the dimmed page (a click whose target is the `<dialog>` itself). Nothing is lost by closing:
  every choice was either sent or not.
- **A real modal:** `showModal()` makes the rest of the page inert, keeps Tab inside, and gives
  the focus back to the control that opened it when it closes. The focus starts on the heading
  (`tabindex="-1"`, `autofocus`), so a stray key changes nothing and the first Tab reaches Close,
  then the color field.
- The page behind is dimmed by `::backdrop` in `--c-scrim`, light enough that a new color can be
  seen on the page around the pop-up. The pop-up is drawn from the same tokens, so it shows the
  new color itself.

**How a choice is made.** As everywhere on the page, nothing changes until the service's next
message shows it.

- **Appearance and Layout** apply on the click. The clicked cell is marked busy
  (`aria-busy="true"` on its label) until a message carries the change. A choice that was refused
  is put back, with the reason under the cells (`#set-app-msg`, or the layout's own line).
- **Base color** applies on the Apply button or Enter in the field. Apply is disabled while the
  field holds the color that is in use.
- One change at a time: the page's `busy` flag covers these as it covers the desk panel's.
- Refusals are worded in the pop-up, not in the toast (the toast is on the page, behind the
  modal). The line is "Not taken: " or "Not saved: " and the service's own reason ("The
  endpoint").

**Its states.** Captures: `sheets/states.png`.

| State | What shows |
| --- | --- |
| A color that is not one (`0,300,0`) | The field's left edge and border in the alarm ink, `aria-invalid="true"`, and under it the octagon and "Not taken: three whole numbers from 0 to 255, like 0,0,255. The color is unchanged." The swatch is hatched. |
| A new color typed, not applied | The swatch shows the typed color itself; Apply is enabled; the page has not changed. |
| A change on its way | The clicked control is dimmed (`aria-busy`). |
| `config.json` cannot be changed | Under the control: "Not saved: " and the reason. Nothing was changed. |
| The service was started with `--base` | The field and Apply are disabled, and the help line reads "This service was started with --base 0,255,0: the color is fixed until it is started without it." |
| No connection, or no message yet | A red notice across the top of the pop-up (a signal surface, the octagon, "No connection: the dashboard service is not answering. Settings cannot be changed until it is back." or, before the first message, "Connecting to the dashboard service."), and every control disabled. |
| A short window (under 800 pixels high) | The parts sit closer; under about 690 pixels the pop-up scrolls inside itself. |

**The help lines** are computed by the page, from the message and its own window:

- Under Base color, what the service made of the base: "Accent: this hue at full strength";
  "Accent: this hue, quieter, because it is close to a status color" (when `pale`, or
  `pale_light` under the light look, is above 0); "No color in this base: a gray page, the look's
  own accent" (`accent` is `"look"`). The chip beside it is `--c-accent`.
- Under Appearance: "System follows Windows' app mode, which is dark now." (`matchMedia`).
- Under Layout: "This window is landscape (1920 x 1080), and so is the layout. Turn the screen
  and the layout follows."; or "Always landscape. This window is landscape (1920 x 1080), so the
  layout is at full size."; or, as an amber note, "This window is landscape (1920 x 1080): the
  portrait layout is drawn at 56 % to fit it, so its text is smaller than usual."

**While it is open,** a message that carries other settings (a change made in another window, or
in the file) updates the controls, except a color field the user has typed in and not applied.

**Not in it,** by this design: the terminal's switch (stage 4b's, and it needs a restart today);
a reset button (three settings, each one click from its default, and the help line names the
rig's blue); presets; any other key of `config.json`.

### Appearance: Dark, Light, System

**One mechanism, in the stylesheet.** Each derived token in `/theme.css` holds both looks,
`light-dark(<light>, <dark>)`, and the sheet sets the root's `color-scheme`:

| `theme.appearance` | `/theme.css` sets | The page shows |
| --- | --- | --- |
| `"dark"` | `color-scheme: dark` | the dark look |
| `"light"` | `color-scheme: light` | the light look |
| `"system"` | `color-scheme: light dark` | the one the browser prefers, and it follows a change of Windows' app mode with no script and no message |

```
:root{--theme-rev:r0123456789ab;color-scheme:light dark;--c-bg:light-dark(#EFF4FC,#070A0F);--c-pane:light-dark(#E9EFFB,#0C1017);...}
```

The appearance is part of the sheet, so a change of it is a new revision and reaches the page as
a change of the base does: the link swap of THEME.md. The page needs no attribute and no script
for it.

**Signal surfaces keep the dark look.** A signal surface is a part of the page drawn on one of
the fixed fills: an alert of any tone (the "no connection" banner is one), the refused-change
toast, the strip's red cell (`.si--bad`), the failed-preflight view and its feed, and the pop-up's
"no connection" notice. One rule gives them `color-scheme: dark`:

```css
.alert, .toast, .si--bad, .app.is-fail .view, .app.is-fail .feed, .set__gone { color-scheme: dark; }
.alert, .app.is-fail .view, .app.is-fail .feed { color: var(--c-text); }
```

Inside them every token resolves to its dark half: the exact red, amber and green, the exact
fills, the dark look's text. So these surfaces are the same in both looks, to the pixel, and the
user's "keeping our existing alert colors the same across the themes" holds for every alert. The
second rule is needed because `color` is inherited already resolved: without it an alert's title
would take the light look's dark ink from `<body>`. Captures: `sheets/look_landscape.png`,
`sheets/look_portrait.png`, `sheets/bases_signal.png`.

On the light ground those dark fills stand out at 15.4:1 to 18.0:1, more than any text does.

**Status marks on the light ground take a status ink.** Outside the signal surfaces the page
shows status colors as small marks on its own ground: the strip's green "PASS", a red line in the
feed, a gain or a loss, a lit meter, a check on a finished step (about 40 selectors). On a light
ground the exact colors measure 1.5 to 2.1 to 1 ("The facts it rests on"), so there each takes an
ink: its own hue at the luminance text needs.

| Token | Dark look, and every signal surface | Light look, on the page's ground | Contrast of the ink on the light grounds (`0,0,255`) |
| --- | --- | --- | --- |
| `--c-ok` | `#4FDB8F` | `#00532E` | 7.63 or better |
| `--c-warn` | `#FFB23E` | `#654000` | 7.60 or better |
| `--c-bad` | `#FF8578` | `#95000A` | 7.61 or better |

- The inks are constants: they do not depend on the base. They live in `web/style.css`, as
  `--c-ok: light-dark(#00532E, #4FDB8F)` and so on, and in the light record's `status`. A test
  pins both halves.
- Each is `fit(0.0644, 0.25, hue)`: luminance 0.0644 is 7.6:1 on the darkest light ground
  (`--c-pane-2`), the chroma is as strong as sRGB shows at that luminance, and the hue is the
  fixed color's own (155.8, 73.0, 27.5 degrees).
- **The price:** a dark amber is a brown. The triangle and the word still say what it is. The
  inks are 0.122 (green to amber), 0.128 (amber to red) and 0.244 apart in OKLab; the exact
  colors are 0.210, 0.136 and 0.286.
- This is the user's question 1.

**The light look is the dark look mirrored in contrast.** Every luminance of the light record is
the dark one's mirror image around the ground:

> `(Y' + 0.05) * (Y + 0.05) = K`, with `K = (0.90 + 0.05) * (0.0029 + 0.05) = 0.050255`

`0.90` is the light ground's luminance and `0.0029` the dark ground's. Contrast ratios are
quotients of `Y + 0.05`, so **every pair of tokens has the same contrast ratio in both looks**:
the text is as far from each ground, each line as far from each pane. The hue, the saturation
rule, `fit` and the pale rule are the dark look's own code. In the light look the ground is the
lightest surface and a raised pane is a little darker, where the dark look has the ground
darkest and a raised pane a little lighter.

**The light record** for `theme.derive(base, look)`. Use the field names THEME.md's `Look` record
has; the constant names here are the first design's.

| Field | Dark | Light | How the light value is found |
| --- | --- | --- | --- |
| `--c-bg` luminance, chroma | 0.0029, 0.012 | 0.9000, 0.012 | chosen: the light ground |
| `--c-pane` | 0.0050, 0.017 | 0.8637, 0.017 | mirror |
| `--c-pane-2` | 0.0078, 0.019 | 0.8195, 0.019 | mirror |
| `--c-term` | 0.0038, 0.014 | 0.8841, 0.014 | mirror |
| `--c-line` | 0.0153, 0.025 | 0.7196, 0.025 | mirror |
| `--c-line-2` | 0.0329, 0.034 | 0.5562, 0.034 | mirror |
| `--c-br` | 0.1131, 0.044 | 0.2581, 0.044 | mirror |
| `--c-text` | 0.8290, 0.012 | 0.0072, 0.012 | mirror |
| `--c-term-text` | 0.7064, 0.015 | 0.0164, 0.015 | mirror |
| `--c-text-2` | 0.4679, 0.026 | 0.0470, 0.026 | mirror |
| `--c-text-3` | 0.3609, 0.031 | 0.0723, 0.031 | mirror |
| `ACCENT_C` | 0.130 | 0.250 | chosen: a dark color can be stronger than a light one, and with base `0,0,255` the accent comes close to the LED's own blue |
| `ACCENT_Y_MAX` | 0.536 | 0.0617 | the mirror of the dark `ACCENT_Y_MIN` (0.400): the lightest an accent may be as text |
| `ACCENT_Y_MIN` | 0.400 | 0.0617 | the same: one luminance for every hue |
| `PALE_Y`, `PALE_C` | 0.760, 0.060 | 0.0120, 0.060 | mirror: the quiet end is toward the text, which in the light look is darker |
| `ACCENT_DIM_Y`, `ACCENT_DIM_C` | 0.0760, 0.060 | 0.3488, 0.060 | mirror |
| `STATUS` (what the accent keeps away from) | the three fixed colors | the three inks, `#00532E`, `#654000`, `#95000A` | they are what stands beside the accent on a light ground |
| `FLOOR` | 0.110, 0.130, 0.170 | the same | one rule in both looks |
| `LOOK_ACCENT`, `LOOK_ACCENT_DIM` (a base with no color) | `#46D3E6`, `#1D5560` | `#00458B`, `#87A2C5` | `fit(0.0617, 0.25, 255)` and `fit(0.3488, 0.06, 255)`: the look's ink blue |

Two things in it are not mirrors, and both are choices:

- **The accent sits at its lightest allowed luminance for every hue.** The dark look prefers
  0.536 and comes down for blues; mirrored, that would prefer a darker accent and weaken every
  hue. At 0.0617 the accent is 7.8:1 on the darkest ground, the dark look's own worst case.
- **A base with no color gets the look's ink blue, not its cyan.** A cyan dark enough to be text
  is a dull teal (chroma 0.066 at most) only 0.07 from the green ink. The look is "ink blue with
  one cyan accent"; on paper its ink is the blue.

**The quiet rule in the light look.** It is the pale rule, run with the light record: near a
status ink the accent moves toward the quiet end until it is 0.110, 0.130 and 0.170 from the
green, amber and red inks. On a light ground the quiet end is dark, so a quiet accent is close to
the text.

| Base | Dark look: pale, accent to text | Light look: pale, accent to text |
| --- | --- | --- |
| `0,0,255` | 0.000, 0.226 | 0.000, 0.323 |
| `128,128,255` | 0.000, 0.227 | 0.000, 0.337 |
| `255,255,255` | 0.000, 0.184 | 0.000, 0.244 |
| `0,255,255` | 0.312, 0.141 | 0.688, 0.109 |
| `0,255,0` | 0.656, 0.097 | 0.781, 0.105 |
| `255,255,0` | 0.844, 0.074 | 0.781, 0.099 |
| `255,0,0` | 0.812, 0.065 | 0.875, 0.098 |
| `255,128,0` | 0.875, 0.059 | 0.844, 0.099 |

**The price:** in the light look the accent is strong on blue, violet and purple rigs and on a
base with no color. On green, yellow, orange, red and cyan rigs it is nearly as dark as the text.
The figures are no worse than the dark look's on red and orange, but dark colors on a bright
ground are harder to tell apart than the figures say: in `sheets/bases_rig.png` the rig
reference's "changes in this mode" numbers are hard to tell from the plain ones on those rigs.
This is THEME.md's open question about the accent near a status color, seen from its other side
(question 5).

**The numbers, checked.** `theme_light.py --sweep` in the mockup's folder, over 1,445 bases
**[seen 2026-11-28, the designer's run]**:

| Pair, light look | At `0,0,255` | Worst over all bases | Must stay at or above |
| --- | --- | --- | --- |
| `--c-text` on `--c-bg` / `--c-pane` / `--c-pane-2` / `--c-term` | 16.6 / 15.9 / 15.1 / 16.3 | 15.11 (`123,255,0`) | 15.0 |
| `--c-text-2` on the same four | 9.9 / 9.5 / 9.0 / 9.7 | 8.90 (`119,0,255`) | 8.8 |
| `--c-text-3` on the same four | 7.8 / 7.5 / 7.1 / 7.7 | 7.035 (`0,208,255`) | 7.0 |
| `--c-accent` on the same four | 8.5 / 8.1 / 7.8 / 8.4 | 7.73 (`204,207,255`) | 7.5 |
| `--c-term-text` on `--c-term` | 14.0 | 13.95 (`255,162,0`) | 13.5 |
| `--c-bg` on `--c-accent` | 8.5 | 8.45 (`0,140,255`) | 7.5 |
| `--c-br` on `--c-bg` (not text) | 3.07 | 3.06 (`247,255,0`) | 3.0 |
| a status ink on `--c-bg` / `--c-pane` / `--c-pane-2` | 7.6 or better | 7.57 (the amber ink, `128,255,217`) | 7.5 |
| accent to the green / amber / red ink, OKLab | 0.290 / 0.330 / 0.368 | 0.110 / 0.130 / 0.170: the floors | 0.110 / 0.130 / 0.170 |

The stylesheet's rule, "every text color 7:1 or better on `--c-bg`, `--c-pane` and `--c-pane-2`",
holds in the light look for every base, the status inks included. The same script run with the
dark record gives THEME.md's own figures.

Bases near a status color, and bases with no color, in the light look. Each contrast is the worst
of the four grounds (three for the inks):

| Base | Text | Secondary | Labels | Accent | Inks, worst | Accent to the green / amber / red ink |
| --- | --- | --- | --- | --- | --- | --- |
| `79,219,143` (the status green itself) | 15.2 | 8.9 | 7.11 | 12.0 | 7.61 | 0.117 / 0.166 / 0.264 |
| `0,255,0` | 15.2 | 9.0 | 7.11 | 11.9 | 7.62 | 0.115 / 0.158 / 0.259 |
| `255,178,62` (the status amber itself) | 15.2 | 9.0 | 7.11 | 12.5 | 7.63 | 0.155 / 0.134 / 0.202 |
| `255,128,0` | 15.2 | 9.0 | 7.12 | 12.5 | 7.60 | 0.169 / 0.133 / 0.186 |
| `255,133,120` (the status red itself) | 15.2 | 9.0 | 7.16 | 12.8 | 7.62 | 0.192 / 0.148 / 0.180 |
| `255,0,0` | 15.2 | 9.0 | 7.10 | 12.8 | 7.60 | 0.192 / 0.147 / 0.180 |
| `255,255,255`, `128,128,128`, `0,0,0` | 15.3 | 9.0 | 7.14 | 7.8 | 7.63 | 0.174 / 0.218 / 0.279 |

Near a status color the accent's contrast goes up to about 12:1, because the quiet accent is
dark: it reads easily and stands out little.

**Vectors.** `derive(base, LIGHT)["tokens"]` must return exactly these.

| Token | `0,0,255` | `0,255,0` | `255,0,0` | `255,255,255` | `255,255,0` | `255,128,0` | `0,255,255` | `128,128,255` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--c-bg` | #EFF4FC | #EFF5EE | #FCF1EF | #F3F3F3 | #F4F4EB | #FBF2ED | #EAF6F5 | #F3F3F8 |
| `--c-pane` | #E9EFFB | #E8F2E7 | #FBECE9 | #EFEFEF | #EFF0E3 | #F9EDE5 | #E2F2F2 | #EEEFF5 |
| `--c-pane-2` | #E3EAF7 | #E2EDE1 | #F7E6E3 | #EAEAEA | #EAEBDC | #F5E7DF | #DBEDED | #E8E9F0 |
| `--c-term` | #EDF2FC | #ECF4EB | #FCEFED | #F2F2F2 | #F2F2E8 | #FAF0EA | #E7F4F4 | #F1F1F7 |
| `--c-line` | #D4DDEE | #D3E0D1 | #EED8D4 | #DDDDDD | #DDDECB | #EBD9CE | #CAE1E1 | #DBDCE5 |
| `--c-line-2` | #BAC5DC | #B8CAB6 | #DBBEB9 | #C5C5C5 | #C5C7AE | #D8C0B2 | #ABCBCA | #C3C4D0 |
| `--c-br` | #7E8CA7 | #7B9179 | #A6837D | #8B8B8B | #8C8D6F | #A28574 | #6A9292 | #888A99 |
| `--c-text` | #12151A | #111611 | #1A1312 | #141414 | #15150F | #191310 | #0E1616 | #141417 |
| `--c-term-text` | #1F232A | #1E241E | #2A201F | #232323 | #23231B | #29211C | #1A2524 | #222226 |
| `--c-text-2` | #363D4B | #354034 | #4B3936 | #3D3D3D | #3E3E2F | #493A31 | #2C4141 | #3C3D44 |
| `--c-text-3` | #444C5E | #425040 | #5D4743 | #4C4C4C | #4D4D3A | #5B483D | #375150 | #4A4C55 |
| `--c-accent` | #002BCE | #0D310B | #441510 | #00458B | #2B2B00 | #401D02 | #003434 | #450ED0 |
| `--c-accent-dim` | #8DA0C6 | #89A885 | #C4948C | #87A2C5 | #A1A277 | #C0977E | #70AAA9 | #999DC6 |
| pale | 0.000 | 0.781 | 0.875 | 0.000 | 0.781 | 0.844 | 0.688 | 0.000 |

More, for the tests: `0,0,64` equals `0,0,255` in every token. `0,0,0`, `128,128,128`,
`200,200,210` and `235,235,255` equal `255,255,255`. `230,230,255` has a hue again: its accent is
`#5100CD`. These vectors were made by THEME.md's first module with the light record put in place
of its constants (`theme_light.py`); a module in the record's form must return the same.

**The rest of the light look.**

- **The rig diagrams** are drawn in `--c-text` through THEME.md's mask, so in the light look the
  line work is dark ink on the light ground with nothing more to do. The button numbers keep
  their roles (plain in `--c-text`, changed in `--c-accent`, quiet in `--c-line-2`). Capture:
  `sheets/look_landscape.png`, bottom row.
- **The two shadows** take a token, `--c-shadow: light-dark(rgba(24, 32, 48, .22), rgba(0, 0, 0,
  .55))`: a black shadow at 55 % is a smudge on a light page. The pop-up's scrim is
  `--c-scrim: light-dark(rgba(36, 44, 60, .34), rgba(0, 0, 0, .52))`. Both are constants in
  `style.css`.
- **The other fixed tokens** (`--c-warn-tint`, `--c-bad-tint`, `--c-bad-hatch`,
  `--c-bad-hatch-2`, `--c-fail-feed`, `--c-fail-pane`, `--c-fail-line`, `--c-on-bad`,
  `--c-claude`) keep one value. Each is used only on a signal surface, or not at all.
- **The terminal region** follows the look through `--c-term` and `--c-term-text`. Stage 4b
  gives xterm.js its colors from the computed colors of a probe element, read again when the
  theme's revision changes.
- **Native parts follow too:** with `color-scheme` set, the browser draws scroll bars and the
  text field's caret for the look. In the dark look that turns today's light scroll bars dark.
  It is the one visible change of the dark look.

### Layout: Follow the window, Landscape, Portrait

**The frame.** The page stops asking the window for its shape and asks a frame instead: a new
element, `.stage`, around `.app`, which is the query container `page`.

```html
<div class="stage" id="stage"><div class="app" id="app" data-view="none"> ... </div></div>
```

- Every page-level media query becomes a container query on `page`, by rule (the mockup's
  `build_css.py` does exactly this, and "The facts it rests on" has what it was compared with):

  | Today | Becomes |
  | --- | --- |
  | `@media (orientation: X)` (8) | `@container page (orientation: X)` |
  | `@media (orientation: portrait), (max-width: Npx)` (2) | `@container page ((orientation: portrait) or (max-width: Npx))` |
  | `@media (orientation: portrait) and (max-height: 1400px)` (1) | `@container page (orientation: portrait) and (max-height: 1400px)` |
  | `@media (max-width: Npx)` (2) | `@container page (max-width: Npx)` |
  | `:root { --pad: 36px; --t-hero: 112px; }` inside the portrait query | `.app { ... }`: a container query cannot style its own container or anything above it |
  | `41vw`, `37.5vh` in `--term-w`, `--term-h` | `41cqw`, `37.5cqh` |
  | `calc(100vw - 16px)` (2), `calc(100vh - var(--top` (1) in `.panel` and `.toast` | `100cqw`, `100cqh` |
  | `.app { width: 100vw; height: 100vh; }` | `.app { width: 100%; height: 100%; }`, and `.stage` takes `100vw` x `100vh` |
  | the very large window's `.app { width: calc(100vw / 1.5); height: calc(100vh / 1.5); }` | the same on `.stage` |

  `@media (prefers-reduced-motion)` and the very large window's `@media (min-width: 3000px) and
  (min-height: 1700px)` stay media queries: they are about the real window.
- `container-type: size` makes the frame the containing block of the desk panel and the toast
  (`position: fixed`), so they stay inside it. The pop-up and the note are outside it.

**What the frame is.**

| Layout setting | The window's own shape | The frame |
| --- | --- | --- |
| Follow the window | either | the window: today's page, unchanged |
| Landscape | landscape | the window, at full size |
| Portrait | portrait | the window, at full size |
| Landscape | portrait | **1920 x 1080**, drawn as large as fits, centered |
| Portrait | landscape | **1080 x 1920**, drawn as large as fits, centered |

A window is portrait when its height is at least its width, as the `orientation` query has it.

**A forced layout that does not fit is drawn smaller, whole.** The frame is then the side
monitor's page that way up, 1920 x 1080 or 1080 x 1920, laid out exactly as on that monitor and
painted with `transform: scale(s)`, `s = min(W / frame width, H / frame height)`, in the middle
of the window. A transform does not touch the layout: the page inside is the designed page, block
for block, with the terminal region on or off. In a 1920 x 1080 window a forced portrait is at
56 %; in a 2560 x 1300 tab at 68 %; in a 3840 x 2000 window, whose 1.5 zoom still applies, at
about 104 % of the side monitor's size. Captures: `sheets/force.png`, `sheets/force_portrait.png`.

- **Its text is smaller than the page's floor** whenever `s` is under 1: 18-pixel type is drawn
  at 10 pixels at 56 %. PLAN §11 says not to scale the page by the window. This is the one place
  it is scaled, and only because the user chose a layout the window cannot hold; the pop-up and
  the note say so with the percentage. It is the user's question 2.
- **The note.** In the empty part of the window, at full size and outside the frame: the layout's
  name, the percentage, "of full size, to fit this window", and a "Settings" button that opens
  the pop-up (the gear inside a small frame is small). Beside the frame's top right corner for a
  portrait frame, under its bottom left corner for a landscape one. The empty part is never less
  than 43 % of the window's long side, half of it on each side of the frame: 420 pixels beside a
  portrait frame in a 1920 x 1080 window. In a window too small for the note's words they wrap,
  and the note never goes over the frame.
- **The frame's edge** is a 1-pixel line in `--c-line-2`; the empty part has the page's ground.
- **The view region's shapes do not change.** Inside a forced frame the region is exactly as on
  the side monitor: square with the terminal on, wide in landscape and tall in portrait with it
  off. The narrow shape cannot occur there.
- **The fit needs a script,** the only one in this part: CSS cannot divide two lengths into a
  number in every Chromium this may run on. `layoutFrame()` runs when the script starts, on
  `resize`, and when the setting changes, never on the tick. It sets `--fw`, `--fh`, `--fs`,
  `--fx`, `--fy` on `<html>` and `data-fit="landscape"` or `"portrait"`, or removes `data-fit`.
  In a zoomed window it computes with `innerWidth / zoom()` and `innerHeight / zoom()`
  **[verify, stage S2's test at 3840 x 2000]**.
- **No flash at the start.** `<html data-orient="...">` is filled in the served page. While it
  names a forced layout and the script has not laid the frame out yet (`data-laid` is not set),
  the frame is `visibility: hidden`.
- **Positions measured on the screen** are divided by the frame's scale as they are by the zoom
  today: `zoom()` becomes `drawnScale()`, the root's zoom times `s`, and the desk panel's and the
  toast's `--top` and `--right` are taken from the frame's own box, not the window's.

**With `open` and the shortcut (stage 4, not part of these stages).** The setting is the
service's, so `open` can read it (`status` carries it). Recommended, as question 4: with
"Landscape" or "Portrait", `open` without a flag makes the window that shape on the main screen,
as `--portrait` does today, so a forced layout fills its window at full size. `--portrait` and a
new `--landscape` still shape one window whatever the setting says, and `open` then says that
the page will be drawn smaller. On a second display the window is the display, full screen: the
setting only picks the layout, and "Follow the window" is the one that fits.

### Where each setting lives, and how it travels

- **All three are the service's.** They are keys of `data/config.json`, read by THEME.md's one
  reader at the start and live. None is kept in the browser: the window's profile, a plain tab
  and a second window would each remember something else.
- **`config.json` documents them** (`config.example.json`):

  ```json
  "_theme": "... appearance: \"dark\" (the default), \"light\" or \"system\", which follows Windows' app mode through the browser. Alerts and the failed preflight look the same in all three. ...",
  "theme": { "base": "0,0,255", "appearance": "dark" },
  "_page": "The page's layout. orientation: \"auto\" (the default: the layout follows the shape of its window), \"landscape\" or \"portrait\": that layout whatever the window's shape, drawn smaller to fit in a window of the other shape. Like theme, it is picked up while the service runs, and the settings pop-up writes it.",
  "page": { "orientation": "auto" }
  ```
- **The live look** (THEME.md's `_refresh_theme`, which becomes `_refresh_settings`) takes
  `theme.base`, `theme.appearance` and `page.orientation` from a live read, by THEME.md's table.
  Each key is judged alone: a refused `theme.appearance` takes `"dark"` with a note and leaves
  `theme.base` standing. The "restart needed" log line leaves these three out.
- **To a page, first paint:** `/theme.css` (the base and the appearance), and
  `data-orient="__SCDASH_ORIENT__"` on `<html>` (the layout). `Server.page_vars` is replaced
  whole when the orientation changes, so a page opened later starts right.
- **To a page, a change:** the message.

  ```json
  "theme": {"base": "0,0,255", "rev": "r0123456789ab", "accent": "base", "pale": 0.0,
            "pale_light": 0.0, "appearance": "dark", "fixed": false},
  "page": {"orientation": "auto"}
  ```

  `rev` changes with the base or the appearance, and the page swaps the stylesheet link.
  `appearance` and `pale_light` are for the pop-up's controls and help line. `fixed` is true when
  the service was started with `--base`. The page takes `page.orientation` only when it is one of
  the three words, sets `data-orient` and runs `layoutFrame()`.
- **Every open page follows,** because every page gets the message. A hand edit of the file
  travels the same way.
- **Before the first message** a page has the right colors and layout from the served page and
  `/theme.css`; the pop-up's controls are disabled until a message has filled them.
- **`--base`** fixes only the base for that run. `theme.appearance` and `page.orientation` still
  come from the file.
- **`status`** gains `theme.appearance`, and `page`: `{"orientation", "from": "config.json" |
  "default"}`; its text form the lines `Theme   0,0,255 (config.json), dark` and
  `Layout  follow the window`.

### The endpoint

In [`../../STATE.md`](../../STATE.md)'s form. A changing request: the `X-SCDash-Token` header, an
`Origin` of this server, one `Content-Type: application/json`, a body that is a JSON object with
exactly the listed fields.

| Method and path | Body | Answer (200) |
| --- | --- | --- |
| `POST /api/settings` | `{"key": "<name>", "value": "<text>"}`: `key` is `theme.base`, `theme.appearance` or `page.orientation`; `value` is a text of at most 32 characters | `{"ok": true, "changed": <bool>, "settings": {"theme.base": "0,255,0", "theme.appearance": "dark", "page.orientation": "auto"}, "theme": {...}, "page": {...}, "view": {...}}`. `settings` is what the service now runs with; `theme` and `page` are the message's blocks; `changed` is false when the file already held that value, and then nothing was written. |

What it does, in `_locked_change()`:

1. Before the lock: the fields exactly, `key` one of the three, `value` a text. For `theme.base`,
   `theme.parse_base(value)`, and the canonical text is what is stored. For the other two, one of
   the three words. Anything else is a 400.
2. Under the lock, after `_locked_change`'s own 503s: with `theme.base` on a service started with
   `--base`, a 409.
3. `config.json` is read through THEME.md's one reader.
4. The one key is set in the object read: `theme.appearance` inside `theme`, and so on. A group
   that is missing is made; a group that is not an object is replaced by one holding the key, and
   that is logged. Every other key, every `_` comment and the order of the keys stay.
5. The object is written with `atomic_write` (a temporary file, a rename), as JSON with an
   indent of 2, UTF-8 with no byte-order mark, never through a link.
6. The live look runs at once on the file just written, records its signature and applies it. So
   what the service runs with is always what the file says, read back through the one reader,
   and the change does not wait for the loop's next look (up to 10 s with no game).
7. `_after_change()` publishes, so the next message, and normally the answer, already carry it.

**Not written means not applied.** There is no state in memory that the file does not hold.

| Status | `error` | When |
| --- | --- | --- |
| 400 | `key must be one of: theme.base, theme.appearance, page.orientation` | another key, or one that is not a text |
| 400 | `three whole numbers from 0 to 255, like 0,0,255` | a base `parse_base` refuses, or a value that is not a text or is over 32 characters |
| 400 | `appearance must be one of: dark, light, system` / `orientation must be one of: auto, landscape, portrait` | any other word |
| 409 | `the base color is fixed for this run: the service was started with --base` | `theme.base` on such a service |
| 409 | `data/config.json is not a settings file the service can change (<why>): fix or remove it` | the file is over 1 MB, not UTF-8, not JSON, nested too deep, not an object, or a link (`<why>` says which) |
| 503 | `data/config.json cannot be read right now: try again in a moment` | the open failed (held without sharing, a folder in its place) |
| 503 | `data/config.json could not be written (<type>): nothing was changed` | the write failed (held, a full disk) |
| 503 | `_locked_change`'s own three | before the first read, at a stop, the lock held over 5 s |

The pop-up shows "Not taken: " and the reason for a 400, "Not saved: " and the reason for the
others, a 403 as "This page is out of date. Reload it.", and no answer within 8 s as "The
dashboard service did not answer. Nothing was changed."

A missing `config.json` is made, holding only the one group. The write happens under the main
lock, like the other rare writes there: a file held by another program costs up to 2 s before the
503.

## What changes, file by file

Three stages. Files not listed do not change. Each stage's own list is in its brief ("The stages
and their briefs").

| File | S1, the light look | S2, the frame | S3, the pop-up |
| --- | --- | --- | --- |
| `scdash/theme.py` | The `LIGHT` record; `derive(base, LIGHT)`; `sheet()` takes both token sets and the appearance, and writes `color-scheme` and `light-dark()` pairs; the revision covers them. | - | - |
| `scdash/config.py` | `DEFAULTS["theme"]["appearance"] = "dark"`; `_check` for it; a settings group is checked key by key. | `DEFAULTS["page"] = {"orientation": "auto"}`; `_check` for it. | - |
| `scdash/service.py` | The appearance held with the theme; the live look takes it; `appearance` and `pale_light` in `service.theme` and `status`. | `page` in `_service_block()` and `status`; the live look takes it; `orient` in `_page_vars()`, and the server's `page_vars` replaced on a change. | `POST /api/settings` in `_register()`; `fixed` in `service.theme`; the write path. |
| `scdash.py` | The `Theme` line's appearance. | The `Layout` line. | - |
| `web/index.html` | - | `.stage` around `.app`; `data-orient="__SCDASH_ORIENT__"` on `<html>`; the note (without its button). | The `#i-gear` symbol; the gear in the strip's last cell; the `<dialog>`; the note's button. |
| `web/style.css` | The three status tokens as pairs; `--c-shadow` in place of the two shadow literals; `--c-scrim`; the signal-surface rules; `color-scheme: dark` on `:root` as the fallback. | The table of "The frame"; `.stage`, `:root[data-fit]`, the hidden frame before `data-laid`; the note. [`settings.css`](settings.css) part 1. | The gear and the pop-up: [`settings.css`](settings.css) parts 3 and 4; the notice in the signal-surface rule. |
| `web/app.js` | - | `layoutFrame()`; `drawnScale()` in place of `zoom()` in its three uses; `data-orient` from the message. | The pop-up: opening and closing, its controls from the message, its three changes through `request()`, its states and help lines. |
| `config.example.json` | `theme.appearance`. | `page`. | That the pop-up writes the file. |
| `STATE.md`, `CLAUDE.md`, `README.md` (of `dashboard/`) | The light look, the signal surfaces, `service.theme`'s new fields. | The frame, `service.page`, the forced layout. | The endpoint's row and errors, the pop-up, and that `config.json` is now written by the service (one key at a time; `CLAUDE.md` says "the user's, read only" today). |
| `tests/` | See "Tests". | See "Tests". | See "Tests". |

Easy to break:

- **A signal surface says its text color again.** `color` is inherited already resolved. A new
  surface added to the first rule and not to the second has dark ink on a dark fill in the light
  look.
- **The page still holds no token name and checks no token value** (THEME.md's static test: no
  `--c-` in `app.js`). The pop-up's chip is colored in the stylesheet; the swatch's color is the
  page's own parse of what was typed, set as `--typed`.
- **The page's parse of the field is for the swatch only.** Apply always sends what was typed;
  the service decides.
- **Do not change a dark half.** `--c-ok`'s dark half is THEME.md's fixed green, and the tests
  that pin the fixed tokens now pin the dark halves.
- **The frame's rewrite is by rule, and it must change nothing in "Follow the window".** Stage
  S2's first "done when" is that proof. Do it before anything else in the stage.
- **`:root` cannot be styled by the container query.** The two portrait tokens move to `.app`;
  every element that uses `--pad` or `--t-hero` is inside it.
- **The very large window's zoom stays on `:root`** and its size rule moves to `.stage`. Its
  existing test must pass unchanged.
- **Nothing in the frame's script runs on the tick.**
- **A forced frame is exactly 1920 x 1080 or 1080 x 1920.** Not the window turned on its side,
  and not a box that follows the window: its layout is the side monitor's, which is the only one
  every view was designed and tested in.
- **`config.json` is the user's file.** One key changes; the rest, the comments and the order
  stay. A file the reader calls damaged is never written.
- **The write and the live look are one path.** Do not set the running setting from the request:
  write, then read back.
- **The pop-up is outside the frame, the desk panel and the toast inside.** A refusal from the
  pop-up is worded in the pop-up.

## Tests that must exist

Each written so that it can fail. A scene's settings are set with `Scene(settings={...})`, as
THEME.md's are.

**S1, `tests/test_theme.py`:**

- Each luminance of `LIGHT` equals its mirror to 0.00006; the two that are chosen (`--c-bg`,
  `ACCENT_C`) and the inks' luminance (0.0644) are pinned as numbers.
- The three inks equal `fit(0.0644, 0.25, hue of the fixed color)`; `LOOK_ACCENT` and
  `LOOK_ACCENT_DIM` of `LIGHT` equal their `fit`.
- `derive(base, LIGHT)`: the vector table, exactly, and the equalities under it.
- The sweep of THEME.md's test, with `LIGHT`: each pair of "The numbers, checked" at or above its
  last column, the inks included; the accent's distance from each ink at or above its floor;
  exactly the 13 names.
- `sheet()`: for each appearance the `color-scheme` it writes; every token as
  `light-dark(<light>,<dark>)`; three appearances give three revisions; the dark halves equal
  `derive(base)` and the light halves `derive(base, LIGHT)`.

**S1, `tests/test_page_static.py`:**

- `--c-ok`, `--c-warn`, `--c-bad` in `style.css` are pairs: the dark halves equal
  `theme.DARK`'s status, the light halves `theme.LIGHT`'s.
- Outside the `:root` block the stylesheet holds no color literal at all (THEME.md's test allowed
  the two shadows).
- The signal-surface rule names `.alert`, `.toast`, `.si--bad`, `.app.is-fail .view` and
  `.app.is-fail .feed`, and every selector of the first rule that does not set a `color` of its
  own is in the second.

**S1, settings and service:**

- `load_settings`: `theme.appearance` in its three words; any other value gives `"dark"` and a
  note, and leaves `theme.base` as the file has it; a bad `theme.base` leaves the appearance.
- Live: the appearance changed in `config.json` under a running instance arrives in the next
  message with a new `rev`; `/theme.css` carries the new `color-scheme`.

**S1, browser** (the scheme is emulated with `Emulation.setEmulatedMedia`):

- For `dark`, `light`, and `system` under each emulated scheme: the computed `color` and
  `background-color` of `<body>`, of a pane and of a label equal the look's tokens.
- **A signal surface is the same in both looks:** a capture of the failed-preflight view, and of
  an amber and a red alert, under `light` equals the same region under `dark`, pixel for pixel.
- In the light look the computed color of a status mark on the page's ground (the strip's
  "PASS", a red feed line) is the ink, and inside an alert the fixed color.
- `system`: with no reload and no message, changing the emulated scheme changes `<body>`'s
  background.
- The existing 18-pixel tests pass under `light`.
- THEME.md's browser tests that read a computed token compare with the pair's text, or read the
  resolved `color` of a probe element.

**S2, `tests/test_page_static.py`:**

- `style.css` holds no `@media` but `prefers-reduced-motion` and the very large window's, and no
  `vw` or `vh` outside `.stage`'s rules.
- `index.html` has `.stage` as the only parent of `.app`, and `data-orient` on `<html>`.

**S2, browser:**

- Follow the window: the existing page tests pass unchanged, both ways up.
- A forced layout that fits (`landscape` at 1920 x 1080): no `data-fit`, the frame's box is the
  window's.
- A forced layout that does not: the frame's layout size is exactly 1920 x 1080 or 1080 x 1920;
  its drawn box is inside the window, centered, and touches two opposite edges.
- **The same page, smaller:** for Mining and for the rig reference, the box of every region and
  every block under `portrait` at 1920 x 1080, divided by `s` and moved to the frame's corner,
  equals its box in a 1080 x 1920 window under `auto`, to half a pixel. The same the other way.
  (A frame that follows the window, or a zoom in place of the transform, fails this.)
- In a forced frame, with real pointer events at the drawn places: the desk panel opens under its
  button and inside the frame; a refused change's toast is inside the frame; a rig row and its
  number light each other.
- The floor: under `auto` and under a forced layout that fits, no drawn type under 18 pixels (the
  existing test). Under one that does not fit, the layout's own sizes are all 18 or more, and the
  note shows the percentage.
- At 3840 x 2000 with `portrait`: the frame is inside the window and centered.
- Live: `page.orientation` changed in `config.json` changes `data-orient` and the frame with no
  reload; a page opened afterwards is served the new `data-orient`.

**S3, wiring (`tests/test_wiring.py`):**

- `POST /api/settings`, each key with each accepted value: the file holds it, in its group;
  every other key and `_` comment of a file written beforehand is still there, in the same order;
  the answer's `settings`; the next message.
- A file with a byte-order mark is read, changed and written without one.
- No file: one is made, holding only the group.
- The value already in the file: `changed` is false and the file's time has not moved.
- Each 400 of the table; a body with a third field; a `value` that is a list.
- A file that is not an object, one over 1 MB, one nested 100,000 deep, one that is a link: 409,
  and the file's bytes are unchanged.
- A file held without sharing: 503, unchanged; let go, the same request succeeds.
- A service started with `--base`: 409 for `theme.base`, 200 for the other two.
- The guard: no token, another origin, a wrong content type are refused as on the four other
  changing routes.
- Two changes of different keys sent at once: both are in the file afterwards.
- With no game process: the message with the change arrives within a second of the answer, not
  after the loop's next look.
- `state.json` is not touched by a settings change.

**S3, browser:**

- A real pointer click on the gear opens the pop-up; the focus is inside it; twelve Tab presses
  never leave it; Escape closes it and the focus is on the gear again; a click on the dimmed page
  closes it.
- A new base typed and Enter: the page's accent changes, the pop-up stays open, and the file
  holds the base.
- `0,300,0`: the message shows, `aria-invalid` is set, the colors and the file are unchanged.
- A click on Light: `<body>`'s background is the light ground. A click on Portrait at 1920 x
  1080: `data-fit` is set, the pop-up's own box is still 680 pixels wide, and the note is drawn.
- The note's Settings button opens the pop-up.
- With the service stopped: the notice shows and every control is disabled.
- A second page on the same instance follows a change made in the first.
- No text under 18 pixels inside the pop-up, at 1920 x 1080, 1080 x 1920 and 1280 x 720.
- Text from the service (an error reason) is set as text: a reason holding markup shows as text.

## Done when

**S1, the light look:**

1. The suite passes, with S1's tests in it.
2. The Worker has captured the real page under `theme.appearance` `light`, at bases `0,0,255`,
   `0,255,0`, `255,0,0` and `255,255,255`: Mining, Now, the alerts, the rig reference with the
   Salvage filter and the failed preflight, both ways up with the terminal off, and Mining with it
   on. It has looked at every sheet beside the mockup's `sheets/look_*.png` and `sheets/bases*.png`.
3. In the dark look, a capture of each of those screens before the stage and after it differs
   only where a scroll bar is drawn.
4. Seen once in the real app window, headless being unable to say: with `"system"`, the window
   follows Windows' app mode. If this needs a visible window while the game runs, it waits, and
   the report says so.

**S2, the frame:**

1. **Before any other change,** the Worker captures every view the service can send, both ways
   up, with the terminal on and off, from a test instance, with a script that freezes the clock's
   texts (as the mockup's `snap.py` freezes the page). After the stylesheet's rewrite alone, the
   same script's captures are compared pixel by pixel: no screen differs by more than 1 of 255 on
   more than 0.1 % of its pixels, and no block's box has moved.
2. The suite passes, with S2's tests in it and the existing page tests unchanged.
3. Captures of Mining, Now and the rig reference under each forced layout in each window shape,
   with the terminal on and off, at 1920 x 1080, 1080 x 1920 and 2560 x 1300, looked at beside the
   mockup's `sheets/force*.png`.
4. `python dashboard/scdash.py status` prints the `Layout` line.

**S3, the pop-up:**

1. The suite passes, with S3's tests in it.
2. The real page's captures of the 16 screens of `sheets/matrix_landscape.png` and
   `sheets/matrix_portrait.png` (closed and open, both ways up, terminal on and off, Dark and
   Light) and of the states of `sheets/states.png`, looked at beside them.
3. On a test instance: the three settings changed from the pop-up are in its `config.json`, with
   a comment key written there beforehand still in place, and are still in force after a `stop`
   and a `start`.
4. Not part of done, and only the user can report it: the gear's size from the seat, the pop-up
   under a real mouse, the light look on the side monitor.

## How to attack it

- **The light look.** Look for a base where a pair or a floor fails: low saturations just over
  0.08, hues at the edges of the quiet rule, dark bases. Look for a status-colored mark on the
  page's ground that is not one of the inks, and for a signal surface that is not the same in
  both looks (the pixel test covers three; there are more tones and the pop-up's notice). Add a
  made-up signal surface and see the static test refuse it.
- **System.** Change the emulated scheme with the page open, the pop-up open, a swap of the
  stylesheet under way.
- **The frame.** Resize through square (1080 x 1080, 1081 x 1080), to tiny (400 x 300), to very
  large (3840 x 2160, 2160 x 3840) under each setting. Open the desk panel, a toast and the rig
  reference's Find in a forced frame and use them with the pointer. Switch the setting while the
  desk panel is open. Reload a forced page many times and look for a first frame at full size.
- **The endpoint.** Every hostile `config.json` of THEME.md's list, now under a write: a 100 MB
  file, a folder, a link, a file whose `theme` is a number, a list or 10,000 keys, keys that
  differ only in case, the same key twice. A value with a line break, a lone surrogate, 33
  characters. Hold the file open during the rename. Stop the service during the write. Send 50
  changes at once. Check that no request can make the service write any other file or any other
  key.
- **The pop-up.** Markup in an error reason. A message that arrives while the field is being
  typed in. The service restarted while it is open (the page reloads itself: the pop-up closes).
  Tab and Shift+Tab around it. A double click on a cell.
- **Measure** the idle cost before and after (PLAN §9): the frame adds a `resize` listener and
  nothing on the tick; the look adds nothing.

## What changes in THEME.md

For THEME.md's owner to apply; this design does not edit that file.

1. **"Room for a light look", second bullet.** The second look is not a second block inside
   `@media (prefers-color-scheme: light)`. Each derived token is one `light-dark(<light>, <dark>)`
   and the sheet sets `color-scheme` from `theme.appearance`. Why: the signal surfaces need the
   dark values inside a light page, and `color-scheme: dark` on them does that with one rule; a
   media block on `:root` would need every token under a second name.
2. **`theme.sheet()`** takes the dark tokens, the light tokens and the appearance; the revision
   is of the whole text. The example sheet in "How it reaches the page" gains `color-scheme` and
   the pairs.
3. **`service.theme`** gains `appearance`, `pale_light` and `fixed`. `status.theme` gains
   `appearance`.
4. **"What the base does not move".** `--c-ok`, `--c-warn` and `--c-bad` become pairs in
   `style.css`; their dark halves are the values of that table, and the table's tests pin the dark
   halves. The two shadows become `--c-shadow`, so the static test "no color literal but the two
   shadows" becomes "none".
5. **The browser tests that read a computed token** ("the computed `--c-accent` of `<html>` is
   green's", "the 13 derived ones equal `theme.derive(...)`") compare with the pair, or read a
   probe element's `color`.
6. **`--base`** fixes `theme.base` only; "the file's `theme` is not read for that run" becomes
   "the file's `theme.base`".
7. **The live look** takes `theme.appearance` and `page.orientation` too, each key judged alone;
   the "restart needed" line leaves the three live keys out. This design's write records the
   signature by running the look at once ("The endpoint", step 6).
8. **`_check` in `config.py`** judges a group key by key (THEME.md's "Left to that design").
9. **"What it is for, and what it is not"**: "A brightness control or a light theme" keeps its
   first half. The light look is this design's.
10. **A base with no color:** "the look's own cyan accent" holds for the dark look; the light
    look's own accent is its ink blue. The `_theme` text of `config.example.json` says "the
    look's own accent".
11. **The user's second question** (the accent near a status color) is shown with the light
    look's sheets too (`data/design/settings/sheets/bases_rig.png`): question 5 here.

## The stages and their briefs

Three stages, each one Worker in one context, each reviewed before the next starts. **All three
go after THEME.md's stage A (`T001`)** and after each other, because they share `style.css`,
`app.js`, `service.py` and `config.py`. S1 goes first: it changes the theme's code while that is
fresh, and S2's pixel proof is easier once the colors are settled.

Every brief: read [`../../../SCBOT.md`](../../../SCBOT.md)'s "How I work", the Worker's role
prompt, `dashboard/CLAUDE.md`'s "The page (stage 3)" and "Stage 3 in the service", THEME.md
whole, then this file's sections named below. Not to touch, in every stage: `MOZA.xml`,
`tools/regen_cards.py` and `web/rig/`, `design/avionics/`, `PLAN.md`, THEME.md and this file (say
in the report what turned out wrong in them). Port 47826 and the live data folder are never used.
The report: what was built against the stage's row of "What changes, file by file", the suite's
result, where the captures are, what is not proven.

### S1: the light look

- **Goal:** `theme.appearance` end to end without the pop-up: set in `config.json`, live, in
  `/theme.css`, on the page.
- **Read:** "Appearance: Dark, Light, System", "Where each setting lives", "What changes in
  THEME.md", the S1 tests and "done when".
- **Owns:** `scdash/theme.py`, `scdash/config.py`, `scdash/service.py`, `scdash.py` (the `Theme`
  line), `web/style.css`, `config.example.json`, the three docs, `tests/test_theme.py`,
  `tests/test_page_static.py`, `tests/test_page_browser.py`, and the settings tests' file.
- **Not to touch:** `web/app.js`, `web/index.html` (the look needs neither).
- **Easy to break:** the signal surfaces' second rule; a dark half; a token name in `app.js`.
- **Done when:** S1 of "Done when".

### S2: the frame

- **Goal:** `page.orientation` end to end without the pop-up, and a page that lays itself out
  from a frame.
- **Read:** "Layout: Follow the window, Landscape, Portrait", "Where each setting lives", the S2
  tests and "done when"; [`settings.css`](settings.css) part 1; the mockup's `build_css.py`.
- **Owns:** `web/style.css`, `web/index.html`, `web/app.js`, `scdash/config.py`,
  `scdash/service.py`, `scdash.py` (the `Layout` line), `config.example.json`, the three docs,
  the page's test files, the settings tests' file.
- **Not to touch:** `scdash/theme.py`, `scdash/server.py`'s guard, `scdash/window.py` and
  `cmd_open` (stage 4's).
- **Easy to break:** the proof comes first; the frame is exactly the side monitor's size; nothing
  on the tick; the very large window.
- **Done when:** S2 of "Done when".

### S3: the pop-up

- **Goal:** the gear, the pop-up and `POST /api/settings`.
- **Read:** "The gear", "The pop-up", "The endpoint", "Where each setting lives", the S3 tests
  and "done when"; [`settings.css`](settings.css) parts 3 and 4; the mockup's `mock.js` for the
  help lines' wording.
- **Owns:** `web/index.html`, `web/style.css`, `web/app.js`, `scdash/service.py`,
  `config.example.json`, the three docs, `tests/test_wiring.py`, the page's test files.
- **Not to touch:** `scdash/theme.py`, `scdash/server.py`'s guard (the route is registered with
  `CHANGE`, as it is), `scdash/config.py`'s reader (it is used, not changed).
- **Easy to break:** one key and nothing else of the user's file; write, then read back; the
  pop-up outside the frame; refusals worded in the pop-up; no token name in `app.js`.
- **Done when:** S3 of "Done when".

## Decided by the design, open to change

| Decision | Why |
| --- | --- |
| The default appearance is Dark, not System. | The page must not change on a PC whose Windows is in light mode until the user chooses. |
| All three settings are the service's, in `config.json`; none is kept in the browser. | One dashboard, one answer. A browser's storage is per profile, and the window, a tab and a second window would disagree. |
| One changing route, one key a request. | Each change is one write that either happened or did not. |
| Not written means not applied. | The file is the only store; a setting held in memory alone would vanish at the next start with nothing said. |
| The light look is the dark look mirrored in contrast, with the ground at luminance 0.90. | Every contrast figure of THEME.md carries over as it is. 0.90 is paper, not a lamp: the side monitor sits beside a game. |
| The inks are at 7.6:1, not at the fixed colors' own mirrored contrast (11:1 for green and amber). | Lighter inks keep more of their hue. The page's rule is 7. |
| In the light look the accent's chroma goes up to 0.25. | A dark color can carry it; with base `0,0,255` the accent is `#002BCE`, close to the LED's own `0,0,255`. |
| A base with no color has the ink blue as its light accent. | "Appearance", the light record. |
| The gear is apart from the switcher; the pop-up is in the middle of the window. | The gear is not a view. A modal in the middle is where a pointer finds it in both layouts and at every scale. |
| Appearance and Layout apply on the click; the base color on Apply. | A color is typed, and every half-typed color would recolor the page. |
| The swatch shows the typed color itself; the derived accent shows after Apply. | Deriving stays in the service (THEME.md). The chip and the page are the preview. |
| A window that is exactly square counts as portrait. | It is what the `orientation` query says today. |

## Considered and turned down

- **A forced layout at full size, scrolled.** A portrait page in a 1080-pixel-high window shows
  its top 56 %: the feed and the terminal are below the edge, on a screen nobody operates in
  play. A landscape page in a portrait window scrolls sideways.
- **A forced layout at full size in a frame that follows the window** (607 x 1080 for a portrait
  frame in a landscape window). The floor holds, but that is a layout nobody designed or tested:
  three-row strips, one-column views, a view region 350 pixels high with the terminal on.
- **`zoom` in place of the transform.** A zoom lays the page out again at the new size, so text
  wraps differently and the "same page, smaller" test cannot hold; and the page's own
  measurements would need the factor either way.
- **Turning the page a quarter turn.** Windows turns the display properly: sharp text, and a
  pointer that moves the way the hand does. Question 3.
- **The appearance as an attribute on `<html>` with rules in `style.css`.** A second carrier
  beside the stylesheet, and "System" would need its rules twice (the attribute, and the media
  query).
- **The light tokens under a second set of names** (`--l-bg` beside `--c-bg`), mapped by
  selector. Twice the names, and every signal surface would map all of them back.
- **Light alerts**: pale red and amber boxes with dark text, as light pages usually have. The
  loudest things on the page would then differ between looks, and the user asked for the alert
  colors to stay.
- **Every status mark on a dark chip**, so that the exact colors stay everywhere. About 40 kinds
  of mark would each get a dark patch on a light page. It is question 1's other option.
- **Settings kept in the browser** (`localStorage`). See the decisions above; and the first paint
  would need a script before the stylesheet, which the content policy does not allow inline.
- **A preview from the service before Apply** (a second route that derives without saving). The
  change itself takes a moment and is as easy to undo.
- **The settings inside the desk panel.** The user asked for a gear and a pop-up.
- **A reset button, presets, the terminal's switch.** Not asked for; "The pop-up", last
  paragraph.

## Not part of this, worth knowing

- **PLAN.md** (the lead's) should say, when this is taken up: §11's "a dark theme" becomes a dark
  and a light look on one derivation, with the signal surfaces the same in both; §11's "the page
  chooses by the shape of its own window" gains the setting and the frame; §8's list of what the
  service writes gains one key at a time of `config.json`; §15 the questions below.
- The taskbar icon and the tracked mockup of the look (`../avionics/`) stay as they are.
- THEME.md's suggestion of a cue that is not a color for the rig reference's highlighted numbers
  (a thin ring) would mend the weak highlight of both looks on rigs near a status color. It is
  still the user's call, and still not designed.

## Questions for the user

Each with the recommendation first. The captures are in `dashboard/data/design/settings/`
(`index.html`).

| # | Question | Recommendation, first | The other way, and what it costs | What waits on it |
| --- | --- | --- | --- | --- |
| 1 | In the light look, red, amber and green as they are cannot be read on a light ground: 1.6, 1.6 and 2.1 to 1, where text needs 7. What gives? Show `sheets/look_landscape.png`. | **Alerts stay exactly as they are; small marks get a deeper shade.** Every alert, the failed preflight and the "no connection" banner keep the exact colors on their own dark fills, the same in every theme, to the pixel. Small status marks on the light ground (the strip's "PASS", a red feed line, a gain) use a deeper shade of the same hue: `#00532E`, `#654000`, `#95000A`, each 7.6:1. The amber one is a brown. | The exact colors everywhere, each mark on its own dark chip: no shade changes, and about 40 kinds of mark get a dark patch on a light page. Or no light look: Dark only, and "System" goes with it. | Stage S1 is built to the recommendation. |
| 2 | "Landscape" or "Portrait" in a window of the other shape: the whole page is drawn smaller to fit (56 % in a 1920 x 1080 window), so its text goes under the 18-pixel floor (10 pixels at 56 %). Is that right? Show `sheets/force.png`. | **Yes, smaller and whole.** It happens only when a layout is forced on a window that cannot hold it; the pop-up and a note say so with the percentage; "Follow the window" is the default and always fits. | Full size and scrolled: the floor holds, and the feed and the terminal are out of sight below the edge. | Stage S2 is built to the recommendation. |
| 3 | Should "Portrait" ever turn the picture a quarter turn, for a monitor stood on end while Windows still shows it landscape? | **No.** Windows' own display setting does that, with sharp text and a pointer that moves the right way; the page then follows the window by itself. | Yes: a turned page with softer text, and a pointer that moves sideways to the hand. | Nothing. A yes is a design of its own. |
| 4 | With Layout set to Landscape or Portrait, should `open` and the shortcut make the window that shape on the main screen? | **Yes.** A forced layout then fills its window at full size, and question 2's small page is seen only in a browser tab or on the side monitor. | No: the window stays landscape unless `--portrait` is typed, and a forced portrait is drawn at 56 % in it. | Stage 4's window work (`T007`), not these stages. |
| 5 | PLAN's question 4, THEME.md's open one: the accent on a rig lit near a status color. It weighs more in the light look. Show `sheets/bases_rig.png` with it. | **Unchanged: the rig's own hue, quiet, in both looks.** One rule. On a blue rig, the user's own, the light accent is the strongest of all. | The look's own accent on those rigs (cyan on dark, ink blue on light): emphasis as strong as on blue, and two colors on the page. | Nothing here. |
