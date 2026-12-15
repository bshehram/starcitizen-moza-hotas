/* SC Guide: js/app/changes.js (plan T854, stage S4; T894). The Changes section: what the newest diff that ends
   in this channel changed, read from manifest.changes, changes.js and (when a table's list is opened)
   changes.dNN.js (DATA.md section 7, with the four differences of T889: a table's `chunks` is a list, a renamed
   row is [old address, new address, new name, old name, fields], touches are null with no store and in ptu,
   and every map of records is listed).

   Routes: #/changes (the head, "Touches you", the counts per table); #/changes/<table>?list=<added|removed|
   renamed|changed> (that list, in the pane beside in landscape, in its place in portrait with the back bar);
   &rec=<i> opens the i-th renamed or changed row's fields. #/changes/<table> alone opens its first list that
   is not empty.

   States: manifest.changes null: "First build: nothing to compare."; every count 0: "Nothing changed between
   <from> and <to>."; touches null: "No record to compare with."; touches []: "Nothing that changed touches
   what you own, noted or planned."

   A field's direction is the data's word (buff, nerf, up, down) with a sign of its own beside it; null shows
   no word. Nothing here calls a change good or bad by itself. */
(function () {
  "use strict";
  var SCG = window.SCG;
  var KINDS = ["added", "removed", "renamed", "changed"];
  /* The sign drawn beside each direction word (a shape as text: told apart without color). */
  var SIGN = {buff: "▲", nerf: "▼", up: "↑", down: "↓"};
  var sec = null;

  function D() { return SCG.dom; }

  function plural(n, one, many) { return n.toLocaleString("en-US") + " " + (n === 1 ? one : many); }

  function builds(ch) {
    var f = ch && ch.from && ch.from.build != null ? String(ch.from.build) : "?";
    var t = ch && ch.to && ch.to.build != null ? String(ch.to.build) : "?";
    return [f, t];
  }

  function count(t, k) { var n = t ? t[k] : null; return typeof n === "number" && isFinite(n) && n > 0 ? n : 0; }

  function tableOf(head, name) {
    var ts = head && Array.isArray(head.tables) ? head.tables : [];
    for (var i = 0; i < ts.length; i++) if (ts[i] && ts[i].table === name) return ts[i];
    return null;
  }

  function route(table, kind, rec) {
    var r = "#/changes/" + encodeURIComponent(table);
    if (kind) r += "?list=" + kind;
    if (kind && rec != null) r += "&rec=" + rec;
    return r;
  }

  /* An address's id (the part after the kind), or "?" where a side has none. */
  function idOf(address) {
    if (typeof address !== "string" || address.indexOf(":") < 0) return "?";
    return address.slice(address.indexOf(":") + 1);
  }

  /* A record's name: a link where the build holds it, a struck name where it is gone. */
  function nameNode(address, name, gone) {
    if (gone) return D().link(null, name);
    if (address != null && D().ADDR.test(String(address))) return D().link(address, name);
    return D().el("span", null, name == null ? "?" : String(name));
  }

  /* Every part of a table's lists, joined in chunk order (a table too big for one chunk is split). */
  function loadLists(head, t) {
    var chunks = Array.isArray(t.chunks) ? t.chunks : (typeof t.chunk === "number" ? [t.chunk] : []);
    var m = SCG.manifest, files = (m && m.changes && Array.isArray(m.changes.files)) ? m.changes.files : [];
    var names = chunks.map(function (c) { return "changes.d" + (c < 10 ? "0" : "") + c + ".js"; });
    names = names.filter(function (f) { return files.indexOf(f) >= 0; });
    return Promise.all(names.map(function (f) { return SCG.load(f); })).then(function (parts) {
      var out = {added: [], removed: [], renamed: [], changed: []};
      parts.forEach(function (p) {
        var lists = p && p.tables && p.tables[t.table];
        if (!lists) return;
        KINDS.forEach(function (k) { if (Array.isArray(lists[k])) out[k] = out[k].concat(lists[k]); });
      });
      return out;
    });
  }

  function dirNode(d) {
    if (!d || !SIGN[d]) return D().text("");
    return D().el("span", {"class": "dir dir--" + d, "data-dir": d}, D().el("span", {"class": "dir__s", "aria-hidden": "true"}, SIGN[d]), " " + d);
  }

  function fieldsTable(fields) {
    var el = D().el;
    var rows = (Array.isArray(fields) ? fields : []).map(function (f) {
      f = Array.isArray(f) ? f : [];
      return el("tr", {"data-field": "1"}, el("td", null, f[0] == null ? "?" : String(f[0])),
                el("td", null, f[1] == null ? D().unknown() : String(f[1])),
                el("td", null, f[2] == null ? D().unknown() : String(f[2])),
                el("td", "r", f[3] == null ? "" : String(f[3])), el("td", null, dirNode(f[4])));
    });
    return el("div", "tbl-wrap", el("table", "tbl fields",
      el("thead", null, el("tr", null, el("th", null, "Field"), el("th", null, "Old"), el("th", null, "New"),
                           el("th", "r", "Change"), el("th", null, "Direction"))),
      el("tbody", null, rows)));
  }

  /* One row of a list: a.row-like div with the name, a word, the ids, and a count where it opens more. */
  function rowFor(kind) {
    return function (r) {
      var el = D().el;
      r = Array.isArray(r) ? r : [];
      var name, what = "", ids = "", end = "";
      if (kind === "added") { name = nameNode(r[0], r[1]); what = "added"; ids = idOf(r[0]); }
      else if (kind === "removed") { name = nameNode(null, r[1], true); what = "removed"; }
      else if (kind === "renamed") {
        name = el("span", null, r[2] == null ? "?" : String(r[2]));
        what = "was " + (r[3] == null ? "?" : String(r[3]));
        ids = idOf(r[0]) + " to " + idOf(r[1]);
        end = Array.isArray(r[4]) && r[4].length ? plural(r[4].length, "field", "fields") : "";
      } else {
        name = el("span", null, r[1] == null ? "?" : String(r[1]));
        what = plural(Array.isArray(r[2]) ? r[2].length : 0, "field", "fields");
        ids = idOf(r[0]);
      }
      return el("div", {"class": "row hit", "data-kind": kind}, el("span", "row__name", name), el("span", "h-kind", what),
                el("span", "h-val", ids), el("span", "enter", end));
    };
  }

  function opened(kind, r) {
    var el = D().el;
    r = Array.isArray(r) ? r : [];
    var name, address, fields, lines = [];
    if (kind === "renamed") {
      address = r[1]; name = r[2]; fields = r[4];
      lines.push(el("p", "rtext", "Renamed: ", el("b", null, r[3] == null ? "?" : String(r[3])), " (" + idOf(r[0]) + ") is now ",
                    nameNode(r[1], r[2]), " (" + idOf(r[1]) + ")."));
    } else { address = r[0]; name = r[1]; fields = r[2]; }
    var n = Array.isArray(fields) ? fields.length : 0;
    var box = el("div", {"class": "grp", "data-open": kind},
                 el("div", "cap", nameNode(address, name), el("span", "aside", plural(n, "field", "fields"))), lines);
    if (n) box.appendChild(fieldsTable(fields));
    else box.appendChild(el("p", "empty1", "No field changed with the name."));
    return box;
  }

  function touchesBlock(touches) {
    var el = D().el;
    var cap = el("div", "cap", "Touches you", Array.isArray(touches) ? el("span", "aside", String(touches.length)) : null);
    if (touches == null) return el("div", {"class": "grp", "data-part": "touches"}, cap, el("p", "empty1", "No record to compare with."));
    if (!touches.length) {
      return el("div", {"class": "grp", "data-part": "touches"}, cap,
                el("p", "empty1", "Nothing that changed touches what you own, noted or planned."));
    }
    var items = touches.map(function (t) {
      t = t || {};
      var gone = t.what === "removed";
      var lines = Array.isArray(t.lines) ? t.lines.map(String) : [];
      var yours = Array.isArray(t.yours) ? t.yours.map(String) : [];
      return el("li", {"data-touch": "1"}, el("span", "grow", nameNode(gone ? null : t.address, t.name, gone),
                                              " · " + (t.what == null ? "?" : String(t.what)), lines.length ? ": " + lines.join("; ") : "",
                                              yours.length ? el("div", "dim", yours.join(" · ")) : null));
    });
    return el("div", {"class": "grp", "data-part": "touches"}, cap, el("ul", "lines", items));
  }

  function countsBlock(head) {
    var el = D().el;
    var rows = (Array.isArray(head.tables) ? head.tables : []).map(function (t) {
      var any = KINDS.some(function (k) { return count(t, k) > 0; });
      var label = t.label == null ? String(t.table) : String(t.label);
      return el("tr", {"data-table": String(t.table)},
                el("td", null, any ? el("a", {"class": "lnk", href: route(t.table)}, label) : label,
                   t.side === "new" ? el("span", "dim", " (new table)") : t.side === "old" ? el("span", "dim", " (table gone)") : null),
                KINDS.map(function (k) {
                  var n = count(t, k);
                  return el("td", {"class": "r", "data-kind": k},
                            n ? el("a", {"class": "lnk", href: route(t.table, k)}, n.toLocaleString("en-US")) : "0");
                }));
    });
    return el("div", {"class": "grp", "data-part": "tables"}, el("div", "cap", "Per table"),
              el("div", "tbl-wrap", el("table", "tbl counts",
                el("thead", null, el("tr", null, el("th", null, "Table"), el("th", "r", "Added"), el("th", "r", "Removed"),
                                     el("th", "r", "Renamed"), el("th", "r", "Changed"))),
                el("tbody", null, rows))));
  }

  function portrait() { return window.innerHeight > window.innerWidth; }

  function setWhere(words) { D().clear(sec.where).appendChild(D().text(words)); }

  function single(cap, nodes, state) {
    var p = SCG.pane({cap: cap});
    D().clear(sec.body);
    D().attr(sec.body, "class", "youbody changes");
    p.body.appendChild(D().el("p", {"class": "empty1", "data-state": state}, nodes));
    sec.body.appendChild(p.el);
  }

  function draw(r) {
    var my = ++sec.seq, m = SCG.manifest, ch = m ? m.changes : null;
    if (!ch || typeof ch !== "object") {
      setWhere(m && m.build && m.build.version ? "game " + m.build.version : "");
      single("Changes", "First build: nothing to compare.", "first");
      return;
    }
    var b = builds(ch);
    setWhere(b[0] + " to " + b[1]);
    if (!sec.head) {
      single("Changes", D().el("span", "loadline", "Loading the changes"), "loading");
    }
    SCG.load("changes.js").then(function (head) {
      if (my !== sec.seq) return;
      draw2(head, r, b);
    }, function () { /* the loader sets the fault */ });
  }

  function draw2(head, r, b) {
    var el = D().el;
    head = head || {};
    sec.head = head;
    var tables = Array.isArray(head.tables) ? head.tables : [];
    var anything = tables.some(function (t) { return KINDS.some(function (k) { return count(t, k) > 0; }); });
    if (!anything) { single("Changes", "Nothing changed between " + b[0] + " and " + b[1] + ".", "none"); return; }
    var tname = r && r.rest ? r.rest : null, t = tname ? tableOf(head, tname) : null;
    var kind = r && r.query && KINDS.indexOf(r.query.list) >= 0 ? r.query.list : null;
    if (t && !kind) KINDS.some(function (k) { if (count(t, k) > 0) { kind = k; return true; } return false; });
    if (t && kind && !count(t, kind)) kind = null;
    var rec = r && r.query && /^\d+$/.test(r.query.rec || "") ? +r.query.rec : null;
    var open = !!(t && kind);

    var a = SCG.pane({cap: "What changed", aside: b[0] + " to " + b[1]});
    a.body.appendChild(touchesBlock(head.touches));
    a.body.appendChild(countsBlock(head));
    var bp = SCG.pane({cap: open ? (t.label == null ? t.table : t.label) + " · " + kind : "List",
                       aside: open ? count(t, kind).toLocaleString("en-US") : null, flush: open});
    D().clear(sec.body);
    D().attr(sec.body, "class", "youbody changes two two--wide" + (open ? "" : " show-a"));
    sec.body.appendChild(a.el);
    sec.body.appendChild(bp.el);
    if (sec.scrollA) a.body.scrollTop = sec.scrollA;
    a.body.addEventListener("scroll", function () { sec.scrollA = a.body.scrollTop; }, {passive: true});
    sec.list = null;
    if (!open) {
      bp.body.appendChild(el("p", "empty1", tname && !t ? "No table “" + tname + "” in these changes." : "Open a count to see its list."));
      return;
    }
    var back = el("a", {"class": "back", href: "#/changes"}, el("span", null, "Per table"));
    bp.el.insertBefore(el("div", "recbar", back), bp.body);
    bp.body.appendChild(el("p", "loadline", "Loading the list"));
    var my = sec.seq;
    loadLists(head, t).then(function (lists) {
      if (my !== sec.seq) return;
      var rows = lists[kind] || [];
      D().clear(bp.body);
      var lst = SCG.list({rows: rows, renderRow: rowFor(kind), onOpen: function (row, i) {
        if (kind === "added") { if (row && row[0] != null && D().ADDR.test(String(row[0]))) SCG.go(SCG.href(row[0])); return; }
        if (kind === "renamed" || kind === "changed") { sec.scroll[t.table + "/" + kind] = lst.state(); SCG.go(route(t.table, kind, i)); }
      }});
      bp.el.insertBefore(lst.el, bp.body);
      sec.list = lst;
      var key = t.table + "/" + kind;
      if (rec != null && rec < rows.length && (kind === "renamed" || kind === "changed")) {
        bp.body.appendChild(opened(kind, rows[rec]));
        lst.select(rec);
      } else {
        bp.body.hidden = true;
      }
      if (sec.scroll[key]) lst.state(sec.scroll[key]);
      else if (rec != null) lst.scrollTo(rec);
      sec.listKey = key;
    }, function () { /* the loader sets the fault */ });
  }

  SCG.section("changes", {
    mount: function (host) {
      var el = D().el;
      host.classList.add("you");
      sec = {host: host, seq: 0, head: null, list: null, listKey: null, scroll: {}, scrollA: 0,
             where: el("span", "sh__where"), body: el("div", "youbody changes"), orient: portrait()};
      host.appendChild(el("div", "sh", el("h1", "sh__t", "Changes"), sec.where));
      host.appendChild(sec.body);
    },
    show: function (state, r) {
      if (state && typeof state === "object") {
        if (state.scroll && typeof state.scroll === "object") sec.scroll = state.scroll;
        if (typeof state.scrollA === "number") sec.scrollA = state.scrollA;
      }
      if (SCG.manifest !== sec.manifest) { sec.head = null; sec.manifest = SCG.manifest; }
      sec.route = r;
      draw(r);
    },
    hide: function () { sec.seq++; },
    state: function () {
      if (sec.list && sec.listKey) sec.scroll[sec.listKey] = sec.list.state();
      return {scroll: sec.scroll, scrollA: sec.scrollA};
    }
  });
})();
