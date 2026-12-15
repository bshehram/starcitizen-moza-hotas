/* SC Guide, Knowledge: record.js (plan T854, stage S2; T896). The record pane of #/<section>/<kind>:<id>.

     SCG.kb.record(o) -> {el (the pane, replaced in place when the chunk is in), address, ready, layout(), scroll(top?),
       setBar({crumb, back, pos})}; o = {address, table, row, kindWord, crumb, back,
       pos: {i, n} or null, onStep(delta)}.

   The pane is SCG.pane's (cap = the page's head kind_line; while the chunk loads, kindWord), its body the .rec
   container: the header (blocks.head: the name, never cut, 44 px when the pane is 1,500 px wide or more, else 32,
   by the stylesheet's container rule), then the page's blocks in order, then the source line (R-A13; one with "?"
   when the page has no source block). In a pane 1,500 px wide or more the blocks yours, ref and note go in the
   right column (38 %, at least 560 px: the stylesheet), the rest left; narrower, one column in the page's order;
   layout() measures and redraws when the pane crosses 1,500. While the chunk loads the header shows the row's name
   at once and the body one still line, "Loading". A chunk that cannot be read is the loader's state for that file
   (SCG.load sets the fault): nothing is drawn here. A record its chunk lacks says so in one line.
   The bar (portrait only, the stylesheet): "<Section> · <Category>" back to the list where it was, and "N of M"
   with the steppers through the list as filtered and sorted; a record not in that list has no "N of M" and the
   steppers are off. */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var KB = SCG.kb = SCG.kb || {};
  var WIDE = 1500;

  function arr(v) { return Array.isArray(v) ? v : []; }

  function chunkFile(table, k) {
    var s = String(Math.max(0, Math.floor(Number(k) || 0)));
    while (s.length < 2) s = "0" + s;
    return table + ".d" + s + ".js";
  }

  function bar(o) {
    var pos = o.pos && typeof o.pos.i === "number" && o.pos.i >= 0 ? o.pos : null;
    var prev = el("button", {"class": "hb", type: "button", title: "Previous", disabled: !pos || pos.i <= 0}, D.icon("back"));
    var next = el("button", {"class": "hb", type: "button", title: "Next", disabled: !pos || pos.i >= pos.n - 1}, D.icon("fwd"));
    if (pos) {
      prev.addEventListener("click", function () { if (o.onStep) o.onStep(-1); });
      next.addEventListener("click", function () { if (o.onStep) o.onStep(1); });
    }
    return el("div", "recbar", el("a", {"class": "back", href: o.back}, el("span", null, o.crumb)),
              el("span", "pos", prev, pos ? (pos.i + 1).toLocaleString("en-US") + " of " + pos.n.toLocaleString("en-US") : null, next));
  }

  KB.record = function (o) {
    var page = null, detail = null, wide = null, pane = null, scroller = null, inner = null, missing = false, barEl = null;
    var api = {el: null, address: o.address};

    function ctx() { return {address: o.address, detail: detail, table: o.table}; }

    function headBlock() {
      for (var i = 0; i < page.length; i++) if (page[i] && page[i].b === "head") return page[i];
      return null;
    }

    function body() {
      D.clear(inner);
      if (missing) { inner.appendChild(el("p", "empty1", "This record is not in its data file.")); return; }
      if (!page) { inner.appendChild(el("p", "loadline", "Loading")); return; }
      var left = el("div", "rcol"), right = el("div", "rcol"), src = null;
      page.forEach(function (b) {
        if (!b || typeof b !== "object" || b.b === "head") return;
        if (b.b === "source") { if (!src) src = KB.blocks.draw(b, ctx()); return; }
        var node = KB.blocks.draw(b, ctx());
        if (node) (wide && KB.blocks.side[b.b] ? right : left).appendChild(node);
      });
      inner.appendChild(el("div", "rbody", left, wide && right.firstChild ? right : null));
      inner.appendChild(src || KB.blocks.draw({b: "source", record: null}, ctx()));
    }

    function build() {
      var hb = page ? headBlock() : null;
      var kind = hb && hb.kind_line != null ? String(hb.kind_line) : o.kindWord;
      pane = SCG.pane({cap: kind, cls: "recpane", flush: true});
      barEl = bar(o);
      pane.el.insertBefore(barEl, pane.el.firstChild);
      D.attr(pane.body, "class", "pane__b pane__b--flush rec");
      scroller = pane.body;
      inner = el("div", "pane__b");
      scroller.appendChild(KB.blocks.head(hb, detail && detail.name != null ? detail.name : o.row[2], o.address));
      scroller.appendChild(inner);
      body();
      D.attr(pane.el, "data-address", o.address);
      var old = api.el;
      api.el = pane.el;
      if (old && old.parentNode) old.parentNode.replaceChild(pane.el, old);
    }

    api.layout = function () {
      var w = pane ? pane.el.getBoundingClientRect().width : 0;
      var isWide = w >= WIDE;
      if (isWide !== wide) { wide = isWide; if (page) { var top = scroller.scrollTop; body(); scroller.scrollTop = top; } }
    };
    api.scroll = function (top) {
      if (typeof top === "number" && scroller) scroller.scrollTop = top;
      return scroller ? scroller.scrollTop : 0;
    };
    api.loaded = function () { return !!page || missing; };
    /* the bar again, when the list behind it changed (its filters, so its back link and N of M) */
    api.setBar = function (b) {
      o.crumb = b.crumb; o.back = b.back; o.pos = b.pos;
      if (barEl && barEl.parentNode) { var nb = bar(o); barEl.parentNode.replaceChild(nb, barEl); barEl = nb; }
    };

    build();
    var file = chunkFile(o.table, o.row[3]);
    api.ready = SCG.load(file).then(function (c) {
      var d = c && c.records && Object.prototype.hasOwnProperty.call(c.records, o.address) ? c.records[o.address] : null;
      if (!d) missing = true;
      else { detail = d; page = arr(d.page); }
      build();
      wide = null;
      api.layout();
      return api;
    }, function () { return api; /* the loader set the fault: the frame shows the state for that file */ });
    return api;
  };
  KB.record.chunkFile = chunkFile;
})();
