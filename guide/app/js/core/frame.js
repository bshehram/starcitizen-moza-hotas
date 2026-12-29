/* SC Guide, core: frame.js (plan T854, stage S1). The top bar, the navigation, the band, the whole-app
   states, the theme, the floor notice and SCG.pane.

   The states (DESIGN.md section 6) are decided here alone: first run (no live manifest), loading, a table
   missing, a table from another build, the game newer, the record's fault, not here, cannot read the data
   files (the whole window: the manifest), a file a section cannot read (that section's box, data-state
   "cannotfile": scg.js's contract, "What cannot be read"), and a section not built yet. One band at a time,
   gravest first (GRADES). A section with a missing or old table carries a sign on the rail (shape and word in
   landscape, shape only in portrait). */
(function () {
  "use strict";
  var SCG = window.SCG, D = null;
  var GRADES = {cannot: 1, fault: 2, ptu: 3, newer: 4, missing: 5, other: 6};
  /* The sixteen sections of plan 4.2, drawn on the rail only while no manifest has been read (first run). */
  var FALLBACK = [["now", "Now", "You"], ["plans", "Plans", "You"], ["journal", "Journal", "You"],
    ["hangar", "Hangar", "You"], ["notes", "Notes", "You"], ["blueprints", "Blueprints", "Knowledge"],
    ["ores", "Ores", "Knowledge"], ["ships", "Ships", "Knowledge"], ["ship-items", "Ship items", "Knowledge"],
    ["gear", "Gear", "Knowledge"], ["missions", "Missions", "Knowledge"], ["reputation", "Reputation", "Knowledge"],
    ["places", "Places", "Knowledge"], ["search", "Search", "App"], ["changes", "Changes", "App"], ["about", "About", "App"]];
  var GROUPS = [["You", "g-you"], ["Knowledge", "g-kb"], ["App", "g-app"]];
  var parts = {};
  var bands = {};
  var current = null;
  var phase = "loading";           // loading | firstrun | ready

  function cmd(s) { return D.el("code", null, s); }

  function sections() {
    var m = SCG.manifest;
    if (m && Array.isArray(m.sections) && m.sections.length) {
      return m.sections.map(function (s) { return [String(s.route), String(s.label), String(s.group)]; });
    }
    return FALLBACK;
  }

  function build() {
    D = SCG.dom;
    var el = D.el;
    var root = document.documentElement;
    D.attr(root, "data-theme", SCG.store.get("theme", "dark") === "light" ? "light" : "dark");
    D.attr(root, "data-channel", "live");
    parts.back = el("button", {"class": "hb", type: "button", title: "Back (Alt+Left)", "aria-label": "Back", disabled: true}, D.icon("back"));
    parts.fwd = el("button", {"class": "hb", type: "button", title: "Forward (Alt+Right)", "aria-label": "Forward", disabled: true}, D.icon("fwd"));
    parts.back.addEventListener("click", function () { history.back(); });
    parts.fwd.addEventListener("click", function () { history.forward(); });
    parts.input = el("input", {"class": "search__in", type: "text", placeholder: "Search everything", "aria-label": "Search", value: ""});
    parts.search = el("div", "search", D.icon("search"), parts.input, el("kbd", null, "Ctrl K"));
    parts.build = el("div", "build");
    parts.theme = el("button", {"class": "tbtn", type: "button"});
    parts.theme.addEventListener("click", function () {
      var light = root.getAttribute("data-theme") !== "light";
      D.attr(root, "data-theme", light ? "light" : "dark");
      SCG.store.set("theme", light ? "light" : "dark");
      themeWord();
    });
    parts.top = el("header", "top", el("div", "brand", "SC ", el("b", null, "Guide")),
                   el("div", "hist", parts.back, parts.fwd), parts.search, parts.build, parts.theme);
    parts.band = el("div", {"class": "band", role: "status", hidden: true});
    parts.nav = el("nav", {"class": "nav", "aria-label": "Sections"});
    parts.state = el("main", {"class": "state", hidden: true});
    parts.app = el("div", "app", parts.top, parts.band, parts.nav, parts.state);
    parts.small = el("div", "toosmall", "SC Guide needs a window at least 1000 px wide when it stands upright, or 900 px high when it lies wide.");
    document.body.appendChild(parts.app);
    document.body.appendChild(parts.small);
    themeWord();
    drawNav();
    update();
  }

  function themeWord() {
    var light = document.documentElement.getAttribute("data-theme") === "light";
    D.clear(parts.theme).appendChild(D.text(light ? "Dark" : "Light"));
  }

  /* Each section's sign: a table of its kinds missing, or from another build. */
  function signs() {
    var m = SCG.manifest, out = {};
    if (!m || !m.tables || !m.kinds) return out;
    Object.keys(m.tables).forEach(function (t) {
      var tb = m.tables[t] || {};
      var secs = {};
      (Array.isArray(tb.kinds) ? tb.kinds : []).forEach(function (k) { if (m.kinds[k]) secs[m.kinds[k]] = true; });
      Object.keys(secs).forEach(function (s) {
        if (tb.missing) out[s] = "gone";
        else if (otherBuild(tb) && out[s] !== "gone") out[s] = "stale";
      });
    });
    return out;
  }

  function otherBuild(tb) {
    var m = SCG.manifest;
    return !!(tb && !tb.missing && tb.build && m && m.build && tb.build.version && m.build.version &&
              tb.build.version !== m.build.version);
  }

  function drawNav() {
    var el = D.el, sg = signs();
    D.clear(parts.nav);
    var curGroup = null;
    sections().forEach(function (s) { if (s[0] === current) curGroup = s[2]; });
    GROUPS.forEach(function (g) {
      var items = sections().filter(function (s) { return s[2] === g[0]; });
      if (!items.length) return;
      var grp = el("div", "nav__grp " + g[1] + (g[0] === curGroup ? " is-cur" : ""), el("div", "nav__h cap", g[0]));
      items.forEach(function (s) {
        var sign = sg[s[0]] ? el("span", {"class": "sign" + (sg[s[0]] === "gone" ? " sign--gone" : ""),
                                          title: sg[s[0]] === "gone" ? "A table is missing" : "A table is from another build"},
                                el("span", null, sg[s[0]] === "gone" ? "missing" : "old build")) : null;
        var a = el("a", {"class": "nav__a" + (s[0] === current ? " is-on" : ""), href: "#/" + s[0],
                         "data-route": s[0], "aria-current": s[0] === current ? "page" : false}, s[1], sign);
        a.addEventListener("click", function (ev) {
          if (ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
          ev.preventDefault();
          SCG.go(SCG.lastHash ? SCG.lastHash(s[0]) : "#/" + s[0]);
        });
        grp.appendChild(a);
      });
      parts.nav.appendChild(grp);
    });
  }

  function buildLine() {
    var el = D.el, m = SCG.manifest, u = m && m.user;
    D.clear(parts.build);
    var ver = m && m.build && m.build.version;
    if (SCG.channel === "ptu") {
      parts.build.appendChild(D.chip("PTU"));
      parts.build.appendChild(el("span", null, ver ? String(ver) : D.unknown()));
      return;
    }
    parts.build.appendChild(el("span", "cap", "Game"));
    parts.build.appendChild(el("span", null, ver && phase === "ready" ? String(ver) : D.unknown()));
    parts.build.appendChild(el("span", "dim", "·"));
    parts.build.appendChild(el("span", "cap hide-narrow", "Your record"));
    parts.build.appendChild(el("span", null, u && u.updated && phase === "ready" ? D.day(u.updated) : D.unknown()));
  }

  function cmpVersion(a, b) {
    var x = String(a).split("."), y = String(b).split(".");
    for (var i = 0; i < Math.max(x.length, y.length); i++) {
      var p = parseInt(x[i] || "0", 10), q = parseInt(y[i] || "0", 10);
      if (isNaN(p) || isNaN(q)) return 0;
      if (p !== q) return p < q ? -1 : 1;
    }
    return 0;
  }

  function sectionLabel(route) {
    var s = sections().filter(function (x) { return x[0] === route; })[0];
    return s ? s[1] : route;
  }

  /* The frame's own bands, recomputed at every update. */
  /* How the tables are read again: Setup for whoever installed with it, the command in a Git clone. */
  function readAgain() {
    return ["close the game and run Setup, Repair (Start menu, SC MOZA; in a Git clone ", cmd("python tools/guide.py patch"), ")"];
  }

  function frameBands() {
    var el = D.el, m = SCG.manifest, out = {};
    var ff = Object.keys(SCG.faults);
    if (SCG.fault) {
      out.cannot = {grade: GRADES.cannot, kind: "bad", key: "Cannot read",
                    nodes: ["The browser refused ", cmd(filePath(SCG.fault)), ". Nothing more is read until it can be."]};
    } else if (ff.length) {
      var who = [];
      ff.forEach(function (f) {
        SCG.faults[f].owners.forEach(function (o) {
          var w = o === "You" ? "Your record" : sectionLabel(o);
          if (who.indexOf(w) < 0) who.push(w);
        });
      });
      out.cannot = {grade: GRADES.cannot, kind: "bad", key: "Cannot read",
                    nodes: ["The browser refused ", cmd(filePath(ff[0])),
                            ff.length > 1 ? " and " + (ff.length - 1) + " more" : "", ". ",
                            who.length ? who.join(", ") + " cannot be shown until it can; every other section works."
                                       : "Every section works.",
                            " It is read again at the next refresh."]};
    }
    var bs = SCG.buildStatus;
    if (bs && bs.ok === false && SCG.channel === "live") {
      out.fault = {grade: GRADES.fault, kind: "bad", key: "Record fault",
                   nodes: ["Your record's last write failed its check: ", cmd(String(bs.fault == null ? "?" : bs.fault)),
                           ". Showing the last good record, written ",
                           m && m.user && m.user.updated ? D.day(m.user.updated) : D.unknown(), "."]};
    }
    var st = SCG.status;
    if (m && m.build && m.build.version && st && st.build && st.build.version &&
        cmpVersion(st.build.version, m.build.version) > 0) {
      out.newer = {grade: GRADES.newer, kind: "warn", key: "Game is newer",
                   nodes: ["The game is at " + st.build.version + " and the knowledge base is from " + m.build.version +
                           ": "].concat(readAgain(), ". The Guide still works.")};
    }
    if (m && m.tables) {
      var miss = [], old = [];
      Object.keys(m.tables).forEach(function (t) {
        var tb = m.tables[t] || {};
        if (tb.missing) miss.push(tb.label ? String(tb.label) : t);
        else if (otherBuild(tb)) old.push([tb.label ? String(tb.label) : t, String(tb.build.version)]);
      });
      if (miss.length) {
        out.missing = {grade: GRADES.missing, kind: "warn", key: miss.length === 1 ? miss[0] + " missing" : "Tables missing",
                       nodes: [(miss.length === 1 ? "The " + miss[0] + " table was" : "The tables " + miss.join(", ") + " were") +
                               " not built: "].concat(readAgain(), ". Every other section works.")};
      }
      if (old.length) {
        out.other = {grade: GRADES.other, kind: "warn", key: "Older table",
                     nodes: [old.map(function (o) { return o[0] + " is from game " + o[1]; }).join("; ") + "; the rest from " +
                             m.build.version + ". Its figures may be out of date: "].concat(readAgain(), ".")};
      }
    }
    return out;
  }

  function filePath(f) {
    if (f === "status.js") return "guide/data/status.js";
    if (f === "build-status.js") return "guide/data/app/build-status.js";
    return "guide/data/app/" + SCG.channel + "/" + f;
  }

  function drawBand() {
    var all = frameBands();
    Object.keys(bands).forEach(function (id) { all[id] = bands[id]; });
    var best = null;
    Object.keys(all).forEach(function (id) {
      if (!best || (all[id].grade || 99) < (all[best].grade || 99)) best = id;
    });
    D.clear(parts.band);
    if (!best) { parts.band.hidden = true; D.attr(parts.band, "data-band", false); return; }
    var b = all[best];
    D.attr(parts.band, "class", "band band--" + (b.kind || "warn"));
    D.attr(parts.band, "data-band", best);
    parts.band.appendChild(D.el("span", "band__k cap", String(b.key || best)));
    parts.band.appendChild(D.el("span", "band__t", b.nodes || []));
    parts.band.hidden = false;
  }

  function stateBox(cls, cap, h2, body) {
    var box = D.el("div", "statebox panel" + (cls ? " " + cls : ""), D.el("div", "cap", cap), D.el("h2", null, h2), body);
    D.clear(parts.state).appendChild(box);
    parts.state.hidden = false;
    hideHosts();
    return box;
  }

  function hideHosts() {
    Array.prototype.forEach.call(parts.app.querySelectorAll(".app > main.main"), function (h) { h.hidden = true; });
  }

  function update() {
    if (!D) return;
    buildLine();
    drawNav();
    drawBand();
    D.attr(document.documentElement, "data-channel", SCG.channel);
    var el = D.el;
    if (SCG.fault) {
      stateBox("statebox--bad", "Cannot read the data files", ["The browser refused ", el("code", "cmd", filePath(SCG.fault)), "."],
               el("p", null, "Nothing else can be shown. Check the file is there: SC Guide reads it again every minute, and shows itself once it can; nothing needs reloading."));
      D.attr(parts.state, "data-state", "cannotread");
      return;
    }
    if (phase === "firstrun") {
      stateBox("", "First run", "SC Guide has no data yet.", [
        el("p", null, "SC Guide is your record of the game (plans, journal, hangar, notes) beside a knowledge base read from the game's own files. Nothing has been built on this PC yet."),
        el("p", null, "Run this once, in the repo:"),
        el("div", "cmdline", "python tools/guide.py build"),
        el("p", null, "This window shows the Guide within a minute of the build ending; nothing needs reloading.")]);
      D.attr(parts.state, "data-state", "firstrun");
      return;
    }
    if (phase === "loading") {
      D.clear(parts.state).appendChild(el("div", "statebox panel", el("div", "loadline", "Loading SC Guide")));
      parts.state.hidden = false;
      D.attr(parts.state, "data-state", "loading");
      return;
    }
    /* A fault noted while its section shows: the section's box replaces its view (scg.js's contract). */
    var sec = SCG.shownSection ? SCG.shownSection() : null, info = sec ? SCG.sectionInfo(sec) : null;
    var bad = info ? SCG.faultOf(info.route, info.group) : null;
    if (bad) fileFault(info, bad);
  }

  /* The box of a section one of whose files cannot be read; every other section works. */
  function fileFault(info, file) {
    var el = D.el;
    stateBox("statebox--bad", info.label + " · cannot read", ["The browser refused ", el("code", "cmd", filePath(file)), "."], [
      el("p", null, "Every other section works. SC Guide reads the file again at its next refresh, within a minute of it being there, and shows " +
                    info.label + " then; nothing needs reloading."),
      el("p", null, "If it stays, build the data again:"),
      el("div", "cmdline", "python tools/guide.py build")]);
    D.attr(parts.state, "data-state", "cannotfile");
    D.attr(parts.state, "data-file", file);
  }

  /* A section whose every table is missing shows the box with the command instead of its view. */
  function blocked(info) {
    var m = SCG.manifest;
    if (!m || !m.tables || !m.kinds || info.group !== "Knowledge") return false;
    var mine = Object.keys(m.tables).filter(function (t) {
      var tb = m.tables[t] || {};
      return (tb.kinds || []).some(function (k) { return m.kinds[k] === info.route; });
    });
    if (!mine.length || !mine.every(function (t) { return m.tables[t] && m.tables[t].missing; })) return false;
    stateBox("", info.label + " · table missing", "The " + info.label + " table was not built.", [
      D.el("p", null, "Every other section works. " + info.label + "'s records, and the links to them from other records, show as plain text until the table is there."),
      D.el("p", null, "To build it, close the game and run Setup, Repair (Start menu, SC MOZA), or in a Git clone:"),
      D.el("div", "cmdline", "python tools/guide.py patch")]);
    D.attr(parts.state, "data-state", "missing");
    return true;
  }

  function nearest(address) {
    var id = String(address || "").split(":").slice(1).join(":");
    var words = id.split(/[^A-Za-z0-9]+/).filter(Boolean).sort(function (a, b) { return b.length - a.length; });
    if (!words.length || !SCG.searchNames) return [];
    return SCG.searchNames(words[0], 5);
  }

  function notHere(r, address) {
    if (SCG.fault) { update(); return; }
    var el = D.el, info = SCG.sectionInfo(r.section);
    setCurrent(info ? info.route : null);
    var what = address ? ["No record “", address, "”", info ? " in " + info.label : "", "."]
                       : ["Nothing at “", r.hash, "”."];
    var box = stateBox("", "Not here", what, []);
    D.attr(parts.state, "data-state", "nothere");
    var renameHost = el("div", {hidden: true});
    box.appendChild(renameHost);
    var near = el("ul", "nearest");
    box.appendChild(el("p", null, "The nearest names:"));
    box.appendChild(near);
    function drawNear() {
      D.clear(near);
      var hits = nearest(address || r.section);
      if (!hits.length) near.appendChild(el("li", null, SCG.search && SCG.search.loaded() ? "None found." : "The names are still loading."));
      hits.forEach(function (h) {
        near.appendChild(el("li", null, D.link(h.address, h.name), el("span", "dim", h.where)));
      });
    }
    if (SCG.search && SCG.search.loaded()) drawNear(); else { drawNear(); SCG.whenNames(drawNear); }
    var m = SCG.manifest;
    if (address && m && m.changes && Array.isArray(m.changes.files) && m.changes.files.indexOf("changes.js") >= 0) {
      SCG.load("changes.js").then(function (ch) {
        var to = ch && ch.renames && ch.renames[address];
        if (!to || !D.ADDR.test(String(to))) return;
        D.clear(renameHost);
        D.attr(renameHost, "class", "rename");
        renameHost.appendChild(D.text("Renamed at game " + (m.changes.to && m.changes.to.build ? m.changes.to.build : "?") + ": "));
        renameHost.appendChild(el("b", null, address));
        renameHost.appendChild(D.text(" is now "));
        /* The new name comes from the search index, which loads after the first paint: drawn again once it is
           there (T890: opened straight at the old address, the link showed the bare address for good). */
        var linkHost = el("span");
        var drawLink = function () { D.clear(linkHost).appendChild(D.link(to, SCG.nameOf(to))); };
        drawLink();
        renameHost.appendChild(linkHost);
        if (SCG.nameOf(to) == null) SCG.whenNames(drawLink);
        renameHost.appendChild(D.text("."));
        renameHost.hidden = false;
      }, function () { /* the loader sets the fault */ });
    }
  }

  function unbuilt(host, info) {
    host.hidden = true;
    if (blocked(info)) return;
    stateBox("", info.label, "This section is not built yet.", D.el("p", null, "Its view comes with a later stage of the Guide."));
    D.attr(parts.state, "data-state", "unbuilt");
  }

  function clearState() {
    parts.state.hidden = true;
    D.clear(parts.state);
    D.attr(parts.state, "data-state", false);
    D.attr(parts.state, "data-file", false);
  }

  function setCurrent(route) { current = route; drawNav(); }

  /* SCG.pane({cap, aside, flush}) -> {el, body}: the only way a pane is made (the PTU line in ptu). */
  SCG.pane = function (o) {
    o = o || {};
    var el = D.el;
    var head = el("div", "pane__h", el("span", "cap", o.cap == null ? "" : o.cap),
                  o.aside != null ? el("span", "aside", o.aside) : null);
    var body = el("div", "pane__b" + (o.flush ? " pane__b--flush" : ""));
    var ptu = null;
    if (SCG.channel === "ptu") {
      var v = SCG.manifest && SCG.manifest.build && SCG.manifest.build.version;
      ptu = el("div", "ptu-line", "PTU build " + (v || "?") + ": provisional, not the live game");
    }
    var pane = el("section", "pane" + (o.cls ? " " + o.cls : ""), head, ptu, body);
    return {el: pane, body: body};
  };

  SCG.band = {
    GRADES: GRADES,
    set: function (id, b) { bands[id] = b; drawBand(); },
    clear: function (id) { delete bands[id]; drawBand(); }
  };

  SCG.frame = {
    build: build, update: update, notHere: notHere, unbuilt: unbuilt, blocked: blocked, clearState: clearState,
    fileFault: fileFault,
    setCurrent: setCurrent, mainArea: function () { return parts.app; },
    searchInput: function () { return parts.input; }, searchBox: function () { return parts.search; },
    setPhase: function (p) { phase = p; update(); }, phase: function () { return phase; },
    history: function (canBack, canFwd) { parts.back.disabled = !canBack; parts.fwd.disabled = !canFwd; },
    cmpVersion: cmpVersion, sectionLabel: sectionLabel
  };
})();
