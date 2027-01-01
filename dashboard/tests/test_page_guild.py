"""The guild jobs on the page (plan T1127, stage P): the job's panel, the board's list, the highlights.

Every scene's message is real: invented log lines through the real parser, state and board (test_guildjobs' `Log`, stage S's
samples), with the real `reference/guild_jobs.json`, in which the three jobs whose prizes are owned stand as they were flown
(`test_guildjobs.flown`, T1256), for they are the two-site and the two-step jobs; the scenes "s-..." and "x-..." have the table as it
is (REAL), and so has GET /api/guild, the test service's own answer. Only the game's readings
(`free`) are the page tests' invented ones. The page and its hook are test_page_daylight's.

With GUILD_CAPTURES=<folder> the design's pictures are written there by its names (data/design/guild-jobs/captures), with
`measured.jsonl`.
"""
import copy
import json
import os
import re
import time
import unittest
import unittest.mock
from pathlib import Path

import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_guildjobs as G
import test_page_band_fields as BF
import test_page_daylight as D
import test_page_free as F
import test_views_tracker as TVT
import test_daylight as td
from scdash import board, guildjobs, refdata

REAL = refdata.RefData()
REF = G.ref_of(G.flown(refdata._load(REAL.folder / "guild_jobs.json")))
TABLE = REF.guild_jobs()
W9 = "Covalex Center W9IG05"
IDS = ["c000000%d-0000-4000-8000-000000000001" % i for i in range(1, 9)]
CRASH, CHASE, STRIKE, CLEAR, FERRET = ("CB_MG_R_Eckhart_MultiKillHVT_M", "CB_MG_G_Eckhart_Locate-KillHVT_H", "CB_MG_G_Hockrow_Sabotage_Generators_Single_H",
                                       "CB_MG_R_Eckhart_LocateMultiChain-KillHVT_Multi_M", "CB_MG_G_Eckhart_Locate-KillHVT_Locked_H")
DEMOLITION = "CB_MG_L_Hockrow_Sabotage_Generators_Single_E"
STOP, UNKNOWN = "CB_MG_R_Eckhart_KillHVT_M", "CB_MG_L_Invented_Evict_E"
SHINER, GLORY, BITER, LIVESEY = "shiner-s-depot", "moraine-stash-of-glory-viii", "biter-s-quarters", "liberated-stronghold-livesey"
GORING, KILLJOY, DAGGER, SPINE = "liberated-fort-goring", "killjoy-habs", "dagger-s-edge-habs", "spinebreak-farm"
PRIVATE = "Entering Private Property"


JOB = {j["id"]: j for j in TABLE["jobs"]}
BOARD = [j["name"] for j in TABLE["jobs"] if j["take"] == "yes"]        # in the order to look at them


def name(place):
    return TABLE["sites"].get(place) and td.SITES.by_place[place].name


class Log(G.Log):
    def __init__(self, ref=REF):
        super().__init__(ref=ref)

    def job(self, t, i, record, title, *places, done=()):
        """A guild job taken: its markers and an objective a site; `done`: their numbers, reached."""
        self.take(t, IDS[i], record, title, *places)
        for k, p in enumerate(places):
            text = "Go to " + (name(p) if isinstance(p, str) else "the marked place")
            self.notice(t + 1 + k, "New Objective: " + text, IDS[i], "o%d" % k)
        for k in done:
            self.done(t + 10 + k, IDS[i], "Go to " + name(places[k]), "o%d" % k)
        return self

    def edge(self, t, word="Entering"):
        super().edge(t, word)
        return self


def two_steps(phase=None):
    """Chase Down: the terminal at a small site done, the second site named; `phase`: the id of the phase the computer starts, and the target is there."""
    log = Log().job(20, 0, CHASE, "Chase Down Mara Voss", BITER, done=[0])
    log.notice(40, "New Objective: Locate Computer to Get Intel", IDS[0], "o5")
    log.done(41, IDS[0], "Locate Computer to Get Intel", "o5")
    push = "[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - objective_id %s - state MISSION_OBJECTIVE_STATE_INPROGRESS - created 1 - flags=Hidden|HiddenInUI|%s| [Team_X]"
    if phase:
        log.line(42.9, push % (IDS[0], phase, "SilentUpdates|OverallPhase"))
    log.mark(42.9 if phase else 42, IDS[0], CHASE, LIVESEY, "o6")
    log.notice(43, "New Objective: Go to " + name(LIVESEY), IDS[0], "o6")
    if phase:
        log.line(44, push % (IDS[0], "k1", "ShowInLog"))
    return log


def lost(reached=False, log=None):
    """T1138, Clear the Board: the computer found, a target named by it and never made; `reached`: his site too."""
    log = (log or Log()).job(20, 0, CLEAR, "Clear the Board", BITER, done=[0])
    log.notice(40, "New Objective: Use Computer to Get Intel", IDS[0], "o5")
    log.done(41, IDS[0], "Use Computer to Get Intel", "o5")
    log.line(42, "[Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - objective_id phase_1 - state "
                 "MISSION_OBJECTIVE_STATE_INPROGRESS - created 1 - flags=Hidden|HiddenInUI|SilentUpdates|OverallPhase| [Team_X]" % IDS[0])
    log.mark(42, IDS[0], CLEAR, SHINER, "o6")
    log.notice(42, "New Objective: Rashad Arrieta Located at " + name(SHINER), IDS[0], "o6")
    if reached:
        log.done(100, IDS[0], "Rashad Arrieta Located at " + name(SHINER), "o6")
    return log


def at_hall(log, code=td.W9_CODE):
    log.on_foot_at(100, code)
    return log


# scene: (the log, the time of the message in it, the view)
SCENES = {
    "a-one": (lambda: Log().job(20, 0, CHASE, "Chase Down Mara Voss", BITER), 200, "combat"),
    "b": (lambda: Log().job(20, 0, CRASH, "Crash the Party", SHINER, GLORY, done=[0]).edge(200), 200, "combat"),
    "b-none": (lambda: Log().job(20, 0, CHASE, "Chase Down Mara Voss", DAGGER).edge(200), 212, "combat"),
    "c-two": (lambda: Log().job(20, 0, CRASH, "Crash the Party", SHINER, GLORY), 200, "combat"),
    "d-m8": (two_steps, 200, "combat"),
    "d-ship": (lambda: two_steps("phase_a17dc94b-1111-4222-8333-444455556666"), 200, "combat"),
    "d-foot": (lambda: two_steps("phase_245bbb0e-1111-4222-8333-444455556666"), 200, "combat"),
    "e-leavejob": (lambda: Log().job(20, 0, FERRET, "Ferret Out Mara Voss", GORING), 200, "combat"),
    "g-camp": (lambda: Log().job(20, 0, CHASE, "Chase Down Mara Voss", td.off(BITER, 3000)), 200, "combat"),
    "h-nowords": (lambda: Log().job(20, 0, UNKNOWN, "Evict Illegal Occupants", SPINE), 200, "combat"),
    "h-note": (lambda: Log().job(20, 0, STRIKE, "Generator Strike", "diablo-s-quarters"), 200, "combat"),
    "h-ground": (lambda: Log().job(20, 0, CHASE, "Chase Down Mara Voss", "liberated-habs-leonard"), 200, "combat"),
    # the last touched first: the job of the view is the newest
    "i-two": (lambda: Log().job(20, 1, STRIKE, "Generator Strike", KILLJOY).job(60, 0, CRASH, "Crash the Party", SHINER, GLORY), 200, "combat"),
    "i-three": (lambda: Log().job(20, 2, CLEAR, "Clear the Board", DAGGER).job(40, 1, STRIKE, "Generator Strike", KILLJOY).job(60, 0, CRASH, "Crash the Party", SHINER, GLORY), 200, "combat"),
    "k-held": (lambda: at_hall(Log().job(20, 0, CRASH, "Crash the Party", SHINER, GLORY)), 200, "combat"),
    "j-hall-now": (lambda: at_hall(Log()), 200, "now"),
    "j-hall-best": (lambda: at_hall(Log(), "location_ht_a_logistics_m_hubremote_001 (Covalex Complex U3QN17)"), 200, "now"),
    "j-hall-dark": (lambda: at_hall(Log(), "location_ht_a_logistics_xl_hub_002_core (Covalex Main Site J6IT41)"), 200, "now"),
    "j-hall-contracts": (lambda: at_hall(Log()), 200, "contracts"),
    "m-soft": (lost, 90, "combat"),
    "m-silent": (lost, 200, "combat"),                                # a minute after the computer: firm, and nobody flew there
    "m-firm": (lambda: lost(True), 200, "combat"),
    "m-generator": (lambda: Log().job(20, 0, STRIKE, "Generator Strike", KILLJOY, done=[0]), 200, "combat"),      # T1186
    "m-other": (lambda: lost(True).job(120, 1, CRASH, "Crash the Party", GLORY), 200, "combat"),
    # the real table (T1256): Generator Strike at a site of each of its three groups, Clear the Board's target, the jobs that are done
    "s-take": (lambda: Log(REAL).job(20, 0, STRIKE, "Generator Strike", "diablo-s-quarters"), 200, "combat"),
    "s-trees": (lambda: Log(REAL).job(20, 0, STRIKE, "Generator Strike", KILLJOY).edge(190), 200, "combat"),
    "s-give": (lambda: Log(REAL).job(20, 0, STRIKE, "Generator Strike", "bloodthirst-storage"), 200, "combat"),
    "s-target": (lambda: Log(REAL).job(20, 0, CLEAR, "Clear the Board", SHINER), 200, "combat"),
    "s-two": (lambda: Log(REAL).job(20, 1, STRIKE, "Generator Strike", KILLJOY).job(60, 0, CLEAR, "Clear the Board", BITER), 200, "combat"),
    "s-hall": (lambda: at_hall(Log(REAL), "location_ht_a_logistics_m_hubremote_001 (Covalex Complex U3QN17)"), 200, "now"),
    "x-chase": (lambda: Log(REAL).job(20, 0, CHASE, "Chase Down Mara Voss", BITER), 200, "combat"),
    "x-crash": (lambda: Log(REAL).job(20, 0, CRASH, "Crash the Party", SHINER, GLORY), 200, "combat"),
    "x-demolition": (lambda: Log(REAL).job(20, 0, DEMOLITION, "Generator Demolition Contract", BITER), 200, "combat"),
    "long": (lambda: Log().job(20, 1, CLEAR, "Clear the Board", "moraine-survey-site-of-fortitude-viii").job(60, 0, CRASH, "Crash the Party", LIVESEY, "liberated-construction-site-jeremiah"), 200, "combat"),
}


def near(x, delta):
    """A block with its times moved by `delta` ms: the log's day is a fixed one, the page's now."""
    if isinstance(x, dict):
        return {k: ([[c, ms + delta] for c, ms in v] if k == "changes" else v + delta if k in ("in_ms", "next_ms", "then_ms") and v is not None else near(v, delta)) for k, v in x.items()}
    return [near(v, delta) for v in x] if isinstance(x, list) else x


def message(log, t, view, now, game=True):
    """{view, model, guild, daylight, where}: the real board's parts for a view, at `t` in the log, moved to the ms `now`."""
    at = log.state.session["start"] + t
    got = board.build(log.state, None, None, at, game, td.PST, hints={"caught_up": True})
    assert not got["problems"], got["problems"]
    m = json.loads(json.dumps(F.VW.model(TVT.ctx_of(log.state, now=at), view, {"name": view}), default=str))
    m["controls"] = None
    m.pop("free", None)
    d = now - int(round(at * 1000))
    return {"view": view, "model": m, "guild": near(json.loads(json.dumps(got["guild"])), d), "daylight": near(json.loads(json.dumps(got["daylight"])), d), "where": got["strip"]["where"]["text"]}


def said(guild):
    """The trust line of the guild block's own clock, as the page words it."""
    t = guild["daylight"]["trust"]
    return "Not checked, up to %d min off" % t["err_min"] if t["state"] == "unchecked" else t["text"]


def from_yela(now):
    """"c-two" with the user at a shelter on Yela, by test_daylight's own table of a few planets."""
    with unittest.mock.patch.object(REF, "day_sites", return_value=td.FAR):
        log = Log().job(20, 0, CRASH, "Crash the Party", SHINER, GLORY)
        log.at(100, "Stanton2c_EMShelter_KossoBasin")
        return message(log, 200, "combat", now)


READ = r"""
(() => {
  const H = document.getElementById("view-host"), V = document.getElementById("view"), L = document.getElementById("layer"), vis = (n) => !!n && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== "hidden";
  const box = (n) => { const b = n.getBoundingClientRect(); return [Math.round(b.top * 10) / 10, Math.round(b.height * 10) / 10]; }, tx = (n) => (vis(n) ? n.textContent : null), all = (n, q) => Array.from(n.querySelectorAll(q)).filter(vis);
  const rate = (n) => { if (!vis(n) || !n.textContent) return null; const u = n.querySelector("use"); return [n.textContent, u ? u.getAttribute("href").slice(3) : null, Array.from(n.classList).filter((c) => c.startsWith("is-"))[0]]; };
  const groups = (n) => { const out = []; for (const dt of all(n, ".gj__groups > dt")) { const dd = dt.nextElementSibling, xs = all(dd, "span, p"); out.push([dt.textContent, dd.className === "gj__say" ? dd.textContent : xs.map((x) => x.textContent)]); } return out; };
  const job = (n) => ({ name: tx(n.querySelector(".gj__jn")), prize: tx(n.querySelector(".gj__prize")), what: tx(n.querySelector(".gj__what")), groups: groups(n) });
  const feet = (n) => all(n, ".gj__foot").map((x) => x.textContent);
  const out = { panel: null, hall: null, whole: null }, own = Array.from(H.children).filter((n) => !n.classList.contains("blk--free"));
  const q = (k) => { const n = H.querySelector(':scope > [data-key="' + k + '"]'); return vis(n) ? n : null; }, g = q("gj"), hall = q("gjhall"), whole = q("gjwhole"), day = q("day");
  if (g) {
    const c = g.querySelector(".gj__clk"), l = g.querySelector(".gj__light");
    out.panel = { box: box(g), cap: tx(g.querySelector(".cap")), prize: tx(g.querySelector(".gj__prize")), buttons: all(g, "button").map(tx), trust: tx(g.querySelector(".day__trust")), name: tx(g.querySelector(".gj__n")), under: tx(g.querySelector(".gj__s")),
      big: rate(g.querySelector(".gj__big")), this: tx(g.querySelector(".gj__this")), tur: tx(g.querySelector(".gj__t")), why: tx(g.querySelector(".gj__why")),
      words: all(g, ".gj__word").map((n) => [tx(n.querySelector(".gj__say1")), tx(n.querySelector(".gj__act")), n.querySelector("use").getAttribute("href").slice(3), n.classList[1]]),
      first: g.querySelector(".day__h").nextElementSibling.className.split(" ")[0], rule: tx(g.querySelector(".gj__rule")),
      plan: all(g, ".gj__steps > li:not(.is-note)").map(tx), note: tx(g.querySelector(".is-note")), light: vis(l) && l.children.length ? [l.querySelector(".dm").getAttribute("class").slice(7), l.querySelector(".day__w").textContent, l.querySelector(".day__fig b").textContent] : null,
      clk: vis(c) ? { text: c.textContent, cls: c.className, icon: c.querySelector("use").getAttribute("href").slice(3), box: box(c), on: c.querySelectorAll(".gj__cells .is-on").length, cells: c.querySelectorAll(".gj__cells i").length } : null,
      rows: all(g, ".gj__row").map((r) => [rate(r.querySelector(".gj__rate")), tx(r.querySelector(".gj__rn")), tx(r.querySelector(".gj__rt")), tx(r.querySelector(".gj__lit"))]), more: tx(g.querySelector(".day__more")) };
  }
  if (hall) out.hall = { box: box(hall), jobs: all(hall, ".gj__job").map(job), feet: feet(hall), more: tx(hall.querySelector(".day__more")), buttons: all(hall, "button").map(tx) };
  const hl = (n) => ({ box: box(n), sizes: all(n, ".gj__size").map((s) => Array.from(s.children).map(tx).concat(s.classList.contains("is-red") ? ["red", s.querySelector("use").getAttribute("href").slice(3)] : [])), lines: all(n, ".gj__open:has(.gj__sizes) .gj__steps > li").map(tx), opens: all(n, ".gj__open").map((o) => [tx(o.querySelector(".cap")), all(o, ".gj__steps > li").length]), way: all(n, ".gj__open:not(:has(.gj__sizes)) .gj__steps > li").map(tx), jobs: all(n, ".gj__job").map(job), feet: feet(n), buttons: all(n, "button").map(tx) });
  if (whole) out.whole = hl(whole);
  out.layer = L.hidden ? null : { kind: L.dataset.kind, label: L.getAttribute("aria-label"), has: L.querySelector(".gj--whole") ? hl(L.querySelector(".gj--whole")) : null, focus: L.contains(document.activeElement) ? document.activeElement.textContent : null };
  out.keys = own.filter(vis).map((n) => n.dataset.key);
  out.boxes = own.filter(vis).map((n) => [n.dataset.key].concat(box(n)));
  out.day = !!day; out.recs = all(H, ".cb-recs, .act__ref").length;
  out.head = all(H, ":scope > .gj-head button").map(tx);
  out.free = Array.from(H.querySelectorAll(":scope > .blk--free")).filter(vis).map((n) => n.querySelector(".sx__t").firstChild.data);
  out.given = H.querySelectorAll(".is-given").length;
  out.over = V.classList.contains("is-over"); out.view = [V.clientWidth, V.clientHeight];
  let small = 99;
  const cutText = [], bad = [];
  for (const n of document.querySelectorAll(".gj *")) {
    if (!vis(n) || n.closest("svg") || !Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.data.trim())) continue;
    small = Math.min(small, parseFloat(getComputedStyle(n).fontSize));
    if ((n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).overflowX !== "visible") || (getComputedStyle(n).webkitLineClamp !== "none" && n.scrollHeight > n.clientHeight + 2)) cutText.push(String(n.className || n.parentNode.className).split(" ")[0] + (n.closest("[title]") && n.closest("[title]").title.includes(n.textContent) ? "" : " NO TITLE"));
  }
  for (const v of document.querySelectorAll(".gj__v, .gj__clk, .gj .day__h, .gj__row, .gj__jh, .gj .day__now, .gj__top, .gj__word, .gj__job, .gj-head")) {
    if (!vis(v)) continue;
    const k = Array.from(v.children).filter(vis).map((n) => n.getBoundingClientRect());
    for (let i = 1; i < k.length; i++) if (k[i].left < k[i - 1].right - 1 && k[i].top < k[i - 1].bottom - 2) bad.push("over " + v.textContent.slice(0, 40));
  }
  for (const s of document.querySelectorAll(".gj")) { if (!vis(s)) continue; const r = s.getBoundingClientRect(); for (const n of s.querySelectorAll("*")) { const b = n.getBoundingClientRect(); if (vis(n) && b.width && (b.right > r.right + 1 || b.left < r.left - 1 || b.bottom > r.bottom + 1)) bad.push("past " + (n.className.baseVal || n.className)); } }
  out.small = small; out.cutText = Array.from(new Set(cutText)); out.bad = Array.from(new Set(bad));
  return out;
})()
"""
GO, WAIT, LEAVE, Q = ["By air", "ok", "is-green"], ["Wait", "warn", "is-yellow"], ["Leave", "stop", "is-red"], ["?", None, "is-q"]
HARDER, GROUND = ["By air, harder", "warn", "is-yellow"], ["On the ground", "stop", "is-red"]                       # in a row or a list
TAKE, TREES, GIVE = ["Take it", "ok", "is-green"], ["Take it, trees", "warn", "is-yellow"], ["Give back", "stop", "is-red"]      # Generator Strike's own (T1256)
BIG_HARDER, BIG_GROUND = ["By air", "warn", "is-yellow"], ["On\u00a0the ground", "stop", "is-red"]                 # the panel's: "harder" stands beside the first


class _Guild(D._Page):
    """The daylight tests' page, fed with the messages above."""

    def setUp(self):
        super().setUp()
        self.js("window.__day.guild = undefined; window.__day.whole = null; window.__day.where = %s" % json.dumps(W9))

    def tearDown(self):
        self.js("(() => { const c = document.querySelector('#layer:not([hidden]) .day__close'); if (c) c.click(); })()")
        super().tearDown()

    def make(self, scene, **kw):
        log, t, view = SCENES[scene]
        return message(log(), t, kw.pop("view", view), self.now, **kw)

    def put(self, m, seat=False, free=True, before=True, rule=None):
        """The message drawn: first the view without the guild's block, as play does, so that a reading that was there stays."""
        model = dict(copy.deepcopy(m["model"]), free=F.free_of("combat", m["view"], seat) if free and m["view"] != "contracts" else None)
        if seat:
            model.update(on_foot=False, where="Pilot seat · Origin M80")
        ro = BF.sdk() if seat else {"stale": False, "verified": False, "ship": None}
        ro["balance"] = "1,234,567"
        for guild, day in ([(None, None)] if before else []) + [(m["guild"], m["daylight"])]:
            self.js("window.__day.rule = %s; window.__day.where = %s; window.__day.guild = %s; window.__day.block = %s; window.__day.show(%s, %s, %s)"
                    % (json.dumps(rule), json.dumps(m["where"]), json.dumps(guild), json.dumps(day), json.dumps(m["view"]), json.dumps(model), json.dumps({"readouts": ro})))
        return self.js(READ)

    def scene(self, name, seat=False, change=None, **kw):
        m = self.make(name, **kw)
        if change:
            change(m)
        return self.put(m, seat)

    def sound(self, got, *cut):
        self.assertEqual((got["bad"], got["small"] >= 18, [c for c in got["cutText"] if c not in cut]), ([], True, []))


@F.NEEDS_EDGE
class ThePanel(_Guild):
    """Each state of the design, from a real message."""

    def test_one_site_to_go_to(self):
        got = self.scene("a-one")
        p = got["panel"]
        step = JOB["chase-down"]["steps"][0]
        self.assertEqual(step["kind"], "terminal")
        self.assertEqual((p["cap"], p["prize"], p["name"], p["big"], p["this"], p["tur"]), ("Job site", "Prize: " + JOB["chase-down"]["prize"], "Biter's Quarters", GO, None, "FOS-M1"))
        self.assertEqual((p["under"], p["rule"]), (td.SITES.by_place[BITER].under + " · 2 guard spots outdoors", step["rule"]))
        self.assertEqual((p["plan"], p["note"]), (step["plan"][:2], TABLE["sites"][BITER]["notes"]["terminal"]))
        self.assertEqual((p["clk"]["text"], p["clk"]["icon"], p["rows"], p["more"]), ("Turrets answer about 9 s after " + PRIVATE, "clock", [], None))
        self.assertEqual((p["buttons"], p["light"] is not None, bool(p["trust"])), (["Guild jobs", "All halls"], True, True))
        self.assertEqual((got["day"], got["recs"], got["free"]), (False, 0, ["Vitals"]), "the daylight panel and the records block give way to it")
        self.sound(got)

    def test_the_light_is_the_blocks_own(self):
        m = self.make("a-one")
        s = m["guild"]["jobs"][0]["sites"][0]
        got = self.put(m)["panel"]["light"]
        want = {"day": "Light", "dusk": "Getting dark", "dark": "Dark", "dawn": "Getting light"}[s["state"]]
        self.assertEqual((got[0], got[1]), (s["state"], want))
        self.assertAlmostEqual(int(got[2]), (s["changes"][0][1] - self.now) // 60000, delta=1)
        self.js("window.__day.go(%d)" % (s["changes"][0][1] + 1000))
        self.assertNotEqual(self.js(READ)["panel"]["light"][0], s["state"], "at the change the next state, with no message")
        m["daylight"] = None                                          # no daylight block: the light is the guild's own (T1149); its halls go
        self.js("window.__day.stop()")
        p = self.put(m)["panel"]
        self.assertEqual((p["light"][:2], p["trust"], p["buttons"]), (got[:2], said(m["guild"]), ["Guild jobs", "All halls"]))
        for clock in (None, {"key": "nyx-i", "turn_min": "148.8"}):   # an older service, or no clock: the rest stands
            m["guild"]["daylight"] = clock
            p = self.put(m)["panel"]
            self.assertEqual((p["light"], p["trust"], p["buttons"], p["big"], p["name"]), (["q", "Light", "?"], None, ["Guild jobs", "All halls"], GO, "Biter's Quarters"))

    def test_the_light_is_the_sites_own_from_another_planet(self):
        """T1149: a job on Nyx I while the user stands on Yela, whose day is 109.2 minutes, not 148.8: the sites' light by their own
        planet's clock hours on, and nothing of Yela's: not its trust, not the buttons on what they see there."""
        m = from_yela(self.now)
        self.assertEqual([(d["key"], d["turn_min"]) for d in (m["daylight"], m["guild"]["daylight"])], [("yela", 109.2), ("nyx-i", 148.8)])
        m["daylight"].update(trust=D.TRUST["checked"], ask=D.ask("sunset"))
        sites = m["guild"]["jobs"][0]["sites"]
        self.put(m)
        for minutes in (0, 60, 115, 170, 400):
            with self.subTest(minutes=minutes):
                at = self.now + minutes * 60000 + 500
                self.js("window.__day.go(%d)" % at)
                p = self.js(READ)["panel"]
                want = [td.rule({"c": [dict(map(tuple, s["changes"]))[k] for k in td.CYCLE]}, 0, at, 148.8 * 60000) for s in sites]
                left = [max(1, int((ch[0][1] - at) // 60000)) for _, ch in want]
                self.assertEqual((p["light"][0], int(p["light"][2])), (want[0][0], left[0]))
                self.assertEqual([(r[3].split(",")[0], int(re.search(r"(\d+) min", r[3]).group(1))) for r in p["rows"]],
                                 [({"day": "Light", "dusk": "Getting dark", "dark": "Dark", "dawn": "Getting light"}[want[1][0]], left[1])])
                self.assertEqual((p["trust"], p["buttons"]), (said(m["guild"]), ["Guild jobs", "All halls"]))
        self.js("window.__day.stop()")
        del m["guild"]["daylight"]                                    # with no clock of its own never by another planet's
        p = self.put(m)["panel"]
        self.assertEqual((p["light"], p["rows"][0][3], p["trust"], p["buttons"]), (["q", "Light", "?"], "Light ?", None, ["Guild jobs", "All halls"]))
        self.js("window.__day.views = [[200, { ok: true }]]; window.__day.all = []; document.querySelector('.gj .day__all').click()")
        time.sleep(0.6)
        self.assertIn("POST /api/view", self.js("window.__day.all"), "the halls from another planet")
        self.assertEqual(D.Halls.section(self, "here", "hurston"), ["Nyx I", "Guild halls25", 25])
        m = self.make("c-two")                                        # on Nyx I: the buttons are of the same planet
        m["daylight"]["ask"] = D.ask("sunset")
        self.assertEqual(self.put(m)["panel"]["buttons"], ["Guild jobs", "All halls", "Sun is down"])

    def test_two_sites_and_the_view_of_each_kind(self):
        for view in ("combat", "mission", "cargo"):
            m = self.make("c-two")
            if view != "combat":                                      # these views' own model, its contract the block's job
                m.update(view=view, model=copy.deepcopy(self.cases[view + "-foot"][1]))
                m["guild"]["jobs"][0]["contract"] = m["model"]["contract"]["id"]
            got = self.put(m)
            p = got["panel"]
            self.assertEqual((p["name"], p["big"], p["tur"], got["day"]), ("Moraine Stash of Glory-VIII", GO, "FOS-M3, M1", False), view)
            self.assertEqual([r[:3] for r in p["rows"]], [[GO, "Shiner's Depot", "FOS-M3, M1"]])
            if view == "combat":
                self.assertEqual(self.js("document.querySelector('#view-host .obj--now .obj__t').textContent"), "Go to " + p["name"], "the site of the large line leads")
            self.assertRegex(p["rows"][0][3], r"^(Light|Dark|Getting)")
            self.assertEqual(p["rule"], JOB["crash-the-party"]["steps"][0]["rule"])
            self.sound(got)

    def test_a_site_for_the_ground(self):
        got = self.scene("d-m8")
        p = got["panel"]
        self.assertEqual((p["name"], p["big"], p["this"], p["tur"]), (name(LIVESEY), BIG_GROUND, None, "3\u00a0x\u00a0FOS-M8, 2\u00a0x\u00a0M6, 2\u00a0x\u00a0M3, 2\u00a0x\u00a0M1"))
        self.assertEqual((p["rule"], p["plan"], p["note"]), (JOB["chase-down"]["steps"][1]["red"], [TABLE["drop"]], None), "no line of how to work another site")
        self.sound(got)

    def test_a_target_in_a_ship_or_on_foot(self):
        """Dec 26: what the computer's phase says of the target, in the rule's place; in a ship it is by air, whatever the site's own rating."""
        for f in (None, "P-on", "L-off", "L-on"):
            if f:
                self.frame(f)
            for scene, big, rule, plan, card in (("d-ship", BIG_HARDER, guildjobs.IN_A_SHIP, [], [False, "Go to " + name(LIVESEY), "The target is in a ship", None]),
                                                 ("d-foot", LEAVE, guildjobs.ON_FOOT, [TABLE["drop"]], [True, "Drop this job", "The target is on foot, under 3 x FOS-M8", "Go to " + name(LIVESEY)]),
                                                 ("m-silent", LEAVE, None, [], [True, "Drop this job", "Rashad Arrieta never spawned", None])):
                got = self.scene(scene)
                was = self.js("""(() => { const n = document.querySelector('#view-host [data-key="main"] .obj--now'), q = (c) => { const e = n.querySelector(c); return e && e.getClientRects().length ? e.textContent : null; };
                  return n && [n.classList.contains('obj--stop'), q('.obj__t'), q('.obj__why'), q('.obj__was')]; })()""")
                if scene == "m-silent":                           # the site's words are ATargetNeverMade's
                    self.assertEqual((was[:3], bool(was[3]), got["over"]), (card[:3], True, False), f)
                    continue
                self.assertEqual(was, card, (f, scene))
                p = got["panel"]
                with self.subTest(frame=f, scene=scene):
                    self.assertEqual((p["words"], p["name"], p["big"], p["rule"], p["plan"], p["note"], got["over"]), ([], name(LIVESEY), big, rule, plan, None, False))
                    self.sound(got)

    def test_a_job_to_leave_says_why(self):
        why = next(j["why"] for j in TABLE["jobs"] if j["id"] == "ferret-out")
        p = self.scene("e-leavejob")["panel"]
        self.assertEqual((p["big"], p["this"], p["rule"], p["plan"], p["name"]), (LEAVE, "this job", why, [], name(GORING)))
        got = self.put(dict(self.make("e-leavejob"), view="travel", model=copy.deepcopy(self.cases["travel"][1])), seat=True)
        self.assertEqual((got["panel"]["why"], got["panel"]["rows"][0][0], got["panel"]["clk"]), (why, LEAVE, None))

    def test_what_is_not_known_says_so(self):
        p = self.scene("g-camp")["panel"]                             # a camp of its own: not in the table
        self.assertEqual((p["name"][:5], p["big"], p["tur"], p["rule"], p["plan"], p["note"]), ("Near ", None, "Turrets ?", None, [], None))
        p = self.scene("h-nowords")["panel"]                          # a job the table has no words for: the turrets alone
        self.assertEqual((p["name"], p["big"], p["tur"], p["prize"], p["rule"], p["plan"]), ("Spinebreak Farm", None, "FOS-M1", None, None, []))
        p = self.scene("a-one", change=lambda m: m["guild"]["jobs"][0]["sites"][0].update(rate=None))["panel"]
        self.assertEqual((p["big"], p["tur"]), (Q, "FOS-M1"))         # turrets known, no rating: "?"
        p = self.scene("a-one", change=lambda m: m["guild"]["jobs"][0]["sites"][0].update(open=None, changes=[], state=None))["panel"]
        self.assertEqual((p["under"], p["light"][:3]), (td.SITES.by_place[BITER].under, ["q", "Light", "?"]))

    def test_a_note_is_the_last_line(self):
        p = self.scene("h-note")["panel"]
        step = next(j for j in TABLE["jobs"] if j["id"] == "generator-strike")["steps"][0]
        self.assertEqual((p["big"], p["this"], p["note"], p["plan"]), (TAKE, None, "Machine 35 m S of the marker, hidden from E to SSE. Stand 150 m SSE of it, or 400 m ENE", step["plan"][:2]))

    def test_generator_strike_in_its_own_words_and_on_foot(self):
        """T1256: whether to take the site, and no clock of the turrets, also on private property: a man on foot is nothing to them."""
        job = {j["id"]: j for j in REAL.guild_jobs()["jobs"]}["generator-strike"]
        step = job["steps"][0]
        for f in (None, "P-on", "L-off", "L-on"):
            if f:
                self.frame(f)
            for scene, big, beside, rule, plan in (("s-take", TAKE, None, step["rule"], step["plan"]), ("s-trees", TAKE[:1] + ["warn", "is-yellow"], "trees", step["rule"], step["plan"]),
                                                   ("s-give", GIVE, None, step["red"], [TABLE["drop"]])):
                with self.subTest(frame=f, scene=scene):
                    got = self.scene(scene)
                    p = got["panel"]
                    self.assertEqual((p["big"], p["this"], p["rule"], p["clk"], p["prize"]), (big, beside, rule, None, "Prize: Stoic Suppressor1"))
                    lines, want = p["plan"] + [p["note"]] * bool(p["note"]), len(plan) + (scene != "s-give")
                    if f == "P-on":                                   # a low view: on foot its lines give way to Vitals, the last first (R14)
                        self.assertEqual(lines, (plan + [p["note"]])[:len(lines)])
                        self.assertTrue(len(lines) == want or got["given"] and got["free"][:1] == ["Vitals"], (lines, got["given"], got["free"]))
                    else:
                        self.assertEqual((p["plan"], len(lines), got["given"]), (plan, want, 0), "every line of it")
                    self.assertEqual(got["over"], False)
                    self.sound(got)
        self.frame("P-off")
        p = self.scene("s-two")["panel"]                              # beside another job the site keeps its own job's word, and that job's panel its clock
        self.assertEqual((p["name"], [r[:2] for r in p["rows"]], bool(p["clk"])), ("Biter's Quarters", [[TREES, "Killjoy Habs · Generator Strike"]], True))

    def test_clear_the_boards_target(self):
        step = {j["id"]: j for j in REAL.guild_jobs()["jobs"]}["clear-the-board"]["steps"][1]
        for f in (None, "P-on", "L-off", "L-on"):
            if f:
                self.frame(f)
            got = self.scene("s-target")
            p = got["panel"]
            self.assertEqual((p["rule"], p["plan"], p["big"], bool(p["clk"]), got["over"]), (step["rule"], step["plan"], GO, True, False), f)
            self.sound(got)

    def test_the_jobs_that_are_done(self):
        """T1256: a held one says Leave and since when its prize is owned, and nothing of a flight; with two sites too."""
        for scene, why in (("x-chase", "Owned since Dec 31."), ("x-crash", "Owned since Dec 24."), ("x-demolition", "Owned since Dec 26.")):
            with self.subTest(scene=scene):
                got = self.scene(scene)
                p = got["panel"]
                self.assertEqual((p["big"], p["this"], p["rule"], p["plan"], p["note"], got["over"]), (LEAVE, "this job", why, [], None, False))
                self.assertEqual([r[0] for r in p["rows"]], [LEAVE] * (scene == "x-crash"))
                self.sound(got)

    def test_two_and_three_jobs(self):
        p = self.scene("i-two")["panel"]
        self.assertEqual([r[:3] for r in p["rows"]], [[GO, "Shiner's Depot", "FOS-M3, M1"], [TREES, "Killjoy Habs · Generator Strike", "FOS-M6, M3"]], "one machine, among trees")
        got = self.scene("i-three")
        self.assertEqual(([r[1] for r in got["panel"]["rows"]], got["panel"]["rows"][2][2]), (["Shiner's Depot", "Killjoy Habs · Generator Strike", "Dagger's Edge Habs · Clear the Board"], "No turret"))
        self.sound(got)
        got = self.scene("i-three", change=lambda m: m["guild"].update(more=2))
        self.assertEqual(got["panel"]["more"], "+ 2 more")

    def test_the_jobs_view_without_its_job_keeps_the_daylight_panel(self):
        got = self.scene("i-three", change=lambda m: m["guild"]["jobs"].pop(0))      # more than three held: the view's own may be missing
        self.assertEqual((got["panel"], got["day"]), (None, True))

    def test_in_a_jump_one_line_a_site(self):
        got = self.put(dict(self.make("i-two"), view="travel", model=copy.deepcopy(self.cases["travel"][1])), seat=True)
        p = got["panel"]
        self.assertEqual((p["cap"], p["clk"], p["big"], p["rule"], got["day"]), ("Crash the Party", None, None, None, True))
        self.assertEqual(p["rows"], [[GO, "Moraine Stash of Glory-VIII", "FOS-M3, M1", None], [GO, "Shiner's Depot", "FOS-M3, M1", None], [TREES, "Killjoy Habs · Generator Strike", "FOS-M6, M3", None]])
        self.assertLess(got["keys"].index("dest"), got["keys"].index("gj"))
        self.assertLess(got["keys"].index("gj"), got["keys"].index("day"))
        self.sound(got)


@F.NEEDS_EDGE
class ATargetNeverMade(_Guild):
    """T1138: the service's words on it are the panel's first line."""
    SOFT = ["No sign of Rashad Arrieta yet: wait before you fly", None, "warn", "is-yellow"]
    FIRM = ["Rashad Arrieta never spawned", "Drop this job. " + TABLE["drop"], "stop", "is-red"]

    def test_not_yet_sure(self):
        got = self.scene("m-soft")
        p = got["panel"]
        self.assertEqual((p["words"], p["first"], p["name"], p["big"]), ([self.SOFT], "gj__word", "Shiner's Depot", WAIT))
        self.assertEqual((p["rule"], p["plan"], got["free"][:1], got["over"]), (None, [], ["Vitals"], False), "the plan waits with him, and Vitals keeps its place")
        self.sound(got)
        m = self.make("m-soft")
        m["guild"]["jobs"][0]["missing"] = None                       # he came: the next message has no word
        self.assertEqual((self.put(m, before=False)["panel"]["words"], self.js(READ)["panel"]["first"]), ([], "gj__body"))

    def test_drop_the_job(self):
        got = self.scene("m-firm")
        p = got["panel"]
        self.assertEqual((p["words"], p["first"], p["big"], p["this"]), ([self.FIRM], "gj__word", LEAVE, "this job"))
        self.assertEqual((p["rule"], p["plan"], p["note"], got["over"]), (None, [], None, False), "nothing of how to work it")
        self.sound(got)

    def test_drop_the_job_before_the_flight(self):
        """Dec 25: two flights to a site whose target the computer named and the server never made."""
        got = self.scene("m-silent")
        p = got["panel"]
        self.assertEqual((p["words"], p["first"], p["name"], p["big"]), ([self.FIRM], "gj__word", "Shiner's Depot", LEAVE))
        self.assertEqual((p["rule"], p["plan"], p["note"], got["over"]), (None, [], None, False))
        self.sound(got)

    def test_a_generator_job(self):
        """T1186, Dec 26: at a site rated red, whose turrets he had just fought. Dropping is said once."""
        got = self.scene("m-generator")
        p = got["panel"]
        self.assertEqual((p["words"], p["first"], p["name"], p["big"]), ([["The generator never spawned"] + self.FIRM[1:]], "gj__word", "Killjoy Habs", LEAVE))
        self.assertEqual((p["rule"], p["plan"], p["note"], got["over"]), (None, [], None, False))
        self.sound(got)

    def test_in_a_jump(self):
        for scene, words in (("m-soft", self.SOFT), ("m-silent", self.FIRM), ("m-firm", self.FIRM)):
            got = self.put(dict(self.make(scene), view="travel", model=copy.deepcopy(self.cases["travel"][1])), seat=True)
            self.assertEqual((got["panel"]["words"], got["panel"]["first"], got["panel"]["cap"]), ([words], "gj__word", "Clear the Board"))
            self.sound(got)

    def test_another_job_than_the_views(self):
        got = self.scene("m-other")
        p = got["panel"]
        self.assertEqual((p["words"], p["name"], p["big"]), ([["Clear the Board: " + self.FIRM[0]] + self.FIRM[1:]], name(GLORY), GO))
        self.assertEqual([r[:2] for r in p["rows"]], [[LEAVE, "Shiner's Depot · Clear the Board"]])
        self.sound(got)

    def test_the_other_frames(self):
        for f in ("P-on", "L-off", "L-on"):
            self.frame(f)
            for scene in ("m-soft", "m-firm"):
                got = self.scene(scene)
                self.assertEqual((len(got["panel"]["words"]), got["over"], got["bad"], got["small"] >= 18), (1, False, [], True), (f, scene))

    def test_other_shapes_and_names_are_text(self):
        for x in ("x", 3, [], {}, {"level": "maybe", "say": "x"}, {"level": "firm"}, {"level": "soft", "say": 3}):
            got = self.scene("a-one", change=lambda m: m["guild"]["jobs"][0].update(missing=x))
            self.assertEqual((got["panel"]["words"], got["panel"]["big"]), ([], GO), x)
        got = self.scene("a-one", change=lambda m: m["guild"]["jobs"][0].update(missing={"level": "firm", "say": D.HOSTILE, "do": D.HOSTILE}))
        self.assertEqual((got["panel"]["words"][0][:2], self.js("window.__pwned || null")), ([D.HOSTILE] * 2, None))
        self.assertEqual([b for b in got["bad"] if b.startswith("past")], [])


@F.NEEDS_EDGE
class TheClock(_Guild):
    def at(self, sec):
        self.js("window.__day.go(%d)" % (self.now + int(sec * 1000)))
        return self.js(READ)

    def stand(self, got):
        """Where the clock and the view's blocks stand, from the view's head down (an hour with no message takes the ship band away)."""
        top = got["boxes"][0][1]
        return [round(got["panel"]["clk"]["box"][0] - top, 1), got["panel"]["clk"]["box"][1]] + [[k, round(y - top, 1), h] for k, y, h in got["boxes"]]

    def test_it_counts_by_itself_and_moves_nothing(self):
        m = self.make("b")
        self.assertEqual((m["guild"]["clock"]["fire_s"], m["guild"]["fire_s"]), (9, 9))
        still = dict(m, guild=dict(m["guild"], clock=None))
        was = self.put(still, seat=True)
        self.assertEqual((was["panel"]["clk"]["text"], was["panel"]["clk"]["cls"]), ("Turrets answer about 9 s after " + PRIVATE, "gj__clk"))
        self.put(m, seat=True, before=False)
        self.js("window.__kept = document.querySelector('.gj'); window.__btn = document.querySelector('.gj button'); window.__day.all = []")
        for sec, text, icon, cls, on in ((0, "0sOut by 9 s", "warn", "is-run", 0), (4.2, "4sOut by 9 s", "warn", "is-run", 4), (8.9, "8sOut by 9 s", "warn", "is-run", 8), (9, "9sTurrets are shooting", "stop", "is-bad", 9),
                                         (12, "12sTurrets are shooting", "stop", "is-bad", 9), (60.5, "60sTurrets are shooting", "stop", "is-bad", 9), (61, "Turrets are shooting", "stop", "is-bad", 9), (3600, "Turrets are shooting", "stop", "is-bad", 9)):
            got = self.at(sec)
            c = got["panel"]["clk"]
            self.assertEqual((c["text"], c["icon"], c["cls"], c["on"], c["cells"]), (text, icon, "gj__clk " + cls, on, 9), sec)
            self.assertEqual(self.stand(got), self.stand(was), "as tall in every state, and nothing else moves: %s s" % sec)
        self.assertEqual(self.js("[window.__kept === document.querySelector('.gj'), window.__btn === document.querySelector('.gj button'), window.__day.all.length]"), [True, True, 0], "time rebuilds nothing and asks nothing")
        self.put(still, seat=True, before=False)                      # "Leaving Private Property"
        got = self.js(READ)
        self.assertEqual((got["panel"]["clk"]["text"], self.stand(got)), (was["panel"]["clk"]["text"], self.stand(was)))
        self.assertTrue(self.js("window.__kept === document.querySelector('.gj')"), "the clock is not in the block's data")

    def test_a_new_entry_starts_it_again_and_the_seconds_are_the_messages(self):
        m = self.make("b")
        self.put(m, seat=True)
        self.assertEqual(self.at(12)["panel"]["clk"]["text"], "12sTurrets are shooting")
        again = dict(m, guild=dict(m["guild"], fire_s=5, clock=dict(m["guild"]["clock"], in_ms=self.now + 11000, fire_s=5)))
        self.put(again, seat=True, before=False)
        c = self.at(13)["panel"]["clk"]
        self.assertEqual((c["text"], c["cells"], c["on"]), ("2sOut by 5 s", 5, 2))

    def test_no_turret_and_not_known(self):
        c = self.scene("b-none", seat=True)["panel"]
        self.assertEqual((c["clk"]["text"], c["clk"]["icon"], c["clk"]["cls"], c["tur"]), ("No turret here", "ok", "gj__clk is-none", "No turret"))
        m = self.make("b")
        m["guild"]["jobs"][0]["sites"][0]["turrets"] = None
        self.put(m, seat=True)
        self.assertEqual(self.at(12)["panel"]["clk"]["text"], "12sTurrets may be shooting")
        m["guild"].update(clock=None, fire_s=None)                    # an older service: no figure of ours in its place
        self.put(m, seat=True)
        self.assertEqual(self.js(READ)["panel"]["clk"]["text"], "Turrets answer soon after " + PRIVATE)

    def test_the_recorded_job_of_dec_23(self):
        log = G.Sample("two_targets.log")
        state, at = log.at("23T20:23:45", REF), G.utc("23T20:23:45")
        got = board.build(state, None, None, at, True, td.PST)
        m = self.make("c-two")
        d = self.now - int(at * 1000)
        m.update(guild=near(got["guild"], d), daylight=near(got["daylight"], d), where=got["strip"]["where"]["text"])
        m["model"]["contract"]["id"] = got["guild"]["jobs"][0]["contract"]
        p = self.put(m, seat=True)["panel"]
        self.assertEqual((p["big"], p["tur"], p["clk"]["cls"]), (BIG_HARDER, "FOS-M3, M1", "gj__clk is-run"))      # in a forest; on private property since 12:23:40


@F.NEEDS_EDGE
class AtTheBoard(_Guild):
    def test_the_list_is_the_messages(self):
        for scene in ("j-hall-now", "j-hall-contracts"):
            m = self.make(scene)
            got = self.put(m)
            h = got["hall"]
            self.assertEqual([j["name"] for j in h["jobs"]], BOARD, scene)
            for j, want in zip(h["jobs"], m["guild"]["hall"]["jobs"]):
                rows = [[w, (x if isinstance(x, str) else ", ".join(x)) + want["why"].get(k, "")]
                        for k, w in dict({"go": "By air", "harder": "By air, harder", "ground": "On the ground", "leave": "Leave"}, **(want["words"] or {})).items() for x in (want[k],) if x]
                self.assertEqual((j["groups"], j["prize"], j["what"]), (rows, "Prize: " + want["prize"], want["what"]))
            feet = ["Leave" + ", ".join(m["guild"]["hall"]["leave"]), m["guild"]["hall"]["tip"]]
            self.assertIn(h["feet"], [feet] if scene == "j-hall-contracts" else [feet, feet[:1]], "in Now, under the hall's large name, the tip goes where it has no room")
            self.assertTrue(h["more"] is None or not set(got["keys"]) & {"site", "duo", "day", "cols"}, "the place's record, its rocks and the daylight go before a job")
            self.assertEqual((h["buttons"], got["whole"], got["over"]), (["Guild jobs"], None, False))
            self.sound(got)

    def test_the_list_of_the_real_table(self):
        """T1256: two jobs are left to take, Generator Strike first with its own words; the ones that are done are only names."""
        h = self.scene("s-hall")["hall"]
        self.assertEqual([j["name"] for j in h["jobs"]], ["Generator Strike", "Clear the Board"])
        self.assertEqual(h["jobs"][0]["groups"], [["Take it", "Diablo's Quarters, Razor's Edge Habsone machine, open ground"],
                                                  ["Take it, trees", "Slinger's Quarters, Killjoy Habs, Liberated Habs Leonardone machine; trees: the line is not sure"],
                                                  ["Give back", "Bloodthirst Storage, every Fort and Strongholdthree machines, forest; M8, 6 to 12 machines"]])
        self.assertEqual([g[0] for g in h["jobs"][1]["groups"]], ["By air", "By air, harder", "On the ground"])
        self.assertTrue(h["feet"][0].startswith("LeaveChase Down, Crash the Party, Generator Demolition Contract, Recover Data"), h["feet"])

    def test_only_at_the_hall_the_strip_names(self):
        got = self.scene("j-hall-now", change=lambda m: m.update(where="Shiner's Depot"))
        self.assertEqual((got["hall"], got["day"]), (None, True))
        self.assertEqual(self.make("j-hall-now")["where"], self.make("j-hall-now")["guild"]["hall"]["name"], "the strip and the block name it alike")

    def test_the_best_jobs_stay_and_the_rest_are_counted(self):
        for height in range(1920, 1300, -90):
            self.frame("P-off", height)
            h = self.scene("j-hall-now")["hall"]
            names = BOARD
            if h:
                n = len(h["jobs"])
                self.assertEqual(([j["name"] for j in h["jobs"]], h["more"]), (names[:n], "+ %d more" % (4 - n) if n < 4 else None), height)

    def test_with_a_job_held(self):
        got = self.scene("k-held")
        self.assertEqual((got["panel"]["name"], got["keys"].index("gjhall") - got["keys"].index("gj")), ("Moraine Stash of Glory-VIII", 1))
        self.assertNotIn("Crash the Party", [j["name"] for j in got["hall"]["jobs"]])
        self.assertGreaterEqual(len(got["hall"]["jobs"]), 1)
        self.sound(got)

    def test_the_terminal_and_landscape(self):
        for f, most in (("P-on", 3), ("L-off", 4), ("L-on", 2)):
            self.frame(f)
            got = self.scene("j-hall-now")
            self.assertGreaterEqual(len(got["hall"]["jobs"]), most, f)
            self.assertEqual((got["over"], got["bad"], got["small"] >= 18), (False, [], True), f)


@F.NEEDS_EDGE
class TheHighlights(_Guild):
    def bare(self, **kw):
        """Contracts with nothing held, on foot in space: no block of the guild's."""
        return dict(message(Log(), 200, "contracts", self.now), guild=None, daylight=None, where="Levski", **kw)

    def ready(self):
        self.assertTrue(self.page.wait("!!document.querySelector('.gj--whole .gj__job') || !!document.querySelector('.gj__again')", 10))
        return self.js(READ)

    def test_in_the_open_with_nothing_held_and_the_game_closed(self):
        for rule in (None, "no_game"):
            self.put(self.bare(), rule=rule)
            got = self.ready()
            w = got["whole"]
            table = REAL.guild_jobs()
            o = table["opening"]
            self.assertEqual((w["opens"], w["way"]), ([[table["way_in"]["title"], 4], [o["title"], 4]], table["way_in"]["lines"]), "the way in stands over the opening by air")
            self.assertEqual((w["lines"], w["sizes"]), (o["lines"], [["FOS-M" + k, o["turrets"][k]["do"], o["turrets"][k]["reach"]] + (["red", "stop"] if k == "8" else []) for k in ("1", "3", "6", "8")]))
            yes = [j for j in table["jobs"] if j["take"] == "yes"]
            self.assertEqual([j["id"] for j in yes], ["generator-strike", "clear-the-board"])
            self.assertEqual([(j["name"], j["prize"], j["what"]) for j in w["jobs"]], [(j["name"], j["prize"], j["runs"]) for j in yes])
            self.assertEqual([dict(j["groups"]).get("How") for j in w["jobs"]], [j["how"] for j in yes], "every line of it in the user's frame")
            self.assertEqual([g[0] for g in w["jobs"][0]["groups"]], ["Take it", "Take it, trees", "Give back", "How"])
            self.assertEqual(dict(w["jobs"][0]["groups"])["Take it, trees"], ", ".join(yes[0]["board"]["harder"]) + yes[0]["board"]["why"]["harder"])
            self.assertEqual(dict(w["jobs"][1]["groups"])["By air, harder"], ", ".join(yes[1]["board"]["harder"]) + yes[1]["board"]["why"]["harder"])
            self.assertEqual(dict(w["jobs"][1]["groups"])["On the ground"], yes[1]["board"]["ground"] + yes[1]["board"]["why"]["ground"])
            self.assertEqual(w["feet"], ["For standing" + table["standing"], "LeaveChase Down, Crash the Party, Generator Demolition Contract, Recover Data From Multiple Locations, Return Stolen Goods to Owner, Install Server Killer, Ferret Out",
                                         "The full guide is in SC Guide: Plans, Mercenary Guild strategy"])
            self.assertEqual((got["over"], got["layer"]), (False, None))
            self.sound(got)

    def test_with_a_contract_held_a_layer_behind_a_button(self):
        m = dict(self.make("c-two"), view="contracts")
        m["model"] = message(SCENES["c-two"][0](), 200, "contracts", self.now)["model"]
        got = self.put(m)
        self.assertEqual((got["whole"], got["head"], got["layer"]), (None, ["Guild jobs"], None))
        self.sound(got)
        for view in ("contracts", "combat"):                          # the view's head, the panel's head
            self.put(m if view == "contracts" else self.make("c-two"))
            time.sleep(0.9)
            self.js("document.querySelector('#view-host .gj__all').click()")
            got = self.ready()
            self.assertEqual((got["layer"]["kind"], got["layer"]["label"], got["layer"]["focus"], got["layer"]["has"]["buttons"], len(got["layer"]["has"]["jobs"])), ("guild", "Guild jobs", "Close", ["Close"], 2), view)
            self.assertEqual((got["bad"], got["small"] >= 18), ([], True))
            self.js("window.__in = document.querySelector('#layer .gj__job')")
            self.feed()
            self.assertTrue(self.js("window.__in === document.querySelector('#layer .gj__job')"), "a message rebuilds nothing in it")
            self.key("Escape")
            self.assertIsNone(self.js(READ)["layer"])
            self.assertEqual(self.js("document.activeElement.textContent"), "Guild jobs")

    def test_what_the_tracker_has_stays_under_it(self):
        m = self.bare()
        m["model"]["ended"] = {"rows": []}
        got = self.put(m)
        got = self.ready()
        self.assertEqual(got["keys"][:2], ["head", "gjwhole"])
        m["model"]["carried"] = {"text": "x", "rows": []}             # carried over: something may be held
        got = self.put(m)
        self.assertEqual((got["whole"], got["head"]), (None, ["Guild jobs"]))

    def ended(self, n, rule=None):
        """Contracts with nothing held, `n` contracts ended and the week's history: (what is drawn, the ended rows drawn, is the history)."""
        m = self.bare()
        row = {"title": "Eliminate Drake Holder", "giver": "Eckhart Security", "end": "Complete", "tone": "ok", "text": "4:52 PM", "pay": "12,000 aUEC"}
        m["model"].update(ended={"more": 0, "rows": [row] * n}, history={"text": "Last 7 days: 12 completed", "at_least": False, "by_giver": [], "pay": None})
        self.put(m, rule=rule)
        got = self.ready()
        rows, hist = self.js("['.trk-erow', '.trk__hist'].map((q) => Array.from(document.querySelectorAll(q)).filter((n) => n.getClientRects().length).length)")
        self.assertEqual((got["over"], got["bad"]), (False, []))
        self.assertEqual(got["head"], [] if got["whole"] else ["Guild jobs"], "in the open or behind the button")
        return got, rows, hist

    def test_in_play_the_trackers_rows_come_first(self):
        got, rows, hist = self.ended(6)
        self.assertEqual((got["whole"], rows, hist), (None, 6, 1))
        self.js("document.querySelector('.gj-head .gj__all').click()")
        self.assertEqual(len(self.ready()["layer"]["has"]["jobs"]), 2)
        self.key("Escape")
        self.assertEqual(self.ended(1)[0]["whole"], None)
        self.frame("P-off", 2300)                                     # room for all of the view's own: they stand over it, whole
        got, rows, hist = self.ended(6)
        self.assertEqual((rows, hist, len(got["whole"]["lines"]), [len(dict(j["groups"])["How"]) for j in got["whole"]["jobs"]]), (6, 1, 4, [2] * 2))
        self.frame("P-off", 2100)                                     # nearly: they are not drawn in part, nor for a row
        self.assertEqual((self.ended(1)[0]["whole"] is None, self.ended(6)[0]["whole"], self.ended(6)[1]), (False, None, 6))

    def test_with_no_game_they_come_first(self):
        got, rows, hist = self.ended(6, "no_game")
        self.assertEqual((len(got["whole"]["lines"]), [len(dict(j["groups"])["How"]) for j in got["whole"]["jobs"]]), (4, [2] * 2))
        self.assertLess(rows, 6)
        seen = []
        for height in range(2100, 1920, -30):                         # the ended rows go a row at a time, the last first
            self.frame("P-off", height)
            got, rows, hist = self.ended(6, "no_game")
            self.assertTrue(got["whole"], height)
            seen.append(rows)
        self.assertEqual((seen, any(0 < n < 6 for n in seen)), (sorted(seen, reverse=True), True))

    def test_a_region_too_short_for_them_has_the_button(self):
        for rule in (None, "no_game"):
            self.frame("P-off", 900)
            got, rows, _ = self.ended(3, rule)
            self.assertEqual((got["whole"], rows), (None, 3))
            self.put(self.bare(), rule=rule)                          # and with nothing in the tracker
            got = self.js(READ)
            self.assertEqual((got["whole"], got["head"], got["over"], "cols" in got["keys"]), (None, ["Guild jobs"], False, True))

    def test_the_button_makes_the_head_no_taller(self):
        m = dict(self.make("c-two"), view="contracts")
        m["model"] = message(SCENES["c-two"][0](), 200, "contracts", self.now)["model"]
        m["model"]["head"].update(held=12, text="12 contracts held", kinds="4 hauling, 3 bounty, 3 mercenary, 2 delivery")
        m["model"]["est_from"] = "SCMDB, Dec 25"
        for f in ALL:
            self.frame(f)
            got = self.put(m)
            self.assertEqual((got["head"], got["bad"]), (["Guild jobs"], []), f)
            lines = self.js("""(() => { const h = document.querySelector('.trk__head'), k = h.querySelector('.trk__kinds'), box = () => h.getBoundingClientRect().height, one = h.querySelector('.trk__count').getBoundingClientRect().height;
                const out = [box(), one, k.scrollHeight - k.clientHeight, k.scrollWidth - k.clientWidth]; h.querySelector('.gj__all').style.display = 'none'; h.classList.remove('gj-head'); out.push(box()); h.classList.add('gj-head'); h.querySelector('.gj__all').style.display = ''; return out; })()""")
            self.assertLessEqual(lines[0], lines[4], (f, lines))
            self.assertLess(abs(lines[0] - lines[1]), 1, (f, lines))
            self.assertLessEqual(max(lines[2:4]), 2, (f, lines))

    def test_the_other_frames(self):
        for f, over in (("P-on", False), ("L-off", False)):
            self.frame(f)
            self.put(self.bare())
            got = self.ready()
            self.assertEqual((len(got["whole"]["jobs"]), got["over"], got["bad"], got["small"] >= 18), (2, over, [], True), f)
            self.assertEqual(len(got["whole"]["way"]), 4, f)

    def test_z_an_answer_that_fails_is_said_and_asked_again(self):
        page, ends = D.scene()                                        # a page of its own: the answer is kept for the page's life
        try:
            with unittest.mock.patch.object(D._Page, "page", page), unittest.mock.patch.object(type(self), "page", page, create=True):
                self.js("window.__day.whole = [503, { error: 'the guild catalog could not be built' }]")
                self.put(self.bare())
                got = self.ready()
                self.assertEqual((got["whole"]["feet"], got["whole"]["buttons"]), (["They could not be read: the guild catalog could not be builtTry again"], ["Try again"]))
                asked = lambda: self.js("window.__day.all.filter((x) => x === 'GET /api/guild').length")
                self.assertEqual(asked(), 1)
                self.feed()
                self.assertEqual(asked(), 1, "not asked again by a message")
                self.assertEqual(self.ended(6, "no_game")[1:], (6, 1), "nothing to read: the tracker gives way for nothing")
                self.put(self.bare())
                self.js("window.__day.whole = null; document.querySelector('.gj__again').click()")
                self.assertTrue(self.page.wait("!!document.querySelector('.gj--whole .gj__job')", 10))
                self.assertEqual(asked(), 2)
                self.feed()
                self.assertEqual(asked(), 2, "once a page")
        finally:
            for f in reversed(ends):
                f()


@F.NEEDS_EDGE
class Nothing(_Guild):
    def test_without_a_block_the_page_is_as_it_was(self):
        for scene in ("c-two", "j-hall-now"):
            m = self.make(scene)
            for what, guild, rule in (("null", None, None), ("no key", ..., None), ("no game", m["guild"], "no_game"), ("the menu", m["guild"], "menu")):
                x = dict(m, guild=None if guild is ... else guild)
                got = self.put(x, rule=rule)
                self.assertEqual((got["panel"], got["hall"], got["day"]), (None, None, rule is None), (scene, what))

    def test_parts_of_a_wrong_type(self):
        for bad in (5, "x", [], {}, {"jobs": 5}, {"jobs": [5, {}, {"sites": 5}, {"sites": [5, {}, {"name": 5}]}]}, {"jobs": [], "hall": 5}, {"hall": {"name": W9, "jobs": 5}}):
            m = dict(self.make("c-two"), guild=bad)
            got = self.put(m)
            self.assertEqual((got["panel"], got["hall"], got["day"]), (None, None, True), bad)
        def broken(m):
            j = m["guild"]["jobs"][0]
            j.update(take="maybe", rule=5, plan=5, prize=[], name=None)
            j["sites"][0].update(rate="blue", turrets=[["FOS-M3", -1]], open=-2, note=5, sub=5, changes=5)
            m["guild"].update(clock={"in_ms": "x", "fire_s": 9}, more=-3)
        p = self.scene("c-two", change=broken)["panel"]
        self.assertEqual((p["big"], p["tur"], p["rule"], p["plan"], p["under"], p["more"], p["light"][2], p["clk"]["icon"]), (None, "Turrets ?", None, [], None, None, "?", "clock"))

    def test_names_are_text(self):
        def hostile(m):
            j = m["guild"]["jobs"][0]
            j.update(name=D.HOSTILE, prize=D.HOSTILE, rule=D.HOSTILE, plan=[D.HOSTILE] * 3)
            j["sites"][0].update(name=D.HOSTILE, sub=D.HOSTILE, note=D.HOSTILE)
        got = self.scene("c-two", change=hostile)
        self.assertEqual((got["panel"]["name"], got["panel"]["rule"], self.js("window.__pwned || null")), (D.HOSTILE, D.HOSTILE, None))
        self.assertEqual([b for b in got["bad"] if b.startswith("past")], [])


@F.NEEDS_EDGE
class Room(_Guild):
    """What gives way, in the user's frame (1080 x 1920, the terminal hidden) and the others."""

    def test_vitals_stays_with_one_and_two_jobs(self):
        for scene in ("a-one", "c-two", "h-note", "i-two", "d-m8", "e-leavejob"):
            got = self.scene(scene)
            self.assertEqual((got["free"][:1], got["over"], bool(got["panel"]["rule"])), (["Vitals"], False, True), scene)
            self.sound(got, "day__trust", "day__trust NO TITLE")          # cut beside the longest prize: its title has it in the service's words
            self.assertRegex(self.js("document.querySelector('#view-host .gj .day__trust').title"), r"right to about \d+ min$|may be up to \d+ min off$", scene)

    def test_the_plans_lines_go_for_vitals_the_last_first(self):
        m = self.make("a-one")                                        # two lines and a note
        full, seen = self.put(m, free=False)["panel"], []
        lines = full["plan"] + [full["note"]]
        self.assertEqual((len(full["plan"]), bool(full["note"])), (2, True))
        for height in range(1932, 1720, -12):                         # the room goes a line at a time
            self.frame("P-off", height)
            got = self.put(m)
            p = got["panel"]
            now = p["plan"] + ([p["note"]] if p["note"] else [])
            self.assertEqual((now, p["rule"], got["over"]), (lines[:len(now)], full["rule"], False))
            seen.append((got["free"][:1] == ["Vitals"], self.js("!!document.querySelector('.contract__brief').getClientRects().length"), len(now)))
            if not seen[-1][0]:
                self.assertEqual(got["given"], 0, "where it does not help, nothing is hidden for it")
        steps = [x for i, x in enumerate(seen) if not i or x != seen[i - 1]]
        self.assertEqual(steps, [(True, True, 3), (True, False, 3), (True, False, 2), (True, False, 1), (True, False, 0), (False, True, 3)], seen)

    def test_vitals_and_the_lines_do_not_flicker(self):
        m = self.make("i-two")
        got = self.put(m)
        for _ in range(3):
            again = self.feed_guild()
            self.assertEqual((again["free"], again["panel"]["plan"], again["boxes"]), (got["free"], got["panel"]["plan"], got["boxes"]))

    def feed_guild(self):
        self.js("window.__day.feed()")
        return self.js(READ)

    def test_from_the_seat_weapons_and_all_lines(self):
        got = self.scene("a-one", seat=True)
        self.assertEqual((got["free"][:1], len(got["panel"]["plan"]), got["given"]), (["Weapons"], 2, 0))

    def test_the_order_as_the_room_shrinks(self):
        def shown(got):
            p = got["panel"]
            return (len(got["free"]), len(got["hall"]["jobs"]) if got["hall"] else 0, len(p["plan"]) if p else 0, len(p["rows"]) if p else 0, bool(p))
        steps = []
        for height in range(1680, 960, -40):                          # under the size where the page's large type steps down
            self.frame("P-off", height)
            got = self.scene("k-held")
            steps.append((got["view"][1], shown(got)))
            if got["panel"]:
                self.assertEqual((bool(got["panel"]["rule"]), bool(got["panel"]["clk"]), bool(got["panel"]["big"])), (True, True, True), "the rating, the rule and the clock go only with the panel")
        steps = [s for _, s in sorted(steps, reverse=True)]           # by the view's height: under 1,440 px the feed gives it some back
        for i in range(5):
            col = [s[i] for s in steps]
            self.assertEqual(col, sorted(col, reverse=True), (i, steps))
        gone = [next((k for k, s in enumerate(steps) if not s[i]), 99) for i in range(5)]
        self.assertEqual(gone, sorted(gone), ("readings, the list, the plan, the other site, the panel", steps))
        self.assertLess(gone[1], 99)

    def test_the_other_frames(self):
        for f in ("P-on", "L-off", "L-on"):
            self.frame(f)
            for scene in ("a-one", "c-two", "d-m8"):
                got = self.scene(scene)
                self.assertEqual((bool(got["panel"]), bool(got["panel"] and got["panel"]["rule"]), got["over"], got["bad"], got["small"] >= 18), (True, True, False, [], True), (f, scene))

    def test_the_longest_names(self):
        got = self.scene("long")
        self.assertEqual((got["over"], bool(got["panel"]["big"])), (False, True))
        self.sound(got, "gj__rt", "gj__rn", "gj__t")

    def test_the_rigs_controls_stand_under_it(self):
        self.js("window.__day.controls = true")
        got = self.scene("a-one")
        self.assertEqual((got["over"], bool(got["panel"])), (False, True))


class InTheSource(unittest.TestCase):
    """No browser: what the pictures leave open, for in the user's frame both fit."""

    def test_the_tracker_gives_way_only_to_highlights_that_were_read(self):
        text = (Path(__file__).resolve().parents[1] / "web" / "app.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\n +first = (.+);", text), ['(gjIdle || bare) && gw.cstate === "held"'])


ALL, P = ("P-off", "P-on", "L-off", "L-on"), ("P-off",)
VIEWS = [("a-one", ALL), ("b-4s", P), ("b-12s", P), ("b-61s", P), ("b-none", P), ("c-two", ALL), ("d-m8", ALL), ("e-leavejob", P), ("g-camp", P), ("h-nowords", P), ("h-note", P), ("s-take", ALL), ("s-trees", ALL), ("s-give", P), ("s-target", ALL), ("s-two", P), ("s-hall", ALL), ("x-chase", P), ("h-ground", P), ("i-two", P), ("i-three", P),
         ("k-held", P), ("long", ("P-off", "L-off")), ("c-seat", P), ("c-travel", P), ("j-hall-now", ALL), ("j-hall-contracts", P), ("m-soft", ALL), ("m-firm", ALL), ("m-other", P), ("l-whole", ALL), ("l-layer", P)]


@unittest.skipUnless(os.environ.get("GUILD_CAPTURES"), "set GUILD_CAPTURES to a folder to write the design's pictures")
@F.NEEDS_EDGE
class Captures(_Guild):
    """The design's pictures, by its names. Its state f (a site not known yet) has no message: the service leaves such a job out."""

    def shots(self, page, look="", only=None):
        out, lines = Path(os.environ["GUILD_CAPTURES"]), []
        out.mkdir(parents=True, exist_ok=True)
        for scene, frames in VIEWS:
            for f in frames if only is None else [x for x in frames if scene in only]:
                self.frame(f)
                sec = re.match(r"b-(\d+)s$", scene)
                base = "b" if sec else "c-two" if scene in ("c-seat", "c-travel", "l-layer") else scene
                if scene == "l-whole":
                    m = dict(message(Log(), 200, "contracts", self.now), guild=None, daylight=None, where=None)
                else:
                    m = self.make(base)
                if scene == "c-travel":
                    m.update(view="travel", model=copy.deepcopy(self.cases["travel"][1]))
                self.put(m, seat=bool(sec) or scene in ("c-seat", "c-travel"), rule="no_game" if scene == "l-whole" else None)
                if sec:
                    self.js("window.__day.go(%d)" % (self.now + int(sec.group(1)) * 1000))
                if scene == "l-layer":
                    self.js("document.querySelector('#view-host .gj__all').click()")
                if scene.startswith("l-"):
                    page.wait("!!document.querySelector('.gj--whole .gj__job')", 10)
                time.sleep(0.3)
                got = self.js(READ)
                tag = "%s-B%s_%s" % (scene, look, f)
                page.screenshot(out / (tag + ".png"))
                p = got["panel"] or got["hall"] or got["whole"] or {}
                lines.append(dict({k: got[k] for k in ("free", "small", "cutText", "bad", "boxes", "over", "view")}, tag=tag, height=p.get("box"), plan=len(p.get("plan") or []), jobs=len(p.get("jobs") or [])))
                self.js("window.__day.stop(); (() => { const c = document.querySelector('#layer:not([hidden]) .day__close'); if (c) c.click(); })()")
        with open(out / "measured.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            fh.write("".join(json.dumps(x) + "\n" for x in lines))
        self.assertEqual([(x["tag"], x["bad"], x["small"]) for x in lines if x["bad"] or x["small"] < 18], [])

    def test_the_dark_look(self):
        self.shots(self.page)

    def test_the_light_look(self):
        page, ends = D.scene({"theme": {"appearance": "light"}})
        try:
            with unittest.mock.patch.object(D._Page, "page", page):
                self.shots(page, "-light", ("a-one", "b-4s", "b-12s", "c-two", "d-m8", "j-hall-now", "l-whole"))
        finally:
            for f in reversed(ends):
                f()


if __name__ == "__main__":
    unittest.main()
