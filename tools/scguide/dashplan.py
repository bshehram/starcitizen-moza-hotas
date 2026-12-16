"""The dashboard's plan (`dashboard/data/plan.json`) from the SC Guide store (plan 4.10, R-D1).

A port of the retired page tool's plan_from_state, plan_objectives, cut_words, counted and done_day,
unchanged in behavior, with one step in front: the store links where schema 1 held names, and each
link becomes the name the dashboard expects, the record's name in the ids index (an ore's link
becomes the ore's name as ores.json names it). Nothing here ever imported that tool, which the cutover
(2026-12-15) removed; tools/test_guide_user.py proved the two writers equal on a fixture pair until
then, and since then holds this writer to the plan and cuts frozen from that proof (DashPlanGolden).

What becomes a name: an objective material's `ore`, an order's `station`, `plan.refine_method`, and
in `plan.runs` and `plan.sell` every text that is exactly a link (`ore:copper`); every other text
there goes as typed. The schema-2 differences the port reads: an objective's `done` is an ISO day
(schema 1 typed "Dec 3" and took the year from `updated`); there is no {standing:ID} token.

The limits are the dashboard's own (dashboard/scdash/plan.py: MAX_TEXT, MAX_LABEL, MAX_LIST), read
from its module, so the two cannot drift; left_out() asks its normalize() what it would drop.
"""

import datetime
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from .text import link_parts

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "dashboard"
UNREAD = "not read"
ABOUT = ("The user's plan for the dashboard, written whole by tools/guide.py from guide/data/user/state.json. "
         "Edit the store and run the tool; never edit this file by hand. Never committed.")

_DPLAN = []


class PlanError(ValueError):
    """The store cannot give the dashboard a plan (too many open objectives, a link with no name)."""


def dashboard_plan_module(dashboard=DASHBOARD):
    """The dashboard's own plan loader (dashboard/scdash/plan.py), read, never changed."""
    if _DPLAN:
        return _DPLAN[0]
    d = str(dashboard)
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        from scdash import plan as dplan            # noqa: E402
    except Exception as e:                           # pragma: no cover - only without the dashboard
        raise PlanError(f"cannot load the dashboard's plan.py from {dashboard} ({type(e).__name__}: {e})")
    _DPLAN.append(dplan)
    return dplan


def cut_words(text, n, cuts=None, where=""):
    """`text` cut at a word to at most `n` characters, ending in an ellipsis when cut (the retired
    page tool's rule). A cut is recorded in `cuts`, so the build can say what it shortened."""
    if len(text) <= n:
        return text
    if cuts is not None:
        cuts.append(f"{where}: {len(text)} characters, cut to at most {n} at a word")
    t = text[: n - 1]
    sp = t.rfind(" ")
    if sp > n // 2:
        t = t[:sp]
    return t.rstrip(" ,;:.") + "…"


def dec(text):
    """An amount typed as text ("0.80") as a Decimal, or None when it was not read."""
    return None if text in (None, UNREAD) else Decimal(text)


def two(d):
    return str(Decimal(d).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def counted(lot, floor):
    """How a lot counts for a material with this quality floor: "unread" (no amount), "counted",
    "unknown" (a floor is set and the quality was not read) or "below". With no floor every lot that
    was read counts. The one rule of the needs tables and plan.json."""
    if dec(lot["scu"]) is None:
        return "unread"
    if not floor:
        return "counted"
    if lot["q"] is None:
        return "unknown"
    return "counted" if lot["q"] >= floor else "below"


def held(state, material):
    """The SCU of the store's lots that count for this material, as a Decimal."""
    floor = material.get("min_quality", 0)
    return sum((dec(l["scu"]) for l in state["lots"]
                if l["ore"] == material["ore"] and counted(l, floor) == "counted"), Decimal(0))


def done_day(o):
    """The ISO day an objective's `done` names, or None when it names none."""
    try:
        return datetime.date.fromisoformat(o.get("done") or "")
    except ValueError:
        return None


def plan_objectives(state, cuts=None):
    """The objectives plan.json gets, as (index, objective) in the store's order: every one not done,
    then the newest done ones (by the day `done` names; none counts as the oldest; of two on one day
    the earlier in the store is kept), up to the dashboard's MAX_LIST. More not done than that is a
    PlanError."""
    most = dashboard_plan_module().MAX_LIST
    objs = list(enumerate(state["objectives"]))
    open_ = [(i, o) for i, o in objs if o["status"] != "done"]
    if len(open_) > most:
        raise PlanError(f"state.objectives: {len(open_)} objectives are not done (planned, in progress or blocked), "
                        f"and the dashboard keeps at most {most} (MAX_LIST in dashboard/scdash/plan.py); "
                        "mark one done, or take one out of the store")
    room = most - len(open_)
    newest = sorted(((i, o) for i, o in objs if o["status"] == "done"),
                    key=lambda io: done_day(io[1]) or datetime.date.min, reverse=True)
    keep = {i for i, _ in newest[:room]}
    if cuts is not None:
        for i, o in sorted(newest[room:]):
            cuts.append(f"objectives[{i}] ({o['id']}, done {o.get('done') or 'on no day given'}): left out, as the "
                        f"dashboard keeps {most} objectives (the open ones, then the newest done); the Guide keeps it")
    return [(i, o) for i, o in objs if o["status"] != "done" or i in keep]


def _name(link, name_of, where):
    n = name_of(link)
    if not n:
        raise PlanError(f"{where}: a link to no record: {link}")
    return n


def named(x, name_of, where):
    """`x` with every text that is exactly a link replaced by its record's name."""
    if isinstance(x, str):
        return _name(x, name_of, where) if link_parts(x) else x
    if isinstance(x, list):
        return [named(v, name_of, f"{where}[{i}]") for i, v in enumerate(x)]
    if isinstance(x, dict):
        return {k: named(v, name_of, f"{where}.{k}") for k, v in x.items()}
    return x


def plan_from_store(state, name_of, cuts=None):
    """The dashboard's plan, whole, from a checked schema-2 state. `name_of(link)` gives a record's
    name (None when there is no record). A text longer than plan.py keeps is cut at a word, and the
    cut is listed in `cuts` when it is given."""
    dp = dashboard_plan_module()
    max_text, max_label = dp.MAX_TEXT, dp.MAX_LABEL
    p = state["plan"]
    objectives = []
    for i, o in plan_objectives(state, cuts):
        w = f"objectives[{i}]"
        d = {"id": o["id"], "title": cut_words(o["title"], max_text, cuts, w + ".title"), "status": o["status"]}
        if o.get("next_step"):
            d["next_step"] = cut_words(o["next_step"], max_text, cuts, w + ".next_step")
        if o.get("materials"):
            mats = []
            for j, m in enumerate(o["materials"]):
                x = {"name": cut_words(_name(m["ore"], name_of, f"{w}.materials[{j}].ore"), max_label, cuts,
                                       f"{w}.materials[{j}].ore"),
                     "need_scu": float(Decimal(m["need_scu"])), "held_scu": float(Decimal(two(held(state, m))))}
                if "min_quality" in m:
                    x["min_quality"] = m["min_quality"]
                mats.append(x)
            d["materials"] = mats
        objectives.append(d)
    timers = [{"id": f"order-{o['id']}", "kind": "refinery",
               "label": cut_words(o["label"], max_label, cuts, f"orders[{i}].label"),
               "location": cut_words(_name(o["station"], name_of, f"orders[{i}].station"), max_label, cuts,
                                     f"orders[{i}].station"),
               "ready_at": o["ready_at"]}
              for i, o in enumerate(state["orders"])]
    out = {"_about": ABOUT, "schema": 1, "updated": state["updated"]}
    for k in ("preflight", "notes"):
        if k in p:
            out[k] = [cut_words(x, max_text, cuts, f"plan.{k}[{i}]") for i, x in enumerate(p[k])]
    if p.get("refine_method"):
        out["refine_method"] = _name(p["refine_method"], name_of, "plan.refine_method")
    out["objectives"] = objectives
    if p.get("current_run"):
        out["current_run"] = p["current_run"]
    out["runs"] = named(p.get("runs", []), name_of, "plan.runs")
    out["timers"] = timers
    out["sell"] = named(p.get("sell", []), name_of, "plan.sell")
    return out


def plan_bytes(plan):
    return (json.dumps(plan, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def left_out(plan):
    """What the dashboard's plan.normalize() would leave out or change, in its own words ('' when
    nothing)."""
    dp = dashboard_plan_module()
    _norm, skipped = dp.normalize(plan)
    return dp.left_out(skipped) if skipped else ""
