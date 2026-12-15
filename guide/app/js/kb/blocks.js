/* SC Guide, Knowledge: blocks.js (plan T854, stage S2; T896). The blocks of a record's `page` (DATA.md section 6),
   each drawn from its data alone (no table, category or stat word is written here: R-A14):

     SCG.kb.blocks.draw(block, ctx) -> a node, or null when the block has nothing to show; ctx = {address, detail,
       table}. Every drawn block is a .blk section carrying data-b = its type, so a test can find it.
     SCG.kb.blocks.head(block, name, address) -> the record's header (.rh): the name, never cut, then the facts and
       the chips, with Owned and Crafted added from the overlay. The kind line is the record pane's cap (record.js).
     SCG.kb.blocks.word(value) -> the plain words of a list value or null (true "Yes", false "No", a list joined
       with ", ", null stays null and is drawn "?": R-A12).

   stats: named groups, label over value and unit. text: paragraphs. table: .tbl; past `fold` rows "Show all N",
   which opens it whole in place. tree: the loadout tree, depth 0 to 3: a head row (li.tree__h) of the block's head
   (Port, Item, Size, Type) when it has one, then a row per node [depth, port, item, size, type], one cell per head
   label (span.port, the item, span.sz, span.ty; a null size or type is "?"); with no head, the node's own cells, at
   least port, item and size (T911, after T899). scale: the ladder's rungs,
   the user's rung (the highest whose min is at most their standing) marked from SCG.overlay(ladder). note: the
   ring lines. links: one group per relation of the detail's links, then per name of its back, titled by the
   manifest's relation label (back_label for a back name) with the count; a link is SCG.dom.link, its qualifier
   after the name; unlinked words are plain text in their group; a group folds past 8 to "Show all N"; an empty
   group is left out, and with no group the block is. yours: SCG.blockFor("yours") (S3's); left out when there is
   no such function or it answers null. ref: "Community", one line per key of each entry's value (the key with _
   as spaces, first letter capital), each followed by its mark ["ref", "<source> · <day>"]. source: the record, its
   mark (the block's `mark`: game, ref, seen or user, drawn by SCG.dom.mark, user as the app's "you"; none or any
   other word "?"), then "· game <the table's build version>" (R-A13). A type this file does not know is drawn as its cap and "This part
   needs a newer app.", never dropped (DATA.md section 6). A cell is drawn by SCG.dom.tokens: null is "?". */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var KB = SCG.kb = SCG.kb || {};
  var FOLD = 8;
  var TOKEN = {b: 1, m: 1, l: 1, band: 1};
  var SIDE = {yours: true, ref: true, note: true};     // the right column of a wide record

  function arr(v) { return Array.isArray(v) ? v : []; }
  function own(o, k) { return o != null && typeof o === "object" && Object.prototype.hasOwnProperty.call(o, k); }
  function n(x) { return Number(x).toLocaleString("en-US"); }

  /* A cell: null, a string, one token or a token list. */
  function cell(v) {
    if (Array.isArray(v) && typeof v[0] === "string" && TOKEN[v[0]] === 1 && v.length > 1 && !Array.isArray(v[1])) return D.tokens([v]);
    if (typeof v === "boolean") return D.text(v ? "Yes" : "No");
    if (typeof v === "number") return D.num(v);
    return D.tokens(v);
  }

  function word(v) {
    if (v == null) return null;
    if (v === true) return "Yes";
    if (v === false) return "No";
    if (typeof v === "number") return isFinite(v) ? v.toLocaleString("en-US") : null;
    if (Array.isArray(v)) {
      var parts = v.map(word).filter(function (x) { return x != null && x !== ""; });
      return parts.length ? parts.join(", ") : null;
    }
    if (typeof v === "object") return null;
    return String(v);
  }

  function words(k) { var s = String(k).replace(/_/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); }

  function blk(type, cap, cls, body, aside) {
    return el("section", {"class": "blk" + (cls ? " " + cls : ""), "data-b": type},
              el("h3", "cap", cap == null ? "" : String(cap), aside != null ? el("span", "aside", String(aside)) : null), body);
  }

  function more(total, fn) {
    var b = el("button", {"class": "more", type: "button"}, "Show all " + n(total));
    b.addEventListener("click", function (ev) { ev.preventDefault(); fn(); });
    return b;
  }

  function stats(b) {
    return blk("stats", b.cap, null, el("div", "stats", arr(b.groups).map(function (g) {
      return el("div", "sg", g && g.label != null ? el("div", "sg__h", String(g.label)) : null,
        el("dl", null, arr(g && g.items).map(function (it) {
          it = arr(it);
          var unit = it[2];
          return el("div", null, el("dt", null, cell(it[0])),
                    el("dd", null, cell(it[1]), it[1] != null && unit != null && unit !== "" ? el("small", null, String(unit)) : null));
        })));
    })));
  }

  function text(b) {
    return blk("text", b.cap, null, arr(b.paras).map(function (p) { return el("p", "rtext", cell(p)); }));
  }

  function table(b) {
    var head = arr(b.head), align = arr(b.align), rows = arr(b.rows);
    var fold = typeof b.fold === "number" && b.fold > 0 ? b.fold : rows.length;
    var wrap = el("div", "tbl-wrap");
    function cls(i) { return align[i] === "r" ? "r" : null; }
    function draw(k) {
      D.clear(wrap);
      var width = head.length;
      wrap.appendChild(el("table", "tbl",
        el("thead", null, el("tr", null, head.map(function (h, i) { return el("th", cls(i), cell(h)); }))),
        el("tbody", null, rows.slice(0, k).map(function (r) {
          r = arr(r);
          var w = width || r.length, tds = [];
          for (var i = 0; i < w; i++) tds.push(el("td", cls(i), cell(r[i])));
          return el("tr", null, tds);
        }))));
      if (k < rows.length) wrap.appendChild(more(rows.length, function () { draw(rows.length); }));
    }
    draw(Math.min(fold, rows.length));
    return blk("table", b.cap, null, wrap);
  }

  /* A tree row's cells, by column: port, item, size, type (DATA.md section 6's node after its depth). */
  var TREE_COL = ["port", null, "sz", "ty"];

  function tree(b) {
    var head = arr(b.head), rows = [];
    function cells(vals, w, draw) {
      var out = [];
      for (var i = 0; i < w; i++) out.push(el("span", TREE_COL[i] || null, draw(vals[i])));
      return out;
    }
    if (head.length) rows.push(el("li", "d0 tree__h", cells(head, head.length, function (h) { return h == null ? "" : cell(h); })));
    arr(b.nodes).forEach(function (nd) {
      nd = arr(nd);
      var d = Math.max(0, Math.min(3, Math.floor(Number(nd[0]) || 0)));
      rows.push(el("li", "d" + d, cells(nd.slice(1), head.length || Math.max(3, nd.length - 1), cell)));
    });
    return blk("tree", b.cap, null, el("ul", "tree", rows));
  }

  function scale(b) {
    var ov = SCG.overlay(b.ladder), st = ov && ov.standing;
    var v = st && typeof st.value === "number" ? st.value : null, rungs = arr(b.rungs), mine = -1;
    rungs.forEach(function (r, i) {
      if (v != null && r && typeof r.min === "number" && r.min <= v && (mine < 0 || r.min >= rungs[mine].min)) mine = i;
    });
    var rows = rungs.map(function (r, i) {
      r = r || {};
      var goal = st && st.goal_rank != null && st.goal_rank === r.name;
      return el("tr", {"class": i === mine ? "is-you" : goal ? "is-goal" : null},
        el("td", null, String(i + 1)), el("td", null, cell(r.name)), el("td", "r", cell(r.min)),
        el("td", null, arr(r.lines).map(function (l) { return el("div", null, cell(l)); })),
        el("td", "r", own(r, "opens") ? cell(r.opens) : null));
    });
    return blk("scale", b.cap, null, el("div", "tbl-wrap", el("table", "tbl rungs",
      el("thead", null, el("tr", null, el("th", null, "#"), el("th", null, "Rank"), el("th", "r", "From"), el("th", null, "What it means"),
                                     el("th", "r", "Opens"))),
      el("tbody", null, rows))), v != null ? "you: " + n(v) : null);
  }

  function note(b) {
    return blk("note", b.cap, null, arr(b.lines).map(function (l) { return el("p", "nofiles", cell(l)); }));
  }

  function relLabel(kind, name, back) {
    var rels = (SCG.manifest && SCG.manifest.relations) || {};
    var keys = Object.keys(rels);
    for (var i = 0; i < keys.length; i++) {
      var w = keys[i].split(" "), r = rels[keys[i]] || {};
      if (!back && w[0] === kind && w[1] === name && r.label) return String(r.label);
      if (back && w[2] === kind && r.back === name && r.back_label) return String(r.back_label);
    }
    return words(name);
  }

  function group(label, items, unl) {
    var all = arr(items).map(function (x) { return {l: arr(x)}; }).concat(arr(unl).map(function (w) { return {w: w}; }));
    if (!all.length) return null;
    var box = el("div", "lg__l");
    function draw(k) {
      D.clear(box);
      all.slice(0, k).forEach(function (x) {
        if (x.l) box.appendChild(el("span", "lk", D.link(x.l[0], x.l[1]), x.l.length > 2 && x.l[2] != null ? [" ", el("span", "q", cell(x.l[2]))] : null));
        else box.appendChild(el("span", "uw", String(x.w)));
      });
      if (k < all.length) box.appendChild(more(all.length, function () { draw(all.length); }));
    }
    draw(Math.min(FOLD, all.length));
    return el("div", {"class": "lg", "data-n": String(all.length)}, el("div", "lg__h", label, " ", el("span", "n", n(all.length))), box);
  }

  function links(b, ctx) {
    var d = (ctx && ctx.detail) || {}, kind = String(ctx.address).split(":")[0], out = [];
    var L = d.links || {}, U = d.unlinked || {}, B = d.back || {};
    Object.keys(L).forEach(function (k) { out.push(group(relLabel(kind, k, false), L[k], own(U, k) ? U[k] : null)); });
    Object.keys(U).forEach(function (k) { if (!own(L, k)) out.push(group(relLabel(kind, k, false), null, U[k])); });
    Object.keys(B).forEach(function (k) { out.push(group(relLabel(kind, k, true), B[k], null)); });
    out = out.filter(Boolean);
    return out.length ? blk("links", b.cap == null ? "Links" : b.cap, null, out) : null;
  }

  function yours(b, ctx) {
    var fn = SCG.blockFor("yours");
    if (typeof fn !== "function") return null;
    try { return fn(ctx.address) || null; } catch (e) { return null; }
  }

  function ref(b, ctx) {
    var lines = [];
    arr(ctx.detail && ctx.detail.ref).forEach(function (e) {
      var v = e && e.value;
      if (!v || typeof v !== "object" || Array.isArray(v)) return;
      var det = [e.source, e.day].filter(function (x) { return x != null && x !== ""; }).map(String).join(" · ");
      Object.keys(v).forEach(function (k) {
        lines.push(el("li", null, words(k), ": ", cell(v[k]), " ", D.mark(["ref", det])));
      });
    });
    return lines.length ? blk("ref", "Community", "comm", el("ul", null, lines)) : null;
  }

  /* The source's mark words (DATA.md section 6: game, ref, seen or user) as the app's marks name them; any other
     word, or none, is drawn "?" by dom.mark. */
  var SRC_MARK = {game: "game", ref: "ref", seen: "seen", user: "you"};

  function source(b, ctx) {
    var t = SCG.manifest && SCG.manifest.tables && SCG.manifest.tables[ctx.table];
    var v = t && t.build && t.build.version;
    var k = b && own(SRC_MARK, b.mark) ? SRC_MARK[b.mark] : null;
    return el("div", {"class": "src", "data-b": "source"}, b && b.record != null ? String(b.record) : D.unknown(),
              " ", D.mark([k, ""]), " · game ", v == null ? D.unknown() : String(v));
  }

  var DRAW = {stats: stats, text: text, table: table, tree: tree, scale: scale, note: note, links: links, yours: yours,
              ref: ref, source: source};

  function draw(b, ctx) {
    if (!b || typeof b !== "object") return null;
    var f = own(DRAW, b.b) ? DRAW[b.b] : null;
    if (!f) {
      return blk(String(b.b == null ? "?" : b.b), b.cap == null ? (b.b == null ? "?" : b.b) : b.cap, "unknown-blk",
                 el("p", null, "This part needs a newer app."));
    }
    return f(b, ctx || {});
  }

  function crafted(ov) {
    return ["owned", "fitted"].some(function (k) { return arr(ov && ov[k]).some(function (x) { return x && x.crafted === true; }); });
  }

  function head(b, name, address) {
    b = b || {};
    var ov = SCG.overlay(address), chips = arr(b.chips).map(String);
    if (ov && arr(ov.owned).length && chips.indexOf("Owned") < 0) chips.push("Owned");
    if (crafted(ov) && chips.indexOf("Crafted") < 0) chips.push("Crafted");
    return el("header", "rh", el("h2", "rec__name", name == null ? D.unknown() : String(name)),
      el("div", "rh__facts", arr(b.facts).map(function (f) {
        f = arr(f);
        return el("span", "f", cell(f[0]), " ", el("b", null, cell(f[1])));
      }), chips.map(function (c) { return D.chip(c); })));
  }

  KB.blocks = {draw: draw, head: head, word: word, cell: cell, side: SIDE, FOLD: FOLD};
})();
