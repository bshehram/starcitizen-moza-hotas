/* SC Guide, You: hangar.js (plan T854, stage S3; T893). Hangar (#/hangar): the parts of user.hangar, each in a
   pane, in the stylesheet's order (.hangar > .pane:nth-child: ships, lots, bps, stand, lots2):
     1 Ships: link, where, "pledge" or "bought", what is fitted (links, a Crafted chip), the mark.
     2 Ore lots, and the lots in refinery orders (hangar.orders).
     3 Blueprints owned: link, received, from, the mark.
     4 Standing (ladder link, value, goal rank, mark; the rung and the distance to the next only when the ladder
       record's chunk is loaded and its page has a `scale` block, else those columns are left out), and what was
       turned down (rejected).
     5 Stored items, and the balance with its mark. The balance over time has no field in the store: not built.
   An empty part says one line ("Nothing stored."); an unknown place is "?". */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var view = null, drawnFor = null, drawnChannel = null, scales = {}, scaleTried = {};

  function Y() { return SCG.you; }
  function arr(v) { return Array.isArray(v) ? v : []; }
  function mk(x) { return Y().known(x && x.known) || D.unknown(); }
  function scu(s) { return s == null || s === "not read" ? D.unknown() : D.text(String(s)); }
  function part(cap, n, rows, empty, build) {
    var p = SCG.pane({cap: cap, aside: rows.length ? String(n) : null});
    if (!rows.length) p.body.appendChild(el("p", {"class": "empty1", "data-empty": cap}, empty));
    else p.body.appendChild(build(rows));
    return p;
  }

  function ships(h) {
    return part("Ships", arr(h.ships).length, arr(h.ships), "No ships.", function (rs) {
      return Y().table(["Ship", "Where", "Pledge or bought", "Fitted, not stock", "How known"], rs.map(function (s) {
        var fit = arr(s.fitted);
        var fitted = fit.length ? el("span", null, fit.map(function (x, i) {
          return [i ? ", " : null, Y().pair(x.item), x.crafted ? [" ", D.chip("Crafted")] : null, x.known ? [" ", Y().known(x.known)] : null];
        })) : el("span", "dim", "none listed");
        return [Y().pair(s.ship), Y().pair(s.at), s.pledge == null ? D.unknown() : s.pledge ? "pledge" : "bought", fitted, mk(s)];
      }), "hg-ships");
    });
  }

  function lots(h) {
    var p = part("Ore lots", arr(h.lots).length + (arr(h.lots).length === 1 ? " lot" : " lots"), arr(h.lots), "No ore lots.", function (rs) {
      return Y().table(["Ore", ">Quality", ">SCU", "Where", "How known"], rs.map(function (l) {
        return [Y().pair(l.ore), D.num(l.q), scu(l.scu), Y().pair(l.at), mk(l)];
      }), "hg-lots");
    });
    var orders = arr(h.orders);
    var g = Y().grp("In refinery orders");
    if (!orders.length) g.appendChild(el("p", "empty1", "No refinery orders."));
    else g.appendChild(Y().table(["Station", "Order", "Lots", "Ready", "How known"], orders.map(function (o) {
      return [Y().pair(o.station), String(o.label == null ? "?" : o.label),
              el("span", null, arr(o.lots).map(function (l, i) {
                return [i ? "; " : null, Y().pair(l.ore), " q", l.q == null ? D.unknown() : String(l.q), ", ", scu(l.scu), " SCU"];
              })), Y().clock(o.ready_at), mk(o)];
    }), "hg-orders"));
    p.body.appendChild(g);
    return p;
  }

  function bps(h) {
    return part("Blueprints owned", arr(h.blueprints).length, arr(h.blueprints), "No blueprints owned.", function (rs) {
      return Y().table(["Blueprint", "Received", "From", "How known"], rs.map(function (b) {
        return [Y().pair(b.bp), b.received ? D.day(b.received) : D.unknown(), b.from ? Y().pair(b.from) : D.unknown(), mk(b)];
      }), "hg-bps");
    });
  }

  /* The rung and the distance to the next, from a ladder record's scale block (rungs: [{name, min}]). */
  function rungOf(scale, value) {
    var rs = arr(scale && scale.rungs).filter(function (r) { return typeof r.min === "number"; })
                                     .sort(function (a, b) { return a.min - b.min; });
    var at = null, next = null;
    rs.forEach(function (r) { if (r.min <= value) at = r; else if (!next) next = r; });
    return {rung: at ? String(at.name) : null,
            next: next ? (next.min - value).toLocaleString("en-US") + " to " + next.name : at ? "the top rung" : null};
  }

  function standing(h) {
    var rs = arr(h.standing);
    var withScale = rs.some(function (s) { return s.ladder && scales[s.ladder[0]]; });
    var p = part("Standing", rs.length + (rs.length === 1 ? " ladder" : " ladders"), rs, "No standing recorded.", function (rows) {
      var heads = withScale ? ["Ladder", ">Value", "Rung", "Next", "Goal", "How known"] : ["Ladder", ">Value", "Goal", "How known"];
      return Y().table(heads, rows.map(function (s) {
        var cells = [s.org ? el("span", null, Y().pair(s.org), " on ", Y().pair(s.ladder)) : Y().pair(s.ladder), D.num(s.value)];
        if (withScale) {
          var sc = s.ladder && scales[s.ladder[0]], r = sc && typeof s.value === "number" ? rungOf(sc, s.value) : {};
          cells.push(r.rung == null ? D.unknown() : r.rung, r.next == null ? D.unknown() : r.next);
        }
        cells.push(s.goal_rank == null ? D.unknown() : String(s.goal_rank), mk(s));
        return cells;
      }), "hg-standing");
    });
    var rej = arr(h.rejected);
    var g = Y().grp("Turned down");
    if (!rej.length) g.appendChild(el("p", {"class": "empty1", "data-empty": "rejected"}, "Nothing turned down."));
    else g.appendChild(Y().table(["Giver", "What", "How known"], rej.map(function (x) {
      return [Y().pair(x.giver), x.what == null ? D.unknown() : String(x.what), mk(x)];
    }), "hg-rejected"));
    p.body.appendChild(g);
    return p;
  }

  function items(h, u) {
    var p = part("Stored items and balance", arr(h.items).length, arr(h.items), "Nothing stored.", function (rs) {
      return Y().table(["Item", ">How many", "Where", "Crafted", "How known"], rs.map(function (x) {
        return [Y().pair(x.item), D.num(x.n), Y().pair(x.at), x.crafted ? D.chip("Crafted") : el("span", "dim", "no"), mk(x)];
      }), "hg-items");
    });
    var g = Y().grp("Balance");
    if (u.balance && typeof u.balance.auec === "number") {
      g.appendChild(el("div", {"class": "big num", "data-balance": "1"}, D.num(u.balance.auec), " ", el("span", "dim", "aUEC")));
      g.appendChild(el("p", null, Y().known(u.balance.known)));
    } else g.appendChild(el("div", {"class": "big num", "data-balance": "1"}, D.unknown()));
    p.body.appendChild(g);
    return p;
  }

  /* Load each ladder's record chunk once; a page with a scale block gives the rung columns. */
  function loadScales(h) {
    var todo = arr(h.standing).map(function (s) { return s.ladder && s.ladder[0]; })
      .filter(function (a) { return a && D.ADDR.test(a) && !scaleTried[a]; });
    if (!todo.length || !SCG.findRecord) return;
    todo.forEach(function (a) { scaleTried[a] = true; });
    Promise.all(todo.map(function (a) {
      return SCG.findRecord(a).then(function (hit) {
        if (!hit || !hit.row || hit.row[3] == null) return;
        var n = String(hit.row[3]); if (n.length < 2) n = "0" + n;
        var file = hit.table + ".d" + n + ".js";
        if (!SCG.manifest.files || !Object.prototype.hasOwnProperty.call(SCG.manifest.files, file)) return;
        return SCG.load(file).then(function (v) {
          var rec = v && v.records && v.records[a];
          var sc = rec && arr(rec.page).filter(function (b) { return b && b.b === "scale"; })[0];
          if (sc) scales[a] = sc;
        });
      });
    })).then(function () { if (Object.keys(scales).length) draw(true); }, function () { /* the loader sets the fault */ });
  }

  function draw(keep) {
    var u = SCG.user(), body = view.body, top = keep ? body.scrollTop : 0;
    drawnFor = u; drawnChannel = SCG.channel;
    D.clear(body);
    if (!u) { Y().setClass(body, "youbody hangar-none"); Y().setText(view.where, ""); Y().noStore(body); return; }
    Y().setClass(body, "youbody hangar");
    Y().setText(view.where, "what you own and where");
    var h = u.hangar || {};
    [ships(h), lots(h), bps(h), standing(h), items(h, u)].forEach(function (p) { body.appendChild(p.el); });
    body.scrollTop = top;
    Y().namesLater(function () { draw(true); });
    if (!keep) loadScales(h);
  }

  SCG.section("hangar", {
    mount: function (host) { view = Y().mount(host, "hangar"); },
    show: function (state) {
      if (drawnFor !== SCG.user() || drawnChannel !== SCG.channel || !view.body.firstChild) draw(false);
      if (state && typeof state.scroll === "number") view.body.scrollTop = state.scroll;
    },
    hide: function () {},
    state: function () { return {scroll: view ? view.body.scrollTop : 0}; }
  });
})();
