# `deck/plugin/`: SC Keys

What the plugin must never do, its two limits, its modes, its settings, its tests and its package.

Moved word for word out of the always-loaded notes of `deck/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `deck/`; only the targets of relative links were rewritten for this folder.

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
