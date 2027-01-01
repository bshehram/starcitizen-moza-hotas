# `deck/` — working notes for Claude

Two pages of our own, PIPS (power) and CAM (camera), in the StarDeck profile of the user's Stream Deck + XL, and the
plugin their keys belong to. The user's page is [`README.md`](README.md). Asked for and chosen by the user on 2027-01-01
(the CAM page with the zoom on dial 5, pips on keys and dials, a plugin of our own, key look A); plan T1249, git-ignored:
`.claude/scbot/notes/T1249/PLAN.md` (the grids in its section 5, what only a press can prove in section 9).

**Where it stands (2027-01-01):** built, reviewed (T1254) and **installed on the user's deck at 11:55 AM**: after the app's start the
profile still held every cell as written (`check` exit 0, 11 pages), and the app's log has the plugin connected and ready **[seen]**.
**Not pressed yet,** on the deck or in the game. What is open is at the end.

## Rules

- **The MOZA rig is primary, the deck secondary** (the user, root [`../CLAUDE.md`](../CLAUDE.md)); nothing moves off the rig for it, and
  `MOZA.xml` is not touched.
- **Ask the user before every `apply`, `undo`, `remove` or plugin install on the real deck:** the Stream Deck app has to be closed and
  started again, with the game closed. The app has no quit switch: it was asked to close through Windows' Restart Manager
  (`.claude/scbot/notes/T1249/sd_quit.py`), and started again through Explorer with `--runinbk`, as at sign-in.
- **Never StarDeck's own folder, its settings or the user's other profiles.** A clash with a StarDeck key is fixed on the rig's side
  (the LAMP story, `../reference/ISSUES.md` item 42).
- **No picture of CIG's here.** StarDeck's cells are copied from the user's own profile at apply time and never stored in
  the repo; the pictures in `plugin/sdPlugin/imgs/` and `imgs/` are ours, drawn by task T1251 (sources and `make.py` in
  `dashboard/data/design/deck/`, git-ignored; `stardeck/` in there is CIG's art and stays unpublished).
- **The repo is public:** the profile holds the deck's device id. No output, test or file here may; backups go to `deck/data/`
  (git-ignored). No `.xml` file under `deck/`.

## `layout.py` and `layout.json`

`python deck/layout.py check | apply | undo | remove`; exit 0 matches or done, 10 `check` found something to write, 2 refused and
nothing written, 1 failed. `--profiles-dir` with `--plugins-dir` works on a copy of the app's folders.

- **A cell is one of three:** `stroke` (our plugin, its settings as written), `copy` (one of the user's own StarDeck cells, as it is
  then, with `set` for changed fields and `no_press` to drop its press), `goto` (the app's own "Go to Page",
  with a 144 x 144 PNG from `imgs/`). A new cell is data only.
- **Why `goto` and not StarDeck's tab:** StarDeck 1.0.0's `page-nav` opens no page past its nine; 10 and 11 land on Scanning
  **[seen, CIG's deckview]**. `com.elgato.streamdeck.page.goto` counts from 1 **[seen, Elgato's packaged Galleon
  profile]**; the number is worked out at apply time. StarDeck 1.1.0 (a beta on 2026-12-28, skipped by the user) opens added
  pages: when it is stable, check that both pages still work.
- **Requirements L-R1 to L-R8** (plan section 6), each with a test of its name. `apply` builds the changed profile as a whole
  beside the old one, checks it, then swaps the folders with two renames. A run killed between the two leaves the
  profile missing until `undo`.
- **`remove` takes out everything of ours** and nothing else: the two pages, and by their ids every cell this tool ever wrote, one
  an older layout named or the user moved included. It refuses when someone else's key sits on our pages. This is the way out;
  `undo` is one step back, so after a second `apply` it gives back a profile that still has our pages.
- **`undo` takes the newest backup** (passing over one with a damaged record, by name) and keeps the profile it replaces in `deck/data/undone/`. An older one is copied by hand.
- **A cell taken out of `layout.json`** stays on the deck until it is cleared in the app or by `remove`; `check` names it. One of our keys
  dragged to another place by hand is written again in its old place by the next `apply`, and then stands twice.
- Tests: `python deck/test_layout.py` (47, about 15 s, on `fixture/`, an invented profile).

## `plugin/`: SC Keys

One action, `com.scmoza.sckeys.stroke`, in Rust. It sends scan codes through `SendInput` (for the numpad
digits, arrows, PgUp and PgDn the virtual key with its scan code, so that NumLock does not matter), because StarDeck's own shortcut keys cannot hold F4 and CIG's list of actions to trigger by name has no camera or pip action. Requirements K-R1 to
K-R12 (plan section 4.2), each with a test of its name.

- **What it must never do:** have F4 and an Alt key down together (Alt + F4 closes the game), the user's own keys
  counted; leave a key down; press a key while another window is in front. Before every key-down it looks at all three, and while
  F4 or Alt is held it looks at the user's own keys every 20 ms.
- **Two limits it cannot lift:** the user's own F4 pressed while our Left Alt is down (350 ms on a pip "-", up to 30 s on MIN)
  reaches Windows as Alt + F4 before we can let go; and a run the app kills in the middle of a hold leaves the key down until the plugin's
  next start, which lets go of every key of its table that reads down, or until the user taps it.
- **The real sender is behind the cargo feature `real-keys`,** which only `package.py` turns on: a plain build or a test has no
  `SendInput` in it.
- **Settings are strict:** one unknown name refuses the whole cell, and the key shows Elgato's alert mark. The mark means
  that nothing was sent, or that a hold was ended early.
- **The modes:** `tap` (60 ms; `repeat_ms` while the deck key is held) and `through` (down as long as the deck key is, so the
  game's own tap and hold both work: a quick MAX is one pip). F4 stays down at least 350 ms, past the game's 0.25 s tap, so it
  does not cycle the camera; a dial's spin shares one hold. Limits: 10 s for a stroke with F4 and for repeats, 30 s for a
  `through` without F4 (MAX, MIN).
- **It shows no state, because it knows none:** the game sends no pip level. The on / off switches and lamps on PIPS are StarDeck's.
- **Only weapons, thrusters and shields can be moved.** Radar, life support, coolers and the rest have no action, no telemetry command
  and nothing in CIG's SDK **[game, CIG source, build 5.0.205.51942]**.
- Tests: `cargo test --locked --manifest-path deck/plugin/Cargo.toml` (45). `sckeys --dry --plan deck/layout.json` prints every key of
  the layout with its times and presses nothing. After a wanted change of the timing, `SCKEYS_WRITE=1` with `--test plan`
  writes the expected file again.
- Crates, from crates.io: `tungstenite`, `serde_json`, `windows-sys` (MIT or Apache-2.0), and what they bring. CIG's code was read,
  not copied.
- `python deck/plugin/package.py` builds the one program that can press keys (feature `real-keys`) into `plugin/dist/`; nothing
  built is committed. Cargo builds and tests only with the game closed.

## Open

What a first press has to show (plan section 9): that keys sent this way reach the game and a held F4 does not cycle the camera;
that "Go to Page" opens 10 and 11; that
StarDeck's tabs lead back; that numpad digits arrive as digits; that pips move and MAX holds. To look at on the deck: HOLD cut at the
key's top edge, the small text from the seat, the SHIP tab lit beside PIPS or CAM.
