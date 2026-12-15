/* SC Guide, You: now.js (plan T854, stage S3; T893). Now (#/now): the current objective (its number, title and
   chip; its one next step as the view's largest text; the needs table; "Open the plan"), the other objectives
   (five at most, then "N done · M set aside"), the questions waiting (one amber block per now.asks entry), ships
   and balance, refinery orders as clock times (never a countdown: nothing here ticks), and the journal's newest.
   The user's answer of Dec 15, 2026: ONE next step per objective, the plan one click away (no steps list).
   Panes come in the stylesheet's order (.now > .pane:nth-child: obj, other, ref, ships, jour). */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var OTHER = 5;
  var view = null, drawnFor = null, drawnChannel = null, scroll = 0;

  function Y() { return SCG.you; }
  function isAside(o) { return o.status === "blocked" && o.chip === "Set aside"; }
  function objLink(o, words) { return D.link("objective:" + o.id, words); }

  function current(u, objs) {
    var id = u.now && u.now.objective;
    return id == null ? null : objs.filter(function (o) { return o.id === id; })[0] || null;
  }

  function objPane(u, o, objs) {
    var p = SCG.pane({cap: "Current objective", cls: "now-obj"});
    if (!o) {
      var planned = objs.filter(function (x) { return x.status === "planned"; }).length;
      p.body.appendChild(el("p", {"class": "empty1", "data-empty": "objective"}, "No objective is current. ",
                            el("a", {"class": "lnk", href: "#/plans"}, "Open Plans"),
                            " to see the " + planned + " planned " + (planned === 1 ? "one." : "ones.")));
      return p.el;
    }
    p.body.appendChild(el("div", "objt", el("span", "n", String(o.n == null ? "?" : o.n)), " ",
                          el("span", "objt__t", o.title == null ? D.unknown() : String(o.title)), D.chip(o.chip)));
    var g = Y().grp("Next step");
    g.appendChild(el("p", "next", o.next_step == null ? D.unknown() : String(o.next_step)));
    p.body.appendChild(g);
    var needs = Y().needsPart(o.needs);
    if (needs) { var gn = Y().grp("What it still needs"); gn.appendChild(needs); p.body.appendChild(gn); }
    var go = Y().grp(null);
    go.appendChild(el("a", {"class": "lnk", href: "#/plans/objective:" + encodeURIComponent(o.id), "data-open": "plan"}, "Open the plan"));
    p.body.appendChild(go);
    return p.el;
  }

  function otherPane(u, cur, objs) {
    var asks = (u.now && u.now.asks) || [];
    var p = SCG.pane({cap: asks.length ? "Other objectives and questions" : "Other objectives"});
    var rest = objs.filter(function (o) { return o !== cur && o.status !== "done" && !isAside(o); });
    var done = objs.filter(function (o) { return o.status === "done"; }).length;
    var aside = objs.filter(isAside).length;
    var items = rest.slice(0, OTHER).map(function (o) {
      return [el("span", "grow", String(o.n == null ? "?" : o.n), " · ", objLink(o, String(o.title))), D.chip(o.chip)];
    });
    items.push([el("a", {"class": "lnk", href: "#/plans", "data-count": "done-aside"}, done + " done · " + aside + " set aside")]);
    p.body.appendChild(Y().lines(items));
    if (asks.length) {
      var g = Y().grp(null);
      asks.forEach(function (a) {
        g.appendChild(Y().ask(a.text, D.link(a.in, "from " + Y().nameOr(a.in))));
      });
      p.body.appendChild(g);
    }
    return p.el;
  }

  function ordersPane(u) {
    var p = SCG.pane({cap: "Refinery orders", aside: "clock times, not countdowns"});
    var orders = (u.now && u.now.orders) || [];
    if (!orders.length) { p.body.appendChild(el("p", {"class": "empty1", "data-empty": "orders"}, "No refinery orders.")); return p.el; }
    p.body.appendChild(Y().lines(orders.map(function (o) {
      return [el("span", "grow", Y().pair(o.station), " · ", el("span", "olabel", String(o.label == null ? "?" : o.label))),
              el("span", "end", o.state === "ready" ? "ready since " : "ready ", Y().clock(o.ready_at)), Y().known(o.known)];
    })));
    return p.el;
  }

  function shipsPane(u) {
    var p = SCG.pane({cap: "Ships and balance"});
    var ships = (u.now && u.now.ships) || [], hs = (u.hangar && u.hangar.ships) || [];
    if (!ships.length) p.body.appendChild(el("p", "empty1", "No ships."));
    else p.body.appendChild(Y().lines(ships.map(function (s) {
      var h = hs.filter(function (x) { return x.ship && s.ship && x.ship[0] === s.ship[0]; })[0];
      return [el("span", "grow", Y().pair(s.ship), " · ", Y().pair(s.at)), h ? Y().known(h.known) : null];
    })));
    var g = Y().grp("Balance");
    if (u.balance && typeof u.balance.auec === "number") {
      g.appendChild(el("div", {"class": "big num", "data-balance": "1"}, D.num(u.balance.auec), " ", el("span", "dim", "aUEC")));
      g.appendChild(el("p", null, Y().known(u.balance.known)));
    } else g.appendChild(el("div", {"class": "big num", "data-balance": "1"}, D.unknown()));
    p.body.appendChild(g);
    return p.el;
  }

  function journalPane(u) {
    var p = SCG.pane({cap: "Newest in the journal"});
    var latest = (u.now && u.now.latest) || [];
    if (!latest.length) p.body.appendChild(el("p", "empty1", "No journal entries yet."));
    else p.body.appendChild(Y().lines(latest.map(function (e) {
      return [el("span", "grow", el("a", {"class": "lnk", href: "#/journal/" + encodeURIComponent(e.day)}, D.day(e.day)),
                 " · ", D.chip(e.kind), " ", D.tokens(e.title))];
    })));
    var g = Y().grp(null);
    g.appendChild(el("a", {"class": "lnk", href: "#/journal"}, "Open the journal"));
    p.body.appendChild(g);
    return p.el;
  }

  function draw() {
    var u = SCG.user();
    drawnFor = u; drawnChannel = SCG.channel;
    var body = view.body;
    D.clear(body);
    if (!u) { Y().setClass(body, "youbody now-none"); Y().setText(view.where, ""); Y().noStore(body); return; }
    Y().setClass(body, "youbody now");
    var objs = Array.isArray(u.objectives) ? u.objectives : [];
    var cur = current(u, objs);
    var asks = (u.now && u.now.asks) || [];
    Y().setText(view.where, cur ? "what to do next" : "nothing current" + (asks.length ? "" : "; no questions waiting"));
    body.appendChild(objPane(u, cur, objs));
    body.appendChild(otherPane(u, cur, objs));
    body.appendChild(ordersPane(u));
    body.appendChild(shipsPane(u));
    body.appendChild(journalPane(u));
    Y().namesLater(draw);
  }

  SCG.section("now", {
    mount: function (host) { view = Y().mount(host, "now"); },
    show: function (state) {
      if (drawnFor !== SCG.user() || drawnChannel !== SCG.channel || !view.body.firstChild) draw();
      var s = state && typeof state.scroll === "number" ? state.scroll : scroll;
      view.body.scrollTop = s;
    },
    hide: function () { scroll = view.body.scrollTop; },
    state: function () { return {scroll: view ? view.body.scrollTop : 0}; }
  });
})();
