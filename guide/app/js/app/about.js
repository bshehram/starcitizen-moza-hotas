/* SC Guide: js/app/about.js (plan T854, stage S4; T894). The About section (#/about): the installed game beside
   the knowledge base's build, every table of manifest.tables, the user's record, the five marks, the
   community layers, what the game's readable files do not hold, the links that join nothing, and the channel
   switch.

   The switch shows only when SCG.channels holds "ptu" (a PTU manifest that loaded: never from a guess); its
   two buttons call SCG.setChannel, which keeps the route. The PTU build's version is read from that manifest
   (SCG.loadFixed("manifest.js", "ptu")); until it is read it shows "?". Landscape draws two panes side by
   side; portrait, where the stylesheet shows one pane of a pair, draws one pane with every part. */
(function () {
  "use strict";
  var SCG = window.SCG;
  var sec = null;
  var MARKS = [["game", "Read from the game's files."], ["seen", "Read on this PC: a log, a capture."],
               ["you", "You said so."], ["ref", "An outside source, named, with its day."],
               ["inf", "Worked out: reasoned from the others."]];
  var NOT_HELD = ["Prices", "Shop stock", "A ship's hull-part health", "Refinery bonuses by station",
                  "Pay the server calculates"];

  function D() { return SCG.dom; }
  function portrait() { return window.innerHeight > window.innerWidth; }

  function grp(part, cap, aside, body) {
    var el = D().el;
    return el("div", {"class": "grp", "data-part": part}, el("div", "cap", cap, aside != null ? el("span", "aside", aside) : null), body);
  }

  function tbl(cls, heads, rows) {
    var el = D().el;
    return el("div", "tbl-wrap", el("table", "tbl " + cls,
      el("thead", null, el("tr", null, heads.map(function (h) { return el("th", h.charAt(0) === ">" ? "r" : null, h.replace(/^>/, "")); }))),
      el("tbody", null, rows)));
  }

  function buildsPart() {
    var el = D().el, m = SCG.manifest || {}, st = SCG.status;
    var read = st && st.manifest === "read" && st.build && typeof st.build === "object";
    var game = el("tr", {"data-row": "game"}, el("td", null, "Installed game"),
                  el("td", null, read && st.build.version != null ? String(st.build.version) : D().unknown()),
                  el("td", null, read ? D().day(st.build.date) : D().unknown()));
    var kb = el("tr", {"data-row": "kb"}, el("td", null, SCG.channel === "ptu" ? "Knowledge base (PTU)" : "Knowledge base"),
                el("td", null, m.build && m.build.version != null ? String(m.build.version) : D().unknown()),
                el("td", null, D().day(m.generated)));
    return grp("builds", "Builds", null, tbl("builds", ["", "Version", "Date"], [game, kb]));
  }

  function tablesPart() {
    var el = D().el, m = SCG.manifest || {}, tables = m.tables && typeof m.tables === "object" ? m.tables : {};
    var keys = Object.keys(tables);
    var rows = keys.map(function (k) {
      var tb = tables[k] || {};
      var label = tb.label == null ? k : String(tb.label);
      if (tb.missing) {
        return el("tr", {"data-table": k, "data-missing": "1"},
                  el("td", null, label, " ", el("span", {"class": "sign sign--gone", title: "A table is missing"}, el("span", null, "missing"))),
                  el("td", "r", "missing"), el("td", null, D().unknown()), el("td", null, D().unknown()));
      }
      var ver = tb.build && tb.build.version != null ? String(tb.build.version) : null;
      var other = ver && m.build && m.build.version && ver !== m.build.version;
      return el("tr", {"data-table": k, "data-other": other ? "1" : false},
                el("td", null, label, other ? [" ", el("span", {"class": "sign", title: "A table is from another build"}, el("span", null, "old build"))] : null),
                el("td", "r", D().num(tb.count)), el("td", null, ver == null ? D().unknown() : ver), el("td", null, D().day(tb.generated)));
    });
    return grp("tables", "Tables", String(keys.length), tbl("tables", ["Table", ">Records", "Build", "Made on"], rows));
  }

  function userPart() {
    var el = D().el, m = SCG.manifest || {};
    var u = m.user && m.user.updated ? m.user.updated : null;
    return grp("user", "Your record", null, el("p", {"class": "rtext", "data-user": u ? "1" : "0"},
               u ? ["Last written ", D().day(u), "."] : "no record"));
  }

  function joinsPart() {
    var el = D().el, m = SCG.manifest || {}, rel = m.relations && typeof m.relations === "object" ? m.relations : {};
    var rows = Object.keys(rel).filter(function (k) {
      return rel[k] && typeof rel[k].unjoined === "number" && rel[k].unjoined > 0;
    }).map(function (k) {
      var r = rel[k];
      return el("tr", {"data-rel": k}, el("td", null, r.label == null ? k : String(r.label)), el("td", "r", D().num(r.links)),
                el("td", "r", D().num(r.unjoined)));
    });
    return grp("joins", "Links that join nothing", String(rows.length),
               rows.length ? tbl("joins", ["Link", ">Links", ">Unjoined"], rows) : el("p", "empty1", "Every link joins a record."));
  }

  function marksPart() {
    var el = D().el;
    return grp("marks", "How a fact is known", null, el("ul", "lines", MARKS.map(function (k) {
      return el("li", {"data-mark": k[0]}, D().mark([k[0], ""]), el("span", "grow", k[1]));
    })));
  }

  function layersPart() {
    var el = D().el, m = SCG.manifest || {}, layers = Array.isArray(m.layers) ? m.layers : [];
    var items = layers.map(function (l) {
      l = l || {};
      var where = l.kind != null && m.kinds && m.kinds[l.kind] ? SCG.frame.sectionLabel(m.kinds[l.kind]) : null;
      var covers = (l.kind != null ? String(l.kind) : "?") + (where ? " (" + where + ")" : "") + (l.file != null ? ", " + String(l.file) : "");
      return el("li", {"data-layer": "1"}, el("span", "grow", el("b", null, l.source == null ? "?" : String(l.source)), ": " + covers),
                el("span", "end", ["read ", D().day(l.day)]));
    });
    return grp("layers", "Community sources", String(layers.length),
               items.length ? el("ul", "lines", items) : el("p", "empty1", "No community source is used."));
  }

  function notHeldPart() {
    var el = D().el;
    return grp("notheld", "Not in the game's readable files", null,
               el("ul", "lines", NOT_HELD.map(function (w) { return el("li", null, el("span", "grow", w)); })));
  }

  function channelPart() {
    if (SCG.channels.indexOf("ptu") < 0) return null;
    var el = D().el;
    var ptuWord = el("span", null, "PTU build ", sec.ptuVersion == null ? D().unknown() : String(sec.ptuVersion));
    function btn(c, words) {
      var on = SCG.channel === c;
      var b = el("button", {"class": "fl" + (on ? " is-set" : ""), type: "button", "data-channel": c, "aria-pressed": on ? "true" : "false"}, words);
      b.addEventListener("click", function () { SCG.setChannel(c); });
      return b;
    }
    return grp("channel", "Channel", null, el("p", "rtext", btn("live", "Live"), " ", btn("ptu", ptuWord)));
  }

  function readPtuVersion() {
    if (SCG.channel === "ptu") {
      var m = SCG.manifest;
      sec.ptuVersion = m && m.build && m.build.version != null ? m.build.version : null;
      return;
    }
    if (SCG.channels.indexOf("ptu") < 0 || sec.ptuAsked) return;
    sec.ptuAsked = true;
    SCG.loadFixed("manifest.js", "ptu").then(function (pm) {
      var v = pm && pm.build && pm.build.version != null ? pm.build.version : null;
      if (v !== sec.ptuVersion) { sec.ptuVersion = v; if (SCG.shownSection() === "about") draw(); }
    }, function () { /* no PTU manifest now: the switch keeps "?" until the next refresh drops it */ });
  }

  function draw() {
    var el = D().el;
    sec.orient = portrait();
    readPtuVersion();
    var left = [buildsPart(), tablesPart(), userPart(), joinsPart()];
    var right = [marksPart(), layersPart(), notHeldPart(), channelPart()];
    D().clear(sec.body);
    if (sec.orient) {
      D().attr(sec.body, "class", "youbody about");
      var p = SCG.pane({cap: "About"});
      p.body.appendChild(el("div", null, right.slice(3), left, right.slice(0, 3)));
      sec.body.appendChild(p.el);
      sec.panes = [p];
    } else {
      D().attr(sec.body, "class", "youbody about two two--wide");
      var a = SCG.pane({cap: "The knowledge base"}), b = SCG.pane({cap: "How a fact is known"});
      a.body.appendChild(el("div", null, left));
      b.body.appendChild(el("div", null, right));
      sec.body.appendChild(a.el);
      sec.body.appendChild(b.el);
      sec.panes = [a, b];
    }
    sec.panes.forEach(function (p, i) {
      if (sec.scrolls[i]) p.body.scrollTop = sec.scrolls[i];
      p.body.addEventListener("scroll", function () { sec.scrolls[i] = p.body.scrollTop; }, {passive: true});
    });
  }

  SCG.section("about", {
    mount: function (host) {
      var el = D().el;
      host.classList.add("you");
      sec = {host: host, body: el("div", "youbody about"), panes: [], scrolls: [], ptuVersion: null, ptuAsked: false, orient: null};
      host.appendChild(el("div", "sh", el("h1", "sh__t", "About"), el("span", "sh__where", "builds, tables, marks, sources")));
      host.appendChild(sec.body);
      window.addEventListener("resize", function () {
        if (sec.orient !== null && sec.orient !== portrait() && SCG.shownSection() === "about") { sec.scrolls = []; draw(); }
      });
    },
    show: function (state) {
      if (state && Array.isArray(state.scrolls) && state.orient === portrait()) sec.scrolls = state.scrolls.slice();
      sec.ptuAsked = false;
      draw();
    },
    hide: function () { },
    state: function () { return {scrolls: sec.scrolls.slice(), orient: sec.orient}; }
  });
})();
