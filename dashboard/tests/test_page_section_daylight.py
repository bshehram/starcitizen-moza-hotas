"""The Daylight section (plan T1144, stage C): `ds` in web/app.js, the view "daylight".

The catalog is invented (`CAT`: four bodies, 138 places) but for the bodies' own turns and stars; its hours are the service's own
arithmetic (`daylight._entry`), as are all the figures the page is held against. `Light` takes real places of the tables: the
ones with a gap, the ones with one light for good, and others. The clock stands: `Date.now` is the test's (`go`).

- `Opens`: which body, by each `why`; what a message leaves alone; the pick; "Back to Live". `Light`: state, minutes, times, local time.
- `Order`: the groups, their counts, "Show 30 more", nothing moves under the pointer. `Picks`: chips, ground, "No trees", a region, the search.
- `Words`: the ground, the trees, the marks, names as text. `States`: reading, failed, gone, unchecked. `Room`: what fits in the four frames.
- `Captures`: only with DAYSECTION_CAPTURES naming a folder: the design's scenes with the real places, and `measured.jsonl`.

The browser tests skip without Edge. Run: `python -m unittest discover -s dashboard/tests -p "test_page_section_daylight.py"`.
"""
import json
import math
import os
import time
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_band_fields as BF
import test_page_browser as T
import test_page_daylight as D
import test_page_free as F
from scdash import daylight as DL
from scdash import plan

SITES, MIN = D.SITES, 60000
T0 = 1798171200.0                                       # 8:00 PM on Dec 24, 2026, in Los Angeles; the page's zone does not matter
NYX, HUR, YELA, LYRIA = (SITES.bodies[k] for k in ("nyx-i", "hurston", "yela", "lyria"))
LIT, DARK = 70, 45                                      # of Nyx I's 115 places at T0
LONG = "Rayari Stefanelli Research & Development"
TRUST = D.TRUST


# ------------------------------------------------------------------------------------------ the catalog
def spot(body, name, lon, lat=5.0, kind="outpost", hall=False, hostile=False, town=None, ground=None, region=None, **more):
    return SimpleNamespace(place=name.lower().replace(" ", "-"), name=name, sub=town, kind=kind, hall=hall, hostile=hostile, ground=ground, region=region, lon=lon, lat=lat,
                           trees=0, mixed=False, angles=DL.angles(body, lat), more=more)


def entry(body, s):
    return dict(DL._entry(body, s), **s.more)


def _nyx():
    """Two regions, 25 halls and 90 sites, of which 70 are in light at T0 and 45 in the dark."""
    left, out, i = {True: LIT, False: DARK}, [], 0
    lands, name = ("Desert", "Forest", "Grass", "Savanna", None), None
    while left[True] + left[False]:
        lon, n = DL.wrap180(i * 137.508), len(out)
        i += 1
        lit = DL.light(NYX, spot(NYX, "x", lon), T0)[0]["state"] != "dark"
        if not left[lit]:
            continue
        left[lit] -= 1
        k = n - 25
        name = "Hall %02d" % n if n < 25 else "Millbrook Farm" if n == 25 else "Site %02d" % k
        more = {} if n < 25 else dict([("t", 1)] if k % 7 == 0 else [("t", 2)] if k % 7 == 1 else [], **({"m": 1} if k % 5 == 0 else {}))
        out.append(spot(NYX, name, lon, hall=n < 25, hostile=n >= 25 and n % 2 == 0, town="Town %02d" % (n % 9), ground="Desert" if n < 25 else lands[k % 5], region="Invented North" if n % 2 else "Invented South", **more))
    return [spot(NYX, "Invented North", 20.0, kind="region", ground="Desert"), spot(NYX, "Invented South", 170.0, kind="region", ground="Forest")] + out


SPOTS = {"nyx-i": _nyx(), "hurston": [spot(HUR, "Hurston Post %d" % i, i * 31.0, 10.0, ground="Desert") for i in range(11)] + [spot(HUR, D.HOSTILE, 5.0, ground="Desert", town="Millbrook")],
         "yela": [spot(YELA, "Yela Post %d" % i, i * 70.0) for i in range(5)] + [spot(YELA, "Old Mill", 33.0)],
         "lyria": [spot(LYRIA, "Lyria Post %d" % i, i * 80.0, ground=g) for i, g in enumerate(("Snow", "Mountains", None, "Snow"))] + [spot(LYRIA, "Lorville Copy", 12.0, kind="landing zone", ground="City")]}
BODY = {"nyx-i": NYX, "hurston": HUR, "yela": YELA, "lyria": LYRIA}
WHERE = {(k, s.name): s for k, v in SPOTS.items() for s in v}


def catalog(spots=None):
    return {"rev": "invented", "still": [{"name": "Levski", "system": "Nyx", "say": "no day or night there"}, {"name": "Fuego", "system": "Pyro", "say": "it does not turn"}], "bodies": [
        dict({"key": k, "name": SITES.bodies[k]["name"], "system": SITES.bodies[k]["system"], "turn_ms": DL._turn_ms(SITES.bodies[k]), "places": [entry(SITES.bodies[k], s) for s in v]},
             **({"g": "Desert"} if k == "hurston" and spots is None else {})) for k, v in (spots or SPOTS).items()]}


def own(key, s, why, job=None, now=T0, shift=0.0, known=True):
    """A row of the user's own, as `daylight.view` sends it."""
    body = SITES.bodies[key]
    ground, town = (s.ground, s.sub) if known else (None, None)
    x = {"body": key, "noon_ms": DL._next_ms(body, s.lon, 0.0, math.floor(now * 1000), shift), "place": s.place if known else None, "name": s.name, "sub": " · ".join(t for t in (town, ground) if t) or None, "ground": ground,
         "why": why, "job": job, "contract": None, "contracts": []}
    return dict(x, **(DL.light(body, s, now, shift)[0] if s.angles else DL.no_light()))


def model(rows=(), body="nyx-i", why=None, trust="worked_out", shift=0.0, keys=None):
    one = lambda k: TRUST[trust] if k == "nyx-i" else TRUST["unchecked"]
    return {"view": "daylight", "start": {"body": body, "name": SITES.bodies[body]["name"], "why": why}, "rows": list(rows),
            "clocks": {k: {"shift_ms": int(round(shift * MIN)), "trust": one(k)} for k in (keys or BODY)}}


HOOK = r"""
(() => {
  const d = window.__day, rf = window.fetch;
  d.cat = null; d.views = [];
  window.fetch = (url, opt) => {
    const u = String(url), a = u === "/api/catalog/daylight" && d.cat ? d.cat : u === "/api/view" && d.views.length ? d.views.shift() : null;
    if (!a) return rf(url, opt);
    d.all.push(((opt && opt.method) || "GET") + " " + u + (opt && opt.body ? " " + opt.body : ""));
    return a === "wait" ? new Promise(() => {}) : Promise.resolve(new Response(JSON.stringify(a[1]), { status: a[0], headers: { "Content-Type": "application/json" } }));
  };
  const f = d.feed;
  d.feed = async () => { const g = window.__trk, e = g.edit; g.edit = (p) => { p = e(p); if (p.board && p.board.view.name === "daylight") p.board.view.picked = true; g.edit = e; return p; }; await f(); };
})();
"""
READ = r"""
(() => {
  const R = document.querySelector(".ds"), vis = (n) => !!n && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== "hidden", tx = (n) => (n ? n.textContent : null);
  if (!R) return { empty: tx(document.querySelector("#view-host .empty__t")), kind: tx(document.querySelector("#view-host .act__kind")) };
  const q = (s) => R.querySelector(s), all = (s) => Array.from(R.querySelectorAll(s)), r1 = (x) => Math.round(x * 10) / 10;
  const row = (n) => { const b = n.querySelector(".day__bar").getBoundingClientRect(), t = n.querySelector(".ds__town"), m = n.querySelector(".dm").getAttribute("class");
    return { name: tx(n.querySelector(".day__n")), tag: tx(n.querySelector(".ds__tag")), state: m.replace("dm dm--", ""), word: tx(n.querySelector(".day__word")), clock: tx(n.querySelector(".day__clock")), local: vis(n.querySelector(".ds__loc")) ? tx(n.querySelector(".ds__loc b")) : null,
      ground: tx(n.querySelector(".ds__g")), woods: !!n.querySelector(".ds__gi--trees"), quiet: vis(t) ? tx(t) : null, tip: t && t.title, trees: tx(n.querySelector(".ds__tr")), open: tx(n.querySelector(".ds__open")), kid: !!n.closest(".ds__kids"), big: n.classList.contains("ds__row--big"),
      bar: [r1(b.left), r1(b.right)], h: r1(n.getBoundingClientRect().height), seen: vis(n), parts: Array.from(n.querySelectorAll(".day__bar > i"), (i) => [i.className, +i.style.getPropertyValue("--a"), +i.style.getPropertyValue("--z")]), ticks: n.querySelectorAll(".day__tick").length }; };
  const S = q(".ds__scroll"), V = document.getElementById("view"), out = { wide: vis(q(".ds__about")), over: V.classList.contains("is-over"), body: vis(q(".ds__body")) ? tx(q(".ds__body")) : null, trust: vis(q(".ds__trust")) ? tx(q(".ds__trust")) : null, checked: !!q(".ds__trust--checked"),
    whole: tx(q(".ds__whole")), day: vis(q(".ds__day")) ? tx(q(".ds__day")) : null, ask: all(".day__ask > *").filter(vis).map(tx), on: all(".dsp__b.is-on").map(tx), marks: all(".dsp__b").map(tx).filter((t) => t.includes(" · ")), bodies: all(".dsp__b").length, notes: all(".dsp__note").filter(vis).map(tx),
    chips: all(".ds__bar .seg:not(.ds__gf) .seg__b").map((n) => tx(n) + (n.querySelector("input").checked ? "*" : "")), grounds: all(".ds__gf .seg__b").map((n) => tx(n) + (n.querySelector("input").checked ? "*" : "")), found: vis(q(".ds__found")) ? tx(q(".ds__found")) : null, none: tx(q(".ds__none")),
    heads: all(".ds__hh .cap").map((n) => [n.firstChild.data, tx(n.querySelector(".day__cnt"))]), more: all(".ds__more").map(tx), plus: all(".ds__plus").filter(vis).map(tx), state: tx(q(".vfail__t")), why: tx(q(".vfail__sub")), again: vis(q(".otab__state .pbtn")),
    own: all(".ds__own > .ds__row").map(row), rows: S && S.isConnected ? Array.from(S.querySelectorAll(".ds__row"), row) : [], top: S ? S.scrollTop : 0, list: S && S.isConnected ? [r1(S.getBoundingClientRect().top), S.clientHeight] : null, axis: all(".ds__ax .day__axis > span").map(tx), q: q(".dsp__find input") ? q(".dsp__find input").value : null };
  if (S && S.isConnected) { const s = S.getBoundingClientRect(); out.sight = Array.from(S.querySelectorAll(".ds__row")).filter((n) => { const b = n.getBoundingClientRect(); return b.top >= s.top - 1 && b.bottom <= s.bottom + 1; }).length; }
  // no text under 18 px, no text past its box but the quiet line and the names, no part over another, nothing past the section
  let small = 99; const cut = [], bad = [], box = R.getBoundingClientRect();
  for (const n of R.querySelectorAll("*")) {
    if (!vis(n) || n.closest("svg")) continue;
    const b = n.getBoundingClientRect(), mine = Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.data.trim());
    if (b.width && (b.right > box.right + 1 || b.left < box.left - 1)) bad.push("past " + n.className);
    if (!mine && n.tagName !== "INPUT") continue;
    small = Math.min(small, parseFloat(getComputedStyle(n).fontSize));
    if (n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).display !== "inline") cut.push(String(n.className || n.parentNode.className).split(" ")[0] + ": " + tx(n).slice(0, 60));
    if (n.tagName === "INPUT" && n.type === "text") { const c = document.createElement("canvas").getContext("2d"); c.font = getComputedStyle(n).font; if (c.measureText(n.placeholder).width > n.clientWidth) cut.push("find"); }
  }
  for (const v of all(".day__v, .ds__t, .ds__nl, .ds__u, .dsp__sys, .ds__bar, .ds__at")) {
    if (!vis(v)) continue;
    const k = Array.from(v.children).filter(vis).map((n) => n.getBoundingClientRect());
    for (let i = 0; i < k.length; i++) for (let j = 0; j < i; j++) if (Math.min(k[i].right, k[j].right) - Math.max(k[i].left, k[j].left) > 1 && Math.min(k[i].bottom, k[j].bottom) - Math.max(k[i].top, k[j].top) > 3) bad.push("over " + v.className + ": " + tx(v).slice(0, 40));
  }
  for (const v of all(".day__word, .day__clock, .ds__loc, .ds__g")) if (vis(v) && v.scrollWidth > v.clientWidth + 1 && getComputedStyle(v).display !== "inline") bad.push("cut " + tx(v));
  out.small = small; out.cut = Array.from(new Set(cut)); out.bad = Array.from(new Set(bad)); out.tall = R.scrollHeight - R.clientHeight;
  return out;
})()
"""


def scene(settings=None):
    sc, ends = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=None, settings=settings), []
    ends.append(sc.stop)
    try:
        sc.start()
        edge = T.Edge(T.find_edge())
        ends.append(edge.close)
        page = edge.new_page(sc.url, before=(T.GUARD, T.TRK_FEED, F.FEED, D.HOOK, HOOK))
        ends.append(page.close)
        page.call("Page.bringToFront")
        if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        return page, ends
    except BaseException:
        for f in reversed(ends):
            f()
        raise


@browser_gate.real_browser
class _Page(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.page, ends = scene()
        for f in ends:
            cls.addClassCleanup(f)
        cls.travel = D.cases()["travel"][1]

    def setUp(self):
        self.t = T0
        self.reload()

    def reload(self):
        """A page as it is on its first opening: nothing picked, no places read."""
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("!!window.__day && document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20))
        self.js("window.__trk.errs = []; window.__guard.markup = []; window.__day.now = %d" % (T0 * 1000))
        self.block, self.catalog = None, CAT
        self.frame("P-off")

    def tearDown(self):
        self.assertEqual(self.js("window.__trk.errs"), [], "no error on the page")
        self.assertEqual(self.js("window.__guard.markup"), [], "no markup from text")

    def js(self, s):
        return self.page.js(s)

    frame = D._Page.frame
    key = D._Page.key

    def show(self, m=None, read=True, answer=None):
        """A message with the section shown (the first one fetches the places: `answer`, else the catalog)."""
        m = m or model()
        self.js("window.__day.cat = %s; window.__day.block = %s; window.__day.show('daylight', %s, %s)" % (
            json.dumps(answer or [200, self.catalog]), json.dumps(self.block), json.dumps(m), json.dumps({"readouts": dict(BF.sdk(), balance="1,234,567")})))
        if read and not answer:
            self.assertTrue(self.page.wait("!!document.querySelector('.ds__ax') || !!document.querySelector('.ds__none') || !!document.querySelector('.empty')", 5), "the places are drawn")
        return self.go()

    def other(self):
        self.js("window.__day.block = %s; window.__day.show('travel', %s, {readouts: null})" % (json.dumps(self.block), json.dumps(dict(self.travel, free=None)).replace('"NOW-161000"', "0")))

    def go(self, minutes=None):
        """The page's one-second tick, `minutes` after T0, and what is read then."""
        if minutes is not None:
            self.t = T0 + 60.0 * minutes
        self.js("window.__day.go(%d)" % (self.t * 1000))
        return self.js(READ)

    def press(self, css, text, sub=False):
        """A click on the one thing of that class and that text, by the page's own event."""
        self.assertTrue(self.js("(() => { const n = Array.from(document.querySelectorAll(%s)).find((n) => %s); if (n) (n.querySelector('input') || n).click(); return !!n; })()" % (
            json.dumps(css), ("n.textContent.startsWith(%s)" if sub else "n.textContent === %s") % json.dumps(text))), (css, text))
        return self.go()

    def pick(self, name):
        return self.press(".dsp__b", name, True)

    def find(self, text):
        self.js("(() => { const i = document.querySelector('.dsp__find input'); i.focus(); i.value = %s; i.dispatchEvent(new Event('input', { bubbles: true })); })()" % json.dumps(text))
        return self.go()

    def point(self, css=None):
        """The pointer onto the first such thing, or away from everything."""
        x, y = self.page.center(css) if css else (2, 2)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        time.sleep(0.05)


CAT = catalog()
REAL = {(k, s.name): s for k, v in SITES.places.items() for s in v}


def ahead(key, s, now, shift=0.0, unsure=False):
    """(the state, the words, the change with its clock's parts, the local time) of the service for a place."""
    body = SITES.bodies[key]
    x = DL.light(body, s, now, shift)[0]
    if not x["changes"]:
        w = {"day": "Always light", "dusk": "Always twilight", "dawn": "Always twilight", "dark": "Always dark"}[x["state"]]
        return {"dawn": "twilight", "dusk": "twilight"}.get(x["state"], x["state"]), w, "", DL.local_time(body, s.lon, now, shift)
    k, ms = x["changes"][0]
    n = int((ms - math.floor(now * 1000)) // MIN)
    pre = " ".join(p for p in ("light in" if x["state"] == "dark" else "", "under" if n < 1 else "about" if unsure else "") if p)
    look = "twilight" if len(x["changes"]) == 2 and x["state"] in ("dusk", "dawn") else x["state"]      # never fully dark, or never light: dusk and dawn are one
    word = {"day": "Light", "dusk": "Getting dark", "dark": "Dark", "dawn": "Getting light", "twilight": "Twilight"}[look] + ", " + (pre + " " if pre else "") + str(max(1, n)) + (" min left" if look == "day" else " min")
    return look, word, k + " " + clock(ms), DL.local_time(body, s.lon, now, shift)


def clock(ms):
    t = time.localtime(ms / 1000.0)
    return "%d:%02d %s" % (t.tm_hour % 12 or 12, t.tm_min, "AM" if t.tm_hour < 12 else "PM")


def read4(r):
    return r["state"], r["word"], r["clock"], r["local"]


class TheShape(unittest.TestCase):
    def test_the_view_is_in_the_services_list_and_the_invented_model_has_its_keys(self):
        self.assertIn("daylight", plan.VIEWS)
        self.assertEqual(plan.VIEWS.index("daylight"), plan.VIEWS.index("travel") + 1)
        real = json.loads(DL.catalog(SITES)[0])
        known = {k for b in real["bodies"] for p in b["places"] for k in p} | {"t", "m"}
        self.assertLessEqual({k for b in CAT["bodies"] for p in b["places"] for k in p}, known)
        self.assertEqual(set(real) | {"rev"}, set(CAT))
        self.assertEqual([len(v) for v in SPOTS.values()], [117, 12, 6, 5])


@F.NEEDS_EDGE
class Opens(_Page):
    def test_the_body_it_opens_on(self):
        self.assertEqual(self.show()["body"], "Nyx I", "with no reason: Nyx I")
        for why in ("heading", "here", "job", "last"):
            self.other()
            got = self.show(model(body="hurston", why=why))
            self.assertEqual((got["body"], got["on"]), ("Hurston", ["Hurston"]), why)
        self.pick("Yela")
        self.other()
        self.assertEqual(self.show()["body"], "Yela", "no reason: the last one picked on this page, not the last one shown")
        self.other()
        self.assertEqual(self.show(model(body="hurston", why="here"))["body"], "Hurston", "a reason goes before a pick made earlier")

    def test_no_message_changes_what_is_picked(self):
        self.show(model(body="hurston", why="here"))
        self.pick("Nyx I")
        self.press(".ds__bar .seg__b", "All", True)
        self.press(".ds__gf .seg__b", "Desert")
        self.js("document.querySelector('.ds__scroll').scrollTop = 200")
        was = self.go()
        for m in (model(body="yela", why="heading"), model([own("yela", SPOTS["yela"][0], "here")], "yela", "here", "checked")):
            got = self.show(m)
            self.assertEqual([got[k] for k in ("body", "chips", "grounds", "top")], [was[k] for k in ("body", "chips", "grounds", "top")])
        self.assertEqual(got["marks"], ["Yela · here"])
        self.assertEqual(self.find("town 03")["found"][:2], "13")
        self.assertEqual(self.show(model(body="hurston", why="here"))["q"], "town 03", "nor what is typed")
        self.assertEqual([x for x in self.js("window.__day.all") if "catalog" in x], ["GET /api/catalog/daylight"], "one request for the places, none of time or of a pick")

    def test_from_show_a_view_and_back_to_live(self):
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#panel .pick__t'), (n) => n.textContent).slice(0, 3)"), ["Now", "Travel", "Daylight"])
        self.assertTrue(self.js("!!document.getElementById('i-sun') && document.querySelector('.pick[data-view=daylight] use').getAttribute('href').endsWith('i-sun')"))
        self.js("window.__day.views = [[200, { ok: true }], [200, { ok: true }]]")
        self.js("document.querySelector('.pick[data-view=daylight]').click()")
        self.assertEqual(self.js("window.__day.all.pop()"), 'POST /api/view {"view":"daylight"}')
        self.show()
        self.assertEqual(self.js("[document.getElementById('pickbar').hidden, document.getElementById('pickbar-view').textContent]"), [False, "Daylight"])

    def test_no_clock_for_any_planet(self):
        got = self.show({"view": "daylight", "unavailable": True})
        self.assertEqual((got["empty"], got["kind"]), ("No clock for any planet", "Daylight"))


# real places: 11 with one light for good or a gap in their changes, by body, with others beside them
def _some():
    out = {}
    for k in ("hurston", "microtech", "yela", "nyx-i"):
        v = SITES.places[k]
        odd = [s for s in v if any(a is None for a in s.angles.values())][:7]
        plain = [s for s in v if s not in odd and s.kind != "region"]
        out[k] = odd + plain[::max(1, len(plain) // (11 - len(odd)))][:11 - len(odd)]
    return out


@F.NEEDS_EDGE
class Light(_Page):
    def test_forty_places_at_six_moments_are_the_services(self):
        some = _some()
        self.assertEqual(sum(map(len, some.values())), 44)
        self.assertEqual({sum(a is None for a in s.angles.values()) for v in some.values() for s in v}, {0, 2, 4}, "gaps, and one light for good")
        self.catalog = catalog({k: [SimpleNamespace(**dict({n: getattr(s, n) for n in ("place", "name", "sub", "kind", "hall", "hostile", "ground", "region", "trees", "mixed", "lon", "lat", "angles")}, more={})) for s in v] for k, v in some.items()})
        n, seen = 0, set()
        for shift, trust in ((0.0, "worked_out"), (-12.0, "checked"), (7.3, "unchecked")):
            self.show(model(trust=trust, shift=shift, keys=some))
            for k, spots in some.items():
                self.pick(SITES.bodies[k]["name"])
                for m in (0, 0.997) if shift else (0, 21.5, 47.25, 88, 131, 3000.4):
                    rows = {r["name"]: read4(r) for r in self.go(m)["rows"]}
                    for s in spots:
                        want = ahead(k, s, self.t, shift, unsure=trust == "unchecked" or k != "nyx-i")
                        self.assertEqual(rows[s.name], want, (k, s.name, shift, m))
                        n, seen = n + 1, seen | {want[0]}
        self.assertEqual((n, seen), (440, {"day", "dusk", "dark", "dawn", "twilight"}))

    def test_a_night_that_never_gets_fully_dark(self):
        """HDSF-Ishmael on Hurston: "Getting dark, about 24 min" stood beside its sunrise."""
        s, m = REAL["hurston", "HDSF-Ishmael"], model(keys=("hurston",))
        self.catalog = catalog({"hurston": [SimpleNamespace(**dict({k: getattr(s, k) for k in ("place", "name", "sub", "kind", "hall", "hostile", "ground", "region", "trees", "mixed", "lon", "lat", "angles")}, more={}))]})
        self.assertEqual([a is None for a in (s.angles[k] for k in DL.CHANGES)], [True, False, False, True])
        rise = dict(map(tuple, DL.light(HUR, s, T0)[0]["changes"]))["sunrise"]
        set_ = [ms - DL._turn_ms(HUR) if ms > rise else ms for k, ms in DL.light(HUR, s, T0)[0]["changes"] if k == "sunset"][0]
        self.show(m)
        self.pick("Hurston")
        seen = set()
        for part in (0.02, 0.45, 0.55, 0.9):                             # of the time from the sunset to the sunrise: its middle is where the state turns
            at = set_ + part * (rise - set_)
            r = self.go((at - T0 * 1000) / MIN)["rows"][0]
            seen.add(DL.light(HUR, s, self.t)[0]["state"])
            self.assertEqual((r["state"], r["word"], r["clock"]), ("twilight", "Twilight, about %d min" % int((rise - at) // MIN), "sunrise " + clock(rise)), part)
            self.assertEqual({c for c, a, z in r["parts"]}, {"is-day is-flat", "is-dusk is-flat"} if DL.light(HUR, s, self.t)[0]["state"] == "dusk" else {"is-dawn is-flat", "is-day is-flat", "is-dusk is-flat"})
        self.assertEqual(seen, {"dusk", "dawn"})

    def test_the_bar_of_a_search_is_three_hours_and_a_turn_is_repeated(self):
        self.show()
        got = self.find("yela post")                                      # 109 min a turn
        self.assertEqual(len(got["rows"]), 5)
        for r in got["rows"]:
            s, k = WHERE["yela", r["name"]], []
            for name, ms in DL.light(YELA, s, T0)[0]["changes"]:
                while ms < T0 * 1000 + 180 * MIN:
                    k.append((ms, name))
                    ms += DL._turn_ms(YELA)
            edges = sorted(k)
            self.assertGreater(len(edges), 4)
            end = max(z for _, a, z in r["parts"])
            lit = [i for i, (_, name) in enumerate(edges) if name == "dark"]
            last = 1.0 if edges[-1][1] != "dark" else (edges[lit[-1]][0] - T0 * 1000) / (180 * MIN)
            self.assertAlmostEqual(end, last, 3, (r["name"], edges))
        self.assertEqual(self.find("")["found"], None)
        for body, least in (("Yela", 2), ("Lyria", 2), ("Nyx I", 3)):
            self.assertGreaterEqual(len(self.pick(body)["axis"]), least, "hours stand over the bars of %s" % body)

    def test_the_users_rows_are_the_places(self):
        s, m = WHERE["nyx-i", "Hall 03"], WHERE["nyx-i", "Site 07"]
        self.catalog = CAT
        got = self.show(model([own("nyx-i", s, "here", shift=5.0), own("nyx-i", m, "job", "An invented job", shift=5.0)], why="here", shift=5.0))
        self.assertEqual([(r["name"], r["tag"]) + read4(r) for r in got["own"]], [("Hall 03", "You are here") + ahead("nyx-i", s, T0, 5.0), ("Site 07", "Job") + ahead("nyx-i", m, T0, 5.0)])
        self.assertEqual((got["own"][1]["quiet"], got["own"][1]["trees"]), ("scattered trees · An invented job · " + m.sub, "scattered trees"))


@F.NEEDS_EDGE
class Order(_Page):
    def test_the_groups_and_their_counts(self):
        self.show()
        got = self.press(".ds__bar .seg__b", "All", True)
        self.assertEqual(got["heads"], [["In light", "70 places, the most light left first"], ["Dark", "45 places, the first to get light first"]], "of all, not of the drawn")
        self.assertEqual((len(got["rows"]), got["more"]), (60, ["Show 30 more", "Show 15 more"]))
        rows = [dict(DL.light(NYX, s, T0)[0], name=s.name) for s in SPOTS["nyx-i"] if s.kind != "region"]
        want = [r["name"] for r in sorted(rows, key=DL._order)]
        self.assertEqual([r["name"] for r in got["rows"]], want[:30] + want[70:100], "the halls' own order (daylight._order)")
        self.assertEqual({r["state"] != "dark" for r in got["rows"][:30]} | {r["state"] == "dark" for r in got["rows"][30:]}, {True})
        got = self.press(".ds__more", "Show 15 more")
        self.assertEqual(([r["name"] for r in got["rows"]], got["more"]), (want[:30] + want[70:], ["Show 30 more"]))
        got = self.press(".ds__more", "Show 30 more")
        self.assertEqual((len(got["rows"]), got["more"]), (105, ["Show 10 more"]))
        for css, t in ((".ds__bar .seg__b", "Hostile sites"), (".ds__bar .seg__b", "All")):
            got = self.press(css, t, True)
        self.assertEqual(len(got["rows"]), 60, "another chip starts over")

    def test_always_light_then_never_dark_then_the_light_left(self):
        """The real Hurston: the ones with light for good, the ones that never get fully dark, then by the light left; and
        twilight for good last of the light ones (microTech)."""
        self.catalog = json.loads(DL.catalog(SITES)[0])
        self.show(model(keys=SITES.places))
        for key, some in (("hurston", (4, 2, 0)), ("microtech", (0, 4, 1))):
            for minutes in (0, 60):
                kinds, light = {0: [], 1: [], 2: [], 3: []}, []
                for s in SITES.places[key]:
                    x = DL.light(SITES.bodies[key], s, T0 + 60.0 * minutes)[0]
                    at = dict(map(tuple, x["changes"]))
                    if x["state"] != "dark":
                        kinds[2 if "dark" in at else 1 if at else 0 if x["state"] == "day" else 3].append((-at.get("dark", 0), s.name))
                self.assertEqual((len(kinds[0]), len(kinds[1]), len(kinds[3])), some, key)
                want = [n for k in range(4) for _, n in sorted(kinds[k])][:30]
                self.pick(SITES.bodies[key]["name"])
                self.assertEqual([r["name"] for r in self.go(minutes)["rows"]][:len(want)], want, (key, minutes))

    def test_the_halls_are_the_panels_25_in_its_order(self):
        self.show()
        got = self.press(".ds__bar .seg__b", "Guild halls", True)
        rows = [dict(DL.light(NYX, s, T0)[0], name=s.name) for s in SPOTS["nyx-i"] if s.hall]
        self.assertEqual([r["name"] for r in got["rows"]], [r["name"] for r in sorted(rows, key=DL._order)])

    def test_nothing_moves_under_the_pointer(self):
        self.show()
        was = [r["name"] for r in self.press(".ds__bar .seg__b", "Guild halls", True)["rows"]]
        self.point(".ds__row")
        got = self.go(40)
        self.assertEqual([r["name"] for r in got["rows"]], was, "40 min later, the pointer in the list")
        self.assertEqual(read4(got["rows"][0]), ahead("nyx-i", WHERE["nyx-i", was[0]], self.t), "its texts go on")
        self.point()
        now = [r["name"] for r in self.go()["rows"]]
        rows = [dict(DL.light(NYX, s, self.t)[0], name=s.name) for s in SPOTS["nyx-i"] if s.hall]
        self.assertEqual(now, [r["name"] for r in sorted(rows, key=DL._order)], "the pointer gone")
        self.assertNotEqual(now, was)

    def test_a_mouse_left_in_the_list_does_not_hold_it_for_good(self):
        self.show()
        was = [r["name"] for r in self.press(".ds__bar .seg__b", "Guild halls", True)["rows"]]
        self.point(".ds__row")
        self.assertEqual([r["name"] for r in self.go(40)["rows"]], was, "a hand was in it a moment ago")
        self.js("performance.now = ((p) => () => p.call(performance) + 21000)(performance.now)")
        now = [r["name"] for r in self.go()["rows"]]
        rows = [dict(DL.light(NYX, s, self.t)[0], name=s.name) for s in SPOTS["nyx-i"] if s.hall]
        self.assertEqual(now, [r["name"] for r in sorted(rows, key=DL._order)], "21 s later, the pointer still there")
        self.assertNotEqual(now, was)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": self.page.center(".ds__row")[0] + 9, "y": self.page.center(".ds__row")[1]})
        time.sleep(0.05)
        self.assertEqual([r["name"] for r in self.go(40)["rows"]], now, "moved again, it holds again")

    def test_one_group_alone(self):
        self.catalog = catalog({"nyx-i": [s for s in SPOTS["nyx-i"] if s.hall and DL.light(NYX, s, T0)[0]["state"] == "dark"][:2]})
        self.assertEqual(self.show()["heads"], [["In light", "none now"], ["Dark", "2 places, the first to get light first"]])


@F.NEEDS_EDGE
class Picks(_Page):
    ALL = ["Any ground", "No trees", "Desert", "Grass", "Savanna", "Forest"]

    def test_chips_and_the_ground(self):
        got = self.show()
        self.assertEqual((got["chips"], got["grounds"], [r["name"] for r in got["rows"]]), (["Regions2*", "Guild halls25", "Hostile sites45", "All115"], [], sorted(("Invented North", "Invented South"), key=lambda n: DL._order(dict(DL.light(NYX, WHERE["nyx-i", n], T0)[0], name=n)))))
        got = self.press(".ds__bar .seg__b", "Hostile sites", True)
        self.assertEqual(got["grounds"], ["Any ground*"] + self.ALL[1:])
        got = self.press(".ds__gf .seg__b", "Grass")
        self.assertEqual(({r["ground"] for r in got["rows"]}, got["heads"][0][1].split()[0] != "45"), ({"Grass"}, True))
        got = self.press(".ds__bar .seg__b", "All", True)
        self.assertIn("Grass*", got["grounds"], "kept while the list has it")
        got = self.press(".ds__bar .seg__b", "Guild halls", True)
        self.assertEqual((got["grounds"], len(got["rows"])), ([], 25), "the halls stand on one ground")
        self.assertIn("Any ground*", self.press(".ds__bar .seg__b", "All", True)["grounds"])
        got = self.pick("Hurston")
        self.assertEqual((got["chips"], got["grounds"], got["heads"][0][0]), ([], [], "In light"))
        self.assertEqual(self.pick("Lyria")["grounds"], ["Any ground*", "Snow", "Mountains", "City"], "no tree on it: no such chip")

    def test_no_trees(self):
        self.show()
        self.press(".ds__bar .seg__b", "All", True)
        got = self.press(".ds__gf .seg__b", "No trees")
        want = [s for s in SPOTS["nyx-i"] if s.kind != "region" and s.ground in ("Desert", "Grass") and not s.more.get("t")]
        self.assertEqual(sum(int(h[1].split()[0]) for h in got["heads"]), len(want))
        self.assertLessEqual({r["name"] for r in got["rows"]}, {s.name for s in want})
        self.assertEqual({r["trees"] for r in got["rows"]} - {None, "mixed ground"}, set())
        self.assertEqual([g for g in got["grounds"] if g.endswith("*")], ["No trees*"], "one chip at a time")
        got = self.press(".ds__gf .seg__b", "Any ground")
        self.assertEqual(got["heads"][0][1].split()[0], "70")
        self.catalog = json.loads(json.dumps(CAT))
        for p in self.catalog["bodies"][0]["places"]:
            p.pop("t", None)                                               # the catalog before stage G: by Forest and Savanna alone
        self.reload_with(self.catalog)
        self.press(".ds__bar .seg__b", "All", True)
        got = self.press(".ds__gf .seg__b", "No trees")
        self.assertEqual(sum(int(h[1].split()[0]) for h in got["heads"]), sum(s.kind != "region" and s.ground in ("Desert", "Grass") for s in SPOTS["nyx-i"]))

    def reload_with(self, cat):
        self.reload()
        self.catalog = cat
        self.show()

    def test_a_region_opens_to_its_places(self):
        self.show()
        self.js("document.querySelector('.ds__open').click()")
        got = self.go()
        first = [r for r in got["rows"] if not r["kid"]][0]["name"]
        kids = [r for r in got["rows"] if r["kid"]]
        inside = [dict(DL.light(NYX, s, T0)[0], name=s.name) for s in SPOTS["nyx-i"] if s.region == first]
        self.assertEqual([r["name"] for r in kids], [r["name"] for r in sorted(inside, key=DL._order)][:30])
        self.assertEqual({r["ground"] for r in kids}, {None}, "its own line has said it")
        self.assertEqual(self.js("(() => { const g = document.querySelector('.ds__grp').getBoundingClientRect(), s = document.querySelector('.ds__scroll').getBoundingClientRect(); return Math.round(g.top - s.top); })()"), 64, "its line stands under the hours and the head")
        more = [t for t in got["more"]]
        self.assertEqual(more, ["Show %d more" % min(30, len(inside) - 30)])
        self.assertEqual(sum(r["kid"] for r in self.press(".ds__more", more[0])["rows"]), min(60, len(inside)))
        self.js("document.querySelector('.ds__row--region').click()")
        self.assertEqual(sum(r["kid"] for r in self.go()["rows"]), 0)

    def test_the_search_goes_over_every_body(self):
        self.show()
        got = self.find("MILL")
        self.assertEqual((got["found"], got["on"], got["body"]), ("3 places with “MILL” on 3 bodies", [], None))
        by = {r["name"]: r for r in got["rows"]}
        self.assertEqual({n: by[n]["quiet"].split(" · ")[0] for n in by}, {"Millbrook Farm": "Nyx I", "Old Mill": "Yela", D.HOSTILE: "Hurston"}, "a town counts; the body first")
        self.assertEqual((by[D.HOSTILE]["ground"], by["Old Mill"]["ground"]), ("Desert", "Ground ?"), "every line has its ground")
        got = self.press(".ds__bar .pbtn", "Clear")
        self.assertEqual((got["found"], got["q"], got["body"], got["on"]), (None, "", "Nyx I", ["Nyx I"]))
        self.find("mill")
        self.key("Escape")
        self.assertEqual(self.go()["q"], "")
        got = self.find("covalax")
        self.assertEqual((got["found"], got["none"], got["rows"]), ("No place with “covalax”", "No place or town has that in its name.", []))
        got = self.pick("Yela")
        self.assertEqual((got["q"], got["body"], len(got["rows"])), ("", "Yela", 6), "a body picked ends the search")


@F.NEEDS_EDGE
class Words(_Page):
    def test_the_ground_and_the_trees(self):
        self.show()
        by = {r["name"]: r for t in ("All",) for r in self.press(".ds__bar .seg__b", t, True)["rows"]}
        for s in SPOTS["nyx-i"]:
            if s.name in by:
                r, trees = by[s.name], {1: "scattered trees", 2: "trees can grow"}.get(s.more.get("t"))
                self.assertEqual((r["ground"], r["woods"]), (s.ground or "Ground ?", s.ground in ("Forest", "Savanna")), s.name)
                self.assertEqual(r["quiet"], " · ".join(x for x in (trees, "mixed ground" if s.more.get("m") else None, s.sub) if x))
                self.assertEqual(r["tip"], r["quiet"])
        self.assertEqual({by[n]["trees"] for n in by}, {None, "scattered trees", "trees can grow", "mixed ground", "scattered trees · mixed ground", "trees can grow · mixed ground"})
        got = self.pick("Hurston")
        self.assertEqual((got["whole"], {r["ground"] for r in got["rows"]}, got["day"]), ("Desert everywhere", {None}, "A day here is 2 h 29 min. Local time goes by its sun, highest at noon."))
        self.assertIn(D.HOSTILE, [r["name"] for r in got["rows"]], "a name is text")
        self.assertEqual(self.js("(() => { const w = document.querySelector('.ds__whole'), at = (t) => { const r = document.createRange(); r.selectNodeContents(t); return r.getBoundingClientRect().bottom; }; return Math.abs(at(w.lastChild) - at(w.querySelector('.ds__g > span').firstChild)) < 0.6; })()"), True, "one base line")
        got = self.pick("Yela")
        self.assertEqual((got["whole"], {r["ground"] for r in got["rows"]}), ("Ground ?", {None}), "not known for any of its places: once, in the head")
        got = self.pick("Lyria")
        self.assertEqual((got["whole"], sorted(r["ground"] for r in got["rows"])), (None, ["City", "Ground ?", "Mountains", "Snow", "Snow"]))

    def test_the_trust_and_the_buttons(self):
        rows = [own("nyx-i", WHERE["nyx-i", "Hall 03"], "here")]
        for trust, about in (("checked", False), ("worked_out", False), ("unchecked", True)):
            got = self.show(model(rows, why="here", trust=trust))
            self.assertEqual((got["trust"], got["checked"], {" about " in r["word"] for r in got["rows"] + got["own"]}), (TRUST[trust]["text"], trust == "checked", {about}))
        n = int(T0 * 1000)
        self.block = dict(D.block(n, rows, hall=[], ask=D.ask("sunset", "dark", sunset=n)), key="nyx-i", panel=True)
        self.assertEqual(self.show(model(rows, why="here"))["ask"], ["Noted, " + clock(n), "It is dark"])
        self.assertEqual(self.pick("Yela")["ask"], [], "they are Nyx I's")


@F.NEEDS_EDGE
class States(_Page):
    def test_reading_failed_then_good(self):
        rows = [own("nyx-i", WHERE["nyx-i", "Hall 03"], "here"), own("yela", WHERE["yela", "Old Mill"], "job", "x")]
        self.block = dict(D.block(int(T0 * 1000), rows[:1], hall=[]), key="nyx-i", panel=True)
        m = model(rows, why="here")
        got = self.show(m, answer="wait")
        self.assertEqual((got["state"], [r["name"] for r in got["own"]], got["bodies"], got["rows"]), ("Reading the places", ["Hall 03"], 0, []))
        self.assertEqual(read4(got["own"][0]), ahead("nyx-i", WHERE["nyx-i", "Hall 03"], T0), "the user's own row is whole without the places")
        self.reload()
        self.show(m, answer=[503, {"error": "it was not built"}])
        self.assertTrue(self.page.wait("document.querySelector('.vfail__t').textContent === 'The places could not be read'", 5))
        got = self.go()
        self.assertEqual((got["why"], got["again"], [r["name"] for r in got["own"]]), ("it was not built", True, ["Hall 03"]))
        self.js("window.__day.cat = %s" % json.dumps([200, CAT]))
        self.js("document.querySelector('.otab__state .pbtn').click()")
        self.assertTrue(self.page.wait("!!document.querySelector('.ds__ax')", 5))
        self.assertEqual((self.go()["body"], self.go()["bodies"]), ("Nyx I", 4))
        self.reload()
        self.show(m, answer=[200, {"bodies": "x"}])
        self.assertTrue(self.page.wait("!!document.querySelector('.vfail__sub')", 5))
        self.assertEqual(self.js("document.querySelector('.vfail__sub').textContent"), "the answer was not the places")

    def test_the_service_gone_and_a_place_not_known(self):
        n = int(T0 * 1000)
        lost = dict(own("nyx-i", WHERE["nyx-i", "Hall 03"], "job", "Missing Survey Team", known=False), name="Survey Camp", noon_ms=None, **DL.no_light())
        rows = [own("nyx-i", WHERE["nyx-i", "Hall 03"], "here"), lost]
        self.block = dict(D.block(n, rows[:1], hall=[], ask=D.ask("sunset")), key="nyx-i", panel=True)
        got = self.show(model(rows, why="here"))
        self.assertEqual((got["ask"], got["own"][1]["word"], got["own"][1]["quiet"], got["own"][1]["local"]), (["Sun is down"], "Light ?", None, None))
        self.assertTrue(self.js("Array.from(document.querySelectorAll('.ds__town')).some((n) => n.getClientRects().length && n.textContent === 'Missing Survey Team · Its place is not known' && n.title === n.textContent && n.scrollWidth <= n.clientWidth)"))
        self.js("document.body.classList.add('is-offline')")
        try:
            got = self.go(5)
            self.assertEqual((got["ask"], read4(got["own"][0])), ([], ahead("nyx-i", WHERE["nyx-i", "Hall 03"], self.t)), "no button, and the clock goes on")
            self.assertEqual(self.pick("Yela")["body"], "Yela")
        finally:
            self.js("document.body.classList.remove('is-offline')")

    def test_a_catalog_and_a_model_of_wrong_parts(self):
        bad = json.loads(json.dumps(CAT))
        bad["bodies"][0]["places"] += [None, 5, {"n": 7}, {"n": "Odd", "c": "x", "z": {}, "t": 9, "g": 4, "k": "site"}]
        bad["bodies"] += [None, {"key": "x"}, {"key": "y", "name": "Y", "turn_ms": 0}, bad["bodies"][1]]
        bad["still"] = [5, {"name": "Z"}]
        self.catalog = bad
        got = self.show({"view": "daylight", "start": 5, "clocks": [1], "rows": [None, {"name": "x"}, {"name": "y", "why": "here"}]})
        self.assertEqual((got["bodies"], got["body"], got["own"], got["trust"]), (4, "Nyx I", [], "No clock for it"))
        self.assertEqual(self.find("odd")["rows"][0]["word"], "Light ?")


@F.NEEDS_EDGE
class Room(_Page):
    def test_what_fits_in_the_four_frames(self):          # the search field's hint among it: `cut` says "find"
        self.show()
        self.assertEqual(self.js("document.querySelector('.dsp__find input').placeholder"), "A place or town, anywhere", "not \"any body\", which reads as anybody")
        halls = [WHERE["nyx-i", "Hall %02d" % i] for i in (1, 2)]
        long = SimpleNamespace(**dict(vars(halls[1]), name=LONG))
        rows = [own("nyx-i", halls[0], "heading"), own("nyx-i", long, "job", "Track Down Mara Voss"), own("nyx-i", halls[0], "job", "Recover the Stolen Prototype Shield Generators"), own("nyx-i", halls[1], "job", "x"), own("nyx-i", halls[0], "job", "y"), own("nyx-i", halls[1], "job", "z")]
        for n in (0, 2, 4, 6):
            for trust in ("checked", "unchecked"):
                self.show(model(rows[:n], why="here", trust=trust))
                for f in BF.FRAMES:
                    self.frame(f)
                    for chip in ("Regions", "Guild halls"):
                        got, tag = self.press(".ds__bar .seg__b", chip, True), (n, trust, f, chip)
                        self.assertEqual((got["bad"], got["tall"], got["over"]), ([], 0, False), tag)
                        self.assertGreaterEqual(got["small"], 18, tag)
                        self.assertEqual([c for c in got["cut"] if not c.startswith(("ds__town", "day__n"))], [], tag)
                        self.assertEqual(got["wide"], f == "L-off")
                        shown = [r for r in got["own"] if r["seen"]]
                        self.assertEqual((len(shown), got["plus"]), ((min(n, 1), ["+%d more" % (n - 1)] if n > 1 else []) if f.endswith("on") else (min(n, 4), ["+2 more"] if n > 4 else []) if f == "L-off" else (n, [])), tag)
                        self.assertEqual((bool(got["notes"]), bool(got["day"])), (f.endswith("off"),) * 2, tag)
                        if shown and f != "L-off":
                            self.assertLess(max(abs(a - b) for a, b in zip(shown[0]["bar"], got["rows"][0]["bar"])), 1.0, "one column of bars %s" % (tag,))
                        self.assertGreaterEqual(got["sight"], 2, tag)

    def test_the_longest_texts_are_whole(self):
        """`LYRIA` has the longest turn; a dawn that never ends in this catalog gives the longest count."""
        e = lambda name, at: {"p": name.lower(), "n": name, "k": "site", "g": "Mountains", "s": "A Town", "c": at, "z": 0}
        at = lambda minutes: int((T0 * 1000 + minutes * MIN + 30000) % DL._turn_ms(LYRIA))
        self.catalog = {"rev": "x", "still": [], "bodies": [{"key": "lyria", "name": "Lyria", "system": "Stanton", "turn_ms": DL._turn_ms(LYRIA), "places": [
            e("Dawn", [at(-10), at(203), at(210), at(220)]), e("Night", [at(203), at(210), at(220), at(-10)]), e("Day", [at(-20), at(-10), at(203), at(210)]), e("Dusk", [at(210), at(220), at(-10), at(203)])]}]}
        self.show(model(trust="unchecked", keys=("lyria",)))
        for f in BF.FRAMES:
            self.frame(f)
            for m in (0, 118, 122):                                         # a change at 11 PM and later: four figures in its time
                got = self.go(m)
                self.assertEqual(got["bad"], [], (f, m))
        self.assertEqual(sorted(r["word"].split(" about ")[0] for r in self.go(0)["rows"]), ["Dark, light in", "Getting dark,", "Getting light,", "Light,"])

    def test_the_real_places_upright(self):
        self.catalog = json.loads(DL.catalog(SITES)[0])
        mine = [own("nyx-i", REAL["nyx-i", "Covalex Complex U3QN17"], "heading"), own("nyx-i", REAL["nyx-i", "Spinebreak Farm"], "job", "Track Down Mara Voss")]
        ro = dict(BF.sdk(), balance="1,234,567")
        m = model(mine, why="heading", keys=SITES.places)
        self.show(m)
        self.js("window.__day.show('daylight', %s, %s)" % (json.dumps(m), json.dumps({"readouts": ro})))
        got = self.go()
        self.assertEqual((len(got["rows"]), got["sight"]), (8, 8), "all eight regions whole beside two rows of the user's own, the ship's readings shown")
        self.assertLessEqual(max(r["h"] for r in got["rows"]), 73)
        self.frame("L-off")
        self.assertEqual(self.go()["sight"], 8, "and all eight on its side")
        self.assertLess(self.js("(() => { const at = (s) => { const b = document.querySelector(s).getBoundingClientRect(); return b.top + b.height / 2; }; return Math.abs(at('.dsp__sys--first .dsp__b') - at('.dsp__sys--first .dsp__note')); })()"), 6, "Levski's note beside Nyx I, not under it")
        self.frame("P-off")
        self.assertTrue(self.js("(() => { const n = Array.from(document.querySelectorAll('.ds__own .ds__town')).find((n) => n.textContent.startsWith('Track Down')), r = document.createRange(); r.setStart(n.lastChild, 0); r.setEnd(n.lastChild, 'Track Down Mara Voss'.length); return r.getBoundingClientRect().right + 18 <= n.getBoundingClientRect().right; })()"), "the title is whole, the town goes first")
        for body in ("Hurston", "microTech", "Lyria", "Crusader"):
            got = self.pick(body)
            self.assertEqual((got["bad"], [c for c in got["cut"] if not c.startswith("ds__town")]), ([], []), body)
            self.assertLessEqual(max(r["h"] for r in got["rows"]), 67)


# ------------------------------------------------------------------------------------------ the pictures
U3, SPIN, STEF = "Covalex Complex U3QN17", "Spinebreak Farm", LONG


@unittest.skipUnless(os.environ.get("DAYSECTION_CAPTURES"), "pictures only: DAYSECTION_CAPTURES names their folder")
class Captures(_Page):
    """The design's scenes (dashboard/data/design/daylight-section), by its names, with the real places and hours at its moment."""
    look, only = "", os.environ.get("DAYSECTION_ONLY", "").split()

    def mine(self, name, w, job=None, body="nyx-i", shift=0.0):
        return own(body, REAL[body, name], w, job, shift=shift)

    def rows(self, n, shift=0.0):
        two = [self.mine(U3, "heading", shift=shift), self.mine(SPIN, "job", "Track Down Mara Voss", shift=shift)]
        camp = SimpleNamespace(place=None, name="Survey Camp", sub=None, ground=None, lon=0.0, lat=0.0, angles=None)
        return {0: [], 1: [dict(two[0], why="here")], 2: two, 4: [dict(two[0], why="here"), two[1], self.mine(STEF, "job", "Put a Stop to Odell Kerrigan", shift=shift), own("nyx-i", camp, "job", "Missing Survey Team", known=False),
                self.mine("Lorville", "job", "Parts for Lorville", "hurston", shift=shift)]}[n]

    def scenes(self):
        keys = list(SITES.places)
        m = lambda n=2, body="nyx-i", trust="checked", shift=0.0: model(self.rows(n, shift), body, "here" if n else None, trust, shift, keys)
        press = lambda css, t, sub=True: lambda: self.press(css, t, sub)
        chip, body = lambda t: press(".ds__bar .seg__b", t), lambda b: lambda: self.pick(b)
        region = lambda: self.js("Array.from(document.querySelectorAll('.ds__row--region')).find((n) => n.textContent.includes('Planters Claim')).click()")
        sunset = (REAL["nyx-i", U3], DL.light(NYX, REAL["nyx-i", U3], T0)[0])
        near = lambda minutes: minutes + 0.01 - (dict(map(tuple, sunset[1]["changes"]))["sunset"] - T0 * 1000) / MIN      # the shift that puts the sunset there
        asks = lambda noted: D.ask("sunset", "dark", **({"sunset": int(T0 * 1000) - MIN} if noted else {}))
        full, up = ("P-off", "P-on", "L-off", "L-on"), ("P-off",)
        return [("nyx", m(), [], full, None), ("hurston", m(), [body("Hurston")], full, None), ("halls", m(), [chip("Guild halls")], full, None), ("open", m(), [region], full, None), ("unsure", m(trust="unchecked"), [], up, None),
                ("own4", m(4), [], full, None), ("search", m(), [lambda: self.find("mill")], ("P-off", "L-off"), None), ("noted", m(1, shift=near(-2)), [], up, asks(True)), ("ask", m(1, shift=near(4)), [], ("P-off", "L-off"), asks(False)),
                ("all", m(), [chip("All")], up, None), ("hostile", m(), [chip("Hostile sites")], up, None), ("vatra", m(), [body("Vatra")], up, None), ("lyria", m(), [body("Lyria")], up, None), ("nothing", m(), [lambda: self.find("covalax")], up, None), ("failed", m(), [], up, None)]

    def test_the_pictures(self):
        out = Path(os.environ["DAYSECTION_CAPTURES"])
        out.mkdir(parents=True, exist_ok=True)
        self.catalog, lines = json.loads(DL.catalog(SITES)[0]), []
        for tag, m, does, frames, asked in self.scenes():
            if self.only and tag not in self.only:
                continue
            self.reload()
            self.catalog = json.loads(DL.catalog(SITES)[0])
            self.block = dict(D.block(int(T0 * 1000), m["rows"][:1], "checked", hall=[], ask=asked), key="nyx-i", panel=True)
            self.show(m, answer=[503, {"error": "the daylight catalog was not built"}] if tag == "failed" else None)
            time.sleep(0.1)
            for f in does:
                f()
            self.js("document.getElementById('pickbar').hidden = false; document.getElementById('pickbar-view').textContent = 'Daylight'; document.getElementById('pickbar-why').textContent = 'Live would show Travel'")
            for f in frames:
                self.frame(f)
                self.go()
                if tag == "open":
                    self.js("(() => { const s = document.querySelector('.ds__scroll'), g = document.querySelector('.ds__grp'); s.scrollTop = g.offsetTop - 64; })()")
                self.page.screenshot(out / ("%s%s_%s.png" % (tag, self.look, f)))
                got = self.js(READ)
                lines.append({"tag": "%s%s_%s" % (tag, self.look, f), "region": self.js("[document.getElementById('view').clientWidth, document.getElementById('view').clientHeight, document.querySelector('.ds').clientWidth]"), "list": got["list"], "sight": got["sight"] if "sight" in got else None, "rows": len(got["rows"]),
                              "h": sorted({r["h"] for r in got["rows"]}), "small": got["small"], "cut": got["cut"], "bad": got["bad"], "tall": got["tall"], "over": got["over"], "axis": len(got["axis"])})
        with open(out / "measured.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            fh.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))

    def test_the_pictures_in_the_light_look(self):
        page, ends = scene({"theme": {"appearance": "light"}})
        try:
            with unittest.mock.patch.multiple(type(self), page=page, look="-light", only=["nyx", "hurston"]):
                self.test_the_pictures()
        finally:
            for f in reversed(ends):
                f()

    def test_what_a_draw_costs(self):
        """The time of one draw of "All" over every body (a search all names hold) and of one tick, in `measured.jsonl`."""
        self.catalog = json.loads(DL.catalog(SITES)[0])
        self.show(model(self.rows(2), why="here", keys=SITES.places))
        cost = """(() => { const t = [], d = window.__day; let now = d.now; const lay = () => document.querySelector('.ds').getBoundingClientRect().height;
          for (let i = 0; i < 20; i++) { now += %d; const a = performance.now(); d.go(now); lay(); t.push(performance.now() - a); }
          t.sort((a, b) => a - b); return [Math.round(t[10] * 10) / 10, Math.round(t[19] * 10) / 10, document.querySelectorAll('.ds__scroll .ds__row').length]; })()"""
        out = {}
        for tag, does in (("all of Nyx I", lambda: self.press(".ds__bar .seg__b", "All", True)), ("every body's places with an e", lambda: self.find("e"))):
            does()
            out[tag] = {"places": sum(int(h[1].split()[0]) for h in self.go()["heads"]), "a new order, median and most of 20, ms, rows": self.js(cost % MIN), "a second": self.js(cost % 1000)}
        with open(Path(os.environ["DAYSECTION_CAPTURES"]) / "measured.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"cost": out}) + "\n")


if __name__ == "__main__":
    unittest.main()
