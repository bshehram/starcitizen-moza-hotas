/* SC Guide, You: journal.js (plan T854, stage S3; T893). Journal (#/journal, #/journal/<yyyy-mm-dd>,
   #/journal/entry:<id>). Days as rows, newest first (the date 160 px, the entries' titles joined by "; " and cut
   with "…", the count), in S1's windowed list, from the month files user.journal lists: the newest at once,
   each older one when the list reaches its end, all of them once a filter is set. A day's entries newest first
   (the reverse of the day file's order): the time (start to end, or time_note), the kind chip, the title bold,
   the body's blocks. Filters: kind; ship and place (the addresses of those kinds in the entries' refs); text
   (title and body). No match names the filters to clear. */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var view = null, drawnFor = null, drawnChannel = null;
  var months = {};            // file -> value
  var loading = {};
  var f = {kind: "", ship: "", place: "", q: ""};
  var openDay = null, openEntry = null;
  var list = null, listPane = null, dayPane = null, bar = null, endNote = null, countEl = null;

  function Y() { return SCG.you; }
  function monthList() { var u = SCG.user(); return u && Array.isArray(u.journal) ? u.journal : []; }
  function fileOf(m) { return m.file + ".js"; }
  function filtered() { return !!(f.kind || f.ship || f.place || f.q); }
  function totals() {
    return monthList().reduce(function (a, m) { a.days += m.days || 0; a.entries += m.entries || 0; return a; }, {days: 0, entries: 0});
  }

  function loadMonth(m) {
    var file = fileOf(m);
    if (months[file] || loading[file]) return loading[file] || Promise.resolve(months[file]);
    var mf = SCG.manifest && SCG.manifest.files;
    if (!mf || !Object.prototype.hasOwnProperty.call(mf, file)) { months[file] = {days: []}; return Promise.resolve(months[file]); }
    loading[file] = SCG.load(file).then(function (v) { months[file] = v || {days: []}; delete loading[file]; return months[file]; },
                                         function (e) { delete loading[file]; throw e; });
    return loading[file];
  }
  function nextMonth() {
    var ms = monthList();
    for (var i = 0; i < ms.length; i++) if (!months[fileOf(ms[i])]) return ms[i];
    return null;
  }
  function loadAll() { return Promise.all(monthList().map(loadMonth)); }

  /* Every day of the months loaded in order (newest month first; each file is newest day first). */
  function days() {
    var out = [];
    for (var i = 0; i < monthList().length; i++) {
      var v = months[fileOf(monthList()[i])];
      if (!v) break;
      (v.days || []).forEach(function (d) { out.push(d); });
    }
    return out;
  }

  function blockText(b) {
    var out = [];
    if (!b || typeof b !== "object") return "";
    ["p", "h", "ask"].forEach(function (k) { if (b[k] != null) out.push(Y().words(b[k])); });
    ["list", "steps"].forEach(function (k) { if (Array.isArray(b[k])) b[k].forEach(function (t) { out.push(Y().words(t)); }); });
    if (b.table && typeof b.table === "object") {
      (b.table.head || []).forEach(function (t) { out.push(Y().words(t)); });
      (b.table.rows || []).forEach(function (r) { (r || []).forEach(function (c) { out.push(Y().words(c)); }); });
    }
    if (b.alt != null) out.push(Y().words(b.alt));
    return out.join(" ");
  }
  function matches(e) {
    if (f.kind && e.kind !== f.kind) return false;
    var refs = Array.isArray(e.refs) ? e.refs : [];
    if (f.ship && refs.indexOf(f.ship) < 0) return false;
    if (f.place && refs.indexOf(f.place) < 0) return false;
    if (f.q) {
      var hay = (Y().words(e.title) + " " + (e.body || []).map(blockText).join(" ")).toLowerCase();
      var words = f.q.toLowerCase().split(/\s+/).filter(Boolean);
      for (var i = 0; i < words.length; i++) if (hay.indexOf(words[i]) < 0) return false;
    }
    return true;
  }
  function rows() {
    return days().map(function (d) {
      var es = (d.entries || []).filter(matches);
      return es.length ? {day: d.day, entries: es} : null;
    }).filter(Boolean);
  }

  function renderRow(r) {
    var n = r.entries.length;
    var gist = r.entries.slice().reverse().map(function (e) { return Y().words(e.title); }).join("; ");
    return el("a", {"class": "row cols-days" + (r.day === openDay ? " is-sel" : ""), href: "#/journal/" + r.day, "data-day": r.day},
              el("span", "row__name", D.day(r.day)),
              el("span", "row__vals", el("span", "gist", gist), el("span", "r", n + (n === 1 ? " entry" : " entries"))),
              el("span", "row__mark"));
  }

  function options(sel, label, values, cur) {
    D.clear(sel);
    sel.appendChild(el("option", {value: ""}, label + ": any"));
    values.forEach(function (v) {
      var o = el("option", {value: v[0]}, label + ": " + v[1]);
      if (v[0] === cur) o.selected = true;
      sel.appendChild(o);
    });
    sel.value = cur || "";
  }
  function refOptions(prefix) {
    var seen = {}, out = [];
    days().forEach(function (d) {
      (d.entries || []).forEach(function (e) {
        (e.refs || []).forEach(function (a) {
          if (String(a).indexOf(prefix + ":") === 0 && !seen[a]) { seen[a] = 1; out.push([a, SCG.nameOf(a) || (Y().addr(a), a)]); }
        });
      });
    });
    return out;
  }
  function fillBar() {
    var kinds = {};
    days().forEach(function (d) { (d.entries || []).forEach(function (e) { kinds[e.kind] = 1; }); });
    options(bar.kind, "Kind", Object.keys(kinds).sort().map(function (k) { return [k, k]; }), f.kind);
    options(bar.ship, "Ship", refOptions("ship"), f.ship);
    options(bar.place, "Place", refOptions("place"), f.place);
    bar.q.value = f.q;
    [["kind", bar.kind], ["ship", bar.ship], ["place", bar.place], ["q", bar.q]].forEach(function (x) {
      D.attr(x[1], "class", "fl" + (x[0] === "q" ? " fl--txt" : "") + (f[x[0]] ? " is-set" : ""));
    });
  }

  function clearWords() {
    var parts = [];
    function name(sel, v) { var o = sel.querySelector("option[value='" + String(v).replace(/['\\]/g, "") + "']"); return o ? o.textContent.replace(/^[^:]*: /, "") : v; }
    if (f.kind) parts.push("the kind “" + f.kind + "”");
    if (f.ship) parts.push("the ship “" + name(bar.ship, f.ship) + "”");
    if (f.place) parts.push("the place “" + name(bar.place, f.place) + "”");
    if (f.q) parts.push("the text “" + f.q + "”");
    return parts;
  }

  function refreshList(keep) {
    var rs = rows(), t = totals();
    list.setRows(rs, keep);
    var shown = rs.reduce(function (a, r) { return a + r.entries.length; }, 0);
    D.clear(countEl);
    if (filtered()) countEl.appendChild(el("span", null, el("b", null, String(shown)), " of " + t.entries + " entries"));
    else countEl.appendChild(el("span", null, el("b", null, String(t.entries)), " entries · " + t.days + " days"));
    D.clear(endNote);
    endNote.hidden = true;
    if (!rs.length && filtered() && !nextMonth()) {
      var parts = clearWords();
      endNote.appendChild(el("p", {"data-nomatch": "1"}, el("b", null, "No entry matches."),
                             " Clear " + parts.join(", or ") + "."));
      endNote.hidden = false;
    }
    fillBar();
    if (!filtered()) maybeMore();
  }

  function maybeMore() {
    var r = list.rowsEl;
    if (!nextMonth()) return;
    if (r.scrollHeight - r.scrollTop - r.clientHeight < 2 * 66) loadMonth(nextMonth()).then(function () { refreshList(true); });
  }

  function setFilter(k, v) {
    f[k] = v;
    if (filtered() && nextMonth()) loadAll().then(function () { refreshList(false); });
    else refreshList(false);
  }

  function makeList() {
    var p = SCG.pane({cap: "Days", cls: "listpane"});
    bar = {kind: el("select", {"class": "fl", "aria-label": "Kind", "data-f": "kind"}),
           ship: el("select", {"class": "fl", "aria-label": "Ship", "data-f": "ship"}),
           place: el("select", {"class": "fl", "aria-label": "Place", "data-f": "place"}),
           q: el("input", {"class": "fl fl--txt", type: "text", placeholder: "Narrow the entries", "aria-label": "Text", "data-f": "q"})};
    ["kind", "ship", "place"].forEach(function (k) { bar[k].addEventListener("change", function () { setFilter(k, bar[k].value); }); });
    bar.q.addEventListener("input", function () { setFilter("q", bar.q.value.trim()); });
    countEl = el("span", "count");
    p.el.insertBefore(el("div", "filters", bar.kind, bar.ship, bar.place, bar.q, countEl), p.body);
    list = SCG.list({rows: [], renderRow: renderRow, onOpen: function (r) { SCG.go("#/journal/" + r.day); }});
    endNote = el("div", {"class": "rows__end", hidden: true});
    p.el.removeChild(p.body);
    p.el.appendChild(list.el);
    p.el.appendChild(endNote);
    list.rowsEl.addEventListener("scroll", function () { if (!filtered()) maybeMore(); }, {passive: true});
    return p.el;
  }

  function timeOf(e) {
    if (e.start) return Y().hhmm(e.start) + (e.end ? " to " + Y().hhmm(e.end) : "");
    if (e.time_note) return String(e.time_note);
    return null;
  }
  function findDay(day) {
    var hit = null;
    Object.keys(months).forEach(function (k) { (months[k].days || []).forEach(function (d) { if (d.day === day) hit = d; }); });
    return hit;
  }
  function findEntry(id) {
    var hit = null;
    Object.keys(months).forEach(function (k) {
      (months[k].days || []).forEach(function (d) { (d.entries || []).forEach(function (e) { if (e.id === id) hit = d; }); });
    });
    return hit;
  }

  function drawDay(d) {
    var t = totals();
    if (!d) {
      var e = SCG.pane({cap: "A day"});
      e.body.appendChild(el("p", "empty1", openDay ? "No journal day “" + openDay + "” in your record." : "Pick a day on the left."));
      return e.el;
    }
    var es = (d.entries || []).slice().reverse();
    var p = SCG.pane({cap: D.dayWords(d.day) || d.day, aside: es.length + (es.length === 1 ? " entry" : " entries") + " · newest first", cls: "daypane"});
    p.el.insertBefore(el("div", "recbar", el("a", {"class": "back", href: "#/journal"}, el("span", null, "Journal · " + t.days + " days"))), p.el.firstChild);
    var doc = el("div", "doc");
    es.forEach(function (e) {
      var tm = timeOf(e);
      doc.appendChild(el("article", {"class": "ent", "data-entry": String(e.id)},
                         el("div", "ent__h", D.chip(e.kind), tm ? el("span", "dim", tm) : null, el("h3", "ent__t", D.tokens(e.title))),
                         Y().blocks(e.body)));
    });
    p.body.appendChild(doc);
    return p.el;
  }

  function showDay() {
    var d = openDay ? findDay(openDay) : openEntry ? findEntry(openEntry) : null;
    if (d) openDay = d.day;
    var node = drawDay(d);
    if (dayPane && dayPane.parentNode) view.body.replaceChild(node, dayPane); else view.body.appendChild(node);
    dayPane = node;
    Y().setClass(view.body, "youbody journal two" + (d || openDay ? "" : " show-a"));
    var t = totals();
    Y().setText(view.where, d ? (D.dayWords(d.day) || d.day) + " · " + (d.entries || []).length + " entries"
                              : t.entries + " entries over " + t.days + " days · newest first");
    if (openEntry && d) {
      var a = dayPane.querySelector("[data-entry='" + String(openEntry).replace(/['\\]/g, "") + "']");
      if (a) a.scrollIntoView({block: "start"});
    }
    list.redraw();
  }

  function draw() {
    var u = SCG.user();
    drawnFor = u; drawnChannel = SCG.channel;
    months = {}; loading = {};
    D.clear(view.body);
    listPane = dayPane = null;
    if (!u) { Y().setClass(view.body, "youbody journal-none"); Y().setText(view.where, ""); Y().noStore(view.body); return Promise.resolve(false); }
    listPane = makeList();
    view.body.appendChild(listPane);
    var first = monthList()[0];
    var want = filtered() || openEntry ? loadAll() : Promise.all([first ? loadMonth(first) : null,
      openDay ? Promise.all(monthList().filter(function (m) { return m.month === openDay.slice(0, 7); }).map(loadMonth)) : null]);
    return want.then(function () {
      // the months up to the open day's must all be in the list, in order
      if (openDay) {
        var ms = monthList(), need = [];
        for (var i = 0; i < ms.length; i++) { need.push(loadMonth(ms[i])); if (ms[i].month === openDay.slice(0, 7)) break; }
        return Promise.all(need);
      }
    }).then(function () { refreshList(false); showDay(); Y().namesLater(function () { fillBar(); showDay(); }); return true; });
  }

  function apply(state) {
    if (!state || !list) return;
    if (state.list) list.state(state.list);
    if (dayPane && typeof state.dayScroll === "number" && state.day === openDay) dayPane.querySelector(".pane__b").scrollTop = state.dayScroll;
  }

  SCG.section("journal", {
    mount: function (host) { view = Y().mount(host, "journal"); },
    show: function (state, r) {
      var rest = r && r.rest ? r.rest : "";
      var day = /^\d{4}-\d{2}-\d{2}$/.test(rest) ? rest : null;
      var entry = /^entry:/.test(rest) ? rest.slice(6) : null;
      if (state && state.f && !drawnFor) f = {kind: state.f.kind || "", ship: state.f.ship || "", place: state.f.place || "", q: state.f.q || ""};
      var moved = day !== openDay || entry !== openEntry;
      openDay = day; openEntry = entry;
      if (drawnFor !== SCG.user() || drawnChannel !== SCG.channel || !view.body.firstChild) {
        draw().then(function () { apply(state); });
      } else if (moved) {
        var go = openEntry && !findEntry(openEntry) ? loadAll().then(function () { refreshList(true); })
               : openDay && !findDay(openDay) ? loadAll().then(function () { refreshList(true); }) : Promise.resolve();
        go.then(function () { showDay(); if (!openEntry && !openDay && state) apply(state); });
      }
    },
    hide: function () {},
    state: function () {
      return {f: {kind: f.kind, ship: f.ship, place: f.place, q: f.q}, day: openDay,
              list: list ? list.state() : null,
              dayScroll: dayPane && dayPane.querySelector(".pane__b") ? dayPane.querySelector(".pane__b").scrollTop : 0};
    }
  });
})();
