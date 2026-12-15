/* SC Guide, core: list.js (plan T854, stage S1). The windowed list S2, S3 and S4 use (R-A5).

   SCG.list({rowHeight, columns, rows, renderRow, onOpen, cls}) -> {el, rowsEl, setRows, scrollTo, select, state}.
   Rows have one fixed height: rowHeight in px, or by default the stylesheet's --row-h (landscape, 40) or
   --row-h2 (portrait, 66). Only the rows near the view are in the document, never more than MAX (150)
   whatever the row count. A row's text is cut with "..." and never wrapped (the stylesheet), and a row has
   exactly its list's columns: renderRow(row, i) builds it, or the default builds a.row with the first column
   as .row__name and the rest in .row__vals, then .row__mark. The cells lie in one line by the
   column template --cols, which a cols-* class (o.cls, or an ancestor's) sets: without one they stack and are
   cut. columns: [{label, cls}] for the head (.lh), or omitted. Keys on the list: Up and Down move the
   selection, Enter opens it (onOpen(row, i)). */
(function () {
  "use strict";
  var SCG = window.SCG;
  var MAX = 150, OVERSCAN = 10;
  /* One window resize listener for every list (F4 of review T898: one per list, never removed, grew with each
     reshow). A list joins when it draws while in the document and leaves when a resize finds it out of it. */
  var live = [];
  function onResize() {
    live = live.filter(function (l) { return l.el.isConnected; });
    live.slice().forEach(function (l) { l.redrawAll(); });
  }
  window.addEventListener("resize", onResize);
  function join(l) { if (live.indexOf(l) < 0 && l.el.isConnected) live.push(l); }

  function cssPx(name) {
    var v = parseFloat(getComputedStyle(document.documentElement).getPropertyValue(name));
    return isFinite(v) && v > 0 ? v : 40;
  }
  function portrait() { return window.innerHeight > window.innerWidth; }

  function defaultRow(row, i, columns) {
    var D = SCG.dom, cells = Array.isArray(row) ? row : (row && row.cells) || [];
    var n = columns && columns.length ? columns.length : cells.length;
    var vals = [];
    for (var c = 1; c < n; c++) {
      vals.push(D.el("span", columns && columns[c] && columns[c].cls ? columns[c].cls : null, D.tokens(cells[c])));
    }
    return D.el("a", {"class": "row", tabindex: "-1"}, D.el("span", "row__name", D.tokens(cells[0])),
                D.el("span", "row__vals", vals), D.el("span", "row__mark"));
  }

  SCG.list = function (o) {
    var D = SCG.dom;
    live = live.filter(function (l) { return l.el.isConnected; });     // lists gone since the last one made
    o = o || {};
    var rows = o.rows || [], sel = -1, drawn = {};
    var inner = D.el("div", "rows__in");
    var rowsEl = D.el("div", {"class": "rows", tabindex: "0", role: "listbox"}, inner);
    var head = null;
    if (o.columns && o.columns.length) {
      head = D.el("div", "lh", o.columns.map(function (c) { return D.el("span", c.cls || null, c.label == null ? "" : c.label); }));
    }
    var el = D.el("div", "wlist" + (o.cls ? " " + o.cls : ""), head, rowsEl);

    function rh() {
      if (typeof o.rowHeight === "number") return o.rowHeight;
      return cssPx(portrait() ? "--row-h2" : "--row-h");
    }

    function draw() {
      join(me);
      var h = rh();
      inner.style.height = (rows.length * h) + "px";
      var view = rowsEl.clientHeight || window.innerHeight;
      var first = Math.max(0, Math.floor(rowsEl.scrollTop / h) - OVERSCAN);
      var count = Math.min(MAX, Math.ceil(view / h) + 2 * OVERSCAN + 1);
      var last = Math.min(rows.length, first + count);
      var keep = {};
      for (var i = first; i < last; i++) {
        var node = drawn[i];
        if (!node) {
          node = (o.renderRow || defaultRow)(rows[i], i, o.columns);
          node.addEventListener("click", open.bind(null, i));
          drawn[i] = node;
          inner.appendChild(node);
        }
        node.style.transform = "translateY(" + (i * h) + "px)";
        node.classList.toggle("is-sel", i === sel);
        D.attr(node, "aria-selected", i === sel ? "true" : false);
        keep[i] = true;
      }
      Object.keys(drawn).forEach(function (k) {
        if (!keep[k]) { inner.removeChild(drawn[k]); delete drawn[k]; }
      });
    }

    function open(i, ev) {
      if (ev && (ev.button !== 0 || ev.ctrlKey || ev.metaKey)) return;
      if (ev) ev.preventDefault();
      sel = i;
      draw();
      if (o.onOpen) o.onOpen(rows[i], i);
    }

    function redrawAll() {
      Object.keys(drawn).forEach(function (k) { inner.removeChild(drawn[k]); });
      drawn = {};
      draw();
    }

    function scrollTo(i) {
      var h = rh(), top = i * h, view = rowsEl.clientHeight;
      if (top < rowsEl.scrollTop) rowsEl.scrollTop = top;
      else if (top + h > rowsEl.scrollTop + view) rowsEl.scrollTop = top + h - view;
      draw();
    }

    var me = {el: el, redrawAll: redrawAll};
    rowsEl.addEventListener("scroll", draw, {passive: true});
    rowsEl.addEventListener("keydown", function (ev) {
      if (!rows.length) return;
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        sel = Math.max(0, Math.min(rows.length - 1, sel + (ev.key === "ArrowDown" ? 1 : -1)));
        scrollTo(sel);
      } else if (ev.key === "Enter" && sel >= 0) {
        ev.preventDefault();
        open(sel);
      }
    });

    var api = {
      el: el,
      rowsEl: rowsEl,
      setRows: function (r, keepScroll) {
        rows = r || [];
        if (!keepScroll) { rowsEl.scrollTop = 0; sel = -1; }
        if (sel >= rows.length) sel = -1;
        redrawAll();
      },
      scrollTo: scrollTo,
      select: function (i) { sel = i; draw(); },
      state: function (s) {
        if (s) {
          if (typeof s.sel === "number") sel = s.sel;
          if (typeof s.scroll === "number") { draw(); rowsEl.scrollTop = s.scroll; }
          draw();
        }
        return {scroll: rowsEl.scrollTop, sel: sel};
      },
      count: function () { return rows.length; },
      redraw: draw
    };
    if (window.requestAnimationFrame) window.requestAnimationFrame(draw); else draw();
    return api;
  };
  SCG.list.MAX = MAX;
  SCG.list._live = function () { return live.length; };
})();
