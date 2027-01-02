# `pages.py`, `alone/` and `docs/`: the pages that stand alone

The builder's entry, then the detail that was in the notes of `docs/` (that folder is published as it is, so its notes live here).

Moved word for word out of the always-loaded notes of `docs/` and `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `docs/` and `tools/`; only the targets of relative links were rewritten for this folder.

## `pages.py` makes the pages that stand alone

- **`pages.py` makes the pages that stand alone** (plan T1160, since 2026-12-25): one section of the dashboard as one HTML
  file, `docs/<name>/index.html`, cut from `dashboard/web/app.js` and `style.css` between comment marks (`// [alone: <part>]`,
  `// [alone: end]`), and beside them the front page, a manifest each and the worker for a day without a network
  ([`../docs/AGENTS.md`](../../docs/AGENTS.md)). `python tools/pages.py build` after any change to a marked part, to
  `dashboard/web/alone/`, to `alone/` or to a table a page shows, and commit `docs/`; `check` writes nothing (exit 10 when it
  would change). A build stops at a name used from outside the marks and at a word that sends or keeps something.
  **A section is one file in `alone/`** (`alone/daylight.py`): its words, the marks it takes and its `data`. The file's
  opening text and `docs/AGENTS.md`, *A new page*, have the rest. Tests: `python tools/test_pages.py` and
  `test_pages_<name>.py`, no browser; in one, `python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`,
  which also fail when a style rule that dresses the section stands outside the marks.

## The rules of `docs/`, as its notes had them

Working notes for whoever edits this folder. The human's side is [`README.md`](../../docs/README.md); the tool's opening text
(`tools/pages.py`) has every rule, and what stops a build.

**Made by `python tools/pages.py build`, never by hand:** `index.html`, `sw.js`, `<name>/index.html`,
`<name>/manifest.webmanifest`, `.gitattributes`, `.nojekyll`. By hand here: `README.md` and this file. The icons were drawn
once (below). `tools/test_pages.py` fails when one of the made files is not current, and when anything else lies in this folder.

**No `.xml` here,** nor anywhere under the repo: the game lists every profile file it finds (root `AGENTS.md`, *Folder layout*).

**A build is due** after a change to a marked part of `dashboard/web/app.js` or `style.css` (`// [alone: <part>]` to
`// [alone: end]`), to `dashboard/web/alone/`, to `tools/alone/`, to the default color (`scdash/theme.py`) or to a table a page
shows. On a patch day `python tools/guide.py patch` runs it. Then `python tools/test_pages.py`,
`python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`, and commit `docs/` with the change.

**What is published is what is committed.** The folder is plain files for a web host that serves `main`'s `/docs` as they are
(`.nojekyll`); this file and the README answer there as plain text at an address nothing links to. So nothing goes in here that
is not public.

## Whose file is what

| File | Made from |
| --- | --- |
| `<name>/index.html` | `dashboard/web/alone/`: `page.html`, `host.js`, `alone.css`, then the section's `<name>.js` and `<name>.css`; the marked parts of `app.js` and `style.css`; the data and the words of `tools/alone/<name>.py` |
| `index.html` | `front.html`, `alone.css`, and each section's `NAME` and `LINE`. No script. It names the sections there are, and promises none |
| `<name>/manifest.webmanifest` | the section's `NAME` and `DESCRIPTION`: the page on a home screen. No `id` in it: `"./"` would be the root of the host, the same for all, and a second page would replace the first |
| `sw.js` | `sw.js`, with the hash of all pages together in it: a changed page is a changed worker, which is how an open tab learns of a new version |
| `icon-192.png`, `icon-512.png` | drawn once on 2026-12-25: the dashboard's daylight mark (a disc and eight rays, `i-sun` in `dashboard/web/index.html`) in the accent `#83ABFF` on the dark ground `#070A0F`, 64 % of the width, so that a phone may cut it to a circle |

## On the web alone

`host.js` looks at `location.protocol`: on `https:` it adds the manifest and the icon and asks for the worker; from disk and
from the dashboard's service nothing of it happens. The worker asks the network first, always, and shows its copy only when the
network fails. An open tab asks for the worker once an hour; when a new one took the page, the page loads itself anew once it is
hidden or nobody touched it for a minute, and comes back to the same address and the same scroll. The page itself can ask for
nothing (`connect-src` stays closed). An installed page starts without a `#...`, so the last one is kept in `localStorage` under
`sc-alone:<name>` and read then alone. The worker's store is `sc-alone-1`: other sites of the same owner share the host.

## A new page

One file, `tools/alone/<name>.py`: its name is the address (`/ores`), the folder, the class `v--ores`. Its fields: `ORDER` (on
the front page), `NAME`, `TITLE`, `DESCRIPTION`, `LINE` (the front page), `PARTS` (the marks it takes; `kit` first), `ICONS`, `OLD`
(what a newer build means for it), `NOTES`, `CREDITS`, and `data(ref, names)`: a dict with `"schema": 1` and `"build"`, out of
tracked files alone, the same bytes each time. With it: its marks in `app.js` and `style.css` when it takes over what the
dashboard draws, `dashboard/web/alone/<name>.js` (its own top names begin with its letters) and, when it needs rules of its own,
`<name>.css`; a row in `PAGES` of `dashboard/scdash/server.py`; its line in `README.md` here; its own tests,
`tools/test_pages_<name>.py` and `dashboard/tests/test_page_alone_<name>.py` (base class in `alone_page.py`). Every other test
goes over all pages by itself.

- The section fills `alone.root` and nothing else. What the frame gives it is the object `alone` in `host.js`: `layout`,
  `onLayout`, `bar`, `top`, `hands`, `copy`, `tick`, `address`, `page`; and `DATA`, `TIME`, `nowMs()`. It may not ask, send,
  keep, set a style attribute, or name another host in its script.
- Three layouts, the window decides, the limits are at the top of `alone.css`. The page itself scrolls, at every size.
- The bar stays at the top of a phone only as far as its parent reaches: give `alone.bar().node` a parent that holds the list
  too (`display: contents` on a side column does it).
- What a copy button says stands over what is right of it: leave it about 100 px there, or give `.copy__s` a `right` of its own.
- What is pressed on a phone is 44 px high, and no text there is under 14 px.
- From 1792 x 896 the foot stands fixed under a left column of 55rem. A section whose column is taller sets
  `body:not(.is-front) > .ft { position: static; width: auto; }`.
- A phone of 320 px in plain letters is 20em wide. The step for letters twice as large is `max-width: 19.99em`, in the frame and
  in a section.
- A name from `app.js` used outside the marks stops the build, with its file and line.
- No price, no pay estimate and nothing of `dashboard/data/` on a page.
