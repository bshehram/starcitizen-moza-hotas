"""CG-D (T496): Cargo with contracts held, Cargo with trade, the goods table, Travel's and Selling's new lines (python build.py).
Shells from the picks mockup (dashboard/data/design/picks/build.py page()); built markup mirrors web/app.js vCargo, contractCard,
stopList, fig, hBlock, controlsBlock on main (built.css.from). Every text is invented. The data the screens draw is the models'
shapes from .claude/scbot/notes/UPD4/briefs/CG1a.brief.md ("The model") and CG1b.brief.md ("Part M").

The filed copy (dashboard/design/updates/cargo/, T512, Dec 9) holds the design the user chose (Q1 A, the stops by place; Q2 A,
the picked goods as half cards): the two options turned down are cut out of it. It runs only in the git-ignored mockup folder,
dashboard/data/design/updates/cargo/, beside the picks mockup it imports (its page shells) and the copies of the built CSS
and scripts the screens link; there it writes the same 52 screens as the mockup's own build.py, the two turned-down ones aside."""
import html, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "picks"))
import build as P  # noqa: E402
P.OUT = HERE / "screens"
P.FEEDS["haul"] = [("4:31 PM", "jump", "Arrived at Example Station"), ("4:17 PM", "jump", "Quantum target: Example Station, from Example City, fuel estimate 22,600"),
                   ("4:16 PM", "jump", "Left Example City"), ("4:02 PM", "flag", "Contract accepted: Haul Titanium to three stops"),
                   ("3:58 PM", "ship", "Boarded the Drake Golem OX"), ("3:55 PM", "jump", "At Example City")]
P.FEEDS["trade"] = [("4:12 PM", "coin", "Bought 64 SCU of Titanium for 454,400 aUEC"), ("4:08 PM", "walk", "Left the pilot seat of the Drake Golem OX"),
                    ("4:06 PM", "jump", "Arrived at Example Mining Outpost"), ("3:52 PM", "jump", "Quantum target: Example Mining Outpost, from Example City, fuel estimate 31,400"),
                    ("3:51 PM", "jump", "Left Example City"), ("3:47 PM", "ship", "Boarded the Drake Golem OX")]
E = html.escape
Q = "?"
PL40 = "Example Deep Space Mining Outpost Seven A"
RMC = "Recycled Material Composite"


def ic(n):
    return '<svg class="i" aria-hidden="true"><use href="#i-%s"/></svg>' % n


def t(tag, cls, text, lines=1):
    return '<%s class="%sclamp%d" title="%s">%s</%s>' % (tag, cls + " " if cls else "", lines, E(text), E(text), tag)


def lead(tag, cls, text, role, lines):
    return '<%s class="%s lead" data-lead="%s" data-built="%d" data-lines="%d" title="%s">%s</%s>' % (tag, cls, role, lines, lines, E(text), E(text), tag)


def cut300(s):
    while len(s) < 300:
        s += " " + s
    return s[:300].rstrip()


def cln(text, tone=None, icon="dot", k=None, cut=None, row=False, group=None, lines=2, tag="li", extra=""):
    """one line in the records' look (combat.css .cln); toned only by the model's `tone` (data-tone is what the capture checks)"""
    cls = "cln" + (" cln--warn" if tone == "warn" else "") + extra
    a = (' data-cut="%s"' % cut if cut else "") + (' data-row=""' if row else "") + (' data-group="%s"' % group if group else "")
    a += ' data-tone="%s"' % (tone or "")
    whole = ((k + " ") if k else "") + text
    body = ('<span class="cln__k">%s</span>' % E(k) if k else "") + E(text)
    return '<%s class="%s"%s>%s<span class="cln__t clamp%d" title="%s">%s</span></%s>' % (tag, cls, a, ic("warn" if tone == "warn" else icon), lines, E(whole), body, tag)


def more(base=0, word="", cls="more"):
    return '<p class="%s" data-more="below" data-base="%d"%s hidden></p>' % (cls, base, (' data-word="%s"' % word) if word else "")


# ------------------------------------------------------------------ the built parts
def head(where, tools=None):
    tl = ('<div class="act__tools"><button class="pbtn pbtn--sm pbtn--quiet" type="button">%s%s</button></div>' % (ic("find"), tools)) if tools else ""
    return '<header class="blk act__head" data-key="head"><h1 class="act__kind">%sCargo</h1>%s%s</header>' % (ic("box"), t("p", "act__where", where), tl)


CTL = [("Toggle A up / down", "Open up the ship · Seal the ship"), ("Gear lever up / down", "Landing gear up · down"),
       ("Right Module switch", "VTOL on · off · Spacebrake"), ("ALT key", "Request landing"), ("AP key", "Autoland"),
       ("NAV key", "Cycle master mode"), ("SPD key", "Engage quantum drive"), ("HDG key", "Map")]


def controls(level="3"):
    items = "".join('<div class="ctl__item"%s><dt>%s</dt><dd>%s</dd></div>' % (' data-cut="7" data-row=""' if i >= 6 else "", E(a), E(b)) for i, (a, b) in enumerate(CTL))
    return ('<div data-cut="%s" data-shrink="8" data-steps="18 16 14 12" class="blk ctl frame" data-key="ctl"><h2 class="ctl__title cap">%s'
            'Flight · NAV mode<span class="more ctl__more" data-more="below" hidden></span></h2><dl class="ctl__list">%s</dl></div>' % (level, ic("stick"), items))


def fig(capt, big, unit=None, sub=None, cls="", pre=None, sub_html=None, tone=None):
    line = '<p class="fig__line"><b class="fig__num num">%s</b>%s</p>' % (E(big), ('<span class="fig__unit">%s</span>' % E(unit)) if unit else "")
    if tone == "warn":
        s = '<p class="fig__sub fig__sub--warn cln cln--warn" data-tone="warn">%s<span class="cln__t clamp2" title="%s">%s</span></p>' % (ic("warn"), E(sub), E(sub))
    elif sub_html:
        s = '<p class="fig__sub clamp2" data-tone="">%s</p>' % sub_html
    elif sub:
        s = '<p class="fig__sub clamp2" data-tone="" title="%s">%s</p>' % (E(sub), E(sub))
    else:
        s = ""
    pre_ = ('<span class="fig__pre">%s</span>' % E(pre)) if pre else ""
    return '<div class="fig%s"><h2 class="cap">%s%s</h2>%s%s</div>' % ((" " + cls) if cls else "", E(capt), pre_, line, s)


def card(c):
    """contractCard(c, "normal") as built, with no stop list (the manifest stands beside it): its objectives as on Mission"""
    line = '<button class="contract__line" type="button" title="Open Contracts">%s%s</button>' % (ic("flag"), E(c["line"])) if c.get("line") else ""
    est = c["pay"].startswith("est.")
    pay = ('<p class="contract__pay num">%s</p>' % E(c["pay"])) if est else '<p class="contract__reward"><b class="num">%s</b><span>aUEC</span></p>' % E(c["pay"])
    hd = '<header class="contract__head"><p class="contract__giver"><span class="contract__from">From</span>%s</p>%s%s</header>' % (
        t("b", "", c["giver"]), t("span", "contract__kind", c["kind"]), pay)
    lis = []
    nowat = next((i for i, (s, _) in enumerate(c["objs"]) if s == "now"), -1)
    for i, (s, x) in enumerate(c["objs"]):
        n = ic("check") if s == "done" else ic("x") if s == "failed" else ("•" if c.get("noobj") else "%02d" % (i + 1))
        body = lead("span", "obj__t", x, "sentence", 3) if s == "now" else t("span", "obj__t", x, 2)
        lis.append('<li class="obj obj--%s"%s><span class="obj__n">%s</span>%s</li>' % (s, "" if s == "now" else ' data-cut="2" data-row=""', n, body))
    src = '<span class="contract__src">est.: %s</span>' % E(c["est_src"]) if est else ""
    cnt = '<p class="contract__count">%s<span>Delivery window: ?</span>%s</p>' % (E(c.get("count", "")), src)
    br = '<p class="contract__brief clamp1" data-cut="2.5" title="%s">%s</p>' % (E(c["brief"]), E(c["brief"])) if c.get("brief") else ""
    return ('<article class="contract contract--normal">%s%s%s<ol class="objs">%s</ol>%s%s</article>'
            % (line, hd, t("h2", "contract__title", c["title"], 2).replace("<h2 ", '<h2 data-cut="1.9" ', 1), "".join(lis), cnt, br))
    # T504 (fix 3): on Cargo the card's title is the last thing to give way (1.9, after the card's other objectives at 2): at the fullest,
    # in the tightest frame (H6, L-on with the bar), the objective, the stop under way and the grid's answer stay and the view does not scroll


def C(title, objs, giver="Covalex Shipping", kind="Hauling", pay="18,250", line=None, count="Objective 1 of 2",
      brief="Lawful · Hauling · Manageable alone · Needs Rookie or higher", est_src="SCMDB, Dec 5", noobj=False):
    return dict(title=title, objs=objs, giver=giver, kind=kind, pay=pay, line=line, count=count, brief=brief, est_src=est_src, noobj=noobj)


# ------------------------------------------------------------------ the hero (built figs; the manifest's two figures)
def this_stop(s):
    if not s:
        return ""
    word = not s["big"].replace(",", "").isdigit()
    return fig("This stop · you are here" if s.get("here") else "This stop", s["big"], s["unit"], s.get("sub"),
               cls="fig--main" + (" fig--here" if s.get("here") else "") + (" fig--word" if word else ""))


def left_fig(m):
    """the hauls still to deliver (`left`), with their whole size (`total`) under it, captioned; absent with `total` null.
    T504 (fix 2): "at least" stands on the figure's own line, before the number (`.fig__al`); the line wraps, so where the
    column is narrow "at least" sits whole above the number: never in the caption, which the built rule clamps"""
    if not m.get("total"):
        return ""
    L, T = m["left"], m["total"]
    sub = '<p class="fig__sub clamp2" data-tone=""><span class="cap fig__k">In all</span>%s</p>' % E(T["text"])
    if L["scu"] is None:
        line = '<p class="fig__line"><b class="fig__num num">?</b></p>'
    else:
        al = '<span class="fig__al">at least</span>' if L["at_least"] else ""
        line = ('<p class="fig__line fig__line--al">%s<span class="fig__nu"><b class="fig__num num">%s</b><span class="fig__unit">SCU</span></span></p>'
                % (al, E(L["scu"])))
    return '<div class="fig fig--left"><h2 class="cap">Still to deliver</h2>%s%s</div>' % (line, sub)


def grid_fig(g):
    if not g:
        return ""
    return fig(g["title"], g["big"], g["unit"], g["sub"], cls="fig--grid", tone=g.get("tone"))


def hero(m):
    s, man = m.get("this_stop"), m.get("manifest")
    if s:
        return '<div class="blk act__hero figs frame cg-hero" data-key="hero">%s%s%s</div>' % (this_stop(s), left_fig(man), grid_fig(man["grid"]))
    figs = left_fig(man) + grid_fig(man["grid"])
    return ('<div class="blk act__hero cargo__lead frame" data-key="lead"><div class="cargo__next"><h2 class="cap">No stop under way</h2>'
            '<p class="cargo__none">No pickup or drop-off is under way.</p></div><div class="figs cargo__figs">%s</div></div>' % figs)


# ------------------------------------------------------------------ the manifest (U100)
SIGN = {"now": "now", "open": "dot", "done": "check", "failed": "x"}
KIND = {"pickup": "Pick up", "dropoff": "Drop off"}


def stop_row(s, tag, cut=None):
    """T504 (fix 1): the mark | the words: `what` (clamp1), under it the kind with the contract tag (more than one contract) |
    the figure, the built `.stop__scu` ("0/12 SCU", a pickup's "18 SCU"), which never shrinks. With no SCU figure the model's
    `text` stands whole on up to two lines (a courier's item, "0 of 12 boxes"): it is never split."""
    st = s["state"]
    a = (' data-cut="%s" data-row=""' % cut) if cut else ""
    if s.get("scu"):
        words = t("b", "stop__place", s["what"]) if s.get("what") else ""
        n = (s["done"] + "/" + s["scu"]) if s["kind"] == "dropoff" else s["scu"]
        figure = '<span class="stop__scu num">%s<small> SCU</small></span>' % E(n)
    else:
        words = t("b", "stop__place", s["text"], 2) if s.get("text") else ""
        figure = ""
    k = '<span class="stop__kind">%s</span>' % KIND[s["kind"]]
    if tag:
        k += '<span class="cman__c">Contract %d</span>' % s["contract"]
    return ('<li class="stop cman__stop cman__stop--%s" data-state="%s"%s><span class="obj__n">%s</span>'
            '<span class="stop__what">%s<span class="cman__k">%s</span></span>%s</li>' % (st, st, a, ic(SIGN[st]), words, k, figure))


def manifest(m):
    man = m["manifest"]
    tag = man["contracts"] > 1
    out = []
    if m.get("pickup"):
        out.append(cln(m["pickup"]["text"], None, "pin", extra=" cman__pickup", lines=1))
    groups = []
    for p in man["places"]:
        rows = "".join(stop_row(s, tag, "6.4" if s["state"] in ("done", "failed") else ("2.4" if s["state"] == "open" else None)) for s in p["stops"])
        name = t("b", "cman__name", p["place"]) if p["place"] else '<b class="cman__name cman__name--q">?</b>'
        here = '<span class="cap cman__here">you are here</span>' if p.get("here") else ""
        groups.append('<li class="cman__place%s"><p class="cman__p">%s%s%s</p><ol class="stops cman__stops">%s</ol></li>'
                      % (" cman__place--here" if p.get("here") else "", ic("pin"), name, here, rows))
    notes = [x for x in man["notes"] if not (x["kind"] == "no_pickup" and m.get("pickup") and man["contracts"] == 1)]
    nl = "".join(cln(x["text"], None, "dot", cut="6.3", lines=2) for x in notes)
    return ('<section class="ref cman"><h2 class="cap">%s</h2>%s<ol class="cman__places">%s</ol>%s%s</section>'
            % ("Stops by place", "".join(out), "".join(groups), more(man.get("more", 0), cls="more cman__more"),
               ('<ul class="cman__notes">%s</ul>' % nl) if nl else ""))


def records(b):
    """Cargo's `brief` (U101) in the records pane's look: the record's one line, then each order"""
    if not b:
        return ""
    L = [cln(b["line"], None, "doc", cut="6.5", lines=2)] if b.get("line") else []
    for o in b.get("orders", []):
        text = " ".join(x for x in (o.get("what"), o.get("text")) if x) + ((" · " + o["box"]) if o.get("box") else "")
        L.append(cln(text, None, "box", cut="6.6", row=True, lines=1))
    return ('<section class="ref cbr cg-rec"><h2 class="cap">%s</h2><ul class="cbr__list">%s</ul>%s</section>'
            % (E(b["caption"]), "".join(L), more(b.get("orders_more", 0), cls="more cbr__more")))


def contract_view(m, where="Pilot seat · Drake Golem OX", trade=""):
    side = manifest(m) + records(m.get("brief"))
    main = '<div class="blk act__main cg-main" data-key="main">%s<div class="act__ref frame cg-side">%s</div></div>' % (card(m["contract"]), side)
    return head(where) + hero(m) + main + trade + controls()


# ------------------------------------------------------------------ trade: the cards (U106), buy_here (U107), trades (U108)
def price_html(p, place=True):
    if not p:
        return None
    s = '<b class="num">%s</b> <span class="fdate">(%s)</span>' % (E(p["price"]), E(p["date"]))
    if place and p.get("here"):     # the mark before the place, which is what the clamp cuts
        s += ' <span class="cap gc__here">here</span>'
    if place and p.get("at"):
        s += ' <span class="gc__at">at %s%s</span>' % (E(p["at"]), (", " + E(p["system"])) if p.get("system") else "")
    return s


def ofact(key, label, value_html, title, lv, n=1, est=False):
    return ('<div class="ofact" data-cut="%s" data-group="%s"%s><dt>%s</dt><dd><span class="clamp%d" title="%s">%s</span></dd></div>'
            % (lv, key, " data-est=\"\"" if est else "", label, n, E(title), value_html))


def gcard(g, first, half=False, lv_card="2.9"):
    rows = []
    if g.get("buy"):
        rows.append(ofact("buy", "Buy at", price_html(g["buy"]), "%s (%s) at %s" % (g["buy"]["price"], g["buy"]["date"], g["buy"]["at"]), "5.6"))
    if g.get("sell"):
        rows.append(ofact("sell", "Sell at", price_html(g["sell"]), "%s (%s) at %s" % (g["sell"]["price"], g["sell"]["date"], g["sell"]["at"]), "5.5"))
    ah = g.get("at_here") or {}
    if ah.get("buy"):
        rows.append(ofact("here-buy", "Buy here", price_html(ah["buy"], False), "%s (%s)" % (ah["buy"]["price"], ah["buy"]["date"]), "5.9"))
    if ah.get("sell"):
        rows.append(ofact("here-sell", "Sell here", price_html(ah["sell"], False), "%s (%s)" % (ah["sell"]["price"], ah["sell"]["date"]), "5.9"))
    mg = g.get("margin")
    mtxt = ('<span class="gc__m num%s">%s</span>' % (" gc__m--neg" if mg["value"] < 0 else "", E(mg["text"]))) if mg else ""
    fs = ('<p class="gc__est" data-group="est" data-cut="5.7">%s</p>' % E(g["for_ship"])) if g.get("for_ship") else ""
    facts = '<dl class="ofacts gc__facts">%s</dl>' % "".join(rows) if rows else ""
    return ('<div class="ore gcard%s"%s data-name="%s"><div class="ore__head">%s%s</div>%s%s</div>'
            % (" ore--half" if half else "", "" if first else ' data-cut="%s" data-row=""' % lv_card, E(g["key"]), t("h2", "ore__name", g["key"]), mtxt, fs, facts))


def gcards(goods, src, top="Your picks · 4:11 PM", switch=None, half=None, lv="2.9"):
    half = len(goods) > 3 if half is None else half
    sw = ('<button class="pick swl" type="button">%s<span class="clamp1">%s</span></button>' % (ic("live"), E(switch))) if switch else ""
    return ('<div class="blk act__hero gcards frame" data-key="cards"><div class="fams__top ores__top"><p class="ores__from clamp1">%s</p>%s%s</div>'
            '<div class="gcards__cards%s">%s</div>%s</div>'
            % (E(top), ('<span class="asof">%s</span>' % E(src)) if src else "", sw, " gcards--half" if half else "",
               "".join(gcard(g, i == 0, half, lv) for i, g in enumerate(goods)), more(0, "picked", "more fams__more")))


def buy_here(bh):
    hd = ('<div class="sr bhr bhr--head"><span class="cap">What</span><span class="cap sr__n">Buy here</span><span class="cap">Sell at</span>'
          '<span class="cap sr__n">Margin</span></div>')
    rows = []
    for i, r in enumerate(bh["rows"]):
        s = r["sell"]
        whole = "%s (%s) at %s, %s" % (s["price"], s["date"], s["at"], s["system"])
        rows.append('<div class="sr bhr"%s><span class="sr__what"><b class="clamp1">%s</b>%s</span><span class="sr__here"><span class="sr__price num">%s</span>'
                    '<span class="fdate">(%s)</span></span><span class="sr__best clamp1" title="%s"><b class="num">%s</b> <span class="fdate">(%s)</span> at %s, %s</span>'
                    '<span class="sr__n num gc__m">%s</span></div>' % (
                        ' data-cut="6.8" data-row=""' if i >= 3 else "", E(r["what"]),
                        ('<span class="gtr__est" data-group="est" data-cut="5.7">%s</span>' % E(r["for_ship"])) if r.get("for_ship") else "",
                        E(r["buy"]), E(r["date"]), E(whole), E(s["price"]), E(s["date"]), E(s["at"]), E(s["system"]), E(r["margin"])))
    tool = '<button class="pbtn pbtn--sm pbtn--quiet" type="button">%sGoods table</button>' % ic("find")
    return ('<section class="blk selltab frame cg-bh" data-key="buyhere"><h2 class="sr__from"><span class="cap">Sold here, pays more elsewhere</span>'
            '<span class="asof">%s</span>%s</h2>%s%s%s</section>' % (E(bh["from"]), tool, hd, "".join(rows), more(bh.get("more", 0))))


def trades_pane(tr, lv=None):
    if not tr:
        return ""
    rows = []
    for i, r in enumerate(tr["rows"]):
        q = (r["scu"] + " SCU") if r.get("scu") else (r.get("logged") or "")
        rows.append('<li class="trow2"%s><span class="trow2__did cap">%s</span>%s<span class="trow2__q num">%s</span><span class="trow2__amt num">%s</span>'
                    '%s<span class="trow2__t num">%s</span></li>' % (
                        ' data-cut="6.0" data-row=""' if i >= 3 else "", E(r["did"]), t("b", "trow2__what", r["what"]), E(q), E(r["amount"]),
                        t("span", "trow2__at", r["at"]) if r.get("at") else '<span class="trow2__at"></span>', E(r["text"])))
    sums = ""
    if tr.get("net") is not None or tr.get("spent") is not None or tr.get("earned") is not None:
        sums = '<p class="tsum">%s</p>' % "".join('<span class="tsum__i"><span class="cap">%s</span><b class="num%s">%s</b></span>' % (k, c, E(v))
                                                    for k, v, c in (("Spent", tr.get("spent"), ""), ("Earned", tr.get("earned"), ""), ("Net", tr.get("net"), " tsum__net")) if v)
    op = "".join(cln("%s: %s" % (o["what"], o["text"]), None, "coin", lines=1) for o in tr.get("open", []))
    ls = cln(tr["last_session"]["text"], None, "clock", lines=2) if tr.get("last_session") else ""
    lst = ('<ol class="trows2">%s</ol>%s' % ("".join(rows), more(tr.get("more", 0)))) if rows else ""
    return ('<section class="blk act__ref frame cg-trades" data-key="trades"%s><h2 class="hblk__h"><span class="cap">Trades this session</span><span class="asof">as logged</span></h2>'
            '%s%s<ul class="cg-open">%s%s</ul></section>' % ((' data-cut="%s"' % lv) if lv else "", lst, sums, op, ls))


def trade_lead(bought, best):
    """today's `trade` lead (vCargo, no stop under way): the "Bought" sentence and where it sells best (bestLines), as built"""
    bl = "".join('<li data-cut="7.5" data-row="">%s<span class="dl"><span class="dl__keep">%s<span class="num">%s</span> <span class="fdate">(%s)</span>, about %s</span><span class="dl__at"> at %s</span></span></li>'
                 % (ic("sell"), "Sells best: " if i == 0 else "", p, d, g, E(a)) for i, (p, d, g, a) in enumerate(best))
    return ('<div class="blk act__hero cargo__lead frame" data-key="lead"><div class="cargo__next"><h2 class="cap">Next step</h2>%s<ul class="hlist cargo__best">%s</ul></div></div>'
            % (lead("p", "next", bought, "sentence", 3), bl))


# ------------------------------------------------------------------ the data: H screens
def M(places, contracts=1, total=None, left=None, grid=None, notes=(), more_=0, no_stops=0):
    return {"contracts": contracts, "places": places, "total": total, "left": left, "grid": grid, "notes": list(notes), "more": more_, "no_stops": no_stops}


def S(kind, text, contract, state):
    """a manifest stop in CG1a's shape: `what`, `scu`, `done` and `text` ("Titanium 0 of 12 SCU"; a courier's item; "0 of 12 boxes")"""
    m = re.match(r"^(.*?) ?([\d,]+) of ([\d,]+) SCU$", text or "")
    if m:
        return {"kind": kind, "what": m.group(1) or None, "scu": m.group(3), "done": m.group(2), "text": text, "contract": contract, "state": state}
    return {"kind": kind, "what": None if (text or "").startswith("0 of") else text, "scu": None, "done": None, "text": text, "contract": contract, "state": state}


def PL(place, stops, here=False):
    return {"place": place, "here": here, "stops": stops}


def tot(n, al=False):
    return {"scu": n, "at_least": al, "text": ("at least %s SCU" % n) if al else ("%s SCU" % n)} if n is not None else {"scu": None, "at_least": True, "text": Q}


def lft(n, al=False):
    return {"scu": n, "at_least": al, "text": (("at least " if al else "") + "%s SCU still to deliver" % n)} if n is not None else {"scu": None, "at_least": True, "text": Q}


def GR(sub, tone=None, title="Drake Golem OX grid", big="64"):
    return {"title": title, "big": big, "unit": "SCU", "sub": sub, "tone": tone}


def N(kind, text):
    return {"kind": kind, "text": text}


CAPT = "From the game's records"
BR1 = {"caption": CAPT, "line": "Planetary · Small · boxes up to 4 SCU · 2 drops · partial pay from 26%",
       "orders": [{"what": "Quartz", "text": "24 SCU", "box": None}], "orders_more": 0}
C1 = C("Haul 24 SCU of Quartz to two stops", [("now", "Deliver 8 SCU of Quartz to Example City"), ("later", "Deliver 16 SCU of Quartz to Example Station")])
H1 = {"contract": C1, "this_stop": {"big": "8", "unit": "SCU off", "sub": "Quartz, at Example City"}, "pickup": {"text": "Pickup: ?"}, "brief": BR1,
      "manifest": M([PL("Example City", [S("dropoff", "Quartz 0 of 8 SCU", 1, "now")]), PL("Example Station", [S("dropoff", "Quartz 0 of 16 SCU", 1, "open")])],
                    total=tot("24"), left=lft("24"), grid=GR("room to spare"), notes=[N("no_pickup", "1 contract has no pickup in the log")])}

C2 = C("Haul Titanium to three stops", [("done", "Deliver 0 of 6 SCU of Titanium to Example Outpost Delta"), ("now", "Deliver 12 SCU of Titanium to Example Station"),
                                       ("later", "Deliver 16 SCU of Titanium to Example City")], line="Contract 1 of 3 · pinned", pay="est. 41,500 aUEC", count="Objective 2 of 3")
C2["objs"][0] = ("failed", "Deliver 6 SCU of Titanium to Example Outpost Delta")
H2P = [PL("Example Station", [S("dropoff", "Titanium 0 of 12 SCU", 1, "now"), S("dropoff", "Hydrogen 6 of 6 SCU", 2, "done")], here=True),
       PL("Example City", [S("dropoff", "Titanium 0 of 16 SCU", 1, "open")]),
       PL(PL40, [S("dropoff", "Hydrogen 0 of 12 SCU", 2, "open")]),
       PL("Example Outpost Delta", [S("dropoff", "Titanium 2 of 6 SCU", 1, "failed"), S("dropoff", "Hydrogen 0 of 6 SCU", 2, "open")]),
       PL("Example Mining Outpost", [S("pickup", "Hydrogen 18 of 18 SCU", 2, "done"), S("pickup", "Hydrogen 6 of 6 SCU", 2, "done")])]
BR2 = {"caption": CAPT, "line": "Interstellar · Bulk · boxes up to 16 SCU · 3 drops · partial pay from 26%",
       "orders": [{"what": "Titanium", "text": "34 SCU", "box": "boxes up to 16 SCU"}], "orders_more": 0}
H2 = {"contract": C2, "this_stop": {"big": "12", "unit": "SCU off", "sub": "Titanium, at Example Station", "here": True}, "pickup": {"text": "Pickup: ?"}, "brief": BR2,
      "manifest": M(H2P, 3, tot("58", True), lft("46", True), GR(Q), [N("no_stops", "1 contract has no stop in the log yet"), N("no_pickup", "2 contracts have no pickup in the log")], no_stops=1)}

C3 = C("Haul Quartz to Example City", [("now", "Deliver 24 SCU of Quartz to Example City")], line="Contract 1 of 3", count="Objective 1 of 1")
H3P = [PL("Example City", [S("dropoff", "Quartz 0 of 24 SCU", 1, "now")]), PL("Example Station", [S("dropoff", "Titanium 0 of 32 SCU", 2, "open")]),
       PL("Example Outpost Delta", [S("dropoff", "Hydrogen 0 of 16 SCU", 3, "open")])]
NP3 = [N("no_pickup", "3 contracts have no pickup in the log")]
H3a = {"contract": C3, "this_stop": {"big": "24", "unit": "SCU off", "sub": "Quartz, at Example City"}, "pickup": {"text": "Pickup: ?"}, "brief": BR1,
       "manifest": M(H3P, 3, tot("72"), lft("72"), GR("8 SCU more than the grid", "warn"), NP3)}
C3b = C("Haul Quartz to Example City", [("done", "Deliver 24 SCU of Quartz to Example City")], line="Contract 1 of 3", count="Objective 1 of 1")
C3b["title"] = "Haul Titanium to Example Station"
C3b["objs"] = [("now", "Deliver 32 SCU of Titanium to Example Station")]
H3bP = [PL("Example Station", [S("dropoff", "Titanium 0 of 32 SCU", 2, "now")], here=True), PL("Example Outpost Delta", [S("dropoff", "Hydrogen 0 of 16 SCU", 3, "open")]),
        PL("Example City", [S("dropoff", "Quartz 24 of 24 SCU", 1, "done")])]
H3b = {"contract": dict(C3b, line="Contract 2 of 3"), "this_stop": {"big": "32", "unit": "SCU off", "sub": "Titanium, at Example Station", "here": True},
       "pickup": {"text": "Pickup: ?"}, "brief": BR2, "manifest": M(H3bP, 3, tot("72"), lft("48"), GR("room to spare"), NP3)}
H3cP = H3P[:2] + [PL("Example Outpost Delta", [S("dropoff", "Hydrogen 0 of 14 SCU", 3, "open")])]
H3c = {"contract": C3, "this_stop": H3a["this_stop"], "pickup": {"text": "Pickup: ?"}, "brief": BR1,
       "manifest": M(H3cP, 4, tot("70", True), lft("70", True), GR("at least 6 SCU more than the grid", "warn"),
                     [N("no_stops", "1 contract has no stop in the log yet"), N("no_pickup", "4 contracts have no pickup in the log")], no_stops=1)}

C4 = C("Deliver a Data Probe to Example Station", [("done", "Pick up the Data Probe at Example Mining Outpost"), ("now", "Deliver the Data Probe to Example Station")],
       giver="FTL Courier", kind="Delivery", pay="9,750", count="Objective 2 of 2", brief="Lawful · Delivery · Manageable alone")
H4 = {"contract": C4, "this_stop": {"big": "Data Probe", "unit": "to drop off", "sub": "at Example Station"}, "pickup": None,
      "brief": {"caption": CAPT, "line": "Extra small · 1 drop", "orders": [{"what": None, "text": "3 items", "box": None}], "orders_more": 0},
      "manifest": M([PL("Example Station", [S("dropoff", "Data Probe", 1, "now")]), PL("Example Mining Outpost", [S("pickup", "Data Probe", 1, "done")])],
                    grid=GR("cargo grid"))}
H5 = dict(H1, brief=None)

O300 = cut300("Deliver 2,816 SCU of Recycled Material Composite from Example Deep Space Mining Outpost Seven A to Example Station in boxes of up to 32 SCU, then report to the hauler's office at Example City before the window closes")
C6 = C("Haul Recycled Material Composite across Stanton, Pyro and Nyx for the Example Freight Consortium", [("done", "Pick up Recycled Material Composite at Example Deep Space Mining Outpost Seven A"), ("now", O300), ("later", "Report to the hauler's office")],
       giver="Highpoint Wilderness Specialists", pay="est. 1,234,500 aUEC", line="Contract 12 of 30 · pinned", count="Objective 2 of 14",
       brief="Lawful · Hauling · Interstellar · Not soloable · Needs Senior or higher · Partial pay")
H6P = [PL(PL40, [S("pickup", RMC + " 2,816 of 2,816 SCU", 12, "done"), S("dropoff", RMC + " 1,024 of 2,816 SCU", 12, "now"), S("dropoff", "Titanium 0 of 96 SCU", 3, "open")], here=True),
       PL("Example Station", [S("dropoff", RMC + " 0 of 128 SCU", 1, "open"), S("dropoff", "Hydrogen 0 of 64 SCU", 4, "open")]),
       PL("Example City", [S("dropoff", "Quartz 0 of 48 SCU", 2, "open"), S("dropoff", "Titanium 0 of 32 SCU", 3, "open")]),
       PL("Example Outpost Delta", [S("dropoff", "Hydrogen 0 of 32 SCU", 4, "open"), S("dropoff", "Quartz 0 of 16 SCU", 2, "open")]),
       PL("Example Mining Outpost", [S("dropoff", "Agricium 0 of 24 SCU", 5, "open"), S("dropoff", "Gold 0 of 8 SCU", 6, "open")]),
       PL("Example Moon Outpost Gamma", [S("dropoff", "Laranite 0 of 64 SCU", 7, "open")]),
       PL("Example Refinery Station", [S("dropoff", "Quantanium 0 of 32 SCU", 8, "open"), S("dropoff", "Gold 0 of 8 SCU", 6, "failed")]),
       PL("Example Trade Hub", [S("pickup", "Titanium 96 of 96 SCU", 3, "done"), S("pickup", "Quartz 64 of 64 SCU", 2, "done")])]
BR6 = {"caption": CAPT, "line": "Interstellar · Extra small · boxes up to 32 SCU · 5 drops · 4 pickups · partial pay from 26%",
       "orders": [{"what": RMC, "text": "2,816 to 4,608 SCU", "box": "boxes up to 32 SCU"}, {"what": "Titanium", "text": "96 SCU", "box": "boxes up to 16 SCU"},
                  {"what": "Hydrogen", "text": "8 to 24 SCU", "box": "boxes up to 2 SCU"}, {"what": "Quartz", "text": "48 SCU or more", "box": "boxes up to 8 SCU"},
                  {"what": "Agricium", "text": "24 SCU", "box": None}, {"what": "Gold", "text": "8 SCU", "box": None},
                  {"what": "Laranite", "text": "64 SCU", "box": "boxes up to 32 SCU"}, {"what": "Quantanium", "text": "32 SCU", "box": "boxes up to 4 SCU"}], "orders_more": 2}
# T504 (fix 7): 20 stops (16 sent, `more` 4: drop-offs of 64, 32, 16 and 8 SCU of contracts 9, 10, 11, 13), 13 of 30 contracts with a stop.
# total = 3,368 drawn + 120 = 3,488; left = 1,792 (the stop under way) + 544 open drawn + 120 = 2,456; 2,456 - 400 = 2,056; at least (no_stops 17)
H6 = {"contract": C6, "this_stop": {"big": "1,792", "unit": "SCU off", "sub": RMC + ", at " + PL40, "here": True}, "pickup": None, "brief": BR6,
      "manifest": M(H6P, 30, tot("3,488", True), lft("2,456", True), GR("at least 2,056 SCU more than the grid", "warn", "Anvil Liberator grid", "400"),
                    [N("no_stops", "17 contracts have no stop in the log yet"), N("no_pickup", "27 contracts have no pickup in the log")], more_=4, no_stops=17)}
# T504 (fix 3): a haul and a trade at once at usual lengths, so a capture shows the trade blocks standing under the haul (D4)
H6U = dict(H1, manifest=dict(H1["manifest"], grid=GR("room to spare", None, "Anvil Liberator grid", "400")))

C7 = C("Haul Titanium to Example City", [("now", "No objective in the log yet")], count="", noobj=True)
H7 = {"contract": C7, "this_stop": None, "pickup": {"text": "Pickup: ?"}, "brief": BR1,
      "manifest": M([], 1, tot(None), lft(None), GR(Q), [N("no_stops", "1 contract has no stop in the log yet"), N("no_pickup", "1 contract has no pickup in the log")], no_stops=1)}

# T504 (fix 7): 14 contracts, each with a stop; 16 stops over 8 places in U100's order (the shown contract's place first, then as met
# through the contracts); the SCU drop-offs add up to 1,440, none delivered, so left = total; contract 3 counted in boxes; only contract 2
# has a pickup logged (no_pickup 13), so the shown contract 1 reads "Pickup: ?"
H8P = [PL("Example City", [S("dropoff", "Titanium 0 of 16 SCU", 1, "now"), S("dropoff", "Quartz 0 of 128 SCU", 14, "open")]),
       PL(None, [S("pickup", None, 2, "open"), S("dropoff", "Hydrogen 0 of 96 SCU", 2, "open")]),
       PL("Example Station", [S("dropoff", "0 of 12 boxes", 3, "open"), S("dropoff", "Hydrogen 0 of 160 SCU", 4, "open")]),
       PL(PL40, [S("dropoff", "Laranite 0 of 64 SCU", 5, "open"), S("dropoff", "Titanium 0 of 32 SCU", 5, "open")]),
       PL("Example Outpost Delta", [S("dropoff", "Agricium 0 of 192 SCU", 6, "open"), S("dropoff", "Gold 0 of 32 SCU", 7, "open")]),
       PL("Example Mining Outpost", [S("dropoff", "Quantanium 0 of 256 SCU", 8, "open"), S("dropoff", "Beryl 0 of 48 SCU", 9, "open")]),
       PL("Example Refinery Station", [S("dropoff", "Copper 0 of 144 SCU", 10, "open"), S("dropoff", "Iron 0 of 112 SCU", 11, "open")]),
       PL("Example Trade Hub", [S("dropoff", RMC + " 0 of 80 SCU", 12, "open"), S("dropoff", "Quartz 0 of 80 SCU", 13, "open")])]
C8 = C("Haul Titanium to Example City", [("now", "Deliver 16 SCU of Titanium to Example City")], line="Contract 1 of 14", count="Objective 1 of 1")
H8 = {"contract": C8, "this_stop": {"big": "16", "unit": "SCU off", "sub": "Titanium, at Example City"}, "pickup": {"text": "Pickup: ?"}, "brief": BR2,
      "manifest": M(H8P, 14, tot("1,440", True), lft("1,440", True), GR("at least 1,376 SCU more than the grid", "warn"),
                    [N("short", "12 contracts show fewer drops in the log than their records give"), N("unsized", "1 contract is counted in boxes: its SCU is not known"),
                     N("no_pickup", "13 contracts have no pickup in the log")])}

# ------------------------------------------------------------------ the data: G screens
def gp(price, at, date, system="Stanton", here=False, value=None):
    return {"price": price, "at": at, "system": system, "date": date, "here": here}


def G(key, buy=None, sell=None, margin=None, mv=0, for_ship=None, at_here=None):
    return {"key": key, "buy": buy, "sell": sell, "margin": {"text": margin, "value": mv} if margin else None, "for_ship": for_ship, "at_here": at_here}


SIX = [G("Titanium", gp("7,100", "Example Mining Outpost", "Dec 2", here=True), gp("9,400", "Example City", "Nov 26"), "+2,300 a SCU", 2300, "est. +147,200 for 64 SCU"),
       G("Laranite", gp("27,400", "Example Station", "Dec 1"), gp("31,000", "Example City", "Nov 26"), "+3,600 a SCU", 3600, "est. +230,400 for 64 SCU"),
       G(RMC, gp("6,250", PL40, "Dec 2", "Pyro"), gp("7,700", "Example Trade Hub", "Nov 30"), "+1,450 a SCU", 1450, "est. +92,800 for 64 SCU"),
       G("Hydrogen", gp("1,100", "Example Station", "Dec 2"), gp("1,480", "Example Refinery Station", "Nov 29", "Pyro"), "+380 a SCU", 380, "est. +24,320 for 64 SCU"),
       G("Agricium", gp("24,900", "Example City", "Nov 28"), gp("27,100", "Example Station", "Nov 26"), "+2,200 a SCU", 2200, "est. +140,800 for 64 SCU"),
       G("Quartz", gp("1,520", "Example Mining Outpost", "Dec 2", here=True), gp("1,710", "Example City", "Nov 26"), "+190 a SCU", 190, "est. +12,160 for 64 SCU")]
EDGE = [G("Titanium", gp("7,100", "Example Mining Outpost", "Dec 2"), gp("9,400", "Example City", "Nov 26"), "+2,300 a SCU", 2300, "est. +147,200 for 64 SCU",
          {"buy": {"price": "7,300", "date": "Dec 1"}, "sell": {"price": "6,900", "date": "Nov 28"}}),
        G(RMC, gp("123,456", PL40, "Dec 2", "Pyro"), None, None, 0, None, {"buy": {"price": "123,456", "date": "Dec 2"}, "sell": None}),
        G("Example Commodity With No Price"),
        G("Quantanium", gp("88,600", "Example Refinery Station", "Dec 1", "Pyro"), gp("88,100", "Example Station", "Nov 30"), "-500 a SCU", -500, None)]
FROM = "UEX, newest Dec 2"
BH_ROWS = [("Titanium", "7,100", "Dec 2", ("9,400", "Example City", "Stanton", "Nov 26"), "+2,300 a SCU", "est. +147,200 for 64 SCU"),
           ("Quartz", "1,520", "Dec 2", ("1,710", "Example City", "Stanton", "Nov 26"), "+190 a SCU", "est. +12,160 for 64 SCU"),
           (RMC, "6,250", "Dec 1", ("7,700", PL40, "Pyro", "Nov 30"), "+1,450 a SCU", "est. +92,800 for 64 SCU"),
           ("Hydrogen", "1,100", "Dec 2", ("1,480", "Example Refinery Station", "Pyro", "Nov 29"), "+380 a SCU", "est. +24,320 for 64 SCU"),
           ("Iron", "310", "Dec 2", ("420", "Example Station", "Stanton", "Nov 28"), "+110 a SCU", "est. +7,040 for 64 SCU"),
           ("Copper", "560", "Dec 1", ("650", "Example Trade Hub", "Pyro", "Nov 27"), "+90 a SCU", "est. +5,760 for 64 SCU"),
           ("Aluminum", "300", "Dec 2", ("370", "Example City", "Stanton", "Nov 26"), "+70 a SCU", "est. +4,480 for 64 SCU"),
           ("Silicon", "190", "Dec 2", ("240", "Example Station", "Stanton", "Nov 25"), "+50 a SCU", "est. +3,200 for 64 SCU")]
BH_ROWS.sort(key=lambda r: -int(r[4].split()[0].replace(",", "")))   # T504 (fix 7): U107's order, the best margin first
BH = {"where": "Example Mining Outpost", "from": FROM, "more": 3,
      "rows": [{"what": w, "buy": b, "date": d, "sell": {"price": s[0], "at": s[1], "system": s[2], "date": s[3]}, "margin": m, "for_ship": f} for w, b, d, s, m, f in BH_ROWS]}


def TR(did, what, scu, amount, at, text, logged=None):
    return {"did": did, "what": what, "scu": scu, "logged": logged, "amount": amount, "at": at, "text": text}


TRADES = {"rows": [TR("Sold", RMC, None, "123,456,789", PL40, "12:41 PM", "8 as logged"), TR("Bought", "Titanium", "64", "454,400", "Example Mining Outpost", "4:12 PM"),
                   TR("Sold", "Laranite", "32", "992,000", "Example City", "3:40 PM"), TR("Bought", "Laranite", "32", "876,800", "Example Station", "3:02 PM"),
                   TR("Sold", "Quartz", "64", "109,440", "Example City", "2:31 PM"), TR("Bought", "Quartz", "64", "97,280", None, "2:05 PM")],
          "more": 2, "spent": "1,428,480", "earned": "124,558,229", "net": "+123,129,749",
          "open": [{"what": "Titanium", "text": "Bought 4:12 PM, no sale logged since"}], "last_session": None}
TRADES0 = dict(TRADES, spent=None, earned=None, net=None)
TRADES_L = {"rows": [], "more": 0, "spent": None, "earned": None, "net": None, "open": [],
            "last_session": {"what": "Titanium", "text": "Last session: bought 64 SCU at Example Mining Outpost, Dec 7, no sale logged"}}
TR3 = {"rows": TRADES["rows"][1:4], "more": 0, "spent": "1,331,200", "earned": "992,000", "net": "-339,200", "open": TRADES["open"], "last_session": None}


def trade_view(where, body, tools=None):
    return head(where, tools) + body + controls()


# ------------------------------------------------------------------ Travel and Selling
def hblk(capt, asof, lines, cut, key, n=1):
    lis = "".join('<li>%s<span class="clamp%d" title="%s">%s</span></li>' % (ic(i), n, E(x), E(x)) for i, x in lines)
    return ('<section class="blk hblk frame" data-key="%s" data-cut="%s"><h2 class="hblk__h"><span class="cap">%s</span>%s</h2><ul class="hlist">%s</ul></section>'
            % (key, cut, capt, ('<span class="asof">%s</span>' % E(asof)) if asof else "", lis))


def dest(name="Example Station"):
    return ('<div class="blk dest frame" data-key="dest"><div class="dest__main">%s%s%s%s</div><div class="dest__clock"><h2 class="cap">Since the target was set</h2>'
            '<b class="dest__fig num">0:12:41</b><p class="dest__since">since 4:17 PM</p></div></div>'
            % ('<h2 class="cap">Heading to</h2>', lead("p", "dest__name", name, "name", 1), t("p", "dest__sub", "Example Moon · Stanton", 2),
               t("p", "dest__via", "From Example City · fuel estimate 22,600")))


STOPS_THERE = [("box", "2 drop-offs here: 20 SCU"), ("box", "1 pickup here: Data Probe")]
GOODS_THERE = [("sell", "Buys Titanium at 9,400 (Nov 26)"), ("sell", "Sells Hydrogen at 1,100 (Dec 2)"), ("sell", "Buys Laranite at 31,000 (Nov 26)"),
               ("sell", "Sells " + RMC + " at 123,456 (Nov 26)")]


def there(asof="Example Station"):
    return ('<div class="blk cg-there" data-key="there">%s%s</div>'
            % (hblk("Your stops there", asof, STOPS_THERE, "7.3", "stops-there").replace('class="blk hblk', 'class="hblk'),
               hblk("What terminals there buy and sell", "each dated", GOODS_THERE, "7.4", "goods-there", 2).replace('class="blk hblk', 'class="hblk')))


def travel_v1():
    arrive = hblk("On arrival", "Example Station", [("pick", "Titanium: 10% of rocks here"), ("flask", "Refinery: Laranite +3%, Titanium -2% (Oct 24)")], "7.5", "arrive")
    return head_t() + dest() + there() + arrive + controls("5")


def head_t():
    return '<header class="blk act__head" data-key="head"><h1 class="act__kind">%sTravel</h1>%s</header>' % (ic("jump"), t("p", "act__where", "From Example City"))


def travel_v2():
    legs = [("done", "Example City", "Pick up the Titanium"), ("now", "Example Station · 18 Gm", "Drop off the Titanium"), ("later", "Example Outpost Delta · 22 Gm", "Sell the rest")]
    lis = "".join('<li class="leg leg--%s"><span class="leg__dot">%s</span><div class="leg__words">%s%s</div></li>'
                  % (s, ic("check") if s == "done" else "", t("p", "leg__place", p), t("p", "leg__why", w, 1)) for s, p, w in legs)
    arr = ["Land at the pad ATC assigns", "Hand over the Titanium at the cargo deck", "Sell the Quartz at the trade terminal", "Refuel and restock",
           "Check the refinery order", "Take off for Example Outpost Delta"]
    body = ('<div class="blk travel__body" data-key="body"><div class="legs frame" data-cut="3"><h2 class="cap">Run C, leg 2 of 3</h2><ol>%s</ol></div>'
            '<div class="arrive frame" data-cut="2"><h2 class="cap">On arrival</h2><ol>%s</ol></div></div>' % (lis, "".join(t("li", "", x, 2) for x in arr)))
    return head_t() + dest() + body + there() + controls("5")


def srow(what, here, hdate, best, why=None, cut=None):
    bp, bd, bat = best
    whole = "best %s (%s) at %s" % (bp, bd, bat)
    hcell = ('<span class="sr__here"><span class="sr__price num">%s</span><span class="fdate">(%s)</span></span>' % (here, hdate)) if here else '<span class="sr__here"></span>'
    tag = ('<span class="cap sr__why sr__why--%s">%s</span>' % (why, why)) if why else ""
    return ('<div class="sr sr--p" data-row=""%s><span class="sr__what"><b class="clamp1">%s</b>%s</span>%s<span class="sr__best clamp1" title="%s">best <b>%s</b> '
            '<span class="fdate">(%s)</span> at %s</span></div>' % ((' data-cut="%s"' % cut) if cut else "", E(what), tag, hcell, E(whole), bp, bd, E(bat)))


def selltab(title, rows, key, asof="flat price at any quality"):
    hd = '<div class="sr sr--p sr--head"><span class="cap">What</span><span class="cap sr__n">Here</span><span class="cap">Best elsewhere</span></div>'
    return ('<section class="blk selltab frame" data-key="%s"><h2 class="sr__from"><span class="cap">%s</span><span class="asof">%s</span></h2>%s%s%s</section>'
            % (key, title, asof, hd, "".join(rows), more()))


def selling(goods_rows, rows, rows_title, where="Example City · trade terminal"):
    hd = '<header class="blk act__head" data-key="head"><h1 class="act__kind">%sSelling</h1>%s</header>' % (ic("sell"), t("p", "act__where", where))
    g = selltab("Your goods", goods_rows, "goods", "bought, then picked") if goods_rows else ""
    return hd + g + selltab(rows_title, rows, "rows")


# ------------------------------------------------------------------ the goods table (U111), and Picked
def seg(opts, on, name, disabled=()):
    return '<div class="seg" role="radiogroup">%s</div>' % "".join(
        '<label class="seg__b"><input type="radio" name="%s"%s%s>%s</label>' % (name, " checked" if o == on else "", " disabled" if o in disabled else "", E(o)) for o in opts)


def T(key, buy=None, sell=None, margin=None, mv=None, here=None, pickable=True, systems=None):
    return dict(key=key, buy=buy, sell=sell, margin=margin, mv=mv, here=here, pickable=pickable, systems=systems)


def cellp(p):
    if not p:
        return '<span class="grow__p grow__p--none"></span>'
    whole = "%s (%s) %s, %s" % (p[0], p[2], p[1], p[3])
    return '<span class="grow__p clamp1" title="%s"><b class="num">%s</b> <span class="fdate">(%s)</span> %s</span>' % (E(whole), p[0], p[2], E(p[1]))


def grow(r, ticked=False, refused=False, here_on=False):
    cls = "orow grow" + (" orow--picked" if ticked else "") + (" orow--refused" if refused else "") + ("" if r["pickable"] else " orow--nopick")
    tick = '<label class="tick%s%s"><input type="checkbox"%s%s>%s</label>' % (" tick--refused" if refused else "", "" if r["pickable"] else " tick--off",
                                                                             " checked" if ticked else "", "" if r["pickable"] else " disabled", ic("check"))
    mg = ('<span class="grow__m num%s">%s</span>' % (" gc__m--neg" if (r["mv"] or 0) < 0 else "", E(r["margin"]))) if r["margin"] else '<span class="grow__m"></span>'
    hb, hs = (r["here"] or (None, None)) if here_on else (None, None)
    hcell = lambda v: ('<span class="grow__h num">%s</span>' % E(v)) if v else '<span class="grow__h"></span>'
    name = t("span", "grow__name", r["key"]) + ('' if r["pickable"] else '<span class="grow__no">can\'t be picked</span>')
    sysw = " · ".join(x for x in ("Buy in " + r["buy"][3] if r["buy"] else None, "sell in " + r["sell"][3] if r["sell"] else None) if x)

    def f(lab, v, cl=""):
        return '<span class="orow__f%s"><b>%s</b><span>%s</span></span>' % (cl, lab, E(v)) if v else ""
    here2 = " · ".join(x for x in (("you buy " + hb) if hb else None, ("you sell " + hs) if hs else None) if x)
    l2 = '<p class="orow__line2">%s%s</p>' % (f("Here", here2, " grow__n2"), f("Systems", sysw))
    ref = '<p class="orow__refuse">%sSix at most: untick one to pick %s.</p>' % (ic("warn"), E(r["key"])) if refused else ""
    return '<div class="%s">%s<span class="grow__what">%s</span>%s%s%s%s%s%s%s</div>' % (
        cls, tick, name, mg, cellp(r["buy"]), cellp(r["sell"]), hcell(hb), hcell(hs), l2, ref)


def gheads(sort="margin"):
    def h(k, w, cl=""):
        return '<button class="colh%s" type="button"%s>%s%s</button>' % (cl, ' aria-sort="descending"' if k == sort else "", w, ic("down") if k == sort else "")
    return ('<div class="otab__cols"><span></span>%s%s%s%s<span class="colh colh--quiet grow__h">Buy here</span><span class="colh colh--quiet grow__h">Sell here</span>'
            '<div class="otab__cols2"><span class="colh colh--quiet grow__n2">Here</span><span class="colh colh--quiet">Systems</span></div></div>'
            % (h("key", "Goods"), h("margin", "Margin", " colh--num"), h("buy", "Buy at"), h("sell", "Sell at")))


def gtable(rows, picks=(), refused=None, state=None, first=False, here=None, filt=None, left_out=0, n_rows="124", prices_from="UEX, newest Dec 3"):
    back = '<button class="pbtn pbtn--quiet" type="button">%sBack</button>' % ic("x")
    ttl = '<div class="otab__title"><h1 class="act__kind">%sGoods</h1>%s%s</div>'
    if state:
        msg = {"loading": None, "missing": ("The goods table is missing", "This service sends no catalog of goods. Cargo shows what it has."),
               "build": ("The catalog could not be built", "The service could not read its price table. Cargo shows what it has.")}.get(state)
        if state == "noprice":
            body = '<div class="otab__state"><p class="otab__left">%sNo price table on this PC: there are no goods to pick.</p></div>' % ic("dot")
            return ('<section class="layer" aria-label="Goods"><div class="otab otab--goods"><div class="otab__top">%s</div>%s%s</div></section>'
                    % (ttl % (ic("box"), "", back), gheads(), body))
        body = '<div class="otab__state"><p class="v__wait">Loading the goods table…</p></div>' if not msg else (
            '<div class="otab__state vfail frame"><p class="vfail__t">%s</p><p class="vfail__sub">%s</p><button class="pbtn" type="button">%sTry again</button></div>' % (msg[0], msg[1], ic("live")))
        return '<section class="layer" aria-label="Goods"><div class="otab otab--goods"><div class="otab__top">%s</div>%s</div></section>' % (ttl % (ic("box"), "", back), body)
    place = '<p class="otab__place"><span class="otab__src">%s goods with a price%s</span></p>' % (n_rows, (" · at " + E(here)) if here else "")
    title = ttl % (ic("box"), place, '<span class="asof">%s</span>' % E(prices_from))
    fl = filt or {}
    n = len(picks)
    send = '<button class="pbtn otab__send" type="button"%s>%s%s</button>' % ("" if n else " disabled", ic("check"), ("Show %d %s" % (n, "good" if n == 1 else "goods")) if n else "Show goods")
    herebtns = ('<div class="seg"><label class="seg__b"><input type="checkbox"%s>Sold here</label><label class="seg__b"><input type="checkbox"%s>Bought here</label></div>'
                % (" checked" if fl.get("sold") else "", " checked" if fl.get("bought") else "")) if here else ""
    bar = ('<div class="otab__bar">%s%s%s<span class="otab__brk" aria-hidden="true"></span><p class="otab__count%s"><b class="num">%d</b> of 6 picked</p>%s</div>'
           % (seg(["Nyx", "Pyro", "Stanton", "All"], fl.get("system", "All"), "g-sys"), herebtns, back, " otab__count--full" if refused else "", n, send))
    extra = ('<p class="otab__first">Tick up to six goods to see them as cards on Cargo: where each is cheapest, where it pays most, and the margin.</p>' if first else "")
    extra += ('<p class="otab__left">%s%d picked good is not in the price table.</p>' % (ic("dot"), left_out) if left_out else "")
    body = gheads() + '<div class="otab__rows">%s</div>' % "".join(grow(r, r["key"] in picks, refused == r["key"], bool(here)) for r in rows)
    return '<section class="layer" aria-label="Goods"><div class="otab otab--goods%s"><div class="otab__top">%s%s%s</div>%s</div></section>' % (
        " otab--here" if here else "", title, bar, extra, body)


NAMES = ["Agricium", "Aluminum", "Astatine", "Beryl", "Bexalite", "Borase", "Copper", "Corundum", "Diamond", "Distilled Spirits", "Fluorine", "Gold",
         "Hephaestanite", "Hydrogen", "Iodine", "Iron", "Laranite", "Medical Supplies", "Processed Food", "Quantanium", "Quartz", "Scrap", "Silicon",
         "Stims", "Taranite", "Tin", "Titanium", "Tungsten", "Waste", "Example Goods"]


def all_rows(n=124):
    rows = []
    for i in range(n):
        nm = NAMES[i % len(NAMES)] + ("" if i < len(NAMES) else " Grade %d" % (i // len(NAMES)))
        b = 300 + (i * 977) % 40000
        mv = 2400 - i * 23
        sy = ("Stanton", "Pyro", "Nyx")[i % 3]
        sy2 = ("Stanton", "Pyro", "Nyx")[(i + 1) % 3]
        no = i >= n - 9
        rows.append(T(nm, None if (no and i % 2) else ("{:,}".format(b), ("Example Mining Outpost", "Example Station", PL40)[i % 3], "Dec %d" % (1 + i % 3), sy),
                      None if (no and not i % 2) else ("{:,}".format(b + max(mv, 50)), ("Example City", "Example Trade Hub", "Example Refinery Station")[i % 3], "Nov %d" % (24 + i % 6), sy2),
                      None if no else "{:+,} a SCU".format(mv), None if no else mv, (("{:,}".format(b + 200) + " (Dec 1)") if i % 4 == 0 else None, ("{:,}".format(b + 90) + " (Nov 28)") if i % 5 == 0 else None)))
    return rows


def ppart(goods_dd, switch=None, left_out=0):
    def grp(key, label, dd, acts):
        btns = "".join('<button class="pbtn pbtn--sm%s" type="button">%s%s</button>' % ("" if i == 0 else " pbtn--quiet", ic(icn), E(x)) for i, (icn, x) in enumerate(acts))
        return '<div class="ppick__grp" data-group="%s"><dt class="cap">%s</dt><dd>%s<div class="ppick__acts">%s</div></dd></div>' % (key, label, dd, btns)
    none = '<span class="ppick__none">Nothing picked</span>'
    acts = [("find", "Goods table"), ("x", "Clear")] + ([("live", switch)] if switch else [])
    lo = '<span class="ppick__wait">%d picked good is not in the price table</span>' % left_out if left_out else ""
    g = [grp("ores", "Ores", t("span", "ppick__ores", "Laranite 600+, Titanium", 2), [("find", "Ore table"), ("x", "Clear")]),
         grp("place", "Place", '<span class="clamp1"><b>Example Mining Outpost</b> · picked 4:04 PM</span>', [("find", "Places"), ("x", "Clear")]),
         grp("contracts", "Contracts", none, [("find", "Contract table")]),
         grp("goods", "Goods", '%s<span class="ppick__when">Picked 4:11 PM</span>%s' % (t("span", "", goods_dd, 2), lo), acts),
         grp("blueprints", "Blueprints", none, [("find", "Blueprint table")]), grp("pin", "Pin", none, [("flag", "Contracts")])]
    return ('<section class="panel__part" id="panel-picked"><h2 class="panel__h"><span class="cap">Picked</span></h2><div class="ppick" id="ppick">'
            '<dl class="ppick__list">%s</dl></div></section>' % "".join(g))


# ------------------------------------------------------------------ screens
LAYERS = {}


def screens():
    S = []
    kw = dict(auto="Live: Cargo", fd="haul", ship="Drake Golem OX", loc="Stanton")

    def add(sid, title, view, **k):
        a = dict(kw)
        a.update(k)
        S.append(P.page(sid, title, "cargo", view, **a))
    add("h1", "H1 one haul, usual lengths", contract_view(H1))
    add("h2", "H2 three contracts, the fullest usual (the stops by place)", contract_view(H2))
    add("h3-before", "H3 more than the grid, before a delivery (toned)", contract_view(H3a))
    add("h3-after", "H3 after the first haul's 24 SCU are delivered (plain)", contract_view(H3b))
    add("h3-atleast", "H3 at least 6 SCU more than the grid (toned)", contract_view(H3c))
    add("h4", "H4 a courier: both ends logged, no SCU", contract_view(H4))
    add("h5", "H5 a contract the tables do not know (brief null)", contract_view(H5))
    S400 = [dict(g, for_ship="est. +%s for 400 SCU" % format(g["margin"]["value"] * 400, ",")) for g in SIX[:3]]   # T504: the Liberator's grid
    tr6 = gcards(S400, FROM, lv="4.6").replace('data-key="cards"', 'data-key="cards" data-cut="4.5"') + trades_pane(TR3, lv="4.4")
    add("h6", "H6 the fullest: the Liberator, a haul and three goods cards and trades at once", contract_view(H6, "Pilot seat · Anvil Liberator", trade=tr6), ship="Anvil Liberator")
    add("h6-usual", "H6 at usual lengths: one haul in the Liberator, three goods cards and the trades standing under it", contract_view(H6U, "Pilot seat · Anvil Liberator", trade=tr6), ship="Anvil Liberator")
    add("h7", "H7 no stop logged at all", contract_view(H7))
    add("h8", "H8 the odd rows: short, unsized, a place not named, a pickup with no item", contract_view(H8))
    tk = dict(fd="trade", loc="Stanton")
    for bare in (False, True):
        sfx, sh = ("-bare", "bare") if bare else ("", "seat")
        where = "Example Mining Outpost · trade terminal" if bare else "Pilot seat · Drake Golem OX"
        add("g1" + sfx, "G1 six goods picked, usual" + (" (bare)" if bare else ""), trade_view(where, gcards(SIX, FROM)), shell=sh, **tk)
        add("g2" + sfx, "G2 the cards' edges" + (" (bare)" if bare else ""), trade_view(where, gcards(EDGE, FROM)), shell=sh, **tk)
        add("g3" + sfx, "G3 at a terminal, nothing picked" + (" (bare)" if bare else ""), trade_view(where, buy_here(BH)), shell=sh, **tk)
        add("g4" + sfx, "G4 after a buy: the trade run" + (" (bare)" if bare else ""),
            trade_view(where, trade_lead("Bought 64 SCU of Titanium at 7,100 (4:12 PM)", [("9,400", "Nov 26", "+147,200", "Example City"), ("9,200", "Nov 25", "+134,400", PL40),
                                                                                         ("8,900", "Nov 26", "+115,200", "Example Trade Hub")]) + trades_pane(TRADES)).replace(
                'Cargo</h1><p class="act__where clamp1" title="%s">%s' % (where, where), 'Cargo</h1><p class="act__where clamp1" title="Trade run">Trade run'), shell=sh, **tk)
    add("g2-noship", "G2 no ship known: no estimate on any card", trade_view("Example Mining Outpost · trade terminal", gcards([dict(g, for_ship=None) for g in SIX[:3]], FROM)), **tk)
    add("g4-nosum", "G4 the session's list was cut: rows, no sum", trade_view("Trade run", trade_lead("Bought 64 SCU of Titanium at 7,100 (4:12 PM)", [("9,400", "Nov 26", "+147,200", "Example City")]) + trades_pane(TRADES0)), **tk)
    plan_ref = ('<div class="blk act__main" data-key="main" data-cut="2"><div class="act__ref frame"><div class="ref"><h2 class="cap">Trade</h2>'
                '<p class="clamp3">Plan: buy Titanium at Example Mining Outpost, sell it at Example City</p></div></div></div>')
    sw = '<div class="blk cg-sw" data-key="sw"><p class="ores__from clamp1">Plan: Run A, the trade leg</p><button class="pick swl" type="button">%s<span class="clamp1">Show my picks</span></button></div>' % ic("live")
    add("g5-plan", "G5 the plan speaks: its trade line, and Show my picks", trade_view("Pilot seat · Drake Golem OX", sw + plan_ref), **tk)
    add("g5-picks", "G5 after the switch: the cards, and Show the plan", trade_view("Pilot seat · Drake Golem OX", gcards(SIX[:3], FROM, switch="Show the plan")), **tk)
    empty = ('<div class="blk empty" data-key="empty"><p class="empty__t clamp2">No haul or trade under way</p>'
             '<p class="empty__sub clamp3">Stops come from contracts and trades from the log; the log cannot see the cargo grid.</p></div>')
    add("g6", "G6 nothing to show: today's view and the quiet way to the goods table", trade_view("Pilot seat · Drake Golem OX", empty, tools="Goods table"), **tk)
    add("g6-noprice", "G6 no price table on the PC: cards without figures, no buy-here", trade_view("Example Mining Outpost · trade terminal",
        gcards([G(g["key"]) for g in SIX[:4]], None)), **tk)
    add("g7", "G7 the last session's open buy", trade_view("Pilot seat · Drake Golem OX", empty.replace("No haul or trade under way", "No haul or trade under way") + trades_pane(TRADES_L), tools="Goods table"), **tk)
    tv = dict(auto="Live: Travel", fd="haul", loc="Stanton")
    S.append(P.page("v1", "V1 Travel, no plan: the place's lines, your stops there, prices there", "travel", travel_v1(), **dict(kw, **tv)))
    S.append(P.page("v2", "V2 Travel with a plan's arrival list and the two new groups", "travel", travel_v2(), **dict(kw, **tv)))
    gr = [srow("Titanium", "9,400", "Nov 26", ("9,600", "Nov 25", PL40), "bought"), srow("Laranite", "30,200", "Nov 26", ("31,000", "Nov 26", "Example Trade Hub"), "picked"),
          srow(RMC, "7,500", "Nov 30", ("7,700", "Nov 30", "Example Trade Hub"), "picked"), srow("Agricium", "26,500", "Nov 26", ("27,100", "Nov 26", "Example Station"), "picked")]
    pays = [srow("Hephaestanite", "1,750,000", "Nov 26", ("1,800,000", "Nov 26", "Example Refinery Station")), srow("Titanium", "9,400", "Nov 26", ("9,600", "Nov 25", PL40)),
            srow("Gold", "28,000", "Nov 26", ("28,400", "Nov 26", "Example Station"), cut="4"), srow("Beryl", "4,100", "Nov 26", ("4,300", "Nov 24", "Example Trade Hub"), cut="4")]
    sl = dict(kw, auto="Live: Selling (auto)", fd="trade", loc="Stanton", shell="bare")
    S.append(P.page("v3", "V3 Selling at a terminal: your goods above what this terminal pays most for", "selling", selling(gr, pays, "This terminal pays most for"), **sl))
    gr0 = [srow("Titanium", None, None, ("9,600", "Nov 25", PL40), "bought"), srow("Laranite", None, None, ("31,000", "Nov 26", "Example Trade Hub"), "picked"),
           srow(RMC, None, None, ("7,700", "Nov 30", "Example Trade Hub"), "picked")]
    plan = [srow("Quartz", None, None, ("1,710", "Nov 26", "Example City")), srow("Iron", None, None, ("420", "Nov 28", "Example Station"))]
    S.append(P.page("v4", "V4 Selling with no place price, beside a plan's own sell list", "selling", selling(gr0, plan, "The plan sells", "Place not known"), **sl))
    rows = sorted(all_rows(), key=lambda r: (r["mv"] is None, -(r["mv"] or 0), r["key"]))
    base = trade_view("Pilot seat · Drake Golem OX", empty, tools="Goods table")
    ROW_EDGE = [T("Example Buy Only", ("7,100", "Example Mining Outpost", "Dec 2", "Stanton"), None), T("Example Sell Only", None, ("9,400", "Example City", "Nov 26", "Stanton")),
                T("Example Unpickable Goods", ("410", "Example Station", "Dec 1", "Stanton"), ("520", "Example City", "Nov 26", "Stanton"), "+110 a SCU", 110, pickable=False),
                T("Quantanium", ("88,600", "Example Refinery Station", "Dec 1", "Pyro"), ("88,100", "Example Station", "Nov 30", "Stanton"), "-500 a SCU", -500),
                T(RMC, ("6,250", PL40, "Dec 2", "Pyro"), ("123,456", "Example Trade Hub", "Nov 30", "Pyro"), "+117,206 a SCU", 117206, ("6,300 (Dec 1)", "7,500 (Nov 30)"))]
    tl = dict(kw, fd="trade", loc="Stanton")
    for sid, title, layer in (
            ("t1", "T1 the goods table as it opens", gtable(rows, first=True)),
            ("t2", "T2 at a terminal, three ticked: the here columns", gtable([r for r in rows if r["key"] in ("Titanium", "Quartz", "Hydrogen")] + [r for r in rows if r["key"] not in ("Titanium", "Quartz", "Hydrogen")],
                                                                              picks=("Titanium", "Quartz", "Hydrogen"), here="Example Mining Outpost")),
            ("t3", "T3 six ticked and a seventh refused (scrolled to the refused row)", gtable([r for r in rows if r["key"] in ("Copper", "Iron")] + [r for r in rows if r["key"] == "Laranite"] + rows[12:24],
                                                                                         picks=("Titanium", "Quartz", "Hydrogen", "Agricium", "Copper", "Iron"), refused="Laranite")),
            ("t4", "T4 filters: Pyro, Sold here; a ticked row stays", gtable([r for r in rows if r["key"] == "Titanium"] + [r for r in rows if r["buy"] and r["buy"][3] == "Pyro" and r["here"] and r["here"][0]],
                                                                         picks=("Titanium",), here="Example Mining Outpost", filt={"system": "Pyro", "sold": True})),
            ("t5", "T5 rows' edges", gtable(ROW_EDGE + rows[:14], picks=(RMC,), here="Example Mining Outpost")),
            ("t6-loading", "T6 loading", gtable([], state="loading")), ("t6-build", "T6 the catalog could not be built", gtable([], state="build")),
            ("t6-missing", "T6 an older service: no goods table", gtable([], state="missing")), ("t6-noprice", "T6 no price table: no rows, the line that says so", gtable([], state="noprice")),
            ("t7", "T7 a pick the table no longer has", gtable(rows, picks=("Titanium",), left_out=1))):
        S.append(P.page(sid, title, "cargo", base, layer=layer, **tl))
        LAYERS[sid] = layer
    now = P.page  # the table over Now (its landscape regions are 27 px lower)
    nowv = ('<div class="blk now__top" data-key="top"><div class="now__place"><h2 class="cap">You are at</h2>%s<p class="place__sub clamp1">Example Moon · Stanton</p></div></div>'
            % lead("p", "place__name", "Example Mining Outpost", "name", 2))
    S.append(now("t1-now", "T1 over Now", "now", nowv, layer=gtable(rows, first=True), **dict(tl, auto="Live: Now")))
    S.append(now("t3-now", "T3 over Now", "now", nowv, layer=S and gtable([r for r in rows if r["key"] in ("Copper", "Iron")] + [r for r in rows if r["key"] == "Laranite"] + rows[12:24],
                                                                        picks=("Titanium", "Quartz", "Hydrogen", "Agricium", "Copper", "Iron"), refused="Laranite"), **dict(tl, auto="Live: Now")))
    # T504 (fix 8): every T screen over Now, not only T1 and T3 (Now's landscape regions are 27 px lower)
    for sid in ("t2", "t4", "t5", "t6-loading", "t6-build", "t6-missing", "t6-noprice", "t7"):
        S.append(now(sid + "-now", sid.upper().replace("-", " ", 1) + " over Now", "now", nowv, layer=LAYERS[sid], **dict(tl, auto="Live: Now")))
    six = "Titanium, Laranite, " + RMC + ", Hydrogen, Agricium, Quartz"
    S.append(now("p1", "P1 Picked with the GOODS group, the switch", "now", nowv, panel=ppart(six, "Show the plan"), **dict(tl, auto="Live: Now")))
    S.append(now("p1-leftout", "P1 Picked: one picked good is not in the price table", "now", nowv, panel=ppart(six, None, 1), **dict(tl, auto="Live: Now")))
    return S


def main():
    P.OUT.mkdir(exist_ok=True)
    for old in P.OUT.glob("*.html"):
        old.unlink()
    S = screens()
    for sid in S:
        f = P.OUT / ("%s.html" % sid)
        h = f.read_text(encoding="utf-8").replace('<link rel="stylesheet" href="../picks.css">',
                                                  '<link rel="stylesheet" href="../combat.css">\n<link rel="stylesheet" href="../cargo.css">')
        if not h.lstrip()[:9].lower() == "<!doctype":
            h = "<!DOCTYPE html>\n" + h
        h = h.replace('<script src="../fit.js" defer></script>', '<script src="../fit.js" defer></script>\n<script src="../type.js" defer></script>')
        f.write_text(h, encoding="utf-8")
    (HERE / "index.html").write_text("<!DOCTYPE html><meta charset=utf-8><title>CG-D Cargo mockup</title><ul>%s</ul>"
                                     % "".join('<li><a href="screens/%s.html">%s</a>' % (i, i) for i in S), encoding="utf-8")
    print(len(S), "screens")


if __name__ == "__main__":
    main()
