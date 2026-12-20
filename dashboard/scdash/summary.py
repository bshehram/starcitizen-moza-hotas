"""The compact record of one session: what `timeline` prints at the end, and what stage 2 writes
to data/sessions/ when a session ends.

It holds no player's name: not the user's handle, not other players'. The handle and
player id live in `State.me`, which this never touches; and every other player's name the
session saw (killers, ship channel owners, actors) is replaced in every text by "another
player", so a contract title or an objective cannot carry one either.

Three fields say less than they seem to (T179's check of two summaries against their logs, T183):

- `start_local` is the launch time the game writes into the log's backup name (its first line,
  `BackupNameAttachment`, the same text as the backup file's name: "02 Dec 26 (08 00 50)"), in
  local time as text. It is not `start` in local time: `start` is the first line's own time, 7 s
  and 8 s later in the two sessions of 2026-12-02 [seen].
- `profile_loaded` is the profile file named by a `... MOZA.xml loaded. Enjoy!` line, or null
  when the session has no such line. Null means no load line was seen, not that no profile was
  loaded: on 2026-11-28 the game's saved profile shows MOZA.xml loaded in the 12:28 PM or the
  1:25 PM session, and neither log has the line (root CLAUDE.md §10.3) [seen].
- A `trade` row's `scu` is unverified unless `scu_verified` is true: a commodity sale's line
  prints a bare `quantity[8]` with no unit [seen], read as SCU as other tools read it [ref:
  SC-Game-log-Parser]. The evidence points both ways: the box data beside it fitted that reading
  in neither sale looked at, 2026-11-26 and 2026-12-02 [seen], while the price of 2026-12-02
  fits it, 75,942 aUEC for 8 being 9,493 a SCU [seen] against 10,000 for Agricium at that
  terminal [ref: UEX, its row of 2026-11-27] (STATE.md, "What is unverified"). `scu_verified` is
  true only for a quantity the line gives in cSCU (a purchase's), false on other commodity rows
  (an explicit "SCU" included), and null on a row that is not a commodity's. The feed line and
  the Selling view's line of such a sale give the number as logged: "Sold Agricium (8 as logged)
  for 75,942 aUEC" (`State._on_commodity_sell`, `views.selling_view`).
"""
from . import hold as holdlib
from .words import iso

SPEND = ("buy", "commodity_buy", "rental")
EARN = ("sell", "commodity_sell")


def build_summary(state, complete=False, last_line_t=None):
    """`complete`: the log is known to be finished (a backup, or a new session has begun in the
    same file). A finished log with no quit line ended in a crash or a kill, at its last line
    (`last_line_t`, the time of the last timed line, which can be later than the last event); an
    unfinished one is still running as far as the log can tell."""
    s = state.session
    n = state.names
    if s["ended"]:
        end_t = s["ended"]["t"]
    else:
        known = [t for t in (s["last_t"], last_line_t) if t is not None]
        end_t = max(known) if known else None
    if s["ended"]:
        ended = {"how": "quit", "t": iso(s["ended"]["t"]), "reason": s["ended"]["reason"]}
    elif complete:
        ended = {"how": "no quit line (crash or kill)", "t": iso(end_t), "reason": None}
    else:
        ended = {"how": "running", "t": None, "reason": None}
    in_game = s["in_game_s"]
    if s["in_game_since"] is not None and end_t is not None:       # still in the world at the end
        in_game += max(0.0, end_t - s["in_game_since"])

    def place(code):
        # a parked ship's marker is named for its ship, never by its id (T215, State.place_word)
        return {"code": code, "name": state.place_word(code), "place": n.place(code)}

    trade = []
    spent = earned = 0.0
    for r in state.trade:
        ok = r["result"] in (None, "Success")
        shop = state.shop_info(r)
        trade.append({"t": iso(r["t"]), "kind": r["kind"], "shop": r["shop"], "item": r["item"],
                      "price": r["price"], "quantity": r["quantity"], "result": r["result"],
                      "commodity": r.get("commodity"), "scu": r.get("scu"),
                      # true only for a quantity the line gives in cSCU (a purchase's); false on
                      # any other commodity row (a sale's bare number, read as SCU, not proven, and
                      # an explicit "SCU" too); null on a row that is not a commodity's (T183, T186)
                      "scu_verified": r.get("scu_verified"),
                      "shop_name": shop["name"], "shop_kind": shop["kind"], "place": shop["place"]})
        if ok and r["price"] is not None:
            if r["kind"] in SPEND:
                spent += r["price"]
            elif r["kind"] in EARN:
                earned += r["price"]

    ships = []
    for vid, v in state.vehicles.items():
        last = v.get("last")
        ships.append({"vehicle_id": vid, "name": v["name"], "class": v["class"],
                      "retrieved": iso(v["retrieved"]), "hangar": v["hangar"], "status": v["status"],
                      # stage FW4 (ruling U9): the user's own, and the last event
                      # that named it, its place worded
                      "own": bool(v.get("own")),
                      "last": {"event": last["event"], "t": iso(last["t"]),
                               "place": place(last["at"]) if last["at"] else None} if last else None})

    def objective_counts(c):
        objs = c["objectives"]
        return {"done": sum(1 for o in objs if o["state"] == "complete"),
                "open": sum(1 for o in objs if o["state"] == "active"),
                "failed": sum(1 for o in objs if o["state"] == "failed")}

    b = state.bought
    bought = dict(b, t=iso(b["t"]), at=place(b["at"]) if b["at"] else None) if b else None
    # plan T964 H-L1: the lots open at the end, the sales no lot of this session took, the ships lost (no ids);
    # `lost` and the rows' kiosk keys come from stage SW2a (`getattr`: a state without them gives none)
    hold = holdlib.summary_block(state.trade, getattr(state, "lost", None), state.vehicles,
                                 lambda lot: state.shop_info(lot)["place_name"])

    return state.scrub({
        "schema": 1,
        "session": s["id"],
        "build": s["build"],
        "version": s["version"],
        "start": iso(s["start"]),
        "start_local": s["local"],
        "end": iso(end_t),
        "duration_s": round(end_t - s["start"], 1) if (end_t is not None and s["start"] is not None) else None,
        "in_game_s": round(in_game, 1),
        "world_entries": s["spawns"],
        "ended": ended,
        "preflight": {"ok": state.preflight["ok"], "text": state.preflight["text"],
                      "order": state.preflight.get("order"), "missing": list(state.preflight.get("missing") or []),
                      "joysticks": [j["name"] for j in state.joysticks],
                      # T207, review T210 N4: the check off reads so here too (the key only then)
                      **({"off": True} if state.preflight.get("off") is True else {})},
        "profile_loaded": state.profile["name"] if state.profile else None,
        # how many servers were joined: their shard names stay in the private form (state.py)
        "servers": len(state.server["shards"]),
        "left_server": [{"t": iso(x["t"]), "what": x["what"], "cause": x["cause"],
                         "reason": x["reason"]} for x in state.left_server],
        "places": [dict(place(p["code"]), t=iso(p["t"]), how=p["how"]) for p in state.places],
        "ships": ships,
        "jumps": [{"t": iso(j["selected"]), "target": place(j["target"]), "from": j["start"],
                   "fuel": j["fuel"], "arrived": iso(j["arrived"]), "closed_by": j["closed_by"]}
                  for j in state.jumps],
        "contracts": [{"mission_id": c["mission_id"], "title": c["title"], "status": c["status"],
                       "accepted": iso(c["accepted"]), "ended": iso(c["ended"]),
                       "end_reason": c["end_reason"], "internal": c["internal"], "giver": c["giver"],
                       "objective": c["objective"],
                       # stage 3: from reference/contracts.json, and the pay when the log printed it
                       "kind": c["kind"], "view": c["view"], "setting": c["setting"],
                       "giver_name": c["giver_name"], "lookup": c["lookup"], "reward": c["reward"],
                       # stage FW4: the objectives by state (a withdrawn one in
                       # none), the pushes' distinct ids, and when it was last worked
                       "objectives": objective_counts(c), "pushes": dict(c["pushes"]),
                       "worked": iso(c["worked_t"])}
                      for c in state.contracts.values()],
        # stage FW4: push state words the state does not know, pushes for a mission not held,
        # and the open commodity buy at the session's end (its place worded), or null
        "unknown_states": dict(state.unknown_states),
        "pushes_unheld": s.get("pushes_unheld", 0),
        "bought": bought,
        "hold": hold,
        "unmapped_contracts": state.unmapped_contracts(),
        # The session's tally: your kills are read from the killer's id on the
        # destroyed line [unverified: no kill by the user is in the project's record yet].
        "tally": dict(state.tally, kills_verified=False),
        "law": [{"t": iso(x["t"]), "kind": x["kind"], "text": x["text"]} for x in state.law],
        "rewards": [{"t": iso(x["t"]), "amount": x["amount"]} for x in state.rewards],
        "notices": [{"t": iso(x["t"]), "kind": x["kind"], "text": x["text"]} for x in state.notable],
        "hangar_waits": [{"joined": iso(w["joined"]), "ready": iso(w["ready"]), "estimate_s": w["wait_s"],
                          "ended": w.get("ended")} for w in state.hangar["waits"]],
        "refinery": [{"t": iso(r["t"]), "count": r["count"], "station": r["station"]} for r in state.refinery],
        "blueprints": [{"t": iso(b["t"]), "name": b["name"]} for b in state.blueprints],
        "trade": trade,
        "trade_totals": {"spent": round(spent, 2), "earned": round(earned, 2),
                         "rewards": round(sum(x["amount"] for x in state.rewards), 2)},
        "deaths": [{"t": iso(d["t"]), "respawn": iso(d["respawn"]), "cause": d["cause"],
                    "items_lost": d["items_lost"]} for d in state.deaths],
        "recoveries": [{"t": iso(r["t"]), "up": iso(r["up"]), "cause": r["cause"],
                        "items_lost": r["items_lost"], "treated": iso(r.get("treated"))}
                       for r in state.recoveries],
        "ships_lost": [{"t": iso(x["t"]), "vehicle_id": x["vehicle_id"], "class": x["class"],
                        "reason": x["reason"], "credited_other": x["credited_other"]} for x in state.ships_lost],
        "health_at_end": state.health["status"],
        "screenshots": len(state.screenshots),
        "unreadable": s["unreadable"],
        # notices of a family that can name a player, in a shape the parser does not read
        "withheld": s.get("withheld", 0),
        # the same, tip-shaped ("Topic: a long sentence"): never shown, as every tip
        "withheld_tips": s.get("withheld_tips", 0),
        "unmapped": state.unmapped(),
    })
