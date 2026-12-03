# The rig reader's HID backend

A design for a Worker to build: the backend that reads the MTQ's and the AB6's buttons as USB HID
devices, read only, in place of Windows' joystick functions (winmm), which cost 2 to 4.5 % of one
core (`MODES.md`, "Where it stands"; `../../CLAUDE.md`, "The rig's inputs"). Written 2026-12-02 from
4:29 PM by the Architect of queue task T174. Nothing here is built; the probes behind it are in the
git-ignored `.claude/scbot/notes/T174/`.

How each fact is known: **[game]** read from the game's files; **[seen]** read on this PC, with the
date; **[ref]** from documentation, named; **[verify]** reasoning or an open point. Decisions marked
*mine* are open to change.

## What it is for, and what it is not

- **For:** the operator part of the band's MODE cell (`MODES.md` §2, the user's Q1: "the rig's
  controls ... read-only"), read cheaply enough to switch on. The user's rule (2026-12-02, about 2
  PM): `rig_input` stays off "until a cheaper reader is designed, built and measured". The lead's
  cost target: at most 0.5 % of one core over 300 s, measured as T171 measured winmm.
- **Not:** a change to what counts as a press, to the operator rule (`scdash/operatormode.py`), to
  the page, or to the switch. `rig_input.enabled` stays false in code; switching it on in the live
  config is the user's step after this is built and measured. The fence for presses made while
  another window is in front is a separate stage, H2 (§6), built after the user's answer.

## Where it stands

- **Designed and probed (T174, 2026-12-02):** both devices read the designed way on this PC, game
  closed, MOZA Cockpit running; in a real `Service` for 300 s it cost 0.30 % of one core against
  winmm's 3.76 %, under the 0.5 % target (§4). Both devices report continuously at about 1 kHz
  (§1).
- **Reviewed (T182, 2026-12-02, "build after named changes") and changed for it the same evening:**
  the game gate now waits for a log session that began after the game appeared (§3.5); the loader
  seam is resolved at the first `find()` (§3.3); one report id for every watched button, the cancel
  of both devices before any wait, no second handle for a name held, the next read in the same poll,
  the backend on the reader's thread only (§3.3); the cost judged against the run beside it (§4);
  two known limits and a hands-on check (§3.3 step 7, §7); H2's four rules (§6).
- **Decided:** Q-H1, the user (2026-12-02, about 5:52 PM): **"Show unknown"** (§6, built as H2).
  `HidD_SetNumInputBuffers` is not in H1, the lead's decision (§3.3, D7).
- **Built (stage H1, T174's build, 2026-12-02 evening), not yet reviewed:** in the worktree `HID`
  (`changes.patch` in `.claude/scbot/notes/T174/build/`); the tests 1 to 23 of §5 pass, every
  mutation of §5 is caught, and the measure step's figures are in §4 ("The build"). `rig_input`
  stays off. Decided in the build (*the builder's*, open to review): the state is the newest report
  of the one report id that holds every watched button (§3.3 step 4's "button report ids" narrowed to
  that one); the leak list is the module's, not the backend's (a backend is dropped with its thread),
  and `find()` opens nothing while the records kept plus the devices held reach `MAX_LEAKED`, so
  the list never passes it; the access-0 check runs the whole description (one report id and the
  `HidP_SetUsages` places included), and the read open runs it again.
- **The hands-on check, done** (2026-12-02, 6:47 to 6:58 PM, game closed, the user at the rig;
  `.claude/scbot/notes/T174/handson/RESULT.md`): every knob detent 1 to 5 and back read in order;
  AB6 24 six of six and three of three, quick taps among them; AB6 4 four presses as four; AB6 2 (not
  watched) read as 2. So HID usage n is the profile's button n on both devices; every batch full,
  errors 0, handles closed. The probe makes the build's calls (review T188).
- **Reviewed (T188, 2026-12-02, "commit after named fixes") and fixed (fix round 1, the same
  evening):** the knob's edges in the order they happened (§3.3 steps 4, 5 and 7, D8); a full leak
  list said in `status` and logged once (`service._rig_detail`, `RIG_LEAK_WORDS`); two tests for the
  two mutations that survived the review; the stale text.
- **The user's word on switching on** (2026-12-02, 6:58 PM): "if the new rig reader is optimized and
  ready to go, we can turn it switching on", read by the lead as: on once H1 and H2 are reviewed and
  on `main`, then a flight.
- **Built (stage H2, T189, 2026-12-02 evening), not yet reviewed:** in the worktree `H2` from `main`
  `32d7d43` (`changes.patch` in `.claude/scbot/notes/T189/`): §6 as designed, with the points the
  design left open decided there (§6, "Built"). The tests and the mutations are in §6; `rig_input`
  stays off.
- **Next:** H2's review and commit; then `rig_input` on and a flight.
- **Open:** the first run with the game running, which needs the user's OK (`HID-INPUT.md` item 8,
  T171 notes).

## 1. What the devices do [seen 2026-12-02, T174 probes A to C]

Read only: interface paths from SetupAPI, the two MOZA paths opened shared, nothing sent.

- **Each MOZA device has one HID interface** (`mi_02`), one top-level collection: usage page 1,
  usage 4 (joystick). 45 HID interfaces on the PC: the other 43 are the Razer keyboard's 15
  (1532:02A6, whose game controller the game once took for joystick 1, root `CLAUDE.md` §1), 25 of
  two more Razer devices, the Xbox pad's and two others. None of those was opened: the path's text
  names the vendor and product (`vid_346e&pid_1101`), so a path is filtered before any open.
- **MTQ (346E:1101):** input report 33 bytes, report id 1, buttons on usage page 9, usages 1 to 128
  in one range; no output or feature reports.
- **AB6 (346E:1002):** input report 34 bytes; report id 1 holds the joystick (buttons 1 to 128 on
  page 9, in link collection 1); report id 18 is a force-feedback state report (usage page 0x0F, the
  PID page); output 22 bytes and feature 18 bytes (force feedback, which this design never touches).
- **Both report continuously, at about 1 kHz**, whether anything changes or not: in 5 s at rest the
  MTQ sent 5,001 reports (1,000.2 a second) and the AB6 4,827 (965.4), every one equal to the one
  before. So "report only on change" does not apply to these two; the design still handles it (§3.3).
- **The first report comes within about 1 ms of the open** (0.36 ms and 0.03 ms after the open
  returned) **and carries the held buttons:** MTQ 17, 22, 26, 28, 30, 43, 49 (the knob on detent 1,
  the rocker's center, toggles A and B and the gear lever down, the speedbrake's DOWN click, the
  right module switch at rest; root `CLAUDE.md` §3.3), AB6 none. winmm showed only the first 32;
  43 and 49 are new and agree with §3.3. winmm's empty first read (T171) did not happen here.
- **One read returns many reports:** after 250 ms without a read, one `ReadFile` with room for 16
  returned 16 (528 bytes for the MTQ, 544 for the AB6). The handle's queue held 32 (the HID class
  driver's ring buffer, default 32 [ref: Microsoft Learn, `HidD_SetNumInputBuffers`, "The default
  number of input buffers is 32"]); draining 32 one by one took 0.19 ms.
- **Holding the two handles open costs the process nothing:** a bare process holding both, reading
  nothing, 20 s: 0.0 % of one core (os.times; winmm's bare process: 1.1 to 1.5 % per device for one
  call, T171).

## 2. Ways to read, and the one chosen

| Way | Cost per second at 1 kHz, two devices | Verdict |
| --- | --- | --- |
| A read always pending, a thread waiting on it | a wake-up per report: about 2,000 a second | rejected: winmm's cost again |
| `HidD_GetInputReport` on a timer | a GET_REPORT request to the device | rejected: it sends the device a request (`HID-INPUT.md` item 1) |
| Raw Input (`RegisterRawInputDevices`, a message window) | a message per report, from every joystick, the Razer's and the Xbox pad's too | rejected: cost, and it reads devices it must not |
| Windows.Gaming.Input / GameInput | not in the standard library; a background service that reads every controller | rejected |
| **Overlapped `ReadFile` drained at each poll, every queued report's watched buttons looked at** | one `ReadFile` per device per poll, returning at once with everything queued (up to 32); the newest report is the state, and a watched button down in any of them counts | **chosen** |

The chosen way keeps today's thread: no wake-up per report, one system call per device per poll, and
`HidP_GetUsages` only when the newest report's bytes changed (at rest, never; with the stick moving,
once a poll at most, 2.6 us median [seen, probe C]). Because every queued report is looked at, a
press shorter than the poll interval is still seen, so the poll can be slower than winmm's 60 Hz:
the thread's own wake-ups, not the HID calls, are most of the cost (§4).

## 3. The design

### 3.1 The backend interface, changed (`scdash/riginput.py`)

Today's three members (`find()`, `buttons(id)`, `fenced`) become five. Review T175's four gaps,
each closed:

| Member | Today | Changed to | Gap |
| --- | --- | --- | --- |
| `find(names)` | `find()` looks for both every time | looks up **only the names given** (the devices the thread does not hold); returns `{name: key or None}` for those names; never touches a held device | (b) |
| keys | `int` only (`isinstance(jid, int)`) | **any hashable value but None** (HID: the interface path's text; winmm's ints are gone with it, §3.6); the thread checks `key is not None`, and takes a key only for a name it asked for | (c) |
| `buttons(key)` | a mask, or None (failed) | a mask (an `int`, bit n-1 = button n, **any number of buttons**: the MTQ's 65 fit): the newest state, **or, since fix round 1, a tuple of masks: the watched buttons at each change since the last call in the order the device reported them, the state last** (§3.3 step 5); **`NOT_YET`** (held and healthy, no state read yet); or None or anything else (the read failed: the device is lost) | (d) |
| `release(key)` | none | the thread calls it every time it drops a device (a None, a non-int, an exception); it closes what the backend holds for that key; a key it does not hold is a no-op; it may raise (the thread counts it and goes on) | (a) |
| `close()` | none | called once, in a `finally` at the end of `_run`, whatever ends the thread; releases every key; idempotent | (a) |
| `fenced` | as today | as today | |

`NOT_YET = object()` is a module constant, compared with `is`.

### 3.2 The thread (`RigReader._run`), changed

Only these lines change; the poll, the lookups, the queue, `status()` and the generations stay.

```
backend = factory()                          # unchanged: no backend, nothing read, nothing to close
try:
    loop:
        lookup (unchanged timing): missing = names whose key is None
            got = backend.find(missing)      # raising: counted, nothing found (as today)
            for name in missing: key = got.get(name); if key is not None:
                ids[name] = key; prev[name] = None; settle[name] = None     # settle starts at the first state
        each held device:
            r = backend.buttons(key)         # raising: counted, as a failed read
            r is NOT_YET:                    continue      # not a failure, not a baseline
            r not an int:                    drop: ids, prev, settle None; backend.release(key) guarded; _set_found
            settle[name] is None:            settle[name] = now + settle_seconds; prev[name] = r; continue
            now < settle[name]:              prev[name] = r; continue
            edges as today
finally:
    backend.close()                          # guarded: an exception is counted in errors
```

- **The settle window starts at a device's first state, not at its acquire** (gap d). With these
  devices the first state comes within a poll, so nothing changes in practice; with a device that
  reports only on change, its resting knob is never a press. Kept at 0.5 s *mine*: the HID first
  report already carries the held buttons, but the window also covers a device that sends a few odd
  reports right after a reconnect [verify: not seen], and costs only a press made in the first half
  second.
- A device whose state never comes (an on-change device nobody touches) stays found, with no
  baseline and no edges: the first change it sends becomes its baseline, so that change is lost.
  Not the case for the MTQ or the AB6 [seen].
- `polls` counts every `buttons()` call, as today.
- **`POLL_HZ` becomes 20** (D2, *mine*). The wake-ups are most of the cost (§4), and with the
  batch's seen buttons (§3.3, step 5) a press shorter than a poll is still seen. The thread keeps
  `time.sleep` for its wait: 17 to 20 us of CPU a wake-up against 43 to 87 us for `Event.wait`
  [seen 2026-12-02, probe F, a bare thread, 90 s].

### 3.3 `HidBackend`

Standard library only: `ctypes` on `cfgmgr32.dll`, `hid.dll` and `kernel32.dll`, loaded at the
first `find()` on the reader's thread through one seam, `HidBackend(devices=DEVICES, loader=None)`;
`devices` lets a measurement look for a product id no device has, as `WinmmBackend(devices=...)`
did.

- **The loader is resolved at the first `find()`, not when the module loads** (review T182, finding
  2): `loader=None` means `ctypes.WinDLL` looked up at that moment, so a test that replaces
  `ctypes.WinDLL` (the refusing recorder) is obeyed; a default argument `loader=ctypes.WinDLL` would
  have kept the real one. Each DLL is loaded as the backend's own instance with
  `use_last_error=True` (`loader("hid", use_last_error=True)` and so on), held as `self._api`;
  never `ctypes.windll`, which is shared and does not keep the last error, so a pending read
  (`ERROR_IO_PENDING`) would be misread on the real DLL while fakes still passed.
- Every function's `argtypes` and `restype` are set once, at that load, with pointer-width types
  for handles and pointers (`HANDLE`, `c_void_p`, `c_size_t`): `CreateFileW` and `CreateEventW`
  return 64-bit handles, and the preparsed data is a pointer. `hidlib.py` in the T174 notes is the
  reference for every signature [seen: it read the real devices]. `default_backend()` gives `HidBackend()` off the fence, `FencedBackend()` under it.

**Finding (`find(names)`), every `LOOKUP_SECONDS` while a device is missing, never while both are
held:**

1. `HidD_GetHidGuid`, then `CM_Get_Device_Interface_List_SizeW` and `CM_Get_Device_Interface_ListW`
   (cfgmgr32.dll, flag `CM_GET_DEVICE_INTERFACE_LIST_PRESENT`, 0): every present HID interface path
   in one list, read again from the size call when the answer is `CR_BUFFER_SMALL` (0x1A, the list
   grew), at most three times. 1.3 ms of CPU a lookup [seen 2026-12-02, probe E: 60 lookups; the
   same 45 paths as SetupAPI's `SetupDiGetClassDevsW` route, which cost 3.1 ms]. The loader seam
   covers cfgmgr32.dll like the other two.
2. **A path is a candidate only when its text, lower case, holds `vid_346e&pid_1101` (the MTQ) or
   `vid_346e&pid_1002` (the AB6)** (`DEVICES`, now `(name, (vid, pid))` as HID reads them). Every
   other path is never opened: the Razer keyboard's controller, the Xbox pad, everything. Not by
   name, not by order.
3. A candidate is opened **with access 0** (`CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE,
   None, OPEN_EXISTING, 0, None)`), checked, and closed: `HidD_GetAttributes` gives the same vendor
   and product as the path; `HidD_GetPreparsedData` and `HidP_GetCaps` give usage page 1 and usage 4
   or 5; `HidP_GetButtonCaps(HidP_Input)` has at least one cap on usage page 9 (their `ReportID`s are
   the device's button report ids). Only then is it opened **for reading**: `CreateFileW(path,
   GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED,
   None)`, attributes checked again, its preparsed data kept, an event made (`CreateEventW`, manual
   reset), and a buffer of `HidD_GetNumInputBuffers` reports (32 here; 64 when the query fails), so
   one read drains the queue. **Every watched button must lie in the caps of one button report id**
   (review T182, finding 4: a firmware that split page-9 buttons over two ids would make the newest
   report alternate between them, and false presses follow); if not, the open fails with fixed words
   ("the watched buttons are not in one report"), never with the path. A check that fails closes
   everything opened for that path, and the next candidate is tried. The first that passes wins (as
   winmm's lowest id did).
   **The backend keeps its records by name and never opens a second handle for a name it holds**
   (finding 6): when a `find()` raised after one open, the thread holds no key for that name and asks
   again at the next lookup; the backend then answers with the key it holds, and opens nothing.
4. The key is the path's text. **A key is never logged, never in `status`, never in a file**: a path
   holds the device's instance id.

Never called, anywhere in the backend: `WriteFile`, `HidD_SetOutputReport`, `HidD_SetFeature`,
`HidD_GetFeature`, `HidD_GetInputReport` (each is a request to the device; Microsoft also warns that
some devices "become unresponsive if this routine is used" [ref: Microsoft Learn, "Obtaining HID
Reports", read 2026-12-02]), `HidD_SetNumInputBuffers` (not in H1, the lead's decision, D7: it
changes the class driver's queue setting, Microsoft's pages do not say whether only for our handle,
and nothing shows yet that 32 reports at 20 Hz miss presses), `HidD_FlushQueue`, `DeviceIoControl`, `CreateFileW` with access other than 0 or
`GENERIC_READ` or with a share mode other than read and write.

**Reading (`buttons(key)`), once a poll per device:**

1. A read left pending at the last poll: `GetOverlappedResult(h, ov, n, False)`. Not done
   (`ERROR_IO_INCOMPLETE`, 996): give the last state (or `NOT_YET`). Failed with any other error:
   None. Done: take its reports (step 4), **then go on to step 2 in the same call** (review T182,
   finding 7), so the state is never a poll old.
2. `ReadFile(h, buffer, report_len * reports, None, ov)` (the byte count through the OVERLAPPED, as
   the documentation asks for an overlapped read). Completed at once (TRUE): `GetOverlappedResult(...,
   False)` gives the bytes; take them. FALSE with `ERROR_IO_PENDING` (997): the queue was empty;
   leave it pending (it completes at the next report, with nobody woken). FALSE with any other error
   (a device unplugged: [verify] which code; every one is treated alike): None.
3. Seen in probe C: 181 reads in 3 s gave 2,975 reports, and one read in 3 s went pending.
4. **Taking reports:** `k = bytes // report_len`, the batch copied once (`ctypes.string_at(buffer,
   k * report_len)`).
   - **The state:** from the last report back, the first whose first byte is one of the device's
     button report ids is the newest state (the AB6's force-feedback reports, id 18, are skipped; a
     batch with none keeps the last state). Compared with the last report parsed: equal, the state
     stands. Different: `HidP_GetUsages(HidP_Input, 9, 0, list, len, preparsed, report, report_len)`
     (list sized by `HidP_MaxUsageListLength`), the mask built from the usages; a status other than
     success (`HIDP_STATUS_SUCCESS` 0x00110000) keeps the last state and counts an error, and the
     report is not remembered, so the next poll tries again.
   - **The watched buttons seen in the batch:** at the open, each watched button's place in the
     report is found once: `HidP_SetUsages(HidP_Input, 9, 0, [button], 1, preparsed, blank, len)` on
     a zeroed report whose first byte is the button report id, a pure function of hid.dll on our own
     buffer (nothing is sent), must set exactly one bit of one byte; anything else fails the open
     (the device is not used). [seen 2026-12-02, the scan check, `probe_scan_check.txt`: the MTQ's 17 to 21 are bits 0 to 4 of byte
     19, and 17 is set in the resting report, as `HidP_GetUsages` says; the AB6's 4 is byte 17 bit 7,
     24 byte 20 bit 3.] Per batch: when every report's first byte is the button report id (always,
     but for the AB6 with force feedback active), each watched byte is read down the batch as one
     slice (`batch[offset : k * len : len]`); otherwise report by report, skipping other ids.
     **Since fix round 1 (review T188, finding 1, the lead's choice of the reviewer's preferred
     fix):** the watched buttons of every report of the id are read in order at their places (a
     table of the 256 values of each watched byte), the first against the newest report of the batch
     before, and each change is kept in that order. When every watched byte holds one value down the
     batch (`slice.count(slice[0]) == k`: at rest, and while only an axis moves) one look does for the
     whole batch. Before the fix the slices' values were ORed into "seen" buttons, so every detent a
     quick turn passed rose in one poll, in ascending order: 19 to 18 to 17 inside one batch gave the
     edges 17, 18 and the indicator showed MSL while the knob rested on GUN.
5. Return the state, or, when the watched buttons changed more than once since the last call, a
   tuple of masks: one for each change in the order the device reported it, the state last (the
   changes then forgotten); or `NOT_YET` while no report has been taken since the open. The state's
   watched buttons are the newest report's, read at their places (the report `HidP_GetUsages` parses,
   and the same bits whenever it succeeds: every run so far, errors 0); its other buttons are
   `HidP_GetUsages`'. The thread takes each mask's rising edges in turn, so 19 to 18 to 17 gives 18,
   then 17, and the tracker ends on GUN; a double tap with a release of a few reports between gives
   two edges. Cost [seen 2026-12-02, `.claude/scbot/notes/T174/fix1/timing.txt`, synthetic full
   batches for both devices over the test fakes, microseconds a poll before and after]: at rest 6.9
   and 6.8, an axis moving 48.0 and 51.9 (mostly the fakes' `HidP_GetUsages`), force feedback between
   12.0 and 11.9, the watched bytes moving inside the batch 7.4 and 22.1 (0.03 points of one core at
   20 Hz, and only while a watched button moves).
6. **What a poll sees.** At 1 kHz the queue's 32 reports are the last (or the first) 32 ms of a 50
   ms interval [verify: which end the class driver keeps when the queue is full; either way the
   gap is one piece of about 18 ms]. A press that falls wholly in that gap is missed: about 18 ms or
   shorter, more when a wake is late (the waits' spread at 20 Hz was 38 to 62 ms for the 5th to 95th
   percentile, probe F, so a gap can reach about 30 ms). winmm's design at 60 Hz saw only presses
   spanning a poll, 17 ms and more by the same reckoning. A deliberate press is longer [inferred].
   If the device's report rate were ever set higher in MOZA Cockpit, the queue would cover less time
   and the gap would grow. **Every batch is full at 20 Hz:** 50 reports arrive in 50 ms and the
   queue holds 32, so a full batch is the normal case, not a sign of loss [seen 2026-12-02, the
   hands-on probe's dry run, hands off: 118 of 120 batches held 32 reports]. What would show loss is
   a missed press (the hands-on check, the flight) or the wake intervals: a p95 well above 50 ms
   means a longer gap. If either shows, the change to try is `HidD_SetNumInputBuffers` on our own
   handle (64 to 128, so one queue covers a whole poll), after a read-only check that the setting
   is our handle's alone (two handles, one changed, the other read) and the lead's or the user's
   word (D7).
7. **Known limit: what no read sees** (review T182 finding 8, corrected by review T188 finding 2
   and fix round 1). Every report the read gets is looked at in order, so two taps with a release
   between them are two edges whenever that release lies in reports the read got. What is missed is
   what the full queue dropped: of the about 50 reports of a 50 ms poll the read gets 32 (the oldest
   or the newest: [verify] which end the class driver keeps; the tests' fake keeps the newest), so
   about 18 ms of each poll is never seen (more when a wake is late, step 6). A press and release
   wholly inside that piece is not seen at all; a release wholly inside it merges two taps into one
   edge. Before the fix the limit was larger than written: a poll counted a button as up only when it
   was up in every report of its batch, so two taps of AB6 4 merged whenever the release between
   them was under about 32 ms, and sometimes under about 82 ms (the reviewer's figures). AB6 4 (gun
   and missile) and 24 (the laser, behind its flag) are toggles in the game, so a merged double tap
   flips twice in the game and once in the tracker, which then shows the wrong one until the next
   press. Accepted *mine*: a release under about 18 ms between two deliberate presses is not a
   usual input [inferred].

**Releasing (`release(key)`, `close()`):** every pending read being released is cancelled first
(`CancelIoEx(h, ov)`; `close()` cancels both devices' before it waits on either, review T182 finding
5), then waited for on its event, all of them within one shared limit of 0.5 s, under
`RIG_JOIN_SECONDS` (1.0) so the service's join is not outrun; then `HidD_FreePreparsedData` and
`CloseHandle` on the event and the handle. If the wait runs out, the record stays whole: its
buffer, its OVERLAPPED **and its event handle** stay open and referenced in a leak list, so a late
completion can neither write into freed memory nor signal a handle value Windows has given to
something else; the file handle is closed (which also cancels). The leak list holds at most
`MAX_LEAKED` records (4, *mine*); while it is full, `find()` opens nothing and counts an error, so
a driver that never completes a cancel cannot make the reader leak without bound [verify: never
seen; a cancelled HID read completes at once].

**One thread** (finding 10): the backend is used from the reader's thread only (`find`, `buttons`,
`release`, `close`), so it has no lock. A key it does not hold gives None from `buttons()` and does
nothing in `release()`; no exception it raises carries a path.

### 3.4 Lost and found

- **Unplugged, or a USB drop** (memory `pc-usb-dropouts`): the pending or next read fails, so
  `buttons()` gives None; the thread drops the device and calls `release(key)`, and looks it up
  again every `LOOKUP_SECONDS`; when its path is present again, it is opened afresh and takes a new
  baseline over the settle window. A press made while it was gone, and in the half second after its
  first state, is lost. [verify: no unplug was made in the probes; the fake tests cover the paths.]
- **A powered-off AB6** (the launches where it was missing, root `CLAUDE.md` §1): its path is not
  present; a lookup every 10 s costs about 1.3 ms of CPU (probe E), and the run with one device
  absent measures it in the service (§4).
- **A device silent but present:** the last state stands; silence is not a loss (an on-change device
  is silent at rest).
- **A sharing violation at the open** (another program holding the device without read sharing):
  that path fails, the device is "not found", looked up again in 10 s.

### 3.5 The game opens its devices first (*mine*)

`_rig_turn` starts the reader only when, in this turn, **the log session being read began after the
game process appeared, and that session has logged its joystick list** (`state.preflight["ok"]` is
not None: the `Connected joystick` lines). The first half is the stream's own rule
(`Service._ro_announced`, review T182 finding 1): `_game_appeared` sets `_ro_base =
self.reader.follower.sessions`, and a session counts only once `self.reader.follower.sessions >
_ro_base`; a service started with the game already running has no base (`_ro_base` is None), and
the log read from the top counts. The gate is part of `want`, so it is checked every turn, and the
thread starts the first turn it opens.

- **Why the session rule:** a service started with no game reads the last log once, so the previous
  session's joystick list is already in the state when the game launches; in `_tick` the probe,
  `_game_appeared`, the read and `_rig_turn` come in that order, so before the game has emptied its
  log the old list would open the gate (read in the code by T182; how soon the game empties its log
  is [verify]).
- **Why a gate at all:** a process that opens a device **without** read sharing fails while another
  handle with read access is open, so our handle should not be open before the game has opened its
  own [verify: whether the game or DirectInput opens these devices without read sharing; not read
  anywhere; winmm's reader had the same exposure]. [inferred, T182] T174's opens succeeded while MOZA
  Cockpit and its services held the devices, so their share mode includes read and their reopens
  are safe; a designed open succeeding with the game running shows the same for the game, and that
  is one of the checks of the first game-running run (§7).
- Cost: none that matters: the game reads no press before it has its devices. While it waits,
  `status`'s condition is `"waiting for the game's joystick list"` and the log says so once.
- **A device that reconnects mid-session** is opened by our lookup at most every 10 s; whether the
  game's own reopen comes first is not known [verify; review T182]. A designed open never asks for
  more than read access with read and write shared, so it can only collide with a reopen that shares
  nothing.

### 3.6 Removed: `WinmmBackend` (*mine*)

`WinmmBackend`, its structures and its tests (`FakeWinmm`, `WinmmLogic`) go: it must never run (the
user's rule), and keeping it means carrying it through the interface change. Its measured cost stays
in `../../CLAUDE.md`, "The rig's inputs", and the code in the history (`5f0e1d5`).

### 3.7 What is fenced

- **The tests:** under `SCDASH_TEST_NO_GAME` `default_backend()` gives `FencedBackend` (which gains
  `find(names)`, `release`, `close`, all doing nothing), so no test opens a real device; and
  `HidBackend()` loads no DLL until its first `find()`, on the reader's thread. A test shows both
  with `ctypes.WinDLL` replaced by the refusing recorder, as `TheFence` does today.
- **Other devices:** a path whose text does not name the MOZA ids is never opened; the Razer
  keyboard's controller in particular is never touched.
- **The devices:** nothing is written or requested (the list in §3.3).
- **The page and the files:** unchanged: no button state, no key, no path in `status`, the log,
  `state.json` or a summary.

## 4. What it costs

Measured as T171 measured winmm [seen 2026-12-02, game closed, MOZA Cockpit running]: a real
`Service` from an export of `main` (`f302744`) in its own process, a stand-in probe saying the game
runs so the reader's thread runs throughout, CPU from `os.times` (user and system) over 300 s after
10 s of warm-up, the private working set from `winutil.own_memory`
(`.claude/scbot/notes/T174/measure_hid.py`, T171's `measure.py` with HID modes; the read done by the
probe backend `hidbackend_probe.py`, the design's read in the old interface). Runs side by side, so
compare within a batch: the PC was busier than in T171's runs on some of them.

**The design, four side by side as T171 ran (`measure300c/`):**

| Run | CPU, % of one core | Private working set | Reads a second |
| --- | --- | --- | --- |
| No reader (the baseline) | 0.068 | 23.5 MB | 0 |
| A stand-in backend at 60 Hz (the M2 reader's own cost) | 0.412 | 23.6 MB | 120 |
| **HID, 20 Hz, the batch's seen buttons, both devices** | **0.302** | 23.7 MB | 40 |
| **The same, the AB6 looked for under a product id no device has** (a lookup every 10 s, 31 in all) | **0.292** | 23.9 MB | 20 |
| winmm at 60 Hz, both devices (T171, `measure300/`) | 3.76 | 23.6 MB | 120 |
| winmm, the AB6 absent (T171) | 3.61 | 23.8 MB | 60 |

So the design is about twelve times cheaper than winmm and under the 0.5 % target, with no
measurable change in memory. Reports read: 198,341 to 198,356 a device in 300 s (the queue's 32 at
each poll), `HidP_GetUsages` 201 to 248 times, no error.

**The rate is the lever (`measure300/`, five side by side; `measure300b/`, six side by side, a
busier PC):**

| Run | Batch 1 | Batch 2 |
| --- | --- | --- |
| No reader | 0.099 | 0.099 |
| Stand-in, 60 Hz | 0.568 | - |
| HID newest-only, 60 Hz | 0.693 | 0.927 |
| HID newest-only, 30 Hz | 0.438 | 0.552 |
| HID newest-only, 20 Hz | - | 0.427 |
| HID with the seen buttons, 20 Hz | - | 0.557 |
| HID newest-only, 10 Hz | - | 0.245 |
| HID newest-only, the AB6 absent, 60 Hz | 0.875 | - |

On a busy PC the design read 0.557 %, over the target; its margin is the batch-to-batch spread
(about 0.1 to 0.25 points), not the design's own cost.

**Where it goes:** a `RigReader` alone, no `Service` (probe G, 90 s, four side by side): the stand-in
backend at 60 Hz 0.33 % (55 us of CPU a poll: the thread's own Python and its wake-up), HID at 60 Hz
0.71 % (119 us a poll, so about 32 us a device read), HID with the seen buttons at 20 Hz 0.28 % (139
us a poll). A bare thread's wake-up alone is 17 to 20 us (probe F). A bare process holding both
handles open and reading nothing spent 0.0 % over 20 s (probe C). A lookup costs 1.3 ms (probe E).

**Outside the process:** the HID class driver copies every report into the queue of every open
handle, in the kernel, where `os.times` does not count it. Two probes looked for it system-wide, in
windows with and without our two handles (`NtQuerySystemInformation`'s DPC and interrupt time per
processor), at 5 PM with the PC busy with other work (7 to 12 cores' worth, 80,000 to 100,000
interrupts a second). Probe D (A then B, 30 s windows, reading at 60 Hz): DPC and interrupt time
33.2 % of one core without, 36.2 % with, every B above the A before it, but the load rising all the
while. Probe D2 (windows in the order A B B A so a drift cancels, 15 s each, four rounds, the
design's 20 Hz read): with the handles 1.5 points **lower** over all processors (rounds from -7.3
to +5.3), and no processor more than 0.22 points higher. **No cost was seen outside the process**;
one below a few tenths of a point cannot be ruled out on a PC that busy [inferred: 2,000 small copies
a second into one more queue; the game's own handles take the same copies whenever it runs]. A
quiet-PC run of `probe_d2.py` would bound it more tightly.

**How the build's cost is judged** (review T182): the PC's load moves every figure, so the first test
is the reader's own share, **`hid` minus `off` in the same batch, at most 0.43 points** (the
lead's 0.5 % less the quiet baseline); the 0.5 % absolute is the second test. The design's probe:
0.302 - 0.068 = 0.234 points (batch 3), 0.557 - 0.099 = 0.458 on the busy PC (batch 2).

**The build** (stage H1, T174's build) [seen 2026-12-02, 6:32 to 6:38 PM, game closed, MOZA Cockpit
running]: the same way, four side by side, the built `riginput.HidBackend` in a real `Service` from
an export of the worktree (`.claude/scbot/notes/T174/build/measure_hid.py`, outputs in `batch1/`):

| Run | CPU, % of one core | Private working set | Reads a second | Over `off` |
| --- | --- | --- | --- | --- |
| No reader (`off`) | 0.052 | 23.5 MB | 0 | - |
| A stand-in backend at 20 Hz | 0.109 | 23.6 MB | 40 | 0.057 |
| **HID, both devices** | **0.177** | 23.7 MB | 40 | **0.125** |
| **HID, the AB6 under product id 0xFFFF** (30 lookups in the 300 s) | **0.156** | 23.7 MB | 20 | **0.104** |

**Again after fix round 1** (review T188's confirmation, 2026-12-02, 8:01 to 8:07 PM, game closed, the PC busy with another review's browser tests, 31 % average CPU): `off` 0.042, stand-in 0.083, **HID both 0.245 (0.203 over `off`)**, HID with the AB6 absent 0.078; errors 0, 12,360 of 12,392 batches full, 6 handles opened and 6 closed, the poll interval's 95th percentile 63 ms and maximum 297 ms (the busy PC). So 0.18 to 0.25 % of one core by the PC's load; nothing was pressed, so the fix's walk did not run [inferred: the difference is the load].

Both under both tests (at most 0.43 points over `off`, at most 0.5 % absolute). With both devices:
both found, one lookup, no error, 396,708 reports read (12,400 reads), 12,374 of 12,400 batches full
(the normal case at 20 Hz), `HidP_GetUsages` 2 times. The counters this section asked for, read by
the measure script only: the poll interval's 95th percentile 63 ms and its maximum 78 ms (the
stand-in's the same 63 ms, max 63), so the `time.sleep` wake comes on the system tick's steps around
the 50 ms mean (6,000 intervals in 300 s). After a stop [seen, the bare check, twice in one process]:
the backend's own count of handles opened equals those closed (6 and 6, three for the AB6 run alone);
the process's handle count is 3 over its value before the start while the dropped backend object is
still referenced (its three DLL instances), back to it exactly once that object is dropped (181 to
181 on the second cycle; the first load of the DLLs in a process keeps 2 for good); 0.0 % of one core
over the 20 s after the stop.

**Not measured:** with the game running (the user's OK first, HID-INPUT item 8); a whole flight
session; the process after a stop (the build's measure step checks that its handles are gone). The
service runs at below-normal priority, so with the game loading the CPU a wake can come late and the
gap of step 6 grows: **the first game-running run records the wake interval's p95 and maximum and
the count of full batches** (counters the build adds, read only by the measure script, never in
`status`), and whether every designed open succeeded.

## 5. The tests (stage H1)

No test touches a real device: the backend's Windows calls go through its loader seam, and the tests
hand it fakes of the three DLLs, cfgmgr32, hid and kernel32, as `FakeWinmm` stands for winmm today:
Python objects with the same function names, writing into the ctypes buffers and structures they
are given (`ref._obj` for a `byref`; `ctypes.set_last_error` for the error codes).

- **`FakeCfgmgr`:** the interface paths as one multi-string (MOZA's, the Razer's 15, a
  Bluetooth-shaped one, an odd one with no ids, upper case, a second MTQ), and `CR_BUFFER_SMALL`
  once, the list growing between the size call and the list call. **`FakeHid`:** per path the
  attributes, caps, button caps (the AB6's id-18 PID caps included), the queue size
  (`HidD_GetNumInputBuffers`), `HidP_SetUsages` placing each button at a known byte and bit, and
  `HidP_GetUsages` decoding the fake report's bytes the same way; preparsed data allocated and freed
  (counted); status codes on demand. **`FakeKernel32`:** `CreateFileW` recording path, access, share and
  flags, refusing on demand (sharing violation 32, not found 2); per handle a queue of reports that
  `ReadFile` drains into the buffer (at once, or pending, or failing with 1167 on demand);
  `GetOverlappedResult`, `CancelIoEx`, `WaitForSingleObject`, `CreateEventW`, `CloseHandle`; every
  handle's open and close counted. Any function the fakes do not define raises, so a call outside the
  allowed list fails the test.
- **What the tests show** (each one able to fail):
  1. Only MOZA paths are opened, whatever the order, case or count of the others; the Razer's 15 never
     reach `CreateFileW`.
  2. Every `CreateFileW` has access 0 or `GENERIC_READ`, share read and write, and the read handle
     the overlapped flag. No function outside the allowed list is called in a whole scripted run.
  3. A path whose attributes or caps differ from its text (wrong ids, usage page 12, no page-9 caps)
     is closed and skipped; the next candidate wins.
  4. `find(names)` opens only the names given; a second `find` while one device is held opens
     nothing for it (gap b: the open count does not rise).
  5. The newest report of a button report id is the state: a batch ending in AB6 id-18 reports gives
     the last id-1 report's buttons; a batch of only id 18 keeps the last state.
  6. `HidP_GetUsages` runs only when the report's bytes change (counted).
  6a. A watched button down in a report in the middle of a batch, and up in the newest, is in that
      call's result and not the next one's: one rising edge through the thread (the "short press").
      The same with a force-feedback report (id 18) between, through the report-by-report path.
  6b. The watched bits' places come from `HidP_SetUsages` on a blank report: a fake that sets two
      bits, or none, or returns an error, fails the open (the device is not used, a lookup later
      tries again).
  7. The first report's buttons are the baseline: the MTQ resting on detent 1 (17, 22, 26, 28, 30,
     43, 49) gives no press through the settle window; a detent turn after it is one press.
  8. `NOT_YET` until the first report: the settle window starts then (a device that reports only on
     change, with the knob resting, gives no press at its first report).
  9. A read failing (1167) or a pending read completing with an error: None; the thread releases
     the key; the handle and event are closed, the preparsed data freed; a lookup 10 s later
     reopens it and takes a new baseline.
  10. `close()` at the end of the thread, after a stop and after an exception in the loop: every
      handle opened is closed, every preparsed data freed; a pending read is cancelled and waited for before its handle closes.
  11. `release` and `close` twice are harmless; a `release` of an unknown key is a no-op.
  12. A key is never logged or in `status` (a path with a recognizable marker, searched for in the
      log and the status text).
  13. The structures' sizes on 64-bit Python: `HIDP_CAPS` 64, `HIDP_BUTTON_CAPS` 72, `OVERLAPPED`
      32, `HIDD_ATTRIBUTES` 12 bytes [seen: the probe's definitions, which read the real devices].
  14. The fence: under `SCDASH_TEST_NO_GAME` nothing is loaded; `HidBackend()` alone loads nothing.
  15. The thread's existing tests (`TheEdges`, `TheBaseline`, `TheThread`) pass with their stand-ins
      moved to the new interface, and new ones: keys that are strings, `NOT_YET` for N polls, the
      settle window from the first state, `release` called once per drop, `close` once per run.
  16. The gate (finding 1): with the last session's joystick list already read and the game just
      appeared, the reader does not start until `follower.sessions` passes `_ro_base` **and** the
      new session's `preflight["ok"]` is not None; a service started with the game running (no
      base) starts on the log read from the top; the condition says "waiting for the game's
      joystick list" meanwhile.
  17. The loader seam (finding 2): with `ctypes.WinDLL` replaced by the refusing recorder **after**
      the module is imported, a `HidBackend()` made with no loader and asked to `find()` calls the
      recorder and nothing else; the fence variable deleted does not change that. Every load asks
      for `use_last_error=True`, and no code names `ctypes.windll` (a static check).
  18. The fakes check signatures (finding 3): each fake function refuses its first call unless the
      backend set its `argtypes` and `restype`, with pointer-width types for handles and pointers
      (compared with `hidlib.py`'s).
  19. One report id (finding 4): a fake device whose watched buttons lie in two report ids' caps
      fails the open with the fixed words, no path in the message or the log; the next candidate is
      tried.
  20. The cancel (finding 5): with both devices' reads pending and a fake whose cancel completes
      late, `close()` calls `CancelIoEx` for both before waiting on either, waits at most 0.5 s in
      all, keeps the records (event handle open) of a cancel that never completes, and with
      `MAX_LEAKED` records kept a `find()` opens nothing.
  21. No second handle (finding 6): a `find()` that opens the MTQ and then raises, then a `find()`
      for both: the MTQ's open count stays 1 and its key is the one held.
  22. The next read in the same poll (finding 7): a pending read completing between two polls is
      taken and followed by a new `ReadFile` in the same `buttons()` call (the fake counts reads).
  23. One thread (finding 10): `buttons()` and `release()` with an unknown key give None and do
      nothing, and raise nothing that carries a path.
- **Mutations to run** (each must be caught): the path filter removed (every path opened); the
  share mode without write; `release` not called on a drop; `close` not called at the end; the
  settle window from the acquire again; `NOT_YET` treated as a failure; the report-id check
  removed; the newest report taken from the front of the batch; `find` reopening a held device; the
  game gate removed; the gate's session rule removed (the preflight alone); a `HidD_GetInputReport`
  call added to `buttons()`; the batch's seen buttons dropped (only the newest report); the seen
  buttons not forgotten after a call; the loader bound at import (`loader=ctypes.WinDLL`);
  `use_last_error` dropped; the one-report-id check removed; the waits made one per device before
  the next cancel; the event handle closed with a cancel still pending; the leak bound removed; a
  second open for a name held; the next `ReadFile` left to the next poll.

## 6. Presses made while another window is in front (Q-H1, the user's)

**Decided: A, "Show unknown"** (the user, 2026-12-02, about 5:52 PM, through the lead).

HID reads every press, wherever the focus is. Whether Star Citizen acts on the stick and throttle
while it is not the foreground window is not known [verify: `../../CLAUDE.md`, "Only the user can
check", "Stick and throttle while another window has the keyboard"]. The options as put:

| Option | What the indicator does with a press made while another window is in front | Cost |
| --- | --- | --- |
| **A. Unknown (recommended)** | the operator part becomes unknown (the cell shows `SCM` or `NAV` alone) until the next press made with the game in front | a gap instead of a guess (VW-5); two user32 calls at each rising edge, never per poll |
| B. Count it (today) | applied as if the game took it | wrong whenever the game ignores background input |
| C. Drop it | ignored | wrong whenever the game takes background input |

Once the user's check says whether the game takes them, A may become B or C. Built as stage H2:
at each rising edge the reader's thread reads the foreground window's process id
(`GetForegroundWindow`, `GetWindowThreadProcessId`; no handle to any process) and queues it with the
edge; the service compares it with the game's process ids from its own process check (a
`game_pids` beside `ProcessProbe.launcher_pids`, from the same snapshot); `operatormode` gets an
event for "a press outside the game". Not built in H1; H1 leaves room for it (edges are made in
`_run`, and the queued pairs become triples). H2 holds to these four rules (review T182):

1. **No foreground window** (`GetForegroundWindow` gives null, as on a desktop switch) counts as
   outside the game, and so does a game whose process ids are not known yet.
2. **The event acts like `Tracker.reset`:** the operator part becomes unknown, and "until the next
   press made with the game in front" means the table's normal path from unknown: a knob detent
   sets a mode again, while a toggle press (AB6 4, or 24 in Mining) from unknown stays unknown, as
   `operatormode`'s table already says.
3. **user32 goes through the same loader seam** as the HID DLLs (resolved at first use,
   `use_last_error=True`), with a pointer-size `HWND` (`restype` `c_void_p`) and
   `GetWindowThreadProcessId(hwnd, byref(DWORD))`.
4. **No process id reaches a log line or `status`:** only a count of presses made outside the game.

**Built (stage H2, T189, 2026-12-02 evening; not yet reviewed).** As above, in four places:

- **The backend's sixth member, `foreground()`** (`HidBackend`): `GetForegroundWindow`, and only
  when it gives a window, `GetWindowThreadProcessId(hwnd, byref(DWORD))`; the id, or None for no
  window, a thread id of 0 (the window gone between the two calls) or an id of 0. user32 is loaded
  at the first look, not at the first `find()`, through the backend's `loader` (None: `ctypes.WinDLL`
  looked up then), with `use_last_error=True`, its two signatures in `_SIGNATURES["user32"]` (HWND
  `c_void_p` both ways). No window or process handle is opened, nothing is sent. `FencedBackend`'s
  gives None and loads nothing. A backend without the member (a test's stand-in) gives None.
- **The thread** (`RigReader._loop`, `_look`): at a poll that found one or more rising edges, one
  look, and every edge of that poll is queued with it: `take()` gives `(device, button, pid)`. A look
  that raises is counted in `errors` and gives None; anything but a positive int is None. `looks`
  counts them, for the tests and a measurement only.
- **The probe** (`ProcessProbe.game_pids`): the ids of the processes with the game's name, from the
  same snapshot as the game check (and the launcher's ids), a tuple; None from the start of each look
  until it has read the list, so a failed look leaves None.
- **The service** (`_rig_turn`): each press whose id is among the probe's last `game_pids` takes the
  table's step; any other (an id not the game's, None, or game ids not known: no look, an empty
  look, a probe without the field) calls `Tracker.outside()`, which is `reset()`, and is counted in
  `status`'s `rig_input.outside` (since the service started). The first such press of a run of the
  game logs one INFO line with fixed words and no id.

Decided in the build (*the builder's*, open to review):

- **One look per poll with edges, not one per edge.** The edges of one poll were found at one
  moment (the same `ReadFile` batch), so a second look would read the same window; a quick knob
  turn handed on as two edges costs one look. Calls: at most two per edge, none at a poll without an
  edge.
- **The look is taken when the poll finds the edge,** up to a poll after the press (about 50 ms;
  more when a wake is late, §3.3 step 6). A window switch inside that time is read as the window
  of the press. Accepted: a press and a switch of window within 50 ms is not a usual input
  [inferred].
- **`outside` counts since the service started**, not per run of the game; the log line is once a
  run of the game (its flag cleared where the condition lines' count is, at a new run).
- **Rule 2 taken literally:** every press made outside makes the mode unknown, also one whose step
  would not have changed it (AB6 24 outside Mining, or the detent of the mode already shown). A
  narrower rule ("unknown only when the press would have
  changed the mode") would keep a known mode through a background press of the rocker center; not
  built: §6's rule 2 says "acts like `Tracker.reset`".

**Tests** [seen 2026-12-02, game closed]: `test_riginput.py` (`TheForegroundLook`, `TheLookOverFakes`:
the look at a poll with an edge and at no other, one for a poll's edges, user32 at the first look
through the seam with the signatures above, no window, a failed call, an id of 0, a look that
raises; `TheSeam.test_17` and `TheFence` for the seam and the fence) and `test_riginput_service.py`
(`PressesOutsideTheGame`, `TheProbesGameIds`: a knob press in front sets the mode, one outside makes
it unknown and a detent in front sets it again, a toggle from unknown stays unknown, no window and
unknown game ids count as outside, the turn's order, no id in `status`, the log or `state.json` and a
count in `status`, the real reader with its look; the probe's ids from its one snapshot). Every new
test fails on H1's code but `test_no_call_without_an_edge`, which H1 passes by never looking (it
holds the mutation "a look at every poll"); `.claude/scbot/notes/T189/new_tests_on_h1.txt`. The two
files: 123 tests. **Mutations:** 29 of H2 and H1's 33 again, each alone in a scratch copy, every one
caught (`dashboard/CLAUDE.md`, "Stage H2's rules"; `.claude/scbot/notes/T189/mutate.py`).

**The cost** [seen 2026-12-02, 8:51 PM, game closed; `.claude/scbot/notes/T189/time_look.py` and
`timing.txt`]: nothing at a poll without an edge (no call is made). The two calls alone, real, through
the backend's own user32 instance: `GetForegroundWindow` 0.22 us, `GetWindowThreadProcessId` 0.52
us (on the desktop window: in the shell the measure ran from, `GetForegroundWindow` gave no window
every time, so a real foreground window could not be read there [seen by T201: the screen saver was
the input desktop; GetForegroundWindow gives null while the screen saver or the lock screen is up]); so
a look is about 1 us with its Python. On the fakes, the thread's poll: 1.57 us at rest with or
without the look, 2.20 us with an edge every other poll and no look, 2.49 us with the look (about
0.6 us of Python a look). **A turn of the knob** from detent 1 to 5 is four edges, so at most four
looks, about 4 us of CPU in all (one look when the turn comes in one batch), against about 140 us
for one poll of the HID read itself (§4, probe G). No change to §4's figures follows.

That the game's window belongs to the process the probe names (`StarCitizen.exe`), so a press made
with the game in front counts as in front, is [seen 2026-12-02 8:00:59 to 8:14:05, T008's focus log].
Still to see, by the user (the first flight with `rig_input` on): with the reader on, `outside` stays
0 through a flight where every press is made with the game in front (`python dashboard/scdash.py
status --json`, `rig_input.outside`).

## 7. Stages

| Stage | What | Needs first | Files |
| --- | --- | --- | --- |
| H1 | §3 and §5: the interface change, `HidBackend`, the thread's changes, the game gate, `WinmmBackend` removed, the tests, the measure step, the docs rows | this file reviewed (T182) | `scdash/riginput.py`, `scdash/service.py` (`_rig_turn` with the gate, reading `_ro_base` and `reader.follower.sessions`; `_rig_condition_of`; `_rig_note`), `tests/test_riginput.py`, `tests/test_riginput_service.py`, `../../CLAUDE.md` (module map rows, "The rig's inputs"), `MODES.md` (where it stands, §5's table) |
| The hands-on check (review T182, finding 9) | Before any flight, game closed: the lead runs `.claude/scbot/notes/T174/handson_probe.py` (read only, shared, nothing sent; it prints the decoded buttons) while the user turns the MTQ knob through its five detents and back, and presses AB6 4 and 24, slow and in quick taps. Both decode paths are then seen on real presses: the newest state (`HidP_GetUsages`) and the seen bits (`HidP_SetUsages`' places). No probe has yet read a pressed button through HID | H1 built (the probe itself needs nothing of it) | none |
| H2 | §6 ("Show unknown"); built (T189), not yet reviewed | H1 on `main` (`32d7d43`) | `scdash/riginput.py`, `scdash/operatormode.py`, `scdash/service.py` (the rig block, `ProcessProbe.game_pids`), the two test files, `STATE.md`, this file, `MODES.md`, `../../CLAUDE.md` |
| The user's | `rig_input.enabled` true in the live config, a flight, and their word that the stick and throttle worked and the cell followed the knob; the first game-running run's counters (§4) | H1, the hands-on check (and M3 for the cell) | the live config, with the user's OK |

## 8. How it will be attacked

A reviewer tries first: the gate with the last session's joystick list in the state when the game
appears; a test that patches `ctypes.WinDLL` after import and still reaches the real DLL; a path
that names the MOZA ids but is another collection (usage page 12) or
holds a wrong vendor in its attributes; the Razer's paths in any order and case; a `find` while one
device is held (the open count); a read that goes pending and then completes with an error; a thread
stopped while a read is pending (the buffer must outlive it); a factory that raises, a `find` that
raises after opening one device (closed at the end?); a batch of only force-feedback reports; a
report whose `HidP_GetUsages` fails; the settle window at a reacquire whose first state is late; any
`CreateFileW` with write access; any call that sends the device something; a key reaching a log line
or `status`; the reader starting before the game's joystick list; the measure run with one device
absent (the lookups' cost).

## 9. Decisions

| # | Question | Recommendation (first) | Other options and what they cost | Answer |
| --- | --- | --- | --- | --- |
| Q-H1 | Presses while another window is in front (§6) | A: unknown until the next press in the game | B count (wrong if the game ignores them), C drop (wrong if it takes them) | **A, "Show unknown"** (the user, 2026-12-02, about 5:52 PM); built as H2 |
| D1 (*mine*) | The read | one overlapped `ReadFile` per device per poll; the newest report is the state, and every queued report's watched bits count | §2's table | - |
| D1b (*mine*) | The lookup | cfgmgr32's interface list, every 10 s while a device is missing | SetupAPI (2.4 times the CPU, probe E); device arrival notifications (`CM_Register_Notification`: a callback thread, more to test, for 1.3 ms every 10 s) | - |
| D2 (*mine*) | Poll rate | 20 Hz with the batch's seen buttons | 60 Hz newest-only (winmm's rate: about 0.6 to 0.9 % in a service, §4); 30 Hz (a gap of about 1 ms, 0.44 to 0.55 % without the scan); 10 Hz (0.25 to 0.30 %, but a gap of about 68 ms, which a quick tap can fall in) | - |
| D3 (*mine*) | Settle window | 0.5 s from the first state | from the acquire (today: a late first state would make a press) | - |
| D4 (*mine*, amended after T182) | The game gate | start once a log session that began after the game appeared has logged its joystick list (§3.5) | the joystick list alone (opened on the last session's list: T182 finding 1); none (our handle can be open before the game's) | - |
| D7 (the lead's) | `HidD_SetNumInputBuffers` | not in H1; the change to try only if the hands-on check or the game-running run shows a missed press or late wakes (§3.3 step 6) | 64 to 128 on our handle (closes the gap; whether the setting is our handle's alone is not established) | not in H1 (the lead, 2026-12-02) |
| D8 (*mine*, changed in fix round 1) | Two presses in one poll | since fix round 1, every report's watched buttons in order: two presses whose release the read got are two edges; what the full queue dropped stays unseen (§3.3 step 7). Before: one edge, the batch's seen bits ORed | every report parsed (2,000 parses a second while the stick moves) | - |
| D5 (*mine*) | `WinmmBackend` | removed | kept and carried through the interface change, never to run | - |
| D6 (*mine*) | The cost target | the lead's 0.5 % of one core, kept: the design measured 0.29 to 0.30 % four side by side as T171 ran, 0.56 % on a busier PC six side by side | - | - |

## 10. Considered and rejected

- A read always pending with a thread waiting on it, Raw Input, Windows.Gaming.Input, and
  `HidD_GetInputReport`: §2.
- `HidD_SetNumInputBuffers(2)` to keep the queue short: not needed (one read drains 32). A larger
  queue (64 to 128) is not rejected but held back (D7): the change to try if a press is ever seen
  missed. hidapi sets 64 on every device it opens [ref: hidapi `windows/hid.c`, read 2026-12-02],
  which suggests a setting of the handle alone, but Microsoft's pages do not say so.
- Every report parsed with `HidP_GetUsages`, to see presses shorter than a poll: about 2,000 parses
  a second while the stick moves (every AB6 report then differs). The watched bits' places, found once
  with `HidP_SetUsages`, give the same at a few slices a poll (§3.3).
- Only the newest report at each poll, at winmm's 60 Hz: what the first probe did; it misses nothing
  of 17 ms or more, but the 60 Hz loop alone was over the target (§4).
- An outside library (hidapi, pywinusb): the standard library covers it, and an outside package
  needs the user's yes and a build from source (memory `build-from-source-no-binaries`).
- Gating each press on the game's window here, in H1: it is the user's decision (§6).
