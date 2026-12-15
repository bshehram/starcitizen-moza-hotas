/* SC Guide, You: plans.js (plan T854, stage S3; T893). Plans (#/plans, #/plans/objective:<id>, #/plans/plan:<id>).
   The list: groups Current (status in_progress), Planned (planned), On hold (blocked), then Done (done) and Set
   aside (blocked with the chip "Set aside": the store has no status of its own for it) folded to counts until
   opened. A row is two lines, --row-h2 (66 px), at every size: number, title, chip; then the next step and the
   day (an objective's done day, else its plan's updated day), cut with "…". A plan the store holds that no
   objective names is listed in the group of its own status, with no number.
   A document: the title whole (never cut), chip, summary, the headings of its h blocks (a 300 px column at 2560
   wide or more, a row of tabs narrower: the stylesheet decides), then its blocks. An objective with no plan
   shows its own fields (plan-nodoc). */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var view = null, drawnFor = null, drawnChannel = null, drawnOpen = null, docs = null;
  var folds = {done: false, aside: false};
  var listPane = null, docPane = null;

  function Y() { return SCG.you; }
  function isAside(o) { return o.status === "blocked" && o.chip === "Set aside"; }
  function groupOf(x) {
    if (x.status === "in_progress") return "cur";
    if (x.status === "planned") return "plan";
    if (x.status === "done") return "done";
    if (isAside(x)) return "aside";
    if (x.status === "blocked") return "hold";
    return "plan";
  }
  var GROUPS = [["cur", "Current"], ["plan", "Planned"], ["hold", "On hold"]];

  function planOf(u, id) { return (u.plans || []).filter(function (p) { return p.id === id; })[0] || null; }
  function rowsFor(u) {
    var objs = Array.isArray(u.objectives) ? u.objectives : [];
    var named = {};
    var rows = objs.map(function (o) {
      if (o.plan && o.plan[0]) named[o.plan[0]] = true;
      var pl = o.plan && o.plan[0] ? planOf(u, String(o.plan[0]).replace(/^plan:/, "")) : null;
      return {g: groupOf(o), n: o.n, title: o.title == null ? null : String(o.title), chip: o.chip, next: o.next_step,
              day: o.done || (pl && pl.updated) || null, route: "objective:" + o.id};
    });
    (u.plans || []).forEach(function (p) {
      if (named["plan:" + p.id]) return;
      rows.push({g: groupOf({status: p.status, chip: null}), n: null, title: Y().words(p.title), chip: null,
                 next: Y().words(p.summary), day: p.updated, route: "plan:" + p.id, status: p.status});
    });
    return rows;
  }

  function row(r, open) {
    var vals = el("span", "row__vals", el("span", null, r.next == null ? D.unknown() : String(r.next)),
                  r.day ? el("span", null, D.day(r.day)) : null);
    return el("a", {"class": "row cols-plans" + (r.route === open ? " is-sel" : ""), href: "#/plans/" + r.route, "data-route": r.route},
              el("span", "r dim row__num", r.n == null ? "" : String(r.n)),
              el("span", "row__name", r.title == null ? D.unknown() : r.title),
              vals, el("span", "row__mark", r.chip ? D.chip(r.chip) : null));
  }

  function drawList(u, open) {
    var rows = rowsFor(u);
    var openN = rows.filter(function (r) { return r.g === "cur" || r.g === "plan" || r.g === "hold"; }).length;
    var p = SCG.pane({cap: "Objectives", aside: openN + " open", cls: "plans-list"});
    GROUPS.forEach(function (g) {
      var mine = rows.filter(function (r) { return r.g === g[0]; });
      if (!mine.length) return;
      var grp = el("div", {"class": "grp", "data-group": g[0]}, el("div", "cap", g[1], el("span", "aside", String(mine.length))));
      mine.forEach(function (r) { grp.appendChild(row(r, open)); });
      p.body.appendChild(grp);
    });
    [["done", "Done"], ["aside", "Set aside"]].forEach(function (g) {
      var mine = rows.filter(function (r) { return r.g === g[0]; });
      var f = el("button", {"class": "fold", type: "button", "data-fold": g[0], "aria-expanded": folds[g[0]] ? "true" : "false"},
                 g[1] + " · " + mine.length);
      f.addEventListener("click", function () { folds[g[0]] = !folds[g[0]]; redraw(true); });
      p.body.appendChild(f);
      if (folds[g[0]]) {
        var grp = el("div", {"class": "grp", "data-group": g[0]});
        mine.forEach(function (r) { grp.appendChild(row(r, open)); });
        p.body.appendChild(grp);
      }
    });
    return {pane: p, open: openN, done: rows.filter(function (r) { return r.g === "done"; }).length,
            aside: rows.filter(function (r) { return r.g === "aside"; }).length};
  }

  function headsNav(heads, cls) {
    var nav = el("nav", cls);
    heads.forEach(function (h, i) {
      var a = el("a", {tabindex: "0", role: "button", "data-h": String(i)}, h.text);
      function go() {
        Array.prototype.forEach.call(nav.children, function (c) { D.attr(c, "class", c === a ? "is-on" : null); });
        h.el.scrollIntoView({block: "start"});
      }
      a.addEventListener("click", go);
      a.addEventListener("keydown", function (ev) { if (ev.key === "Enter") go(); });
      nav.appendChild(a);
    });
    return nav;
  }

  function docShell(u, capText, aside, chip) {
    var p = SCG.pane({cap: capText, aside: aside, cls: "plan-doc"});
    var openN = rowsFor(u).filter(function (r) { return r.g === "cur" || r.g === "plan" || r.g === "hold"; }).length;
    p.el.insertBefore(el("div", "recbar", el("a", {"class": "back", href: "#/plans"}, el("span", null, "Plans · " + openN + " open"))), p.el.firstChild);
    return p;
  }

  function title(t, chip) {
    return el("div", "doc-title", el("h2", {"class": "rec__name", "data-title": "1"}, t), chip ? [" ", D.chip(chip)] : null);
  }

  /* The document of a plan (and, when an objective names it, the objective's next step and needs first). */
  function planDoc(u, plan, obj) {
    var p = docShell(u, obj ? (obj.n == null ? "?" : obj.n) + " · " + Y().words(plan.title) : "Plan", plan.updated ? "changed " + D.dayWords(plan.updated) : null);
    var heads = [];
    var doc = Y().blocks(plan.blocks, {heads: heads});
    var lead = [title(obj && obj.title != null ? String(obj.title) : D.tokens(plan.title), obj ? obj.chip : null)];
    if (obj) lead.push(el("p", "p", el("b", null, "Next step: "), obj.next_step == null ? D.unknown() : String(obj.next_step)));
    if (plan.summary) lead.push(el("p", {"class": "p", "data-summary": "1"}, D.tokens(plan.summary)));
    for (var i = lead.length - 1; i >= 0; i--) doc.insertBefore(lead[i], doc.firstChild);
    if (heads.length) {
      p.el.insertBefore(headsNav(heads, "doctabs"), p.body);
      p.body.appendChild(el("div", "docwrap", headsNav(heads, "toc"), doc));
    } else p.body.appendChild(doc);
    return p.el;
  }

  /* An objective with no plan document: its own fields. */
  function noDoc(u, o) {
    var p = docShell(u, (o.n == null ? "?" : o.n) + " · objective", null);
    var doc = el("div", "doc", title(o.title == null ? D.unknown() : String(o.title), o.chip),
                 el("p", "p", el("b", null, "Next step: "), o.next_step == null ? D.unknown() : String(o.next_step)),
                 o.done ? el("p", "p", "Done ", D.day(o.done), ".") : null);
    if (Array.isArray(o.slots) && o.slots.length) {
      doc.appendChild(el("h3", "h", o.slots_label == null ? "Slots" : String(o.slots_label)));
      doc.appendChild(Y().table(["Slot", "Takes", "Have"], o.slots.map(function (s) {
        return [String(s.k), String(s.v), s.have == null ? D.unknown() : (s.have ? "yes" : "no")];
      })));
    }
    doc.appendChild(el("p", {"class": "p dim", "data-nodoc": "1"}, "This objective has no plan document yet: only its fields."));
    var needs = Y().needsPart(o.needs);
    if (needs) { doc.appendChild(el("h3", "h", "What it needs")); doc.appendChild(needs); }
    p.body.appendChild(doc);
    return p.el;
  }

  function emptyDoc(text) {
    var p = SCG.pane({cap: "A plan"});
    p.body.appendChild(el("p", "empty1", text));
    return p.el;
  }

  function loadDocs() {
    var m = SCG.manifest;
    if (!m || !m.files || !Object.prototype.hasOwnProperty.call(m.files, "plans.js")) return Promise.resolve({plans: []});
    return SCG.load("plans.js");
  }

  function drawDoc(u, open) {
    var kind = open ? open.split(":")[0] : null, id = open ? open.slice(open.indexOf(":") + 1) : null;
    if (!open) return Promise.resolve(emptyDoc("Pick a plan on the left."));
    var obj = kind === "objective" ? (u.objectives || []).filter(function (o) { return o.id === id; })[0] : null;
    if (kind === "objective" && !obj) return Promise.resolve(emptyDoc("No objective “" + id + "” in your record."));
    var planId = kind === "plan" ? id : obj && obj.plan && obj.plan[0] ? String(obj.plan[0]).replace(/^plan:/, "") : null;
    if (!planId) return Promise.resolve(noDoc(u, obj));
    return loadDocs().then(function (v) {
      docs = v;
      var plan = ((v && v.plans) || []).filter(function (x) { return x.id === planId; })[0];
      if (!plan) return obj ? noDoc(u, obj) : emptyDoc("No plan “" + planId + "” in your record.");
      return planDoc(u, plan, obj);
    });
  }

  var seq = 0;
  function redraw(keepScroll) {
    var u = SCG.user(), open = drawnOpen;
    var ls = keepScroll && listPane ? listPane.querySelector(".pane__b").scrollTop : 0;
    drawnFor = u; drawnChannel = SCG.channel;
    var body = view.body, my = ++seq;
    D.clear(body);
    if (!u) { Y().setClass(body, "youbody plans-none"); Y().setText(view.where, ""); Y().noStore(body); listPane = docPane = null; return Promise.resolve(); }
    var l = drawList(u, open);
    listPane = l.pane.el;
    Y().setClass(body, "youbody plans two " + (open ? "two--wide" : "show-a"));
    Y().setText(view.where, open ? (open.indexOf("plan:") === 0 ? "a plan" : "an objective") : l.open + " open · " + l.done + " done · " + l.aside + " set aside");
    body.appendChild(listPane);
    listPane.querySelector(".pane__b").scrollTop = ls;
    docPane = emptyDoc("");
    body.appendChild(docPane);
    return drawDoc(u, open).then(function (node) {
      if (my !== seq) return;
      body.replaceChild(node, docPane);
      docPane = node;
      Y().namesLater(function () { if (my === seq) redraw(true); });
    }, function () { /* the loader sets the fault */ });
  }

  SCG.section("plans", {
    mount: function (host) { view = Y().mount(host, "plans"); },
    show: function (state, r) {
      var open = r && r.rest && D.ADDR.test(r.rest) ? r.rest : null;
      if (state && state.folds) folds = {done: !!state.folds.done, aside: !!state.folds.aside};
      var again = drawnFor !== SCG.user() || drawnChannel !== SCG.channel || open !== drawnOpen || !view.body.firstChild;
      drawnOpen = open;
      var done = again ? redraw(false) : Promise.resolve();
      done.then(function () {
        if (!state) return;
        if (listPane && typeof state.list === "number") listPane.querySelector(".pane__b").scrollTop = state.list;
        if (docPane && typeof state.doc === "number" && state.open === open) docPane.querySelector(".pane__b").scrollTop = state.doc;
      });
    },
    hide: function () {},
    state: function () {
      return {open: drawnOpen, folds: {done: folds.done, aside: folds.aside},
              list: listPane ? listPane.querySelector(".pane__b").scrollTop : 0,
              doc: docPane && docPane.querySelector(".pane__b") ? docPane.querySelector(".pane__b").scrollTop : 0};
    }
  });
})();
