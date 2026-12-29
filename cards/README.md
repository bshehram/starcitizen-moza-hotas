# The printable cards: what every button does

One card for the grip and the base, one for the throttle: MOZA's drawing with its button numbers on the
left, what each button does in [my profile](../README.md#the-binding-profile) on the right. I print them
and keep them next to the rig. The [video of the bindings](https://www.youtube.com/watch?v=Z76Kw1O0cKo) (2:58) shows them in use.

| MHG grip and AB6 base | MTQ throttle |
| --- | --- |
| [![Card of the MHG grip and AB6 base: each button's number and job](MOZA_MHG_AB6_ref.png)](MOZA_MHG_AB6_ref.png) | [![Card of the MTQ throttle: each button's number and job](MOZA_MTQ_ref.png)](MOZA_MTQ_ref.png) |

## Printing

Open a card, save the picture and print it in **landscape**, at **"Fit to page"**. It has the shape of a
US Letter sheet (11 x 8.5 inches) and fills it; on A4 it leaves a narrow margin.

**Mine:**, **Salv:** and **Msl:** mark what the same button does in mining, salvage and missile
mode. What I have flown and what I haven't is on [the profile's page](../reference/README.md#what-is-flown-and-what-is-not).

## Files

| File | What it is |
| --- | --- |
| `MOZA_MHG_AB6_ref.png` | **`js1` card (raster).** MHG grip (1–29) **+** AB6 base (49–62) combined, plus the stick axes, with the grip-front / grip-side / base sub-views stacked beside the lookup table. This is the one to print. |
| `MOZA_MHG_AB6_ref.svg` | **`js1` card (editable source).** Self-contained vector source for the PNG above — each recolored sub-view is embedded as a base64 PNG, so there are no sidecar files. The PNG is rasterized from this at 2× (≈330 DPI) by headless Chrome/Edge. |
| `MOZA_MTQ_ref.png` | **`js2` card (raster).** MTQ throttle panel (1–65) plus axes, with the Right Module / Left Module / throttle-panel sub-views stacked beside the lookup table. |
| `MOZA_MTQ_ref.svg` | **`js2` card (editable source).** Self-contained vector source for the MTQ PNG, same build pipeline as above. |

## What each card stacks

| Card | Device | Top band (two views side by side) | Bottom band (one big view) |
| --- | --- | --- | --- |
| `MOZA_MHG_AB6_ref` | `js1` — grip 1–29 + base 49–62 + stick axes | MHG grip front · MHG grip side | AB6 base |
| `MOZA_MTQ_ref` | `js2` — throttle 1–65 + axes | Right Module · Left Module | Throttle panel |

## Editing and drawing them again

- **Don't hand-edit the PNGs.** Re-run the card generator (see [`../tools/`](../tools/README.md))
  and it overwrites all four files in this folder.
- The **button numbers and leader lines come from the manufacturer art** in
  [`../diagrams/`](../diagrams/README.md) and are never placed by hand — the generator only
  recolors and crops that art.
- The **function text** lives in binding tables inside the generator script, **not** here and
  **not** auto-derived from [`../MOZA.xml`](../MOZA.xml). The XML is the source of truth; the card
  tables are a view of it kept by hand, so a changed binding means a change in both. Details in
  [`../tools/`](../tools/README.md).
