/* SC Guide, Knowledge: list.js (plan T854, stage S2; T896). One module for every section whose group is
   "Knowledge" in SCG.manifest.sections, registered through SCG.onManifest: no table name, route, column path,
   category or stat word is written in js/kb/ (R-A14); all of it comes from the manifest (DATA.md sections 2 and 6).

   The list. Categories from display.sections[route].categories: a rail (.cats, the stylesheet shows it at 2560 wide
   or more) with headings as .cap lines and each category with its count, and tabs over the list (.cattabs: the
   stylesheet shows the first four, three in portrait, and the current one) ending "All N kinds", which opens every
   category inline. Rows: the rows of the category's table whose _cat is the category ("All": every row of the
   section's tables), each table's rows file loaded when first needed; meanwhile the loading state ("Loading <label>
   · N records", ten still row shapes, "… of N"). A table with a _base column hides its finishes (_base false) until
   the box "Finishes" is ticked. Columns: the table's columns without _cat and _base ("All": Name, Kind = the row's
   category's `one`, then the columns every table of the section shares). A column whose values are all numbers or
   null is right-aligned and 96 px, any other 184 px, "Yours" 112 px (Owned, else Noted, else Planned, from
   SCG.overlay; no column without a store), Name the rest; while Name would be under 320 px, columns are dropped from
   the right, Yours last (landscape only: a portrait row shows every value, " · " between, on its second line), and
   chosen again whenever the list pane's width changed (a record opened or closed beside it). The
   template is the list pane's --cols (one function, setCols, from those four widths only). true / false read
   "Yes" / "No", a list ", ", null "?" (R-A12); a value display.facet_labels words (a maker, a category) reads as
   those words. Filters: per facet a choice ("Maker: Any", or the values set with a
   ×; its inline menu lists each value with its count over the rows the other filters leave, numbers ascending,
   words A to Z, "Not known" last; several may be ticked; a value is worded by display.facet_labels), the boxes
   Owned, Noted and In a plan when there is a store, and "Narrow by name" (every word typed must occur in the name,
   case ignored). The count at the right: "46 of 212 power plants" (display.nouns; "records" for All). No match:
   one line naming the filters set, and "Clear filters". Sort: click a column head (again reverses; aria-sort says
   which way), null last either way, the start the table's sort[0]; portrait has a Sort bar. The list is SCG.list:
   at most 150 row elements whatever the count (R-A5).

   State: the route carries cat, the facets (<path>=<v>,<v>, each value URI-encoded, null as an empty value), q,
   sort (<path> or <path>-) and yours (owned,noted,planned); the module keeps the rest (Finishes, scroll, the
   selection, the record's scroll) and hands it to the router through state() (R-A2). A filter change replaces the
   route (the text box after 400 ms still); opening a record adds one (#/<route>/<kind>:<id>?<the same query>).

   The record (record.js) sits beside the list (the stylesheet: --list-w wide, the selected row with the accent
   bar and --c-sel), or replaces it in portrait with its bar. Keys in the list: Up and Down move the selection
   (with a record open in landscape, the record follows after 150 ms still), Enter opens it, Esc closes the
   record. */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var KB = SCG.kb = SCG.kb || {};
  var W = {num: 96, txt: 184, yours: 112}, NAME_MIN = 320, GAP = 16, PAD = 32, FOLLOW_MS = 150, TYPE_MS = 400;
  var HIDE = {_cat: 1, _base: 1}, KIND = "@kind", YOURS = {owned: "Owned", noted: "Noted", planned: "In a plan"};
  var registered = {}, cache = {};

  function arr(v) { return Array.isArray(v) ? v : []; }
  function own(o, k) { return o != null && typeof o === "object" && Object.prototype.hasOwnProperty.call(o, k); }
  function num(x) { return Number(x).toLocaleString("en-US"); }
  function portrait() { return window.innerHeight > window.innerWidth; }
  function disp() { return (SCG.manifest && SCG.manifest.display) || {}; }
  function word(v) { return KB.blocks.word(v); }
  function lower(s) { return String(s == null ? "" : s).toLowerCase(); }

  /* ------------------------------------------------------------------ the data */
  function tableRows(t) {
    var m = SCG.manifest, tb = m.tables[t] || {}, hash = m.files && m.files[tb.rows];
    var c = cache[t];
    if (c && c.hash === hash && c.rows) return Promise.resolve(c);
    return SCG.load(tb.rows).then(function (v) {
      var idx = {};
      arr(v && v.columns).forEach(function (col, i) { idx[col[0]] = i; });
      var ci = idx._cat, bi = idx._base;
      var rows = arr(v && v.rows).map(function (r) {
        return {t: t, a: r[0] + ":" + r[1], name: r[2], row: r, cat: ci == null ? null : r[4 + ci],
                base: bi == null ? true : r[4 + bi] !== false};
      });
      cache[t] = {hash: hash, rows: rows, idx: idx, hasBase: bi != null};
      return cache[t];
    });
  }
  function loaded(t) {
    var m = SCG.manifest, tb = m.tables[t] || {}, c = cache[t];
    return !!(c && c.rows && c.hash === (m.files && m.files[tb.rows]));
  }
  function val(x, path) {
    if (path === KIND) return x.kindWord;
    var c = cache[x.t], i = c && c.idx[path];
    return i == null ? null : x.row[4 + i];
  }

  /* The section's categories, and a category's list spec (columns, facets, sort, tables, noun). */
  function model(route) {
    var m = SCG.manifest, sec = (disp().sections || {})[route] || {}, cats = arr(sec.categories).filter(Boolean);
    var pick = cats.filter(function (c) { return !c.heading; }), tables = [];
    pick.forEach(function (c) {
      if (c.table && tables.indexOf(c.table) < 0 && m.tables[c.table] && !m.tables[c.table].missing) tables.push(c.table);
    });
    var byId = {};
    pick.forEach(function (c) { byId[c.id] = c; });
    return {cats: cats, pick: pick, tables: tables, byId: byId};
  }
  function columnsOf(t) {
    return arr((SCG.manifest.tables[t] || {}).columns).filter(function (c) { return !own(HIDE, c[0]); })
      .map(function (c) { return {path: c[0], label: c[1]}; });
  }
  function spec(md, catId) {
    var m = SCG.manifest, c = own(md.byId, catId) ? md.byId[catId] : md.pick[0];
    if (!c) return null;
    var nouns = disp().nouns || {};
    if (c.table) {
      var tb = m.tables[c.table] || {}, cols = columnsOf(c.table);
      var nn = arr(nouns[c.table]);
      return {cat: c, tables: m.tables[c.table] && !tb.missing ? [c.table] : [], cols: cols,
              facets: arr(tb.facets).filter(function (p) { return !own(HIDE, p); }),
              sort: arr(tb.sort)[0] || (cols[0] && cols[0].path), noun: [nn[0] || "record", nn[1] || "records"]};
    }
    var ts = md.tables, first = ts.length ? columnsOf(ts[0]) : [];
    var shared = first.slice(1).filter(function (col) {
      return ts.every(function (t) { return columnsOf(t).some(function (x) { return x.path === col.path; }); });
    });
    var facets = ts.length ? arr((m.tables[ts[0]] || {}).facets).filter(function (p) {
      return !own(HIDE, p) && ts.every(function (t) { return arr((m.tables[t] || {}).facets).indexOf(p) >= 0; });
    }) : [];
    return {cat: c, tables: ts, all: true, cols: (first.length ? [first[0]] : []).concat([{path: KIND, label: "Kind"}], shared),
            facets: facets, sort: first.length ? first[0].path : KIND, noun: ["record", "records"]};
  }

  /* ------------------------------------------------------------------ state <-> route */
  function fromQuery(q) {
    var s = {cat: null, f: {}, q: "", sort: null, desc: false, yours: []};
    Object.keys(q || {}).forEach(function (k) {
      var v = String(q[k]);
      if (k === "cat") s.cat = v;
      else if (k === "q") s.q = v;
      else if (k === "sort") { s.desc = /-$/.test(v); s.sort = v.replace(/-$/, ""); }
      else if (k === "yours") s.yours = v.split(",").filter(function (x) { return own(YOURS, x); });
      else s.f[k] = v.split(",").map(function (x) { try { return decodeURIComponent(x); } catch (e) { return x; } });
    });
    return s;
  }
  function toQuery(s) {
    var e = encodeURIComponent, parts = [];
    if (s.cat) parts.push("cat=" + e(s.cat));
    Object.keys(s.f).forEach(function (k) { if (s.f[k].length) parts.push(e(k) + "=" + e(s.f[k].map(e).join(","))); });
    if (s.q) parts.push("q=" + e(s.q));
    if (s.sort) parts.push("sort=" + e(s.sort + (s.desc ? "-" : "")));
    if (s.yours.length) parts.push("yours=" + e(s.yours.join(",")));
    return parts.join("&");
  }
  function key(v) { return v == null ? "" : String(v); }

  /* ------------------------------------------------------------------ one section */
  function makeModule(route) {
    var host = null, md = null, sp = null, st = fromQuery({}), keyNow = null, rows = [], baseRows = [], token = 0;
    var parts = {}, list = null, rec = null, view = {shown: [], yours: false, w: -1}, pend = null, followT = null, typeT = null;
    var fin = false, menu = null, lastRoute = null, wasHidden = false, catsKey = null, typing = false;

    function info() { return SCG.sectionInfo(route) || {label: route}; }
    function hashFor(s, address) { var qs = toQuery(s); return "#/" + route + (address ? "/" + address : "") + (qs ? "?" + qs : ""); }
    function go(push, address) {
      var h = hashFor(st, address === undefined ? (rec ? rec.address : null) : address);
      SCG.go(h, {replace: !push});
    }

    function mount(h) {
      host = h;
      var lp = SCG.pane({cls: "listpane"});
      Array.prototype.forEach.call(lp.el.children, function (c) {
        if (c.classList.contains("pane__h") || c === lp.body) D.attr(c, "hidden", true);
      });
      parts.lp = lp.el;
      parts.sh = el("div", "sh");
      parts.tabs = el("nav", "cattabs");
      parts.filters = el("div", "filters");
      parts.menu = el("div", {"class": "filters fmenu", hidden: true});
      parts.sortbar = el("div", "sortbar");
      parts.loading = el("div", {"class": "loading", hidden: true});
      parts.none = el("p", {"class": "rows__end", hidden: true});
      list = SCG.list({rows: [], renderRow: renderRow, onOpen: function (x) { openRow(x, true); }});
      parts.lh = el("div", "lh");
      list.el.insertBefore(parts.lh, list.rowsEl);
      [parts.tabs, parts.filters, parts.menu, parts.sortbar, list.el, parts.loading, parts.none].forEach(function (n) { lp.el.appendChild(n); });
      list.rowsEl.addEventListener("keydown", onListKey);
      host.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape" && rec && !/^(INPUT|TEXTAREA)$/.test(ev.target.tagName)) { ev.preventDefault(); go(true, null); }
      });
      window.addEventListener("resize", function () { if (!host.hidden && sp) { columns(); list.setRows(rows, true); if (rec) rec.layout(); } });
    }

    /* the cells of one row: name, the shown values, the Yours chip */
    function chipFor(a) {
      var ov = SCG.overlay(a);
      if (!ov) return null;
      if (arr(ov.owned).length) return D.chip("Owned");
      if (arr(ov.noted).length) return D.chip("Noted");
      if (arr(ov.planned).length) return D.chip("Planned");
      return null;
    }
    /* a cell worded as the facet menus word its value (display.facet_labels: a maker's name, a category's words),
       else as it is (T921: the Category column showed VehicleComponentS3) */
    function cellLabel(t, p, v) {
      if (v == null || typeof v === "object") return null;
      var fl = disp().facet_labels || {}, m = fl[t] && fl[t][p];
      return m && own(m, key(v)) ? String(m[key(v)]) : null;
    }
    function cellOf(x, c) { var v = val(x, c.path), l = cellLabel(x.t, c.path, v), w = l != null ? l : word(v); return w == null ? D.unknown() : w; }
    function renderRow(x) {
      var vals = view.shown.map(function (c) { return el("span", c.num ? "r" : null, cellOf(x, c)); });
      return el("a", {"class": "row", tabindex: "-1", href: hashFor(st, x.a), "data-a": x.a},
                el("span", "row__name", x.name == null ? D.unknown() : String(x.name)), el("span", "row__vals", vals),
                view.yours ? el("span", "row__mark", chipFor(x.a)) : null);
    }

    /* the columns shown, and the template (the four fixed widths only) */
    function setCols(widths) { parts.lp.style.setProperty("--cols", ["minmax(0, 1fr)"].concat(widths.map(function (w) { return w + "px"; })).join(" ")); }
    function columns() {
      var cols = sp.cols.slice(1).map(function (c) {
        var isNum = baseRows.every(function (x) { var v = val(x, c.path); return v == null || typeof v === "number"; });
        return {path: c.path, label: c.label, num: isNum};
      });
      var yours = SCG.user() !== null;
      if (!portrait()) {
        var avail = parts.lp.getBoundingClientRect().width - PAD;
        var nameW = function () {
          var used = cols.reduce(function (s, c) { return s + (c.num ? W.num : W.txt); }, 0) + (yours ? W.yours : 0);
          return avail - used - GAP * (cols.length + (yours ? 1 : 0));
        };
        while (avail > 0 && nameW() < NAME_MIN && cols.length) cols.pop();
        if (avail > 0 && nameW() < NAME_MIN && yours) yours = false;
      }
      view = {shown: cols, yours: yours, w: parts.lp.getBoundingClientRect().width};
      setCols(cols.map(function (c) { return c.num ? W.num : W.txt; }).concat(yours ? [W.yours] : []));
      D.clear(parts.lh);
      var hd = [{path: sp.cols[0] ? sp.cols[0].path : null, label: sp.cols[0] ? sp.cols[0].label : "", num: false}].concat(cols);
      hd.forEach(function (c) {
        var on = c.path === (st.sort || sp.sort);
        var s = el("span", {"class": (c.num ? "r" : "") + (on ? " is-sort" : ""), role: "button", tabindex: "0", "data-path": c.path,
                            "aria-sort": on ? (st.desc ? "descending" : "ascending") : false}, c.label == null ? "" : String(c.label));
        s.addEventListener("click", function () { sortBy(c.path); });
        parts.lh.appendChild(s);
      });
      if (yours) parts.lh.appendChild(el("span", null, "Yours"));
    }

    /* ------------------------------------------------ filtering, facets, sorting */
    function hasValue(v, set) {
      if (Array.isArray(v)) return v.length ? v.some(function (e) { return set[key(e)] === 1; }) : set[""] === 1;
      return set[key(v)] === 1;
    }
    function passes(x, skip) {
      var f = st.f, ks = Object.keys(f);
      for (var i = 0; i < ks.length; i++) {
        var p = ks[i];
        if (p === skip || sp.facets.indexOf(p) < 0 || !f[p].length) continue;
        var set = {};
        f[p].forEach(function (v) { set[v] = 1; });
        if (!hasValue(val(x, p), set)) return false;
      }
      if (st.q) {
        var n = lower(x.name), ws = lower(st.q).split(/\s+/);
        for (var j = 0; j < ws.length; j++) if (ws[j] && n.indexOf(ws[j]) < 0) return false;
      }
      if (st.yours.length) {
        var ov = SCG.overlay(x.a);
        if (!ov || !st.yours.some(function (k) { return arr(ov[k]).length > 0; })) return false;
      }
      return true;
    }
    function facetLabel(p, v) {
      var fl = disp().facet_labels || {};
      for (var i = 0; i < sp.tables.length; i++) {
        var t = fl[sp.tables[i]], m = t && t[p];
        if (m && own(m, key(v))) return String(m[key(v)]);
      }
      return v == null ? "Not known" : word(v);
    }
    function choices(p) {
      var seen = {}, out = [];
      baseRows.forEach(function (x) {
        if (!passes(x, p)) return;
        var v = val(x, p), vs = Array.isArray(v) ? (v.length ? v : [null]) : [v];
        vs.forEach(function (e) {
          var k = key(e);
          if (!own(seen, k)) { seen[k] = {k: k, v: e, n: 0}; out.push(seen[k]); }
          seen[k].n++;
        });
      });
      out.forEach(function (c) { c.label = facetLabel(p, c.v); });
      out.sort(function (a, b) {
        var ga = a.v == null ? 2 : typeof a.v === "number" ? 0 : 1, gb = b.v == null ? 2 : typeof b.v === "number" ? 0 : 1;
        if (ga !== gb) return ga - gb;
        if (ga === 0) return a.v - b.v;
        return lower(a.label) < lower(b.label) ? -1 : lower(a.label) > lower(b.label) ? 1 : 0;
      });
      return out;
    }
    function sortKey(v) {
      if (v == null) return null;
      if (typeof v === "number") return isFinite(v) ? v : null;
      if (typeof v === "boolean") return v ? 1 : 0;
      var w = word(v);
      return w == null ? null : lower(w);
    }
    function sortRows(list0) {
      var p = st.sort || sp.sort, desc = st.desc;
      var keyed = list0.map(function (x, i) { return {k: sortKey(val(x, p)), x: x, i: i}; });
      keyed.sort(function (a, b) {
        if (a.k == null || b.k == null) return a.k == null && b.k == null ? a.i - b.i : a.k == null ? 1 : -1;
        var na = typeof a.k === "number", nb = typeof b.k === "number", c;
        if (na !== nb) c = na ? -1 : 1;
        else c = a.k < b.k ? -1 : a.k > b.k ? 1 : 0;
        return c === 0 ? a.i - b.i : desc ? -c : c;
      });
      return keyed.map(function (o) { return o.x; });
    }
    function sortBy(p) {
      st.desc = (st.sort || sp.sort) === p ? !st.desc : false;
      st.sort = p === sp.sort && !st.desc ? null : p;
      menu = null;
      go(false);
    }

    /* ------------------------------------------------ drawing the parts */
    function catHash(c) { return "#/" + route + "?cat=" + encodeURIComponent(c.id); }
    function catLink(c, cls) {
      return el("a", {"class": cls + (sp && c.id === sp.cat.id ? " is-on" : ""), href: catHash(c), "data-cat": c.id},
                el("span", null, String(c.label)), c.count != null ? el("span", "n", num(c.count)) : null);
    }
    function drawCats() {
      if (parts.cats) { parts.cats.parentNode.removeChild(parts.cats); parts.cats = null; }
      D.clear(parts.tabs);
      if (md.pick.length <= 1) { parts.tabs.hidden = true; return; }
      parts.tabs.hidden = false;
      var rail = SCG.pane({cap: info().label, cls: "cats", flush: true}), under = false;
      md.cats.forEach(function (c) {
        if (c.heading) { under = true; rail.body.appendChild(el("div", "cat cap", String(c.label))); return; }
        rail.body.appendChild(catLink(c, "cat" + (under ? " cat--sub" : "")));
      });
      parts.cats = rail.el;
      host.insertBefore(rail.el, parts.lp);
      md.pick.forEach(function (c) { parts.tabs.appendChild(catLink(c, "tab")); });
      var more = el("a", {"class": "more-tab", role: "button", tabindex: "0"}, "All " + num(md.pick.filter(function (c) { return !!c.table; }).length) + " kinds");
      more.addEventListener("click", function (ev) { ev.preventDefault(); menu = menu === "@cats" ? null : "@cats"; drawMenu(); });
      parts.tabs.appendChild(more);
    }
    function valuesSet(p) { return arr(st.f[p]); }
    function facetText(p) {
      var vs = valuesSet(p);
      var labels = vs.map(function (k) {
        var hit = null;
        baseRows.some(function (x) {
          var v = val(x, p), es = Array.isArray(v) ? (v.length ? v : [null]) : [v];
          return es.some(function (e) { if (key(e) === k) { hit = {v: e}; return true; } return false; });
        });
        return hit ? facetLabel(p, hit.v) : (k === "" ? "Not known" : k);
      });
      return labels.join(", ");
    }
    function colLabel(p) {
      for (var i = 0; i < sp.cols.length; i++) if (sp.cols[i].path === p) return String(sp.cols[i].label);
      return p;
    }
    function toggle(label, on, fn) {
      var b = el("button", {"class": "fl fl--tg" + (on ? " is-set" : ""), type: "button", "aria-pressed": on ? "true" : "false"}, label);
      b.addEventListener("click", fn);
      return b;
    }
    function drawFilters() {
      D.clear(parts.filters);
      sp.facets.forEach(function (p) {
        var on = valuesSet(p).length > 0;
        var b = el("button", {"class": "fl" + (on ? " is-set" : ""), type: "button", "data-facet": p},
                   colLabel(p) + ": ", el("b", null, on ? facetText(p) : "Any"), " ",
                   on ? el("span", {"class": "x", title: "Clear"}, "×") : el("span", "caret"));
        b.addEventListener("click", function (ev) {
          if (ev.target && ev.target.classList && ev.target.classList.contains("x")) { delete st.f[p]; menu = null; go(false); return; }
          menu = menu === p ? null : p;
          drawMenu();
        });
        parts.filters.appendChild(b);
      });
      if (sp.tables.some(function (t) { return cache[t] && cache[t].hasBase; })) {
        parts.filters.appendChild(toggle("Finishes", fin, function () { fin = !fin; apply(true); }));
      }
      if (SCG.user() !== null) {
        Object.keys(YOURS).forEach(function (k) {
          var on = st.yours.indexOf(k) >= 0;
          var b = toggle(YOURS[k], on, function () {
            st.yours = on ? st.yours.filter(function (x) { return x !== k; }) : st.yours.concat([k]);
            go(false);
          });
          D.attr(b, "data-yours", k);
          parts.filters.appendChild(b);
        });
      }
      var input = el("input", {"class": "fl fl--txt", type: "text", placeholder: "Narrow by name", "aria-label": "Narrow by name",
                               value: st.q});
      input.addEventListener("input", function () {
        st.q = input.value;
        apply(true, true);
        clearTimeout(typeT);
        typing = true;
        typeT = setTimeout(function () { typing = false; go(false); }, TYPE_MS);
      });
      parts.input = input;
      parts.filters.appendChild(input);
      parts.count = el("span", "count");
      parts.filters.appendChild(parts.count);
    }
    function drawMenu() {
      D.clear(parts.menu);
      parts.menu.hidden = !menu;
      if (!menu) return;
      D.attr(parts.menu, "data-menu", menu);
      if (menu === "@cats") {
        md.cats.forEach(function (c) {
          if (c.heading) parts.menu.appendChild(el("span", "cap", String(c.label)));
          else parts.menu.appendChild(catLink(c, "fl"));
        });
        return;
      }
      if (menu === "@sort") {
        sp.cols.forEach(function (c) {
          parts.menu.appendChild(toggle(String(c.label), c.path === (st.sort || sp.sort), function () { menu = null; sortBy(c.path); }));
        });
        return;
      }
      var p = menu, set = {};
      valuesSet(p).forEach(function (k) { set[k] = 1; });
      choices(p).forEach(function (c) {
        var b = toggle([c.label == null ? "?" : c.label, " ", el("span", "n", num(c.n))], set[c.k] === 1, function () {
          var vs = valuesSet(p);
          st.f[p] = set[c.k] === 1 ? vs.filter(function (k) { return k !== c.k; }) : vs.concat([c.k]);
          if (!st.f[p].length) delete st.f[p];
          go(false);
        });
        D.attr(b, "data-value", c.k);
        parts.menu.appendChild(b);
      });
    }
    function drawSortbar() {
      D.clear(parts.sortbar);
      var p = st.sort || sp.sort;
      var b1 = el("button", {"class": "fl is-set", type: "button"}, colLabel(p), " ", el("span", "caret"));
      b1.addEventListener("click", function () { menu = menu === "@sort" ? null : "@sort"; drawMenu(); });
      var b2 = el("button", {"class": "fl", type: "button"}, st.desc ? "Descending" : "Ascending");
      b2.addEventListener("click", function () { sortBy(p); });
      parts.sortbar.appendChild(el("span", "cap", "Sort"));
      parts.sortbar.appendChild(b1);
      parts.sortbar.appendChild(b2);
    }
    function described() {
      var out = [];
      sp.facets.forEach(function (p) { if (valuesSet(p).length) out.push(colLabel(p) + ": " + facetText(p)); });
      if (st.q) out.push("“" + st.q + "”");
      st.yours.forEach(function (k) { out.push(YOURS[k]); });
      return out;
    }
    function drawCount() {
      var total = baseRows.length, noun = sp.noun[total === 1 ? 0 : 1];
      D.clear(parts.count);
      parts.count.appendChild(el("b", null, num(rows.length)));
      parts.count.appendChild(D.text(" of " + num(total) + " " + noun));
      D.clear(parts.sh);
      parts.sh.appendChild(el("h1", "sh__t", String(info().label)));
      parts.sh.appendChild(el("span", "sh__where", [String(sp.cat.label)].concat(described(), [num(rows.length) + " of " + num(total)]).join(" · ")));
      D.clear(parts.none);
      parts.none.hidden = rows.length > 0;
      if (!rows.length) {
        var d = described();
        parts.none.appendChild(D.text("No " + sp.noun[1] + " match" + (d.length ? " " + d.join(" · ") : "") + ". "));
        var clear = el("button", {"class": "more", type: "button"}, "Clear filters");
        clear.addEventListener("click", function () { st.f = {}; st.q = ""; st.yours = []; menu = null; go(false); });
        parts.none.appendChild(clear);
      }
    }
    function drawLoading() {
      var lab = sp.tables.length === 1 ? (SCG.manifest.tables[sp.tables[0]] || {}).label : info().label;
      var n = sp.cat.count != null ? sp.cat.count
            : sp.tables.reduce(function (s, t) { return s + (Number((SCG.manifest.tables[t] || {}).count) || 0); }, 0);
      D.clear(parts.loading);
      parts.loading.appendChild(el("p", "loadline", "Loading " + String(lab == null ? "?" : lab) + " · " + num(n) + " records"));
      for (var i = 0; i < 10; i++) parts.loading.appendChild(el("div", "row", el("span", "skel " + (i % 2 ? "skel--s" : "skel--w"))));
      parts.loading.hidden = false;
      list.el.hidden = true;
      parts.none.hidden = true;
      if (parts.count) { D.clear(parts.count); parts.count.appendChild(D.text("… of " + num(n))); }
    }
    function hostClass() {
      D.attr(host, "class", "main kb" + (md.pick.length <= 1 ? " no-cats" : "") + (rec ? " has-rec" : " no-rec"));
    }

    /* ------------------------------------------------ the record */
    function catOf(x) { return own(md.byId, x.cat) ? md.byId[x.cat] : null; }
    function openRow(x, push) {
      if (!x) return;
      go(push, x.a);
    }
    function position(a) {
      for (var i = 0; i < rows.length; i++) if (rows[i].a === a) return i;
      return -1;
    }
    /* the columns again when the list pane's width changed since they were chosen: a record opened or closed beside
       the list (T921: chosen at full width, then narrowed by has-rec, the Name column shrank to nothing) */
    function refit() {
      if (!sp || parts.lp.getBoundingClientRect().width === view.w) return;
      columns();
      list.setRows(rows, true);
    }
    function showRecord(r) {
      if (!r.record) {
        if (rec) { rec.el.parentNode && rec.el.parentNode.removeChild(rec.el); rec = null; }
        hostClass();
        refit();
        list.select(-1);
        return;
      }
      var i = position(r.record);
      if (!rec || rec.address !== r.record) {
        if (rec && rec.el.parentNode) rec.el.parentNode.removeChild(rec.el);
        var rc = recCat(r), c = own(md.byId, rc) ? md.byId[rc] : null;
        var b = barOf(i);
        rec = KB.record({address: r.record, table: r.table, row: r.row, kindWord: c && c.one != null ? c.one : info().label,
                         crumb: b.crumb, back: b.back, pos: b.pos,
                         onStep: function (d) { var k = position(rec.address) + d; if (k >= 0 && k < rows.length) go(false, rows[k].a); }});
        host.appendChild(rec.el);
        var want = pend && pend.rec === r.record ? pend.recScroll : null;
        rec.ready.then(function (got) { if (got === rec) { rec.layout(); if (typeof want === "number") rec.scroll(want); } });
        if (i >= 0 && !pend) list.scrollTo(i);   // a record opened by its route is brought into the list's view once
      } else rec.setBar(barOf(i));
      hostClass();
      refit();
      rec.layout();
      list.select(i);
    }
    function barOf(i) {
      return {crumb: String(info().label) + " · " + String(sp.cat.label), back: hashFor(st, null),
              pos: i >= 0 ? {i: i, n: rows.length} : null};
    }
    /* the record's category: its row's _cat, found by the manifest's columns of its table */
    function recCat(r) {
      var cols = arr(((SCG.manifest.tables || {})[r.table] || {}).columns);
      for (var i = 0; i < cols.length; i++) if (cols[i][0] === "_cat") return arr(r.row)[4 + i];
      return null;
    }
    function onListKey(ev) {
      if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") return;
      clearTimeout(followT);
      if (!rec || portrait()) return;
      followT = setTimeout(function () {
        var s = list.state().sel;
        if (s >= 0 && rows[s] && rows[s].a !== (rec && rec.address)) go(false, rows[s].a);
      }, FOLLOW_MS);
    }

    /* ------------------------------------------------ apply the state */
    function apply(keepScroll, fromTyping) {
      baseRows = [];
      sp.tables.forEach(function (t) {
        cache[t].rows.forEach(function (x) {
          if (!sp.all && x.cat !== sp.cat.id) return;
          if (!x.base && !fin) return;
          if (sp.all) { var c = catOf(x); x.kindWord = c && c.one != null ? c.one : null; }
          baseRows.push(x);
        });
      });
      rows = sortRows(baseRows.filter(function (x) { return passes(x, null); }));
      parts.loading.hidden = true;
      list.el.hidden = false;
      if (!fromTyping) { drawFilters(); drawMenu(); drawSortbar(); }
      columns();
      list.setRows(rows, keepScroll);
      if (rec) { var i = position(rec.address); list.select(i); }
      drawCount();
      keyNow = curKey();
    }
    /* what the list shows depends on: the state, Finishes, the store's stamp and the rows files' hashes */
    function curKey() {
      var m = SCG.manifest;
      return JSON.stringify([st.cat, st.f, st.q, st.sort, st.desc, st.yours, fin, m.user ? m.user.updated : null,
                             sp ? sp.tables.map(function (t) { return m.files && m.files[(m.tables[t] || {}).rows]; }) : null]);
    }

    function show(state, r) {
      var my = ++token;
      lastRoute = r;
      md = model(route);
      var s = fromQuery(r.query);
      if (wasHidden && state) { pend = state; fin = !!state.fin; menu = null; }
      wasHidden = false;
      if (!s.cat || !own(md.byId, s.cat)) s.cat = md.pick.length ? md.pick[0].id : null;
      if (typing && parts.input && s.cat === st.cat) s.q = parts.input.value;   // typed ahead of its route
      var catChanged = !sp || st.cat !== s.cat;
      st = s;
      sp = spec(md, st.cat);
      var k = curKey();
      hostClass();
      if (!sp) { D.clear(parts.sh); parts.sh.appendChild(el("h1", "sh__t", String(info().label))); return; }
      if (!parts.sh.parentNode) host.appendChild(parts.sh);
      if (!parts.lp.parentNode) host.appendChild(parts.lp);
      var ck = JSON.stringify(md.cats);
      if (catChanged || ck !== catsKey) { catsKey = ck; drawCats(); }
      else Array.prototype.forEach.call(host.querySelectorAll("a.cat, .cattabs a.tab"), function (a) {
        a.classList.toggle("is-on", a.getAttribute("data-cat") === sp.cat.id);
      });
      var need = sp.tables.filter(function (t) { return !loaded(t); });
      var done = function () {
        if (my !== token) return;
        if (k !== keyNow || pend || need.length) apply(k === keyNow || !!pend);
        if (pend && typeof pend.scroll === "number") list.state({scroll: pend.scroll, sel: pend.sel});
        showRecord(r);
        pend = null;
      };
      if (!need.length) { done(); return; }
      drawFilters();
      drawLoading();
      Promise.all(need.map(tableRows)).then(done, function () { /* the loader set the fault */ });
    }

    function state() {
      var ls = list ? list.state() : {};
      return {scroll: ls.scroll, sel: ls.sel, fin: fin, rec: rec ? rec.address : null, recScroll: rec ? rec.scroll() : 0};
    }

    return {mount: mount, show: show, hide: function () { clearTimeout(followT); wasHidden = true; }, state: state,
            _probe: function () { return {rows: rows, base: baseRows, view: view, st: st, sp: sp, list: list, route: lastRoute}; }};
  }

  /* Register every Knowledge section of a manifest (SCG.onManifest runs it before the first route). */
  function register(m) {
    arr(m && m.sections).forEach(function (s) {
      if (!s || s.group !== "Knowledge" || own(registered, s.route)) return;
      registered[s.route] = makeModule(s.route);
      SCG.section(s.route, registered[s.route]);
    });
  }
  SCG.onManifest(register);
  KB.sections = registered;
})();
