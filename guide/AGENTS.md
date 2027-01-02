# `guide/`: working notes

SC Guide: the game's knowledge base with the user's own record, as an app. `python tools/guide.py build`
compiles it, `check` says what is stale, `python tools/guide_window.py open` shows it. The person's page is
[`README.md`](README.md).

## Rules

- **`app/` is tracked, `data/` never is.** `guide/data/` holds tables made from CIG's files, community
  snapshots and the user's own record (`data/user/`): none of it goes into git, a README or a test.
- **Never edit `data/app/` by hand:** `build` writes it, after a change in `data/user/`.
- **A picture in `screenshots/` shows the installed game's own tables and nothing else:** never the user's
  record, a community layer, or a name or figure from a community site. Make them only with
  `screenshots/capture.py`, the game closed, then read each at full size.
- **The README's figures and the pictures' captions name their patch:** read them again after a big patch.

## Index

| Open | When |
| --- | --- |
| [notes/screenshots.md](notes/screenshots.md) | Before you take or replace a picture: the command, "Never in one" (word for word), the check by eye |
| `../tools/notes/guide_store.md` | Before you write the store, `data/user/` |
| `../tools/notes/guide_pipeline.md`, `guide_kb.md`, `guide_display.md` | The pipeline: game tables, compile, patch day, what the app shows |
| `../tools/notes/guide_app.md`, `guide_window.md` | The app's rules and tests; the window, the shortcuts, the icon |
