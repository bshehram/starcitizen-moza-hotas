# The window's key

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 4974-5076. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

**Security: nothing in this file is condensed or cut.** It states the properties the security tests hold, with the test that fails without each. Read it whole before you touch the code it names.

Sections:

- Who runs where (`windowkey.WindowKey`, `Server.check_guard`, `WindowKey.enter`, `ByteStream.end_readers`)
- Rules the code keeps, with the test that fails without each
- Learned on this PC
- Not proven here

## Stage 4b-C: the window's key (2026-11-29)

Only the dashboard's own window may reach the terminal. **[`STATE.md`](../STATE.md), "The
terminal", "The window's key", describes what a page must do to enter, each refusal and what the
key does not stop**; this section is how the code keeps it. Built in a worktree (T027) beside
settings S3, reviewed (T083: conformance, tests and mutations) and fixed the same day.

**Who runs where.**

- `Service._setup_terminal` ends with `_setup_window_key()`: a `windowkey.WindowKey` over the same
  `PrivateFiles` as the terminal. `Service.__init__` makes the window with the game (`GameWindow`)
  after the terminal, and gives it, through its constructor, `ticket=window_key.make_ticket`,
  `drop_ticket=window_key.drop_ticket` and `hold=terminal.busy`; in a replay all three are None
  (and, until stage S4-A, with the terminal off). (Until the fix round the window was made first and the two were set on it afterwards.)
- `_register` puts the four routes behind `WINDOW_CHANGE` and the stream behind `WINDOW_PRIVATE`,
  then `_register_window_key(srv)`: `enter` behind `CHANGE` (through `_terminal_route`: 503 at the
  stop, the body exact), `window_key.attach(srv, stream)` (window.json's hash to
  `srv.window_key_sha256`, before the server answers), `stream.admit = srv.window_ok`, and
  `srv.serve_xterm()`.
- `Server.check_guard` asks `window_ok(h)` right after the token, for a guard with `window`. It
  reads every `Cookie` header, splits on `;`, takes a pair's name before its first `=` (stripped)
  and counts the pairs named `scdash_term_<port>` (one with no `=` counts); exactly one, and the
  SHA-256 of its value equal to the hash (`hmac.compare_digest`). Any exception is a no.
- `WindowKey.enter` holds its lock from the read of a ticket to the key's issue: the service's own
  ticket first (memory), then `ticket.json`; a match is used up first, good or not (memory
  cleared, the file removed: a file that cannot be removed refuses the ticket); then the key and
  `_keep`: its hash into `window.json`, or, when that cannot be written, the old `window.json`
  removed (the key then lasts until the service stops); when that fails too, a 503 and no key, the
  old one staying in memory and on disk, so a replaced key never comes back after a restart (F3,
  the lead's decision: fail closed). Then `server.window_key_sha256` and `stream.end_readers()`.
  Lock order: the key's lock, then the stream's. `admit` runs under the stream's lock and takes
  none. A file whose time is a whole number too large for a float raises `OverflowError`, which
  `READ_FAULTS` holds since the fix round (F1: before, the service did not start, `enter` gave a
  500, and `open` showed its error box).
- `ByteStream.end_readers()` bumps `_ends`; a reader that attached before ends at its next turn
  with no last event, and `on_idle` is told as for a reader that went. `admit(handler)` is asked
  under the stream's lock at the attach, so a request let in with the old key a moment before an
  `enter` never becomes a reader. `StreamKey` proves the mechanism on a stream it wires itself;
  `NewKey.test_5b` proves that the service wires it (F2: the review's mutation M07, the wiring
  left out, passed every test before).
- `GameWindow._open_for_game_inner` remembers the ticket its function made, and when the command
  line started did not carry it (a launch that failed or was refused) hands it to `drop_ticket`,
  which forgets the service's own ticket if it is still the one in memory.
- `_open` (`scdash.py`) asks the instance's status once more before the opener: only with
  `terminal.enabled` true does it pass a ticket function (`windowkey.write_ticket` into
  `PrivateFiles(paths.data)`), and when the outcome is not "opened" it removes `ticket.json` if
  the file still holds its ticket.
- The page's nonce: `Server._file` fills `__SCDASH_STYLE_NONCE__` (index.html's meta line) with
  18 random bytes as base64 when `style_nonce` is set, and sends `page_csp(nonce)`; otherwise ""
  and `PAGE_CSP` as it is. The vendor files go through `_file` with `_plain` on `web/vendor`,
  `web/vendor/xterm` and the file, and a 1 MB bound (`MAX_VENDOR_FILE_BYTES`).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-29: each mutation
applied to a copy of `dashboard/` in the scratchpad and the tests run there; the runners and their
logs are in T027's notes, `mutations/` for the build and `fix1/` for the fix round; a control copy
with no change passed the same tests]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| Fail closed (rule 2) | a fault in `window_ok` is a yes; a doubled cookie is taken; no hash lets everything in; the guard's window check left out | `GuardAlone.test_a_fault_while_checking_is_a_refusal`; `GuardAlone.test_fails_closed`, `KeyOnTheRoutes.test_7`; `GuardAlone.test_fails_closed`, `KeyOnTheRoutes.test_1`; `KeyOnTheRoutes.test_1` |
| Constant time | `==` for `hmac.compare_digest` in `window_ok`, or for the service's own ticket (the same answers: only the code can show it) | `GuardAlone.test_every_hash_is_compared_in_constant_time` (a static check) |
| The key in three places only (rule 3) | `window.json` also holds the key; the key logged | `KeyStaysPut` (both) |
| The ticket handed over once (rule 4) | `res["cmd"]` holds the fragment; the address with the ticket is said | `OpenerTicket` (1; 3), `TicketThroughOpen.test_with_the_terminal_on_...` |
| Only the private folder (rule 6) | the key's files in `data/` | `NewKey.test_6b_only_the_private_folder_counts_never_data` |
| A ticket only for a launch (rule 8) | the ticket asked for before the decision | `OpenerTicket.test_never_asked_for_without_a_launch` |
| The hold | the hold left out; a `hold()` that raises counts as free; 6000 s between looks | `Hold` (3), `HeldWithTheGame`; `Hold.test_a_hold_that_raises_holds_and_is_logged_once`; `Hold.test_a_held_close_is_looked_at_again_60_s_later` |
| The window's three functions | `ticket`, `hold` or `drop_ticket` not passed to the constructor | `TicketWithTheGame` |
| One wins | no lock from the read to the use (with a slow remove) | `Enter.test_4_twenty_posts_of_one_ticket_at_once_one_wins` |
| Used up | the service's ticket not cleared; `ticket.json` not removed; one that cannot be removed counts as used | `WindowKeyAlone`, `TicketWithTheGame`; `Enter.test_2`, `TicketThroughOpen`; `WindowKeyAlone.test_a_ticket_file_that_cannot_be_removed_is_refused` |
| A failed launch's ticket dropped | not dropped; dropped also when the launch carried it; `drop_ticket` drops whatever is in memory | `OwnTicketOfAFailedLaunch`, `TicketWithTheGame.test_a_launch_that_fails_...`; `OwnTicketOfAFailedLaunch.test_a_launch_that_starts_keeps_its_ticket`; `WindowKeyAlone.test_drop_ticket_...` |
| 120 s, five in a row | no age check; no drop | `Enter.test_2b`, `WindowKeyAlone`; `Enter.test_2c` |
| A file that cannot be read is no key, never a fault (F1) | `OverflowError` not in `READ_FAULTS` | `Enter.test_2d` (a 500), `NewKey.test_6c` (the service does not start), `WindowKeyAlone.test_a_time_too_large_for_a_float_is_no_record` |
| A new key ends the old reader | no `end_readers()`; the stream's second look left out; the service not wiring it (F2); an ended reader sent `taken` | `NewKey.test_5`; `StreamKey` (2); `NewKey.test_5b` (also with its equality line taken out); `StreamKey.test_end_readers_...` |
| A replaced key never comes back (F3) | a failed write keeps the old `window.json` (the build's code); neither written nor removed still gives the key; the refusal a 403; the refusal said at every `enter` | `WindowKeyAlone` (the two F3 tests), `NewKey.test_6d`; `WindowKeyAlone.test_..._neither_written_nor_removed_...`, `NewKey.test_6d`; the same two; `WindowKeyAlone.test_..._neither_written_nor_removed_...` |
| A restart keeps the key | `window.json` not read at the start | `NewKey.test_6_...` |
| `enter` is a change | a ticket taken from the address; no origin check | `Enter.test_3` (both) |
| The nonce | none; one nonce for every page | `Nonce.test_14` (both) |
| The vendor files' rule | `isfile` in place of `_plain` | `VendorFiles.test_15_each_is_served_...` |
| Off means today (rule 9) | the vendor files and the nonce with the terminal off | `OffAndReplay` (2) |
| `open` | a ticket with the terminal off; the ticket of a failed launch left | `TicketThroughOpen` (one each) |

The build: 30 mutations, 30 caught. The review's own run: 46, 42 caught (its survivors M07, M08
and M33 are caught since the fix round; M35, the game coming back in a race no test drives, is
right in the code and was left). The fix round: 16, 16 caught.

**Learned on this PC** (2026-11-29) [seen]:

- The local name `cut` was already the kept-output flag inside `ByteStream.serve` (`head, pieces,
  cut = self._kept()`): a counter of the same name ended every reader at its first `reset`.
  Named `_ends` / `ends`.
- `OSError(13, ...)` is a `PermissionError` by its errno; a test that wants the kind named must
  raise something that keeps its name.
- Headless Edge stores the cookie as `httpOnly` true, `secure` false, `sameSite` "Strict",
  `session` true, path `/api/terminal`, and `document.cookie` at `/` shows nothing of it
  (`InTheBrowser`, `Storage.getCookies`).
- `json.loads` takes a whole number of any length up to Python's 4,300 digits, and
  `math.isfinite` raises `OverflowError` on one past a float's range (F1).

**Not proven here:** the real window opened from the real shortcut with its ticket, and a real
window kept open by a busy terminal after the game exits (both show a window: the lead does them
with the user, with the game closed); the page's own part of the trade, and what its terminal
region shows for each refusal (stage D).
