"""The closing state's reader: `scdash.py last` (plan T539 §5.6).

What is known now of the game's state, each value with the time it was last known, for the console:
with no RUN, `closing.merge` of `last.json`'s items (`closing.load`) and the newest recording's own fold
(`closing.fold` over the lines `recordread.load` reads, a torn last line skipped); with RUN, that
recording's fold alone, no base. Beside it, the log's part: the session summary in `data/sessions/`
whose `start` is within SUMMARY_SLACK_MS of one of the recording's `log` lines' `first`.

**Problems**, each once, as `Problem:` lines: `last.json` missing, unreadable or reached through a link;
the recording cut short (no `end` line and not open); and the self-check: when the newest recording has
its `end` line and `last.json` names it, every item of the fold must be in `last.json` with the same
value and time, else "last.json and the recording disagree on N items" with the first three names. A
`Problem:` line holds no value and no path beyond a file's name.

**What is shown.** The groups You, Ship, Flight and The page; every other name (the `o.` names, the
other readings) only with `--all`, under Other. The Ship group's VTOL line only when the recording shows
the VTOL word of the closing state's class changing within one stay (T555, `vtol_moved`): the stream sends
a word for a ship without VTOL too, so otherwise the reading is one of the others. Times are local, from the PC's zone (`tz` for the
tests), with a date when on another day than `now`; an item older than the recording's start ends
with "(an earlier recording)". Read only: nothing here writes anywhere, and the output goes to the
console alone.

`--list`: one line a recording, newest first, with the balance at its close: from `closings.jsonl`
when that file exists (the last line of a name wins), else by folding the recordings on disk.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import closing, recordread
from .server import _plain
from .words import clean_text

LAST = "last.json"
CLOSINGS = "closings.jsonl"
LAST_MAX_BYTES = 1 << 20             # a larger last.json is not read (the writer's own bound)
CLOSINGS_MAX_BYTES = 32 << 20        # nor a larger closings.jsonl
SUMMARY_MAX_BYTES = 4 << 20          # nor a larger session summary
SUMMARIES = "sessions"
SUMMARY_SLACK_MS = 60_000            # a summary whose start is this close to a `log` line's first is the session's
SUMMARY_NAME_RE = re.compile(r"(\d{4})-(\d\d)-(\d\d)T(\d\d)-(\d\d)-(\d\d)Z_[0-9A-Za-z]+\.json")
ENDED = ("complete", "abandoned", "failed", "withdrawn")   # state.ENDED: a contract not in these was open
MAX_TITLES = 8
NO_RECORDING = "no recording yet"

# (name, label) per group, in order. `seat` is locomotion and crew_role on one line.
YOU = (("balance_auec", "Balance"), ("seat", "Seat"), ("health", "Health"), ("hunger", "Hunger"),
       ("thirst", "Thirst"), ("oxygen_frac", "Oxygen"), ("body_temperature_c", "Body temperature"))
SHIP = (("vehicle_class", "Class"), ("vehicle_type", "Type"), ("fuel_hydrogen_frac", "Hydrogen fuel"),
        ("fuel_quantum_frac", "Quantum fuel"), ("gear", "Gear"), ("vtol", "VTOL"), ("landed", "Landed"),
        ("lights_on", "Lights"), ("light_amplification", "LAMP"), ("power_powerplants", "Power plant"),
        ("power_engines", "Engines power"), ("power_weapons", "Weapons power"),
        ("power_shield_generators", "Shield generators"), ("power_shield_emitters", "Shield emitters"),
        ("power_coolers", "Coolers"), ("power_life_support", "Life support"),
        ("power_gravity_generators", "Gravity generators"), ("power_sensors", "Sensors"),
        ("decoys", "Decoys"), ("noise", "Noise"))
FLIGHT = (("speed_mps", "Speed"), ("altitude_m", "Altitude"), ("radar_altitude_m", "Radar altitude"),
          ("vertical_speed_mps", "Vertical speed"), ("heading_deg", "Heading"), ("g_force", "G force"),
          ("g_limit", "G limit"), ("boost_engaged", "Boost"), ("boost_critical", "Boost critical"),
          ("boost_reserves_frac", "Boost reserve"))
PAGE = tuple(("page." + k, label) for k, label in (("state", "State"), ("where", "Place"), ("ship", "Ship"),
                                                    ("view", "View"), ("mode", "Mode"), ("master", "Master"),
                                                    ("op", "Operator")))
UNITS = {"speed_mps": "m/s", "vertical_speed_mps": "m/s", "altitude_m": "m", "radar_altitude_m": "m",
         "heading_deg": "deg", "g_force": "g", "g_limit": "g", "body_temperature_c": "C"}
ON_OFF = ("lights_on", "light_amplification", "boost_engaged")      # and every power_ name
WARN_WORDS = {"pwr": "power", "wpn": "weapons", "thr": "thrusters", "shld": "shields", "cool": "coolers",
              "qdrv": "quantum drive", "radr": "radar", "prox": "proximity", "hit": "hit", "misl": "missile"}
LABEL_W = 20
VALUE_W = 22
# T555: the stream sends a VTOL word for every ship, one with no VTOL included: the C8R Pisces read
# DEPLOYED in every stay of run-2026-12-09T23-06-15 and never changed [seen], and has no VTOL thrusters
# [ref: the Star Citizen Wiki API; its vehicle file in Data.p4k is encrypted in 4.10.3, not read]. So the
# Ship group names the VTOL only for the class the closing state names, when the recording shows that
# class's VTOL word changing within one stay: the band's own rule (readouts.py, DECISIONS TM-19), read
# from the lines (`vtol_moved`). Otherwise the reading is not the ship's state: it stays in the recording
# and in `last.json` as it came, and `--all` lists it under Other by its own name.
VTOL_WORDS = ("RETRACTED", "DEPLOYED", "RETRACTING", "DEPLOYING")   # readouts.VTOL's words
VTOL_SETTLE_MS = 1000               # readouts.SETTLE_S: a stay's first second can be partial


# ---------------------------------------------------------------------------- reading

def record_dir(data_dir):
    return recordread.record_dir(data_dir)


def _read_small(path, limit):
    """(bytes, problem): the file's bytes when it is a plain file (no link, junction or second name) in
    a plain folder and at most `limit` bytes; else (None, "missing" | "link" | "unreadable")."""
    path = Path(path)
    try:
        if not os.path.lexists(path):
            return None, "missing"
    except (OSError, ValueError):
        return None, "unreadable"
    if not _plain(path.parent, folder=True) or not _plain(path):
        return None, "link"
    try:
        if path.stat().st_size > limit:
            return None, "unreadable"
        return path.read_bytes(), None
    except OSError:
        return None, "unreadable"


def read_last(data_dir):
    """(items, recording, problem) of `last.json`: closing.load's judgment, and the problem's text (or None)."""
    raw, fault = _read_small(record_dir(data_dir) / LAST, LAST_MAX_BYTES)
    if fault == "missing":
        return {}, None, "last.json is missing"
    if fault == "link":
        return {}, None, "last.json is reached through a link: not read"
    try:
        obj = json.loads(raw.decode("utf-8")) if raw is not None else None
    except (UnicodeDecodeError, ValueError, RecursionError):
        obj = None
    if not isinstance(obj, dict) or closing.load(obj) == ({}, None):
        return {}, None, "last.json cannot be read"
    items, rec = closing.load(obj)
    return items, rec, None


def read_closings(data_dir):
    """{name: (items, recording)} from closings.jsonl, the last line of a name winning; None when the
    file does not exist or cannot be read."""
    raw, fault = _read_small(record_dir(data_dir) / CLOSINGS, CLOSINGS_MAX_BYTES)
    if raw is None:
        return None
    out = {}
    for piece in raw.split(b"\n"):
        try:
            obj = json.loads(piece.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            continue
        items, rec = closing.load(obj)
        if rec is not None:
            out[rec["name"]] = (items, rec)
    return out


def _first_ms(text):
    try:
        return int(datetime.strptime(text[:23], "%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def find_summary(data_dir, rec, start_ms=None):
    """(file name, summary dict) of the session summary for this recording, or (None, None): its `start`
    within SUMMARY_SLACK_MS of a `log` line's `first`, the recording's newest `log` line first, and its
    `end` not more than SUMMARY_SLACK_MS before `start_ms` (a recording opened at "game appeared" can
    carry the run before as its first `log` line: recordread.log_for, T278 fault A)."""
    folder = Path(data_dir) / SUMMARIES
    firsts = [ms for ms in (_first_ms(x.get("first")) for x in reversed(rec.logs) if isinstance(x.get("first"), str))
              if ms is not None]
    if not firsts or not _plain(folder, folder=True):
        return None, None
    try:
        names = os.listdir(folder)
    except OSError:
        return None, None
    near = []
    for n in names:
        m = SUMMARY_NAME_RE.fullmatch(n)
        if not m:
            continue
        try:
            ms = int(datetime(*(int(g) for g in m.groups()), tzinfo=timezone.utc).timestamp() * 1000)
        except (ValueError, OverflowError):
            continue
        near.append((n, ms))
    for f in firsts:
        for n, ms in sorted(near, key=lambda x: abs(x[1] - f)):
            if abs(ms - f) > SUMMARY_SLACK_MS + 1000:       # the name holds whole seconds
                break
            raw, _ = _read_small(folder / n, SUMMARY_MAX_BYTES)
            try:
                doc = json.loads(raw.decode("utf-8")) if raw is not None else None
            except (UnicodeDecodeError, ValueError, RecursionError):
                doc = None
            start = _first_ms(doc.get("start")) if isinstance(doc, dict) and isinstance(doc.get("start"), str) else None
            end = _first_ms(doc.get("end")) if start is not None and isinstance(doc.get("end"), str) else None
            if start is not None and abs(start - f) <= SUMMARY_SLACK_MS and not (
                    end is not None and start_ms is not None and end < start_ms - SUMMARY_SLACK_MS):
                return n, doc
    return None, None


def _text(v, limit=closing.MAX_TEXT):
    return clean_text(v)[:limit] if isinstance(v, str) else None


def summary_part(name, doc):
    """The log's part of the summary: how and when the session ended, the last place, the ships, the
    contracts still open, refinery orders, trade totals. Texts cleaned and cut; nothing else of it."""
    ended = doc.get("ended") if isinstance(doc.get("ended"), dict) else {}
    places = [p for p in (doc.get("places") or []) if isinstance(p, dict)] if isinstance(doc.get("places"), list) else []
    ships = [s for s in (doc.get("ships") or []) if isinstance(s, dict)] if isinstance(doc.get("ships"), list) else []
    contracts = [c for c in (doc.get("contracts") or []) if isinstance(c, dict)] if isinstance(doc.get("contracts"), list) else []
    open_ = [c for c in contracts if c.get("status") not in ENDED]
    refinery = [r for r in (doc.get("refinery") or []) if isinstance(r, dict)] if isinstance(doc.get("refinery"), list) else []
    totals = doc.get("trade_totals") if isinstance(doc.get("trade_totals"), dict) else {}
    names = []
    for s in ships:
        n = _text(s.get("name"))
        if n and n not in names:
            names.append(n)
    return {"file": name,
            "ended": _text(ended.get("how")), "ended_t": _first_ms(ended.get("t")) if isinstance(ended.get("t"), str) else None,
            "last_place": _text(places[-1].get("name")) if places else None,
            "ships": names[:MAX_TITLES],
            "contracts_open": len(open_),
            "open_titles": [t for t in (_text(c.get("title")) for c in open_) if t][:MAX_TITLES],
            "refinery_orders": len(refinery),
            "trade": {k: totals.get(k) for k in ("spent", "earned", "rewards")
                      if isinstance(totals.get(k), (int, float)) and not isinstance(totals.get(k), bool)}}


def vtol_moved(lines):
    """The ship classes whose `vtol` word changed within one stay in these recording lines (T555), as
    a set. A stay is the time a `tel` reading `vehicle_class` holds one value: it ends when the class
    changes or stops (`r` null, a `full` line without it, a null value), and at a `head`, a "game gone"
    or an `end`. Words are those of VTOL_WORDS (UNSPECIFIED is none): the word holding once the stay's
    first VTOL_SETTLE_MS have passed, then any other word later in the stay, moves the class. Lines
    that are not dicts, or without an int `t`, are skipped. Never raises."""
    moved = set()
    cls = start = base = vtol = None
    try:
        for d in lines:
            if not isinstance(d, dict) or type(d.get("t")) is not int:
                continue
            k, t = d.get("k"), d["t"]
            if k == "head" or k == "end" or (k == "svc" and d.get("what") == "game gone"):
                cls = start = base = vtol = None
                continue
            if k != "tel":
                continue
            r = d.get("r")
            if not isinstance(r, dict):
                cls = start = base = vtol = None
                continue
            if cls is not None and t - start >= VTOL_SETTLE_MS and base is None and vtol in VTOL_WORDS:
                base = vtol                                 # what held at the settle mark
            full = d.get("full") == 1 and type(d.get("full")) is int
            if "vtol" in r or full:
                vtol = r.get("vtol")
            if "vehicle_class" in r or full:
                c = r.get("vehicle_class")
                c = c if isinstance(c, str) and c else None
                if c != cls:
                    cls, start, base = c, t, None
            if cls is not None and t - start >= VTOL_SETTLE_MS and vtol in VTOL_WORDS:
                if base is None:
                    base = vtol
                elif vtol != base:
                    moved.add(cls)
    except (TypeError, ValueError, OverflowError):
        pass
    return moved


def gather(data_dir, run=None):
    """What `last` shows, as data: {"recording", "items", "summary", "problems", "vtol_moved"}, plus
    "_open" (the recording is still being written). None when there is neither a recording nor a
    last.json. `vtol_moved`: the classes whose VTOL the recording read shows moving (`vtol_moved`)."""
    paths = recordread.recordings(data_dir)
    problems, items, rec_info, summary = [], {}, None, None
    if run is not None:
        path = recordread.find_recording(run, data_dir)
    else:
        path = paths[-1] if paths else None
        l_items, l_rec, fault = read_last(data_dir)
        if fault:
            problems.append(fault)
        if path is None and fault == "last.json is missing":
            return None
        items, rec_info = dict(l_items), l_rec
    rec, moved = None, set()
    if path is not None:
        rec = recordread.load(path, data_dir)
        moved = vtol_moved(rec.lines)
        c = closing.fold(rec.lines, name=path.name)
        own = c.items()
        if run is None and rec.end is not None and rec_info is not None and rec_info.get("name") == path.name:
            off = [n for n in sorted(own) if n not in items or items[n]["t"] != own[n]["t"]
                   or items[n]["v"] != own[n]["v"] or type(items[n]["v"]) is not type(own[n]["v"])]
            if off:
                problems.append("last.json and the recording disagree on %d item%s (%s)"
                                % (len(off), "s"[:len(off) != 1], ", ".join(off[:3])))
        items = closing.merge(items, own) if run is None else own
        rec_info = c.recording()
        if rec.end is None and not rec.open:
            problems.append("the %s recording was cut short (no end line)" % ("newest" if run is None else "chosen"))
        name, doc = find_summary(data_dir, rec, rec_info.get("start"))
        summary = summary_part(name, doc) if doc is not None else None
    return {"recording": rec_info, "items": items, "summary": summary, "problems": problems,
            "vtol_moved": sorted(moved), "_open": bool(rec is not None and rec.open)}


# ---------------------------------------------------------------------------- the words

def _dt(ms, tz):
    return datetime.fromtimestamp(ms / 1000, tz) if tz is not None else datetime.fromtimestamp(ms / 1000).astimezone()


def _clock(dt, seconds=True):
    return (dt.strftime("%I:%M:%S %p") if seconds else dt.strftime("%I:%M %p")).lstrip("0")


def when(ms, tz=None, now_ms=None, seconds=True):
    """A moment in local time: "1:11:51 PM" today, "Dec 8, 8:03 PM" on another day; "?" for none."""
    if not isinstance(ms, int) or isinstance(ms, bool):
        return "?"
    try:
        dt = _dt(ms, tz)
        today = _dt(now_ms, tz).date() if now_ms is not None else datetime.now(dt.tzinfo).date()
    except (OverflowError, OSError, ValueError):
        return "?"
    if dt.date() == today:
        return _clock(dt, seconds)
    return "%s %d, %s" % (dt.strftime("%b"), dt.day, _clock(dt, False))


def _day(ms, tz):
    dt = _dt(ms, tz)
    return "%s, %s %d, %s" % (dt.strftime("%a"), dt.strftime("%b"), dt.day, _clock(dt, False))


def value_words(name, v):
    if v is None:
        return "-"
    if isinstance(v, bool):
        if name.startswith("power_") or name in ON_OFF:
            return "on" if v else "off"
        return "yes" if v else "no"
    if isinstance(v, str):
        return clean_text(v)[:closing.MAX_TEXT] or "-"
    if name == "balance_auec" and isinstance(v, int):
        return "{:,} aUEC".format(v)
    if name.endswith("_frac") and isinstance(v, (int, float)):
        return "%.1f%%" % (v * 100)
    unit = UNITS.get(name)
    if isinstance(v, int):
        text = "{:,}".format(v)
    elif name in ("altitude_m", "radar_altitude_m", "heading_deg"):
        text = "{:,}".format(int(round(v)))
    elif name in ("g_force", "g_limit"):
        text = "%.2f" % v
    elif name.startswith("o."):
        text = ("%.4g" % v)
    else:
        text = "%.1f" % v
    return "%s %s" % (text, unit) if unit else text


def _seat(items):
    parts = [items[n] for n in ("locomotion", "crew_role") if n in items]
    if not parts:
        return None
    words = [value_words("seat", p["v"]) for p in parts]
    t = max(p["t"] for p in parts)
    return {"v": ", ".join(words), "t": t}


def _line(label, text, t, start, tz, now_ms):
    old = " (an earlier recording)" if start is not None and t < start else ""
    return "  %-*s %-*s %s%s" % (LABEL_W - 1, label, VALUE_W - 1, text, when(t, tz, now_ms), old)


def warn_items(items):
    return sorted(n for n in items if n.startswith("warn_") and items[n]["v"] != "NOMINAL")


def render(doc, tz=None, now_ms=None, show_all=False):
    """The text of `scdash.py last` for gather()'s doc."""
    rec = doc["recording"] or {}
    items = doc["items"]
    start = rec.get("start")
    out = []
    name = rec.get("name") or "?"
    stem = name[:-len(".jsonl")] if name.endswith(".jsonl") else name
    if isinstance(start, int):
        span = _day(start, tz)
        end = rec.get("end")
        if isinstance(end, int):
            same = _dt(end, tz).date() == _dt(start, tz).date()
            span += " to %s" % (_clock(_dt(end, tz), False) if same else when(end, tz, start, seconds=False))
            if rec.get("why"):
                span += " (%s)" % clean_text(rec["why"])[:40]
        else:
            span += " (still open)" if doc.get("_open") else " (cut short)"
    else:
        span = "?"
    out.append("%-*s %s   %s" % (LABEL_W - 4, "Last recording", stem, span))
    if isinstance(rec.get("game_gone"), int):
        out.append("%-*s %s" % (LABEL_W - 4, "Game gone", when(rec["game_gone"], tz, now_ms)))
    out.append("Each value with the time it was last known.")
    out.append("")
    used = set()
    groups = [("You", YOU), ("Ship", SHIP), ("Flight", FLIGHT), ("The page", PAGE)]
    cls = (items.get("vehicle_class") or {}).get("v")
    vtol_ship = isinstance(cls, str) and cls in (doc.get("vtol_moved") or ())
    for title, table in groups:
        lines = []
        for n, label in table:
            if n == "vtol" and not vtol_ship:
                continue                                  # T555: not this ship's state; Other with --all
            e = _seat(items) if n == "seat" else items.get(n)
            used.update(("locomotion", "crew_role") if n == "seat" else (n,))
            if e is not None:
                text = e["v"] if n == "seat" else value_words(n, e["v"])
                lines.append(_line(label, text, e["t"], start, tz, now_ms))
            if n == "power_sensors":
                for w in warn_items(items):
                    label = "Warning, " + WARN_WORDS.get(w[len("warn_"):], w[len("warn_"):])
                    lines.append(_line(label, value_words(w, items[w]["v"]), items[w]["t"], start, tz, now_ms))
        used.update(n for n in items if n.startswith("warn_"))
        if lines:
            out.append(title)
            out.extend(lines)
    rest = sorted(n for n in items if n not in used)
    if show_all and rest:
        out.append("Other")
        out.extend(_line(n, value_words(n, items[n]["v"]), items[n]["t"], start, tz, now_ms) for n in rest)
    elif rest:
        out.append("%d more item%s with --all." % (len(rest), "s"[:len(rest) != 1]))
    s = doc.get("summary")
    if s is not None:
        out.append("From the log's summary of this session (data/sessions/%s)" % s["file"])
        if s["ended"]:
            out.append("  %-*s %s" % (LABEL_W - 1, "Ended", s["ended"] + (", " + when(s["ended_t"], tz, now_ms)
                                                                         if s["ended_t"] is not None else "")))
        if s["last_place"]:
            out.append("  %-*s %s" % (LABEL_W - 1, "Last place", s["last_place"]))
        if s["ships"]:
            out.append("  %-*s %s" % (LABEL_W - 1, "Ships", ", ".join(s["ships"])))
        out.append("  %-*s %d" % (LABEL_W - 1, "Contracts open", s["contracts_open"]))
        for title in s["open_titles"]:
            out.append("    %s" % title)
        if s["refinery_orders"]:
            out.append("  %-*s %d" % (LABEL_W - 1, "Refinery orders", s["refinery_orders"]))
        if s["trade"]:
            out.append("  %-*s %s" % (LABEL_W - 1, "Trade", ", ".join("%s %s aUEC" % (k, "{:,.0f}".format(v))
                                                                     for k, v in s["trade"].items())))
    elif doc["recording"] is not None:
        out.append("No session summary of the log matches this recording.")
    for p in doc["problems"]:
        out.append("Problem: %s" % p)
    return "\n".join(clean_text(x) if x else x for x in out) + "\n"


def render_list(rows, tz=None, now_ms=None):
    if not rows:
        return NO_RECORDING + "\n"
    out = []
    for items, rec in rows:
        name = rec["name"][:-len(".jsonl")]
        start = rec.get("start")
        span = _day(start, tz) if isinstance(start, int) else "?"
        end = rec.get("end") if isinstance(rec.get("end"), int) else rec.get("game_gone")
        span += " to %s" % (when(end, tz, start, seconds=False) if isinstance(end, int) and isinstance(start, int) else "?")
        why = " (%s)" % clean_text(rec["why"])[:40] if rec.get("why") else ""
        b = items.get("balance_auec")
        bal = value_words("balance_auec", b["v"]) if b and isinstance(b["v"], int) and not isinstance(b["v"], bool) else "-"
        out.append("%s   %s%s   %s" % (name, span, why, bal))
    return "\n".join(clean_text(x) for x in out) + "\n"


def list_rows(data_dir):
    """(items, recording) per recording, newest first: closings.jsonl when it exists, else each
    recording on disk folded."""
    kept = read_closings(data_dir)
    if kept is not None:
        rows = list(kept.values())
    else:
        idx = recordread.read_index(data_dir)
        rows = []
        for p in recordread.recordings(data_dir):
            c = closing.fold(recordread.load(p, index=idx).lines, name=p.name)
            rows.append((c.items(), c.recording()))
    from . import recorder
    return sorted(rows, key=lambda r: recorder.name_key(r[1]["name"]) or (0, 0), reverse=True)


def command(data_dir, run=None, list_=False, json_=False, show_all=False, tz=None, now_ms=None):
    """(text, exit code) of `scdash.py last`. `tz`, `now_ms`: for the tests (None: the PC's zone, now)."""
    if list_:
        rows = list_rows(data_dir)
        if json_:
            return recordread.dumps([{"recording": r, "items": i} for i, r in rows]) + "\n", 0 if rows else 1
        return render_list(rows, tz, now_ms), 0 if rows else 1
    doc = gather(data_dir, run)
    if doc is None:
        if json_:
            return recordread.dumps({"recording": None, "items": {}, "summary": None,
                                     "problems": [NO_RECORDING]}) + "\n", 1
        return NO_RECORDING + "\n", 1
    if json_:
        return recordread.dumps({k: doc[k] for k in ("recording", "items", "summary", "problems")}) + "\n", 0
    return render(doc, tz, now_ms, show_all), 0
