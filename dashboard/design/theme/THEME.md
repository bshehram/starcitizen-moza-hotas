# The base color: one setting that colors the dashboard

The implementer's brief for [`../../BUILD-HISTORY.md`](../../BUILD-HISTORY.md) §4 item 19. Written by the design
session of 2026-11-28 and changed the same day after a second Architect's review ("Review of
2026-11-28 (T017)", at the end, says what changed). A Worker builds from this file; a reviewer
checks the build against it.

## Where it stands

- **Designed, mocked up and reviewed on 2026-11-28; stage A built and reviewed the same day.**
  The build (T001) was reviewed by an Architect (T034: no fault in the product code, the tests
  and the harness to be tightened), and a fix round (T039) made those changes and the review's
  three small product suggestions. **Not committed until the lead commits it**; until then it
  lives in the worktree `.claude/worktrees/T001`. Not seen by the user on the real screen.
  `dashboard/CLAUDE.md`, "The base color", says how it was built and what was measured.
- The mockup is real: the page's own screens, frozen from a running test instance, with only the
  color tokens swapped. It is in the git-ignored `dashboard/data/design/theme/` on the PC where
  it was made (`index.html` lists everything; `sheets/` and `shots/` hold the captures). It is
  landscape only. The designer looked at every capture. **The user has not seen any of it yet.**
- The review ran the derivation, the parser and the diagram's mask against a real test instance
  of the service, and captured the real page in portrait with the terminal region on and off.
  Its scripts and sheets are in the git-ignored `.claude/scbot/notes/T017/` on the same PC
  (`probes/`, `captures/`).
- **It is one stage for one Worker** ("Building it"): the queue calls it stage A. What this file
  used to call stage B, the setting as a field on the desk panel, is overtaken: the user asked
  for a settings pop-up, which has its own design (`dashboard/design/settings/SETTINGS.md`).
- Two decisions are the user's and still open ("The user's decisions"). The build does not wait
  for them.

## What it is for, and what it is not

The user, 2026-11-28: "for the moza cockpit LED button settings i have all of the devices set to
use 0,0,255 which is the basic blue LED can we use that as the 'mother' color for the dashboard?
can we make it so we have a singular setting that accepts the RGB 0,0,0 format just like the moza
cockpit for the dashboard color theme 'Base' or whatever? this way if i change the moza rig to
0,255,0 which i think is the default green, we can change that in the dashboard too and it
reflects that so sort of like a theme type thing."

So: **one setting, an RGB triple written the way MOZA Cockpit writes it, from which the page
takes its color.** The default is `0,0,255`, the color of the LEDs on the stick and throttle
beside the screen.

It is not:

- **A second look.** The look stays direction B, "Avionics" (BUILD-HISTORY §11): the same type, line
  work, panes and layouts. Only color tokens change.
- **A way to move red, amber or green.** They mean alarm, attention and all-clear, and they keep
  their colors, shapes and words under every base.
- **A brightness control.** The base gives a hue and a saturation, and never sets how light
  anything is. Whether the page is dark or light is a separate setting, which belongs to the
  settings design (`dashboard/design/settings/SETTINGS.md`); in each look, how light each part
  of the page is belongs to the design. This file builds the dark look, arranged so that a light
  one is an addition ("Room for a light look").
- **A match for the LED's exact color.** A pure LED color is not a screen color: `0,0,255` as
  text on the page's ground has a contrast of 2.3:1. The page takes the LED's hue and shows it
  at the lightness each part needs.

## The facts it rests on

- **[seen 2026-11-28]** Every color of the page is a custom property in the `:root` block of
  `web/style.css`, except: the reds of the failed-preflight screen (`#1A0B0B`, `#160909`,
  `#120707`, `#3A1A18`, `#1A0505`), two black shadows, and the terminal pane's fill `#080D12`
  and text `#D3DCE4`.
- **[seen 2026-11-28]** The rig reference's diagrams (`web/rig/*.png`) are one ink, `#E4ECF2`,
  with 16 levels of alpha on a transparent ground (`RIG_ART` in `../../../tools/regen_cards.py`).
  The page shows each as `<img class="dg__img">` and draws the button numbers over it (`.dn`).
- **[seen 2026-11-28]** A CSS mask made from one of those PNGs draws the line work in any color:
  rendered in headless Edge from a page served over HTTP on 127.0.0.1. From a `file://` page the
  same mask draws nothing (the browser does not load it). The real page is served over HTTP.
- **[seen 2026-11-28]** The page's content policy is `default-src 'none'; script-src 'self';
  style-src 'self'; img-src 'self' data:`. A stylesheet served by the service is allowed; an
  inline `style` attribute is not; `element.style.setProperty()` from script is (the meters
  already use it).
- **[seen 2026-11-28]** Settings: `scdash/config.py` (`DEFAULTS`, `BOUNDS`, `load_settings`,
  `_check`), read once at start from `data/config.json`. A value that fails its check takes the
  default, with a note in the log. `Service._service_block()` is the `service` part of every
  message; `Service._page_vars()` fills the placeholders of `index.html`.
- **[seen 2026-11-28]** Color distances in OKLab between the status colors: amber to red 0.136,
  green to amber 0.210. Today's cyan accent to green: 0.130.
- **[seen 2026-11-28, the review]** The request guard lets the browser's request for a mask image
  through. Against a real test instance, headless Edge asked for `/rig/base.png` as a mask with
  `Sec-Fetch-Site: same-origin`, `Sec-Fetch-Mode: cors`, `Sec-Fetch-Dest: image` and an `Origin`
  header naming the server itself, and got 200 `image/png`. It passes because the guard accepts
  the server's own origin on a read (`check_basics` in `scdash/server.py`). The policy's `img-src`
  governs a mask: one from another origin was blocked. The fetch shows in the browser's resource
  timing, as an image's does.
- **[seen 2026-11-28, the review]** A masked box whose image is missing (a 404) draws nothing. A
  masked box whose `mask` holds a `var()` that was never set has no mask at all, and is a solid
  rectangle of its background color. With `var(--art, linear-gradient(transparent, transparent))`
  it draws nothing. The diagram as an `<img>` and as a masked box in `#E4ECF2` differ by at most
  2 of 255 in any channel.
- **[seen 2026-11-28, the review]** A custom property set inline on `<html>` wins over a
  `@media (prefers-color-scheme: light)` rule in the stylesheet that sets the same property. A
  `<link rel="stylesheet">` added from script, with a query string on its address, loads through
  the guard under the content policy (200, `text/css`); one whose address is not served raises
  `error`. A custom property of the applied sheet (`--theme-rev: r0123456789ab`) reads back
  through `getComputedStyle`.
- **[seen 2026-11-28, the review]** `config.load_settings` today: a `config.json` with a UTF-8
  byte-order mark gives every setting its default ("could not be read"); one nested 100,000 deep
  raises `RecursionError` out of the function; there is no bound on its size.
- **[seen 2026-11-28, in the code]** `PlanStore.refresh()` (`scdash/plan.py`) records a file's
  signature only once its content has been judged. `_forward()` in `scdash.py` hands a background
  instance `--data`, `--port`, `--live`, `--process` and `--log`, nothing else. `rigModel` in
  `app.js` already checks a diagram's file name against `RIG_IMAGE`, and a page without one draws
  no figure. The static page tests allow no `.href =` anywhere in `app.js`; `setAttribute("href",
  ...)` is used once today, for an icon.
- **[seen 2026-11-28, the review]** On white, the status colors have a contrast of 1.77 (green),
  1.80 (amber) and 2.37 (red) to 1, and the diagrams' own ink 1.19.
- **[verify]** The swap of the stylesheet link ("How it reaches the page") has been seen in its
  parts (a link added, its `load`, its `error`, the revision read back), not end to end:
  `/theme.css` does not exist yet.
- **[verify]** Nothing here has been seen on the side monitor or beside the lit rig. Whether
  `#83ABFF` on that panel reads as the LEDs' blue is the user's to say. Every distance in this
  file is computed in sRGB; a panel that shows less than sRGB brings a pale accent and a status
  color closer together than the figures say.

## The design

### What the base controls

The base is three whole numbers, red, green and blue, each 0 to 255.

- **Its hue** colors everything that is not a status color: the ground, the panes, the line
  work, the text's faint tint, and the accent. The hue is the base's own, measured in OKLCH (a
  color space in which equal steps look equal).
- **Its saturation** (as a color picker shows it: `(max - min) / max`) sets how strongly the
  ground, lines and text are tinted. A pastel base gives a grayer page. The accent does not fade
  with it: an accent that turns gray stops being one.
- **Its brightness is ignored.** `0,0,64` gives the same page as `0,0,255`.
- **A base with no color** (saturation under 0.08: white, any gray, black) gives a neutral gray
  page, and the accent is the look's own cyan, `#46D3E6`, exactly as the user chose it on
  2026-11-27. There is no hue to take, and the page needs an accent that differs from its text.

### Luminance is the design's, so contrast does not depend on the base

Every derived token has a **relative luminance of its own** (the quantity contrast ratios are
computed from), taken from the look as built. The derivation finds the color of the base's hue
that has exactly that luminance. So every contrast ratio on the page is the same for every base,
to within the rounding of 8-bit color.

The table below is the dark look's, the only one this file builds. A light look would be a
second table of the same shape ("Room for a light look").

One primitive does all of it:

> `fit(Y, C, h)`: the sRGB color with hue `h` and relative luminance `Y`, with the largest
> chroma up to `C` that sRGB can show. Chroma gives way first. Luminance and hue never do.

| Token | Luminance | Chroma at full saturation | Used for |
| --- | --- | --- | --- |
| `--c-bg` | 0.0029 | 0.012 | the page's ground |
| `--c-pane` | 0.0050 | 0.017 | the strip, the feed, pane fills |
| `--c-pane-2` | 0.0078 | 0.019 | raised things: a pressed button, the desk panel |
| `--c-term` (new) | 0.0038 | 0.014 | the terminal pane's fill, today the literal `#080D12` |
| `--c-line` | 0.0153 | 0.025 | hairlines |
| `--c-line-2` | 0.0329 | 0.034 | stronger lines, borders, unlit meter cells |
| `--c-br` | 0.1131 | 0.044 | corner brackets |
| `--c-text` | 0.8290 | 0.012 | text; also the ink of the rig diagrams |
| `--c-term-text` (new) | 0.7064 | 0.015 | the terminal's text, today the literal `#D3DCE4` |
| `--c-text-2` | 0.4679 | 0.026 | secondary text |
| `--c-text-3` | 0.3609 | 0.031 | labels |
| `--c-accent-dim` | 0.0760 | 0.060, not scaled by saturation | quiet accent borders |
| `--c-accent` | 0.400 to 0.760, see below | 0.130 to 0.060, not scaled by saturation | the accent |

The chroma of a body token is its figure times the base's saturation. The figures are today's
own: with a base whose hue is near 250 the body comes out as it is now (`0,0,255` gives a ground
of `#070A0F`; today's is `#060A0E`).

### The accent

1. **Full strength:** chroma 0.130 at the base's hue, at luminance 0.536 (today's cyan) where
   sRGB can show that chroma there. Blues and violets cannot be that light and that strong at
   once, so for them the luminance comes down to the lightest value that still carries the
   chroma, and never under 0.400. `0,0,255` gives `#83ABFF` at luminance 0.41.
2. **Pale near a status color.** Starting from full strength, the accent is moved in 32 equal
   steps toward a pale end (luminance 0.760, chroma 0.060) and stops at the first step where its
   OKLab distance from green, amber and red is at least 0.110, 0.130 and 0.170. Far from all
   three it stops at step 0: that is the hues from 198.5 to 323 degrees, blue to violet
   **[seen 2026-11-28, the review]**. Over the other 235 degrees it is pale to some degree;
   `0,255,255` itself stops at 0.31. On a green rig it stops about two thirds of the way
   (`#B5E4B1`); on a red rig about four fifths (`#FFCFC7`). The palest step is never needed: the
   most over 8,340 hues is 0.97.

The floors: the two closest status colors, amber and red, are 0.136 apart, so the accent is kept
about as far from a status color as the status colors are from each other. Red gets more room
because a false alarm costs most; green a little less because mistaking the accent for all-clear
costs least, and the user named a green rig as the case that has to work.

### What the base does not move

No base moves these. They are fixed points of the dark look, not of the page for ever: a light
look would give each its own value ("Room for a light look"). That is why every one of them is
a token, the failed-preflight screen's colors included, which are literals in the stylesheet
today.

| Token or literal | Value | Why |
| --- | --- | --- |
| `--c-ok`, `--c-warn`, `--c-bad` | `#4FDB8F`, `#FFB23E`, `#FF8578` | all-clear, attention, alarm |
| `--c-warn-tint`, `--c-bad-tint`, `--c-bad-hatch` | `#241B0B`, `#241010`, `#2E1212` | the fills behind them |
| `--c-bad-hatch-2` (new) | `#1A0B0B` | the hatching's other stripe, on the red alert and the failed-preflight screen (today a literal, twice) |
| `--c-fail-feed`, `--c-fail-pane`, `--c-fail-line` (new) | `#160909`, `#120707`, `#3A1A18` | the failed-preflight screen's feed, its panes and its rules: the loudest state stays the same under every base (today literals) |
| `--c-on-bad` (new) | `#1A0505` | text on the alarm red, in the "do this" band (today a literal) |
| `--c-claude` | `#D97757` | a brand mark, not the instrument's color |
| the two shadows | `rgba(0, 0, 0, .55)` | black; the only color literals left outside the `:root` block |

Their shapes and words do not change either: an octagon, a triangle, a check, and the word beside
each.

**A rig whose color is near a status color** (green, red, orange, yellow, pink):

- The ground, panes, lines and labels take the rig's hue as on any other rig. They are dark and
  weakly colored, so they are not mistaken for a status mark: the page reads as a green or a red
  instrument. (The status colors' own fills are dark and weakly colored too: the second price
  below.)
- The accent keeps the rig's hue and turns pale, as far as the floors above require. A pale
  green heading beside a saturated green check, a pale pink badge beside a salmon alarm: the
  status color is always the stronger of the two, and it alone carries a shape and a word.
- **The price, on a red, orange or yellow rig:** the accent ends up close to the text color
  (OKLab distance 0.05 to 0.07, against 0.23 on a blue rig). Emphasis there leans on weight,
  position and the 3-pixel bars, which every accented element already has. The rig reference's
  highlighted buttons are still told from the plain ones in the captures, but weakly. On a green
  rig the distance is 0.10 and the highlight is clear.
- **A second price, on a red, orange or pink rig:** the alarm's fills end up close to the page's
  own grounds. In OKLab, where about 0.02 is the least difference an eye sees
  **[seen 2026-11-28, the review]**:

  | Pair | `0,0,255` | `255,0,0` | `255,128,0` | `255,0,128` |
  | --- | --- | --- | --- | --- |
  | the red alert's fill (`--c-bad-tint`) to a raised pane (`--c-pane-2`) | 0.046 | 0.016 | 0.021 | 0.016 |
  | the hatching's dark stripe (`--c-bad-hatch-2`) to a pane (`--c-pane`) | 0.037 | 0.009 | 0.015 | 0.010 |
  | the failed-preflight panes (`--c-fail-pane`) to the ground (`--c-bg`) | 0.029 | 0.008 | 0.013 | 0.010 |
  | labels (`--c-text-3`) to the alarm red | 0.174 | 0.124 | 0.129 | 0.128 |

  An alarm there is told by its border, its mark, its word, the hatching and the solid red band,
  all of which the captures still show clearly, and no longer by its ground. Labels sit closer to
  the alarm red than the accent is allowed to (0.170), though at a fifth of its chroma. Whether
  to accept this is the user's second open question.
- The failed-preflight screen and the alerts are drawn from the fixed colors, so they look the
  same on every base. Captures: `sheets/fail.png`, `sheets/alerts.png`.

### The rig reference

- **The diagrams' line work** is drawn in `--c-text` through a CSS mask made from the same PNG,
  so it follows the base exactly and the image files stay as they are (one ink with alpha). The
  card generator and `web/rig/` do not change. A box whose image is missing, or was never named,
  draws nothing: the mask's value falls back to a transparent image, because a masked box with
  no mask at all is a solid rectangle in the text color.
- **The button numbers** over the art keep their roles: a plain number is filled with
  `--c-text`, a number whose job changes in the chosen mode with `--c-accent`, a quiet one with
  `--c-line-2`. So the "changes in this mode" highlight follows the base through the accent,
  with the pale rule above.
- The row badges, the left bars and the pressed filter button use `--c-accent` and follow the
  same way. Nothing in the rig section gets a color of its own.

### The numbers, checked

Computed by the reference module below, twice **[seen 2026-11-28]**. The designer's run: 1,445
bases, every whole degree of the color wheel at saturations 1, 0.5, 0.2 and 0.09, plus black,
white, gray, `1,0,0` and `0,0,64`. The review's run: 10,082 bases, every color on the edge of
the color cube at seven saturations, dark bases down to `1,0,0`, bases just over and under
saturation 0.08, and 4,000 random ones. The worst column is the lower of the two runs, with the
base it was found at.

| Pair | At `0,0,255` | Worst over all bases | Must stay at or above |
| --- | --- | --- | --- |
| `--c-text` on `--c-bg` / `--c-pane` / `--c-pane-2` / `--c-term` | 16.6 / 16.0 / 15.2 / 16.4 | 15.13 (`64,42,0`) | 15.0 |
| `--c-text-2` on the same four | 9.8 / 9.4 / 9.0 / 9.7 | 8.89 (`11,49,151`) | 8.8 |
| `--c-text-3` on the same four | 7.7 / 7.4 / 7.07 / 7.6 | 7.045 (`38,231,162`) | 7.0 |
| `--c-accent` on the same four | 8.7 / 8.4 / 8.0 / 8.6 | 7.86 (`116,130,175`) | 7.5 |
| `--c-term-text` on `--c-term` | 14.1 | 13.96 (`129,0,255`) | 13.5 |
| `--c-bg` on `--c-accent` (a number on an accent badge) | 8.7 | 8.598 (`63,81,158`) | 7.5 |
| `--c-br` on `--c-bg` (not text) | 3.08 | 3.05 (`0,0,0`) | 3.0 |
| accent to green / amber / red, OKLab | 0.243 / 0.291 / 0.247 | 0.110 / 0.130 / 0.170: the floors, where the pale rule stops | 0.110 / 0.130 / 0.170 |

The stylesheet's own rule, "every text color 7:1 or better on `--c-bg`, `--c-pane` and
`--c-pane-2`", holds for every base. The tightest pair is the same one as today: labels on a
raised pane (7.11 in the look as built). The margin there is thin and comes from 8-bit rounding
alone: with the largest errors seen on both colors at once it would be 7.04.

One pair outside that rule is under 7:1, and was before: a quiet button number in the rig
reference is secondary text on `--c-line-2`, 6.25:1 in the look as built and 6.18 at worst under
a base. The theme neither causes nor fixes it.

Luminance error from 8-bit rounding, at worst: 5.3 % for `--c-bg` (one step of one channel near
black, which moves a contrast ratio by under 0.3 %), under 0.7 % for every text token.

### The reference module

This is the whole derivation, and the text of `/theme.css`. `scdash/theme.py` is this code (the
iteration counts and bounds matter: the vectors under it are exact). Everything a dark and a
light page would set differently is one record, `DARK`, handed to `derive(base, look=DARK)`; a
second look is then a second record and nothing else in the module changes. `sheet()` is pure
too, so the tests can pin the stylesheet without a server. The review ran this exact text:
it returns the same as the first design's module for 2,234 bases, the vectors among them.

```python
"""The dashboard's colors from one base color. Pure: no file, no clock; imports only math, re, hashlib and collections."""
import hashlib
import math
import re
from collections import namedtuple

DEFAULT_BASE = (0, 0, 255)
GRAY_BELOW = 0.08                      # a base less saturated than this has no color

# A look: everything about the derivation that a dark or a light page would set differently.
Look = namedtuple("Look", "body accent_c accent_y_max accent_y_min pale_y pale_c pale_steps accent_dim_y accent_dim_c "
                          "status floor own_accent own_accent_dim")

DARK = Look(
    # The body: token, luminance, chroma at full saturation.
    body=(
        ("--c-bg",        0.0029, 0.012),
        ("--c-pane",      0.0050, 0.017),
        ("--c-pane-2",    0.0078, 0.019),
        ("--c-term",      0.0038, 0.014),
        ("--c-line",      0.0153, 0.025),
        ("--c-line-2",    0.0329, 0.034),
        ("--c-br",        0.1131, 0.044),
        ("--c-text",      0.8290, 0.012),
        ("--c-term-text", 0.7064, 0.015),
        ("--c-text-2",    0.4679, 0.026),
        ("--c-text-3",    0.3609, 0.031),
    ),
    accent_c=0.130,                    # the accent at full strength: its chroma,
    accent_y_max=0.536,                # its luminance where the hue can carry that chroma,
    accent_y_min=0.400,                # and the luminance it is never under
    pale_y=0.760, pale_c=0.060, pale_steps=32,             # the pale end, and the steps toward it
    accent_dim_y=0.0760, accent_dim_c=0.060,
    # What the base does not move, and how far the accent stays from each (distance in OKLab).
    status={"ok": "#4FDB8F", "warn": "#FFB23E", "bad": "#FF8578"},
    floor={"ok": 0.110, "warn": 0.130, "bad": 0.170},
    own_accent="#46D3E6", own_accent_dim="#1D5560",        # the look's own cyan, used when the base has no color
)


def parse_base(value):
    """The setting's value -> (r, g, b), or None when it is refused."""
    if isinstance(value, (list, tuple)):
        ok = len(value) == 3 and all(type(v) is int and 0 <= v <= 255 for v in value)
        return tuple(value) if ok else None
    if not isinstance(value, str) or len(value) > 32:
        return None
    t = value.strip(" \t")
    m = re.fullmatch(r"#([0-9A-Fa-f]{6})", t)
    if m:
        return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"[Rr][Gg][Bb]\(([^()]*)\)", t)
    if m:
        t = m.group(1).strip(" \t")
    m = re.fullmatch(r"([0-9]{1,3})(?: *, *| +)([0-9]{1,3})(?: *, *| +)([0-9]{1,3})", t)
    if not m:
        return None
    v = tuple(int(x) for x in m.groups())
    return v if max(v) <= 255 else None


def _lin(rgb):                         # 8-bit sRGB -> linear RGB
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb))


def _rgb(lin):                         # linear RGB -> 8-bit sRGB, clipped and rounded
    out = []
    for v in lin:
        v = max(0.0, min(1.0, v))
        v = 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        out.append(max(0, min(255, int(round(v * 255)))))
    return tuple(out)


def _y(lin):                           # relative luminance (WCAG)
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _lab(lin):                         # linear RGB -> OKLab
    # The matrices are Björn Ottosson's OKLab (bottosson.github.io/posts/oklab); his reference
    # code is in the public domain.
    r, g, b = lin
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _from_lch(L, C, h):                # OKLCH -> linear RGB, not clipped
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def luminance(rgb):
    return _y(_lin(rgb))


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def distance(a, b):                    # between two 8-bit colors, in OKLab
    return math.dist(_lab(_lin(a)), _lab(_lin(b)))


def _lightness(y, c, h):               # the OKLCH lightness at which chroma c and hue h have luminance y
    lo, hi = 0.0, 1.5
    for _ in range(40):
        mid = (lo + hi) / 2
        if _y(_from_lch(mid, c, h)) < y:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _fits(y, c, h):                    # can sRGB show it
    return all(-1e-6 <= v <= 1 + 1e-6 for v in _from_lch(_lightness(y, c, h), c, h))


def _chroma(y, c, h):                  # the largest chroma up to c that sRGB can show
    if _fits(y, c, h):
        return c
    lo, hi = 0.0, c
    for _ in range(24):
        mid = (lo + hi) / 2
        if _fits(y, mid, h):
            lo = mid
        else:
            hi = mid
    return lo


def fit(y, c, h):
    """The sRGB color of hue h and luminance y, with the largest chroma up to c that sRGB can show."""
    c = _chroma(y, c, h)
    return _rgb(_from_lch(_lightness(y, c, h), c, h))


def _accent(h, look):
    if _fits(look.accent_y_max, look.accent_c, h):
        y0 = look.accent_y_max
    elif not _fits(look.accent_y_min, look.accent_c, h):
        y0 = look.accent_y_min
    else:                              # the lightest luminance that still carries the chroma
        lo, hi = look.accent_y_min, look.accent_y_max
        for _ in range(16):
            mid = (lo + hi) / 2
            if _fits(mid, look.accent_c, h):
                lo = mid
            else:
                hi = mid
        y0 = lo
    c0 = _chroma(y0, look.accent_c, h)
    rgb = None
    for i in range(look.pale_steps + 1):   # paler step by step, until it is far enough from every status color
        p = i / look.pale_steps
        rgb = fit(y0 + p * (look.pale_y - y0), c0 + p * (look.pale_c - c0), h)
        if all(distance(rgb, hex_rgb(look.status[k])) >= look.floor[k] for k in look.status):
            return rgb, p
    return rgb, 1.0


def derive(base, look=DARK):
    """{"base": "r,g,b", "hue": degrees or None, "sat": 0-1, "pale": 0-1, "tokens": {name: "#RRGGBB"}}"""
    hi, lo = max(base), min(base)
    sat = 0.0 if hi == 0 else (hi - lo) / hi
    hue = None
    if sat < GRAY_BELOW:
        sat = 0.0
    else:
        L, a, b = _lab(_lin(base))
        hue = math.degrees(math.atan2(b, a)) % 360
    as_hex = lambda rgb: "#%02X%02X%02X" % rgb
    tokens = {name: as_hex(fit(y, c * sat, hue or 0.0)) for name, y, c in look.body}
    pale = 0.0
    if hue is None:
        tokens["--c-accent"], tokens["--c-accent-dim"] = look.own_accent, look.own_accent_dim
    else:
        rgb, pale = _accent(hue, look)
        tokens["--c-accent"] = as_hex(rgb)
        tokens["--c-accent-dim"] = as_hex(fit(look.accent_dim_y, look.accent_dim_c, hue))
    return {"base": "%d,%d,%d" % tuple(base), "hue": None if hue is None else round(hue, 1), "sat": round(sat, 3),
            "pale": round(pale, 3), "tokens": tokens}


def sheet(tokens):
    """(rev, text): what GET /theme.css answers for these tokens, and its revision, which the text carries
    as --theme-rev. The revision is "r" and 12 hex digits of the SHA-256 of the declarations."""
    body = "".join("%s:%s;" % (name, value) for name, value in tokens.items())
    rev = "r" + hashlib.sha256(body.encode("ascii")).hexdigest()[:12]
    return rev, ":root{--theme-rev:%s;%s}\n" % (rev, body)
```

### Vectors

`derive()` must return exactly these, and `sheet()` of those tokens the revision in the last row.

| Token | `0,0,255` | `0,255,0` | `255,0,0` | `255,255,255` | `255,255,0` | `255,128,0` | `0,255,255` | `128,128,255` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `--c-bg` | #070A0F | #070B07 | #0F0807 | #0A0A0A | #0A0A05 | #0E0906 | #050B0B | #09090C |
| `--c-pane` | #0C1017 | #0B110A | #170D0C | #101010 | #101008 | #160E09 | #061211 | #0F0F13 |
| `--c-pane-2` | #11161E | #101710 | #1E1311 | #161616 | #16160C | #1D140E | #0A1818 | #15151A |
| `--c-term` | #090C13 | #090E08 | #120B09 | #0C0C0C | #0D0D06 | #120B07 | #050E0E | #0C0C0F |
| `--c-line` | #1B212D | #1A2419 | #2D1D1B | #212121 | #222214 | #2B1E16 | #112424 | #202127 |
| `--c-line-2` | #2A3345 | #283727 | #442D2A | #333333 | #333420 | #422F23 | #1B3737 | #31323C |
| `--c-br` | #525F78 | #4F644D | #775752 | #5E5E5E | #5F6043 | #745948 | #3E6565 | #5C5E6B |
| `--c-text` | #E7EBF3 | #E6EDE5 | #F3E9E7 | #EBEBEB | #EBECE3 | #F2E9E4 | #E2EDED | #EAEBEF |
| `--c-term-text` | #D6DBE5 | #D5DDD4 | #E5D8D6 | #DBDBDB | #DBDCD1 | #E4D9D2 | #D0DEDD | #DADAE0 |
| `--c-text-2` | #AEB7C7 | #ACBAAB | #C7B1AE | #B6B6B6 | #B6B8A5 | #C5B3A8 | #A3BBBA | #B4B6BF |
| `--c-text-3` | #98A2B6 | #96A695 | #B69C98 | #A2A2A2 | #A2A48E | #B39E91 | #8BA7A7 | #A0A1AC |
| `--c-accent` | #83ABFF | #B5E4B1 | #FFCFC7 | #46D3E6 | #DFE1AB | #FFD5BC | #66DFDE | #9FA4FF |
| `--c-accent-dim` | #3E4E6F | #395536 | #6D433C | #1D5560 | #4F5028 | #69462F | #1B5656 | #484B6F |
| hue | 264.1 | 142.5 | 29.2 | none | 109.8 | 53.0 | 194.8 | 280.1 |
| sat | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 1.000 | 0.498 |
| pale | 0.000 | 0.656 | 0.812 | 0.000 | 0.844 | 0.875 | 0.312 | 0.000 |
| rev | r555fe09dd6ba | r9ca5d806a4df | raf508df1ee1c | r2c9fa0bd5f6a | r16c176a6c7ff | r87f2a0baa118 | rbe73386393db | rb37956f4f33c |

The whole sheet for `0,0,255`, one line and a line feed, 272 bytes:

```css
:root{--theme-rev:r555fe09dd6ba;--c-bg:#070A0F;--c-pane:#0C1017;--c-pane-2:#11161E;--c-term:#090C13;--c-line:#1B212D;--c-line-2:#2A3345;--c-br:#525F78;--c-text:#E7EBF3;--c-term-text:#D6DBE5;--c-text-2:#AEB7C7;--c-text-3:#98A2B6;--c-accent:#83ABFF;--c-accent-dim:#3E4E6F;}
```

More, for the tests: `0,0,64` equals `0,0,255` in every token, and so in its revision. `0,0,0`, `128,128,128`,
`200,200,210` and `235,235,255` (saturation 0.078) equal `255,255,255`. `230,230,255`
(saturation 0.098) has a hue again: its accent is `#A9A3FF`.

## The setting

### Its name and where it lives

`theme.base` in `dashboard/data/config.json`, documented in `dashboard/config.example.json`:

```json
"_theme": "The color the page takes its colors from. base: red, green, blue, each 0 to 255, written as MOZA Cockpit shows an LED color, so the screen matches the rig's lights. \"0,0,255\" is blue; \"0,255,0\" green. The hue and the saturation are used; how bright each part of the page is belongs to the design, and red, amber and green keep their meanings. A base with no color (white, gray, black) gives a gray page with the look's own cyan accent. Also accepted: \"rgb(0,0,255)\", \"#0000FF\" and [0, 0, 255]. Unlike the other settings this one is picked up while the service runs: within a second with the game running, within about ten seconds without.",
"theme": {
  "base": "0,0,255"
}
```

### What is accepted (`theme.parse_base`)

| Accepted | Example |
| --- | --- |
| three whole numbers 0 to 255, separated by a comma, by spaces, or by both; spaces or tabs at the ends are ignored; leading zeros are fine | `"0,0,255"`, `"0, 0, 255"`, `"0 0 255"`, `"000,000,255"` |
| the same inside `rgb( )`, in any letter case | `"rgb(0, 0, 255)"` |
| six hex digits with their `#` | `"#0000FF"`, `"#0000ff"` |
| a JSON list of three whole numbers 0 to 255 | `[0, 0, 255]` |

Refused, each taking the default `0,0,255` with a note in the log, like any other bad setting:
a number over 255 or under 0; a decimal or an exponent (`"0.5,0,255"`, `[0, 0, 255.0]`); a
percentage; a color's name (`"blue"`); hex without `#` or with three digits; two or four numbers;
any other separator; a line break inside the text; digits of another script (use `[0-9]`:
Python's `\d` and `int()` accept them); `true` or `false` in a list; text over 32 characters;
any other JSON type. The canonical text, used everywhere after parsing, is `"r,g,b"` with no
spaces.

### How it reaches the page

**One carrier: the stylesheet `/theme.css`.** It holds the 13 tokens of
`theme.derive(base)["tokens"]`. The message tells the page only which revision is current.

1. **`GET /theme.css`**, a route behind `READ`, answers the text of `theme.sheet(tokens)`:
   `:root{--theme-rev:r555fe09dd6ba;--c-bg:#070A0F;...}`, as `text/css; charset=utf-8` with
   `Cache-Control: no-store`. A query string changes nothing: the server routes by the path
   alone. `index.html` links it right after `/style.css`, as
   `<link rel="stylesheet" href="/theme.css" id="theme-css">`. It blocks rendering like any
   stylesheet, so the page never shows one base and then another.
2. **`service.theme` in every message:** `{"base": "0,0,255", "rev": "r555fe09dd6ba",
   "accent": "base", "pale": 0.0}` (`accent` is `"base"`, or `"look"` when the base has no
   color). It carries no tokens.
3. **The page compares two revisions** (`applyTheme`, run for each message inside
   `guarded("theme", ...)` like every other part of `render()`). The applied one is the
   `--theme-rev` of `getComputedStyle(document.documentElement)`, trimmed, read when the script
   starts and again after each swap. The wanted one is `service.theme.rev`, used only when it
   matches `^r[0-9a-f]{12}$`. When they differ and no swap is under way:
   - the page makes a `<link rel="stylesheet">` whose address is `"/theme.css?v=" + rev`, set
     with `setAttribute("href", ...)` because the static tests allow no `.href =` in `app.js`,
     and puts it right after the current theme link;
   - on the new link's `load` it removes the old link, and the new one is the current one;
   - on its `error` it removes the new link, and tries again 5 s later if the revisions still
     differ (one timer at most, as the stream's reconnect has).

   The old sheet stays applied until the new one has loaded, so nothing flashes, and a swap that
   fails leaves the colors as they were.

The stylesheet's own `:root` values become the tokens of `0,0,255`, and `style.css` does not set
`--theme-rev`. So a page whose `/theme.css` failed looks like the default, reads an empty
revision, and fetches the sheet again at its first message.

**Why not the tokens in the message,** set on `<html>` from script, as this file first had it: a
property set inline on `<html>` wins over every rule of a stylesheet, a
`@media (prefers-color-scheme: light)` rule included **[seen 2026-11-28, the review]**. A look
the browser chooses, which is what "System" in the settings pop-up means, could then not be a
rule in `/theme.css`, and that path would have been rebuilt. With the stylesheet as the only
carrier it can be; the page holds no token names and checks no token values; and there is one
path to test, not a first paint that the first message hides.

### How a change takes effect

**Live.** `Service._refresh_theme()` runs where `_refresh_plan()` runs (at most every
`PLAN_CHECK_SECONDS`, on a loop turn that happens anyway: no new wake-up). So a change shows
within a second or two while a game process runs, and within one loop turn, about 10 s, while
none does. It does one `os.stat` of `data/config.json` and compares the file's signature (its
size and `st_mtime_ns`) with the last one recorded.

- **The signature is recorded only once the file's content has been judged,** accepted or
  refused, and it is the one taken before the read. A look whose `stat` or open failed records
  nothing and is tried again on the next look. This is `PlanStore.refresh()`'s rule
  (`scdash/plan.py`). Recorded before the read, the signature loses a change: a file that an
  editor or a scanner holds for a moment is skipped, and when the hold ends nothing about the
  file changes again, so it is never read (the stage 3 review found exactly this in the plan's
  reader).
- **One reader, at the start and at every look.** A function in `config.py` returns the file's
  object, or the reason it has none: it reads at most 1 MB and one byte from a binary handle,
  decodes as `utf-8-sig`, parses with `ValueError` and `RecursionError` caught, and takes only a
  JSON object. `load_settings` uses it at start and `_refresh_theme` uses it live, so one file
  never means two things. Today `load_settings` gives every setting its default for a file with
  a byte-order mark and raises on one nested 100,000 deep ("The facts it rests on"). With the
  one reader, a file saved with a mark, as Windows PowerShell 5.1 saves, works for every
  setting, as `plan.json` and `state.json` already do.
- **It never raises.** The whole look, `theme.derive` included, is wrapped as `_refresh_plan`'s
  is: a failure is logged through `_error()` and the current theme stays.
- **The first look after the start** finds no signature recorded, reads the file once more and
  records it. It logs a change only if the base differs from the one the service started with.
  When that look cannot use the file (held, a folder in its place, damaged), the start most
  likely could not either and runs on the defaults: the first look that can read the file then
  logs every other known setting it holds as needing a restart (added in the build's fix round,
  T039).

| What it finds | What happens | Signature recorded |
| --- | --- | --- |
| nothing changed | nothing | - |
| no file, and none was there at the last look | the default base; nothing logged (most installs have no `config.json`) | yes: "no file" |
| no file, and one was there | the default base; logged once | yes: "no file" |
| `stat` or the open fails for another reason (held without sharing, a folder in its place) | **the current base is kept**; logged once per such state; tried again on the next look | no |
| over 1 MB, not UTF-8, not JSON, nested too deep, not an object | **the current base is kept**; logged once. (An editor may be halfway through saving. After a restart such a file gives the defaults, as it does today.) | yes |
| it parses, and `theme` is absent | the default base | yes |
| it parses, and `theme.base` is accepted | that base | yes |
| it parses, and `theme` or `theme.base` is refused | the default base, with the note | yes |

A new base is derived (0.6 to 22 ms measured; a base whose accent turns pale costs the most),
logged (`theme base 0,255,0 (was 0,0,255)`), and sent with the next message. The theme is not
one of the board's inputs, so the look sets `self._dirty`: that is what makes `_after_read`
publish on this turn. The theme the service holds is replaced whole and never changed in place,
because `/theme.css` is answered from a worker thread.

Only `theme` is taken from a live read; every other setting still needs a restart. When the
judged file differs in any other key from the file judged before it (keys starting with `_`
left out), the log line says a restart is needed for those. The comparison is between the two
files as read, never with the running settings, which also hold the command line's flags.

`run`, `start` and `replay` take `--base R,G,B`; `open` does not. A flag that `parse_base`
refuses ends the command with a usage error. `start` hands the flag on to the background
instance: `_forward()` in `scdash.py` passes it as it passes `--port`. With the flag, the file's
`theme` is not read for that run. A replay without the flag reads `config.json` in its own data
folder, which is a temporary and empty one unless `--data` names another.

`status` gains `theme`: `{"base", "rev", "from": "config.json" | "default" | "flag", "accent",
"pale"}`, and its text form one line, `Theme  0,0,255 (config.json)`. `from` is `"flag"` when
the service was started with one (it is handed the parsed flag, or None), `"config.json"` when
the last judged file held an accepted `theme.base`, and `"default"` otherwise.

## What changes, file by file

Stage A. Files not listed do not change.

| File | Change |
| --- | --- |
| `scdash/theme.py` (new) | The reference module above, as it is. |
| `scdash/config.py` | `DEFAULTS["theme"] = {"base": "0,0,255"}`. The one reader of `config.json` ("How a change takes effect"), which `load_settings` now uses. `_check` gets one special case, the key `theme.base`: accepted when `theme.parse_base(value)` is not None, and the stored value is the canonical text. |
| `scdash/service.py` | The theme held on the service (derived at start, replaced whole on a change); `_refresh_theme()`, called beside `_refresh_plan()`; `theme` in `_service_block()` (`base`, `rev`, `accent`, `pale`) and in `status()`; the `/theme.css` route in `_register()`, behind `READ`. |
| `scdash.py` | `--base` on `run`, `start`, `replay`; `_forward()` passes it to the background instance; the `Theme` line of `status`. |
| `web/index.html` | `<link rel="stylesheet" href="/theme.css" id="theme-css">` after the page's stylesheet. |
| `web/style.css` | (1) The 11 derived tokens of the `:root` color block take the values of `0,0,255`; `--c-term` and `--c-term-text` are added; the five new fixed tokens of "What the base does not move" are added and take the place of their literals (`#1A0B0B` twice, `#160909`, `#120707` twice, `#3A1A18`, `#1A0505`); the block's comment says where the values come from; `--theme-rev` is not set here. (2) `.term`: `--fill: var(--c-term)` and `color: var(--c-term-text)`. (3) `.dg__img` becomes a masked box: `background-color: var(--c-text)` and `mask: var(--art, linear-gradient(transparent, transparent)) center / 100% 100% no-repeat` (with the `-webkit-` form beside it). (4) The opening comment's "One cyan for the instrument" becomes "one accent, taken from the base color". No selector is added or removed. |
| `web/app.js` | (1) `applyTheme(svc.theme)` in `render()`, inside `guarded("theme", ...)`, as "How it reaches the page" says. (2) The diagram: `dg__img` is a `<div role="img">` with the same `aria-label` text the `alt` had, and `--art` set with `style.setProperty("--art", 'url("/rig/' + p.image + '")')`. `p.image` has already been checked against `RIG_IMAGE` in `rigModel`, and a page without one draws no figure: no second check, and no masked box is made without its `--art`. |
| `config.example.json` | The `_theme` and `theme` entries above. |
| `STATE.md`, `CLAUDE.md`, `README.md` (of `dashboard/`) | `service.theme` and `/theme.css`; the module in the map; the setting; the one reader, and that a `config.json` with a byte-order mark is now read. |
| `tests/` | See "Tests". |

Easy to break:

- **Do not derive in the page, and send it no tokens.** One implementation, in Python, with the
  tests. The page compares two revisions and swaps a stylesheet link, nothing more.
- **Do not change a fixed token's value.** A test pins every one.
- **`0,0,255` in the stylesheet and `theme.derive((0, 0, 255))` must agree.** A test compares
  them, so change the stylesheet by running the module, not by hand.
- **`style.css` never sets `--theme-rev`.** An empty revision is how the page knows that
  `/theme.css` did not apply.
- **The theme link's address is set with `setAttribute`, after the revision is checked.** The
  static tests refuse `.href =` anywhere in `app.js`, so that nothing can send the page
  elsewhere.
- **The signature after the judgment, never before** ("How a change takes effect").
- **`_refresh_theme` must not end the loop,** whatever the file holds.
- **No new wake-up.** The look rides the turns the loop already makes (BUILD-HISTORY §9). About 10 s
  without a game process is the design.
- **The diagram image must still be requested only when its page is drawn** (a session that
  never opens the reference pays nothing: BUILD-HISTORY §4 item 18). A mask is fetched when its box is
  rendered, which keeps that. `tests/test_page_rig.py` checks it through the browser's resource
  timing, where a mask's fetch shows as an image's does, so that check needs no change.
- **A masked box with nothing to draw draws nothing:** a missing file, and a box whose `--art`
  was never set (the fallback in the `mask` value). Two tests pin it.
- The mockup's `mock.css` shows the three stylesheet changes as overrides. It is a mockup:
  write them into `style.css` properly, do not copy its `::before` workaround.

## Building it: one stage, one Worker

Stage A is everything in this file, built by one Worker in one context of a 1M window. The
review's estimate **[verify]**: about 200,000 tokens of reading (this file, the two project docs
that load by themselves, parts of six code files and the test harness), about 1,200 lines of
code, tests and docs, several five-minute runs of the suite and ten contact sheets to look at.
That fits under a Worker's 80 % line with room. It would not fit a 200K window.

- **Order of work:** the service side first (`theme.py`, `config.py`, `service.py`, `scdash.py`,
  their tests, `STATE.md`), then the page side (`index.html`, `style.css`, `app.js`, the page
  tests, the captures, the other docs). The page side needs only what the service side leaves:
  `/theme.css` and `service.theme`.
- **Files owned:** those of the table above, and the test files it names.
- **Not to touch:** `tools/regen_cards.py` and `web/rig/` (the diagrams stay as they are),
  `design/avionics/` (the record of the user's choice), `BUILD-HISTORY.md` (the lead's), the settings
  design's files, `MOZA.xml`.
- **The fallback, if the context runs short:** stop at the line between the two sides. After the
  service side the suite passes, `/theme.css` and `service.theme` exist, and the page is
  untouched and looks as it does today: a clean boundary. The handoff note says so, and a second
  Worker builds the page side from this same file.
- **The report:** what was built, against each row of the table; the suite's result; where the
  sheets are; anything in this file that turned out wrong.

## Stage B: overtaken by the settings design

This file used to plan a second stage: the same setting as a field at the foot of the desk
panel, with a `POST /api/theme` that wrote `theme.base` into `data/config.json`. It was waiting
for the user's yes. On 2026-11-28 at about 11:03 AM the user asked for something else: "id like
a small gear icon for a settings pop up modal", holding the base color, the orientation and
light / dark / system. That pop-up has its own design, `dashboard/design/settings/SETTINGS.md`,
which takes over everything stage B was: where the color is typed, the endpoint, and the rules
for the service's one write to `config.json`. **Nothing of stage B is built from this file.**

What that design can rely on from this one:

- `theme.parse_base` for what a base may be, and the canonical text `"r,g,b"`;
- `theme.base` in `data/config.json` as the one store;
- the live look, which sees the service's own write of the file like any other change (that
  design decides whether a write records the signature itself). **But not every write:** the
  build's review measured that two writes of the same size less than about 1 ms apart can share
  one signature on this PC (242 of 300 back-to-back rewrites; none with 1 ms or more between
  them), so a change written that soon after a look's read is not seen until the file changes
  again. By hand that cannot happen; the pop-up's own write must not rely on the look to see it;
- `/theme.css` and `service.theme.rev` as the only way colors reach the page;
- "Room for a light look", next.

## Room for a light look

The user said yes to Light / Dark / System in the pop-up's first version (2026-11-28, about
12:05 PM). The light look itself belongs to the settings design. This file only keeps the door
open, and the review checked what that takes:

- **What carries over unchanged:** the token names (they name roles, not colors), the derivation
  in the service, `theme.base`, `/theme.css`, and the diagram's mask. The mask is what makes a
  light look possible at all: the diagrams' own ink is 1.19:1 on white.
- **A second look is an addition:** a second `Look` record in `theme.py`, handed to
  `derive(base, look)`, and a second block in `/theme.css`. For "System" that block sits inside
  `@media (prefers-color-scheme: light)`, and the browser applies it by itself, because nothing
  is set inline on `<html>` ("How it reaches the page").
- **The fixed colors are fixed against the base, not for ever.** On white the status colors are
  1.77 (green), 1.80 (amber) and 2.37 (red) to 1: as they are, they cannot be text or line work
  on a light ground. So every fixed color is a token ("What the base does not move"), and a look
  can give each its own value without a selector being touched.
- **Left to that design:** the light table and its numbers; what the status colors become on a
  light ground, given the user's words "while keeping our existing alert colors the same across
  the themes"; the two shadows; the pale rule's direction (on a dark ground a pale accent is a
  lighter one); and `_check` in `config.py`, which refuses a whole settings group when one of its
  keys is bad, so a bad `base` would reset a mode stored beside it.

## Tests that must exist (stage A)

Each is written so that it can fail. Where a recipe is given, it is because the plain version of
the test could not (the review found five such).

`tests/test_theme.py` (pure, no browser, under 10 s):

- `parse_base`: every row of the accepted table and every refused case named above; and it
  never raises, whatever it is handed (bytes, nested lists, `NaN`, a million characters).
- `derive`: the vector table, exactly; the equalities listed under it; the same input twice gives
  the same output; `derive(base)` equals `derive(base, theme.DARK)`.
- `sheet`: the revisions of the vector table and the whole sheet given for `0,0,255`; a revision
  is `r` and 12 hex digits; the same tokens give the same revision, other tokens another.
- A sweep (bases from the HSV wheel at full value: every 2 degrees at saturations 1, 0.5, 0.2,
  0.09, plus black, white, gray; 720 bases took 3.9 s in the review): every token is `#RRGGBB`;
  each pair of "The numbers, checked" is at or above its last column; the accent's distance from
  each status color is at or above its floor; no body token's luminance is more than 6 % from
  its figure; exactly the 13 names come back, and no fixed token among them.
- `theme.DARK.status` equals the three status tokens of `web/style.css`.

`tests/test_page_static.py`:

- The 13 derived tokens in `style.css` equal `theme.derive((0, 0, 255))["tokens"]`.
- Every fixed token of "What the base does not move" is in the `:root` block with its value.
- Outside the `:root` block the stylesheet holds no color literal but the two shadows.
- `style.css` does not set `--theme-rev`.
- `app.js` holds no token name: no string with `--c-` in it.
- Every `setAttribute("href", ...)` in `app.js` is the icon's (`"#i-" + name`) or the theme
  link's (`"/theme.css?v=" + rev`), and the pattern `^r[0-9a-f]{12}$` is in the file.
- `app.js` holds `url(` in exactly one string, `'url("/rig/'`, and what is joined to it is
  `p.image`; `RIG_IMAGE.test(` is still there. (The existing check of every `.src =` has
  nothing left to look at once the `<img>` is gone, so without this one the diagram's address
  would be checked by nothing.)

Settings and service (`test_service.py` or `test_wiring.py`, a temporary data folder as always):

- `load_settings`: each accepted form gives the canonical text; a refused one gives the default
  and a note; a file with a UTF-8 byte-order mark is read; a file of 1 MB and one byte, and one
  nested 100,000 deep, give the defaults with a note and raise nothing.
- `/theme.css`: refused for a cross-site `Sec-Fetch-Site` as every route is; its content type
  and `no-store`; its body equals `theme.sheet()` of the instance's tokens; its `--theme-rev`
  equals `service.theme.rev` of `/api/state`; the same answer with `?v=anything`.
- Live: write `config.json` with a new base while an instance runs, and the next message
  carries it, with the log line. Then each row of the table in "How a change takes effect":
  never there (default, nothing logged), gone (default, logged once), refused (default and
  note), absent (default), too large and nested too deep (kept, and the loop still turns).
- Held, then let go: with the file holding a new base and held open without sharing, the old
  base stays; when the hold ends and nothing else touches the file, the new base arrives. (With
  the signature recorded before the read, this one fails.)
- `--base`: used by `run`; used by `start` (the background instance's `/api/state` carries it);
  the file is ignored for that run; a bad flag is a usage error; `status` says `flag`.

Browser (`test_page_browser.py`, `test_page_rig.py`; a scene's base is set with
`Scene(settings={"theme": {"base": ...}})`):

- The stylesheet alone: with base `0,255,0`, and the page opened with a `before` script that
  drops every state from the start (the tests' `HUSH`, with `hush = "state"`), the computed
  `--c-accent` of `<html>` is green's, its computed `--theme-rev` equals `/api/state`'s, and
  `<html>` has no inline property. (Without the script the first message arrives at once, and a
  later swap would hide a `/theme.css` that the link in `index.html` never loaded.)
- A change with no reload: after `config.json` changes under a running instance, the computed
  `--c-accent` changes, a marker put on `window` before the change is still there, exactly one
  theme link is left, and its address carries the new revision.
- A swap that fails: with requests for `/theme.css?v=` blocked in the browser
  (`Network.setBlockedURLs`), a change leaves the old colors and one theme link; unblocked, the
  new colors arrive within 10 s without a new message.
- A revision that is not one: a state whose `service.theme.rev` is `x"><` or `../app.js`, handed
  to the page's listener by a `before` wrapper that rewrites the message, adds no link.
- The fixed colors: under base `255,0,0` the computed value of every fixed token equals the
  stylesheet's, and the 13 derived ones equal `theme.derive((255, 0, 0))["tokens"]`.
- The diagram: the masked box has a mask image and the size of the art; the PNG is requested
  only once the reference page is drawn, and the request is answered 200; in a capture, the box
  is lit where the PNG is (the review's `probe_mask.py` compares it with the `<img>`: at most 2
  of 255 apart in any channel).
- A masked box with nothing to draw: one whose `--art` names a file that is not served, and one
  with no `--art`, each paint no pixel.
- The existing page tests pass unchanged. They, not a look at a capture, say that the theme
  moved no layout.

## Done when

1. The suite passes, with the tests above in it and the existing page tests unchanged.
2. `python dashboard/scdash.py status` prints the `Theme` line.
3. With an instance running on a temporary folder and a stand-in game process: changing
   `theme.base` in its `config.json` recolors the open page within a second or two, with no
   restart and no reload. Without a game process it takes one loop turn, about 10 s. That is
   the design, not a fault to mend with a new wake-up.
4. The Worker has captured the real page (not the mockup) at bases `0,0,255`, `0,255,0`,
   `255,0,0` and `255,255,255`: Mining, Now, the rig reference with the Salvage filter and the
   failed preflight, in landscape and in portrait with the terminal region off, and Mining again
   with it on, both ways up. That is 40 captures, put on ten contact sheets of four bases each,
   and the Worker has looked at every sheet. They are judged for color:
   - landscape beside the mockup's `data/design/theme/shots/<screen>_<base>.png`;
   - portrait and the terminal region beside the review's sheets
     (`dashboard/data/design/theme/review-portrait/sheet_*.png`: the page of `main` with the tokens put on
     by script). The mockup has neither.

   Geometry is not judged by eye: item 1's page tests do that.
5. Not part of done, and only the user can report it: how it looks on the side monitor beside
   the lit rig.

## How to attack it

- Feed `parse_base` and the live read hostile values: very long text, nested lists, `NaN`,
  numbers as text with signs, a 100 MB `config.json`, a `config.json` that is a folder or a link.
- Look for a base where a contrast or a distance floor fails: the sweeps are thousands of
  colors, not every color. Try low saturations just over 0.08 and hues at the edges of the pale
  rule.
- Check that nothing a message holds can reach a color or an address: it carries a revision and
  no tokens, and a revision that is not `r` and 12 hex digits must add no link.
- Kill the service's read of `config.json` halfway (hold the file open without sharing) and see
  that the page keeps its colors. Then let go without touching the file, and see the new color
  arrive.
- Fail the stylesheet: block `/theme.css` when the page loads, and again at a change. The page
  must look like the default, then heal by itself.
- Look at the failed-preflight screen and a red alert on a red base and on a green base. They
  must look as they do on blue.
- Measure the idle cost before and after (BUILD-HISTORY §9): one more `stat` on a turn that already runs.

## The user's decisions

| Question | Recommendation, first | What each option costs | Answer |
| --- | --- | --- | --- |
| The same setting on the desk panel, as a second step (stage B)? | **Yes.** Typing a color and seeing the page change is how the setting is used in MOZA Cockpit. | Yes: the service writes one key of `config.json`, which it only reads today; a panel part to design and capture. No: the color is changed in the file, by hand or by asking Claude; nothing else changes. | **Answered another way, 2026-11-28 at about 11:03 AM:** the color is set on the page, in "a small gear icon for a settings pop up modal", not on the desk panel. That pop-up's design is `dashboard/design/settings/SETTINGS.md` ("Stage B: overtaken"). |
| On a rig near a status color (green, red, orange, yellow), what is the accent? | **The rig's own hue, pale** (this design). The page stays one color family, and the accent cannot be read as a status. | Pale: on red, orange and yellow rigs the accent is close to the text color and emphasis is weaker. The other way, a strong accent in the look's cyan on those rigs: emphasis as strong as on blue, but a red or green page with cyan highlights, two colors where the request was for one. | **the recommendation stands, with the ring on the diagram's changed numbers (the user, 2026-11-28 about 2:15 PM, SETTINGS.md question 5)** |
| On a red, orange or pink rig an alarm is no longer told by its ground, only by its border, mark, word, hatching and red band ("A second price"). Accept that? | **Yes, accept it,** as the price of a page that takes the rig's color. The alarm's other signs are all still there in the captures, and a blue or a green rig is not affected. | Accept: nothing more to build; on those rigs a red alert's fill and the failed-preflight screen's flat grounds look like ordinary panes. The other way, grayer grounds on those rigs (the body's chroma lowered until a raised pane is 0.03 from the red alert's fill): the alarm's ground shows again, but a red rig's panes come out nearly gray, with the rig's color left in the lines, the text and the accent; it changes the derivation and every vector of such a base, and is not designed. | **accepted by the user, 2026-11-28 about 7:50 PM** |

Decided by the design session and the review, open to change:

| Decision | Why |
| --- | --- |
| The default is `0,0,255`, so the look as chosen on 2026-11-27 (ink-blue ground, cyan accent) is no longer the default: its cyan gives way to the rig's blue. The ground barely changes. **Confirmed by the user on 2026-12-02** (`dashboard/DECISIONS.md` ST-1). | It is what the request asks for. No base gives the old pair exactly (they are two hues); a base with no color keeps the cyan on a gray ground. |
| Brightness of the base is ignored. | It is an LED's brightness, not a color. A dim LED is still a blue rig. |
| A base with no color keeps the look's cyan accent. | With a white accent, the highlighted buttons of the rig reference and every "now" mark would differ from text only by a little brightness. |
| The values are computed in the service, not in the page and not in CSS. | One implementation that the unit tests can sweep. A browser clips an out-of-range `oklch()` color in its own way, which would move luminance. |
| The stylesheet is the only carrier: `/theme.css` for the first paint and for every change, the message naming only its revision. (Changed in the review: the first design sent the tokens in the message.) | No flash of the default on a page opened with another base; no reload when the base changes; a look the browser chooses can be a rule in the sheet; one path to test. |
| Every fixed color is a token, the failed-preflight screen's five included. | A light look can give each its own value without a selector being touched twice. |
| The look's constants are one record in `theme.py`. | A second look is an addition, and the vectors do not move. |
| One reader of `config.json` for the start and the live look, which also reads a file with a byte-order mark. | One file never means two things. It changes the start for the other settings too, in the user's favor: such a file gave every setting its default before. |

## Considered and turned down

- **Using the LED color itself as the accent.** `0,0,255` on the ground is 2.3:1. Unreadable.
- **Fixed lightness in HSL or OKLCH for every hue.** Equal lightness is not equal luminance:
  yellow and blue at the same lightness differ several times over in contrast. Luminance is what
  the contrast rule is written in, so the tokens are defined by it.
- **Turning the accent's hue away from a status color** (a red rig gets a magenta accent, a green
  rig a cyan one). The accent stays strong, but the page no longer shows the rig's color where it
  shows most. Kept as the second option of the user's question above.
- **A neutral white accent near a status color.** Then nothing but brightness separates an
  accented number from a plain one.
- **Moving the status colors away from the base instead.** They are the fixed points of the
  design (BUILD-HISTORY §11).
- **A second, deeper "lamp" tone for bars and lit meter cells**, closer to the LED. It needs a
  new token and a dozen selectors re-pointed, for a gain the blue captures did not show a need
  for.
- **Deriving in CSS with `oklch()` and relative colors.** No test can sweep it without a
  browser, and out-of-range colors are clipped, not fitted.
- **Reloading the page on a change.** It would drop the open desk panel and the rig reference's
  place.
- **The tokens in every message, set on `<html>` from script** (this file's first design for a
  change while the page is open). Inline properties beat every stylesheet rule, so a look chosen
  by the browser's color scheme could not be CSS; the page needed the list of token names and a
  check of every value; and the first paint was a second path, which the first message hid from
  its own test.
- **A second store for the setting** (the `user` block of `state.json`). Two places for one
  setting, and a rule for which wins. Where the setting is written from the page is now the
  settings design's question; this file's answer stands: `theme.base` in `config.json`.

## Not part of this, worth knowing

- The taskbar icon (`scdash.ico`) is a file: it keeps its ink blue and cyan.
- The tracked mockup of the look (`../avionics/`) stays as the user chose it. It is the record of
  that choice, not the page.
- A suggestion, not designed here: give the rig reference's highlighted numbers a cue that is
  not a color (a thin ring), so the highlight is as clear on a red or yellow rig as on a blue
  one, and for anyone who does not see the hue. It would change the section in every base, so
  it is the user's call.

## Review of 2026-11-28 (T017)

A second Architect attacked this file before the build, and the lead accepted every finding.

**What held:** the diagram's mask through the real request guard (the one thing the first
design marked as not verified); every vector; the contrast and distance floors over 10,082
bases and 8,340 hues; `parse_base` against 70 hostile values; the page in portrait with the
terminal region on and off. Both PowerShells (7.7 and 5.1) pass `--base 0,0,255` unquoted as one
argument.

**What changed,** one line per finding:

| # | Finding | Applied in |
| --- | --- | --- |
| 1 | The live read could lose a change made while the file was held: nothing said when the file's signature is recorded. | "How a change takes effect": the signature rule and the table's last column. "Tests": held, then let go. |
| 2 | No reader was specified. Today's raises on deep nesting and refuses a file with a byte-order mark. | "How a change takes effect": one reader, and the look never raises. File table, `config.py`. "Tests". |
| 3 | Five checks could not fail: the first paint's test, the check of image addresses, "a name twice", the 18-pixel tests under another base, and "match the mockup" in portrait. | "Tests": the stylesheet alone, the `url(` check, a revision that is not one, the fixed colors, a masked box with nothing to draw. "Done when" 4. |
| 4 | `start --base` was dropped on the way to the background instance. | "How a change takes effect". File table, `scdash.py`. "Tests". |
| 5 | A masked box with no `--art` is a solid rectangle. | "The rig reference". File table, `style.css` (3) and `app.js` (2). "Easy to break". "Tests". |
| 6 | On a red, orange or pink rig the alarm's fills come close to the page's grounds. | "What the base does not move": a second price. "The user's decisions": the third row, open. |
| 7 | Six service details were left to guess. | "How a change takes effect": the send (`self._dirty`), `status`'s `from`, the other-key log line, the file that was never there, the replay. "How it reaches the page": `guarded`. |
| 8 | The worst cases, the cost of a derivation and "most cyans" were off. No floor was broken. | "The numbers, checked". "The accent". "How a change takes effect". |
| 9 | "Within a second or two" holds only with a game process. | "How a change takes effect". "Done when" 3. "Easy to break". |
| 10 | Stage B and "not a light theme" were overtaken by the settings pop-up. | "Where it stands". "What it is for, and what it is not". "Stage B: overtaken". "The user's decisions": the first row. |
| 11 | Whether one Worker context is enough: it is, on a 1M window. | "Building it": one stage, with the split as the fallback. |
| Light look | Tokens set inline on `<html>` would have defeated a look the browser chooses. | "How it reaches the page": the stylesheet is the only carrier. "What the base does not move": every fixed color a token. The reference module: one `Look` record, and `sheet()`. "Room for a light look". |

**Not proven by the review:** the swap of the stylesheet link end to end (`/theme.css` does not
exist yet; its parts were run); anything on the side monitor; all 16.7 million bases (about
ten thousand were run).
