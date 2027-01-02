# `headless.py`: the one place a headless browser is started

A safety rule of the user's, word for word: why the helper exists, what it guards, its latch, its users and its tests.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

- **`headless.py` is the one place a headless Edge or Chrome is started** (T350, part 2 of T347).
  Why: on 2026-12-05 the dashboard's test browsers, each on a fresh profile folder, tried
  blank-password Windows sign-ins and locked the user's account 13 times. `headless.start` (a browser
  that stays up, for DevTools) and `headless.run` (one that runs to its exit: `--screenshot`,
  `--dump-dom`) seed the profile's `Local State` with an answer dated 2100 before every launch, read
  it back (`NotSeeded`, nothing started, when it does not hold; every read of a `Local State` is strict,
  `_local_state`: NaN, Infinity or a number that reads as infinity is not JSON, so the seed refuses it
  and `seed_ok` answers no, T649) and build the command line themselves
  (`headless.command`: `--headless=new`, the profile, `--disable-gpu`, one merged `--disable-features`
  that always holds `msWindowTabManagerPublic`; a caller's arg that restates or undoes that part is a
  `ValueError`). Callers hand over only their own switches. On Windows a guard reads the account's
  bad-password count (`NetUserGetInfo`, never a sign-in): nothing starts unless it is 0, a move off 0
  writes the latch `TRIPPED.json` in `%LOCALAPPDATA%\scdash\testbrowser\` that stops every launch
  until a person removes it on the user's word, and a first start without a recent proof is a
  ten-second canary under a machine-wide lock. Every launch leaves Windows' `__COMPAT_LAYER` out of the browser's environment (under it Edge
  relaunches itself and the process started is not the browser: T473, T475), and a canary whose
  started process ends inside its hold is still watched to the hold's end, then refused with
  `CanaryEnded` (a `GuardUnavailable`; the count is 0, no latch, no proof). `python tools/headless.py status` prints the guard's
  state and starts and writes nothing; `prove` is run only by the stage that owns the proof (T350
  stage P). Its users: `regen_cards.render_png`, the Guide's app tests (`tools/guide_app_support.py`),
  and the dashboard's test browsers (`test_page_browser.Edge`). Tests: `python tools/test_headless.py` (the helper, no real browser) and
  `python tools/test_headless_scan.py` (no tracked `.py` file but the helper and `test_*.py` holds
  `--headless`, nor `--user-data-dir` outside those and `dashboard/scdash/window.py`; and
  `render_png` goes through `headless.run`). A test that drives the helper with a stand-in patches
  `headless.ACCOUNT_READER` (count 0), points `SCDASH_TESTBROWSER_STATE` at a temp folder and sets
  `headless.CANARY_S` to 0, so the real account and state folder are never touched.
