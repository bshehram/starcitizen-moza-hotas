"""What the game's files say about its telemetry in one session (plan T981 stage A7): the facts the
plan's LIVE-day table (its section 6) is decided from, read from files only, so that after the first
5.0 session the lead can tell whether the stream worked, and why not, without asking the player.
Standard library only.

`python dashboard/scdash.py telemetry-facts [--log PATH] [--live DIR] [--data DIR]` prints four
parts; `facts()` here makes them, and `scdash.py` adds the one thing that is not a file, the
dashboard's own status:

1. **The session:** the log's name, size and write time, its first and last line times, and the
   build and branch lines of its start-up block (`BUILD_KEYS`, in the first `START_LINES` lines).
2. **The log's lines:** every line holding one of `PHRASES` (case ignored), with its line number:
   at most `MAX_LINES` (the first and the last half of them when there are more), each cut at `CUT`
   characters, and the phrases no line holds.
3. **The game's side:** `telemetry_auth.read_switches` (the switches, the port, the profile's
   state), each file's write time as local time, and the profile's write time against the log's first
   and last line times. The passphrase is not read here: CIG's bridge reads it (plan T1009 R-P7), and
   its facts are `scbridge facts`', which `telemetry_sdk.py` has no function to run.
4. **Our side:** the `telemetry:` lines of the service's own log (`service.log`, and its rotated
   copies) written since the log's first line, and the lines `scdash.py` passes in
   (`service_lines`: its status's telemetry block, or that the service is not running).

Rules this file keeps, and why:

- **It connects to nothing.** No connection, no request: the game's port, or any port a file names, is
  never touched. The one request the command makes is the dashboard's own status call, made in
  `scdash.py` (`cmd_telemetry_facts`) as `status` makes it. `test_telemetry_static` holds every
  `telemetry*.py` file to no network code at all.
- **The passphrase is never shown.** Nothing here reads it, so a line cannot be searched for it. Every
  printed line from a file passes `mask()` first: of a line that names a passphrase (the word anywhere in it,
  case ignored) nothing is printed but its time and which of `PHRASES` it holds, whatever else it says; a
  line holding `Bearer ` (case ignored) is cut there; only then is a line cut to `CUT` characters. A
  `user.cfg` or an environment value can be echoed into the log, which is why. The one exception is part
  4's: our own service's lines say `passphrase` in fixed words of the reader's (`_OUR_WORDS`), and such a
  line is shown when the word stands nowhere else in it.
- **The game's files are only read:** through `winutil.open_shared` (read, write and delete shared,
  so the game can go on writing), the log in pieces of `PIECE` bytes, a line longer than `LONG`
  bytes kept in its first `LONG` bytes. Nothing is written.
- **What a file holds is data:** control and bidi characters are taken out of every printed line
  (`words.clean_text`).

Exit code: 0 when it could run, 2 when there is no log.

Tests: `python -m unittest discover -s dashboard/tests -p "test_telemetry_facts.py"`.
"""
import calendar
import os
import re
import time
from pathlib import Path

from . import telemetry_auth, telemetry_sdk, winutil
from .words import clean_text

PHRASES = ("Local services", "GameTelemetryService", "telemetry passphrase", "New telemetry passphrase",
           "SERVER_GAME_TELEMETRY", "GRPC_CLIENT_SERVER", "server.game.telemetry", "grpc.client.server",
           "Client disconnected")
BUILD_KEYS = ("BackupNameAttachment=", "Built on ", "FileVersion: ", "ProductVersion: ", "Branch: ",
              "BuildDateStamp: ", "Changelist: ")
START_LINES = 2000          # the start-up block's build lines are within the first lines [seen, 4.10: line 72]
MAX_LINES = 200             # matched log lines printed at most
SERVICE_LINES = 200         # service.log's telemetry lines printed at most (the newest)
CUT = 240                   # a printed line's length at most, after the mask
PIECE = 1 << 20             # the log is read in pieces of this size
LONG = 64 * 1024            # a longer line is kept in its first LONG bytes
MASK = "<masked>"
NOT_SHOWN = "<a line that names a passphrase: not shown%s>"
SERVICE_LOG = "service.log"

_PHRASES_LOWER = tuple(p.lower() for p in PHRASES)
_STAMP = re.compile(rb"^<(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.(\d{1,6}))?Z>")   # UTC [seen]
_MESSAGE = re.compile(r"^<[^>]*>\s*")
_WORD = re.compile(r"pass[\s_-]*phrase", re.IGNORECASE)
_TIME = re.compile(r"^<?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d{1,6})?Z?>?(?=\s)")      # a line's own time, log or service.log
_OUR_WORDS = (telemetry_sdk.REASON_NOT_READY, telemetry_sdk.REASON_NONE_FOUND) + tuple(
    telemetry_sdk.REASON_REFUSED % auth for auth in telemetry_sdk.AUTHS)
_BEARER = re.compile(r"bearer ", re.IGNORECASE)
_OURS = re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)(?:,\d{1,6})? \S+ telemetry: ")   # local time
_ROTATED = re.compile(r"^%s\.(\d{1,3})$" % re.escape(SERVICE_LOG))


# ---------------------------------------------------------------------------- the line rules

def mask(text, ours=False):
    """`text` as it may be printed (the module's text): a line that names a passphrase gives its time and the
    PHRASES it holds, nothing else of it; one that holds `Bearer ` ends there. `ours`: a line of our own
    service, whose fixed words (`_OUR_WORDS`) do not count as naming one."""
    rest = text
    for words in _OUR_WORDS if ours else ():
        rest = rest.replace(words, "")
    if _WORD.search(rest):
        low = text.lower()
        held = ", ".join(p for p, small in zip(PHRASES, _PHRASES_LOWER) if small in low)
        at = _TIME.match(text)
        return (at.group() + " " if at else "") + NOT_SHOWN % ("; it holds: %s" % held if held else "")
    b = _BEARER.search(text)
    if b:
        text = text[:b.end()] + MASK
    return text


def shown(text, ours=False):
    """A line as it is printed: control characters out, masked, then cut at CUT characters."""
    text = mask(clean_text(text) or "", ours)
    return text if len(text) <= CUT else text[:CUT - 3] + "..."


def when(t):
    """'Dec 17 2026, 6:38:12 PM' in this computer's zone, for epoch seconds; '?' for None."""
    if t is None:
        return "?"
    try:
        lt = time.localtime(t)
    except (OverflowError, OSError, ValueError):
        return "?"
    return "%s %d %d, %d:%02d:%02d %s" % (time.strftime("%b", lt), lt.tm_mday, lt.tm_year,
                                          (lt.tm_hour % 12) or 12, lt.tm_min, lt.tm_sec,
                                          "AM" if lt.tm_hour < 12 else "PM")


def _log_time(raw):
    """Epoch seconds of a log line's leading `<YYYY-MM-DDTHH:MM:SS.mmmZ>`, or None."""
    m = _STAMP.match(raw)
    if not m:
        return None
    try:
        y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
        frac = m.group(7)
        return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0)) + (int(frac) / 10 ** len(frac) if frac else 0)
    except (ValueError, OverflowError):
        return None


def _our_time(m):
    """Epoch seconds of a service.log line's local time (its `_OURS` match), or None."""
    try:
        return time.mktime(tuple(int(x) for x in m.groups()[:6]) + (0, 0, -1))
    except (ValueError, OverflowError):
        return None


def relation(t, first, last):
    """Where a file's write time falls against the session's first and last line times."""
    if t is None:
        return "no write time"
    if first is None or last is None:
        return "the session's times are unknown"
    if t < first:
        return "written before the session"
    if t > last:
        return "written after the session"
    return "written during the session"


# ---------------------------------------------------------------------------- reading

def _lines(fh):
    """(number, bytes) for each line of an open binary file, read in pieces of PIECE bytes; a line
    longer than LONG bytes is given as its first LONG bytes."""
    rest = b""          # the line being read: at most LONG bytes are kept
    over = False        # True while the rest of a line longer than LONG is skipped
    n = 0
    while True:
        piece = fh.read(PIECE)
        if not piece:
            break
        start = 0
        while True:
            end = piece.find(b"\n", start)
            if end < 0:
                if not over:
                    rest += piece[start:]
                    if len(rest) > LONG:
                        rest, over = rest[:LONG], True
                break
            if not over:
                rest += piece[start:end]
            n += 1
            yield n, rest[:LONG]
            rest, over = b"", False
            start = end + 1
    if rest or over:
        n += 1
        yield n, rest


def _text(raw):
    return raw.rstrip(b"\r").decode("utf-8", "replace")


def read_log(log_file):
    """What the log says, as a dict: size, mtime, lines, first, last, build [(n, text)], matched
    [(n, text)] (all of them), counts {phrase: n}. Raises OSError when it cannot be opened."""
    fh = winutil.open_shared(log_file)
    try:
        st = os.fstat(fh.fileno())
        got = {"size": st.st_size, "mtime": st.st_mtime_ns / 1e9, "lines": 0, "first": None, "last": None,
               "build": [], "matched": [], "counts": {p: 0 for p in PHRASES}}
        for n, raw in _lines(fh):
            got["lines"] = n
            t = _log_time(raw)
            if t is not None:
                if got["first"] is None:
                    got["first"] = t
                got["last"] = t
            text = _text(raw)
            if n <= START_LINES:
                message = _MESSAGE.sub("", text)
                if message.startswith(BUILD_KEYS):
                    got["build"].append((n, text))
            lower = text.lower()
            hit = False
            for phrase, low in zip(PHRASES, _PHRASES_LOWER):
                if low in lower:
                    got["counts"][phrase] += 1
                    hit = True
            if hit:
                got["matched"].append((n, text))
        return got
    finally:
        fh.close()


def read_ours(data_dir, since):
    """service.log's telemetry lines (its rotated copies first, oldest first) written at or after
    `since` (epoch seconds; None: all), as text; and the names of the files read."""
    folder = Path(data_dir)
    names = []
    try:
        for entry in os.scandir(folder):
            m = _ROTATED.match(entry.name)
            if m and entry.is_file():
                names.append((-int(m.group(1)), entry.name))
    except OSError:
        pass
    order = [name for _, name in sorted(names)] + [SERVICE_LOG]
    found, read = [], []
    for name in order:
        try:
            fh = winutil.open_shared(folder / name)
        except OSError:
            continue
        read.append(name)
        try:
            for _n, raw in _lines(fh):
                text = _text(raw)
                m = _OURS.match(text)
                if not m:
                    continue
                t = _our_time(m)
                if since is None or (t is not None and t >= int(since)):
                    found.append(text)
        except OSError:
            pass
        finally:
            fh.close()
    return found, read


# ---------------------------------------------------------------------------- the report

def facts(log_file, live_dir, data_dir, service_lines=(), environ=None):
    """(exit code, [lines]) for the command: the four parts of the module's text. `log_file` is the
    game's log, `live_dir` the game's LIVE folder (its profile and user.cfg), `data_dir` the
    dashboard's data folder (service.log), `service_lines` the status lines
    `scdash.py` made, `environ` the environment for the switches (None: this process's)."""
    out = ["Telemetry facts, read from files only (nothing here connects to the game)",
           "Source: sdk", ""]
    log_file = Path(log_file)
    try:
        log = read_log(log_file)
    except OSError as e:
        out.append("No log at %s (%s)" % (log_file, e.__class__.__name__))
        return 2, out

    first, last = log["first"], log["last"]
    out.append("1. The session")
    out.append("  Log        %s" % log_file)
    out.append("  Size       %s bytes, written %s" % (format(log["size"], ","), when(log["mtime"])))
    out.append("  Lines      %s, the first at %s and the last at %s (the log's own times, shown local)"
               % (format(log["lines"], ","), when(first), when(last)))
    if log["build"]:
        for n, text in log["build"]:
            out.append("  Start-up   line %d: %s" % (n, shown(text)))
    else:
        out.append("  Start-up   no build or branch line found in the first %d lines" % START_LINES)
    out.append("")

    out.append("2. The log's lines about local services and telemetry")
    matched = log["matched"]
    if not matched:
        out.append("  none found")
    else:
        keep = matched if len(matched) <= MAX_LINES else matched[:MAX_LINES // 2] + [None] + matched[-MAX_LINES // 2:]
        for item in keep:
            if item is None:
                out.append("  ... %d lines between not shown ..." % (len(matched) - MAX_LINES))
            else:
                out.append("  line %d: %s" % (item[0], shown(item[1])))
    missing = [p for p in PHRASES if not log["counts"][p]]
    if missing:
        out.append("  No line holds: %s" % ", ".join(missing))
    out.append("")

    out += _game_side(live_dir, environ, first, last)
    out.append("")

    out.append("4. Our side")
    ours, read = read_ours(data_dir, first)
    out.append("  %s's telemetry lines since the session's first line (%s)%s:" % (
        SERVICE_LOG, when(first), "" if first is not None else ": every one, the time being unknown"))
    if not read:
        out.append("    no %s in %s" % (SERVICE_LOG, data_dir))
    elif not ours:
        out.append("    none found")
    else:
        if len(ours) > SERVICE_LINES:
            out.append("    ... %d earlier lines not shown ..." % (len(ours) - SERVICE_LINES))
        for text in ours[-SERVICE_LINES:]:
            out.append("    %s" % shown(text, ours=True))
    for text in service_lines or ():
        out.append("  %s" % shown(text, ours=True))
    return 0, out


def _game_side(live_dir, environ, first, last):
    """Part 3: the game's side, as `telemetry_auth.read_switches` gives it."""
    side = telemetry_auth.read_switches(live_dir, environ)._asdict()
    out = ["3. The game's side (read from %s)" % (live_dir if live_dir is not None else "no LIVE folder")]
    for name in ("enabled", "port", "external", "triggers", "debug"):
        value = side[name]
        out.append("  %-12s %s" % (name, "None (no source says)" if value is None else value))
    stamp = side["stamp"] if isinstance(side["stamp"], dict) else {}
    for source in telemetry_auth.SOURCES:
        got = stamp.get(source)
        words = "%s, " % side["profile"] if source == "profile" else ""    # read, missing or unreadable
        if got is None:
            out.append("  %-12s %snot opened" % (source, words))
            continue
        t = got[0] / 1e9
        words += "written %s, %s bytes" % (when(t), format(got[1], ","))
        if source == "profile":
            words += ": %s" % relation(t, first, last)
        out.append("  %-12s %s" % (source, words))
    out.append("  Passphrase: not read here (CIG's bridge reads it); `scsdk/bin/scbridge.exe facts --live DIR` has")
    out.append("    its facts")
    return out
