/* SC Guide, You: prose.js (plan T854, stage S3; T893). What the You views share: the frame of a You section,
   the box for a missing record, links from store pairs, the needs table, the question block, and the blocks of
   prose (p, h, list, steps, table, img, ask, live) a plan or a journal entry holds.

   SCG.you = {
     mount(host, route, where) -> {body, where}     the section's header and its .youbody (class = route)
     noStore(body)                                    the one box when SCG.user() is null (ptu / no record)
     pair(p) / addr(a)                                a store pair [address, name] / a bare address as a link
     words(text)                                      a text's words as plain text (an alt, a cut row)
     needs(list) -> element                           the needs table (Material, Need, Held, At quality, Covered)
     ask(text, from) -> element                       the amber block "? QUESTION FOR YOU"
     blocks(list, opts) -> .doc element               the prose blocks; opts.heads gets [{text, el}] of each h
     clock(iso) / hhmm("08:34")                       a day and clock time as words, never a countdown
     line(...) / lines(items)                         the .lines list of the Now and Hangar panes
     table(heads, rows)                               a .tbl in its sideways-scrolling .tbl-wrap
   }
   Every node is made by SCG.dom or SCG.pane (S1's rules 1 and 2). A block or a live name this file does not know
   is drawn as "This part needs a newer app.", never skipped. */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var Y = SCG.you = {};
  var NEWER = "This part needs a newer app.";

  Y.NEWER = NEWER;

  /* The words a reader sees in a text: strings, bold, a link's name. */
  Y.words = function (t) {
    if (t == null) return "";
    if (!Array.isArray(t)) return String(t);
    return t.map(function (x) {
      if (typeof x === "string" || typeof x === "number") return String(x);
      if (Array.isArray(x) && x[0] === "b") return String(x[1] == null ? "" : x[1]);
      if (Array.isArray(x) && x[0] === "l") return String(x[2] == null ? (SCG.nameOf(x[1]) || x[1]) : x[2]);
      return "";
    }).join("").replace(/\s+/g, " ").trim();
  };

  /* A store pair [address, name] as a link; an empty or missing pair is "?" (an unknown place). */
  Y.pair = function (p) {
    if (!Array.isArray(p) || !p.length || p[0] == null || p[0] === "") return D.unknown();
    return D.link(p[0], p[1] == null ? null : p[1]);
  };
  /* A bare address (a ref, an about): its name from the search index. */
  var missing = false;
  Y.addr = function (a) {
    var n = SCG.nameOf(a);
    if (n == null) missing = true;
    return D.link(a, n);
  };
  /* A bare address's name, or the address itself until the index is loaded (then namesLater draws again). */
  Y.nameOr = function (a) {
    var n = SCG.nameOf(a);
    if (n == null) { missing = true; return String(a); }
    return n;
  };
  /* After a draw: when a bare address had no name yet, draw again once the search index has loaded. */
  Y.namesLater = function (redraw) {
    var was = missing;
    missing = false;
    if (was && SCG.whenNames && !(SCG.search && SCG.search.loaded && SCG.search.loaded())) SCG.whenNames(function () { redraw(); });
  };
  Y.known = function (k) { return k && typeof k === "object" && k.kind ? D.mark(k) : null; };

  /* "2027-01-10T14:30:00-08:00" -> "Jan 10, 2027, 2:30 PM": the clock time as stored, never a countdown. */
  Y.clock = function (iso) { var w = D.dayWords(iso); return w == null ? D.unknown() : D.text(w); };
  Y.hhmm = function (t) {
    var m = /^(\d{1,2}):(\d{2})/.exec(String(t || ""));
    if (!m) return String(t == null ? "" : t);
    var h = +m[1];
    return ((h % 12) || 12) + ":" + m[2] + " " + (h < 12 ? "AM" : "PM");
  };

  Y.section = function (route) {
    var info = SCG.sectionInfo ? SCG.sectionInfo(route) : null;
    return info && info.label ? info.label : route.charAt(0).toUpperCase() + route.slice(1);
  };

  Y.mount = function (host, route) {
    D.attr(host, "class", "main you");
    var where = el("span", "sh__where");
    host.appendChild(el("div", "sh", el("h1", "sh__t", Y.section(route)), where));
    var body = el("div", "youbody " + route);
    host.appendChild(body);
    return {body: body, where: where};
  };

  Y.setClass = function (node, cls) { D.attr(node, "class", cls); };
  Y.setText = function (node, s) { D.clear(node); node.appendChild(D.text(s)); };

  /* With no record: one box (ptu: the live channel only; live: the command that writes it). */
  Y.noStore = function (body) {
    D.clear(body);
    var p = SCG.pane({cap: "Your record"});
    if (SCG.channel === "ptu") p.body.appendChild(el("p", {"class": "empty1", "data-nostore": "ptu"}, "Your record is shown in the live channel only."));
    else p.body.appendChild(el("p", {"class": "empty1", "data-nostore": "live"}, "No record yet: ",
                                el("b", null, "python tools/guide.py build"), " writes it once ",
                                el("b", null, "guide/data/user/"), " exists."));
    body.appendChild(p.el);
  };

  Y.table = function (heads, rows, cls) {
    var right = heads.map(function (h) { return h.charAt(0) === ">"; });
    var thead = el("thead", null, el("tr", null, heads.map(function (h, i) {
      return el("th", right[i] ? "r" : null, h.replace(/^>/, ""));
    })));
    var tbody = el("tbody", null, rows.map(function (r) {
      return el("tr", null, r.map(function (c, i) { return el("td", right[i] ? "r" : null, c); }));
    }));
    return el("div", "tbl-wrap", el("table", "tbl" + (cls ? " " + cls : ""), thead, tbody));
  };

  Y.lines = function (items) { return el("ul", "lines", items.map(function (x) { return el("li", null, x); })); };
  Y.grp = function (cap, aside) {
    return el("div", "grp", cap == null ? null : el("div", "cap", cap, aside == null ? null : el("span", "aside", aside)));
  };

  function amount(s) { var n = parseFloat(s); return isFinite(n) ? n : null; }
  Y.amount = amount;

  /* The needs table: one row per need. Need "1.0 SCU at 600+"; Held "0.80 SCU"; At quality the highest q of
     its lots; Covered when held >= need, else Short and the difference; held null: "Not known" and "?". */
  Y.needs = function (needs) {
    var rows = needs.map(function (n) {
      var need = el("span", null, n.need_scu == null ? D.unknown() : n.need_scu + " SCU",
                    n.min_quality != null ? " at " + n.min_quality + "+" : null);
      var qs = (n.lots || []).map(function (l) { return l.q; }).filter(function (q) { return typeof q === "number"; });
      var top = qs.length ? D.num(Math.max.apply(null, qs)) : D.unknown();
      var held, st;
      if (n.held_scu == null) {
        held = D.unknown(); top = D.unknown();
        st = el("span", {"class": "st-none", "data-st": "none"}, "Not known");
      } else {
        held = D.text(n.held_scu + " SCU");
        var h = amount(n.held_scu), w = amount(n.need_scu);
        if (h == null || w == null) st = el("span", {"class": "st-none", "data-st": "none"}, "Not known");
        else if (h >= w) st = el("span", {"class": "st-ok", "data-st": "ok"}, "Covered");
        else st = el("span", {"class": "st-short", "data-st": "short"}, "Short " + (w - h).toFixed(2));
      }
      return [Y.pair(n.ore), need, held, top, st];
    });
    var t = Y.table(["Material", ">Need", ">Held", ">At quality", "Covered or short"], rows, "needs");
    return t;
  };
  /* The needs of an objective: the table, or the one line when no need has a lot. */
  Y.needsPart = function (needs) {
    if (!Array.isArray(needs) || !needs.length) return null;
    var any = needs.some(function (n) { return n.lots && n.lots.length; });
    if (!any) return el("p", {"class": "p dim", "data-nolots": "1"}, "No lots held: nothing to compare.");
    return Y.needs(needs);
  };

  Y.ask = function (text, from) {
    return el("div", "q", el("div", "cap", "Question for you"), el("p", null, D.tokens(text), from ? [" ", from] : null));
  };

  function hasKey(b, k) { return Object.prototype.hasOwnProperty.call(b, k); }
  var KINDS = ["p", "h", "list", "steps", "table", "img", "ask", "live"];
  function kindOf(b) {
    if (!b || typeof b !== "object" || Array.isArray(b)) return null;
    for (var i = 0; i < KINDS.length; i++) if (hasKey(b, KINDS[i])) return KINDS[i];
    return null;
  }
  function newer() { return el("p", {"class": "p dim", "data-newer": "1"}, NEWER); }

  /* live blocks: needs (objective or blueprints), standing (ladder), reach. */
  function live(b) {
    var u = SCG.user();
    if (b.live === "needs" && typeof b.objective === "string") {
      var o = u && (u.objectives || []).filter(function (x) { return x.id === b.objective; })[0];
      if (!o) return el("p", "p dim", "No objective ", b.objective, " in your record.");
      return Y.needsPart(o.needs) || el("p", {"class": "p dim", "data-noneeds": "1"}, "No materials listed for it.");
    }
    if (b.live === "needs" && Array.isArray(b.blueprints)) {
      return Y.table(["Blueprint", "Owned"], b.blueprints.map(function (a) {
        var ov = SCG.overlay(a), own = ov && (ov.owned || []).filter(function (x) { return x.what === "blueprint"; })[0];
        return [Y.addr(a), own ? el("span", null, D.chip("Owned"), own.received ? [" received ", D.day(own.received)] : null)
                                : el("span", "dim", "not owned")];
      }), "live-bps");
    }
    if (b.live === "standing" && typeof b.ladder === "string") {
      var s = u && u.hangar && (u.hangar.standing || []).filter(function (x) { return x.ladder && x.ladder[0] === b.ladder; })[0];
      if (!s) return el("p", "p dim", "No standing recorded on ", Y.addr(b.ladder), ".");
      return Y.table(["Ladder", ">Value", "Goal", "How known"],
                     [[Y.pair(s.ladder), D.num(s.value), s.goal_rank == null ? D.unknown() : s.goal_rank, Y.known(s.known) || D.unknown()]], "live-standing");
    }
    if (b.live === "reach") {
      return el("p", {"class": "p dim", "data-live": "reach"}, "The pools within reach are not in your record's data yet.");
    }
    return newer();
  }
  Y.live = live;

  /* The prose blocks as one .doc; opts.heads (an array) receives {text, el} for each h block. */
  Y.blocks = function (list, opts) {
    opts = opts || {};
    var doc = el("div", "doc");
    (Array.isArray(list) ? list : []).forEach(function (b) { doc.appendChild(Y.block(b, opts)); });
    return doc;
  };
  Y.block = function (b, opts) {
    opts = opts || {};
    var k = kindOf(b), v = k ? b[k] : null;
    if (k === "p") return el("p", "p", D.tokens(v));
    if (k === "h") {
      var h = el("h3", "h", D.tokens(v));
      if (opts.heads) opts.heads.push({text: Y.words(v), el: h});
      return h;
    }
    if ((k === "list" || k === "steps") && Array.isArray(v)) {
      return el(k === "list" ? "ul" : "ol", k === "list" ? "ul" : "steps", v.map(function (t) { return el("li", null, D.tokens(t)); }));
    }
    if (k === "table" && v && Array.isArray(v.head) && Array.isArray(v.rows)) {
      return Y.table(v.head.map(function (h) { return Y.words(h); }),
                     v.rows.map(function (r) { return (Array.isArray(r) ? r : []).map(function (c) { return D.tokens(c); }); }));
    }
    if (k === "img") {
      var alt = Y.words(b.alt);
      return el("figure", "fig", D.img(v, alt), el("figcaption", null, D.tokens(b.alt == null ? alt : b.alt)));
    }
    if (k === "ask") return Y.ask(v);
    if (k === "live") return live(b);
    return newer();
  };
})();
