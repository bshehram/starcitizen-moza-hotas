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
  the plan, Dec 17: the balance is the route budget). It goes to the reader as `--local-budget`, never
  `--budget` (plan T1000 T1, the user's yes of Dec 18 to its Q4; CIG's licence section 5: telemetry stays on
  the player's PC): the reader asks SC CargoDeck with no cap and cuts CargoDeck's rows to the balance itself,
  so the balance is in no request. A row it cut carries `capped` (CargoDeck's own figures) and `cd_rank`.
- The child runs with no shell, its stdin closed, no window, below normal priority, its stdout read to at
  most 2 MB, its stderr read only to count its request lines. It is ended at its time limit.
- A failed run never replaces a good answer; it is kept in memory as `failed` ({"when", "reason"}).
- One run at a time, none within GAP_SECONDS of the last one's end.

"Sell what you carry" (plan T964 stage SW3, H-V1 to H-V9, H-N1 to H-N3): the service hands the hold
(`hold.build`) to a press, `hold_groups` groups its open lots by resource, and a run gains a third child, the
reader's `sell` for the first MAX_HOLDS groups (`asked_holds`: a name only by `safe_name`, an amount only as
`scu_arg`'s text), run after `routes` and before `market`, never failing the run (when a run fails since plan T998: the paragraph below). `trim_sell` keeps the
sell answer's keys by name; desk.json is schema 2 (`for.holds`, `for.ship_how`, `sell`; a schema 1 file
is still read). A sell row has a key (`sell_key`), and a pin of one is the pinned run with its buy step
already done (`sell_pin`). Every "paid" here is the log's price, before the kiosk's loading fee.

"The best margins" (plan T998 stage MG2, M-V1 to M-V8, M-N1, M-N2): a run needs no ship. Its children, by what
the press knows: `routes` (with a ship), `sell` (with a hold group; without `--ship`, walking its starts, `--from`
then `--no-start`, on the reader's exit 2, when there is no ship or `routes` ended on exit 2: M-V9, so a ship or a
place the reader does not know costs the routes, not where the load sells), then always the reader's `margins` for the
star system the log places the user in (`--system`, a name only by `safe_name`, from the service; on the reader's
exit 2 once more without it, anywhere mode), then `market`. The run fails, and leaves the good desk.json alone,
only when none of `routes`, `sell` and `margins` gave an answer; a child that failed is kept as its exit and
reason. `trim_margins` keeps the margins answer's keys by name; desk.json is schema 3 (`for.system`, `margins`,
and `routes` may be a failed child's {"exit", "reason"}; schema 1 and 2 files are still read). A margin row has
a key (`margin_key`), and a pin of one (`margin_pin`) is a run with no amount: the hold gives it once bought.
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
SCHEMA = 3                             # plan T998 M-V6; files of schema 1 and 2 are still read (`clean_answer`)

ROUTES_TIMEOUT = 180.0                 # R-S2: a weekly full sync of sc-trade.tools is about 90 s
MARKET_TIMEOUT = 30.0
SELL_TIMEOUT = 60.0                    # plan T964 H-V3
MARGINS_TIMEOUT = 90.0                 # plan T998 M-V3
MARGIN_TOP = 3                         # M-V3 (D9): the rows a division
MARGIN_SORT = "scu"                    # M-V3, Q2: the user's answer of Dec 18, "aUEC per SCU" ("pct": by percent)
MARGIN_CD = True                       # M-V3, Q3: the user's yes of Dec 18 (False adds --no-cd: no CargoDeck ask)
MAX_SPAN, MAX_VIA, MAX_ASKS, MAX_ABOVE = 4, 3, 4, 3    # M-V5: a division's systems, a row's gateways, asks, above
GAP_SECONDS = 30.0                     # R-S4: an ask within this of the last run's end starts nothing
MAX_OUT = 2 * 1024 * 1024              # stdout read to at most this; past it the answer is not read
MAX_FILE = 4 * 1024 * 1024             # desk.json larger than this is not read at the start
MAX_TEXT = 60                          # R-S5: every string cut to this
REASON_MAX = 120                       # the reader's own reason for an exit 2, a sentence (`reader_reason`)
MAX_CD_ROWS, MAX_OWN_ROWS, MAX_MARKET_ROWS = 10, 10, 12
MAX_OWN_SCAN = 100                     # own rows looked at for the 10 best (the reader prints 20 with --top 10)
MAX_LEGS, MAX_NOTES, MAX_FLAGS, MAX_WARNINGS = 2, 3, 4, 2
MAX_BUDGET = 10 ** 12                  # a balance above this is not a balance (readouts' own cap is lower)
MAX_HOLDS = 3                          # H-V2: the groups a press asks about
MAX_SELL_CD, MAX_SELL_OWN = 6, 6       # H-V4: sell rows kept a hold (CargoDeck's, plus its best two past them)
MAX_SELL_NOTES, MAX_ORIGINS = 4, 3     # H-V4: a sell row's notes and origins
MAX_GONE = 30                          # H-V6: lot ids in the user block's `trade_gone`, the oldest dropped
KIOSK_SHIP_S = 15 * 60                 # H-V9: the ship selected on a commodity kiosk counts this long
SCU_RE = re.compile(r"[0-9]{1,6}(\.[0-9]{1,2})?")    # H-V2: an amount on the command line, as text
LOT_RE = re.compile(r"h[0-9a-f]{24}")                 # a lot's id (hold.lot_id)
NAME_MAX = 60                          # R-S3: a ship or place name on the command line, 1 to 60 characters
REQUEST_RE = re.compile(r" (GET|POST) ")

# R-S7: the reasons a run fails, as the page words them.
NO_DATA = "no price data could be read (is the PC online?)"
TIMED_OUT = "the trade reader did not finish in 3 minutes"
UNKNOWN_SHIP = "the trade reader does not know this ship"    # an exit 2 with no reason readable (`reader_reason`)
FAILED = "the trade reader failed (exit %s)"
NOT_STARTED = "the trade reader could not be started"
UNREADABLE = "the trade reader's answer could not be read"
SELL_TIMED_OUT = "the trade reader did not finish in 1 minute"     # plan T964 section 5.8
MARGINS_TIMED_OUT = "the trade reader did not finish in 90 seconds"  # plan T998 M-V3

# The answers of the two routes (R-S1, R-S3, R-S4, R-N2).
OFF_ERROR = "the trade desk is off"
BUSY_ERROR = "a desk run is under way"
STALE_KEY_ERROR = "that row is not in the desk's answer: ask again"
GONE_ERROR = "that load is not on the desk"                       # plan T964 H-V6
REPLAY_ERROR = "a replay has no trade desk"                        # as the settings route's
KEY_RE = re.compile(r"r[0-9a-f]{24}")
# Where the ship a press sends came from (R-S3, review T951 F-e; plan T964 H-V9's four steps, in order).
# With none, `for.ship_how` is null and the log line says "none" (H-V7).
SHIP_HOWS = ("aboard", "on the kiosk", "last aboard", "last flown")

_CREATION = (getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))


# --------------------------------------------------------------------------- the command line

def safe_name(name):
    """R-S3: a ship or place name goes on a command line only when it is 1 to 60 printable characters,
    does not start with "-" or a space, and holds no quote or backslash. Anything else counts as unknown."""
    return (isinstance(name, str) and 0 < len(name) <= NAME_MAX and name.isprintable()
            and not name.startswith(("-", " ")) and not any(c in name for c in "\"'`\\"))


def safe_commodity(name):
    """H-V2: a commodity's name goes on the command line (`--hold NAME=SCU`) only when it passes `safe_name` and
    holds no "=", which would split `NAME=SCU` wrongly. The one rule: `asked_holds` and the views' model of the
    hold (`views._hold_asked`, review T977 finding B) both use it."""
    return bool(safe_name(name)) and "=" not in name


def budget_arg(balance):
    """The balance as the reader's `--budget`: the text of a whole number from 1 to MAX_BUDGET, or None
    (no budget: a bool, a float, a negative number, zero and anything else)."""
    if type(balance) is not int or not 0 < balance <= MAX_BUDGET:
        return None
    return "%d" % balance


def scu_arg(v):
    """H-V2: an amount as `--hold NAME=SCU` takes it: the text of a number above 0 matching
    ^[0-9]{1,6}(\\.[0-9]{1,2})?$, or None. A number is written to two decimals with the trailing zeros
    dropped (62.0 is "62", 31.25 is "31.25"); a text must already be of that form; a bool is no amount."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and not math.isfinite(v) or abs(v) >= 10 ** 7:
            return None
        s = ("%.2f" % v).rstrip("0").rstrip(".")
    elif isinstance(v, str):
        s = v
    else:
        return None
    return s if SCU_RE.fullmatch(s) and float(s) > 0 else None


def asked_holds(holds):
    """H-V2: the groups a press asks about, [{"resource", "commodity", "scu": text}]: of the first MAX_HOLDS
    given ({"resource", "commodity", "scu"}, as `hold_groups` makes them), each whose commodity passes
    `safe_commodity` (`safe_name`, and no "=") and whose amount passes `scu_arg`. A group that fails is not
    asked about, and the one after it does not take its place. The views' model asks this function too."""
    out = []
    for g in (list(holds[:MAX_HOLDS]) if isinstance(holds, (list, tuple)) else []):
        if not isinstance(g, dict):
            continue
        name, scu = g.get("commodity"), scu_arg(g.get("scu"))
        if safe_commodity(name) and scu is not None:
            out.append({"resource": g.get("resource") if isinstance(g.get("resource"), str) else None,
                        "commodity": name, "scu": scu})
    return out


def commands(ship, place, balance, script, python=None, holds=None, system=None):
    """Every list of arguments a desk run may start (R-S2, R-S3; plan T964 H-V3, H-V9; plan T998 M-V1 to M-V3,
    M-V9). {"routes": [(start_how, argv), ...] in the order they are tried ([] with no ship), "sell":
    {start_how: argv} ({} with no group), "sell_no_ship": [(start_how, argv), ...] in the order they are tried
    ("log" then None, or None alone with no safe place; [] with no group; never `--ship`: the sell a run sends
    after a `routes` that ended on exit 2, and with no ship), "margins": [(system, argv), ...] in the order they
    are tried (with a `system` that passes `safe_name` first `--system <it>`, then the same without it,
    anywhere mode, for the reader's exit 2; else the one without), "market": argv, "holds":
    `asked_holds(holds)`}. Never None: a run needs no ship (M-V2), so `margins` and `market` are always there.
    `start_how` is "log" (`--from <place>`, only with a safe
    place), "store" (no start: the reader takes the ship's place from the Guide's store), None
    (`--no-start`); `sell` has one list for each start `routes` may end up with, so that the run sends the
    same start (with no ship only one: "log" with a safe place, else None, since the store needs a ship; it
    equals `sell_no_ship[0][1]` then).
    The one place a list of arguments is made; nothing of a request is in it."""
    asked = asked_holds(holds)
    has_ship = safe_name(ship)
    base = [python or sys.executable, "-B", str(script)]
    budget = budget_arg(balance)
    # Plan T1000 T1: the balance comes from the game's telemetry stream, so it stays on this PC: the reader's
    # --local-budget caps its own loads and CargoDeck's rows here and sends CargoDeck no budget. (--budget, which
    # the reader also sends to CargoDeck, is for a number the user types; the desk never passes it.)
    tail = (["--local-budget", budget] if budget is not None else []) + ["--auto-load", "--stations-only",
                                                                        "--systems", "all", "--top", "10", "--json"]
    starts = ([("log", ["--from", place])] if safe_name(place) else []) + [("store", []), (None, ["--no-start"])]
    # M-V3: the margins child; the system's name only through safe_name (the reader judges whether it knows it)
    mtail = ["--sort", MARGIN_SORT, "--auto-load", "--stations-only", "--top", "%d" % MARGIN_TOP] + \
        ([] if MARGIN_CD else ["--no-cd"]) + ["--json"]
    tries = ([system] if safe_name(system) else []) + [None]
    free = [s for s in starts if s[0] != "store"]     # M-V9 b: the starts a ship-less `sell` walks, in order
    out = {"routes": [], "sell": {}, "sell_no_ship": [], "holds": asked,
           "margins": [(s, base + ["margins"] + (["--system", s] if s else []) + mtail) for s in tries],
           "market": base + ["market", "--auto-load", "--stations-only", "--systems", "all", "--top", "12",
                             "--json", "--offline"]}
    if has_ship:
        out["routes"] = [(how, base + ["routes", "--ship", ship] + start + tail) for how, start in starts]
    else:
        starts = free[:1]
    if asked:
        pairs = [x for g in asked for x in ("--hold", "%s=%s" % (g["commodity"], g["scu"]))]
        own = ["--ship", ship] if has_ship else []
        stail = ["--auto-load", "--stations-only", "--systems", "all", "--top", "6", "--json"]
        out["sell"] = {how: base + ["sell"] + own + start + pairs + stail for how, start in starts}
        # M-V9: never `--ship`; the run sends these after a `routes` that ended on exit 2, and with no ship
        out["sell_no_ship"] = [(how, base + ["sell"] + start + pairs + stail) for how, start in free]
    return out


def _lot_t(lot):
    t = number(lot.get("t")) if isinstance(lot, dict) else None
    return t if t is not None else float("-inf")


def hold_groups(hold):
    """H-V2: the hold's open lots (`hold.build`'s `lots`) with a named commodity (not "?") and something left,
    grouped by resource: [{"resource", "commodity", "scu": the sum of `left`, "paid": what was paid for what
    is left (the sum of `per_scu` x `left`, the log's price before the kiosk's fee; None when a lot has no
    price), "newest": the group's newest lot, "ids": its lots' ids}], the largest `paid` first, a group with
    none after, equal ones in the hold's order (newest buy first). Pure; never raises."""
    lots = hold.get("lots") if isinstance(hold, dict) else None
    groups = {}
    for lot in lots if isinstance(lots, list) else []:
        if not isinstance(lot, dict) or not isinstance(lot.get("resource"), str):
            continue
        name, left = lot.get("commodity"), number(lot.get("left"))
        if not isinstance(name, str) or name in ("", "?") or left is None or left <= 0:
            continue
        g = groups.get(lot["resource"])
        if g is None:
            g = groups[lot["resource"]] = {"resource": lot["resource"], "commodity": name, "scu": 0.0, "paid": 0.0,
                                           "newest": lot, "ids": []}
        g["scu"] += left
        per = number(lot.get("per_scu"))
        g["paid"] = None if g["paid"] is None or per is None or per < 0 else g["paid"] + per * left
        if _lot_t(lot) > _lot_t(g["newest"]):
            g["newest"] = lot
        if isinstance(lot.get("id"), str):
            g["ids"].append(lot["id"])
    out = list(groups.values())
    for g in out:
        g["scu"] = round(g["scu"], 2)
        g["paid"] = round(g["paid"], 2) if g["paid"] is not None else None
    out.sort(key=lambda g: (g["paid"] is None, -(g["paid"] or 0.0)))
    return out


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
_ROW_OWN = {"kind": text, "profit": number, "loading_fee": number, "minutes": number, "profit_per_hour": number,
            "start_minutes": number, "flags": ("list", text, MAX_FLAGS), "legs": ("list", _LEG_OWN, MAX_LEGS)}
_OURS = {"price": number, "src": text, "age_h": number, "flags": ("list", text, MAX_FLAGS)}
_END_CD = {"name": text, "system": text, "price": number, "source": text, "stock": number, "demand": number,
           "auto_load": flag, "terminal": text, "ours": _OURS, "match": {"src": text, "age_h": number}}
_ROW_CD = {"rank": number, "commodity": text, "load": number, "net_profit": number, "fees": number, "fuel": number,
           "loading_fee": number,                          # T1079: ours, an estimate from the game's figures
           "minutes": number, "profit_per_hour": number, "jump": flag, "start_minutes": number,
           "buy": _END_CD, "sell": _END_CD,
           "check": {"verdict": text, "detail": text, "notes": ("list", text, MAX_NOTES)},
           # plan T1000 T1: the row's place in CargoDeck's answer, and CargoDeck's own figures when the balance
           # cut its load here (null when it did not)
           "cd_rank": number,
           "capped": {"scu": number, "fees": number, "net_profit": number, "profit_per_hour": number}}
_CARGODECK = {"state": text, "reason": text, "asked_utc": text, "age_min": number, "patch": text,
              "updated_utc": text, "note": text, "outside_systems": number, "best_confirmed": number,
              # plan T1000 T1: what the balance did to CargoDeck's rows (counts only: the balance is `for.budget`)
              "local_budget": {"capped": number, "left_out": number}}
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


def stock(v):
    """H-V4 (plan T964 H-T9): a sell row's `stock` as exactly {"level", "name", "src", "age_h"}, `level` a
    whole number 1 to 7 (an int, or a float with no fraction); anything else, and none given (a reader older
    than stage SW1b), None. Never a level made up."""
    if not isinstance(v, dict):
        return None
    lv = v.get("level")
    if type(lv) is int:
        ok = 1 <= lv <= 7
    elif type(lv) is float:
        ok = lv.is_integer() and 1 <= lv <= 7
    else:
        ok = False
    if not ok:
        return None
    return {"level": int(lv), "name": text(v.get("name")), "src": text(v.get("src")), "age_h": number(v.get("age_h"))}


# Plan T964 H-V4: the sell answer (H-T5, as SW1 built it), kept by name.
_SELL_OURS = {"price": number, "src": text, "age_h": number, "flags": ("list", text, MAX_FLAGS)}
_SELL_CD_ROW = {"rank": number, "place": text, "system": text, "terminal": text, "price": number, "source": text,
                "ts_utc": text, "age_h": number, "origins": ("list", text, MAX_ORIGINS), "stock": stock,
                "demand": number, "takes": number, "fetch": number, "minutes": number, "jumps": number,
                "auto_load": flag, "verdict": text, "detail": text, "notes": ("list", text, MAX_SELL_NOTES),
                "ours": _SELL_OURS}
_SELL_OWN_ROW = {"rank": number, "place": text, "system": text, "terminal": text, "price": number, "src": text,
                 "ts_utc": text, "age_h": number, "age_mark": text, "flags": ("list", text, MAX_FLAGS),
                 "origins": ("list", text, MAX_ORIGINS), "stock": stock, "demand": number, "takes": number,
                 "fetch": number, "minutes": number, "jumps": number, "auto_load": flag,
                 "notes": ("list", text, MAX_SELL_NOTES)}
_SELL_CD = {"state": text, "reason": text, "note": text, "asked_utc": text, "age_min": number, "patch": text,
            "total": number, "best_confirmed": number, "best_single": number, "passed": number,
            "left_out": {k: number for k in ("outside_systems", "unknown_place", "illegal", "unknown_legality",
                                             "manual_load", "not_station")}}
_SELL_HOLD = {"commodity": text, "key": text, "scu": number, "illegal": flag, "passed": number,
              "left_out": {k: number for k in ("illegal", "unknown_legality", "unconfirmed", "manual_load",
                                               "not_station")}}
_SELL = {"command": text, "generated_utc": text, "warnings": ("list", text, MAX_WARNINGS),
         "options": {"systems": ("list", text, 6), "auto_load": flag, "stations_only": flag, "illegal": flag,
                     "unconfirmed": flag, "top": number},
         "ship": {"name": text, "qt_speed": number, "qt_how": text, "max_box": number},
         "start": {"place": text, "key": text, "how": text}}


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
    """The first `cap` rows of a list, each kept by `spec`, and the row of each rank in `keep_rank` (one int,
    a list of them, or None) past the cap when it is not among them (the best rows lead the desk)."""
    rows = [x for x in given if isinstance(x, dict)] if isinstance(given, list) else []
    kept = rows[:cap]
    ranks = [keep_rank] if type(keep_rank) is int else [x for x in keep_rank or () if type(x) is int]
    for rank in ranks:
        if not any(type(r.get("rank")) is int and r.get("rank") == rank for r in kept):
            kept = kept + [r for r in rows[cap:] if type(r.get("rank")) is int and r.get("rank") == rank][:1]
    return [_keep(r, spec) for r in kept]


def sell_key(commodity, row):
    """H-N1: a sell row's key, "r" and 24 hex digits: a digest of the kind "sell", the commodity and the sell
    end (the reader's terminal key where the row has one, else the cleaned place and system). The same
    terminal for the same commodity has the same key in a later answer."""
    row = row if isinstance(row, dict) else {}
    term = row.get("terminal")
    end = ["t", term] if isinstance(term, str) and term else \
        ["n", (row.get("place") or "").casefold(), (row.get("system") or "").casefold()]
    parts = ["sell", (commodity or "").casefold() if isinstance(commodity, str) else "", end]
    return "r" + hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode("ascii")).hexdigest()[:24]


def _sell_rows(given, spec, cap, commodity, ranks=None):
    out = []
    for r in _rows(given, spec, cap, ranks):
        r.setdefault("stock", None)            # H-V4: a row with no `stock` (a reader older than SW1b) is null
        r["key"] = sell_key(commodity, r)
        out.append(r)
    return out


def trim_sell(obj):
    """H-V4: the `sell --json` object trimmed, or None when it is not an object with a `holds` list. At most
    MAX_HOLDS holds; a hold's CargoDeck rows MAX_SELL_CD, plus its best confirmed and best single rows when
    either falls past them; its own rows MAX_SELL_OWN; a row's notes MAX_SELL_NOTES, flags MAX_FLAGS and
    origins MAX_ORIGINS; `stock` by `stock`. Every row gets its `key` (H-N1). Strings scrubbed and cut,
    numbers finite and not bools, unknown keys dropped."""
    if not isinstance(obj, dict) or not isinstance(obj.get("holds"), list):
        return None
    out = _keep(obj, _SELL)
    out["holds"] = []
    for h in [x for x in obj["holds"] if isinstance(x, dict)][:MAX_HOLDS]:
        k = _keep(h, _SELL_HOLD)
        name = k.get("commodity")
        k["rows"] = _sell_rows(h.get("rows"), _SELL_OWN_ROW, MAX_SELL_OWN, name)
        cd = h.get("cargodeck")
        if isinstance(cd, dict):
            c = _keep(cd, _SELL_CD)
            c["rows"] = _sell_rows(cd.get("rows"), _SELL_CD_ROW, MAX_SELL_CD, name,
                                   [c.get("best_confirmed"), c.get("best_single")])
            k["cargodeck"] = c
        else:
            k["cargodeck"] = None
        out["holds"].append(k)
    return out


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


# Plan T998 M-V5: the margins answer (M-T8), kept by name.
_MARGIN_END = {"terminal": text, "place": text, "body": text, "system": text, "price": number, "qty": number,
               "demand": number, "ts_utc": text, "age_h": number, "age_mark": text, "src": text,
               "flags": ("list", text, MAX_FLAGS), "origins": ("list", text, MAX_ORIGINS), "stock": stock}
_MARGIN_ROW = {"commodity": text, "margin": number, "margin_pct": number, "buy": _MARGIN_END, "sell": _MARGIN_END,
               "jumps": number, "via": ("list", text, MAX_VIA), "flags": ("list", text, MAX_FLAGS),
               "more_buyers": number, "cd": {"rank": number, "agrees": flag, "fee_per_scu": number}}
_MARGIN_ASK = {"from": text, "to": text, "state": text, "reason": text, "asked_utc": text, "age_min": number,
               "patch": text, "updated_utc": text, "rows": number}
_MARGIN_ABOVE = {"rank": number, "commodity": text, "buy": text, "sell": text, "margin": number, "why": text,
                 "detail": text}
_MARGIN_DIV = {"key": text, "from": ("list", text, MAX_SPAN), "to": ("list", text, MAX_SPAN),
               "totals": {"trades": number, "legs": number},
               "left_out": {k: number for k in ("illegal", "unknown_legality", "unconfirmed", "no_stock",
                                                "manual_load", "not_station")}}
_MARGINS = {"command": text, "generated_utc": text, "system": text, "warnings": ("list", text, MAX_WARNINGS),
            "options": {"sort": text, "top": number}}
DIVISIONS = ("within", "out")


def margin_key(row):
    """M-N1: a margin row's key, "r" and 24 hex digits: R-N1's digest with the kind "margin" over the commodity
    and the two ends (each its `terminal` where it has one, else its cleaned place; and its system). In the
    reader's `margins --json` an end's `terminal` is the terminal's name ("Area18 / TDD", `sctrade.margins`), not a
    key as on a CargoDeck route row's leg, and a name is not unique: Pyro and Nyx each have a Stanton Gateway, so
    the system is part of the end (T1023's finding, Dec 18). The same trade to the same buyer
    has the same key in a later answer, and never a route's or a sell row's."""
    row = row if isinstance(row, dict) else {}

    def end(e):
        e = e if isinstance(e, dict) else {}
        system = (e.get("system") or "").casefold()
        if isinstance(e.get("terminal"), str) and e["terminal"]:
            return ["t", e["terminal"], system]
        return ["n", (e.get("place") or "").casefold(), system]
    name = row.get("commodity")
    parts = ["margin", [name.casefold() if isinstance(name, str) else "", end(row.get("buy")), end(row.get("sell"))]]
    return "r" + hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode("ascii")).hexdigest()[:24]


def trim_margins(obj):
    """M-V5: the `margins --json` object trimmed, or None when it is not an object with exactly two divisions
    keyed `within` then `out` (the child is then "unreadable"). Each division keeps `key`, `from` and `to` (at
    most MAX_SPAN names), at most MARGIN_TOP rows (an end's flags MAX_FLAGS, origins MAX_ORIGINS, `stock` by
    `stock`, `others` dropped; a row's `via` MAX_VIA, null kept null), `totals`, the six `left_out` counts and
    `cargodeck` (`state`, at most MAX_ASKS asks, at most MAX_ABOVE `above`, `above_more` the reader's count plus
    what the trim cut). Every row gets its `key` (M-N1). Strings scrubbed and cut to MAX_TEXT, numbers finite
    and not bools, unknown keys dropped."""
    if not isinstance(obj, dict) or not isinstance(obj.get("divisions"), list):
        return None
    divs = obj["divisions"]
    if len(divs) != 2 or not all(isinstance(d, dict) for d in divs) \
            or tuple(d.get("key") for d in divs) != DIVISIONS:
        return None
    out = _keep(obj, _MARGINS)
    out["divisions"] = []
    for d in divs:
        k = _keep(d, _MARGIN_DIV)
        k["rows"] = []
        for r in _rows(d.get("rows"), _MARGIN_ROW, MARGIN_TOP):
            for side in ("buy", "sell"):
                if isinstance(r.get(side), dict):
                    r[side].setdefault("stock", None)
            r["key"] = margin_key(r)
            k["rows"].append(r)
        cd = d.get("cargodeck")
        if isinstance(cd, dict):
            above = [x for x in cd.get("above") if isinstance(x, dict)] if isinstance(cd.get("above"), list) else []
            more, cut = number(cd.get("above_more")), max(0, len(above) - MAX_ABOVE)
            k["cargodeck"] = {"state": text(cd.get("state")),
                              "asks": _rows(cd.get("asks"), _MARGIN_ASK, MAX_ASKS),
                              "above": _rows(above, _MARGIN_ABOVE, MAX_ABOVE),
                              "above_more": (more + cut) if more is not None else (cut or None)}
        else:
            k["cargodeck"] = None
        out["divisions"].append(k)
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


def clean_for_holds(given):
    """H-V5: `for.holds`, what a press asked about: at most MAX_HOLDS {"resource", "commodity", "scu"}."""
    out = []
    for g in (given[:MAX_HOLDS] if isinstance(given, list) else []):
        if isinstance(g, dict):
            out.append({"resource": text(g.get("resource"), 80), "commodity": text(g.get("commodity")),
                        "scu": number(g.get("scu"))})
    return out


def clean_sell(given):
    """H-V5: the answer's `sell`: {"exit", "obj"} with a readable answer, {"exit", "obj": None, "reason"}
    without one, or None (no group asked, or not of the shape)."""
    if not isinstance(given, dict):
        return None
    obj = trim_sell(given.get("obj"))
    out = {"exit": number(given.get("exit")), "obj": obj}
    if obj is None:
        out["reason"] = text(given.get("reason"), REASON_MAX)
    return out


def clean_failed(given):
    """M-V4: a failed child as desk.json keeps it, {"exit", "reason"}, or None when it is not a dict."""
    if not isinstance(given, dict):
        return None
    return {"exit": number(given.get("exit")), "reason": text(given.get("reason"), REASON_MAX)}


def clean_margins(given):
    """M-V6: the answer's `margins`: {"exit", "obj"} with a readable answer, {"exit", "reason"} without one,
    or None (not of the shape)."""
    if not isinstance(given, dict):
        return None
    obj = trim_margins(given.get("obj"))
    return {"exit": number(given.get("exit")), "obj": obj} if obj is not None else clean_failed(given)


def clean_answer(obj):
    """A whole desk answer (as written to desk.json, or read back) in its shape, every part trimmed again,
    or None when it does not fit: `schema` 1, 2 or 3, `asked` an ISO time, and:
    schema 1: `routes.obj` a routes object; schema 2 (plan T964 H-V5): that, or `routes` null and `sell.obj`
    a sell answer; schema 3 (plan T998 M-V4, M-V6): at least one of `routes.obj`, `sell.obj` and `margins.obj`
    an answer, a failed `routes` or `margins` kept as {"exit", "reason"}. A schema 1 file is read as an answer
    that asked about no group: `holds` empty, `sell` null, `ship_how` null; schema 1 and 2 as asking about no
    system: `for.system` null, `margins` null."""
    if not isinstance(obj, dict) or type(obj.get("schema")) is not int or obj["schema"] not in (1, 2, SCHEMA) \
            or _epoch(obj.get("asked")) is None:
        return None
    schema = obj["schema"]
    two = schema >= 2
    r = obj.get("routes") if isinstance(obj.get("routes"), dict) else {}
    routes = trim_routes(r.get("obj"))
    sell = clean_sell(obj.get("sell")) if two else None
    margins = clean_margins(obj.get("margins")) if schema == SCHEMA else None
    if schema == SCHEMA:
        if routes is None and (sell is None or sell["obj"] is None) and (margins is None or not margins.get("obj")):
            return None
        routes_part = {"exit": number(r.get("exit")), "obj": routes} if routes is not None else \
            clean_failed(obj.get("routes"))
    else:
        if routes is None and (not two or obj.get("routes") is not None or sell is None or sell["obj"] is None):
            return None
        routes_part = {"exit": number(r.get("exit")), "obj": routes} if routes is not None else None
    m = obj.get("market") if isinstance(obj.get("market"), dict) else {}
    f = obj.get("for") if isinstance(obj.get("for"), dict) else {}
    how, ship_how = f.get("start_how"), f.get("ship_how") if two else None
    return {"schema": SCHEMA, "asked": text(obj.get("asked")), "took_s": number(obj.get("took_s")),
            "requests": number(obj.get("requests")),
            "for": {"ship": text(f.get("ship")), "place": text(f.get("place")),
                    "start_how": how if how in ("log", "store") else None,
                    "budget": f.get("budget") if budget_arg(f.get("budget")) is not None else None,
                    "budget_read": text(f.get("budget_read")) if _epoch(f.get("budget_read")) else None,
                    "ship_how": ship_how if ship_how in SHIP_HOWS else None,
                    "holds": clean_for_holds(f.get("holds")) if two else [],
                    "system": text(f.get("system")) if schema == SCHEMA and safe_name(f.get("system")) else None},
            "routes": routes_part,
            "sell": sell,
            "margins": margins,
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


def find_sell_row(answer, key):
    """(row, its hold of the sell answer) whose `key` is `key` (H-N1), CargoDeck's rows first, or (None, None)."""
    sell = ((answer or {}).get("sell") or {}).get("obj") or {}
    for h in sell.get("holds") or []:
        if not isinstance(h, dict):
            continue
        for r in ((h.get("cargodeck") or {}).get("rows") or []) + (h.get("rows") or []):
            if isinstance(r, dict) and r.get("key") == key:
                return r, h
    return None, None


def _group_of(answer, hold, groups):
    """The group of the hold now (`hold_groups`) that a sell answer's hold was asked for: by the resource
    `for.holds` gave the commodity, else by the commodity's name. None when the group is gone."""
    name = hold.get("commodity")
    asked = ((answer or {}).get("for") or {}).get("holds") or []
    res = next((g.get("resource") for g in asked if isinstance(g, dict) and _same(g.get("commodity"), name)), None)
    groups = [g for g in groups or () if isinstance(g, dict)]
    return next((g for g in groups if res is not None and g.get("resource") == res), None) or \
        next((g for g in groups if _same(g.get("commodity"), name)), None)


def sell_pin(answer, key, now, groups):
    """H-N2: a sell row pinned: R-N2's record with `source` "sell" and one leg: `commodity` the group's, `load`
    the group's amount now, `buy` the log's buy of the group's newest lot (its place, what was paid for what
    is left a SCU, its buy time, `src` "log"), `sell` the row's end; `net` = what the row takes (the amount, or
    a smaller known demand) at its price, less what was paid for that amount (both before the kiosk's fees);
    `cost` what was paid for what is left; `done.buy` that lot's buy time, so the run opens on its sell step.
    None when no sell row has the key or its group is no longer in the hold."""
    row, hold = find_sell_row(answer, key)
    if row is None:
        return None
    g = _group_of(answer, hold, groups)
    lot = g.get("newest") if g else None
    t = number(lot.get("t")) if isinstance(lot, dict) else None
    if g is None or t is None or not number(g.get("scu")):
        return None
    load, paid = g["scu"], number(g.get("paid"))
    per = paid / load if paid is not None else None
    price, demand = number(row.get("price")), number(row.get("demand"))
    takes = min(load, demand) if demand is not None and demand > 0 else load
    net = takes * (price - per) if price is not None and per is not None else None
    place = next((lot.get(k) for k in ("place", "at", "shop") if isinstance(lot.get(k), str) and lot.get(k)), None)
    check = {"verdict": row.get("verdict"), "detail": row.get("detail"),
             "notes": list(row.get("notes") or [])[:MAX_NOTES]} if "verdict" in row else None
    return {"key": key, "at": _iso_local(now), "source": "sell", "asked": answer.get("asked"),
            "legs": [{"commodity": text(g.get("commodity")), "load": load,
                      "buy": {"place": text(place), "system": None, "terminal": None, "price": number(per),
                              "ts": _iso_local(t), "src": "log"},
                      "sell": {"place": row.get("place"), "system": row.get("system"), "terminal": row.get("terminal"),
                               "price": price, "ts": row.get("ts_utc"), "src": row.get("source") or row.get("src")}}],
            "net": number(round(net, 2)) if net is not None else None, "minutes": row.get("minutes"),
            "per_hour": None, "cost": paid, "check": check, "done": {"buy": _iso_local(t), "sell": None}}


def find_margin_row(answer, key):
    """The margins answer's row whose `key` is `key` (M-N1), either division, or None."""
    obj = ((answer or {}).get("margins") or {}).get("obj") or {}
    for d in obj.get("divisions") or []:
        for r in (d.get("rows") or []) if isinstance(d, dict) else []:
            if isinstance(r, dict) and r.get("key") == key:
                return r
    return None


def margin_pin(answer, key, now):
    """M-N2: a margin row pinned: R-N2's record with `source` "margins" and one leg (`load` null: the user picks
    the amount, and the hold lists it once bought), `buy` and `sell` the row's two ends (the place, its system,
    the terminal as the reader names it, the price, its time, its source), `net`, `minutes`, `per_hour` and
    `cost` null, and `per_scu` the margin. None when no margin row has the key. `mark_done` marks its two steps
    as any pin's."""
    row = find_margin_row(answer, key)
    if row is None:
        return None

    def end(e):
        e = e if isinstance(e, dict) else {}
        return {"place": e.get("place"), "system": e.get("system"), "terminal": e.get("terminal"),
                "price": e.get("price"), "ts": e.get("ts_utc"), "src": e.get("src")}
    return {"key": key, "at": _iso_local(now), "source": "margins", "asked": answer.get("asked"),
            "legs": [{"commodity": row.get("commodity"), "load": None, "buy": end(row.get("buy")),
                      "sell": end(row.get("sell"))}],
            "net": None, "minutes": None, "per_hour": None, "cost": None, "check": None,
            "per_scu": number(row.get("margin")), "done": {"buy": None, "sell": None}}


def pin_record(answer, key, now, groups=None):
    """R-N2: the row of `answer` with `key` copied as the user block's `trade_pin`, or None when no row has
    it. `now`: seconds since the epoch (the service's clock). A sell row's key (plan T964 H-N2) gives
    `sell_pin`'s record, for which `groups` is the hold now (`hold_groups`); a margin row's (plan T998 M-N2)
    `margin_pin`'s."""
    if not isinstance(key, str) or KEY_RE.fullmatch(key) is None:
        return None
    row, source = find_row(answer, key)
    if row is None:
        if find_margin_row(answer, key) is not None:
            return margin_pin(answer, key, now)
        return sell_pin(answer, key, now, groups)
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
    out = {"key": key, "at": _iso_local(now), "source": source, "asked": answer.get("asked"), "legs": legs,
           "net": row.get("profit") if own else row.get("net_profit"), "minutes": row.get("minutes"),
           "per_hour": row.get("profit_per_hour"), "cost": number(cost),
           "check": None if own else row.get("check"), "done": done}
    if not own and isinstance(row.get("capped"), dict):    # plan T1000 T1: CargoDeck's row, its figures worked
        out["here"] = True                                   # out here for the load the balance buys
    return out


_PIN_END = {"place": text, "system": text, "terminal": text, "price": number, "ts": text, "src": text}
_PIN_LEG = {"commodity": text, "load": number, "buy": _PIN_END, "sell": _PIN_END}
_PIN = {"key": text, "at": text, "source": text, "asked": text, "legs": ("list", _PIN_LEG, MAX_LEGS), "net": number,
        "minutes": number, "per_hour": number, "cost": number,
        "check": {"verdict": text, "detail": text, "notes": ("list", text, MAX_NOTES)}, "here": flag,
        "per_scu": number}                     # plan T998 M-N2: a margin pin's margin a SCU
STEPS = ("buy", "sell", "buy2", "sell2")


def clean_pin(raw):
    """The user block's `trade_pin` as state.json held it, in its shape, or None when it does not fit (no
    key of the right form, no time, no leg). Never raises."""
    try:
        if not isinstance(raw, dict) or not isinstance(raw.get("key"), str) or KEY_RE.fullmatch(raw["key"]) is None:
            return None
        out = _keep(raw, _PIN)
        if _epoch(out.get("at")) is None or out.get("source") not in ("cd", "own", "sell", "margins"):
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
                 wall=time.time, timeouts=(ROUTES_TIMEOUT, MARKET_TIMEOUT, SELL_TIMEOUT, MARGINS_TIMEOUT), python=None,
                 popen=subprocess.Popen):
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

    def ask(self, ship, place, balance, balance_read=None, holds=None, ship_how=None, system=None):
        """"started", "busy" (a run under way) or "soon" (within GAP_SECONDS of the last run's end). A run
        needs no ship (plan T998 M-V2): with none and no group it runs `margins` and `market`. `holds`: the
        hold's groups (`hold_groups`), of which the first MAX_HOLDS are asked about (plan T964 H-V2);
        `ship_how`: how the ship was known (SHIP_HOWS, H-V9); `system`: the star system the log places the user
        in (M-V1), sent only when it passes `safe_name`."""
        with self._lock:
            if self.state == "asking":
                return "busy"
            if self._ended is not None and self._mono() - self._ended < GAP_SECONDS:
                return "soon"
            cmds = commands(ship, place, balance, self.root / self.script if not self.script.is_absolute()
                            else self.script, self._python, holds, system)
            self.state, self.since = "asking", _iso_local(self._wall())
        has_ship = safe_name(ship)
        info = {"ship": ship if has_ship else None, "place": place if safe_name(place) else None,
                "budget": balance if budget_arg(balance) is not None else None,
                "budget_read": balance_read if budget_arg(balance) is not None and _epoch(balance_read) else None,
                "ship_how": ship_how if has_ship and ship_how in SHIP_HOWS else None,
                "holds": [{"resource": g["resource"], "commodity": g["commodity"], "scu": float(g["scu"])}
                          for g in cmds["holds"]]}
        info["system"] = system if safe_name(system) else None
        self.thread = threading.Thread(target=self._run, args=(cmds, info), daemon=True, name="scdash-trade-desk")
        self.thread.start()
        return "started"

    def _child(self, argv, timeout):
        self.runs += 1
        return run_child(argv, self.root, timeout, self._popen)

    @staticmethod
    def _sell_end(s):
        """H-V3: the sell child's end as the answer's `sell`: exit 0 or 4 with a readable object is the
        answer; anything else {"exit", "obj": None, "reason"} with R-S7's sentences (exit 2 the reader's own
        first line). Never fails the run."""
        reason = None
        if s["error"]:
            reason = NOT_STARTED
        elif s["timed_out"]:
            reason = SELL_TIMED_OUT
        elif s["exit"] == 2:
            reason = reader_reason(s["out"]) or FAILED % 2
        elif s["exit"] == 3:
            reason = NO_DATA
        elif s["exit"] not in (0, 4):
            reason = FAILED % s["exit"]
        else:
            obj = trim_sell(parse(s["out"]))
            if obj is not None:
                return {"exit": s["exit"], "obj": obj}
            reason = UNREADABLE
        return {"exit": s["exit"], "obj": None, "reason": reason}

    @staticmethod
    def _margins_end(m):
        """M-V3, M-V4: the margins child's end as the answer's `margins`: exit 0 or 4 with an object
        `trim_margins` reads is the answer, {"exit", "obj"}; anything else {"exit", "reason"} with R-S7's
        sentences (exit 2 the reader's own first line)."""
        if m["error"]:
            reason = NOT_STARTED
        elif m["timed_out"]:
            reason = MARGINS_TIMED_OUT
        elif m["exit"] == 2:
            reason = reader_reason(m["out"]) or FAILED % 2
        elif m["exit"] == 3:
            reason = NO_DATA
        elif m["exit"] not in (0, 4):
            reason = FAILED % m["exit"]
        else:
            obj = trim_margins(parse(m["out"]))
            if obj is not None:
                return {"exit": m["exit"], "obj": obj}
            reason = UNREADABLE
        return {"exit": m["exit"], "reason": reason}

    def _run(self, cmds, info):
        """One desk run (plan T998 M-V2 to M-V4, M-V9): `routes` (with a ship), `sell` (with a group), `margins`,
        each ending as an answer or a reason; then, when one of the three answered, `market` and the answer
        written. When none answered the run fails and the answer in hand (and desk.json) stays; its reason is the
        first failed child's, in that order. A `sell` with no ship, or after a `routes` that ended on exit 2, is
        the ship-less one and walks its starts as `routes` does (M-V9); `for.start_how` and `for.place` are then
        the start of its last try. The table of cases is in dashboard/CLAUDE.md, "The trade desk"."""
        t0, asked = self._mono(), _iso_local(self._wall())
        requests, exits, step_how, reason, answer = 0, [], None, None, None
        ran, sell, margins, m_sent, m_exits = [], None, None, [], []
        try:
            got, routes, routes_failed = None, None, None
            if cmds["routes"]:
                for how, argv in cmds["routes"]:
                    got = self._child(argv, self._timeouts[0])
                    requests += got["requests"]
                    exits.append(got["exit"])
                    step_how = how
                    if got["exit"] != 2 or got["timed_out"] or got["error"]:
                        break
                ran.append("routes")
                why = None
                if got["error"]:
                    why = NOT_STARTED
                elif got["timed_out"]:
                    why = TIMED_OUT
                elif got["exit"] == 2:         # the reader's own words; UNKNOWN_SHIP only with none readable
                    why = reader_reason(got["out"]) or UNKNOWN_SHIP
                elif got["exit"] == 3:
                    why = NO_DATA
                elif got["exit"] not in (0, 4):
                    why = FAILED % got["exit"]
                else:
                    routes = trim_routes(parse(got["out"]))
                    if routes is None:
                        why = UNREADABLE
                if why is not None:
                    routes_failed = {"exit": got["exit"], "reason": why}
            # M-V9: with no ship, and after a `routes` whose last try (`--no-start`, where only the ship can fail)
            # ended on exit 2, the ship-less `sell` walks its starts; else, as plan T964 H-V3 has it, the one
            # `sell` with `--ship` and the start `routes` ended on (also after a timeout or another failure).
            refused = bool(cmds["routes"]) and got["exit"] == 2 and not got["timed_out"] and not got["error"]
            if not cmds["routes"] or refused:
                tries = cmds["sell_no_ship"]
            else:
                tries = [(step_how, cmds["sell"][step_how])] if cmds["sell"] else []
            for how, argv in tries:            # the next start only after an exit 2, never after a timeout or a
                # child that did not start; SELL_TIMEOUT is each try's own limit
                s = self._child(argv, self._timeouts[2] if len(self._timeouts) > 2 else SELL_TIMEOUT)
                requests += s["requests"]
                exits.append(s["exit"])
                step_how = how
                if s["exit"] != 2 or s["timed_out"] or s["error"]:
                    break
            if tries:
                ran.append("sell")
                sell = self._sell_end(s)       # the last try's end
            for sent, argv in cmds["margins"]:  # M-V3: with the system first; on exit 2 once more without it
                mg = self._child(argv, self._timeouts[3] if len(self._timeouts) > 3 else MARGINS_TIMEOUT)
                requests += mg["requests"]
                exits.append(mg["exit"])
                m_sent.append(sent)
                m_exits.append(mg["exit"])
                if mg["exit"] != 2 or mg["timed_out"] or mg["error"]:
                    break
            ran.append("margins")
            margins = self._margins_end(mg)
            if routes is None and (sell is None or sell["obj"] is None) and "obj" not in margins:
                # M-V4: no child answered: a failed run, the first failed child's reason
                reason = next(x["reason"] for x in (routes_failed, sell, margins) if x is not None)
            else:
                m = self._child(cmds["market"], self._timeouts[1])
                requests += m["requests"]
                exits.append(m["exit"])
                ran.append("market")
                market = trim_market(parse(m["out"])) if m["exit"] in (0, 4) and not m["timed_out"] else None
                start = routes.get("start") if routes and isinstance(routes.get("start"), dict) else {}
                place = info["place"] if step_how == "log" else (start.get("name") if step_how == "store" else None)
                answer = {"schema": SCHEMA, "asked": asked, "took_s": round(self._mono() - t0, 1),
                          "requests": requests,
                          "for": {"ship": text(info["ship"]), "place": text(place), "start_how": step_how,
                                  "budget": info["budget"], "budget_read": info["budget_read"],
                                  "ship_how": info["ship_how"], "holds": info["holds"],
                                  "system": m_sent[-1]},
                          "routes": {"exit": got["exit"], "obj": routes} if routes is not None else routes_failed,
                          "sell": sell,
                          "margins": margins,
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
            # H-V7, M-V7: the sell and margins children's exits, the groups asked, how the ship was known, the
            # system sent, the children that ran; never a commodity's name, an amount or a price.
            self.last = {"when": when, "ok": answer is not None, "took_s": took, "requests": requests,
                         "sell_exit": sell["exit"] if sell else None, "groups": len(info["holds"]),
                         "ship_how": info["ship_how"] or "none", "children": list(ran),
                         "margins_exit": m_exits[-1] if m_exits else None,
                         "system": m_sent[-1] if m_sent else None}
            self.state, self.since, self._ended = "idle", None, self._mono()
        if self._log:
            self._log("trade desk: a run for %s, start %s, exits %s, %.1f s, %d request line(s); ship %s, %d group(s), "
                      "children %s, sell exit %s, margins exit %s, system %s%s"
                      % (text(info["ship"]) or "no ship", step_how or "none", ",".join("%s" % x for x in exits), took,
                         requests, info["ship_how"] or "none", len(info["holds"]), "+".join(ran) or "none",
                         "none" if sell is None else sell["exit"],
                         ">".join("%s" % x for x in m_exits) or "none",
                         ">".join(text(x) or "-" for x in m_sent) or "-",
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

    def hint(self, enabled, pin, budget, budget_read, ship=None, ship_how=None, hold=None, system=None):
        """`hints["trade"]`, the one shape TD2 fills and the views read (plan T943 section 6), with what a
        press now would send: the balance (`budget`, `budget_read`) and the ship (`ship`, `ship_how`: one of
        SHIP_HOWS, plan T964 H-V9; review T951 F-e, so that the model and the service agree on the ship). A
        ship that cannot go on a command line (`safe_name`) is None, as `ask` refuses it. `hold`: the hold
        now (`hold.build`'s answer, or None), plan T964 H-V1. `system`: the star system a press now would send
        (plan T998 M-V1), None when none passes `safe_name` (a press then asks in anywhere mode)."""
        ship = ship if safe_name(ship) else None
        with self._lock:
            return {"enabled": bool(enabled), "state": self.state, "since": self.since, "answer": self.answer,
                    "failed": dict(self.failed) if self.failed else None, "pin": pin,
                    "budget": budget if budget_arg(budget) is not None else None,
                    "budget_read": budget_read if budget_arg(budget) is not None else None,
                    "ship": ship, "ship_how": ship_how if ship is not None and ship_how in SHIP_HOWS else None,
                    "hold": hold, "system": system if safe_name(system) else None}
