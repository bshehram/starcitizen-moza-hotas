"""The trade desk in the dashboard's service (plan T943 stage TD2; dashboard/CLAUDE.md, "The trade desk").

A press on Cargo posts `POST /api/trade/ask`; the service checks its switch and that no run is under way,
answers at once, and `Desk.ask` starts the trade reader, `tools/trade.py`, as a child process on a worker
thread of its own (`Desk._run`). The reader refreshes its own cache under its own rules and allowlist and
prints one JSON object; `trim` keeps only the keys the views read, by name, and the answer is written whole
to `data/trade/desk.json` (`write_answer`) and handed to the views through `hints["trade"]` (`Desk.hint`).
`POST /api/trade/pin` copies one row of the answer in hand into the user block (`pin_record`), and
`mark_done` marks its steps from the log's own trades.

The rules this module keeps (plan T943, R-S1 to R-S9, R-N1, R-N2, R-N4):

- It imports no network module and never imports `sctrade`: the dashboard's process opens no socket to
  another host. The reader does, as it does when a Claude session runs it.
- One function builds every list of arguments, `commands`. Nothing a request carries is in it: the ship and
  the place come from the log's state (a name passes only by `safe_name`), the budget is the live balance the
  service read from the game's stream (a whole number above 0 only, `budget_arg`; the user's answer to Q3 of
  the plan, Dec 17: the balance is the route budget, sent to CargoDeck's route finder by the reader).
- The child runs with no shell, its stdin closed, no window, below normal priority, its stdout read to at
  most 2 MB, its stderr read only to count its request lines. It is ended at its time limit.
- A failed run never replaces a good answer; it is kept in memory as `failed` ({"when", "reason"}).
- One run at a time, none within GAP_SECONDS of the last one's end.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from . import config

TEST_ENV = "SCDASH_TEST_TRADE"         # under the tests' fence, the stand-in script a live test instance runs
SCRIPT = Path("tools") / "trade.py"    # under the repo root: the one script a desk run starts
FOLDER = "trade"                       # under the data folder
DESK_NAME = "desk.json"
SCHEMA = 1

ROUTES_TIMEOUT = 180.0                 # R-S2: a weekly full sync of sc-trade.tools is about 90 s
MARKET_TIMEOUT = 30.0
GAP_SECONDS = 30.0                     # R-S4: an ask within this of the last run's end starts nothing
MAX_OUT = 2 * 1024 * 1024              # stdout read to at most this; past it the answer is not read
MAX_FILE = 4 * 1024 * 1024             # desk.json larger than this is not read at the start
MAX_TEXT = 60                          # R-S5: every string cut to this
REASON_MAX = 120                       # the reader's own reason for an exit 2, a sentence (`reader_reason`)
MAX_CD_ROWS, MAX_OWN_ROWS, MAX_MARKET_ROWS = 10, 10, 12
MAX_OWN_SCAN = 100                     # own rows looked at for the 10 best (the reader prints 20 with --top 10)
MAX_LEGS, MAX_NOTES, MAX_FLAGS, MAX_WARNINGS = 2, 3, 4, 2
MAX_BUDGET = 10 ** 12                  # a balance above this is not a balance (readouts' own cap is lower)
NAME_MAX = 60                          # R-S3: a ship or place name on the command line, 1 to 60 characters
REQUEST_RE = re.compile(r" (GET|POST) ")

# R-S7: the reasons a run fails, as the page words them.
NO_DATA = "no price data could be read (is the PC online?)"
TIMED_OUT = "the trade reader did not finish in 3 minutes"
UNKNOWN_SHIP = "the trade reader does not know this ship"    # an exit 2 with no reason readable (`reader_reason`)
FAILED = "the trade reader failed (exit %s)"
NOT_STARTED = "the trade reader could not be started"
UNREADABLE = "the trade reader's answer could not be read"

# The answers of the two routes (R-S1, R-S3, R-S4, R-N2).
OFF_ERROR = "the trade desk is off"
BUSY_ERROR = "a desk run is under way"
NO_SHIP_ERROR = "no ship known yet"
STALE_KEY_ERROR = "that row is not in the desk's answer: ask again"
KEY_RE = re.compile(r"r[0-9a-f]{24}")
SHIP_HOWS = ("aboard", "last flown")    # where the ship a press sends came from (R-S3; review T951 F-e)

_CREATION = (getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))


# --------------------------------------------------------------------------- the command line

def safe_name(name):
    """R-S3: a ship or place name goes on a command line only when it is 1 to 60 printable characters,
    does not start with "-" or a space, and holds no quote or backslash. Anything else counts as unknown."""
    return (isinstance(name, str) and 0 < len(name) <= NAME_MAX and name.isprintable()
            and not name.startswith(("-", " ")) and not any(c in name for c in "\"'`\\"))


def budget_arg(balance):
    """The balance as the reader's `--budget`: the text of a whole number from 1 to MAX_BUDGET, or None
    (no budget: a bool, a float, a negative number, zero and anything else)."""
    if type(balance) is not int or not 0 < balance <= MAX_BUDGET:
        return None
    return "%d" % balance


def commands(ship, place, balance, script, python=None):
    """Every list of arguments a desk run may start (R-S2, R-S3), or None when the ship cannot go on a
    command line: {"routes": [(start_how, argv), ...] in the order they are tried, "market": argv}.
    `start_how` is "log" (`--from <place>`, only with a safe place), "store" (no start: the reader takes the
    ship's place from the Guide's store), None (`--no-start`). The one place a list of arguments is made."""
    if not safe_name(ship):
        return None
    base = [python or sys.executable, "-B", str(script)]
    budget = budget_arg(balance)
    tail = (["--budget", budget] if budget is not None else []) + ["--auto-load", "--stations-only", "--systems", "all",
                                                                      "--top", "10", "--json"]
    starts = ([("log", ["--from", place])] if safe_name(place) else []) + [("store", []), (None, ["--no-start"])]
    return {"routes": [(how, base + ["routes", "--ship", ship] + start + tail) for how, start in starts],
            "market": base + ["market", "--auto-load", "--stations-only", "--systems", "all", "--top", "12",
                                    "--json", "--offline"]}


def run_child(argv, cwd, timeout, popen=subprocess.Popen):
    """One child to its end or its limit: {"exit": int or None, "out": bytes (at most MAX_OUT + 1),
    "requests": int, "timed_out": bool, "error": None or the OSError's class name}. Never raises."""
    got = {"out": b"", "requests": 0}
    try:
        proc = popen(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, creationflags=_CREATION)
    except (OSError, ValueError) as e:
        return {"exit": None, "out": b"", "requests": 0, "timed_out": False, "error": e.__class__.__name__}

    def read_out():
        parts, n = [], 0
        try:
            while True:
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                if n <= MAX_OUT:
                    parts.append(chunk[:MAX_OUT + 1 - n])
                n += len(chunk)
        except (OSError, ValueError):
            pass
        got["out"] = b"".join(parts)

    def read_err():
        try:
            for line in proc.stderr:
                if REQUEST_RE.search(line.decode("utf-8", "replace")):
                    got["requests"] += 1
        except (OSError, ValueError):
            pass

    readers = [threading.Thread(target=f, daemon=True, name="scdash-trade-pipe") for f in (read_out, read_err)]
    for t in readers:
        t.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            proc.kill()                        # the child this desk started, never another process
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    for t in readers:
        t.join(5)
    for f in (proc.stdout, proc.stderr):
        try:
            f.close()
        except (OSError, ValueError):
            pass
    return {"exit": None if timed_out else proc.returncode, "out": got["out"], "requests": got["requests"],
            "timed_out": timed_out, "error": None}


# --------------------------------------------------------------------------- the trim (R-S5)

def text(v, n=MAX_TEXT):
    """A string scrubbed (control, format and other non-printing characters out, runs of space as one)
    and cut to `n` (MAX_TEXT); anything else None."""
    if not isinstance(v, str):
        return None
    s = "".join(" " if c.isspace() else c for c in v if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(s.split())[:n]


def reader_reason(out):
    """The reader's own reason for a `routes` exit 2 (review T951, T950's note): tools/trade.py prints it
    as the first line of its stdout (`say`, which writes to stdout; its stderr holds the request lines),
    "no ship matches ..." for a ship it does not know, "The cargo size of ... is not known [game]: ..." for
    a ship with no cargo size. That line scrubbed as `text` does and cut to REASON_MAX, or None: no line
    with a printable character, not UTF-8, or more than MAX_OUT bytes."""
    if not isinstance(out, bytes) or len(out) > MAX_OUT:
        return None
    try:
        lines = out.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    return next((t for t in (text(x, REASON_MAX) for x in lines) if t), None)


def number(v):
    """A finite int or float that is not a bool, else None."""
    if type(v) in (int, float) and (type(v) is int or math.isfinite(v)):
        return v if type(v) is float or abs(v) <= 10 ** 15 else None
    return None


def flag(v):
    return v if isinstance(v, bool) else None


def scalar(v):
    """A list element of mixed kind (`auto_load`'s list): a bool, a number or None."""
    return v if isinstance(v, bool) else number(v)


# Specs: a dict spec maps a key to its spec; ("list", spec, cap) a list; a function a scalar.
_END_OWN = {"terminal": text, "system": text, "price": number, "qty": number, "ts_utc": text, "age_h": number,
            "age_mark": text, "src": text, "flags": ("list", text, MAX_FLAGS)}
_LEG_OWN = {"commodity": text, "load": number, "profit": number, "jumps": number, "minutes": number,
            "flags": ("list", text, MAX_FLAGS), "auto_load": ("list", scalar, 2), "buy": _END_OWN, "sell": _END_OWN}
_ROW_OWN = {"kind": text, "profit": number, "minutes": number, "profit_per_hour": number,
            "start_minutes": number, "flags": ("list", text, MAX_FLAGS), "legs": ("list", _LEG_OWN, MAX_LEGS)}
_OURS = {"price": number, "src": text, "age_h": number, "flags": ("list", text, MAX_FLAGS)}
_END_CD = {"name": text, "system": text, "price": number, "source": text, "stock": number, "demand": number,
           "auto_load": flag, "terminal": text, "ours": _OURS, "match": {"src": text, "age_h": number}}
_ROW_CD = {"rank": number, "commodity": text, "load": number, "net_profit": number, "fees": number, "fuel": number,
           "minutes": number, "profit_per_hour": number, "jump": flag, "start_minutes": number,
           "buy": _END_CD, "sell": _END_CD,
           "check": {"verdict": text, "detail": text, "notes": ("list", text, MAX_NOTES)}}
_CARGODECK = {"state": text, "reason": text, "asked_utc": text, "age_min": number, "patch": text,
              "updated_utc": text, "note": text, "outside_systems": number, "best_confirmed": number}
_ROUTES = {"command": text, "generated_utc": text, "warnings": ("list", text, MAX_WARNINGS),
           "ship": {"name": text, "cargo_scu": number, "cargo_how": text, "at": text, "at_how": text},
           "start": {"place": text, "name": text, "system": text, "how": text}}
_MARKET_ROW = {"rank": number, "commodity": text, "terminal": text, "place": text, "system": text, "price": number,
               "src": text, "ts_utc": text, "age_h": number, "age_mark": text, "flags": ("list", text, MAX_FLAGS),
               "average": number, "average_src": text, "change_pct": number, "auto_load": flag}
_MARKET = {"command": text, "generated_utc": text, "warnings": ("list", text, MAX_WARNINGS),
           "rows": ("list", _MARKET_ROW, MAX_MARKET_ROWS),
           "totals": {"commodities": number, "listed": number},
           "left_out": {"flat": number, "no_average": number, "unconfirmed": number, "manual_load": number,
                        "not_station": number, "illegal": number, "unknown_legality": number}}


def _keep(v, spec):
    if isinstance(spec, dict):
        if not isinstance(v, dict):
            return None
        return {k: _keep(v[k], s) for k, s in spec.items() if isinstance(k, str) and k in v}
    if isinstance(spec, tuple):
        if not isinstance(v, list):
            return None
        return [_keep(x, spec[1]) for x in v[:spec[2]]]
    return spec(v)


def _end_key(end, own):
    """R-N1: an end as it goes into a row's key: the reader's terminal key where the end has one (a
    CargoDeck end's `terminal`), else the cleaned name and system (an own row's `terminal` is a name)."""
    end = end if isinstance(end, dict) else {}
    if not own and end.get("terminal"):
        return ["t", end["terminal"]]
    name = end.get("terminal") if own else end.get("name")
    return ["n", (name or "").casefold(), (end.get("system") or "").casefold()]


def row_key(kind, legs, own):
    """R-N1: "r" and 24 hex digits, a digest of the row's kind and, per leg, the commodity and the two ends.
    `legs` are trimmed legs (each with `commodity`, `buy`, `sell`)."""
    parts = [kind or ""] + [[(leg.get("commodity") or "").casefold(), _end_key(leg.get("buy"), own),
                             _end_key(leg.get("sell"), own)] for leg in legs if isinstance(leg, dict)]
    return "r" + hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode("ascii")).hexdigest()[:24]


def _rows(given, spec, cap, keep_rank=None):
    rows = [x for x in given if isinstance(x, dict)] if isinstance(given, list) else []
    kept = rows[:cap]
    if keep_rank is not None and not any(r.get("rank") == keep_rank for r in kept):
        extra = [r for r in rows[cap:] if r.get("rank") == keep_rank][:1]
        kept = kept + extra                    # the best confirmed row leads the desk: kept past the cap
    return [_keep(r, spec) for r in kept]


def trim_routes(obj):
    """The `routes --json` object trimmed (R-S5), or None when it is not an object or holds none of the
    keys the desk reads (`rows`, `cargodeck`, `ship`). Every row gets its `key` (R-N1)."""
    if not isinstance(obj, dict) or not any(k in obj for k in ("rows", "cargodeck", "ship")):
        return None
    out = _keep(obj, _ROUTES)
    out["rows"] = []
    # Ruling G9 (plan T943 R-S5): the reader lists its one-leg rows, then its circuits; the desk keeps the
    # MAX_OWN_ROWS of both kinds with the highest profit_per_hour, a row without a finite figure after every
    # row with one, ties and the rows without one in the reader's order (a stable sort).
    own = _rows(obj.get("rows"), _ROW_OWN, MAX_OWN_SCAN)
    own.sort(key=lambda r: (0, -r["profit_per_hour"]) if number(r.get("profit_per_hour")) is not None else (1, 0))
    for r in own[:MAX_OWN_ROWS]:
        r["key"] = row_key(r.get("kind"), r.get("legs") or [], True)
        out["rows"].append(r)
    cd = obj.get("cargodeck")
    if isinstance(cd, dict):
        c = _keep(cd, _CARGODECK)
        best = c.get("best_confirmed")
        c["rows"] = []
        for r in _rows(cd.get("rows"), _ROW_CD, MAX_CD_ROWS, best if type(best) is int else None):
            r["key"] = row_key("cd", [r], False)
            c["rows"].append(r)
        out["cargodeck"] = c
    elif "cargodeck" in obj:
        out["cargodeck"] = None
    return out


def trim_market(obj):
    """The `market --json` object trimmed, or None when it is not an object with a `rows` list."""
    if not isinstance(obj, dict) or not isinstance(obj.get("rows"), list):
        return None
    out = _keep(obj, _MARKET)
    out["rows"] = [r for r in out.get("rows") or [] if isinstance(r, dict)]
    return out


def parse(out):
    """The child's stdout as one JSON object, or None (not UTF-8, not JSON, not an object, over MAX_OUT).
    A NaN or an infinity in it reads as a number, which the trim then turns to None."""
    if not isinstance(out, bytes) or len(out) > MAX_OUT:
        return None
    try:
        obj = json.loads(out.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    return obj if isinstance(obj, dict) else None


# --------------------------------------------------------------------------- desk.json (R-S6)

def _iso_local(t):
    """Seconds since the epoch as an ISO time with the PC's offset, to the second, or None."""
    try:
        return datetime.fromtimestamp(t, timezone.utc).astimezone().isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError, TypeError):
        return None


def _epoch(iso):
    """An ISO time with an offset as seconds since the epoch, or None."""
    if not isinstance(iso, str) or len(iso) > 40:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.timestamp() if dt.tzinfo is not None else None


def clean_answer(obj):
    """A whole desk answer (as written to desk.json, or read back) in its shape, every part trimmed again,
    or None when it does not fit: schema 1, `asked` an ISO time, `routes.obj` a routes object."""
    if not isinstance(obj, dict) or obj.get("schema") != SCHEMA or _epoch(obj.get("asked")) is None:
        return None
    r = obj.get("routes") if isinstance(obj.get("routes"), dict) else {}
    routes = trim_routes(r.get("obj"))
    if routes is None:
        return None
    m = obj.get("market") if isinstance(obj.get("market"), dict) else {}
    f = obj.get("for") if isinstance(obj.get("for"), dict) else {}
    how = f.get("start_how")
    return {"schema": SCHEMA, "asked": text(obj.get("asked")), "took_s": number(obj.get("took_s")),
            "requests": number(obj.get("requests")),
            "for": {"ship": text(f.get("ship")), "place": text(f.get("place")),
                    "start_how": how if how in ("log", "store") else None,
                    "budget": f.get("budget") if budget_arg(f.get("budget")) is not None else None,
                    "budget_read": text(f.get("budget_read")) if _epoch(f.get("budget_read")) else None},
            "routes": {"exit": number(r.get("exit")), "obj": routes},
            "market": {"exit": number(m.get("exit")), "obj": trim_market(m.get("obj"))}}


def read_answer(folder):
    """desk.json from `folder`, cleaned (`clean_answer`), or None: missing, over MAX_FILE, not JSON, or not
    of the shape. Never raises."""
    try:
        p = Path(folder) / DESK_NAME
        if not p.is_file() or p.stat().st_size > MAX_FILE:
            return None
        return clean_answer(json.loads(p.read_bytes().decode("utf-8")))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None


def write_answer(folder, answer, writer):
    """desk.json written whole through `writer(path, obj)` (the service's atomic `write_json`, SV-9)."""
    writer(Path(folder) / DESK_NAME, answer)


# --------------------------------------------------------------------------- the pinned run (R-N)

def _pin_end(end, own):
    end = end if isinstance(end, dict) else {}
    if own:
        return {"place": end.get("terminal"), "system": end.get("system"), "terminal": None,
                "price": end.get("price"), "ts": end.get("ts_utc"), "src": end.get("src")}
    return {"place": end.get("name"), "system": end.get("system"), "terminal": end.get("terminal"),
            "price": end.get("price"), "ts": None, "src": end.get("source")}


def find_row(answer, key):
    """(row, "cd" | "own") of the answer whose `key` is `key`, or (None, None)."""
    routes = ((answer or {}).get("routes") or {}).get("obj") or {}
    for r in ((routes.get("cargodeck") or {}).get("rows") or []):
        if isinstance(r, dict) and r.get("key") == key:
            return r, "cd"
    for r in routes.get("rows") or []:
        if isinstance(r, dict) and r.get("key") == key:
            return r, "own"
    return None, None


def pin_record(answer, key, now):
    """R-N2: the row of `answer` with `key` copied as the user block's `trade_pin`, or None when no row has
    it. `now`: seconds since the epoch (the service's clock)."""
    if not isinstance(key, str) or KEY_RE.fullmatch(key) is None:
        return None
    row, source = find_row(answer, key)
    if row is None:
        return None
    own = source == "own"
    given = (row.get("legs") or []) if own else [row]
    legs = [{"commodity": leg.get("commodity"), "load": leg.get("load"),
             "buy": _pin_end(leg.get("buy"), own), "sell": _pin_end(leg.get("sell"), own)}
            for leg in given[:MAX_LEGS] if isinstance(leg, dict)]
    costs = [(x["load"], x["buy"]["price"]) for x in legs]
    cost = sum(a * b for a, b in costs) if costs and all(a is not None and b is not None for a, b in costs) else None
    done = {"buy": None, "sell": None}
    if len(legs) > 1:
        done.update(buy2=None, sell2=None)
    return {"key": key, "at": _iso_local(now), "source": source, "asked": answer.get("asked"), "legs": legs,
            "net": row.get("profit") if own else row.get("net_profit"), "minutes": row.get("minutes"),
            "per_hour": row.get("profit_per_hour"), "cost": number(cost),
            "check": None if own else row.get("check"), "done": done}


_PIN_END = {"place": text, "system": text, "terminal": text, "price": number, "ts": text, "src": text}
_PIN_LEG = {"commodity": text, "load": number, "buy": _PIN_END, "sell": _PIN_END}
_PIN = {"key": text, "at": text, "source": text, "asked": text, "legs": ("list", _PIN_LEG, MAX_LEGS), "net": number,
        "minutes": number, "per_hour": number, "cost": number,
        "check": {"verdict": text, "detail": text, "notes": ("list", text, MAX_NOTES)}}
STEPS = ("buy", "sell", "buy2", "sell2")


def clean_pin(raw):
    """The user block's `trade_pin` as state.json held it, in its shape, or None when it does not fit (no
    key of the right form, no time, no leg). Never raises."""
    try:
        if not isinstance(raw, dict) or not isinstance(raw.get("key"), str) or KEY_RE.fullmatch(raw["key"]) is None:
            return None
        out = _keep(raw, _PIN)
        if _epoch(out.get("at")) is None or out.get("source") not in ("cd", "own"):
            return None
        out["legs"] = [x for x in out.get("legs") or [] if isinstance(x, dict)]
        if not out["legs"]:
            return None
        given = raw.get("done") if isinstance(raw.get("done"), dict) else {}
        steps = STEPS[:2 * len(out["legs"])]
        out["done"] = {s: (given.get(s) if _epoch(given.get(s)) is not None else None) for s in steps}
        return out
    except Exception:                          # noqa: BLE001 - a hostile file gives no pin
        return None


def _same(a, b):
    """Two commodity names the same, case, spaces and punctuation aside."""
    f = lambda s: re.sub(r"[^0-9a-z]+", "", s.casefold()) if isinstance(s, str) else ""   # noqa: E731
    return f(a) != "" and f(a) == f(b)


def mark_done(pin, trades):
    """R-N4: the pin with its steps marked from the log's trades, or the same object when nothing changed.
    Pure. `trades`: the state's trade rows ({"t", "kind", "commodity", "result", ...}). A step is marked by
    the first counted trade (result None or "Success") of its kind (`commodity_buy` for a buy,
    `commodity_sell` for a sale) of its leg's commodity logged after the step before it (the first step:
    after the pin's `at`). A row naming no commodity marks nothing. A step once marked stays."""
    if not isinstance(pin, dict) or not isinstance(pin.get("done"), dict):
        return pin
    legs = pin.get("legs") or []
    done = dict(pin["done"])
    after = _epoch(pin.get("at"))
    if after is None:
        return pin
    rows = sorted((r for r in trades or () if isinstance(r, dict) and type(r.get("t")) in (int, float)
                   and r.get("result") in (None, "Success") and r.get("kind") in ("commodity_buy", "commodity_sell")),
                  key=lambda r: r["t"])
    changed = False
    for i, step in enumerate(STEPS[:2 * len(legs)]):
        leg = legs[i // 2] if isinstance(legs[i // 2], dict) else {}
        at = _epoch(done.get(step))
        if at is None:
            kind = "commodity_buy" if i % 2 == 0 else "commodity_sell"
            hit = next((r for r in rows if r["t"] > after and r["kind"] == kind
                        and _same(r.get("commodity"), leg.get("commodity"))), None)
            if hit is None:
                break                          # judged in order: a later step waits for this one
            done[step] = _iso_local(hit["t"])
            at = hit["t"]
            changed = True
        after = at
    return dict(pin, done=done) if changed else pin


# --------------------------------------------------------------------------- the run

class Desk:
    """One desk: the script it starts, the folder of desk.json, the answer in hand, the run's state.
    `ask` is called under the service's lock and returns at once; the run is on a thread of its own, which
    takes only this object's own small lock and calls `on_done()` (the service wakes its loop) at its end.
    `log(text)`: one INFO line in the service's log a run (R-S8). `writer`: the service's `write_json`."""

    def __init__(self, script, folder, writer, root=None, on_done=None, log=None, mono=time.monotonic,
                 wall=time.time, timeouts=(ROUTES_TIMEOUT, MARKET_TIMEOUT), python=None, popen=subprocess.Popen):
        self.script, self.folder = Path(script), Path(folder)
        self.root = Path(root) if root is not None else config.REPO_ROOT
        self._writer, self._on_done, self._log = writer, on_done, log
        self._mono, self._wall, self._timeouts, self._python, self._popen = mono, wall, timeouts, python, popen
        self._lock = threading.Lock()
        self.state = "idle"
        self.since = None                      # ISO, while asking
        self.last = None                       # {"when", "ok", "took_s", "requests"} of the last run's end
        self.failed = None                     # {"when", "reason"} of the last failure, or None
        self.answer = read_answer(self.folder)
        self._ended = None                     # the monotonic time the last run ended
        self.thread = None
        self.runs = 0                          # children started, ever (the tests count them)

    def ask(self, ship, place, balance, balance_read=None):
        """"started", "busy" (a run under way), "soon" (within GAP_SECONDS of the last run's end) or
        "no_ship" (no ship, or a name that cannot go on a command line)."""
        with self._lock:
            if self.state == "asking":
                return "busy"
            if self._ended is not None and self._mono() - self._ended < GAP_SECONDS:
                return "soon"
            cmds = commands(ship, place, balance, self.root / self.script if not self.script.is_absolute()
                            else self.script, self._python)
            if cmds is None:
                return "no_ship"
            self.state, self.since = "asking", _iso_local(self._wall())
        info = {"ship": ship, "place": place if safe_name(place) else None,
                "budget": balance if budget_arg(balance) is not None else None,
                "budget_read": balance_read if budget_arg(balance) is not None and _epoch(balance_read) else None}
        self.thread = threading.Thread(target=self._run, args=(cmds, info), daemon=True, name="scdash-trade-desk")
        self.thread.start()
        return "started"

    def _child(self, argv, timeout):
        self.runs += 1
        return run_child(argv, self.root, timeout, self._popen)

    def _run(self, cmds, info):
        t0, asked = self._mono(), _iso_local(self._wall())
        requests, exits, step_how, reason, answer = 0, [], "?", None, None
        try:
            got, routes = None, None
            for how, argv in cmds["routes"]:
                got = self._child(argv, self._timeouts[0])
                requests += got["requests"]
                exits.append(got["exit"])
                step_how = how
                if got["exit"] != 2 or got["timed_out"] or got["error"]:
                    break
            if got["error"]:
                reason = NOT_STARTED
            elif got["timed_out"]:
                reason = TIMED_OUT
            elif got["exit"] == 2:             # the reader's own words; UNKNOWN_SHIP only with none readable
                reason = reader_reason(got["out"]) or UNKNOWN_SHIP
            elif got["exit"] == 3:
                reason = NO_DATA
            elif got["exit"] not in (0, 4):
                reason = FAILED % got["exit"]
            else:
                routes = trim_routes(parse(got["out"]))
                if routes is None:
                    reason = UNREADABLE
            if reason is None:
                m = self._child(cmds["market"], self._timeouts[1])
                requests += m["requests"]
                exits.append(m["exit"])
                market = trim_market(parse(m["out"])) if m["exit"] in (0, 4) and not m["timed_out"] else None
                start = routes.get("start") if isinstance(routes.get("start"), dict) else {}
                place = info["place"] if step_how == "log" else (start.get("name") if step_how == "store" else None)
                answer = {"schema": SCHEMA, "asked": asked, "took_s": round(self._mono() - t0, 1),
                          "requests": requests,
                          "for": {"ship": text(info["ship"]), "place": text(place), "start_how": step_how,
                                  "budget": info["budget"], "budget_read": info["budget_read"]},
                          "routes": {"exit": got["exit"], "obj": routes},
                          "market": {"exit": m["exit"], "obj": market}}
                try:
                    write_answer(self.folder, answer, self._writer)
                except OSError as e:
                    if self._log:
                        self._log("trade desk: desk.json could not be written (%s); the answer is kept in memory"
                                  % e.__class__.__name__)
        except Exception as e:                 # noqa: BLE001 - a fault of the run is a failed run, never the service's
            reason, answer = FAILED % "?", None
            if self._log:
                self._log("trade desk: the run failed (%s)" % e.__class__.__name__)
        took = round(self._mono() - t0, 1)
        when = _iso_local(self._wall())
        with self._lock:
            if answer is not None:
                self.answer, self.failed = answer, None
            else:
                self.failed = {"when": when, "reason": reason}
            self.last = {"when": when, "ok": answer is not None, "took_s": took, "requests": requests}
            self.state, self.since, self._ended = "idle", None, self._mono()
        if self._log:
            self._log("trade desk: a run for %s, start %s, exits %s, %.1f s, %d request line(s)%s"
                      % (text(info["ship"]), step_how or "none", ",".join("%s" % x for x in exits), took, requests,
                         "" if answer is not None else ": failed, %s" % reason))
        if self._on_done:
            try:
                self._on_done()
            except Exception:                  # noqa: BLE001 - the wake is the service's
                pass

    def service_block(self, enabled):
        """R-S8: `service.trade` and `/api/status`'s `trade`."""
        if not enabled:
            return {"enabled": False}
        with self._lock:
            return {"enabled": True, "state": self.state, "since": self.since,
                    "last": dict(self.last) if self.last else None}

    def hint(self, enabled, pin, budget, budget_read, ship=None, ship_how=None):
        """`hints["trade"]`, the one shape TD2 fills and the views read (plan T943 section 6), with what a
        press now would send: the balance (`budget`, `budget_read`) and the ship (`ship`, `ship_how`:
        "aboard", or "last flown" when it came from the closing state; review T951 F-e, so that the model
        and the service agree on the ship). A ship that cannot go on a command line (`safe_name`) is None,
        as `ask` refuses it."""
        ship = ship if safe_name(ship) else None
        with self._lock:
            return {"enabled": bool(enabled), "state": self.state, "since": self.since, "answer": self.answer,
                    "failed": dict(self.failed) if self.failed else None, "pin": pin,
                    "budget": budget if budget_arg(budget) is not None else None,
                    "budget_read": budget_read if budget_arg(budget) is not None else None,
                    "ship": ship, "ship_how": ship_how if ship is not None and ship_how in SHIP_HOWS else None}
