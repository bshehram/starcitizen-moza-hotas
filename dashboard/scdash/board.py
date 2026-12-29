"""Stage 3's one entry point for the service: everything the page needs beyond today's state.

    payload = board.build(reader.state, plans, user_block, now, game_running, readouts=model)

- `state`: the LogReader's State.
- `plan`: a plan.PlanStore (its `.plan`, `.notice` and `.judged` are used), a plan dict as
  plan.normalize() returns it, or None (judged, with no notice).
- `user`: the `user` block of data/state.json (quick timers, a view picked by hand, the dismissed
  boxes' keys); read with plan.clean_user(), so anything malformed in it is ignored.
- `now`: seconds since the epoch, from the service's clock (the replay clock in a replay).
- `game_running`: whether the game process is running (the service knows; the log alone does
  not, since a crash leaves no line).
- `readouts`: the telemetry stream's model (`readouts.Readouts.sample()`), or None when the
  stream is off or silent. It sits beside the state, never in it: it gives the payload its
  `readouts` block, the seat for the view rules and the strip, and Combat's countermeasures.
  `pick()` must be given the same model as `build()`, or a pick is made in one context and
  dropped at the next build. Its lit `warnings` are alerts (stage EA, `alerts.stream_alerts`), so
  `held_keys()` must be given the same model too.
- `stream_alerts`: the config's `alerts.stream` (True by default): False leaves the model's warnings
  out of `alerts`, `alerts_dismissed` and the held keys.
- `hints`: what the service works out beside the build and hands in (PLAN T277 §4.4):
  `{"last_seen": the place suggestion or None, "catalog_rev": the catalog's rev or None}` (stages PR
  and P2 fill them). Passed through to the payload's `picks` block; part of the service's rebuild
  signature, so a changed hint reaches the next message.
- `rig`: stage M2's operator mode from the rig's own presses (`operatormode.Tracker`'s model,
  `{"operator", "laser"}`), or None when the rig's buttons are not read. Put in the views' context
  as `ctx.rig` (stage M3 draws it) and handed to the view rules (rule `operator`, stage FW6), with
  the pin read from `user` (`rules.pinned`). `pick()` takes the same model and user block.
- `hints["ledger"]` (stage FW5's hint) and `hints["caught_up"]` also go on the views' context, as
  `ctx.ledger` (the hint when it is an object, else None) and `ctx.caught_up` (True only when the
  hint is True), for the contract tracker's model (stage TR1).
- `hints["last"]` (plan T539 §5.8): the closing state's few figures (`closing.glance`'s dict) or
  None, as the service's `_last_turn` keeps it; on the views' context as `ctx.last` (the hint when it
  is an object, else None). `views.last_known` words it into the payload's top-level `last` and the
  idle model's `last_known`; the payload that failed to build has `last` None.

A pure function of those: the same inputs give the same payload. It reads no clock and no
file except the reference tables (loaded once). The payload changes with `now` only at
the moments `next_change_ms` names (an alert expiring, a timer coming due), so the service
rebuilds it when the state changed or when that moment has passed, and not every second.

- `hints["daylight"]` (plan T1108): what was seen of day and night, as the service judged it
  (`daylight.judge`), and whether the page may ask; the payload's `daylight` block is made with it, and
  with None as the clock stands with nothing seen. On the views' context as `ctx.daylight` (the hint when
  it is an object, else None), for the Daylight section's model (plan T1144).

Plan DX (§5.3): an alert whose key the user dismissed is left out of `alerts` before the cut to six,
and listed as {"kind", "level"} in `alerts_dismissed` (the session recording keeps it); the `plan`
block says the note's key (`notice_key`), whether the page draws it (`notice_shown`), and whether
the user block holds a dismissed note key that is no longer this note's (`notice_dropped`: the
service then forgets it). `held_keys` gives the keys of every box that holds now, for the dismiss
route.

Its keys are described in dashboard/STATE.md. Every text in it has gone through the state's
scrubber: other players' names read "another player", the user's handle "you", and no control
or bidi character survives.
"""
from . import alerts as alertlib
from . import daylight
from . import dismiss
from . import guildjobs
from . import picks as pickslib
from . import rules
from . import views
from . import keys as keyslib
import math

from .plan import PlanStore, clean_user, current_run, page_notice, quick_timer
from .words import iso, next_midnight

SCHEMA = 1


MAX_TEXT = 300            # every text in the payload, whatever the log or the plan said


MIN_NOW, MAX_NOW = 31536000.0, 4102444800.0      # 1971 to 2099: a time every date function can word


def build(state, plan=None, user=None, now=None, game_running=True, tz=None, readouts=None, rig=None, hints=None,
          keys=None, stream_alerts=True):
    if now is None:
        raise ValueError("build() needs `now`: the state never reads the clock")
    plan_obj, notice, judged = _plan_parts(plan)
    problems = []
    if not (isinstance(now, (int, float)) and math.isfinite(now) and MIN_NOW <= now <= MAX_NOW):
        # A clock no date can show (not finite, before 1971, past 2099): the last event's time
        # stands in, so the page still gets a payload, and the service logs the problem.
        problems.append("now: not a usable time")
        now = state.session["last_t"] or MIN_NOW
    try:
        payload = _build(state, plan_obj, notice, user, now, game_running, tz, problems, readouts, rig, hints,
                         judged=judged, keys=keys, stream_alerts=stream_alerts)
    except Exception as e:                         # noqa: BLE001 - the page gets something, always
        payload = {"schema": SCHEMA,
                   "view": {"name": "now", "rule": "error", "why": "The payload could not be built",
                            "context": "error", "auto": "now", "mode": "flight", "picked": False,
                            "pick_dropped": False},
                   "model": {"view": "now", "unavailable": True}, "strip": None, "alerts": [], "timers": [],
                   "plan": {"loaded": plan_obj is not None, "notice": notice, "updated": None,
                            "updated_text": None, "run": None, "run_kind": None},
                   "unmapped_contracts": [], "next_change_ms": None, "readouts": None,
                   "picks": pickslib.empty_block(), "last": None, "daylight": None, "guild": None,
                   "hands": keyslib.hands_none(),       # stage K4: never null
                   "problems": problems + ["build: %s" % e.__class__.__name__]}
    return _clip(state.scrub(payload))


def _plan_parts(plan):
    """(plan dict or None, notice or None, judged): a PlanStore's (its notice as the page gets it,
    `plan.page_notice`), or a plan given as a dict or None (no notice, and judged: nothing waits on a look)."""
    if isinstance(plan, PlanStore):
        return plan.plan, page_notice(plan.notice), plan.judged
    return plan, None, True


def notice_key(notice):
    """The plan note's key (plan DX §5.1), from the notice's text as the store holds it (before the
    payload's scrub and clip); None with no notice."""
    return dismiss.key("n", "plan", notice) if isinstance(notice, str) and notice else None


def held_keys(state, plan, now, game_running, tz=None, readouts=None, stream_alerts=True):
    """The set of the keys of every box that holds now (plan DX §5.3, the dismiss route's "is this a
    box now"): every alert's, before the cut and whatever is dismissed, and the plan note's. Pure;
    an alert build that raises gives the note's key alone. `readouts` and `stream_alerts` as `build()`
    was given them (stage EA), or a lit warning's box cannot be dismissed."""
    out = set()
    try:
        out.update(alertlib.alert_keys(state, now, game_running, tz, readouts=readouts, stream=stream_alerts))
    except Exception:                              # noqa: BLE001 - as _build's own guard
        pass
    k = notice_key(_plan_parts(plan)[1])
    if k is not None:
        out.add(k)
    return out


def _clip(x):
    if isinstance(x, str):
        return x if len(x) <= MAX_TEXT else x[:MAX_TEXT - 1] + "…"
    if isinstance(x, dict):
        return {k: _clip(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clip(v) for v in x]
    return x


def _build(state, plan_obj, notice, user, now, game_running, tz, problems, readouts, rig=None, hints=None,
           judged=True, keys=None, stream_alerts=True):
    u = clean_user(user)
    gone = frozenset(u["dismissed"])               # plan DX §5.3: the keys the user dismissed
    # Plan T943 TD3: the trade desk's hint (TD2's `hints["trade"]`), for rule `trade_pin` and the views.
    trade = hints.get("trade") if isinstance(hints, dict) else None
    trade = trade if isinstance(trade, dict) else None
    view, facts = rules.choose(state, plan_obj, u["view"], game_running, readouts, tz,   # PLAN T277 NP-R50: `why` in the build's zone
                               rig=rig, pin=rules.pinned(u["picks"]),   # stage FW6: as pick() gives them
                               trade=trade)          # plan T943 R-N6; pick() needs none (Now's key)
    # One part that fails must not blank the page: it is left empty and named in `problems`
    # (the service logs them). The view rules above have no such guard: they are the page.
    timers, t_next = _guarded(problems, "timers", lambda: alertlib.build_timers(state, plan_obj, u, now, tz), ([], None))
    alerts, a_next, a_gone = _guarded(
        problems, "alerts",
        lambda: alertlib.build_alerts(state, now, game_running, tz, dismissed=gone, readouts=readouts,
                                      stream=stream_alerts)
        + (alertlib.dismissed_now(state, now, game_running, tz, dismissed=gone, readouts=readouts,
                                  stream=stream_alerts),), ([], None, []))
    ctx = views.Ctx(state, plan_obj, facts, now, tz, timers)
    ctx.rig = rig                                  # stage M2: the operator mode, for the views (stage M3)
    ctx.trade = trade                              # plan T943 TD3: Cargo's `desk` and `run`, Travel's `run_there`
    dl = hints.get("daylight") if isinstance(hints, dict) else None
    ctx.daylight = dl if isinstance(dl, dict) else None      # plan T1144: the day and night clocks, for the Daylight section
    ctx.stats_limits = hints.get("stats_limits") if isinstance(hints, dict) else None    # plan T1049 7.3: the Game page's marks
    # PLAN T277 §4.5: the picks block, in its own guard, before the model (the views read it as ctx.picks).
    ctx.picks = _guarded(problems, "picks", lambda: pickslib.block(ctx, u["picks"], hints), pickslib.empty_block())
    # Stage TR1 (ruling U72): the ledger hint and whether the log is caught up, for the
    # contract tracker's model (`views.contracts_view`). The hint is None before the service's first walk.
    led = hints.get("ledger") if isinstance(hints, dict) else None
    ctx.ledger = led if isinstance(led, dict) else None
    ctx.caught_up = isinstance(hints, dict) and hints.get("caught_up") is True
    # Plan T539 §5.8: the closing state's hint, for the payload's `last` and the idle model's `last_known`.
    lk = hints.get("last") if isinstance(hints, dict) else None
    ctx.last = lk if isinstance(lk, dict) else None
    # T630: the Xbox controller's reading (`gamepad.Reader`), for the Preflight view's row; None: no row.
    gp = hints.get("gamepad") if isinstance(hints, dict) else None
    ctx.gamepad = gp if isinstance(gp, dict) else None
    # Stage K4 (plan T781 §4.6, §4.7): the list's snapshot and its KY-M6 word, then the hands block, in a
    # guard of its own, before the model: a view's `controls` is null while the hands are off the rig.
    ctx.keys = keys if isinstance(keys, dict) else None
    ctx.hands = _guarded(problems, "hands", lambda: views.hands(ctx, view["name"]), keyslib.hands_none())
    model = _guarded(problems, "model", lambda: views.model(ctx, view["name"], view),
                     {"view": view["name"], "unavailable": True})
    last = _guarded(problems, "last", lambda: views.last_known(ctx), None)
    strip = _guarded(problems, "strip", lambda: views.strip(ctx, view["name"]), None)
    ro = _guarded(problems, "readouts", lambda: views.readouts(ctx), None)
    # Plan T1108: day and night on a planet's ground; a fault in it costs its block alone (R11).
    day, day_ms = _guarded(problems, "daylight", lambda: daylight.block(
        ctx, ctx.daylight,
        lambda c: (views._contract_id(c), views._contract_title(c))), (None, None))
    # Plan T1127: the Mercenary Guild jobs' strategy, for the jobs held and at a guild hall; a fault costs it alone (R9).
    guild, guild_ms = _guarded(problems, "guild", lambda: guildjobs.block(
        ctx, ctx.daylight,
        lambda c: (views._contract_id(c), views._contract_title(c)), views.current_objective), (None, None))
    run = current_run(plan_obj)
    # Every worded time switches from "10:24 PM" to "Nov 26, 10:24 PM" at local midnight, so the
    # payload changes then too (stage 3 review).
    nxt = [t for t in (t_next, a_next, next_midnight(now, tz), day_ms and day_ms / 1000.0,
                       guild_ms and guild_ms / 1000.0) if t is not None]
    since = ctx.hands.get("since_s") if ctx.hands.get("context") == "tool" else None
    if isinstance(since, int):                     # stage K4: a held tool stops counting after HELD_MAX_S
        nxt.append(now + max(1.0, keyslib.HELD_MAX_S - since + 1))
    updated = (plan_obj or {}).get("updated_t")
    nkey = notice_key(notice)
    # Plan DX §5.5: a stored note key that is not this note's is forgotten by the service, but only
    # once the store's last look judged the file (a look that could not read it forgets nothing).
    dropped = bool(judged) and any(k.startswith("n") and k != nkey for k in u["dismissed"])
    payload = {
        "schema": SCHEMA,
        "view": view,
        "model": model,
        "strip": strip,
        "alerts": alerts,
        "alerts_dismissed": a_gone,
        "timers": timers,
        "plan": {"loaded": plan_obj is not None, "notice": notice,
                 "notice_key": nkey, "notice_shown": nkey is not None and nkey not in gone,
                 "notice_dropped": dropped,
                 "updated": iso(updated), "updated_text": ctx.when(updated) if updated else None,
                 "run": run["name"] if run else None, "run_kind": run["kind"] if run else None},
        "unmapped_contracts": state.unmapped_contracts(),
        "next_change_ms": int(round(min(nxt) * 1000)) if nxt else None,
        "readouts": ro,
        "picks": ctx.picks,
        "last": last,
        "daylight": day,
        "guild": guild,
        "hands": ctx.hands,                          # stage K4: the service sends it at the message's top level
        "problems": problems,
    }
    return payload


def _guarded(problems, what, make, fallback):
    try:
        return make()
    except Exception as e:                         # noqa: BLE001 - a bug in one part, not the page
        problems.append("%s: %s" % (what, e.__class__.__name__))
        return fallback


def pick(state, plan, view, game_running=True, now=None, readouts=None, rig=None, user=None):
    """What to save in the user block as `view` when the user picks a view by hand. It stays
    picked until the context changes (rules.choose); "reference" stays until "live" is picked.
    None for "live" (save None: the rules choose again) and for a name that is not a view.
    `readouts`: the same model the next `build()` gets; `rig` too (rule `operator` reads it, stage
    FW6); `user` too, the user block with its pin (ruling U12; the rules read the pin, FW6)."""
    plan_obj = plan.plan if isinstance(plan, PlanStore) else plan
    return rules.pick(state, plan_obj, view, game_running, at=iso(now) if now is not None else None,
                      readouts=readouts, rig=rig, pin=rules.pinned(clean_user(user)["picks"]))   # stage FW6: as build gives them


def add_quick_timer(user, label, minutes, now):
    """The user block with one more quick timer (the oldest dropped past the cap), or None when
    the label or the length is not acceptable. The service saves the result."""
    from .plan import MAX_QUICK
    out = dict(user) if isinstance(user, dict) else {}
    timers = [x for x in (out.get("timers") or []) if isinstance(x, dict)] if isinstance(out.get("timers"), list) else []
    t = quick_timer(label, minutes, now, taken={x.get("id") for x in timers if isinstance(x.get("id"), str)})
    if t is None:
        return None
    timers.append(t)
    out["timers"] = timers[-MAX_QUICK:]
    return out


def remove_quick_timer(user, timer_id):
    """The user block without the quick timer of that id ('quick:<id>' or '<id>')."""
    out = dict(user) if isinstance(user, dict) else {}
    tid = timer_id[6:] if isinstance(timer_id, str) and timer_id.startswith("quick:") else timer_id
    out["timers"] = [x for x in (out.get("timers") or []) if isinstance(x, dict) and x.get("id") != tid] \
        if isinstance(out.get("timers"), list) else []
    return out
