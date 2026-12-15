/* SC Guide, core: router.js (plan T854, stage S1). Routes, Back and Forward, each section's kept state.

   Routes (R-A3, R-A4): #/<section>; #/<section>?cat=..&<column path>=<v>[,<v>]&q=..&sort=<path>[-]&yours=..;
   #/<section>/<kind>:<id> (a record of a Knowledge section); #/go/<kind>:<id> (to manifest.kinds[kind]'s
   section); #/search?q=...[&in=<section>]; under a You or App section the rest of the path is the module's
   (route.rest). A section keeps its state while another shows (R-A2): its DOM is hidden, not rebuilt, and its
   module's state() is kept here in memory and handed back to show(). Back and Forward are the browser's own
   history (also Alt+Left, Alt+Right and the mouse's side buttons). */
(function () {
  "use strict";
  var SCG = window.SCG;
  var modules = {};          // route -> module
  var hosts = {};            // route -> element
  var mounted = {};
  var kept = {};             // route -> {state, hash}
  var shown = null;          // the section shown
  var hist = {i: 0, max: 0};
  var replacing = false;

  SCG.section = function (route, mod) { modules[route] = mod; };
  SCG._modules = modules;

  function parseQuery(qs) {
    var q = {};
    (qs || "").split("&").forEach(function (part) {
      if (!part) return;
      var i = part.indexOf("="), k = i < 0 ? part : part.slice(0, i), v = i < 0 ? "" : part.slice(i + 1);
      try { k = decodeURIComponent(k.replace(/\+/g, " ")); v = decodeURIComponent(v.replace(/\+/g, " ")); } catch (e) { return; }
      q[k] = v;
    });
    return q;
  }

  function parse(hash) {
    var h = String(hash || "");
    if (h.charAt(0) === "#") h = h.slice(1);
    if (h.charAt(0) === "/") h = h.slice(1);
    var qi = h.indexOf("?"), path = qi < 0 ? h : h.slice(0, qi), qs = qi < 0 ? "" : h.slice(qi + 1);
    var parts = path.split("/");
    var sec = parts[0] || "";
    try { sec = decodeURIComponent(sec); } catch (e) { /* kept as written */ }
    var rest = parts.slice(1).join("/");
    try { rest = decodeURIComponent(rest); } catch (e) { /* kept as written */ }
    return {hash: "#/" + h, section: sec, rest: rest, record: null, query: parseQuery(qs)};
  }
  SCG.parseRoute = parse;

  SCG.href = function (address) { return "#/go/" + encodeURI(String(address)); };

  SCG.go = function (route, opts) {
    var r = String(route);
    if (r.charAt(0) !== "#") r = "#" + (r.charAt(0) === "/" ? "" : "/") + r;
    if (opts && opts.replace) { replacing = true; location.replace(r); }
    else if (location.hash === r) handle();
    else location.hash = r;
  };

  function sectionInfo(route) {
    var m = SCG.manifest;
    if (route === "search") return {route: "search", label: "Search", group: "App"};
    if (!m || !Array.isArray(m.sections)) return null;
    for (var i = 0; i < m.sections.length; i++) if (m.sections[i].route === route) return m.sections[i];
    return null;
  }
  SCG.sectionInfo = sectionInfo;

  /* The tables that hold a kind, in manifest order (rule 5). */
  SCG.tablesFor = function (kind) {
    var m = SCG.manifest, out = [];
    if (!m || !m.tables) return out;
    Object.keys(m.tables).forEach(function (t) {
      var tb = m.tables[t];
      if (tb && !tb.missing && Array.isArray(tb.kinds) && tb.kinds.indexOf(kind) >= 0) out.push(t);
    });
    return out;
  };

  /* Find a record's row: the rows files of the tables that hold its kind, loaded together. A rows file that
     cannot be read faults the tables' sections (scg.js's contract) and rejects. */
  SCG.findRecord = function (address) {
    var i = address.indexOf(":"), kind = address.slice(0, i), id = address.slice(i + 1);
    var tables = SCG.tablesFor(kind), m = SCG.manifest;
    return Promise.all(tables.map(function (t) { return SCG.load(m.tables[t].rows); })).then(function (vals) {
      for (var k = 0; k < vals.length; k++) {
        var rows = (vals[k] && vals[k].rows) || [];
        for (var j = 0; j < rows.length; j++) {
          if (rows[j][0] === kind && rows[j][1] === id) return {table: tables[k], row: rows[j]};
        }
      }
      return null;
    });
  };

  function hostFor(route) {
    if (!hosts[route]) {
      hosts[route] = SCG.dom.el("main", {"class": "main", "data-section": route, hidden: true});
      SCG.frame.mainArea().appendChild(hosts[route]);
    }
    return hosts[route];
  }

  function leave() {
    if (!shown) return;
    var mod = modules[shown];
    if (mod && mounted[shown]) {
      try { kept[shown].state = mod.state ? mod.state() : null; } catch (e) { /* a module fault keeps the old state */ }
      try { if (mod.hide) mod.hide(); } catch (e) { /* nothing to undo */ }
    }
    if (hosts[shown]) hosts[shown].hidden = true;
  }

  var seq = 0;
  function handle() {
    if (!SCG.manifest) { if (SCG.frame) SCG.frame.update(); return; }
    var my = ++seq;
    var r = parse(location.hash || "#/" + (SCG.manifest.sections && SCG.manifest.sections.length ? SCG.manifest.sections[0].route : "now"));
    trackHistory();
    if (r.section === "go") {
      var kind = r.rest.split(":")[0];
      var sec = SCG.manifest.kinds && SCG.manifest.kinds[kind];
      if (sec && SCG.dom.ADDR.test(r.rest)) { SCG.go("#/" + sec + "/" + r.rest, {replace: true}); return; }
      return showNotHere(r, r.rest);
    }
    var info = sectionInfo(r.section);
    if (!info) return showNotHere(r, null);
    if (r.rest && info.group === "Knowledge") {
      var k = r.rest.split(":")[0];
      if (!SCG.dom.ADDR.test(r.rest) || SCG.manifest.kinds[k] !== r.section) return showNotHere(r, r.rest);
      r.record = r.rest;
      SCG.findRecord(r.rest).then(function (hit) {
        if (my !== seq) return;
        if (!hit) return showNotHere(r, r.rest);
        r.table = hit.table;
        r.row = hit.row;
        showSection(r, info);
      }, function () {
        /* The rows could not be read (the loader noted the fault, its owner this section: F3 of review T898). */
        if (my !== seq) return;
        if (SCG.faultOf(info.route, info.group)) showSection(r, info); else showNotHere(r, r.rest);
      });
      return;
    }
    showSection(r, info);
  }
  SCG._handle = handle;

  function showNotHere(r, address) {
    leave();
    shown = null;
    SCG.route = r;
    SCG.store.set("route", r.hash);
    SCG.frame.notHere(r, address);
  }

  function showSection(r, info) {
    var route = info.route;
    if (shown !== route) leave();
    SCG.frame.clearState();
    SCG.route = r;
    SCG.store.set("route", r.hash);
    var q = Object.keys(r.query).filter(function (k) { return k !== "q" || route !== "search"; });
    if (q.length || r.hash.indexOf("?") >= 0) SCG.store.set("filters." + route, r.query);
    var host = hostFor(route), mod = modules[route];
    if (SCG.fault) { SCG.frame.update(); return; }
    if (SCG.frame.blocked(info)) { host.hidden = true; shown = route; SCG.frame.setCurrent(route); return; }
    kept[route] = kept[route] || {state: null};
    kept[route].hash = r.hash;
    var bad = SCG.faultOf(route, info.group);
    if (bad) {                               /* a file of this section cannot be read: its box, not its view */
      host.hidden = true;
      shown = route;
      SCG.frame.setCurrent(route);
      SCG.frame.fileFault(info, bad);
      return;
    }
    host.hidden = false;
    shown = route;
    SCG.frame.setCurrent(route);
    if (!mod) { SCG.frame.unbuilt(host, info); return; }
    if (!mounted[route]) { mounted[route] = true; mod.mount(host); }
    mod.show(kept[route].state, r);
  }

  /* The route a section was last at (the nav goes back to it: R-A2). */
  SCG.lastHash = function (route) {
    if (kept[route] && kept[route].hash) return kept[route].hash;
    var f = SCG.store.get("filters." + route, null);
    if (f && typeof f === "object") {
      var qs = Object.keys(f).map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(f[k]); }).join("&");
      if (qs) return "#/" + route + "?" + qs;
    }
    return "#/" + route;
  };

  /* Re-show the section shown with its kept state (the refresh). */
  SCG.reshow = function () {
    if (!shown) { handle(); return; }
    var mod = modules[shown];
    if (mod && mounted[shown]) {
      try { kept[shown].state = mod.state ? mod.state() : kept[shown].state; } catch (e) { /* keep */ }
    }
    handle();
  };
  SCG.shownSection = function () { return shown; };

  /* Each history entry is numbered (history.state.scg) so Back and Forward know when they can go. */
  function trackHistory() {
    var st = history.state;
    if (st && typeof st.scg === "number") { hist.i = st.scg; }
    else {
      if (!replacing || hist.i === 0) { hist.i += 1; hist.max = hist.i; }
      try { history.replaceState({scg: hist.i}, ""); } catch (e) { /* no history state */ }
    }
    replacing = false;
    if (hist.i > hist.max) hist.max = hist.i;
    if (SCG.frame) SCG.frame.history(hist.i > 1, hist.i < hist.max);
  }

  SCG.router = {start: function () {
    window.addEventListener("hashchange", handle);
    window.addEventListener("popstate", function () { /* hashchange follows */ });
    handle();
  }, handle: handle};
})();
