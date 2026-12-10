"""AC-D (T579): Crafting, the blueprint table, "Picked"'s BLUEPRINTS group, Now's `crafts` and `health`, Idle's `fleet`.
python build.py  ->  screens/*.html and index.html. Shells from the picks mockup (dashboard/data/design/picks/build.py page());
built.css is web/style.css at main (built.css.from); crafting.css holds every new rule. Every text is invented.
The data is the models' shapes: .claude/scbot/notes/UPD5/briefs/AC2a.brief.md, AC2b.brief.md ("The model"), AC1.brief.md ("The catalog")."""
import html, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "picks"))
import build as P  # noqa: E402
P.OUT = HERE / "screens"
P.LABEL["crafting"] = "Crafting"
E = html.escape
Q = "?"


def ic(n):
    return '<svg class="i" aria-hidden="true"><use href="#i-%s"/></svg>' % n


def t(tag, cls, text, lines=1, extra=""):
    return '<%s class="%sclamp%d" title="%s"%s>%s</%s>' % (tag, cls + " " if cls else "", lines, E(text), extra, E(text), tag)


def pad(s, n):
    assert len(s) <= n, (s, len(s))
    return s + "".join(" Example"[i % 8] for i in range(n - len(s))).rstrip() if len(s) < n else s


NAME40 = "Example Heavy Quantum Drive Mark Six Two"          # 40 characters
FROM60 = "Example Security Collective · Courier with a ship fight"
REF50 = "+12% at Example Deep Space Refinery Station (Nov 17)"   # 50 characters with the date
RMC = "Recycled Material Composite"
assert len(NAME40) == 40 and len(REF50) <= 52, (len(NAME40), len(REF50))


# ------------------------------------------------------------------ the card's data (AC2a "The model")
def N(what, amount, quality=None, alt=False, found=None, refine=None):
    return dict(what=what, amount=amount, quality=quality, alt=alt, found=found, refine=refine)


def F(text, chance, family="example/family"):
    return dict(family=family, text=text, chance=chance)


def CARD(name, kind, time, needs, more=0, stats=None, frm=None, ores=1, timer=29):
    return dict(name=name, kind=kind, time=time, needs=needs, needs_more=more, stats=stats, frm=frm, ores=ores, timer=timer)


AG = N("Agricium", "4.28 SCU", "600+", found="Example Moon 5%", refine="+7% at Example Station (Nov 17)")
TU = N("Tungsten", "1.7 SCU", "600+", found="Example Planet 3%", refine="+4% at Example Refinery Station (Nov 20)")
GEM = N("Example Gem", "3")
GEMA = N("Example Gem", "3", alt=True)
BH = F("Bounty Hunters Guild · Ship bounty", "25%: one of 12 in the pool")
C1 = CARD("Example Drive", "Ship component", "28 min", [AG, TU, GEM], stats="Quality moves: fuel use, speed", frm=dict(rows=[BH], more=0))
FULL5 = [N(RMC, "12.5 SCU", "850+", found="Example Moon 5%", refine=REF50),
         N("Laranite", "2.1 SCU", "700+", found="Example Planet 4%", refine="+3% at Example Station (Nov 26)"),
         N("Titanium", "1.25 SCU", "600+", found="Example Moon 6%", refine="+2% at Example Refinery Station (Nov 30)"),
         N("Example Crystal", "2", alt=True), N("Quartz", "0.8 SCU", found="Example Asteroid Field 9%", refine="-1% at Example Station (Nov 28)")]
FROM3 = dict(rows=[F(FROM60, "100%: one of 1 in the pool"), BH, F("Example Mercenary Group · Defend a site", "10%: one of 30 in the pool")], more=2)
C2 = [CARD(NAME40, "Ship component", "2 h 05 min", FULL5, stats="Quality moves: fuel use, speed, spool time, +2 more", frm=FROM3, ores=4, timer=125),
      CARD("Example Rifle", "Personal weapon", "12 min", [dict(n, alt=(i == 3)) for i, n in enumerate(FULL5)], stats="Quality moves: damage, recoil", frm=FROM3, ores=4, timer=12),
      CARD("Example Helmet", "Armor", "9 min", FULL5, stats="Quality moves: temperature range", frm=FROM3, ores=4, timer=9),
      CARD("Example Cannon", "Ship weapon", "41 min", FULL5, stats="Quality moves: damage, heat, ammunition", frm=FROM3, ores=4, timer=41)]
SIX = [AG, N("Example Resin", "1.5 SCU"), N("Example Gem", "4", "600+"), TU, N("Example Fiber", "2", alt=True), N("Quartz", "0.4 SCU", found="Example Asteroid Field 9%")]
C3 = [CARD("Example Shield Generator", "Ship component", "35 min", SIX, more=2, stats="Quality moves: regeneration, health", frm=dict(rows=[BH], more=0), ores=3, timer=35),
      CARD("Example Medical Pen", "Personal weapon", None, [N("Example Compound", "2"), N("Example Gel", "1")], stats=None, frm=dict(rows=[], more=0), ores=0, timer=None)]
C4 = [CARD("Example Drive", "Ship component", "28 min", [AG, TU, GEM], stats="Quality moves: fuel use, speed", frm=dict(rows=[BH, F("Example Mercenary Group · Defend a site", "10%: one of 30 in the pool")], more=1)),
      CARD("Example Cooler", "Ship component", "22 min", [AG, N("Copper", "0.9 SCU", "500+", found="Example Moon 7%")], stats="Quality moves: cooling", frm=dict(rows=[], more=0), ores=2, timer=22),
      CARD("Example Knife", "Personal weapon", "6 min", [TU, N("Example Alloy", "1")], stats="Quality moves: damage", frm=None, ores=1, timer=6)]


# ------------------------------------------------------------------ the card
def need(n):
    alt = n["alt"]
    tag = '<span class="bneed__alt" title="One of the options the recipe accepts: not all of them are needed">A choice</span>' if alt else ""
    q = '<span class="bneed__q num">%s</span>' % E(n["quality"]) if n["quality"] else '<span class="bneed__q"></span>'
    subs = ""
    if n["found"]:
        subs += '<p class="bneed__sub" data-cut="2.8" data-group="found"><span class="bneed__k">Found</span>%s</p>' % t("span", "", n["found"])
    if n["refine"]:
        subs += '<p class="bneed__sub" data-cut="2.9" data-group="refine"><span class="bneed__k">Refine</span>%s</p>' % t("span", "", n["refine"])
    return ('<li class="bneed%s"><span class="bneed__w"><span class="bneed__dot" aria-hidden="true"></span>%s%s</span><b class="bneed__amt num">%s</b>%s%s</li>'
            % (" bneed--alt" if alt else "", t("span", "bneed__what", n["what"], 2), tag, E(n["amount"]), q,
               ('<div class="bneed__subs">%s</div>' % subs) if subs else ""))


def frm_block(f, half):
    if f is None:
        return ""   # the contract table is missing: no FROM line at all
    if not f["rows"]:
        return ('<section class="bpc__from bpc__from--none" data-cut="2.55" data-group="from"><h3 class="cap">From</h3>'
                '<p class="bpc__none">%sNo contract family hands it out</p></section>' % ic("dot"))
    rows = []
    for i, r in enumerate(f["rows"]):
        cut = ' data-cut="2.6" data-group="from2" data-row=""' if i else ""
        rows.append('<li%s><button class="frow" type="button" title="Open the contract table at %s">%s<span class="frow__c num">%s</span>%s</button></li>'
                    % (cut, E(r["text"]), t("span", "frow__t", r["text"]), E(r["chance"]), ic("find")))
    return ('<section class="bpc__from" data-cut="2.55" data-group="from"><h3 class="cap">From</h3><ul class="frows">%s</ul>'
            '<p class="more frows__more" data-more="below" data-base="%d" hidden></p></section>' % ("".join(rows), f["more"]))


def actions(c, replace=False):
    b = []
    if c["ores"]:
        w = "Pick its ores in place of yours" if replace else "Pick its ores"
        ttl = ("Your picked ores and its %d would pass six: its ores replace yours" % c["ores"]) if replace else "Adds its ores to your picked ores"
        b.append('<button class="pbtn bpc__pick%s" type="button" title="%s">%s<span>%s</span></button>' % (" bpc__pick--replace" if replace else "", E(ttl), ic("pick"), w))
    if c["timer"]:
        b.append('<button class="pbtn pbtn--quiet" type="button" title="A quick timer named %s">%s<span>Start a timer · <b class="num">%s</b></span></button>'
                 % (E(c["name"]), ic("clock"), c["time"]))
    return '<div class="bpc__acts">%s</div>' % "".join(b) if b else ""


def card(c, lead="mats", half=False, replace=False, first=False):
    sub = '<p class="bpc__sub"><span class="bpc__kind">%s</span>%s</p>' % (E(c["kind"]), ('<span class="bpc__time">%s<b class="num">%s</b></span>' % (ic("clock"), E(c["time"]))) if c["time"] else "")
    head = '<header class="bpc__head">%s%s</header>' % (t("h2", "bpc__name", c["name"], 2), sub)
    nm = '<p class="more bneeds__more" data-more="below" data-base="%d" hidden></p>' % c["needs_more"]
    needs = ('<section class="bpc__needs"><h3 class="bneeds__h"><span class="cap">Needs</span><span class="cap">Amount</span><span class="cap">Quality</span></h3>'
             '<ul class="bneeds">%s</ul>%s</section>' % ("".join(need(n) for n in c["needs"]), nm))
    stats = '<p class="bpc__stats" data-cut="2.7" data-group="stats">%s</p>' % E(c["stats"]) if c["stats"] else ""
    fr = frm_block(c["frm"], half)
    body = (fr + needs + stats) if lead == "from" else (needs + stats + fr)
    cut = "" if first else ' data-cut="2.1" data-row="" data-name="%s"' % E(c["name"])
    return '<section class="bpc%s" data-lead="%s"%s>%s%s%s</section>' % (" bpc--half" if half else "", lead, cut, head, body, actions(c, replace))


def crafting(cards, lead="mats", picked="Picked 4:12 PM", left_out=0, replace=()):
    half = len(cards) > 2
    head = ('<div class="blk act__head" data-key="head"><header><h1 class="act__kind">%sCrafting</h1>'
            '<div class="act__tools"><button class="pbtn pbtn--sm pbtn--quiet" type="button">%sBlueprint table</button></div></header></div>' % (ic("doc"), ic("find")))
    lo = ('<p class="crf__left">%s%d picked blueprint is not in the blueprint table</p>' % (ic("dot"), left_out)) if left_out else ""
    top = '<div class="crf__top"><p class="ores__from">%s</p>%s</div>' % (E(picked), lo)
    cs = "".join(card(c, lead, half, i in replace, i == 0) for i, c in enumerate(cards))
    return head + ('<div class="blk act__hero bpcs frame" data-key="cards">%s<div class="bpcs__cards%s">%s</div>'
                   '<p class="more bpcs__more" data-more="below" data-base="0" data-word="picked" data-rowsel=".bpc" hidden></p></div>'
                   % (top, " bpcs--half" if half else (" bpcs--two" if len(cards) == 2 else ""), cs))


def crafting_missing():
    return ('<div class="blk act__head" data-key="head"><header><h1 class="act__kind">%sCrafting</h1></header></div>'
            '<div class="blk empty" data-key="empty"><p class="empty__t clamp2">No blueprint table</p>'
            '<p class="empty__sub clamp3">This service has no blueprint table, so there is nothing to pick or craft from.</p></div>' % ic("doc"))


# ------------------------------------------------------------------ the blueprint table (the catalog's rows, AC1 "The catalog")
def R(name, kind, slot, size, time, needs, q, frm, nopick=False):
    return dict(name=name, kind=kind, slot=slot, size=size, time=time, needs=needs, q=q, frm=frm)


KINDS = [("Ship component", "Quantum drive", "S3"), ("Personal weapon", "Rifle", None), ("Armor", "Helmet", None), ("Ship weapon", "Cannon", "S4"),
         ("Ship component", "Cooler", "S2"), ("Armor", "Core", None), ("Personal weapon", "Pistol", None), ("Ship component", "Shield generator", "S3")]
WORDS = ["Drive", "Rifle", "Helmet", "Cannon", "Cooler", "Core", "Pistol", "Shield Generator"]
ORES = ["Agricium 4.28", "Tungsten 1.7", "Laranite 2.1", "Titanium 1.25", "Copper 0.9", "Quartz 0.8", "Gold 0.5"]


def rows_all(n=40):
    out = []
    for i in range(n):
        k = KINDS[i % len(KINDS)]
        nm = "Example %s %s" % (["Alpha", "Bravo", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliet", "Kilo"][i // len(KINDS) % 10], WORDS[i % len(WORDS)])
        needs = ", ".join(ORES[(i + j) % len(ORES)] for j in range(2 + i % 3)) + (", Example Gem 3 (a choice)" if i % 4 == 0 else "")
        fn = (3, 1, 0, 2, 5, 1, 0, 4)[i % 8]
        frm = "%d contract famil%s" % (fn, "y" if fn == 1 else "ies") if fn else "No contract family"
        mins = 6 + (i * 7) % 50
        out.append(R(nm, k[0], k[1], k[2], "%d min" % mins, needs, ("600", "700", None, "500", "850")[i % 5], frm))
    return out


ROWS = rows_all()
T6 = R(NAME40, "Ship component", "Quantum drive", "S3", "2 h 05 min", RMC + " 12.5, Laranite 2.1, Titanium 1.25, Quartz 0.8, Example Crystal 2 (a choice)", "850", Q)


def brow(r, ticked=False, refused=False, opened=False):
    cls = "orow brow" + (" orow--picked" if ticked else "") + (" orow--refused" if refused else "") + (" brow--open" if opened else "")
    tick = '<label class="tick%s"><input type="checkbox"%s>%s</label>' % (" tick--refused" if refused else "", " checked" if ticked else "", ic("check"))
    kind = " · ".join(x for x in (r["kind"], r["slot"], r["size"]) if x)
    name = '<span class="brow__what">%s%s</span>' % (t("span", "brow__name", r["name"]), t("span", "brow__kind", kind))
    tm = '<span class="brow__time num">%s</span>' % E(r["time"]) if r["time"] else '<span class="brow__time"></span>'
    q = '<span class="brow__q num">%s</span>' % (E(r["q"]) + "+") if r["q"] else '<span class="brow__q"></span>'
    fq = r["frm"] == Q
    fr = '<span class="brow__from%s">%s</span>' % (" brow__from--none" if r["frm"].startswith("No ") else (" brow__from--q" if fq else ""), E(r["frm"]))
    ref = '<p class="orow__refuse">%sFour at most: untick one to pick %s.</p>' % (ic("warn"), E(r["name"])) if refused else ""
    det = ""
    if opened:
        det = ('<div class="brow__open"><dl class="ofacts"><div class="ofacts__col">'
               '<div class="ofact"><dt>Needs</dt><dd><span>Agricium 4.28 SCU 600+</span><span>Tungsten 1.7 SCU 600+</span><span>Example Gem 3 (a choice)</span></dd></div>'
               '<div class="ofact"><dt>Quality</dt><dd><span>moves fuel use, speed</span></dd></div></div><div class="ofacts__col">'
               '<div class="ofact"><dt>From</dt><dd><span>Bounty Hunters Guild · Ship bounty, 25%</span><span>Example Mercenary Group · Defend a site, 10%</span>'
               '<span>Example Security Collective · Courier with a ship fight, 100%</span></dd></div></div></dl></div>')
    return '<div class="%s">%s%s%s%s%s%s%s%s</div>' % (cls, tick, name, t("span", "brow__needs", r["needs"], 2), q, tm, fr, ref, det)


def seg(opts, on):
    return '<div class="seg">%s</div>' % "".join('<label class="seg__b"><input type="radio" name="bk"%s>%s</label>' % (" checked" if o == on else "", E(o)) for o in opts)


def btable(rows, picks=(), refused=None, state=None, first=False, kind="All", fam=False, search="", opened=None, layer=True):
    back = '<button class="pbtn pbtn--quiet" type="button">%sBack</button>' % ic("x") if layer else ""
    ttl = '<div class="otab__title"><h1 class="act__kind">%sBlueprints</h1>%s%s</div>'
    wrap = (lambda inner: '<section class="layer" aria-label="Blueprints">%s</section>' % inner) if layer else (lambda inner: inner)
    if state == "build":
        body = ('<div class="otab__state vfail frame"><p class="vfail__t">The blueprint table could not be built</p><p class="vfail__sub">'
                'The service could not read its blueprint table.</p><button class="pbtn" type="button">%sTry again</button></div>' % ic("live"))
        return wrap('<div class="otab otab--bp"><div class="otab__top">%s</div>%s</div>' % (ttl % (ic("doc"), "", back), body))
    place = '<p class="otab__place"><span class="otab__src">1,627 blueprints in this build\'s table</span></p>'
    n = len(picks)
    send = '<button class="pbtn otab__send" type="button"%s>%s%s</button>' % ("" if n else " disabled", ic("check"), ("Show %d blueprint%s" % (n, "" if n == 1 else "s")) if n else "Show blueprints")
    find = ('<label class="find__box otab__find">%s<input type="text" placeholder="Find by name" value="%s" aria-label="Find a blueprint by name"></label>' % (ic("find"), E(search)))
    famb = '<div class="seg"><label class="seg__b"><input type="checkbox"%s>Has a contract family</label></div>' % (" checked" if fam else "")
    bar = ('<div class="otab__bar">%s<span class="otab__brk" aria-hidden="true"></span>%s%s%s<p class="otab__count%s"><b class="num">%d</b> of 4 picked</p>%s</div>'
           % (seg(["All", "Armor", "Personal weapon", "Ship weapon", "Ship component", "Other"], kind), find, famb, back, " otab__count--full" if refused else "", n, send))
    extra = ('<p class="otab__first">Tick up to four blueprints to see them as cards on Crafting: what each takes, where its ore is found, and where it comes from.</p>' if first else "")
    heads = ('<div class="otab__cols"><span></span><button class="colh" type="button" aria-sort="ascending">Blueprint%s</button><span class="colh colh--quiet">Needs</span>'
             '<span class="colh colh--quiet colh--num">Quality</span><button class="colh colh--num" type="button">Time</button><button class="colh" type="button">From</button></div>' % ic("down"))
    body = heads + '<div class="otab__rows">%s</div>' % "".join(brow(r, r["name"] in picks, refused == r["name"], opened == r["name"]) for r in rows)
    return wrap('<div class="otab otab--bp"><div class="otab__top">%s%s%s</div>%s</div>' % (ttl % (ic("doc"), place, ""), bar, extra, body))


# ------------------------------------------------------------------ Picked (the desk panel)
def ppart(bp_dd, left_out=0):
    def grp(key, label, dd, acts):
        btns = "".join('<button class="pbtn pbtn--sm%s" type="button">%s%s</button>' % ("" if i == 0 else " pbtn--quiet", ic(icn), E(x)) for i, (icn, x) in enumerate(acts))
        return '<div class="ppick__grp" data-group="%s"><dt class="cap">%s</dt><dd>%s<div class="ppick__acts">%s</div></dd></div>' % (key, label, dd, btns)
    lo = '<span class="ppick__wait">%d picked blueprint is not in the blueprint table</span>' % left_out if left_out else ""
    g = [grp("ores", "Ores", t("span", "ppick__ores", "Laranite 600+, Titanium", 2), [("find", "Ore table"), ("x", "Clear")]),
         grp("place", "Place", '<span class="clamp1"><b>Example Mining Outpost</b> · picked 4:04 PM</span>', [("find", "Places"), ("x", "Clear")]),
         grp("contracts", "Contracts", t("span", "", "Bounty Hunters Guild · Ship bounty", 2) + '<span class="ppick__when">Picked 3:58 PM</span>', [("find", "Contract table"), ("x", "Clear")]),
         grp("goods", "Goods", t("span", "", "Titanium, Laranite", 2) + '<span class="ppick__when">Picked 4:11 PM</span>', [("find", "Goods table"), ("x", "Clear")]),
         grp("blueprints", "Blueprints", '%s<span class="ppick__when">Picked 4:12 PM</span>%s' % (t("span", "", bp_dd, 2), lo), [("find", "Blueprint table"), ("x", "Clear")]),
         grp("pin", "Pin", '<span class="ppick__none">Nothing picked</span>', [("flag", "Contracts")])]
    return ('<section class="panel__part" id="panel-picked"><h2 class="panel__h"><span class="cap">Picked</span></h2><div class="ppick" id="ppick">'
            '<dl class="ppick__list">%s</dl></div></section>' % "".join(g))


# ------------------------------------------------------------------ Now
def now_view(crafts=None, more=0, health=None, contract=False, timer=False, here=False, picked=True, pname="Example Mining Outpost"):
    top = ('<div class="blk now__top" data-key="top"><div><div class="now__place"><h2 class="cap">You are at</h2>%s<p class="place__sub clamp1">Near Example Moon</p></div>%s</div></div>'
           % (t("p", "place__name", pname, 2), ('<div class="now__count count frame"><h2 class="cap">Refinery</h2><b class="count__fig num">0:42:10</b>'
                                              '<span class="meter mv55" style="--v:0.55"><i></i></span><p class="count__sub"><b class="clamp1">Example Refinery Station</b>'
                                              '<span class="clamp2">Laranite · ready at 4:54 PM</span></p></div>') if timer else ""))
    b = [top]
    if health:
        b.append('<div class="blk act__next act__next--warn now__health" data-key="health" data-cut="3.1"><p>%s<span class="cap">Health</span>%s</p></div>' % (ic("warn"), t("span", "", health, 2)))
    if contract:
        b.append('<div class="blk now__contract" data-key="con" data-cut="3"><article class="contract contract--compact"><header class="contract__head"><p class="contract__giver">'
                 '<span class="contract__from">From</span><b class="clamp1">Bounty Hunters Guild</b></p><span class="contract__kind clamp1">Ship bounty</span>'
                 '<span class="contract__pay"><b class="num">18,250</b> aUEC</span></header><h2 class="contract__title clamp2">Kill the Example Outlaw near Example Moon</h2>'
                 '<p class="contract__count">Contract 1 of 2 · pinned</p></article></div>')
    duo = []
    if here:
        duo.append('<section class="hblk frame hblk--here" data-cut="6.5" data-fresh=""><h2 class="hblk__h"><span class="cap">Here</span><span class="asof">Example Mining Outpost · from the log</span></h2>'
                   '<ul class="hlist"><li>%s<span class="clamp1">Rocks here: Iron, Quartz, Laranite</span></li><li>%s<span class="clamp1">Refinery: Laranite +3%% (Oct 24)</span></li>'
                   '<li>%s<span class="clamp1">Buys Titanium at 9,400 (Nov 26)</span></li></ul></section>' % (ic("pick"), ic("flask"), ic("sell")))
    lis = []
    if picked:
        lis.append('<li>%s<span class="clamp2">Laranite 600+, Titanium</span></li><li>%s<span class="clamp1">Place: Lyria (picked 4:04 PM)</span></li>' % (ic("pick"), ic("pin")))
    if crafts:
        lis.extend('<li class="hlist__craft" data-cut="6.7" data-group="crafts">%s%s</li>' % (ic("doc"), t("span", "", x)) for x in crafts)
        if more:
            lis.append('<li class="hlist__more" data-cut="6.7" data-group="crafts"><span class="more">+%d more</span></li>' % more)
    if lis:
        duo.append('<section class="hblk frame hblk--picked" data-cut="6" data-fresh=""><h2 class="hblk__h"><span class="cap">Picked</span><span class="asof">4:12 PM</span></h2>'
                   '<ul class="hlist">%s</ul></section>' % "".join(lis))
    if duo:
        b.append('<div class="blk now__duo" data-key="duo"><div>%s</div></div>' % "".join(duo))
    if timer:
        b.append('<div class="blk now__more" data-key="more"><div><div class="now__timers" data-cut="4"><h2 class="cap">Other timers</h2><ul class="trows"><li class="trow">'
                 '<span class="clamp1">Example timer</span><b class="num">0:18:05</b></li></ul></div></div></div>')
    return "".join(b)


# ------------------------------------------------------------------ Idle
SEEN = ("ship", "seen")
FLEET3 = [("Drake Golem OX", "Seat left at Example Station, Nov 30, 3:05 PM", "seen"), ("Origin M80", "Retrieved at Example City, Nov 29, 6:40 PM", "retrieved"),
          ("Anvil C8R Pisces Rescue", "Destroyed, Nov 28, 9:12 PM", "destroyed")]
PL60 = "Example Deep Space Refinery and Trade Station Seven Annex B2"
FLEET6 = [("Anvil C8R Pisces Rescue", "Seat left at %s, Nov 30, 3:05 PM" % PL60[:60], "seen"), ("Drake Golem OX", "Stored at Example Station, Nov 30, 2:41 PM", "seen"),
          ("Origin M80", "Retrieved at Example City, Nov 29, 6:40 PM", "retrieved"), ("Anvil Liberator", "Quantum route set, Nov 29, 5:02 PM", "seen"),
          ("Drake Golem Teach's Special", "Destroyed, Nov 28, 9:12 PM", "destroyed"), ("Argo MOLE", "Seen at Example City, Nov 27, 8:15 PM", "seen")]
MARK = {"seen": ("ship", "Seen"), "retrieved": ("check", "Retrieved"), "destroyed": ("x", "Destroyed")}


def fleet(rows, more=0):
    lis = []
    for i, (s, txt, st) in enumerate(rows):
        icn, w = MARK[st]
        cut = ' data-cut="3.5" data-row=""' if i >= 3 else ""
        lis.append('<li class="fleet__row fleet__row--%s"%s><span class="fleet__m" title="%s">%s</span>%s%s</li>' % (st, cut, w, ic(icn), t("b", "fleet__ship", s), t("span", "fleet__t", txt)))
    return ('<section class="blk fleet frame" data-key="fleet" aria-label="Fleet"><h2 class="label"><span class="cap">Fleet</span><span class="asof">The last the log saw of each ship</span></h2>'
            '<ul class="fleet__rows">%s</ul><p class="more fleet__more" data-more="below" data-base="%d" hidden></p></section>' % ("".join(lis), more))


def idle_view(fl=None, ships=True, picked=None, place60=False, notes=True):
    hello = ('<div class="blk idle__hello" data-key="hello"><h1 class="idle__state clamp1">Nothing running</h1>'
             '<p class="idle__since clamp1">Last session Mon, Nov 30 · 1:42 PM to 3:40 PM</p></div>')
    facts = '<div class="blk facts figs frame" data-key="facts">%s</div>' % "".join(
        '<div class="fig"><p class="fig__line"><b class="fig__num num">%s</b></p><p class="fig__sub clamp2">%s</p></div>' % (v, w)
        for v, w in (("1:58", "played"), ("4", "places"), ("1", "contracts done"), ("147,200", "aUEC from sales"), ("0", "deaths")))
    lastk = ('<section class="blk lastk frame" data-key="last" aria-label="Last known"><h2 class="label"><span class="cap">Last known</span></h2><div class="lastk__body">'
             '<div class="lastk__bal"><p class="fig__line"><b class="fig__num num">1,284,350</b><span class="fig__unit">aUEC</span></p><p class="asof">As of 3:40 PM</p></div>'
             '<div class="lastk__ship"><b class="lastk__name">Drake Golem OX</b><span class="asof">As of 3:38 PM</span><span class="lastk__row"><span class="lastk__k">H2</span>'
             '<span class="meter meter--live" style="--v:0.74"><i></i></span><b class="lastk__v">74%</b><span class="asof">As of 3:38 PM</span></span></div></div></section>')
    pl = "Area 18, %s, Example Moon, Example City" % (PL60 if place60 else "Example Station")
    lis = '<li><b>Places</b><span>%s</span></li>' % t("span", "", pl, 3)
    if ships:
        lis += '<li class="idle__ships"><b>Ships</b><span>%s</span></li>' % t("span", "", "Drake Golem OX, Origin M80, Anvil C8R Pisces Rescue", 3)
    if picked:
        lis += '<li data-cut="5" data-fresh=""><b>Picked</b><span>%s</span></li>' % t("span", "", picked, 2)
    lis += '<li class="list--ok"><b>Waiting</b><span>%s%s</span></li>' % (ic("ok"), t("span", "", "Laranite at Example Refinery Station: Work order complete at 12:40 PM", 3))
    nx = ('<div class="idle__next"><h2 class="cap">Notes</h2><p class="note" data-cut="4" data-row="">%s<span class="clamp2">Switch on the AB6 base before you start the game</span></p>'
          '<p class="more note__more" data-more="below" data-base="0" hidden></p></div>') % ic("warn") if notes else ""
    bottom = '<div class="blk idle__bottom" data-key="bottom"><div>%s<div class="idle__last frame" data-cut="3"><h2 class="cap">Last session</h2><ul class="list">%s</ul></div></div></div>' % (nx, lis)
    return hello + facts + lastk + (fleet(*fl) if fl else "") + bottom


# ------------------------------------------------------------------ screens
def screens():
    S = []
    hand = dict(auto="Live: Now", fd="station_hand", loc="Stanton", ship="Drake Golem OX", bar=True, live_would="Now")

    def C(sid, title, view):      # the governing region (bare + bar) and the also region (in a seat + bar)
        S.append(P.page(sid, title, "crafting", view, shell="bare", **hand))
        S.append(P.page(sid + "-seat", title + " (in a seat)", "crafting", view, shell="seat", **hand))
    C("c1", "C1 one blueprint, the usual (materials first)", crafting([C1]))
    C("c1-from", "C1, question 1 option B: the source first", crafting([C1], lead="from"))
    C("c2", "C2 the fullest: four cards of five needs (materials first)", crafting(C2, picked="Picked 4:12 PM"))
    C("c2-from", "C2, question 1 option B: the source first", crafting(C2, lead="from"))
    C("c3", "C3 six needs and +2 more, a count need, a need with no ore, no time, no ore need", crafting(C3))
    C("c4", "C4 FROM three ways: rows, known none, absent", crafting(C4))
    C5 = btable(ROWS, first=True, layer=False)
    C("c5", "C5 nothing picked: the blueprint table in the view's place", C5)
    C("c6", "C6 the blueprint table missing", crafting_missing())
    c7 = [CARD("Example Drive", "Ship component", "28 min", [AG, TU, GEM], stats="Quality moves: fuel use, speed", frm=dict(rows=[BH], more=0), ores=2),
          CARD("Example Cannon", "Ship weapon", "41 min", FULL5[:3] + [N("Copper", "0.9 SCU", "500+", found="Example Moon 7%"), N("Gold", "0.5 SCU")], stats="Quality moves: damage, heat",
               frm=dict(rows=[BH], more=0), ores=5, timer=41)]
    C("c7", "C7 Pick its ores both ways: adding (2 + 3 picked) and replacing (5 + 3 would pass six)", crafting(c7, replace=(1,)))
    C("c8", "C8 one pick left out: the table no longer has it", crafting([C1, C4[1]], left_out=1))
    over = dict(auto="Live: Now", fd="station_hand", loc="Stanton", ship="Drake Golem OX")
    base = crafting([C1])
    tl = [("t1", "T1 the blueprint table as it opens", btable(ROWS, first=True)),
          ("t2", "T2 two ticked, the draft pending", btable([r for r in ROWS if r["name"] in ("Example Alpha Drive", "Example Alpha Rifle")] + ROWS[2:30], picks=("Example Alpha Drive", "Example Alpha Rifle"))),
          ("t3", "T3 four ticked and a fifth refused", btable(ROWS[:4] + [ROWS[9]] + ROWS[4:9] + ROWS[10:30], picks=tuple(r["name"] for r in ROWS[:4]), refused=ROWS[9]["name"])),
          ("t3-filter", "T3b filters: Ship component, Has a contract family, a name typed; the ticked rows stay", btable(
              [r for r in ROWS if r["kind"] == "Ship component" and not r["frm"].startswith("No ") and "drive" in r["name"].lower()], picks=(ROWS[0]["name"],), kind="Ship component", fam=True, search="drive")),
          ("t4", "T4 a row open (needs two catalog keys: drawn as a proposal)", btable(ROWS[:12], opened=ROWS[0]["name"])),
          ("t5", "T5 the catalog could not be built", btable([], state="build")),
          ("t6", "T6 the longest row", btable([T6] + ROWS[:20], picks=(NAME40,)))]
    for sid, title, layer in tl:
        S.append(P.page(sid, title, "crafting", base, layer=layer, shell="bare", **hand))
        S.append(P.page(sid + "-seat", title + " (in a seat)", "crafting", base, layer=layer, shell="seat", **hand))
        if sid in ("t1", "t3"):
            S.append(P.page(sid + "-now", title + " (over Now)", "now", now_view(), layer=layer, **over))
    four = "Example Drive, %s, Example Rifle, Example Helmet" % NAME40
    S.append(P.page("p1", "P1 Picked with the BLUEPRINTS group whole", "now", now_view(), panel=ppart(four, 1), **over))
    cr = ["Example Drive: Agricium 4.28 SCU, Tungsten 1.7 SCU", "%s: %s 12.5 SCU, Laranite 2.1 SCU" % (NAME40, RMC)]
    for shell in ("seat", "bare"):
        sfx = "" if shell == "seat" else "-bare"
        S.append(P.page("n1" + sfx, "N1 Now with crafts", "now", now_view(cr, 3), shell=shell, **over))
        S.append(P.page("n2" + sfx, "N2 Now with health", "now", now_view(health="Severe injury: left arm, tier 2", picked=False), shell=shell, **over))
        S.append(P.page("n3" + sfx, "N3 the fullest Now: health, contract, place digest, crafts, a timer", "now",
                        now_view(cr, 3, health="Severe injury: left arm, tier 2", contract=True, timer=True, here=True), shell=shell, **over))
    idle = dict(auto="Live: Idle", fd="idle", loc="Stanton", ship="Drake Golem OX", shell="bare", game="idle")
    S.append(P.page("i1", "I1 the fleet block, three states (question 2 option A: no Ships line)", "idle", idle_view((FLEET3,), ships=False), **idle))
    S.append(P.page("i1-ships", "I1, question 2 option B: the Ships line kept", "idle", idle_view((FLEET3,), ships=True), **idle))
    S.append(P.page("i2", "I2 six rows and +2 more, a place of 60 characters, every block", "idle",
                    idle_view((FLEET6, 2), ships=False, picked="Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle", place60=True), **idle))
    S.append(P.page("i2-ships", "I2, option B: the Ships line kept", "idle",
                    idle_view((FLEET6, 2), ships=True, picked="Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle", place60=True), **idle))
    S.append(P.page("i3", "I3 no fleet block; Picked names the blueprints", "idle",
                    idle_view(None, ships=True, picked="Laranite 600+, Titanium · place: Lyria (picked Nov 30, 4:04 PM) · craft: Example Drive, Example Rifle"), **idle))
    return S


def main():
    P.OUT.mkdir(exist_ok=True)
    for old in P.OUT.glob("*.html"):
        old.unlink()
    S = screens()
    for sid in S:
        f = P.OUT / ("%s.html" % sid)
        h = f.read_text(encoding="utf-8").replace('<link rel="stylesheet" href="../picks.css">', '<link rel="stylesheet" href="../crafting.css">')
        if not h.lstrip()[:9].lower() == "<!doctype":
            h = "<!DOCTYPE html>\n" + h
        h = h.replace('<script src="../fit.js" defer></script>', '<script src="../fit.js" defer></script>\n<script src="../type.js" defer></script>')
        if sid.startswith("c5"):   # the table in the view's place: the host takes v--table, as Mining's does (built: .v--table)
            h = h.replace('class="v v--crafting"', 'class="v v--table"', 1)
        f.write_text(h, encoding="utf-8")
    (HERE / "index.html").write_text("<!DOCTYPE html><meta charset=utf-8><title>AC-D Crafting mockup</title><ul>%s</ul>"
                                     % "".join('<li><a href="screens/%s.html">%s</a>' % (i, i) for i in S), encoding="utf-8")
    print(len(S), "screens")


if __name__ == "__main__":
    main()
