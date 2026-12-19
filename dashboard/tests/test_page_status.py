"""The status pages Ship, Me and Game on the page (plan T1049 stage EP1; requirements R-E7, R-E11 and R-E14).

The models are the real ones: `views.ship_status` and its two siblings over test_readouts_all's invented frame, then
the values of the design's states (T1050's mock) written into them by `put`, so labels, order and shape are always
the service's. A page is given them through `test_page_browser`'s feed, as `test_page_band_fields` does.

- `EveryCell`: each page from a full model: every label and value in the page, in the model's order, with the head.
- `States`: unknown, the lamp's states, absent sections, stale, the tones with their marks, and game texts as text (R-E7).
- `SameNodes`: 60 messages with every value, tone and mark changed move no node, no step, no height and no cut (R-E11).
- `Frames`: the design's states in the four frames: nothing under 18 px, nothing past its cell, nothing scrolling, what is
  dropped and what the foot line says (R-E14). With `EP1_CAPTURES` naming a folder each capture is written there, named as
  the design's are (`ship-busy_P-off.png`), and `measured.jsonl`.
- `Names`: the longest weapon names of reference/ship_weapons.json end in an ellipsis, whole in the title.
- `Hostile`: models no service sends. `Picker`: the three in the picker, and the pick over HTTP.

Every value is invented. The browser tests skip without Edge.
Run: `python -m unittest discover -s dashboard/tests -p "test_page_status.py"` (about 2 minutes).
"""
import copy
import json
import os
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib
import test_page_band_fields as BF
import test_page_browser as T
import test_views_status as TVS

FEED = r"""
(() => {
  window.__sx = { show: async (name, model, opt) => {
    const g = window.__trk, cp = (x) => JSON.parse(JSON.stringify(x));
    g.edit = (p) => {
      if (p.board) {
        p.board.readouts = cp(opt.readouts || null);
        p.board.view = Object.assign({}, p.board.view, { name: name, rule: "test", picked: true, auto: "combat" });
        p.board.model = cp(model);
        p.board.alerts = cp(opt.alerts || []);
        p.board.plan = null;
      }
      if (p.service) p.service.stats = { on: true };        // the bottom row in two halves, as the user has it
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    if (!opt.quick) await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  } };
})();
"""

# the page as it is drawn: the head, the note, the sections in the page's order with their cells, the foot line and
# the block's step; `past`: text drawn outside its cell or its section, `cutoff`: text that ends in an ellipsis
READ = r"""
(() => {
  const H = document.getElementById("view-host"), V = document.getElementById("view");
  const q = (s, r) => (r || H).querySelector(s), qa = (s, r) => Array.from((r || H).querySelectorAll(s));
  const drawn = (n) => !!n && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== "hidden";
  const txt = (n) => (drawn(n) ? n.textContent : null), r1 = (x) => Math.round(x * 10) / 10;
  const color = (n) => getComputedStyle(n).color;
  const marks = (c) => qa(".sc__warn, .sc__bad", c).filter(drawn).map((i) => i.querySelector("use").getAttribute("href").slice(3));
  const cell = (c) => {
    if (c.classList.contains("sc--weapon")) return { label: q(".wp__n", c).textContent, tip: q(".wp__n", c).title,
      lamps: qa(".wp__l", c).map((l) => { const s = q(".sq", l); return drawn(s) ? s.className : txt(q(".wp__q", l)); }) };
    const v = q(".sc__v", c), sq = q(".sq", c), m = q(".meter", c);
    return { label: txt(q(".sc__k", c)), word: txt(q(".sc__w", c)), unit: txt(q(".sc__u", c)), of: txt(q(".sc__of", c)), mark: txt(q(".sc__t", c)),
             tip: q(".sc__w", c).title, cls: c.className, icons: marks(c), sq: drawn(sq) ? sq.className : null, color: color(v), key: color(q(".sc__k", c)),
             size: parseFloat(getComputedStyle(v).fontSize), dim: r1(+getComputedStyle(v).opacity), keyDim: r1(+getComputedStyle(q(".sc__k", c)).opacity),
             fill: drawn(m) ? +m.style.getPropertyValue("--v") : null, bar: m ? getComputedStyle(m.firstChild).backgroundImage : null };
  };
  const secs = qa(".sx").sort((a, b) => a.dataset.at - b.dataset.at);
  const out = { blocks: qa(":scope > .blk").map((b) => b.dataset.key), title: txt(q(".sx-head .act__where")), sub: txt(q(".sx-head__sub")), old: txt(q(".sx-head .stale-key")),
    name: txt(q(".act__kind")), note: txt(q(".sx-note")), foot: txt(q(".sx-foot")), step: (q(".sx-page") || { dataset: {} }).dataset.step || "l",
    sections: secs.map((s) => { const b = s.getBoundingClientRect(); return { title: s.firstChild.firstChild.data, more: txt(q(".sx__more", s)), cut: s.classList.contains("is-cut"),
      left: r1(b.left), top: r1(b.top), height: r1(b.height), width: r1(b.width), cls: s.className, cells: qa(":scope > .sx__g > .sc", s).map(cell) }; }),
    heads: qa(".wp--h").filter(drawn).map((n) => n.textContent) };
  const past = [], cutoff = [], inside = (a, b) => a.right <= b.right + 0.6 && a.left >= b.left - 0.6 && a.top >= b.top - 0.6 && a.bottom <= b.bottom + 0.6;
  // the painted box of a text, clipped by the boxes around it that clip, as the eye sees it
  const seen = (n, top) => {
    const g = document.createRange(); g.selectNodeContents(n);
    const r = g.getBoundingClientRect(), o = { left: r.left, right: r.right, top: r.top, bottom: r.bottom };
    for (let e = n.parentElement; e && e !== top; e = e.parentElement) {
      const cs = getComputedStyle(e), b = e.getBoundingClientRect();
      if (cs.overflowX !== "visible") { o.left = Math.max(o.left, b.left); o.right = Math.min(o.right, b.right); }
      if (cs.overflowY !== "visible") { o.top = Math.max(o.top, b.top); o.bottom = Math.min(o.bottom, b.bottom); }
    }
    return o;
  };
  for (const s of secs) {
    if (!drawn(s)) continue;
    const sb = s.getBoundingClientRect(), w = document.createTreeWalker(s, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const p = n.parentElement;
      if (!n.data.trim() || !drawn(p)) continue;
      const c = p.closest(".sc") || p.closest(".wp--h") || p.closest(".sx__t");
      if (!inside(seen(n, s), sb) || !inside(seen(n, s), c.getBoundingClientRect())) past.push(s.firstChild.firstChild.data + ": " + n.data.slice(0, 40));
      if (p.scrollWidth > p.clientWidth + 1 && getComputedStyle(p).display !== "inline") cutoff.push(n.data);
    }
  }
  const vr = V.getBoundingClientRect(), cs = getComputedStyle(V);
  const small = [];
  let least = 99;
  for (const el of document.querySelectorAll("#view-host *")) {
    if (el.closest("svg") || !drawn(el) || !Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.data.trim())) continue;
    const fs = parseFloat(getComputedStyle(el).fontSize);
    least = Math.min(least, fs);
    if (fs < 17.99) small.push(el.className + ": " + el.textContent.slice(0, 30));
  }
  const last = Math.max(...qa(".sx, .sx-foot, .sx-note, .sx-head").filter(drawn).map((e) => e.getBoundingClientRect().bottom));
  Object.assign(out, { past: past, cutoff: cutoff, small: small, least: least, region: [Math.round(vr.width), Math.round(vr.height)],
    left: Math.round(vr.bottom - (parseFloat(cs.paddingBottom) || 0) - last), over: V.classList.contains("is-over"),
    scrolls: V.scrollHeight > V.clientHeight + 1 || V.scrollWidth > V.clientWidth + 1 || document.documentElement.scrollHeight > window.innerHeight + 1 });
  const probe = document.body.appendChild(document.createElement("i"));
  const tok = (n) => { probe.style.color = "var(" + n + ")"; return getComputedStyle(probe).color; };
  out.tokens = { warn: tok("--c-warn"), bad: tok("--c-bad"), text: tok("--c-text"), text2: tok("--c-text-2"), dim: tok("--c-text-3"), accent: tok("--c-accent") };
  probe.remove();
  return out;
})()
"""

# ------------------------------------------------------------------------------------------ the models
PAGES = ("ship", "me", "game")
LAMP_WORDS = {"on": "ON", "off": "OFF", "na": "N/I", "unknown": None}


def base(name, **over):
    """The service's own status model of a full invented frame."""
    return {"view": name, "status": copy.deepcopy(TVS.status(name, TVS.rich(**over)))}


def section(m, key):
    return next(s for s in m["status"]["sections"] if s["key"] == key)


def put(m, key, **cells):
    """Values into one section's cells by their `k`: a text, a dict of the cell's keys, or a lamp's state."""
    have = {c["k"]: c for c in section(m, key)["cells"]}
    for k, v in cells.items():
        c = have[k]
        if isinstance(v, dict):
            c.update(v)
        elif c["kind"] == "lamp" and v in LAMP_WORDS:
            c.update(state=v, text=LAMP_WORDS[v], tone=None)
        else:
            c.update(text=v, tone=None, **({"mark": None} if "mark" in c else {}))
    return m


def drop(m, *keys):
    m["status"]["sections"] = [s for s in m["status"]["sections"] if s["key"] not in keys]
    return m


def gauge(text, fill, tone=None, mark=None, **kw):
    return dict(kw, text=text, fill=fill, tone=tone, mark=mark)


def fig(text, tone=None, mark=None):
    return {"text": text, "tone": tone, "mark": mark}


def gun(i, label, *states):
    return {"k": "w%d" % i, "label": label, "kind": "weapon",
            "lamps": [{"label": n, "state": s} for n, s in zip(("Power", "Ready", "Preset"), states, strict=True)]}


def warnings(**over):
    out = {}
    for k, word in over.items():
        tone = "bad" if word and word.startswith("MAJOR") else "warn" if word and word.startswith("MINOR") else None
        out[k] = {"state": "on" if tone else "off" if word else "unknown", "text": word, "tone": tone}
    return out


LAMPS = ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl")
TITLE, SUB = "Invented Maker Invented Ship", "Invented Maker · Spaceship · In flight"
LONG48, MAKER48 = "Invented Orbital Freight Interceptor Mark Seven…", "Invented Aerospace And Orbital Industries Comb…"
TWO = [gun(0, "INVT LaserRepeater S1", "on", "on", "on"), gun(1, "INVT LaserRepeater S1", "on", "on", "on")]
EIGHT = [gun(0, "CF-117 Bulldog Repeater S1", "on", "on", "on"), gun(1, "CF-117 Bulldog Repeater S1", "on", "on", "on"),
         gun(2, "INVT BallisticGatling S4", "on", "on", "on"), gun(3, "INVT BallisticGatling S4", "on", "off", "on"),
         gun(4, "INVT NeutronRepeater S5", "on", "off", "on"), gun(5, "INVT NeutronRepeater S5", "off", "off", "on"),
         gun(6, "EXMP DistortionScattergun S3", "on", "on", "off"), gun(7, "EXMP DistortionScattergun S3", "on", "on", "off")]


def weapons(m, guns, more, ready):
    s = section(m, "weapons")
    s["cells"] = [c for c in s["cells"] if c["kind"] != "weapon"] + copy.deepcopy(guns)
    s["more"] = more
    return put(m, "weapons", preset="Preset 1", ready=ready)


def ship(state):
    """The design's states of the Ship page (mock/data.js), in the service's shape."""
    if state == "foot":
        return {"view": "ship", "status": {"page": "ship", "title": None, "sub": None, "stale": False, "note": "No ship: you are on foot", "sections": []}}
    m = base("ship", **({"in_turret": True} if state == "turret" else {}))
    st = m["status"]
    st.update(title=TITLE, sub=SUB, stale=state == "stale", note=None)
    put(m, "flight", alt="134.8k", radar_alt="—", climb="-3.2 m/s", heading="271.5°", g="1.2 G", g_peak="6.8 G", density="0.000 kg/m³",
        boost=gauge("74%", 0.74, None, "ENGAGED"), boost_out=gauge("38%", 0.38), landed={"state": "off", "text": "IN FLIGHT"})
    put(m, "doors", open="Closed", lock="Locked")
    sec = section(m, "ship")
    sec["cells"] = [c for c in sec["cells"] if c["k"] == "type"]
    put(m, "ship", type="Spaceship")
    put(m, "power", **{c["k"]: "off" if c["k"] == "gravity_generators" else "on" for c in section(m, "power")["cells"]})
    put(m, "lamps", **warnings(**dict(dict.fromkeys(LAMPS, "NOMINAL"), cool="OFF")))
    put(m, "assists", **{c["k"]: {"cruise": "na", "g_safe": "off", "proximity_assist": "off", "proximity_assist_landing": "off"}.get(c["k"], "on")
                         for c in section(m, "assists")["cells"]})
    put(m, "settings", **{c["k"]: "off" if c["k"] in ("gimbals_locked", "precision_lines", "fading_pips", "single_pips", "hud_nav", "fallback_convergence") else "on"
                          for c in section(m, "settings")["cells"]})
    weapons(m, TWO, 0, "2 of 2")
    if state == "rest":
        st["sub"] = SUB.replace("In flight", "Landed")
        put(m, "flight", alt="1,250 m", radar_alt="0.3 m", climb="0.0 m/s", g="1.00 G", g_peak="1.2 G", density="1.104 kg/m³",
            boost=gauge("100%", 1), boost_out=gauge("0%", 0), landed={"state": "on", "text": "LANDED"})
        put(m, "assists", g_safe="on")
    elif state in ("busy", "busier"):
        st.update(title=LONG48, sub=MAKER48 + " · Spaceship · In flight")
        put(m, "flight", alt="9,876 m", radar_alt="1,204 m", climb="-1,204.3 m/s", heading="345.0°", g="60.2 G", g_peak="60.2 G", density="1.104 kg/m³",
            boost=gauge("4%", 0.04, "bad", "CRITICAL"), boost_out=gauge("100%", 1))
        put(m, "doors", open={"text": "Open", "tone": "warn"}, lock={"text": "Unlocked", "tone": "warn"})
        put(m, "power", gravity_generators="on")
        put(m, "lamps", **warnings(thr="MAJOR ON", radr="MINOR ON", hit="MAJOR FLASHING", misl="MAJOR ON"))
        put(m, "assists", g_safe="on", proximity_assist="on", proximity_assist_landing="on", cruise="on")
        weapons(m, EIGHT, 4, "7 of 12")
        sec["cells"].append({"k": "transformation", "label": "Transformation", "kind": "text", "text": "Retracted", "tone": None})
    elif state == "nodoors":
        drop(m, "doors")
    elif state == "noweapons":
        drop(m, "weapons")
    elif state == "turret":
        sec["cells"].append({"k": "turret_lamp", "label": "Turret light amplification", "kind": "lamp", "state": "off", "text": "OFF", "tone": None})
    elif state == "unknown":
        put(m, "flight", climb=None, boost=gauge(None, None), landed="unknown")
        put(m, "lamps", **warnings(radr=None))
        put(m, "assists", g_safe="unknown")
        weapons(m, [TWO[0], gun(1, "INVT LaserRepeater S1", "on", "unknown", "on")], 0, None)
    return m


def me(state):
    if state == "none":
        return {"view": "me", "status": {"page": "me", "title": None, "sub": None, "stale": False, "note": "No reading of you yet", "sections": []}}
    m = base("me", **({} if state == "seated" else TVS.FOOT))
    m["status"].update(title={"seated": "Seated · Pilot", "eva": "EVA"}.get(state, "On foot"), stale=state == "stale")
    put(m, "vitals", health=gauge("100%", 1), oxygen=gauge("100%", 1), hunger=gauge("85.9", 0.859), thirst=gauge("58.8", 0.588),
        body_temp="36.5°", heart_rate="61 BPM", intoxication="SOBER")
    put(m, "surroundings", air="BREATHABLE", pressure="1013 hPa", ext_temp="21.0°C", radiation="0.012", gravity="1.00 G")
    put(m, "seat", state="EVA" if state == "eva" else "Seated" if state == "seated" else "On foot", armistice="off" if state in ("seated", "eva") else "on", crime=fig("0"))
    if state == "seated":
        put(m, "seat", role="Pilot", operator="Quantum navigation")
    out = {"air": "HAZARDOUS", "pressure": "0 hPa", "ext_temp": "-273.1°C"}
    if state == "eva":
        put(m, "surroundings", **out, radiation="0.000", gravity="0.00 G")
    elif state == "bad":
        put(m, "vitals", health=gauge("22%", 0.22, "bad", "VERY LOW"), oxygen=gauge("41%", 0.41, "warn", "LOW"), hunger=gauge("21.4", 0.214, "warn", "LOW"),
            thirst=gauge("8.2", 0.082, "bad", "VERY LOW"), body_temp=fig("34.8°", "bad", "COLD"), heart_rate="119 BPM", intoxication={"text": "OVERDOSED", "tone": "bad"})
        put(m, "surroundings", **out, radiation=fig("0.812", "bad", "VERY HIGH"))
        put(m, "seat", crime=fig("3", "bad"))
    elif state == "unknown":
        put(m, "vitals", oxygen=gauge(None, None), body_temp=None, intoxication=None)
        put(m, "surroundings", air=None, radiation=None)
        put(m, "seat", armistice="unknown", crime=None)
    return m


def game(state):
    m = base("game")
    m["status"].update(title="Main menu" if state == "menu" else "In game", stale=state == "stale", note=None)
    put(m, "client", fps="51 fps", frame_ms="19.7 ms", main_ms="12.4 ms", render_ms="9.8 ms", gpu_ms="18.9 ms", vram=gauge("7,929 MB", 0.854, of="of 9,285 MB"),
        universe="2:14:07 PM", state="In game", mode="SC_Default", menu={"state": "off", "text": "CLOSED"})
    put(m, "network", ping="68 ms", loss="0.0%", received="1.2 Mb/s", sent="850 kb/s")
    put(m, "server", fps="19 fps", min_ms="38.2 ms", max_ms="681 ms", hitches="2")
    put(m, "stream", sequence="139,121", clock="6:26:01 AM", last_event="Entered a seat", force_feedback="Not sent by the game yet", events="Entered a seat 1")
    if state == "busy":
        put(m, "client", fps="9 fps", frame_ms="4,405.1 ms", main_ms="4,405.1 ms", render_ms="4,405.1 ms", gpu_ms="4,405.1 ms",
            vram=gauge("9,285 MB", 1, "bad", "FULL", of="of 9,285 MB"), universe="12:59:59 PM", mode="SC_InventedGameModeNameLongestXY", menu={"state": "on", "text": "OPEN"})
        put(m, "network", ping=fig("1,240 ms", "bad", "VERY HIGH"), loss=fig("100.0%", "bad", "VERY HIGH"), received="124.8 Mb/s", sent="12.4 Mb/s")
        put(m, "server", fps=fig("4 fps", "bad", "VERY LOW"), min_ms="1,240 ms", max_ms="4,405.1 ms", hitches="1,204")
        put(m, "stream", sequence="139,121,204", clock="12:49:12 PM", last_event="Respawned", force_feedback="Sent: 12 samples",
            events="Spawned 12 · Died 2 · Entered a seat 1,204 · Left a seat 1,203 · Respawned 11 · Downed 34")
    elif state == "menu":
        drop(m, "network", "server")
        put(m, "client", fps="120 fps", frame_ms="8.3 ms", main_ms="5.1 ms", render_ms="4.0 ms", gpu_ms="7.9 ms", vram=gauge("3,120 MB", 0.336, of="of 9,285 MB"),
            universe=None, state="Main menu", mode="SC_Frontend")
        put(m, "stream", sequence="2,412", clock="6:02:01 AM", last_event="None yet", events="None yet")
    elif state == "off":
        drop(m, "network", "server")
        m["status"]["note"] = "The game's Debug Info option is off"
        s = section(m, "client")
        s["cells"] = [c for c in s["cells"] if c["k"] in ("state", "mode", "menu")]
    return m


MAKE = {"ship": ship, "me": me, "game": game}
STATES = {"ship": ("rest", "flight", "busy", "foot", "nodoors", "noweapons", "stale", "turret", "unknown"),
          "me": ("rest", "seated", "eva", "bad", "unknown", "none", "stale"), "game": ("rest", "busy", "menu", "off", "stale")}
ON_FOOT = {("ship", "foot")} | {("me", s) for s in STATES["me"] if s != "seated"} | {("game", "menu")}
ALERTS = [{"id": "w:missile", "key": "k1", "kind": "Ship", "level": "bad", "title": "Missile", "text": "Incoming missile"},
          {"id": "w:oxygen", "key": "k2", "kind": "You", "level": "bad", "title": "Oxygen", "text": "Blood oxygen 22%"},
          {"id": "w:thirst", "key": "k3", "kind": "You", "level": "bad", "title": "Thirst", "text": "Thirst 8.2: drink"}]
TITLES = {"ship": ["Flight", "Doors", "Ship", "Power", "Warning lamps", "Assists", "Weapons", "Settings"],
          "me": ["Vitals", "Surroundings", "Seat"], "game": ["Client", "Network", "Server", "Stream"]}
TIERS = {"Flight": 1, "Doors": 1, "Ship": 1, "Vitals": 1, "Surroundings": 1, "Client": 1, "Settings": 3}        # every other is 2
BIG = ("Flight", "Doors", "Vitals", "Surroundings", "Client")
SEATED = BF.sdk()                                                     # the band of a ship, as the design's captures have it


def want_cell(c, big):
    """What a cell of the model is on the page: its label, its value whole, and its mark word."""
    if c["kind"] == "weapon":
        return {"label": c["label"], "lamps": [{"on": "sq sq--on", "off": "sq sq--off", "na": "sq sq--na"}.get(x["state"], "?") for x in c["lamps"]]}
    text = c["text"] if c["text"] is not None else "?"
    word, unit = text, None
    if big and c["kind"] in ("figure", "gauge") and text[0] in "+-0123456789" and " " in text:
        word, unit = text.split(" ", 1)
    return {"label": c["label"], "word": word, "unit": unit, "of": c.get("of"), "mark": c.get("mark")}


def told(cell, want):
    return {k: cell[k] for k in want}


@browser_gate.real_browser
class _Page(unittest.TestCase):
    """One scene, one browser and one page for the module."""
    page = None

    @classmethod
    def setUpClass(cls):
        if _Page.page is not None:
            return
        scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        unittest.addModuleCleanup(scene.stop)
        scene.start()
        edge = T.Edge(T.find_edge())
        unittest.addModuleCleanup(edge.close)
        page = edge.new_page(scene.url, before=(T.GUARD, T.TRK_FEED, FEED))
        unittest.addModuleCleanup(page.close)
        unittest.addModuleCleanup(lambda: setattr(_Page, "page", None))
        page.call("Page.bringToFront")
        if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        _Page.page, _Page.scene = page, scene

    def setUp(self):
        self.frame("P-off")
        self.page.js("window.__trk.errs = []; window.__guard.markup = []")

    def tearDown(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def frame(self, name):
        w, h, term = BF.FRAMES[name]
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def show(self, m, foot=False, alerts=(), quick=False):
        ro = None if foot else SEATED
        self.page.js("window.__sx.show(%s, %s, %s)" % (json.dumps(m["view"]), json.dumps(m), json.dumps({"readouts": ro, "alerts": list(alerts), "quick": quick})))

    def read(self, m, **kw):
        self.show(m, **kw)
        self.assertTrue(self.page.wait("document.getElementById('view-host').className.split(' ')[1] === 'v--%s'" % m["view"], 10), "the page is drawn")
        return self.page.js(READ)

    def cells(self, got, title):
        s = next(s for s in got["sections"] if s["title"] == title)
        return {c["label"]: c for c in s["cells"]}


NEEDS_EDGE = unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")


@NEEDS_EDGE
@browser_gate.real_browser
class Frames(_Page):

    def test_the_frames(self):
        caps, measured = os.environ.get("EP1_CAPTURES"), []
        only = os.environ.get("EP1_ONLY", "").split()
        runs = [(p, s, (), f) for f in BF.FRAMES for p in PAGES for s in STATES[p]] + [(p, s, ALERTS, f) for f in BF.FRAMES for p, s in (("ship", "busy"), ("me", "bad"))]
        for page, state, alerts, frame in runs:
            name = "%s-%s%s_%s" % (page, state, "-alerts" if alerts else "", frame)
            if only and not any(name.startswith(o) or name.endswith(o) for o in only):
                continue
            with self.subTest(name):
                m = MAKE[page](state)
                self.frame(frame)
                got = self.read(m, foot=(page, state) in ON_FOOT, alerts=alerts)
                sections = {s["title"]: s for s in got["sections"]}
                all_cells = sum(len(s["cells"]) for s in sections.values())
                gone = [t for t in TITLES[page] if t in sections and sections[t]["cut"]]
                shown = all_cells - sum(len(sections[t]["cells"]) for t in gone)
                measured.append({"name": name, "step": got["step"], "shown": shown, "all": all_cells, "cut": gone, "left": got["left"], "region": got["region"],
                                 "least": got["least"], "cutoff": got["cutoff"], "over": got["over"]})
                if caps:
                    Path(caps).mkdir(parents=True, exist_ok=True)
                    time.sleep(0.15)
                    self.page.screenshot(str(Path(caps) / (name + ".png")))
                self.assertFalse(got["over"] or got["scrolls"], "the view holds it")
                self.assertEqual((got["small"], got["past"]), ([], []), "nothing under 18 px, nothing past its cell")
                tier = [TIERS.get(t, 2) for t in gone]
                self.assertNotIn(1, tier, "no tier 1 section is dropped")
                if 2 in tier and "Settings" in sections:
                    self.assertIn("Settings", gone, "the tier 3 section goes before a tier 2 one")
                self.assertEqual(got["foot"], "+%d more: %s" % (all_cells - shown, ", ".join(gone)) if gone else None)
                if page != "ship" or (frame == "P-off" and not alerts):
                    self.assertEqual(gone, [], "every cell is shown")
        if caps:
            (Path(caps) / "measured.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in measured), encoding="utf-8", newline="\n")


@NEEDS_EDGE
@browser_gate.real_browser
class EveryCell(_Page):

    def check(self, m, **kw):
        got = self.read(m, **kw)
        st = m["status"]
        self.assertEqual((got["name"], got["title"], got["sub"]), (m["view"].capitalize(), st["title"], st["sub"]))
        self.assertEqual([s["title"] for s in got["sections"]], [s["title"] for s in st["sections"]])
        for have, want in zip(got["sections"], st["sections"], strict=True):
            if have["cut"]:
                continue
            cells = [want_cell(c, want["title"] in BIG) for c in want["cells"]]
            self.assertEqual([told(c, w) for c, w in zip(have["cells"], cells, strict=True)], cells, want["title"])
        return got

    def test_ship(self):
        got = self.check(ship("busy"))
        self.assertEqual([s["title"] for s in got["sections"]], TITLES["ship"])
        self.assertEqual([s["more"] for s in got["sections"]], [None] * 6 + ["+4 more", None])
        self.assertEqual(got["heads"], ["PowerReadyPreset"] * 2, "a head over each half of the weapons")
        self.assertEqual(sorted(got["sections"], key=lambda s: (s["top"], s["left"])), got["sections"], "drawn in the model's order")
        self.assertEqual(got["sections"][1]["top"], got["sections"][2]["top"], "Doors and Ship on one line")

    def test_me(self):
        for state in ("seated", "bad"):
            self.assertEqual([s["title"] for s in self.check(me(state), foot=state == "bad")["sections"]], TITLES["me"])

    def test_game(self):
        for state in ("rest", "busy"):
            got = self.check(game(state))
            self.assertEqual([s["title"] for s in got["sections"]], TITLES["game"])
        self.assertEqual(got["cutoff"], ["SC_InventedGameModeNameLongestXY"], "a mode's id past its cell ends in an ellipsis")
        self.assertEqual(self.cells(got, "Client")["Mode"]["tip"], "SC_InventedGameModeNameLongestXY")

    def test_two_columns_in_landscape_without_the_terminal(self):
        right = {"ship": ["Power", "Warning lamps", "Assists", "Settings"], "me": ["Surroundings", "Seat"], "game": ["Network", "Server", "Stream"]}
        for frame in ("L-off", "L-on"):
            self.frame(frame)
            for name in PAGES:
                got = self.check(MAKE[name]("seated" if name == "me" else "rest"))
                first = got["sections"][0]
                self.assertEqual([s["title"] for s in got["sections"] if not s["cut"] and s["left"] > first["left"] + first["width"]],
                                 right[name] if frame == "L-off" else [], (frame, name))


@NEEDS_EDGE
@browser_gate.real_browser
class States(_Page):

    def test_unknown_is_a_dimmed_question_mark(self):
        got = self.read(ship("unknown"))
        flight, lamps, guns = (self.cells(got, t) for t in ("Flight", "Warning lamps", "Weapons"))
        for c in (flight["Climb"], flight["Boost"], flight["Landed"], lamps["Radar"], guns["Ready"], self.cells(got, "Assists")["G-safe"]):
            self.assertEqual((c["word"], c["unit"], c["color"]), ("?", None, got["tokens"]["dim"]), c["label"])
            self.assertIn(" sc--q", c["cls"])
        self.assertIsNone(flight["Boost"]["fill"], "a gauge that is not known draws no meter")
        self.assertEqual(guns["INVT LaserRepeater S1"]["lamps"], ["sq sq--on", "?", "sq sq--on"])
        self.assertEqual(self.read(ship("flight"))["sections"][0]["height"], got["sections"][0]["height"], "nor does it move the pane")
        dash = self.cells(got, "Flight")["Above ground"]
        self.assertEqual((dash["word"], dash["color"]), ("\u2014", got["tokens"]["text"]), "the game's own mark is a value")

    def test_a_lamps_four_states(self):
        got = self.read(put(ship("flight"), "assists", esp="unknown"))
        c, t = self.cells(got, "Assists"), got["tokens"]
        self.assertEqual([(c[n]["sq"], c[n]["word"], c[n]["key"], c[n]["color"]) for n in ("Coupled", "G-safe", "Cruise control", "ESP")],
                         [("sq sq--on", "ON", t["text"], t["text2"]), ("sq sq--off", "OFF", t["text2"], t["dim"]),
                          ("sq sq--na", "N/I", t["dim"], t["dim"]), ("sq sq--q", "?", t["text2"], t["dim"])])
        self.assertEqual(len({c[n]["cls"].split(" sc--")[-1] for n in ("Coupled", "G-safe", "Cruise control", "ESP")}), 4)

    def test_an_absent_section_and_the_note(self):
        for state, gone in (("nodoors", "Doors"), ("noweapons", "Weapons")):
            got = self.read(ship(state))
            self.assertEqual([s["title"] for s in got["sections"]], [t for t in TITLES["ship"] if t != gone])
            self.assertIsNone(got["note"])
        got = self.read(ship("foot"), foot=True)
        self.assertEqual((got["note"], got["sections"], got["title"], got["sub"], got["blocks"]), ("No ship: you are on foot", [], None, None, ["head", "note"]))
        got = self.read(game("off"))
        self.assertEqual((got["note"], [s["title"] for s in got["sections"]]), ("The game's Debug Info option is off", ["Client", "Stream"]))

    def test_a_note_that_comes_and_changes(self):
        m = game("rest")
        self.read(m)
        m["status"]["note"] = "An invented note"
        self.assertEqual(self.read(m)["note"], "An invented note")
        m["status"]["note"] = "Another invented note"
        self.assertEqual(self.read(m)["note"], "Another invented note")

    def test_stale_dims_the_values_and_not_the_labels(self):
        for name in PAGES:
            fresh, old = self.read(MAKE[name]("rest")), self.read(MAKE[name]("stale"))
            self.assertEqual((fresh["old"], old["old"]), (None, "No new readings"), name)
            for got, dim in ((fresh, 1), (old, 0.5)):                       # .45, rounded
                cells = [c for s in got["sections"] for c in s["cells"] if "word" in c]
                self.assertEqual({(c["dim"], c["keyDim"]) for c in cells}, {(dim, 1)}, name)
        dims = self.page.js("""Array.from(document.querySelectorAll(".sx--client .meter, .sx--client .sc__v .sq")).map((n) => {
            let o = 1; for (let e = n; e.id !== "view-host"; e = e.parentElement) o *= +getComputedStyle(e).opacity; return Math.round(o * 100) / 100; })""")
        self.assertEqual(dims, [0.45, 0.45], "a meter and a lamp, dimmed once")

    def test_a_tone_has_its_mark_and_its_word(self):
        got = self.read(me("bad"), foot=True)
        v, t = self.cells(got, "Vitals"), got["tokens"]
        for label, tone, word in (("Health", "bad", "VERY LOW"), ("Oxygen", "warn", "LOW"), ("Body temp", "bad", "COLD")):
            self.assertEqual((v[label]["color"], v[label]["icons"], v[label]["mark"], v[label]["key"]),
                             (t[tone], ["stop" if tone == "bad" else "warn"], word, t["dim"]), label)
        self.assertNotEqual(v["Health"]["bar"], v["Oxygen"]["bar"], "the meters take their tones")
        self.assertEqual((v["Intoxication"]["word"], v["Intoxication"]["icons"], v["Heart rate"]["icons"]), ("OVERDOSED", ["stop"], []))
        self.assertEqual(self.cells(got, "Seat")["CrimeStat"]["icons"], ["stop"])
        net = self.cells(self.read(game("busy")), "Network")["Ping"]
        self.assertEqual((net["word"], net["mark"], net["icons"], net["color"]), ("1,240 ms", "VERY HIGH", ["stop"], t["bad"]), "in a row too")
        lamps = self.cells(self.read(ship("busy")), "Warning lamps")
        self.assertEqual([(lamps[n]["icons"], lamps[n]["sq"], lamps[n]["color"]) for n in ("Hit", "Radar", "Power")],
                         [(["stop"], None, t["bad"]), (["warn"], None, t["warn"]), ([], "sq sq--off", t["dim"])], "a toned lamp's mark stands in its square's place")
        boost = self.cells(self.read(ship("flight")), "Flight")["Boost"]
        self.assertEqual((boost["mark"], boost["icons"], boost["color"]), ("ENGAGED", [], t["text"]), "a mark word with no tone has no icon")

    def test_a_figure_too_long_for_its_cell_steps_down(self):
        """Twice, by the type scale, whole at each step; past that it ends in an ellipsis. The pane keeps its height."""
        m, heights = ship("busy"), set()
        for text, token, whole in (("-3.2 m/s", "--t-2xl", True), ("-1,204 m/s", "--t-xl", True), ("-1,204.3 m/s", "--t-l", True), ("-1,204,333,222,111.0 m/s", "--t-l", False)):
            got = self.read(put(m, "flight", climb=text))
            size = float(self.page.js("getComputedStyle(document.querySelector('.sx-page')).getPropertyValue('%s')" % token).strip().removesuffix("px"))
            climb = self.cells(got, "Flight")["Climb"]
            self.assertEqual((got["step"], climb["size"], not got["cutoff"] or "-1,204,333,222,111.0" not in got["cutoff"]), ("s", size, whole), text)
            heights.add(got["sections"][0]["height"])
            right = self.page.js("""(() => { const v = document.querySelector(".sc--f-climb .sc__v"); return Math.max(...Array.from(v.children).map((k) => k.getBoundingClientRect().right)) - v.getBoundingClientRect().right; })()""")
            self.assertLessEqual(right, 0.6, text)
        self.assertEqual(len(heights), 1)

    def test_the_last_tier_2_section_goes_first(self):
        """Assists and Weapons would each make the room: the page's last one goes, though it stands before Assists in the document."""
        self.frame("P-on")
        got = self.read(drop(ship("flight"), "power"))
        self.assertEqual([s["title"] for s in got["sections"] if s["cut"]], ["Weapons", "Settings"])
        self.assertEqual(got["foot"], "+18 more: Weapons, Settings")

    def test_the_games_texts_are_text(self):
        bait = "<img src=x onerror=\"window.__guard.markup.push('x')\"><b>CANARY</b>"
        m = ship("flight")
        m["status"].update(title=bait, sub=bait + " \u00b7 Spaceship")
        put(m, "weapons", preset=bait)
        got = self.read(m)
        self.assertEqual((got["title"], got["sub"], self.cells(got, "Weapons")["Preset"]["word"]), (bait, bait + " \u00b7 Spaceship", bait))
        self.assertEqual(self.page.js("document.querySelectorAll('#view-host img, #view-host script').length"), 0)
        self.assertFalse(got["over"])


def walk(name, i):
    """The `i`th of a run of models of one shape: every text, state, tone, mark and fill of it another one, the longest
    that each can be among them."""
    m = MAKE[name]("busy" if name != "me" else "seated")
    st = m["status"]
    st["stale"] = i % 7 == 3
    st["title"] = ["Invented Ship", LONG48, "X"][i % 3]
    n = 0
    for s in st["sections"]:
        if s.get("more"):
            s["more"] = 1 + i % 9
        for c in s["cells"]:
            n += 1
            j = i + n
            if c["kind"] == "weapon":
                for k, x in enumerate(c["lamps"]):
                    x["state"] = ("on", "off", "unknown")[(j + k) % 3]
            elif c["kind"] == "lamp":
                c["state"] = ("on", "off", "na", "unknown")[j % 4]
                c["text"] = {"on": "MAJOR FLASHING", "off": "NOMINAL", "na": "N/I"}.get(c["state"])
                c["tone"] = (None, "warn", "bad")[j % 3] if c["state"] == "on" else None
            else:
                c["tone"] = (None, "warn", "bad")[j % 3]
                c["text"] = [c["text"], None, "-1,234,567.8 kg/m\u00b3", "\u2014", "Entered a seat 1,204 \u00b7 Left a seat 1,203 " * 4][j % 5]
                if "mark" in c:
                    c["mark"] = (None, "VERY HIGH", "LOW")[j % 3]
                if "fill" in c:
                    c["fill"] = (None, 0, 0.5, 1)[j % 4]
                if "of" in c:
                    c["of"] = (None, "of 9,285 MB")[j % 2]
    return m


@NEEDS_EDGE
@browser_gate.real_browser
class SameNodes(_Page):

    def test_sixty_messages_move_no_node_no_step_no_height_and_no_cut(self):
        for frame in ("P-off", "P-on"):
            self.frame(frame)
            for name in PAGES:
                walks = [walk(name, i) for i in range(60)]
                self.assertGreater(len({json.dumps(w) for w in walks}), 55)
                self.read(walks[0])
                self.page.js("""(() => { const H = document.getElementById("view-host"), w = window.__nodes = { moved: [], shapes: new Set(), texts: new Set(), all: Array.from(H.querySelectorAll("*")) };
                    w.obs = new MutationObserver((list) => { for (const m of list) w.moved.push(m.target.className + " +" + m.addedNodes.length + " -" + m.removedNodes.length); });
                    w.obs.observe(H, { childList: true, subtree: true });
                    w.note = () => { w.texts.add(H.textContent); w.shapes.add(JSON.stringify([H.querySelector(".sx-page").dataset.step || "l", H.querySelector(".sx-foot").textContent,
                      Array.from(H.querySelectorAll(".sx")).map((s) => [s.dataset.sx, s.classList.contains("is-cut"), s.getBoundingClientRect().height, s.getBoundingClientRect().top])])); }; })()""")
                for m in walks:
                    self.show(m, quick=True)
                    self.page.js("window.__nodes.note()")
                got = self.page.js("(() => { const w = window.__nodes; w.obs.disconnect(); return { moved: w.moved.slice(0, 5), shapes: [...w.shapes], texts: w.texts.size,"
                                   " same: w.all.length === document.querySelectorAll('#view-host *').length && w.all.every((n) => n.isConnected) }; })()")
                self.assertEqual((got["moved"], got["same"], len(got["shapes"])), ([], True, 1), (frame, name, got["shapes"][:2]))
                self.assertGreater(got["texts"], 55, "the values changed")


@NEEDS_EDGE
@browser_gate.real_browser
class Names(_Page):

    def test_the_longest_weapon_names(self):
        """Every name of the reference table is drawn at 18 px or more in one line of its column; one too long for it ends in an ellipsis, whole in its title."""
        rows = json.loads((lib.DASHBOARD / "reference" / "ship_weapons.json").read_text(encoding="utf-8"))["weapons"]
        rows = rows.values() if isinstance(rows, dict) else rows
        names = sorted({"%s S%d" % (r["name"], r["size"]) for r in rows if r.get("name") and r.get("size")}, key=len)
        self.assertGreater(len(names), 200)
        cut = {}
        for frame in BF.FRAMES:
            self.frame(frame)
            cut[frame] = 0
            for i in range(0, len(names), 8):
                part = names[i:i + 8]
                m = weapons(ship("flight"), [gun(k, n, "on", "off", "unknown") for k, n in enumerate(part)], 0, "1 of 8")
                if frame != "P-off":                                   # so that the fit keeps the weapons
                    drop(m, "power", "lamps", "assists", "settings")
                got = self.read(m, quick=True)
                guns = next(s for s in got["sections"] if s["title"] == "Weapons")
                self.assertEqual([(c["label"], c["tip"]) for c in guns["cells"][2:]], [(n, n) for n in part])
                self.assertEqual((got["past"], got["small"], guns["cut"]), ([], [], False))
                cut[frame] += len(got["cutoff"])
                if frame == "P-off":
                    self.assertFalse(set(got["cutoff"]) & {"CF-117 Bulldog Repeater S1", "CF-227 Badger Repeater S2", "CF-337 Panther Repeater S3"}, "the everyday ones are whole")
        if os.environ.get("EP1_CAPTURES"):
            (Path(os.environ["EP1_CAPTURES"]) / "names.json").write_text(json.dumps({"names": len(names), "longest": names[-1], "cut": cut}), encoding="utf-8")
        self.assertLess(cut["P-off"], len(names) // 2, cut)


@NEEDS_EDGE
@browser_gate.real_browser
class Hostile(_Page):

    def test_no_status_and_no_list(self):
        for status in (None, "a string", [], 7):
            got = self.read({"view": "ship", "status": status})
            self.assertEqual((got["blocks"], got["name"], got["sections"]), (["head", "empty"], "Ship", []), status)
        got = self.read({"view": "me", "unavailable": True})
        self.assertEqual((got["blocks"], got["name"]), (["head", "empty"], "Me"))
        for sections in ("a string", None, {"key": "flight"}, [None, "x", {"key": "flight"}, {"key": "doors", "cells": "x"}]):
            got = self.read({"view": "ship", "status": {"page": "ship", "title": "Invented", "sections": sections}})
            self.assertEqual((got["blocks"], got["title"], got["sections"]), (["head"], "Invented", []), sections)

    def test_cells_no_service_sends(self):
        m = ship("flight")
        s = section(m, "flight")
        s["cells"] = [{"k": "a", "label": "No kind", "text": "x"}, {"k": "b", "label": "Other kind", "kind": "chart", "text": "x"}, None, "x",
                      {"kind": "figure"}, {"kind": "lamp", "label": "L", "state": "melted", "text": "ON"}, {"kind": "gauge", "label": {"a": 1}, "text": 12, "fill": "much", "tone": "green"},
                      {"kind": "weapon", "label": "W", "lamps": "none"}, {"k": "x y\"><i>", "kind": "text", "label": "T", "text": ["list"]}]
        s["tier"], s["key"] = "first", "flight evil"
        got = self.read(m)
        cells = got["sections"][0]["cells"]
        self.assertEqual([(c["label"], c.get("word")) for c in cells], [("", "?"), ("L", "?"), ("", "12"), ("W", None), ("T", "?")])
        self.assertIn("sx--other", got["sections"][0]["cls"])
        self.assertEqual((cells[2]["fill"], got["past"]), (None, []))

    def test_five_hundred_cells_of_long_texts(self):
        long = "W" * 400
        for key, kinds in (("flight", ("figure", "gauge", "lamp", "text")), ("assists", ("figure", "lamp", "text")), ("weapons", ("weapon",))):
            m = ship("flight")
            section(m, key)["cells"] = [{"k": "c%d" % i, "label": long, "kind": kinds[i % len(kinds)], "text": ("9" + long) if i % 2 else long, "state": "on", "fill": 2, "mark": None,
                                         "tone": None, "lamps": [{"label": "Power", "state": "on"}] * 9} for i in range(500)]
            got = self.read(m)
            self.assertEqual([p for p in got["past"]], [], key)
            self.assertEqual(len(next(s for s in got["sections"] if s["title"] == section(m, key)["title"])["cells"]), 40, "drawn at most")
        self.assertFalse(self.read(ship("flight"))["over"], "and the page is whole again")


@NEEDS_EDGE
@browser_gate.real_browser
class Picker(_Page):

    def test_the_three_in_the_picker_and_the_pick(self):
        got = self.page.js("""Array.from(document.querySelectorAll("#picks .pick, .pick[data-view]")).filter((b, i, a) => a.indexOf(b) === i)
            .map((b) => [b.dataset.view, b.querySelector(".pick__t").textContent, b.querySelector("use").getAttribute("href")])""")
        self.assertEqual([g for g in got if g[0] in PAGES], [["ship", "Ship", "#i-ship"], ["me", "Me", "#i-walk"], ["game", "Game", "#i-pad"]])
        self.read(game("rest"))                                        # a button of the page shown asks for nothing
        for name in PAGES:
            self.assertTrue(self.page.wait("!document.querySelector('[aria-busy=true]')", 5))
            self.page.js("window.__trk.reqs = []")
            self.page.js("document.querySelector('.pick[data-view=\"%s\"]').click()" % name)
            self.assertTrue(self.page.wait("window.__trk.reqs.length === 1", 5))
            self.assertEqual(self.page.js("window.__trk.reqs"), [{"path": "/api/view", "body": {"view": name}}])
            self.read(MAKE[name]("rest"))
            self.assertEqual(self.page.js("[document.getElementById('pickbar').hidden, document.getElementById('pickbar-view').textContent, document.getElementById('view').getAttribute('aria-label')]"),
                             [False, name.capitalize(), name.capitalize()])
            time.sleep(0.7)                                            # the controls wait for the message, then MOVED_MS


class ThePick(unittest.TestCase):

    def test_the_service_takes_the_three(self):
        from scdash import plan, rules, views
        for name in PAGES:
            self.assertIn(name, plan.VIEWS)
            self.assertIn(name, views.MODELS)
            self.assertIn(name, rules.VIEWS)
        self.assertEqual(plan.VIEWS[plan.VIEWS.index("trade") + 1:][:3], PAGES, "after Trade")


if __name__ == "__main__":
    unittest.main()
