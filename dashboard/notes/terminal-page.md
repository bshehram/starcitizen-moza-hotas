# The terminal in the page

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 5077-5239. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

**Security: nothing in this file is condensed or cut.** It states the properties the security tests hold, with the test that fails without each. Read it whole before you touch the code it names.

Sections:

- The vendored files (xterm.js)
- Only with the terminal on, in live mode; the order at the start; what it does then
- Keys; the keyboard and the bar; the bar is one line; colors
- Learned on this PC; measured; the portrait figures
- The tests; the fix round of review T103; not proven here

## Stage 4b-D: the terminal in the page (2026-11-30)

The page's half of the Claude terminal: `web/app.js`'s block "the Claude terminal (stage 4b-D)"
(every function's name starts with `term`, its state is the object `tm`), the region's markup in
`web/index.html`, its rules and sixteen color tokens in `web/style.css` ("Claude terminal"; the
`--c-ansi-*` pairs in `:root`), and xterm.js in `web/vendor/xterm/`. What the service gives it is in
[`STATE.md`](../STATE.md), "The terminal", whose last part, "The page's side", says what the page does
with it.

**The vendored files.** `@xterm/xterm` 6.0.0's `lib/xterm.js`, `css/xterm.css` and `LICENSE`, and
`@xterm/addon-fit` 0.11.0's `lib/addon-fit.js` and `LICENSE` (as `LICENSE.addon-fit`), copied from the
npm registry's published archives (the URLs and the registry's integrity values are in
`THIRD_PARTY_NOTICES`) and never edited; `.gitattributes` (`* -text`) keeps git from touching their
bytes. `tests/test_vendor.py` checks each file's size and SHA-256 and the notice. A new version is a
new fetch into an empty scratch folder, a check of the archive against the registry's integrity, new
hashes in the test and the notice, and the page tests again. **A patch that adds these files, applied
with `git apply --index` where `core.autocrlf` is true** (this PC's Git sets it for the whole system),
puts the right blobs in the index but writes the files with CRLF: the patch's own `.gitattributes` is
not in effect yet while they are written [seen 2026-11-30 in a fresh clone: `xterm.js` 488,664 bytes,
the ids right]. A later `git add` would then store the CRLF bytes. After the apply, `git checkout --
dashboard/web/vendor/xterm` writes them again from the index, exact; check with `git ls-files -s
dashboard/web/vendor/xterm` and `test_vendor`. An export with `git checkout-index` is exact (it reads
the attributes from the index), and so is a checkout of a commit.

**Only with the terminal on, in live mode.** `data-terminal="on"` and `data-mode="live"` on `<html>`
(the server fills them). Off, the page loads its three files and nothing else and installs no
wrapper; its one terminal request is the ticket's: since stage S4-B a `#t=<ticket>` fragment is
taken off the address and, in live mode, posted to `enter` whether the terminal is on or off, so the
window keeps its key when the switch turns the terminal on ("Stage S4-B" below). In a replay with
`--terminal` the region says "No terminal in a replay." and loads nothing.

**The order at the start** (`termStart`, `termBoot`), before the state stream connects:
1. `termTakeTicket`: a `#t=<ticket>` fragment is taken and removed with `history.replaceState` at
   once; the ticket lives only in that call and the post to `/api/terminal/enter`. A 503 there ("the
   window's key could not be kept") makes a later 403 read as `keyless`, with its own words.
2. `termWrap`, once: `Document.prototype.createElement` gives a `<style>` the page's nonce (from
   `<meta name="scdash-style-nonce">`); `Element.prototype.setAttribute("style", v)` becomes
   `element.style.cssText = v`. Why: the policy has no `'unsafe-inline'`, and xterm.js makes three
   `<style>` elements and colors every 24-bit cell through a style attribute [seen in T020's spike].
   Nothing else is wrapped. `test_page_static` takes the wrapper's body out of its `.cssText` checks
   (`without_the_terminal_s_wrapper`), and `test_page_terminal.StaticRules` holds it to exactly that.
3. `termFiles`: `xterm.css` (a `<link>` put before `/style.css`, so the page's rules win at equal
   specificity), then `xterm.js`, then `addon-fit.js`, each an element of its own (the two scripts end
   in a comment with no line break: joined, the second's first line would be swallowed). A file that
   fails is the state `broken`, with "Enter: try again".
4. `termMake` once the mono type is loaded, then the fit **measured without the words' strip**, the
   size posted, and only then the stream (`openPrivateStream`, which gained `opts.answer(status)` and
   `opts.lost()`): a program the connection starts starts at the size it keeps.

**What it does then.** Each `out` is base64 to bytes to `term.write`. A `reset` is a full reset
written into the terminal in the output's own order (`ESC c`, `TERM_RIS`, which xterm.js answers by
calling `term.reset()`), and starts a replay, which ends when `term.write` has drawn up to the `live`
(its callback, under a generation count): until then nothing xterm.js emits is sent, and after a
`cut` replay one Ctrl+L (0x0C) goes once a program runs. (Called at once, `term.reset()` leaves
xterm.js's write queue alone [read in 6.0.0], so bytes that came just before the reset were drawn
after it, over the replay [seen 2026-11-30, `NewRun.test_f5`].) Keys are `onData`'s text (never
`onBinary`), queued while one request is in flight and sent in pieces of at most 8,192 UTF-16 units
that never split a pair (`toWellFormed` for a lone surrogate); a 409 gives the number expected and the
piece goes again; five failures in a row drop what waits and say so in the toast. **The number**
(`seq`) carries on from the status's `in_seq`, but within one run only a higher one is taken: the
stream brings a status behind the program's output, while a key's answer comes on its own request,
so a status can be older than the last answer, and a number taken back by one made the next key one
the service answers 200 and does not write (review T103, F1: 14 of 20 keys arrived with the stream
300 ms late [seen]). A new run (a `running` status with another `since_ms`, which the service sets
once per run) starts from its `in_seq`, 0 at each start; a request whose answer comes after a new run
began neither sets the new run's number nor goes into it. Nothing waits while no program runs or
starts, and what waits is dropped with its count of failures (`termDrop`) when the program is gone,
the connection ends, a `reset` or a `taken` comes. A `taken` stops the stream until Enter, which
posts the size again and then opens the stream, as at the start (the other page had posted its own).
A 403 is `locked` (or `keyless`), asked again after 30 s.

**Keys** (`termKey`, xterm.js's custom handler): Shift+Enter sends 0x0A; Ctrl+C with a selection is
left to the browser's copy (xterm.js's own copy handler fills the clipboard), without one it is
xterm.js's 0x03; Ctrl+V is left to the browser's paste event; F11 is left to the window. Outside
`running` each choice is a key too (`termChoiceKey`, a capture listener on the region).

**The keyboard and the bar.** The region takes the keyboard when the window is given the focus and
nothing else holds it (the name box, the settings pop-up), or on a click; it never focuses the
window. The hint says "Typing here", "Click to type" or "Alt+Tab here to type"; the caution needs the
window's focus, the status's `caution`, `service.game_running` and `board.strip.ship` naming a ship.
**The bar is one line of one height** (`white-space: nowrap`, the folder hidden while the caution
shows): when the caution wrapped it, every focus change resized Claude [seen]. **Outside `running`
the fit does not post a size**: the strip of words takes rows, and before this the program started
one row short and was resized a moment later [seen].

**Colors.** xterm.js's theme is read from the probes in `#term-probes` (each `<i data-c="<xterm
key>">`'s computed `color`, as a hex string): the ground and text are `--c-term` and
`--c-term-text`, the cursor the accent, the selection `--c-accent-dim`, and the sixteen named colors
`--c-ansi-*`, fixed `light-dark()` pairs, each 4.5:1 or better on `--c-term` in its look under every
base but the ground's own kind (`test_page_terminal.Palette` sweeps 216 bases). They are read again
when a `/theme.css` link loads (a capture listener for `load`) and when `prefers-color-scheme`
changes. app.js names no token and writes no color.

**Learned on this PC (2026-11-30)** [seen]:
- The console host answers or drops DA1, DA2, DSR 5n/6n, OSC 10/11, DECRQM, DECRQSS, `?6n`, `=c`,
  `18t`, OSC 52 and XTGETTCAP itself, and passes on `ESC[>q`, `ESC[?u`, `ESC[?996n`, the palette
  query `ESC]4;1;?` and `ESC[?2004h`. xterm.js 6.0.0 answers the palette query; the console host then
  drops that answer on the program's input (the page sent it, the stand-in never read it). So the
  replay test counts the answers in what the page sends.
- The console host's own `ESC[?1004h` makes xterm.js send focus reports (`ESC[I`, `ESC[O`) on every
  focus change; the console host takes them (the program reads none). They are the first keys of
  every run: xterm.js sends one the moment the mode is switched on, with the focus as it stands
  [read in 6.0.0: mode 1004 fires `onRequestSendFocus`]. A test that counts key requests counts from
  just before its own keys.
- **A drag selects the wrong text when the frame is not at full size**: xterm.js maps the pointer in
  screen pixels onto cells it measures in layout pixels (canvas `measureText`). In a 4K tab (zoom 1.5)
  a drag over "READY" selected nothing (and "READY" only at coordinates divided by 1.5); in a portrait
  frame drawn at 0.5625 it selected "GRA". So while `drawnScale()` is not 1 a press in the screen only
  gives the terminal the keyboard and selects nothing (`test_page_terminal.Floor.test_13b`; 13c is the
  expected failure that names it). The vendored file is not edited; what to do beyond is open.
- `Emulation.setFocusEmulationEnabled(true)` makes `document.hasFocus()` true whatever happens; a real
  blur in headless Edge is `Target.activateTarget` on another tab. Offline network emulation does
  not drop an open stream: test 14 suspends its own instance (`NtSuspendProcess` on its handle).

**Measured** (2026-11-30, about 10:30 AM, the game not running, headless Edge, a real instance with the
stand-in; scratch scripts in the T028 notes) [seen]:

| What | Measured | Budget |
| --- | --- | --- |
| The Edge tree's private working set, the Idle view, terminal off | 123.3 MB (8 processes) | - |
| The same, terminal on and quiet | 139.5 MB: **+16 MB** | 40 MB added |
| The same, the scrollback full (two floods of 5,000 lines, `scrollback` 5000) | 164.4 MB: **+41 MB** | 40 MB added: at the line |
| Columns x rows: landscape 1920x1080 / portrait 1080x1920 / a 4K tab 3840x2160 | 67x43 / 95x18 / 67x60 | - |
| A layout forced on a window of the other shape | the forced layout's own size (95x18, 67x43) | - |

Each figure is the second of two readings 10 s apart (Windows' `Win32_PerfFormattedData_PerfProc_Process`
by the tree's pids); the first, taken while Edge still had 12 processes, read 159 / 175 / 254 MB.
**The portrait figures are T108's** (2026-11-30, about 3:40 PM, the game not running, the same way: the band
a quarter of the frame's height, 480 px; with the band of 720 px it was 95x30, and a forced portrait
layout 95x30 too). With the strip of words under the screen (an exit, missing) the portrait screen keeps
10 to 13 rows; in a portrait window 1300 px high the band is 325 px and the terminal 95x11
(`.claude/scbot/notes/T108/NOTES.md`). `test_page_terminal.PortraitBand` pins 95x18 and 67x43.

**The tests.** `test_page_terminal.py` (the stage brief's 15, by number; about 6 minutes, skipped
without Edge but for `TheScenesAreFenced`, `StaticRules` and `Palette`), `test_vendor.py`; and
named changes elsewhere: `test_page_browser.Scene(terminal=True | mode | (mode, code), term_settings=,
env=)` runs the stand-in (`program` the running Python, the lead through `terminal_host.py`), never
a program from the PATH; `terminal_standin.py` gained "Q" (the palette question), "B" (bracketed
paste on) and `SCDASH_STANDIN_KEYS` (every key read, as hex, to a file); `test_page_static.py` holds
the sixteen tokens in `FIXED`/`LIGHT_HALVES`, the probes in `TOKEN_USES`, the vendor stylesheet in
the allowed `href`s, and the wrapper's `.cssText`; `ThemeInTheBrowser`'s `THEME_LINKS` leaves out
xterm.js's stylesheet (`link.term-vendor`) and counts 30 fixed tokens (14 and the sixteen); and in
`test_window_key.InTheBrowser`, test 12 waits for the page's own `enter` (it takes the ticket off the
address itself) and test 14's nonce-less `<style>` drops the nonce the wrapper gives it. `TheScenesAreFenced` shows in a child process that
a Scene runs the stand-in whatever `claude.exe` the PATH holds, and that a `config.json` naming no
program finds none (scdash_testlib's fence), each failing with its fence taken out.
**The fix round of review T103** (2026-11-30) added six classes, one test per finding:
`LateStatus` (F1: 30 letters 200 ms apart, the stream on time and then 300 ms late, every key once;
C: two keys posted past the page's number, so its next one meets a 409 and goes again with the
`expected`), `TakenBack` (F3), `Links` (L: an OSC 8 link the stand-in prints, which xterm.js takes for
a link, clicked: no dialog, no window), `NewRun` (G and I: a new run on a reset screen and modes, and
keys typed while exited never sent; J: keys waiting when End stops the program never sent, and the
late answer of the last key does not set the new run's number; F5: a stream answered in the page,
whose second `reset` follows output in the same piece), `Pieces` (D, E) and `Failures` (H; F6).
Their faults are put in by scripts ahead of the page's own (`FAULTS`: the stream held back, a key's
answer held back or made up as a 503; `DIALOGS`; `served_instead`), never by a change to the page.
`terminal_standin.py` gained "L" (the link).

**Not proven here** (`.claude/scbot/notes/T028/ACCEPTANCE.md` is the walk for the lead and the user):
the real Claude Code in the panel, its first-run set-up, "☃" and "😀" typed (the console host hands
them over on Alt's release), Claude's own colors under the light look, a turned monitor, and whether
the game reads the stick while the dashboard has the keyboard.
