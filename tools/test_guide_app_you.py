"""Tests of SC Guide's You views (plan T854, stage S3; T893), on the fixture's store and mutated copies of it.

    python -m unittest discover -s tools -p "test_guide_app_you.py"

Every browser starts through tools/guide_app_support.py (tools/headless.py); the browser classes skip, saying
so, while StarCitizen.exe runs or when no browser is found. Each class builds one fixture tree; a test that
changes a data file puts the old bytes back after it (Views.mut).
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import guide_app_support as G

PAYLOAD = "<img src=x onerror=window.__x=1>"
ROUTES = ["#/now", "#/plans", "#/plans/objective:haul", "#/plans/objective:wait", "#/journal", "#/journal/2027-01-09",
          "#/hangar", "#/notes", "#/notes/note:n-mining-1"]
YOU = ["now", "plans", "journal", "hangar", "notes"]

SHOWN_JS = r"""(function(){var h=document.querySelector('main.main:not([hidden])');return h;})()"""


def browser_skip():
    if G.game_running():
        return "StarCitizen.exe is running: browser tests wait until the game is closed"
    if not G.find_browser():
        return "no Edge or Chrome found"
    return None


def knowns(v):
    """Every `known` object in a value (the facts R-A13 wants a mark beside)."""
    out = []
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "known" and isinstance(x, dict) and x.get("kind"):
                out.append(x)
            else:
                out.extend(knowns(x))
    elif isinstance(v, list):
        for x in v:
            out.extend(knowns(x))
    return out


def needs_rows(needs):
    """The needs table computed in Python: [material, need, held, at quality, status]."""
    rows = []
    for n in needs:
        need = "%s SCU%s" % (n["need_scu"], " at %d+" % n["min_quality"] if n.get("min_quality") is not None else "")
        qs = [l["q"] for l in n.get("lots", []) if isinstance(l.get("q"), (int, float))]
        if n.get("held_scu") is None:
            rows.append([n["ore"][1], need, "?", "?", "Not known"])
            continue
        h, w = float(n["held_scu"]), float(n["need_scu"])
        st = "Covered" if h >= w else "Short %.2f" % (w - h)
        rows.append([n["ore"][1], need, "%s SCU" % n["held_scu"], ("{:,}".format(max(qs)) if qs else "?"), st])
    return rows


class Base(unittest.TestCase):
    store = True
    size = G.SIZES["L"]

    @classmethod
    def setUpClass(cls):
        why = browser_skip()
        if why:
            raise unittest.SkipTest(why)
        cls.tmp = Path(tempfile.mkdtemp(prefix="scg-you-"))
        cls.page = G.fixture_tree(cls.tmp, store=cls.store)
        cls.live = G.data_dir(cls.tmp)
        cls.user = G.read_file(cls.live / "user.js") if cls.store else None
        cls.b = G.Browser(cls.page, size=cls.size)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.b.close()
        finally:
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.saved = {}
        self.b.set_size(*self.size)

    def tearDown(self):
        for p, raw in self.saved.items():
            p.write_bytes(raw)
        for p in list(self.live.iterdir()):
            if p.name.startswith("zz") or (p.parent.name == "ptu"):
                pass

    def mut(self, file, fn):
        for p in (self.live / file, self.live / "manifest.js"):
            if p not in self.saved:
                self.saved[p] = p.read_bytes()
        G.mutate(self.tmp, file, fn)

    def go(self, route, wait=1.0):
        self.b.open(route)
        self.b.settle(wait)

    def js(self, expr):
        return self.b.eval(expr)

    def text(self, sel):
        return self.js("(function(){var h=document.querySelector('main.main:not([hidden])');var e=h&&h.querySelector(%s);"
                       "return e?e.innerText:null})()" % json.dumps(sel))

    def count(self, sel):
        return self.js("(function(){var h=document.querySelector('main.main:not([hidden])');"
                       "return h?h.querySelectorAll(%s).length:-1})()" % json.dumps(sel))

    def no_errors(self):
        errs = [e for e in self.b.errors() if "ptu/" not in str(e) and "status.js" not in str(e)]
        self.assertEqual(errs, [], errs)


class Views(Base):
    """Each view against values computed from the same files, and each state."""

    def test_now(self):
        self.go("#/now")
        u = self.user
        cur = [o for o in u["objectives"] if o["id"] == u["now"]["objective"]][0]
        self.assertEqual(self.text(".next"), cur["next_step"].strip())
        rows = self.js("Array.from(document.querySelectorAll('main.main:not([hidden]) table.needs tbody tr')).map("
                       "function(r){return Array.from(r.cells).map(function(c){return c.innerText.trim()})})")
        self.assertEqual(rows, needs_rows(cur["needs"]))
        self.assertEqual(self.count(".now > .pane:nth-child(2) .q"), len(u["now"]["asks"]))
        done = sum(1 for o in u["objectives"] if o["status"] == "done")
        self.assertEqual(self.text("[data-count]"), "%d done · 0 set aside" % done)
        others = [o for o in u["objectives"] if o is not cur and o["status"] != "done"][:5]
        self.assertEqual(self.count(".now > .pane:nth-child(2) .lines > li") - 1, len(others))
        self.assertEqual(self.text("[data-balance]"), "{:,} aUEC".format(u["balance"]["auec"]))
        label = u["now"]["orders"][0]["label"]
        self.assertEqual(self.text(".olabel"), label)                       # whole outside a list row
        self.assertIn("2:30 PM", self.text(".now > .pane:nth-child(3) .end"))  # a clock time, not a countdown
        self.assertEqual(self.count("a[data-open=plan]"), 1)
        self.no_errors()

    def test_marks_beside_every_known(self):
        """R-A13: every known of user.js has a mark element where its fact is drawn (Hangar and Now)."""
        u = self.user
        self.go("#/hangar")
        hk = knowns(u["hangar"]) + [u["balance"]["known"]]
        self.assertEqual(self.count(".mk"), len(hk))
        cells = self.js("Array.from(document.querySelectorAll('main.main:not([hidden]) table:not(.hg-orders) tbody tr')).map("
                        "function(r){return !!r.cells[r.cells.length-1].querySelector('.mk')})")
        self.assertTrue(cells and all(cells), cells)
        self.go("#/now")
        nk = knowns(u["now"]["orders"]) + [u["balance"]["known"]] + [s["known"] for s in u["hangar"]["ships"]
                                                                         if s["ship"] in [x["ship"] for x in u["now"]["ships"]]]
        self.assertEqual(self.count(".now > .pane:not(:first-child) .mk"), len(nk))

    def test_now_states(self):
        def none(v):
            v["now"].pop("objective", None)
            v["now"]["orders"] = []
            v["now"]["asks"] = []
            v["now"]["ships"][0]["at"] = []
        self.mut("user.js", none)
        self.go("#/now")
        self.assertEqual(self.count("[data-empty=objective]"), 1)
        self.assertEqual(self.count("[data-empty=orders]"), 1)
        self.assertEqual(self.count(".q"), 0)
        self.assertEqual(self.count(".now > .pane:nth-child(4) .lines .unk"), 1)    # a ship with no place: "?"
        self.assertEqual(self.count(".next"), 0)

    def test_plans_list(self):
        self.go("#/plans")
        u = self.user
        want = {"cur": sum(o["status"] == "in_progress" for o in u["objectives"]),
                "plan": sum(o["status"] == "planned" for o in u["objectives"]),
                "hold": sum(o["status"] == "blocked" and o["chip"] != "Set aside" for o in u["objectives"])}
        for g, n in want.items():
            self.assertEqual(self.count("[data-group=%s] .row" % g), n, g)
        done = sum(o["status"] == "done" for o in u["objectives"])
        self.assertEqual(self.text("[data-fold=done]"), "Done · %d" % done)
        self.assertEqual(self.count("[data-group=done]"), 0)
        self.js("document.querySelector('main.main:not([hidden]) [data-fold=done]').click()")
        self.b.settle(0.3)
        self.assertEqual(self.count("[data-group=done] .row"), done)
        cut = self.js("(function(){var e=document.querySelector('main.main:not([hidden]) [data-route=\"objective:haul\"] .row__name');"
                      "return [e.scrollWidth>e.clientWidth, getComputedStyle(e).textOverflow]})()")
        self.assertEqual(cut, [True, "ellipsis"])                         # the 400-character title, cut in its row

    def test_plan_document(self):
        self.go("#/plans/objective:craft")
        plans = G.read_file(self.live / "plans.js")["plans"]
        heads = [b for b in plans[0]["blocks"] if "h" in b]
        self.assertEqual(self.count(".toc a"), len(heads))
        self.assertEqual(self.count(".doctabs a"), len(heads))
        self.assertEqual(self.count("[data-summary]"), 1)
        self.assertEqual(self.count("table.needs"), 1)                    # live needs (objective)
        self.assertEqual(self.count("table.live-bps"), 1)                 # live needs (blueprints)
        self.assertEqual(self.count("table.live-standing"), 1)            # live standing
        self.assertEqual(self.count("[data-live=reach]"), 1)
        self.assertEqual(self.count(".plan-doc .q"), 1)                   # the ask block
        self.assertEqual(self.count("[data-newer]"), 0)
        self.go("#/plans/objective:haul")
        whole = self.js("(function(){var e=document.querySelector('main.main:not([hidden]) [data-title]');"
                        "return [e.innerText.length, e.scrollWidth<=e.clientWidth+1]})()")
        long = [o for o in self.user["objectives"] if o["id"] == "haul"][0]["title"]
        self.assertGreaterEqual(len(long), 400)
        self.assertEqual(whole, [len(long.strip()), True])               # the 400-character title, whole in its document

    def test_unknown_blocks_say_newer(self):
        self.mut("plans.js", lambda v: v["plans"][0]["blocks"].extend([{"zzz": ["x"]}, {"live": "zzz"}]))
        self.go("#/plans/plan:rifle")
        self.assertEqual(self.count("[data-newer]"), 2)

    def test_plan_without_document_and_no_lots(self):
        self.go("#/plans/objective:wait")
        self.assertEqual(self.count("[data-nodoc]"), 1)

        def nolots(v):
            o = [x for x in v["objectives"] if x["id"] == "wait"][0]
            o["needs"] = [{"ore": ["ore:ferrite", "Ferrite"], "need_scu": "1.0", "held_scu": "0.00", "lots": []}]
        self.mut("user.js", nolots)
        self.go("#/plans/objective:wait")
        self.assertEqual(self.count("[data-nolots]"), 1)
        self.assertEqual(self.text("[data-nolots]"), "No lots held: nothing to compare.")

    def test_journal_days_and_filters(self):
        self.go("#/journal", 1.5)
        days = []
        for m in self.user["journal"]:
            days += G.read_file(self.live / (m["file"] + ".js"))["days"]
        got = self.js("Array.from(document.querySelectorAll('main.main:not([hidden]) .row.cols-days')).map("
                      "function(r){return [r.getAttribute('data-day'), r.querySelector('.r').innerText]})")
        self.assertEqual(got, [[d["day"], "%d entr%s" % (len(d["entries"]), "y" if len(d["entries"]) == 1 else "ies")] for d in days])
        self.js("(function(){var s=document.querySelector('main.main:not([hidden]) [data-f=kind]');s.value='decision';"
                "s.dispatchEvent(new Event('change'))})()")
        self.b.settle(0.5)
        self.assertEqual(self.count(".row.cols-days"), 1)
        self.js("(function(){var s=document.querySelector('main.main:not([hidden]) [data-f=q]');s.value='zzq';"
                "s.dispatchEvent(new Event('input'))})()")
        self.b.settle(0.5)
        self.assertEqual(self.count(".row.cols-days"), 0)
        msg = self.text("[data-nomatch]")
        self.assertIn("the kind “decision”", msg)
        self.assertIn("the text “zzq”", msg)

    def test_journal_day(self):
        self.go("#/journal/2027-01-09")
        day = [d for d in G.read_file(self.live / "journal.2027-01.js")["days"] if d["day"] == "2027-01-09"][0]
        ids = self.js("Array.from(document.querySelectorAll('main.main:not([hidden]) .ent')).map(function(e){return e.getAttribute('data-entry')})")
        self.assertEqual(ids, [e["id"] for e in reversed(day["entries"])])  # newest first
        self.assertIn("8:34 AM to 10:03 AM", self.text(".ent:last-child .ent__h"))
        self.go("#/journal/entry:j-20261230-1")
        self.assertEqual(self.count("[data-entry=j-20261230-1]"), 1)

    def test_eight_marks_stay_whole(self):
        para = ["Start. "]
        for i in range(8):
            para += [["m", ["seen", "you", "ref", "game", "inf"][i % 5], "a detail %d" % i], " then more words, "]

        def add(v):
            v["days"][0]["entries"].append({"id": "j-20270110-9", "kind": "session", "title": ["Eight marks."],
                                            "body": [{"p": para}], "refs": []})
        self.mut("journal.2027-01.js", add)
        for size in ("P", "L"):
            self.b.set_size(*G.SIZES[size])
            self.go("#/journal/2027-01-10")
            lines = self.js("Array.from(document.querySelectorAll('main.main:not([hidden]) [data-entry=j-20270110-9] .mk')).map("
                            "function(m){var r=m.getClientRects();return r.length})")
            self.assertEqual(lines, [1] * 8, size)

    def test_hangar_parts(self):
        self.go("#/hangar")
        h = self.user["hangar"]
        for cls, key in (("hg-ships", "ships"), ("hg-lots", "lots"), ("hg-bps", "blueprints"), ("hg-standing", "standing"),
                         ("hg-rejected", "rejected"), ("hg-items", "items"), ("hg-orders", "orders")):
            self.assertEqual(self.count("table.%s tbody tr" % cls), len(h[key]), key)
        self.assertEqual(self.count("table.hg-ships .chip--craft"), 1)

        def empty(v):
            v["hangar"]["items"] = []
            v["hangar"]["ships"][0]["at"] = []
        self.mut("user.js", empty)
        self.go("#/hangar")
        self.assertEqual(self.text("[data-empty='Stored items and balance']"), "Nothing stored.")
        self.assertEqual(self.js("document.querySelector('main.main:not([hidden]) table.hg-ships tbody tr').cells[1].innerText"), "?")

    def test_notes(self):
        self.go("#/notes")
        t = G.read_file(self.live / "notes.js")["topics"][0]
        cur = [n for n in t["notes"] if n["status"] == "current"]
        self.assertEqual(self.count(".note"), len(cur))
        self.assertEqual(self.text("[data-topic=mining] .n"), str(len(cur)))
        self.js("document.querySelector('main.main:not([hidden]) [data-switch]').click()")
        self.b.settle(0.3)
        self.assertEqual(self.count(".note"), len(t["notes"]))
        self.assertEqual(self.count(".note.is-old"), 1)
        self.assertIn("replaced by", self.text(".note.is-old"))
        self.js("document.querySelector('main.main:not([hidden]) [data-switch]').click()")

    def test_yours_block(self):
        every = {"home": True, "owned": [{"what": "ship", "at": ["place:home_port", "Home Port"]}],
                 "fitted": [{"on": ["ship:exmp_hauler", "Example Hauler"], "crafted": True}],
                 "refining": [{"q": 640, "scu": "0.8", "at": ["place:far_station", "Far Station"], "ready_at": "2027-01-10T14:30:00-08:00"}],
                 "here": [["ore:ferrite", "Ferrite"]], "standing": {"value": 120, "goal_rank": "Contractor"},
                 "planned": [["plan:rifle", "The Example Rifle"]], "written": [["entry:j-%d" % i, "E%d" % i] for i in range(10)],
                 "noted": [["note:n-mining-2", "Ferrite cracks."]], "rejected": True, "awarded": [["bp:x", "X"]],
                 "dashboard": True, "zzkey": [1, 2]}
        self.mut("user.js", lambda v: v["overlay"].__setitem__("ship:test_all", every))
        self.go("#/now")
        keys = self.js("Array.from(SCG.blockFor('yours')('ship:test_all').querySelectorAll('[data-key]')).map(function(e){return e.getAttribute('data-key')})")
        self.assertEqual(sorted(keys), sorted([k for k in every if k != "zzkey"] + ["other"]))
        self.assertIsNone(self.js("SCG.blockFor('yours')('ship:no_such_record')"))
        folded = self.js("(function(){var b=SCG.blockFor('yours')('ship:test_all');var w=b.querySelector('[data-key=written]');"
                         "return [w.querySelectorAll('a.lnk').length, w.querySelector('button.more').innerText]})()")
        self.assertEqual(folded, [8, "Show all 10"])

    def test_bad_picture_name(self):
        def bad(v):
            v["days"][0]["entries"][0]["body"].append({"img": "img/../../x.png", "alt": ["The bad picture."]})
        self.mut("journal.2027-01.js", bad)
        self.b.clear_events()
        self.go("#/journal/2027-01-10")
        self.assertIn("The bad picture.", self.text(".ent"))
        self.assertFalse([r for r in self.b.requests() if r.endswith("/x.png")])

    def test_payloads_stay_text(self):
        """R-A6: a title, a note, a table cell, an alt and a mark's detail holding markup are shown as text."""
        def u(v):
            v["objectives"][0]["title"] = PAYLOAD
            v["now"]["orders"][0]["known"]["what"] = PAYLOAD
        def j(v):
            e = v["days"][1]["entries"][0]
            e["body"][3]["table"]["rows"][0][1] = [PAYLOAD]
            e["body"].append({"img": "img/sample.png", "alt": [PAYLOAD]})
        def n(v):
            v["topics"][0]["notes"][1]["text"] = [PAYLOAD]
        self.mut("user.js", u)
        self.mut("journal.2027-01.js", j)
        self.mut("notes.js", n)
        for r in ("#/now", "#/plans/objective:haul", "#/journal/2027-01-09", "#/notes", "#/hangar"):
            self.go(r)
            self.assertIsNone(self.js("window.__x === undefined ? null : window.__x"), r)
            self.assertEqual(self.js("document.querySelectorAll('main img[src=x], main script').length"), 0, r)
        self.go("#/now")
        self.assertIn(PAYLOAD, self.text(".objt"))


class States(Base):
    """No record in live, and the ptu channel."""
    store = False

    def test_no_record_live(self):
        for s in YOU:
            self.go("#/" + s)
            self.assertEqual(self.js("(function(){var e=document.querySelector('main.main:not([hidden]) [data-nostore]');"
                                     "return e&&e.getAttribute('data-nostore')})()"), "live", s)

    def test_ptu(self):
        ptu = G.data_dir(self.tmp, "ptu")
        if not ptu.exists():
            shutil.copytree(self.live, ptu)
            m = G.read_file(ptu / "manifest.js")
            m["channel"] = "ptu"
            G.put_file(self.tmp, "manifest.js", m, channel="ptu", register=False)
        self.go("#/now", 1.5)
        self.js("SCG.setChannel('ptu')")
        self.b.settle(1.5)
        for s in YOU:
            self.js("SCG.go('#/%s')" % s)
            self.b.settle(0.6)
            self.assertEqual(self.js("(function(){var e=document.querySelector('main.main:not([hidden]) [data-nostore]');"
                                     "return e&&e.getAttribute('data-nostore')})()"), "ptu", s)


class Keep(Base):
    """R-A2 for the You sections: filters, scroll, the open day or plan survive a switch and Back."""

    def test_switch_and_back(self):
        self.go("#/journal/2027-01-09", 1.5)
        self.js("(function(){var s=document.querySelector('main.main:not([hidden]) [data-f=kind]');s.value='session';"
                "s.dispatchEvent(new Event('change'))})()")
        self.b.settle(0.5)
        self.js("SCG.go('#/plans/objective:craft')")
        self.b.settle(0.8)
        self.js("document.querySelector('main.main:not([hidden]) .plan-doc .pane__b').scrollTop = 120")
        self.js("SCG.go('#/now')")
        self.b.settle(0.5)
        self.js("SCG.go(SCG.lastHash('journal'))")
        self.b.settle(0.8)
        self.assertEqual(self.js("document.querySelector('main.main:not([hidden]) [data-f=kind]').value"), "session")
        self.assertEqual(self.count(".ent"), 2)                            # the open day kept
        self.js("history.back()")
        self.b.settle(0.8)
        self.js("history.back()")
        self.b.settle(0.8)
        self.assertEqual(self.js("location.hash"), "#/plans/objective:craft")
        self.assertEqual(self.count(".plan-doc"), 1)
        self.assertGreater(self.js("document.querySelector('main.main:not([hidden]) .plan-doc .pane__b').scrollTop"), 0)


class Measure(Base):
    """R-A10 at L4K, L and P on every view: no document scroll, smallest text 18, nothing past the window or
    clipped without "…", plan rows exactly 66 px, the next step 44 px at L4K and 32 px at L and P."""

    def test_sizes(self):
        seen = {}
        for size in ("L4K", "L", "P"):
            self.b.set_size(*G.SIZES[size])
            for r in ROUTES:
                self.go(r, 1.2)
                m = G.measure(self.b)
                key = "%s %s" % (size, r)
                self.assertFalse(m["docScrolls"], key)
                self.assertGreaterEqual(m["minFont"], 18, key + " " + m["minFontAt"])
                self.assertEqual(m["past"], [], key)
                self.assertEqual(m["clipped"], [], key)
                if r == "#/plans":
                    hs = self.js("Array.from(document.querySelectorAll('main.main:not([hidden]) .row.cols-plans')).map(function(e){return e.getBoundingClientRect().height})")
                    self.assertTrue(hs and all(abs(h - 66) < 0.5 for h in hs), (key, hs))
                    seen[size + " row"] = hs[0]
                if r == "#/now":
                    fs = self.js("parseFloat(getComputedStyle(document.querySelector('main.main:not([hidden]) .next')).fontSize)")
                    self.assertEqual(fs, 44 if size == "L4K" else 32, key)
                    seen[size + " next"] = fs
                seen[key] = m["minFont"]
        print("\nmeasured:", json.dumps(seen))


if __name__ == "__main__":
    unittest.main()
