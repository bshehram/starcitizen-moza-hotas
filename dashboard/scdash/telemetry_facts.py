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
3. **The game's side:** `telemetry_auth.read_game_side` (the switches, the port, the profile's
   state), each file's write time as local time, the profile's write time against the log's first
   and last line times, and the passphrase per source as found or not, its length and its shape
   (`generated` when it is lowercase words joined by hyphens, else `other`).
4. **Our side:** the `telemetry:` lines of the service's own log (`service.log`, and its rotated
   copies) written since the log's first line, and the lines `scdash.py` passes in
   (`service_lines`: its status's telemetry block, or that the service is not running).

Rules this file keeps, and why:

- **It connects to nothing.** No socket, no request: the game's port, or any port a file names, is
  never touched. The one request the command makes is the dashboard's own status call, made in
  `scdash.py` (`cmd_telemetry_facts`) as `status` makes it. `test_telemetry_path` holds every
  `telemetry*.py` file to no socket write and no connect.
- **The passphrase is never shown.** `Secret.reveal()` is called in one function only, `_shape`,
  for its length and for the shape test, and neither can rebuild it. Every printed line from a file
  passes `mask()` first: on a line holding `passphrase` (case ignored) followed later by `=` or `:`
  and more text, everything after that mark becomes `<masked>`; a line holding `Bearer ` (case
  ignored) is cut there the same way; only then is a line cut to `CUT` characters. A `user.cfg` or
  an environment value can be echoed into the log, which is why.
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

from . import telemetry_auth, winutil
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
SOURCES = ("own", "both", "sdk")          # the dashboard's telemetry.source (config.TELEMETRY_SOURCES)
SERVICE_LOG = "service.log"
GENERATED = re.compile(r"[a-z]+(-[a-z]+)+")       # the game's generated shape [PTU: `pilot-vanguard-missile`]

_PHRASES_LOWER = tuple(p.lower() for p in PHRASES)
_STAMP = re.compile(rb"^<(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.(\d{1,6}))?Z>")   # UTC [seen]
_MESSAGE = re.compile(r"^<[^>]*>\s*")
_WORD = re.compile(r"passphrase", re.IGNORECASE)
_MARK = re.compile(r"[=:]")
_BEARER = re.compile(r"bearer ", re.IGNORECASE)
_OURS = re.compile(r"^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)(?:,\d{1,6})? \S+ telemetry: ")   # local time
_ROTATED = re.compile(r"^%s\.(\d{1,3})$" % re.escape(SERVICE_LOG))


# ---------------------------------------------------------------------------- the line rules

def mask(text):
    """`text` with what may follow a passphrase replaced by `<masked>` (see the module's text)."""
    m = _WORD.search(text)
    if m:
        mark = _MARK.search(text, m.end())
        if mark and text[mark.end():].strip():
            text = text[:mark.end()] + MASK
    b = _BEARER.search(text)
    if b:
        text = text[:b.end()] + MASK
    return text


def shown(text):
    """A line as it is printed: control characters out, masked, then cut at CUT characters."""
    text = mask(clean_text(text) or "")
    return text if len(text) <= CUT else text[:CUT - 3] + "..."


def _shape(secret):
    """(length, "generated" or "other") of a passphrase: the one place `reveal()` is called."""
    text = secret.reveal()
    return len(text), ("generated" if GENERATED.fullmatch(text) else "other")


# ---------------------------------------------------------------------------- times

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

def facts(log_file, live_dir, data_dir, service_lines=(), environ=None, source="own"):
    """(exit code, [lines]) for the command: the four parts of the module's text. `log_file` is the
    game's log, `live_dir` the game's LIVE folder (its profile and user.cfg), `data_dir` the
    dashboard's data folder (service.log, and the rescue file), `service_lines` the status lines
    `scdash.py` made, `environ` the environment for the switches (None: this process's).

    `source` (plan T1009 stage S4a): the dashboard's `telemetry.source`, printed under the title.
    With "sdk" the game's side is read switches only (`telemetry_auth.read_switches`: Python reads
    no passphrase there, R-P7), and the passphrase's facts are the bridge's (`scbridge facts`), which
    this command could run only through a function of `telemetry_sdk.py` (R-P10): S3 gave none, so
    part 3 says so instead of reading them."""
    out = ["Telemetry facts, read from files only (nothing here connects to the game)",
           "Source: %s" % (source if source in SOURCES else "own"), ""]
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

    out += _game_side(live_dir, data_dir, environ, first, last, source)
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
            out.append("    %s" % shown(text))
    for text in service_lines or ():
        out.append("  %s" % shown(text))
    return 0, out


def _game_side(live_dir, data_dir, environ, first, last, source="own"):
    """Part 3: the game's side, as `telemetry_auth.read_game_side` gives it; with `source` "sdk" as
    `telemetry_auth.read_switches` gives it, and no passphrase read (`facts`)."""
    sdk = source == "sdk"
    if sdk:
        side = telemetry_auth.read_switches(live_dir, environ)._asdict()
    else:
        side = telemetry_auth.read_game_side(live_dir, data_dir, environ)._asdict()
    out = ["3. The game's side (read from %s)" % (live_dir if live_dir is not None else "no LIVE folder")]
    for name in ("enabled", "port", "external", "triggers", "debug"):
        value = side[name]
        out.append("  %-12s %s" % (name, "None (no source says)" if value is None else value))
    stamp = side["stamp"] if isinstance(side["stamp"], dict) else {}
    for source in telemetry_auth.SOURCES:
        got = stamp.get(source)
        label = "rescue file" if source == "file" else source
        words = "%s, " % side["profile"] if source == "profile" else ""    # read, missing or unreadable
        if got is None:
            out.append("  %-12s %snot opened" % (label, words))
            continue
        t = got[0] / 1e9
        words += "written %s, %s bytes" % (when(t), format(got[1], ","))
        if source == "profile":
            words += ": %s" % relation(t, first, last)
        out.append("  %-12s %s" % (label, words))
    if sdk:
        out.append("  Passphrase: not read here (source sdk: CIG's bridge reads it). Its facts come from")
        out.append("    `scbridge facts`, which telemetry_sdk.py has no function to run yet (stage S3 gave none)")
        return out
    out.append("  Passphrase, per source (never its text):")
    held = {source: _shape(secret) for source, secret in side["candidates"]}
    for i, source in enumerate(telemetry_auth.SOURCES):
        if source in held:
            length, shape = held[source]
            out.append("    %-10s found, %d characters, shape: %s" % (source, length, shape))
        else:
            out.append("    %-10s none found%s" % (source, " (or the same text as a source above)" if i else ""))
    return out
