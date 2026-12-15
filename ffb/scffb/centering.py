"""How the AB6 returns to center, before and after a change of its Adaptive Centering (task T835,
from Architect T832's brief). Read only: no SDK, no HID, nothing sent, nothing written but its own
output.

    python ffb/scffb.py centering [FILE ...] [--data DIR] [--json]
    python ffb/scffb.py centering --before FILE ... --after FILE ... [--json]

It reads two kinds of file, told apart by their content, never their name: the bench's records
(`bench-<stamp>.json`, one JSON object with `steps`; only its `scale` step is used) and the
service's traces (`trace-<stamp>.jsonl`, JSON lines, read with `flight.read_trace`; only the stick
lines `{"t", "stick": [x, y], "torque": [x, y]}` are used). With no file named it reads the newest
bench record that holds a `scale` step (a fake base's record is passed over) and the two newest
traces under DIR (default `ffb/data`). Files given with neither flag are one group; `--before` and
`--after` make two, printed apart and then side by side with the change. Several traces in a group
are pooled (their lines, never paired across files); of several records the newest is used.

Units. Deflection is percent of the way from center to the stop: (stick - 0.5) x 200, -100 to 100.
The bench's displacements are fractions of the whole stop-to-stop range, so x 200 gives the same
percent. Torque is percent of full torque: the reading / FULL_TORQUE x 100. The trace's `torque` is
the same reading the bench takes (`service._read_torque` -> `Governor.torque()` ->
`MozaBase.torque()` -> `torque_xy()`, the SDK's number as it hands it back), not a share. The
reading's sign is the stick's: a negative reading pushes the stick to a negative deflection, so the
pull toward center is -reading x the deflection's sign.

What it prints, per group:

- The pull by deflection (traces). A line counts when the line before it is under PAIR_S older,
  both have the stick and the torque on that axis, and the stick moved under STILL_PCT_PER_S on that
  axis between them; a line at exactly center has no side and is left out. Bins BIN_PCT wide
  centered on 0, 5, ... 100 by the deflection's size; each bin's median pull toward center (% of
  torque, positive when the torque opposes the deflection) with its count; a bin of under
  MIN_BIN_LINES lines is not printed. Under it, a least-squares line through the printed bins from
  FIT_FROM_PCT up, one point per bin at its center: "step at center" (its value at 0) and "slope"
  (% of torque per % of deflection), or "too few bins" under MIN_FIT_BINS.
- The returns to center (traces). A return ends at the first line within ARRIVE_PCT of center or
  past it, after a line outside. From the line before it, the way back is followed as long as no
  line on the way home moves back out by more than BACK_OUT_PCT; the return starts at the last line
  of its hold, the last line at HOLD_SHARE of the farthest point or more, and counts when that start
  is at RETURN_FROM_PCT or more and no step from the start to the end is GAP_S or longer. Per axis
  and start band (BANDS: 20 to 35, 35 to 60, 60 to 100): the count, the fastest, the slowest of the
  fastest tenth (n // 10 of them, at least one), the median, in ms. Hand-led and released returns
  are not told apart, and the trace's clock steps about every 48 ms.
- The center, hands off (the newest bench record): the eight centering settings of the scale
  step's `info`, `first_moving_pct` per axis, and per pushed value (a value whose `push` is empty
  or null was not pushed and is left out): the push in % of torque, where it held the stick
  (`push.end`), where the stick was let go (`return.curve`'s first point, the measure of the next
  figure), the return's `ms` until still, how far past center it went as a percent of where it was
  let go (the far side's extreme of `min` / `max`; "none" when it did not cross), and the rest place
  per axis. A failed scale step is read as far as it goes, and `passed` is printed.

A file that cannot be read, or holds nothing usable, is named with the reason; the rest is still
reported. Exit 0 when any number was printed, 1 when none, 2 usage. `--json` prints the same
numbers as one JSON object and nothing else.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from . import flight

EXIT_NONE = 1
EXIT_USAGE = 2

FULL_TORQUE = 0.8192            # moza.FULL_TORQUE, restated: this module never imports moza (C1)
BIN_PCT = 5                     # the pull's bins, by the deflection's size
MIN_BIN_LINES = 8               # a bin with fewer lines is not printed
PAIR_S = 0.1                    # a line counts for the pull when the line before is under this older
STILL_PCT_PER_S = 15.0          # ... and the stick moved under this between them
FIT_FROM_PCT = 20               # the line is fitted to the printed bins from this deflection up
MIN_FIT_BINS = 3
RETURN_FROM_PCT = 20.0          # a return starts at this deflection or more
HOLD_SHARE = 0.9                # the hold: the lines at this share of the farthest point or more
ARRIVE_PCT = 3.0                # a return ends within this of center, or past it
BACK_OUT_PCT = 1.0              # a move back out by more than this on the way breaks the return
GAP_S = 0.2                     # a step this long from the start to the end breaks the return
BANDS = ((20, 35), (35, 60), (60, 100))
CLOCK_MS = 48                   # the trace's clock: a stick line every tick, about 48 ms apart
AXES = ("x", "y")
SETTINGS = (("spring", "spring"), ("damper", "damper"), ("inertia", "inertia"),
            ("friction", "friction"), ("centering_on", "centering on"),
            ("centering_hands_off", "hands-off detection"), ("centering_all", "strength"),
            ("centering_zone_all", "range"))


class Unusable(Exception):
    """A file this cannot use: the reason."""


# --- the numbers ------------------------------------------------------------------------------
def _num(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def _r(value, places=1):
    return None if value is None else round(value, places)


def _sign(value):
    return (value > 0) - (value < 0)


def deflection(stick):
    """A stick value (0 to 1, center 0.5) as percent of the way from center to the stop."""
    return (stick - 0.5) * 200.0


def series(sticks, axis):
    """One axis of a trace's stick lines: [(t, deflection, torque or None)], the lines with a stick
    value on that axis, in time order."""
    i = AXES.index(axis)
    out = []
    for t, stick, torque in sticks:
        s = stick[i] if stick is not None else None
        if s is None:
            continue
        q = torque[i] if torque is not None else None
        out.append((t, deflection(s), q))
    return out


def pull_samples(sticks, axis):
    """[(size of the deflection, pull toward center in % of torque)] of one axis (see the module's
    docstring for which lines count)."""
    i = AXES.index(axis)
    out = []
    for a, b in zip(sticks, sticks[1:]):
        dt = b[0] - a[0]
        if not 0 < dt < PAIR_S:
            continue
        sa = a[1][i] if a[1] is not None else None
        sb = b[1][i] if b[1] is not None else None
        qa = a[2][i] if a[2] is not None else None
        qb = b[2][i] if b[2] is not None else None
        if None in (sa, sb, qa, qb):
            continue
        da, db = deflection(sa), deflection(sb)
        if abs(db - da) / dt >= STILL_PCT_PER_S or db == 0:
            continue
        out.append((abs(db), -qb / FULL_TORQUE * 100.0 * _sign(db)))
    return out


def pull_table(samples):
    """{"bins": [{"deflection", "pull", "lines"}], "fit": {"step", "slope"} or None} of one axis."""
    bins = {}
    for size, pull in samples:
        mid = min(100, int(size / BIN_PCT + 0.5) * BIN_PCT)
        bins.setdefault(mid, []).append(pull)
    rows = [{"deflection": c, "pull": _r(median(v)), "lines": len(v)}
            for c, v in sorted(bins.items()) if len(v) >= MIN_BIN_LINES]
    return {"bins": rows, "fit": fit([(b["deflection"], b["pull"]) for b in rows
                                      if b["deflection"] >= FIT_FROM_PCT])}


def fit(points):
    """A least-squares line through (deflection, pull) points: {"step", "slope"}, or None under
    MIN_FIT_BINS points."""
    n = len(points)
    if n < MIN_FIT_BINS:
        return None
    sx = sum(p[0] for p in points)
    sy = sum(p[1] for p in points)
    sxx = sum(p[0] * p[0] for p in points)
    sxy = sum(p[0] * p[1] for p in points)
    den = n * sxx - sx * sx
    if den == 0:
        return None
    slope = (n * sxy - sx * sy) / den
    return {"step": _r((sy - slope * sx) / n), "slope": _r(slope, 2)}


def returns(line_series):
    """[(start deflection's size, ms)] of one axis's series (see the module's docstring)."""
    out = []
    for e in range(1, len(line_series)):
        before = line_series[e - 1][1]
        side = _sign(before)
        if side == 0 or side * before <= ARRIVE_PCT or side * line_series[e][1] > ARRIVE_PCT:
            continue
        j, far = e - 1, side * before          # back along the way home while no move back out
        while j > 0 and side * line_series[j - 1][1] >= far - BACK_OUT_PCT:
            j -= 1
            far = max(far, side * line_series[j][1])
        start = max(k for k in range(j, e) if side * line_series[k][1] >= HOLD_SHARE * far)
        size = side * line_series[start][1]
        if size < RETURN_FROM_PCT:
            continue
        if any(line_series[k + 1][0] - line_series[k][0] >= GAP_S for k in range(start, e)):
            continue
        out.append((size, int(round((line_series[e][0] - line_series[start][0]) * 1000))))
    return out


def return_table(found):
    """Per band: {"band", "count", "fastest_ms", "tenth_ms", "median_ms"} of one axis."""
    rows = []
    for lo, hi in BANDS:
        ms = sorted(m for size, m in found
                    if lo <= size < hi or (hi == BANDS[-1][1] and size == hi))
        if not ms:
            rows.append({"band": [lo, hi], "count": 0, "fastest_ms": None, "tenth_ms": None,
                         "median_ms": None})
            continue
        rows.append({"band": [lo, hi], "count": len(ms), "fastest_ms": ms[0],
                     "tenth_ms": ms[max(1, len(ms) // 10) - 1],
                     "median_ms": int(round(median(ms)))})
    return rows


def _pct(fraction):
    """A bench displacement (a fraction of the whole range) as percent of deflection."""
    value = _num(fraction)
    return None if value is None else value * 200.0


def center_record(obj):
    """The scale step of a bench record as this prints it; Unusable without one."""
    steps = obj.get("steps")
    scale = steps.get("scale") if isinstance(steps, dict) else None
    if not isinstance(scale, dict):
        raise Unusable("a bench record with no scale step")
    info = scale.get("info") if isinstance(scale.get("info"), dict) else {}
    first = scale.get("first_moving_pct") if isinstance(scale.get("first_moving_pct"), dict) else {}
    values = []
    for v in scale.get("values") or []:
        if not isinstance(v, dict) or not isinstance(v.get("push"), dict) or not v["push"]:
            continue
        ret = v.get("return") if isinstance(v.get("return"), dict) else {}
        curve = ret.get("curve") if isinstance(ret.get("curve"), list) else []
        let_go = _pct(curve[0][1]) if curve and isinstance(curve[0], list) and len(curve[0]) == 2 \
            else None
        past = None
        if let_go:                              # neither None nor 0
            extreme = _pct(ret.get("max") if let_go < 0 else ret.get("min"))
            if extreme is not None:
                over = -_sign(let_go) * extreme
                past = _r(over / abs(let_go) * 100.0, 0) if over > 0 else "none"
        held = _pct(v["push"].get("end"))
        rest = ret.get("rest") if isinstance(ret.get("rest"), dict) else {}
        values.append({"axis": v.get("axis"), "push_pct": _r(_num(v.get("pct")), 2),
                       "held_pct": _r(abs(held)) if held is not None else None,
                       "let_go_pct": _r(abs(let_go)) if let_go is not None else None,
                       "back": ret.get("back"), "ms": ret.get("ms"), "past_center_pct": past,
                       "rest_pct": {a: _r(_pct(rest.get(a))) for a in AXES}})
    return {"stamp": obj.get("stamp"), "passed": scale.get("passed"),
            "failed_rule": scale.get("failed_rule"),
            "settings": {key: info.get(key) for key, _ in SETTINGS},
            "first_moving_pct": {a: _r(_num(first.get(a)), 2) for a in AXES},
            "values": values}


# --- the files --------------------------------------------------------------------------------
def load(path):
    """("bench", record object) or ("trace", stick lines), told apart by the content; Unusable
    with the reason when neither."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Unusable("cannot be read (%s)" % type(e).__name__)
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict) and "steps" in obj:
        return "bench", obj
    try:
        sticks = flight.read_trace(path)[1]
    except flight.Unreadable as e:
        why = str(e)
        prefix = path.name + ": "
        raise Unusable("not a bench record or a trace this can read: %s"
                       % (why[len(prefix):] if why.startswith(prefix) else why))
    return "trace", sticks


def _stamp(name, obj):
    stamp = obj.get("stamp")
    return stamp if isinstance(stamp, str) else name


def analyse(name, paths):
    """One group: its files, the pull, the returns and the center."""
    files, samples, found, records, steps = [], {a: [] for a in AXES}, {a: [] for a in AXES}, [], []
    for path in paths:
        path = Path(path)
        entry = {"name": path.name, "kind": None, "detail": None, "reason": None}
        files.append(entry)
        try:
            kind, payload = load(path)
            entry["kind"] = kind
            if kind == "bench":
                record = center_record(payload)
                record["fake"] = payload.get("fake") is True
                records.append((_stamp(path.name, payload), path.name, record, entry))
                continue
            entry["detail"] = "%d stick lines" % len(payload)
            got = 0
            for a in AXES:
                s = pull_samples(payload, a)
                r = returns(series(payload, a))
                samples[a] += s
                found[a] += r
                got += len(s) + len(r)
            steps += [b[0] - a[0] for a, b in zip(payload, payload[1:]) if 0 < b[0] - a[0] < GAP_S]
            if not got:
                raise Unusable("nothing usable: no stick line with the stick and the torque to "
                               "pair, and no return")
        except Unusable as e:
            entry["reason"] = str(e)
    chosen = None
    if records:
        records.sort(key=lambda r: r[0])
        chosen = dict(records[-1][2], file=records[-1][1])
        for stamp, fname, record, entry in records:
            entry["detail"] = "scale step of %s, %s%s" % (
                record["stamp"], "passed" if record["passed"] is True else
                "not passed (%s)" % record["passed"], ", a fake base's run" if record["fake"] else "")
            if fname != chosen["file"]:
                entry["detail"] += "; older, not used"
    traces = any(f["kind"] == "trace" and f["reason"] is None for f in files)
    return {"name": name, "files": files,
            "clock_ms": int(round(median(steps) * 1000)) if steps else None,
            "pull": {a: pull_table(samples[a]) for a in AXES} if traces else None,
            "returns": {a: return_table(found[a]) for a in AXES} if traces else None,
            "center": chosen}


def has_numbers(group):
    if group["center"] is not None:
        return True
    if group["pull"] and any(group["pull"][a]["bins"] for a in AXES):
        return True
    return bool(group["returns"]) and any(row["count"] for a in AXES
                                          for row in group["returns"][a])


def defaults(data):
    """The newest bench record with a scale step (not a fake base's) and the two newest traces
    under `data`, and a note for each kind not found."""
    paths, notes = [], []
    best = None
    for path in sorted((data / "bench").glob("bench-*.json")):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        steps = obj.get("steps") if isinstance(obj, dict) else None
        if not isinstance(steps, dict) or not isinstance(steps.get("scale"), dict) \
                or obj.get("fake") is True:
            continue
        key = _stamp(path.name, obj)
        if best is None or key >= best[0]:
            best = (key, path)
    if best is None:
        notes.append("no bench record with a scale step in %s" % (data / "bench"))
    else:
        paths.append(best[1])
    traces = sorted((data / "trace").glob("trace-*.jsonl"))[-2:]
    if not traces:
        notes.append("no trace in %s" % (data / "trace"))
    return paths + traces, notes


# --- the change -------------------------------------------------------------------------------
def _diff(a, b, places=1):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        return round(b - a, places)
    return None


def change(before, after):
    """The rows of both groups side by side, with the change (after - before)."""
    out = {"pull": None, "returns": None, "center": None}
    if before["pull"] and after["pull"]:
        pull = {}
        for a in AXES:
            bb = {r["deflection"]: r["pull"] for r in before["pull"][a]["bins"]}
            ab = {r["deflection"]: r["pull"] for r in after["pull"][a]["bins"]}
            rows = [{"deflection": d, "before": bb.get(d), "after": ab.get(d),
                     "change": _diff(bb.get(d), ab.get(d))} for d in sorted(set(bb) | set(ab))]
            fb, fa = before["pull"][a]["fit"] or {}, after["pull"][a]["fit"] or {}
            pull[a] = {"bins": rows, "fit": {k: {"before": fb.get(k), "after": fa.get(k),
                                                 "change": _diff(fb.get(k), fa.get(k), p)}
                                             for k, p in (("step", 1), ("slope", 2))}}
        out["pull"] = pull
    if before["returns"] and after["returns"]:
        out["returns"] = {a: [{"band": rb["band"], **{
            k: {"before": rb[k], "after": ra[k], "change": _diff(rb[k], ra[k], 0)}
            for k in ("count", "fastest_ms", "tenth_ms", "median_ms")}}
            for rb, ra in zip(before["returns"][a], after["returns"][a])] for a in AXES}
    cb, ca = before["center"], after["center"]
    if cb and ca:
        settings = {k: {"before": cb["settings"][k], "after": ca["settings"][k],
                        "change": _diff(cb["settings"][k], ca["settings"][k], 2)}
                    for k, _ in SETTINGS}
        first = {a: {"before": cb["first_moving_pct"][a], "after": ca["first_moving_pct"][a],
                     "change": _diff(cb["first_moving_pct"][a], ca["first_moving_pct"][a], 2)}
                 for a in AXES}
        vb = {(v["axis"], v["push_pct"]): v for v in cb["values"]}
        va = {(v["axis"], v["push_pct"]): v for v in ca["values"]}
        values = []
        for key in sorted(set(vb) | set(va), key=lambda k: (str(k[0]), k[1] or 0)):
            b, a = vb.get(key, {}), va.get(key, {})
            row = {"axis": key[0], "push_pct": key[1]}
            for k in ("held_pct", "let_go_pct", "ms", "past_center_pct"):
                row[k] = {"before": b.get(k), "after": a.get(k),
                          "change": _diff(b.get(k), a.get(k), 0 if k in ("ms", "past_center_pct")
                                          else 1)}
            row["rest_pct"] = {ax: {"before": (b.get("rest_pct") or {}).get(ax),
                                    "after": (a.get("rest_pct") or {}).get(ax)} for ax in AXES}
            values.append(row)
        out["center"] = {"settings": settings, "first_moving_pct": first, "values": values}
    return out


# --- the text ---------------------------------------------------------------------------------
def _f(value, places=1):
    if value is None:
        return "-"
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    return ("%." + str(places) + "f") % value


def _ch(cell, places=1):
    """'before -> after (change)'."""
    text = "%s -> %s" % (_f(cell["before"], places), _f(cell["after"], places))
    if cell.get("change") not in (None, 0):
        text += " (%+.*f)" % (places, cell["change"])
    return text


HEAD = ["scffb centering: how the AB6 returns to center. Read only: no device, nothing sent.",
        "Deflection: percent of the way from center to the stop. Torque: percent of full torque "
        "(the reading / %s)." % FULL_TORQUE]


def text_group(group, out):
    out("")
    out("== %s ==" % group["name"])
    out("Files:")
    for f in group["files"]:
        if f["reason"]:
            out("  %s: %s" % (f["name"], f["reason"]))
        else:
            out("  %s: %s, %s" % (f["name"], "bench record" if f["kind"] == "bench" else "trace",
                                  f["detail"]))
    if group["pull"] is None:
        out("The pull and the returns: no trace in this group.")
    else:
        out("")
        out("The pull by deflection, in flight (lines where the stick moved under %g %% a second; "
            "the median pull toward center, %% of torque, with its lines; a bin of under %d lines "
            "is not shown):" % (STILL_PCT_PER_S, MIN_BIN_LINES))
        rows = {a: {r["deflection"]: r for r in group["pull"][a]["bins"]} for a in AXES}
        out("  %-10s %-16s %-16s" % ("deflection", "x pull (lines)", "y pull (lines)"))
        for d in sorted(set(rows["x"]) | set(rows["y"])):
            cells = []
            for a in AXES:
                r = rows[a].get(d)
                cells.append("%s (%d)" % (_f(r["pull"]), r["lines"]) if r else "-")
            out("  %-10s %-16s %-16s" % ("%d %%" % d, cells[0], cells[1]))
        for a in AXES:
            line = group["pull"][a]["fit"]
            out("  %s, a line through the bins from %d %%: %s" % (
                a, FIT_FROM_PCT, "too few bins" if line is None else
                "step at center %s %% of torque, slope %s %% per %%" % (_f(line["step"]),
                                                                       _f(line["slope"], 2))))
        out("")
        out("The returns to center (from the last line of a hold at %g %% or more to within %g %% "
            "of center; hand-led and released returns are not told apart; the trace's clock steps "
            "about every %d ms%s, so each time is good to about that):" % (
                RETURN_FROM_PCT, ARRIVE_PCT, CLOCK_MS,
                "" if group["clock_ms"] is None else " (median here %d ms)" % group["clock_ms"]))
        out("  %-4s %-9s %6s %8s %8s %8s" % ("axis", "start", "count", "fastest", "tenth",
                                            "median"))
        for a in AXES:
            for r in group["returns"][a]:
                out("  %-4s %-9s %6d %8s %8s %8s" % (
                    a, "%d-%d %%" % tuple(r["band"]), r["count"], _f(r["fastest_ms"]),
                    _f(r["tenth_ms"]), _f(r["median_ms"])))
        out("  (ms; tenth: the slowest of the fastest tenth)")
    out("")
    c = group["center"]
    if c is None:
        out("The center, hands off: no bench record with a scale step in this group.")
        return
    out("The center, hands off (bench record %s, scale step %s%s):" % (
        c["stamp"], "passed" if c["passed"] is True else "passed: %s" % _f(c["passed"]),
        "" if not c["failed_rule"] else ", failed rule: %s" % c["failed_rule"]))
    out("  settings: " + ", ".join("%s %s" % (label, _f(c["settings"][k]))
                                   for k, label in SETTINGS))
    out("  first push that moves the stick: " + ", ".join(
        "%s %s %% of torque" % (a, _f(c["first_moving_pct"][a], 2)) for a in ("y", "x")))
    out("  %-4s %7s %9s %10s %8s %13s %11s" % ("axis", "push %", "held out", "let go at",
                                               "back ms", "past center", "rest y / x"))
    for v in c["values"]:
        past = v["past_center_pct"]
        out("  %-4s %7s %9s %10s %8s %13s %11s" % (
            _f(v["axis"]), _f(v["push_pct"], 2), _f(v["held_pct"]), _f(v["let_go_pct"]),
            _f(v["ms"]) if v["back"] is not False else "not back",
            past if isinstance(past, str) else _f(past, 0) + " %" if past is not None else "-",
            "%s / %s" % (_f(v["rest_pct"]["y"]), _f(v["rest_pct"]["x"]))))
    out("  (held out, let go at, rest: % of deflection; past center: % of where it was let go)")


def text_change(ch, out):
    out("")
    out("== before -> after ==")
    if ch["pull"]:
        out("The pull by deflection (% of torque):")
        for a in AXES:
            for r in ch["pull"][a]["bins"]:
                out("  %s %3d %%: %s" % (a, r["deflection"], _ch(r)))
            f = ch["pull"][a]["fit"]
            out("  %s step at center: %s; slope: %s" % (a, _ch(f["step"]), _ch(f["slope"], 2)))
    if ch["returns"]:
        out("The returns to center (ms):")
        for a in AXES:
            for r in ch["returns"][a]:
                out("  %s %d-%d %%: count %s, fastest %s, tenth %s, median %s" % (
                    a, r["band"][0], r["band"][1], _ch(r["count"], 0), _ch(r["fastest_ms"], 0),
                    _ch(r["tenth_ms"], 0), _ch(r["median_ms"], 0)))
    if ch["center"]:
        c = ch["center"]
        out("The center, hands off:")
        out("  settings: " + ", ".join("%s %s" % (label, _ch(c["settings"][k], 0))
                                       for k, label in SETTINGS))
        out("  first push that moves the stick: " + ", ".join(
            "%s %s" % (a, _ch(c["first_moving_pct"][a], 2)) for a in ("y", "x")))
        for v in c["values"]:
            out("  %s %s %%: held out %s, let go at %s, back %s ms, past center %s, rest y %s, "
                "x %s" % (_f(v["axis"]), _f(v["push_pct"], 2), _ch(v["held_pct"]),
                          _ch(v["let_go_pct"]), _ch(v["ms"], 0), _ch(v["past_center_pct"], 0),
                          _ch(v["rest_pct"]["y"]), _ch(v["rest_pct"]["x"])))
    if not any(ch.values()):
        out("Nothing to set side by side: the two groups share no kind of file.")


# --- the command ------------------------------------------------------------------------------
def report(groups, notes=(), as_json=False, out=print):
    """Print the groups (and the change when there are two), return the exit code."""
    results = [analyse(name, paths) for name, paths in groups]
    ch = change(results[0], results[1]) if len(results) == 2 else None
    if as_json:
        obj = {"units": {"deflection": "percent of the way from center to the stop",
                         "torque": "percent of full torque (the reading / %s)" % FULL_TORQUE,
                         "ms": "milliseconds"},
               "notes": list(notes), "groups": results}
        if ch is not None:
            obj["change"] = ch
        out(json.dumps(obj, indent=1))
    else:
        for line in HEAD:
            out(line)
        for note in notes:
            out("Not found: %s." % note)
        for group in results:
            text_group(group, out)
        if ch is not None:
            text_change(ch, out)
    return 0 if any(has_numbers(g) for g in results) else EXIT_NONE


def cmd_centering(args):
    if (args.before is None) != (args.after is None):
        print("scffb: centering: --before and --after go together")
        return EXIT_USAGE
    if args.before is not None and args.files:
        print("scffb: centering: name files either with --before and --after, or with neither")
        return EXIT_USAGE
    notes = []
    if args.before is not None:
        groups = [("before", args.before), ("after", args.after)]
    elif args.files:
        groups = [("the files named", args.files)]
    else:
        paths, notes = defaults(Path(args.data) if args.data else flight.DATA)
        groups = [("the newest files", paths)]
    return report(groups, notes, args.json)


def register(subparsers):
    p = subparsers.add_parser("centering", help="how the AB6 returns to center, from bench "
                                                "records and traces, before and after (no device)")
    p.add_argument("files", nargs="*", help="bench records and traces, one group (default: the "
                                            "newest scale record and the two newest traces)")
    p.add_argument("--before", nargs="+", action="extend", metavar="FILE",
                   help="the files before a change")
    p.add_argument("--after", nargs="+", action="extend", metavar="FILE",
                   help="the files after it")
    p.add_argument("--data", metavar="DIR", help="the service's data folder (default ffb/data)")
    p.add_argument("--json", action="store_true", help="the same numbers as one JSON object")
    p.set_defaults(func=cmd_centering)
