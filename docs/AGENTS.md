# `docs/`: the pages that stand alone

Sections of the dashboard as one HTML file each, for a phone or a second screen, served by a web host from
`main`'s `/docs` as they are. Made by `python tools/pages.py build`; `check` writes nothing (exit 10 when a
build is due). The person's side is [`README.md`](README.md).

## Rules

- **Never edit a made file by hand:** `index.html`, `sw.js`, `<name>/index.html`,
  `<name>/manifest.webmanifest`, `.gitattributes`, `.nojekyll`. By hand here: `README.md` and this file. The
  two icons were drawn once.
- **Nothing else lies in this folder,** not even notes: `tools/test_pages.py` fails on any other file, and on a
  made file that is not current. This folder's notes are in `../tools/notes/pages.md`.
- **What is published is what is committed.** This file and the README answer on the web as plain text. So
  nothing goes in here that is not public: no price, no pay estimate, nothing of `dashboard/data/`, nothing
  personal.
- **No `.xml` here,** nor anywhere under the repo: the game lists every profile file it finds.
- **A build is due** after a change to a marked part of `dashboard/web/app.js` or `style.css`
  (`// [alone: <part>]` to `// [alone: end]`), to `dashboard/web/alone/`, to `tools/alone/`, to the default
  color (`scdash/theme.py`) or to a table a page shows. On a patch day `python tools/guide.py patch` runs it.
- **After a build:** `python tools/test_pages.py`, then
  `python -m unittest discover -s dashboard/tests -p "test_page_alone*.py"`, and commit `docs/` with the change.
- **A name from `app.js` used outside the marks stops the build,** and so does a word that sends or keeps
  something: fix the marks, not the check.

## Index

| Open | When |
| --- | --- |
| [../tools/notes/pages.md](../tools/notes/pages.md) | "Whose file is what": what each made file is made from, and how the two icons were drawn. "On the web alone": the manifest, the worker, how an open tab learns of a new version. "A new page": the one file a new section needs, and the rules of its layout (phone sizes, the bar, the foot) |
| the opening text of `tools/pages.py` | Every rule of the build, and what stops one |
