"""The frame capture (T619 stage F2): the game's frames, one row a second, into a run file.

`FrameCapture` follows one process through a frame source and writes the run file of the design
(`.claude/scbot/notes/T619/briefs/FRAMES-DESIGN.md`; the reader is `frames.py`): a `head` line, `place`
lines, one `s` row per second in which the process started at least one frame, and an `end` line. The
service owns one capture (stage F3 wires it); this module imports nothing of the service's or of
`frames.py`: the row maker, `frames.second_row` in the service, is passed in. (The GPU memory sampler
imports `sysstats` when it first reads, for its NVML reader: *GPU memory* below.)

**The source** has three calls and is only ever called from the capture's own thread: `open(pid)`
starts following the process or raises `SourceUnavailable(words)`; `frames()` returns the frames that
arrived since the last call as `(start_time_s, frame_ms, cpu_busy_ms, cpu_wait_ms, gpu_busy_ms, shown)`
tuples, `start_time_s` in Unix seconds, or raises `SourceEnded` once the process has ended and its last
frames were handed over; `close()` lets go of everything and may be called at any point, more than
once. Its class attribute `name` is the head line's `source` ("pmapi"). `PmApiSource` is the source
over PresentMon's SDK. A source may have a fourth call, `memory_samples()` (*GPU memory* below).

**The thread** (one per run, "scdash-frames") polls the source every POLL_S, puts each frame in the
whole second of its own start (rows arrive in batches about a second apart, once 5 s apart
[seen, T620, 2026-12-11]: arrival time says nothing), and once every WRITE_S appends the rows of the
finished seconds. A second is finished when a frame has been seen that started SETTLE_S seconds after
it ended, or HOLD_S seconds of wall clock after it ended (a process that stops drawing). A frame for a
second already written is dropped and counted (`late`). `place(code, name, seat)` may be called from any
thread: its line is queued with the time of the call and written in order with the rows (after every
row of an earlier second, before every row of its own second or later). Every line is one JSON object,
ASCII, LF, appended with `os.write` to a file opened `O_EXCL | O_APPEND` (no buffer to flush); the file
is synced and closed at the end. A frame that is not six values, a time that is not a finite number, a
frame time of 0 or less, or a start more than FUTURE_S in the future is dropped and counted (`bad`); a
second the row maker refuses is left out and counted (`row_errors`). The three counts are logged once
at the end of the run when not zero.

**The end** (the `end` line's `why`): `stop(why)` with the caller's words ("game gone", "switched off",
"service stop"); the source ending by itself ("game gone"); the source raising (`"source failed:
<words>"`, also when `open` raises `SourceUnavailable`); three failed writes in a row (`"write
failed"`); the file reaching MAX_BYTES (`"size limit"`; END_RESERVE bytes are kept for the end line);
any other error in the thread (`"capture failed: <words>"`, a fault of this module, which the design's
list does not name). Nothing raises out of the thread, and nothing restarts by itself: the next game
start is the next try. `stop` lets the thread poll the source for DRAIN_S more (the last frames of a
process that has just ended arrive up to ~1.5 s late [seen, T620]), waits STOP_WAIT_S for it, and when
the thread is held inside the source, writes the rest and the `end` line itself: it returns within
STOP_LIMIT_S (under 2 s). The source is then closed by the thread when its call returns.

**The folder**: the run file is `run-<UTC start>.jsonl` (`run-2026-12-12T03-30-05Z.jsonl`), with `-1`,
`-2`, ... before `.jsonl` when the name exists. When a run opens, its thread first removes the run files
older than MAX_AGE_DAYS, then the oldest while more than KEEP would be left with the new one: only
plain files whose name starts `run-` and ends `.jsonl` in the folder itself, never a link or a folder,
never the open run, and a file that cannot be removed is left for the next run. A folder that is a link
or a junction is refused.

`recent()` (T658 stage S1, for the stats panel) is the open run's newest rows as the row maker made
them, at most RECENT_ROWS, oldest first: a copy of a ring filled where `_collect` makes each row, so it
reads nothing from the file and changes nothing in it; `[]` before the first run and once a run has
ended.

**GPU memory** (T684, 2026-12-13): a source that has `memory_samples()` returns from it the samples
taken since the last call, oldest first, as `(second, used_mib, total_mib)`, whole numbers, `second` in
Unix seconds. The thread asks for them at each poll, never under `wlock`, and writes one `vram` line a
sample, `{"k":"vram","t":<second>,"used":<MiB>,"total":<MiB>}`, in order with the rows exactly as a
place line: after every row of an earlier second, before the row of its own second (a place line first
when both have the same second). A sample that is not three whole numbers (the total above 0), or that
is not later than the last one queued, is dropped and counted (`bad_mem`); a `memory_samples()` that
raises is said once and not asked again in that run. A source without it (the tests' fakes, the
service's fenced source) gives no `vram` line, and its run file is as before. `PmApiSource` has it: at
the end of a good `open` it starts a `MemorySampler`, a thread of its own ("scdash-frames-vram") that
reads the GPU memory used once each whole second of the wall clock (MEM_OFFSET_S after it) through the
stats panel's NVML reader (`sysstats._Nvml`: NVIDIA's `nvml.dll` from System32 by its full path, device
0; `nvmlDeviceGetMemoryInfo`, the card's memory in use by every program, not the game's share), so a
slow, failing or missing NVML never holds up the frames; `close` asks it to end and does not wait. One
call a second, about 0.2 ms [seen, the stats plan's probe, 2026-12-12]. When a run with rows ends with
no `vram` line from a source that has the call, one log line says why (`memory_words()`). The reader
(`frames.py`) joins each sample to the rows.

`status()` is `{"state", "since", "run", "rows", "words"}`: "capturing" (since the start), "idle"
(before any run, or since a run ended by `stop` or by the game's end), "unavailable" (the source's
`open` raised `SourceUnavailable`; `words` are its words) or "failed" (any other end; `words` are the
`end` line's `why`, or why the file could not be made). `run` is the current or last run file's name,
`rows` its `s` rows so far.

**No handle to the followed process** is opened here (DECISIONS SV-6): PresentMon's own service
follows the process by its id, and its exit is read from the system's process table
(`ProcessWatch`, `winutil.process_table`).

Standard library only, `winutil.process_table` (imported when a watch first looks), and `sysstats._Nvml`
(imported by `nvml_memory` when the GPU memory sampler first reads).
"""
import collections
import json
import math
import os
import stat
import struct
import threading
import time
from pathlib import Path

MAX_BYTES = 16 << 20        # one run file, its `end` line included
END_RESERVE = 256           # bytes kept under MAX_BYTES for the `end` line
KEEP = 200                  # run files kept in the folder, the open one included
MAX_AGE_DAYS = 30           # a run file older than this (by its last write) is removed when a run opens
FAILED_WRITES = 3           # failed writes in a row that end a run
POLL_S = 0.25               # seconds between calls to the source
WRITE_S = 1.0               # seconds between appends
SETTLE_S = 1                # a second is finished once a frame started this long after it ended ...
HOLD_S = 30                 # ... or this long of wall clock after it ended
FUTURE_S = 10               # a frame starting further ahead of the wall clock than this is dropped
DRAIN_S = 1.0               # after `stop`, how long the thread keeps polling the source
STOP_WAIT_S = 1.8           # how long `stop` waits for the thread
STOP_LIMIT_S = 1.95         # `stop`'s whole time
MAX_NAME_TRIES = 1000       # names tried for one run file (-1 ... -999)
EXIT_CHECK_S = 1.0          # seconds between looks at the process table for the followed process's exit
RECENT_ROWS = 300           # `recent()`: the newest rows of the open run kept in memory (T658 stage S1)
MEM_OFFSET_S = 0.05         # MemorySampler (T684): a sample is taken this long after each whole second of the wall clock
MEM_RETRY_S = 60.0          # ... a reader that could not be made, or was let go, is made again no sooner than this
MEM_FAILS = 3               # ... reads in a row that give nothing before the reader is let go
MEM_KEEP = 600              # ... samples held for the capture at most (it takes them every POLL_S)
MIB = 1 << 20

OPEN_FLAGS = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | getattr(os, "O_BINARY", 0)
              | getattr(os, "O_NOINHERIT", 0))

# The two calls to the disk a test may hold up or fail (looked up at each call).
_os_open = os.open
_os_write = os.write

NORMAL_ENDS = ("game gone", "switched off", "service stop")


class SourceUnavailable(Exception):
    """The source cannot follow the process: PresentMon or its service missing, the process not
    followed. The words say which."""


class SourceEnded(Exception):
    """The followed process has ended and its last frames were handed over."""


def _describe(e):
    words = str(e).strip()
    return "%s: %s" % (e.__class__.__name__, words) if words else e.__class__.__name__


def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0)
                                             & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _whole(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _line(obj):
    """One line of the run file: compact JSON, ASCII, LF. Raises ValueError for NaN or infinity."""
    return (json.dumps(obj, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def run_name(t, n=0):
    """`run-<UTC>.jsonl` for whole second `t`, with `-<n>` before `.jsonl` for n > 0."""
    stem = "run-%sZ" % time.strftime("%Y-%m-%dT%H-%M-%S", time.gmtime(t))
    return "%s%s.jsonl" % (stem, "-%d" % n if n else "")


def is_run_name(name):
    """True for a name the sweep may remove: `run-*.jsonl`."""
    return name.startswith("run-") and name.endswith(".jsonl")


class _Run:
    """One run: its file and what the thread holds of it. `wlock` is held while the file is written or
    the open seconds change; it is never held during a call to the source."""

    def __init__(self, fd, path, start, pid):
        self.fd, self.path, self.name = fd, path, path.name
        self.start, self.pid = start, pid
        self.wlock = threading.Lock()
        self.wake = threading.Event()
        self.places = collections.deque()       # (t, line) waiting for their rows
        self.open = {}                          # second -> [(frame_ms, cpu_busy, cpu_wait, gpu_busy, shown)]
        self.newest = None                      # the latest frame start seen
        self.written = None                     # every row and place through this second is on disk
        self.rows = self.frames = self.bytes = 0
        self.fails = 0
        self.unwritten = b""                    # what a failed write left, tried again first
        self.late = self.bad = self.row_errors = 0
        self.mem = collections.deque()          # (t, line) GPU memory lines waiting for their rows (T684)
        self.mem_last = None                    # the last sample's second queued
        self.mem_lines = self.bad_mem = 0
        self.mem_off = False                    # memory_samples() raised: not asked again in this run
        self.stop_why = None
        self.ended = False
        self.thread = None
        self.recent = collections.deque(maxlen=RECENT_ROWS)    # the rows made, under the capture's `_lock`


class FrameCapture:
    """The capture: one run at a time, each on its own thread. See the module's docstring.

    `folder`: where run files go. `log`: a `logging.Logger` (or None). `make_row(t, frames)`: the row
    maker, called with a whole second and a list of `(frame_ms, cpu_busy_ms, cpu_wait_ms, gpu_busy_ms,
    shown)` tuples; it returns the `s` row (a dict) or None. `source_factory()`: makes a source; its
    `name` attribute is the head line's `source`. `clock` (wall time) and `mono` (a monotonic clock)
    are for tests."""

    def __init__(self, folder, log, make_row, source_factory, clock=time.time, mono=time.monotonic):
        self.folder = Path(folder)
        self._log = log
        self._make_row = make_row
        self._factory = source_factory
        self._clock = clock
        self._mono = mono
        self._lock = threading.Lock()           # the fields below and a run's `stop_why`; never held during I/O
        self._run = None                        # the current or last run
        self._state = "idle"
        self._since = None
        self._words = None
        self._starting = False
        self._said = set()

    # -- what the service calls -------------------------------------------------------------------

    def start(self, pid, head=None):
        """Open a run file for process `pid`, write its `head` line and start the thread. `head` gives
        the `settings`, `picture` and `rules` of the head line (each null when missing). True when a run
        began; False when one is still running or the file could not be made (then `status()` says
        why)."""
        if isinstance(pid, bool) or not isinstance(pid, int) or not 0 < pid < 1 << 32:
            self._say("frame capture: not started, %r is not a process id", pid)
            return False
        with self._lock:
            if self._starting or (self._run is not None and not self._run.ended):
                self._say("frame capture: not started for process %d, a run is still open", pid)
                return False
            self._starting = True
        try:
            return self._start(pid, head)
        finally:
            with self._lock:
                self._starting = False

    def _start(self, pid, head):
        wall = self._clock()
        start = int(math.floor(wall))
        head = head if isinstance(head, dict) else {}
        fields = {"k": "head", "v": 1, "start": start, "pid": pid,
                  "source": str(getattr(self._factory, "name", "unknown"))}
        for key in ("settings", "picture", "rules"):
            value = head.get(key)
            try:
                _line(value)
            except (TypeError, ValueError):
                self._say("frame capture: the head's %s cannot be written as JSON, written as null", key)
                value = None
            fields[key] = value
        try:
            fd, path = self._create(start)
        except OSError as e:
            with self._lock:
                self._state, self._since = "failed", start
                self._words = "the run file could not be made (%s)" % _describe(e)
            self._say("frame capture: %s", self._words)
            return False
        run = _Run(fd, path, start, pid)
        ok = self._write(run, _line(fields))
        run.thread = threading.Thread(target=self._main, args=(run,), name="scdash-frames", daemon=True)
        with self._lock:
            self._run = run
            self._state, self._since, self._words = "capturing", start, None
        if not ok:
            with run.wlock:
                self._end(run, "write failed", "failed")
            return False
        run.thread.start()
        return True

    def place(self, code, name, seat):
        """Queue a `place` line, with the time of the call, to be written in order with the rows. Any
        thread; does nothing when no run is open. `code` and `name` are strings or None, `seat` True,
        False or None."""
        t = int(math.floor(self._clock()))
        with self._lock:
            run = self._run
            if run is None or run.ended or run.stop_why is not None:
                return
        line = {"k": "place", "t": t,
                "code": code if isinstance(code, str) else None,
                "name": name if isinstance(name, str) else None,
                "seat": seat if isinstance(seat, bool) else None}
        run.places.append((t, _line(line)))

    def stop(self, why):
        """End the open run with `why`: the rows of the open seconds, then the `end` line; the source is
        closed and the file synced and closed. Returns within STOP_LIMIT_S. Does nothing when no run is
        open, when the run has ended by itself, or when a stop is already under way."""
        t0 = self._mono()
        with self._lock:
            run = self._run
            if run is None or run.ended or run.stop_why is not None:
                return
            run.stop_why = str(why)
        run.wake.set()
        if run.thread is not None and run.thread.is_alive():
            run.thread.join(max(0.0, STOP_WAIT_S - (self._mono() - t0)))
        if run.thread is not None and run.thread.is_alive():
            left = STOP_LIMIT_S - (self._mono() - t0)
            if run.wlock.acquire(timeout=max(0.01, left)):
                try:
                    if not run.ended:
                        self._say("frame capture: the source did not answer in %.1f s; the run is ended "
                                  "without it", STOP_WAIT_S)
                        self._end(run, run.stop_why, "idle")
                finally:
                    run.wlock.release()

    def recent(self):
        """The open run's rows made so far, newest last, at most RECENT_ROWS (each the row maker's dict,
        not to be changed); [] before the first run and once a run has ended. Any thread."""
        with self._lock:
            run = self._run
            if run is None or run.ended:
                return []
            return list(run.recent)

    def status(self):
        with self._lock:
            run = self._run
            return {"state": self._state, "since": self._since,
                    "run": run.name if run is not None else None,
                    "rows": run.rows if run is not None else 0,
                    "words": self._words}

    # -- the thread -------------------------------------------------------------------------------

    def _main(self, run):
        source = None
        try:
            try:
                self._sweep(run.name)
            except Exception as e:                                      # noqa: BLE001
                self._say("frame capture: the sweep of old run files failed (%s)", _describe(e))
            try:
                source = self._factory()
                source.open(run.pid)
            except SourceUnavailable as e:
                words = str(e).strip() or "the frame source is unavailable"
                self._end_locked(run, "source failed: " + words, "unavailable", words)
                return
            except Exception as e:                                      # noqa: BLE001
                self._end_locked(run, "source failed: " + _describe(e), "failed")
                return
            self._loop(run, source)
        except Exception as e:                                          # noqa: BLE001
            self._end_locked(run, "capture failed: " + _describe(e), "failed")
        finally:
            if source is not None:
                try:
                    source.close()
                except Exception as e:                                  # noqa: BLE001
                    self._say("frame capture: closing the source failed (%s)", _describe(e))
            if run.late:
                self._say("frame capture: %s: %d frames came after their second was written", run.name, run.late)
            if run.bad:
                self._say("frame capture: %s: %d frames were not usable", run.name, run.bad)
            if run.row_errors:
                self._say("frame capture: %s: %d seconds refused by the row maker", run.name, run.row_errors)
            if run.bad_mem:
                self._say("frame capture: %s: %d GPU memory samples were not usable", run.name, run.bad_mem)
            if source is not None and hasattr(source, "memory_samples") and run.rows and not run.mem_lines:
                self._say("frame capture: %s: no GPU memory was recorded (%s)", run.name, _memory_words(source))

    def _loop(self, run, source):
        next_write = self._mono() + WRITE_S
        stop_at = None
        while True:
            ended = False
            try:
                got = source.frames()
            except SourceEnded:
                got, ended = (), True
            except Exception as e:                                      # noqa: BLE001
                self._end_locked(run, "source failed: " + _describe(e), "failed")
                return
            mem = self._samples(run, source)
            with run.wlock:
                if run.ended:
                    return
                self._take(run, got)
                self._take_mem(run, mem)
                with self._lock:
                    why = run.stop_why
                if ended:
                    self._end(run, why or "game gone", "idle")
                    return
                now = self._mono()
                if why is not None:
                    if stop_at is None:
                        stop_at = now
                    if now - stop_at >= DRAIN_S:
                        self._end(run, why, "idle")
                        return
                elif now >= next_write:
                    next_write = now + WRITE_S
                    self._flush(run)
                    if run.ended:
                        return
            run.wake.wait(POLL_S)
            run.wake.clear()

    def _take(self, run, got):
        """Put the source's frames in the seconds of their start (under `wlock`)."""
        if got is None:
            return
        horizon = self._clock() + FUTURE_S
        for f in got:
            try:
                start, frame_ms, cpu_busy, cpu_wait, gpu_busy, shown = f
            except (TypeError, ValueError):
                run.bad += 1
                continue
            if not (all(_finite(v) for v in (start, frame_ms, cpu_busy, cpu_wait, gpu_busy))
                    and frame_ms > 0 and start <= horizon):
                run.bad += 1
                continue
            second = int(math.floor(start))
            if run.written is not None and second <= run.written:
                run.late += 1
                continue
            run.open.setdefault(second, []).append(
                (float(frame_ms), float(cpu_busy), float(cpu_wait), float(gpu_busy), bool(shown)))
            if run.newest is None or start > run.newest:
                run.newest = start

    def _samples(self, run, source):
        """The source's GPU memory samples since the last call (outside `wlock`): () when it has no
        `memory_samples`, or once that raised in this run (said once)."""
        take = getattr(source, "memory_samples", None)
        if take is None or run.mem_off:
            return ()
        try:
            got = take()
            return list(got) if got else ()
        except Exception as e:                                          # noqa: BLE001
            run.mem_off = True
            self._say("frame capture: %s: the GPU memory samples could not be read (%s); none more in this run",
                      run.name, _describe(e))
            return ()

    def _take_mem(self, run, samples):
        """Queue a `vram` line per usable sample (under `wlock`); count the others in `bad_mem`."""
        for s in samples:
            try:
                t, used, total = s
            except (TypeError, ValueError):
                run.bad_mem += 1
                continue
            if not (_whole(t) and _whole(used) and _whole(total) and total > 0
                    and (run.mem_last is None or t > run.mem_last)):
                run.bad_mem += 1
                continue
            run.mem_last = t
            run.mem.append((t, _line({"k": "vram", "t": t, "used": used, "total": total})))
            run.mem_lines += 1

    def _due(self, run, upto, items):
        """Move the queued place and `vram` lines whose time is at or before `upto` (None: every one) to
        `items`, oldest first, a place line before a sample of the same second (under `wlock`)."""
        while True:
            ready = [q for q in (run.places, run.mem) if q and (upto is None or q[0][0] <= upto)]
            if not ready:
                return
            items.append((min(ready, key=lambda q: q[0][0]).popleft()[1], None))

    def _through(self, run):
        """The last finished second: every second through it can be written."""
        by_wall = int(math.floor(self._clock())) - 1 - HOLD_S
        if run.newest is None:
            return by_wall
        return max(by_wall, int(math.floor(run.newest)) - 1 - SETTLE_S)

    def _collect(self, run, final):
        """The lines due (under `wlock`): [(bytes, frames)], frames None for a place line."""
        through = None if final else self._through(run)
        items = []
        for second in sorted(s for s in run.open if final or s <= through):
            self._due(run, second, items)
            frames = run.open.pop(second)
            try:
                row = self._make_row(second, frames)
                data = _line(row) if row is not None else None
            except Exception as e:                                      # noqa: BLE001
                run.row_errors += 1
                self._say_once("row:" + e.__class__.__name__, "frame capture: the row maker refused a second (%s)",
                               _describe(e))
                data = None
            if data is not None:
                items.append((data, len(frames)))
                with self._lock:
                    run.recent.append(row)
        self._due(run, None if final else through + 1, items)
        if not final:
            run.written = through if run.written is None else max(run.written, through)
        return items

    def _append(self, run, items):
        """Write the lines (under `wlock`), keeping END_RESERVE under MAX_BYTES. Returns "size limit" when
        lines had to be left out, else None."""
        room = MAX_BYTES - END_RESERVE - run.bytes - len(run.unwritten)
        kept, cut = [], False
        for data, frames in items:
            if len(data) > room:
                cut = True
                break
            room -= len(data)
            kept.append(data)
            if frames is not None:
                run.rows += 1
                run.frames += frames
        data = run.unwritten + b"".join(kept)
        run.unwritten = b""
        if data:
            self._write(run, data)
        return "size limit" if cut else None

    def _flush(self, run):
        cut = self._append(run, self._collect(run, final=False))
        if cut:
            self._end(run, cut, "failed")
        elif run.fails >= FAILED_WRITES:
            self._end(run, "write failed", "failed")

    def _write(self, run, data):
        """Append `data`; on a failure keep what was not written in `unwritten` and count it."""
        view = memoryview(data)
        try:
            while view:
                n = _os_write(run.fd, view)
                if not n:
                    raise OSError("nothing written")
                run.bytes += n
                view = view[n:]
            run.fails = 0
            return True
        except OSError as e:
            run.fails += 1
            run.unwritten = bytes(view)
            self._say_once("write:" + e.__class__.__name__, "frame capture: a write failed (%s)", _describe(e))
            return False

    def _end_locked(self, run, why, state, words=None):
        with run.wlock:
            self._end(run, why, state, words)

    def _end(self, run, why, state, words=None):
        """Write the open seconds' rows (unless writes are failing) and the `end` line, sync and close
        the file, and say so in `status()` (under `wlock`)."""
        if run.ended:
            return
        if why != "write failed" and run.fails < FAILED_WRITES:
            cut = self._append(run, self._collect(run, final=True))
            if cut and why in NORMAL_ENDS:
                why, state = cut, "failed"
            if run.fails >= FAILED_WRITES and why in NORMAL_ENDS:
                why, state = "write failed", "failed"
        end = _line({"k": "end", "t": int(math.floor(self._clock())), "why": why,
                     "seconds": run.rows, "frames": run.frames})
        data, run.unwritten = run.unwritten + end, b""
        if run.bytes + len(data) > MAX_BYTES:
            data = end
        self._write(run, data)
        try:
            os.fsync(run.fd)
        except OSError:
            pass
        try:
            os.close(run.fd)
        except OSError:
            pass
        run.ended = True
        words = words or why
        with self._lock:
            run.recent.clear()
            if self._run is run:
                self._state, self._since, self._words = state, int(math.floor(self._clock())), words
        self._say("frame capture: %s ended (%s), %d rows, %d frames", run.name, why, run.rows, run.frames)

    # -- the folder -------------------------------------------------------------------------------

    def _create(self, start):
        """(fd, path) of a new run file for `start`. Raises OSError (also for a folder that is a link)."""
        try:
            st = os.lstat(self.folder)
        except FileNotFoundError:
            self.folder.mkdir(parents=True, exist_ok=True)
            st = os.lstat(self.folder)
        if _is_link(st) or not stat.S_ISDIR(st.st_mode):
            raise OSError("%s is a link, a junction or not a folder" % self.folder.name)
        for n in range(MAX_NAME_TRIES):
            path = self.folder / run_name(start, n)
            try:
                fd = _os_open(str(path), OPEN_FLAGS, 0o644)
            except FileExistsError:
                continue
            return fd, path
        raise OSError("no free run file name for %s" % run_name(start))

    def _sweep(self, open_name):
        """Remove the run files past MAX_AGE_DAYS, then the oldest past KEEP with the open one. Returns
        the names removed."""
        try:
            st = os.lstat(self.folder)
            if _is_link(st) or not stat.S_ISDIR(st.st_mode):
                return []
            names = os.listdir(self.folder)
        except OSError:
            return []
        files = []
        for name in names:
            if name == open_name or not is_run_name(name):
                continue
            try:
                st = os.lstat(self.folder / name)
            except OSError:
                continue
            if _is_link(st) or not stat.S_ISREG(st.st_mode):
                continue
            files.append((st.st_mtime, name))
        files.sort(reverse=True)                                        # newest first
        removed = []
        too_old = self._clock() - MAX_AGE_DAYS * 86400
        kept = 0
        for mtime, name in files:
            if mtime >= too_old and kept < KEEP - 1:
                kept += 1
                continue
            if self._remove(name):
                removed.append(name)
            else:
                kept += 1                                               # held by a reader: next time
        return removed

    def _remove(self, name):
        path = self.folder / name
        try:
            st = os.lstat(path)
            if _is_link(st) or not stat.S_ISREG(st.st_mode):
                return False
            os.remove(path)
            return True
        except OSError:
            return False

    # -- the log ----------------------------------------------------------------------------------

    def _say(self, fmt, *args):
        if self._log is None:
            return
        try:
            self._log.warning(fmt, *args)
        except Exception:                                               # noqa: BLE001
            pass

    def _say_once(self, key, fmt, *args):
        if key in self._said or len(self._said) > 100:
            return
        self._said.add(key)
        self._say(fmt, *args)


# ================================================================================ PresentMon's SDK

SDK_DIR = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Intel" / "PresentMon" / "SDK"
LOADER_NAME = "PresentMonAPI2Loader.dll"
SERVICE_NAME = "PresentMonSharedService"

# PM_STATUS of PresentMonAPI.h (API 3.4), for the words.
PM_STATUS = (
    "SUCCESS", "FAILURE", "BAD_ARGUMENT", "BAD_HANDLE", "SERVICE_ERROR", "INVALID_ETL_FILE",
    "INVALID_PID", "ALREADY_TRACKING_PROCESS", "UNABLE_TO_CREATE_NSM", "INVALID_ADAPTER_ID",
    "OUT_OF_RANGE", "INSUFFICIENT_BUFFER", "PIPE_ERROR", "SESSION_NOT_OPEN",
    "MIDDLEWARE_MISSING_PATH", "NONEXISTENT_FILE_PATH", "MIDDLEWARE_INVALID_SIGNATURE",
    "MIDDLEWARE_MISSING_ENDPOINT", "MIDDLEWARE_VERSION_LOW", "MIDDLEWARE_VERSION_HIGH",
    "MIDDLEWARE_SERVICE_MISMATCH", "QUERY_MALFORMED", "MODE_MISMATCH", "FEATURE_DISABLED",
)
PM_ENUM_METRIC = 1                  # PM_ENUM: the enum whose keys are the metrics' symbols
DT_DOUBLE, DT_UINT64 = 0, 5         # PM_DATA_TYPE
AVAILABLE = 0                       # PM_METRIC_AVAILABILITY_AVAILABLE

# The frame columns read, by symbol (the ids come from the service's introspection: hand counts from
# the header were wrong for 3 of 19 [seen, T620]), each with the data type the service gives it
# [seen, T620's introspection, 2026-12-11] and the struct format it is read with.
COLUMNS = (
    ("PM_METRIC_CPU_START_QPC", DT_UINT64, "<Q"),
    ("PM_METRIC_CPU_FRAME_TIME", DT_DOUBLE, "<d"),
    ("PM_METRIC_CPU_BUSY", DT_DOUBLE, "<d"),
    ("PM_METRIC_CPU_WAIT", DT_DOUBLE, "<d"),
    ("PM_METRIC_GPU_BUSY", DT_DOUBLE, "<d"),
    ("PM_METRIC_DISPLAYED_TIME", DT_DOUBLE, "<d"),
)


def status_name(st):
    return "PM_STATUS_%s" % (PM_STATUS[st] if 0 <= st < len(PM_STATUS) else st)


def decode_frames(buf, count, blob_size, offsets, to_time, skip=0):
    """The frames of `count` blobs in `buf` (bytes-like), each read at `offsets` (one per COLUMNS
    entry): ([(start_time_s, frame_ms, cpu_busy_ms, cpu_wait_ms, gpu_busy_ms, shown)], skipped).
    `to_time(qpc)` gives a QPC value's Unix time. The first `skip` blobs are left out (the first rows
    after tracking starts are partial [seen, T620]), and so is a blob whose frame time is not a finite
    number above 0 or whose busy and wait times are not finite: `skipped` counts each by reason.
    Shown: a displayed time that is a finite number above 0 (NaN for a frame never shown [seen, T620])."""
    out = []
    skipped = collections.Counter()
    fmts = [c[2] for c in COLUMNS]
    for i in range(count):
        base = i * blob_size
        if i < skip:
            skipped["first rows"] += 1
            continue
        qpc, frame, busy, wait, gpu, shown_ms = (struct.unpack_from(f, buf, base + off)[0]
                                                 for f, off in zip(fmts, offsets))
        if not (math.isfinite(frame) and frame > 0 and math.isfinite(busy) and math.isfinite(wait)
                and math.isfinite(gpu)):
            skipped["bad numbers"] += 1
            continue
        out.append((to_time(qpc), frame, busy, wait, gpu, math.isfinite(shown_ms) and shown_ms > 0))
    return out, skipped


_WIN = None


def _win():
    """The Windows calls PmApiSource needs (kernel32's clock and advapi32's service manager), bound
    once. None of them touches another process: the exit is read from the process table
    (`ProcessWatch`)."""
    global _WIN
    if _WIN is not None:
        return _WIN
    import ctypes
    from ctypes import wintypes as wt
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32.QueryPerformanceCounter.argtypes = [ctypes.POINTER(ctypes.c_int64)]
    k32.QueryPerformanceFrequency.argtypes = [ctypes.POINTER(ctypes.c_int64)]
    adv.OpenSCManagerW.restype = wt.HANDLE
    adv.OpenSCManagerW.argtypes = [wt.LPCWSTR, wt.LPCWSTR, wt.DWORD]
    adv.OpenServiceW.restype = wt.HANDLE
    adv.OpenServiceW.argtypes = [wt.HANDLE, wt.LPCWSTR, wt.DWORD]
    adv.QueryServiceStatus.argtypes = [wt.HANDLE, ctypes.c_void_p]
    adv.CloseServiceHandle.argtypes = [wt.HANDLE]
    _WIN = (ctypes, wt, k32, adv)
    return _WIN


def service_state(name=SERVICE_NAME):
    """"running", "stopped", "starting", "stopping", "paused" or "missing" for a Windows service, or None
    when it cannot be read. Asks the service manager for the status only (no rights needed)."""
    if os.name != "nt":
        return None
    ctypes, wt, k32, adv = _win()
    scm = adv.OpenSCManagerW(None, None, 0x0001)                       # SC_MANAGER_CONNECT
    if not scm:
        return None
    try:
        svc = adv.OpenServiceW(scm, name, 0x0004)                      # SERVICE_QUERY_STATUS
        if not svc:
            return "missing" if ctypes.get_last_error() == 1060 else None   # ERROR_SERVICE_DOES_NOT_EXIST
        try:
            status = (wt.DWORD * 7)()                                  # SERVICE_STATUS: seven DWORDs
            if not adv.QueryServiceStatus(svc, ctypes.byref(status)):
                return None
            return {1: "stopped", 2: "starting", 3: "stopping", 4: "running", 5: "starting",
                    6: "stopping", 7: "paused"}.get(status[1])
        finally:
            adv.CloseServiceHandle(svc)
    finally:
        adv.CloseServiceHandle(scm)


def _process_table():
    """The system's process table, [(pid, exe name, creation time or None)]: `winutil.process_table`,
    one call that opens no process (the service's own probe reads the same table)."""
    from . import winutil
    return winutil.process_table()


class ProcessWatch:
    """Whether one process has ended, read from the system's process table and never from the process
    itself: no handle to it is opened (DECISIONS SV-6). `gone()` looks at the table at most once every
    `every` seconds (EXIT_CHECK_S: a look costs about 2.4 ms of CPU with 357 processes listed [seen,
    T624, 2026-12-11]). The process has ended once a look finds its id missing, or held by a process
    created at another time (the id given to a new process). A process that has exited is not listed
    while another process still holds a handle to it [seen, T624: a subprocess's id left the table at
    its exit while Popen held its handle]. A look that fails says nothing, and the first look is made at
    once (`__init__`), so a process already gone is seen at the first call. `gone_at` is the monotonic
    time of the first look that found it gone; the exit came before that look, after the look
    before it."""

    def __init__(self, pid, table=None, mono=time.monotonic, every=None):
        self.pid = pid
        self._table = table if table is not None else _process_table
        self._mono = mono
        self._every = EXIT_CHECK_S if every is None else every
        self._created = None
        self._next = None
        self.gone_at = None
        self.looks = 0
        self.failed_looks = 0
        self._look()

    def _look(self):
        now = self._mono()
        self._next = now + self._every
        self.looks += 1
        try:
            rows = self._table()
            row = next((r for r in rows if r[0] == self.pid), None)
        except Exception:                                               # noqa: BLE001 - unknown: not gone
            self.failed_looks += 1
            return
        if row is None:
            self.gone_at = now
            return
        created = row[2] if len(row) > 2 else None
        if self._created is None:
            self._created = created
        elif created is not None and created != self._created:
            self.gone_at = now                                          # the id now names another process

    def gone(self):
        if self.gone_at is None and self._mono() >= self._next:
            self._look()
        return self.gone_at is not None



def nvml_memory():
    """The GPU memory reader `PmApiSource`'s sampler uses: the stats panel's NVML reader (`sysstats._Nvml`,
    NVIDIA's `nvml.dll` loaded by its full path in System32, initialized, device 0), whose `memory()` gives
    (used, total) in bytes or None and `shutdown()` lets it go. Raises when it cannot be had (no NVIDIA
    driver, not Windows). Imported here, at the sampler's first read, so loading this module loads nothing
    more."""
    from . import sysstats
    return sysstats._Nvml()


def _mib(got):
    """(used, total) in bytes -> (used, total) in whole MiB, or None when it is not two whole numbers with
    the total above 0."""
    if not isinstance(got, tuple) or len(got) != 2 or not all(_whole(v) for v in got) or got[1] <= 0:
        return None
    return int(round(got[0] / MIB)), int(round(got[1] / MIB))


def _memory_words(source):
    try:
        words = source.memory_words()
    except Exception:                                                   # noqa: BLE001 - no words: say so
        words = None
    return words if isinstance(words, str) and words else "no reason given"


class MemorySampler:
    """The GPU memory used, one sample each whole second of the wall clock, on a thread of its own
    ("scdash-frames-vram", T684), so a slow or missing NVML never holds up the capture. `factory()` makes
    the reader (`nvml_memory`; tests give their own), an object with `memory()` -> (used, total) in bytes or
    None, and `shutdown()`; it is made, read and let go only on that thread. `take()` (any thread) returns
    the samples taken since the last call, oldest first, as (second, used MiB, total MiB); at most MEM_KEEP
    wait. A factory that raises is tried again MEM_RETRY_S later; MEM_FAILS reads in a row that give nothing
    (None, a value that is not two whole numbers, or a raise) let the reader go, to be made again
    MEM_RETRY_S later. `words` says why no sample is being taken (None while samples come). `close()` asks
    the thread to end and returns at once; the thread lets the reader go when it ends, after the call in
    hand returns. Nothing raises out of the thread."""

    def __init__(self, factory=None, clock=time.time, mono=time.monotonic):
        self._factory = factory if factory is not None else nvml_memory
        self._clock, self._mono = clock, mono
        self._samples = collections.deque(maxlen=MEM_KEEP)
        self._stop = threading.Event()
        self._thread = None
        self._reader = None
        self._retry_at = None
        self._fails = 0
        self._last = None
        self.words = "no sample taken yet"

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._main, name="scdash-frames-vram", daemon=True)
            self._thread.start()

    def take(self):
        out = []
        while True:
            try:
                out.append(self._samples.popleft())
            except IndexError:
                return out

    def close(self):
        self._stop.set()

    def join(self, timeout=None):
        """True once the thread has ended (or never started); for tests."""
        t = self._thread
        if t is not None:
            t.join(timeout)
        return t is None or not t.is_alive()

    def sample_once(self):
        """One step of the thread: a sample for the wall clock's current second, unless that second has
        had its try already. Never raises."""
        second = int(math.floor(self._clock()))
        if second == self._last:
            return
        self._last = second
        if self._reader is None:
            if self._retry_at is not None and self._mono() < self._retry_at:
                return
            try:
                self._reader = self._factory()
            except Exception as e:                                      # noqa: BLE001
                self._reader, self._retry_at = None, self._mono() + MEM_RETRY_S
                self.words = "the GPU memory reader could not be had (%s)" % _describe(e)
                return
            self._fails = 0
        try:
            got = _mib(self._reader.memory())
        except Exception:                                               # noqa: BLE001 - counted as nothing
            got = None
        if got is not None:
            self._samples.append((second,) + got)
            self._fails, self.words = 0, None
            return
        self._fails += 1
        if self._fails >= MEM_FAILS:
            self.words = "the GPU memory reader gave nothing %d times in a row" % MEM_FAILS
            self._let_go()
            self._retry_at = self._mono() + MEM_RETRY_S

    def _let_go(self):
        reader, self._reader = self._reader, None
        if reader is not None:
            try:
                reader.shutdown()
            except Exception:                                           # noqa: BLE001
                pass

    def _main(self):
        try:
            while not self._stop.is_set():
                self.sample_once()
                now = self._clock()
                self._stop.wait(min(1.0 + MEM_OFFSET_S, max(0.01, math.floor(now) + 1 + MEM_OFFSET_S - now)))
        except Exception as e:                                          # noqa: BLE001 - a fault of this class
            self.words = "the GPU memory sampler failed (%s)" % _describe(e)
        finally:
            self._let_go()


class PmApiSource:
    """Frames of one process from PresentMon's service, through the SDK's loader, unelevated
    [seen, T620's proof, 2026-12-11, PresentMon 2.6.1, API 3.4.0]. Its calls are made in the order the
    proof made them: session, introspection, tracking, the frame query.

    - The loader is `%ProgramFiles%\\Intel\\PresentMon\\SDK\\PresentMonAPI2Loader.dll`, loaded from
      there and never copied; it finds the service's middleware through the registry.
    - No handle to the followed process is opened, by this class or, at the proof's count, by the SDK
      in this process (DECISIONS SV-6): `pmStartTrackingProcess` gives PresentMon's own service the
      process id, and the service follows the process. The count of this process's handles to the
      followed one was the same before `open`, while tracking and after `close` [seen, T624's proof,
      2026-12-11, against the D3D11 test program]. PresentMon's own service holds one
      PROCESS_QUERY_LIMITED_INFORMATION handle to each process it tracks, while it tracks it [seen,
      review T625]; the user accepted that on Dec 11 (DECISIONS SV-6).
    - The API says nothing when the process ends [seen, T620]: `ProcessWatch` reads the system's
      process table once every EXIT_CHECK_S, and once a look finds the process gone the frames are
      drained for EXIT_DRAIN_S (the last rows arrive up to ~1.4 s after the exit [seen, T620]; the exit
      came before that look), then `frames()` raises `SourceEnded`. The run then ends "game gone" about
      1.6 to 3 s after the exit. The service also stops the capture when its own probe finds the game
      gone.
    - Each `frames()` reads until a read comes back short of CAPACITY (at most MAX_READS reads).
    - Start times: the rows' `CPUStartQPC` turned into Unix time with a (QPC, wall clock) pair taken
      at `open`.
    - GPU memory (T684): the last step of a good `open` starts a `MemorySampler` with `memory` (a reader
      factory; None is `nvml_memory`) and this source's wall clock; `memory_samples()` hands its samples
      over, `memory_words()` says why none come, and `close` asks it to end without waiting.
    """

    name = "pmapi"
    CAPACITY = 256          # frames per read
    MAX_READS = 64          # reads per frames() call
    SKIP_FIRST = 3          # rows left out after tracking starts
    EXIT_DRAIN_S = 1.5      # seconds of reading after the look that found the process gone

    def __init__(self, sdk_dir=None, service=SERVICE_NAME, clock=time.time, mono=time.monotonic,
                 table=None, memory=None):
        self.sdk_dir = Path(sdk_dir) if sdk_dir is not None else SDK_DIR
        self._memory = memory                   # the GPU memory reader's factory (tests); None: nvml_memory
        self._mem = None                        # the MemorySampler while open
        self._mem_words = "the frame source was not opened"
        self.service = service
        self._clock, self._mono = clock, mono
        self._table = table                     # the process table's reader (ProcessWatch's; tests')
        self._dll = self._session = self._query = None
        self._pid = None
        self._tracking = False
        self._watch = None
        self.skipped = collections.Counter()    # rows left out, by reason
        self.rows = 0                           # rows read in all

    def open(self, pid):
        if os.name != "nt":
            raise SourceUnavailable("PresentMon runs only on Windows")
        loader = self.sdk_dir / LOADER_NAME
        if not loader.is_file():
            raise SourceUnavailable("PresentMon is not installed (its SDK was not found)")
        state = service_state(self.service)
        if state == "missing":
            raise SourceUnavailable("PresentMon's service is not installed")
        if state is not None and state != "running":
            raise SourceUnavailable("PresentMon's service is not running (%s)" % state)
        ctypes, wt, k32, _ = _win()
        H = ctypes.c_void_p
        try:
            dll = ctypes.CDLL(str(loader))
        except OSError as e:
            raise SourceUnavailable("PresentMon's SDK could not be loaded (%s)" % _describe(e))
        sigs = {
            "pmOpenSession": [ctypes.POINTER(H)],
            "pmCloseSession": [H],
            "pmStartTrackingProcess": [H, ctypes.c_uint32],
            "pmStopTrackingProcess": [H, ctypes.c_uint32],
            "pmGetIntrospectionRoot": [H, ctypes.POINTER(ctypes.POINTER(_structs()["ROOT"]))],
            "pmFreeIntrospectionRoot": [ctypes.POINTER(_structs()["ROOT"])],
            "pmRegisterFrameQuery": [H, ctypes.POINTER(H), ctypes.POINTER(_structs()["ELEMENT"]),
                                     ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint32)],
            "pmConsumeFrames": [H, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)],
            "pmFreeFrameQuery": [H],
        }
        try:
            for fn_name, args in sigs.items():
                fn = getattr(dll, fn_name)
                fn.argtypes, fn.restype = args, ctypes.c_int
        except AttributeError as e:
            raise SourceUnavailable("PresentMon's SDK is a version this code does not know (%s)" % e)
        self._dll = dll
        session = H()
        st = dll.pmOpenSession(ctypes.byref(session))
        if st != 0:
            raise SourceUnavailable("PresentMon's service could not be reached (%s)" % status_name(st))
        self._session = session
        layout = self._introspect()
        self._watch = ProcessWatch(pid, table=self._table, mono=self._mono)
        st = dll.pmStartTrackingProcess(self._session, pid)
        if st != 0:
            raise SourceUnavailable("PresentMon could not follow process %d (%s)" % (pid, status_name(st)))
        self._pid, self._tracking = pid, True
        S = _structs()
        elements = (S["ELEMENT"] * len(COLUMNS))(
            *[S["ELEMENT"](metric_id, 0, 0, 0, 0, 0) for metric_id in layout])   # PM_STAT_NONE, device 0
        query, size = H(), ctypes.c_uint32()
        st = dll.pmRegisterFrameQuery(self._session, ctypes.byref(query), elements, len(COLUMNS),
                                      ctypes.byref(size))
        if st != 0:
            raise SourceUnavailable("PresentMon refused the frame query (%s)" % status_name(st))
        self._query = query
        self._blob = size.value
        self._offsets = [e.dataOffset for e in elements]
        for (sym, _, fmt), e in zip(COLUMNS, elements):
            if e.dataSize != struct.calcsize(fmt) or e.dataOffset + e.dataSize > self._blob:
                raise SourceUnavailable("PresentMon laid out %s unexpectedly (offset %d, size %d, blob %d)"
                                        % (sym, e.dataOffset, e.dataSize, self._blob))
        self._buf = (ctypes.c_uint8 * (self._blob * self.CAPACITY))()
        freq, before, after = ctypes.c_int64(), ctypes.c_int64(), ctypes.c_int64()
        k32.QueryPerformanceFrequency(ctypes.byref(freq))
        k32.QueryPerformanceCounter(ctypes.byref(before))
        wall = self._clock()
        k32.QueryPerformanceCounter(ctypes.byref(after))
        ref_qpc, f = (before.value + after.value) / 2.0, float(freq.value)
        self._to_time = lambda qpc: wall + (qpc - ref_qpc) / f
        self._skip = self.SKIP_FIRST
        self._mem = MemorySampler(self._memory, clock=self._clock, mono=self._mono)
        self._mem.start()

    def memory_samples(self):
        """The GPU memory samples taken since the last call, as (second, used MiB, total MiB)."""
        mem = self._mem
        return mem.take() if mem is not None else []

    def memory_words(self):
        mem = self._mem
        return mem.words if mem is not None else self._mem_words

    def _introspect(self):
        """The metric ids of COLUMNS, read from the service; SourceUnavailable when one is missing, of
        another type, or not available on device 0."""
        ctypes = _win()[0]
        S = _structs()
        root = ctypes.POINTER(S["ROOT"])()
        st = self._dll.pmGetIntrospectionRoot(self._session, ctypes.byref(root))
        if st != 0:
            raise SourceUnavailable("PresentMon's service did not describe its metrics (%s)" % status_name(st))
        try:
            symbols, found = {}, {}
            for e in _items(root.contents.pEnums, S["ENUM"]):
                if e.id == PM_ENUM_METRIC:
                    symbols = {k.id: _text(k.pSymbol) for k in _items(e.pKeys, S["ENUM_KEY"])}
            for m in _items(root.contents.pMetrics, S["METRIC"]):
                sym = symbols.get(m.id)
                if sym is None or not m.pTypeInfo:
                    continue
                devices = {d.deviceId: d.availability for d in _items(m.pDeviceMetricInfo, S["DEVICE_METRIC"])}
                found[sym] = (m.id, m.pTypeInfo.contents.frameType, devices.get(0))
        finally:
            self._dll.pmFreeIntrospectionRoot(root)
        ids = []
        for sym, dtype, _ in COLUMNS:
            got = found.get(sym)
            if got is None or got[1] != dtype or got[2] != AVAILABLE:
                raise SourceUnavailable("PresentMon's service does not offer %s as expected (%s)" % (sym, got))
            ids.append(got[0])
        return ids

    def frames(self):
        ctypes = _win()[0]
        out = []
        for _ in range(self.MAX_READS):
            n = ctypes.c_uint32(self.CAPACITY)
            st = self._dll.pmConsumeFrames(self._query, self._pid, self._buf, ctypes.byref(n))
            if st != 0:
                raise RuntimeError("pmConsumeFrames gave %s" % status_name(st))
            count = min(n.value, self.CAPACITY)
            if count:
                got, skipped = decode_frames(self._buf, count, self._blob, self._offsets, self._to_time,
                                             self._skip)
                self._skip = max(0, self._skip - count)
                self.rows += count
                self.skipped.update(skipped)
                out.extend(got)
            if count < self.CAPACITY:
                break
        if self.ended(bool(out)):
            raise SourceEnded("process %d ended" % self._pid)
        return out

    def ended(self, got_frames):
        """After a read: True once the process was found gone at least EXIT_DRAIN_S ago and this read
        brought no frames (the last rows are still being drained while frames come)."""
        watch = self._watch
        if watch is None or not watch.gone():
            return False
        return not got_frames and self._mono() - watch.gone_at >= self.EXIT_DRAIN_S

    def close(self):
        mem, self._mem = self._mem, None
        if mem is not None:
            mem.close()
            self._mem_words = mem.words or "the frame source was closed"
        dll = self._dll
        if dll is not None:
            if self._query is not None:
                try:
                    dll.pmFreeFrameQuery(self._query)
                finally:
                    self._query = None
            if self._tracking:
                try:
                    dll.pmStopTrackingProcess(self._session, self._pid)
                finally:
                    self._tracking = False
            if self._session is not None:
                try:
                    dll.pmCloseSession(self._session)
                finally:
                    self._session = None


_STRUCTS = None


def _structs():
    """The SDK's structures, checked field by field against PresentMonAPI.h (API 3.4)."""
    global _STRUCTS
    if _STRUCTS is not None:
        return _STRUCTS
    import ctypes

    class ELEMENT(ctypes.Structure):                    # PM_QUERY_ELEMENT
        _fields_ = [("metric", ctypes.c_int), ("stat", ctypes.c_int), ("deviceId", ctypes.c_uint32),
                    ("arrayIndex", ctypes.c_uint32), ("dataOffset", ctypes.c_uint64),
                    ("dataSize", ctypes.c_uint64)]

    class STRING(ctypes.Structure):                     # PM_INTROSPECTION_STRING
        _fields_ = [("pData", ctypes.c_char_p)]

    class OBJARRAY(ctypes.Structure):                   # PM_INTROSPECTION_OBJARRAY
        _fields_ = [("pData", ctypes.POINTER(ctypes.c_void_p)), ("size", ctypes.c_size_t)]

    PSTR, PARR = ctypes.POINTER(STRING), ctypes.POINTER(OBJARRAY)

    class ENUM_KEY(ctypes.Structure):                   # PM_INTROSPECTION_ENUM_KEY
        _fields_ = [("enumId", ctypes.c_int), ("id", ctypes.c_int), ("pSymbol", PSTR), ("pName", PSTR),
                    ("pShortName", PSTR), ("pDescription", PSTR)]

    class ENUM(ctypes.Structure):                       # PM_INTROSPECTION_ENUM
        _fields_ = [("id", ctypes.c_int), ("pSymbol", PSTR), ("pDescription", PSTR), ("pKeys", PARR)]

    class TYPE_INFO(ctypes.Structure):                  # PM_INTROSPECTION_DATA_TYPE_INFO
        _fields_ = [("polledType", ctypes.c_int), ("frameType", ctypes.c_int), ("enumId", ctypes.c_int)]

    class DEVICE_METRIC(ctypes.Structure):              # PM_INTROSPECTION_DEVICE_METRIC_INFO
        _fields_ = [("deviceId", ctypes.c_uint32), ("availability", ctypes.c_int),
                    ("arraySize", ctypes.c_uint32)]

    class METRIC(ctypes.Structure):                     # PM_INTROSPECTION_METRIC
        _fields_ = [("id", ctypes.c_int), ("type", ctypes.c_int), ("unit", ctypes.c_int),
                    ("preferredUnitHint", ctypes.c_int), ("pTypeInfo", ctypes.POINTER(TYPE_INFO)),
                    ("pStatInfo", PARR), ("pDeviceMetricInfo", PARR)]

    class ROOT(ctypes.Structure):                       # PM_INTROSPECTION_ROOT
        _fields_ = [("pMetrics", PARR), ("pEnums", PARR), ("pDevices", PARR), ("pUnits", PARR)]

    _STRUCTS = {"ELEMENT": ELEMENT, "STRING": STRING, "OBJARRAY": OBJARRAY, "ENUM_KEY": ENUM_KEY,
                "ENUM": ENUM, "TYPE_INFO": TYPE_INFO, "DEVICE_METRIC": DEVICE_METRIC, "METRIC": METRIC,
                "ROOT": ROOT}
    return _STRUCTS


def _items(parr, ctype):
    """The objects of a PM_INTROSPECTION_OBJARRAY, as `ctype` structures."""
    import ctypes
    if not parr:
        return []
    arr = parr.contents
    return [ctypes.cast(arr.pData[i], ctypes.POINTER(ctype)).contents for i in range(arr.size)]


def _text(pstr):
    return pstr.contents.pData.decode("utf-8", "replace") if pstr and pstr.contents.pData else ""
