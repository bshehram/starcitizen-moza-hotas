/* SC Guide, core: search.js (plan T854, stage S1). The index, the ranking, the panel, the Search section.

   The index is every part of manifest.search.files, loaded after the first paint and joined in order
   (DATA.md section 4: parallel arrays kind, id, name, words). Ranking (plan 4.6): exact, starts-with, a word
   starts-with, contains, then the record's words; a record with an overlay entry ranks above its equals.
   Groups follow the navigation's order; the store's kinds (entry, plan, objective, note) go under "In your
   own text" with a snippet of their words around the match, the match bold. Over 200 hits: the count, 50 per
   group and "All N in <section>". Keys: Ctrl+K and / focus the box, Up / Down walk, Enter opens the selected
   hit, Esc closes, Ctrl+Enter opens the Search section. SCG.FOCUS_SEARCH_ON_RETURN: the box takes the focus
   when the window comes back to the front. */
(function () {
  "use strict";
  var SCG = window.SCG;
  var STORE_KINDS = {entry: "Journal", plan: "Plan", objective: "Objective", note: "Note"};
  var MANY = 200, PER_GROUP = 50, SNIP = 60;
  var idx = null, lname = null, lwords = null, addrs = null, failed = false;
  var waiters = [];
  var panel = null, panelBody = null, panelHead = null, hitEls = [], selHit = -1, lastQ = "";
  var section = null;

  function setIndex(ix) {
    var n = ix && Array.isArray(ix.name) ? ix.name.length : 0;
    idx = {kind: [], id: [], name: [], words: []};
    lname = []; lwords = []; addrs = new Map();
    for (var i = 0; i < n; i++) {
      var k = String(ix.kind[i]), d = String(ix.id[i]), nm = ix.name[i] == null ? "" : String(ix.name[i]);
      var w = ix.words && ix.words[i] != null ? String(ix.words[i]) : "";
      idx.kind.push(k); idx.id.push(d); idx.name.push(nm); idx.words.push(w);
      lname.push(nm.toLowerCase()); lwords.push(w.toLowerCase());
      if (!addrs.has(k + ":" + d)) addrs.set(k + ":" + d, i);
    }
    var ws = waiters; waiters = [];
    ws.forEach(function (fn) { try { fn(); } catch (e) { /* a view's redraw failed: the rest still run */ } });
  }

  function load() {
    var m = SCG.manifest;
    var files = m && m.search && Array.isArray(m.search.files) ? m.search.files : [];
    return Promise.all(files.map(function (f) { return SCG.load(f); })).then(function (parts) {
      var all = {kind: [], id: [], name: [], words: []};
      parts.forEach(function (p) {
        if (!p) return;
        ["kind", "id", "name", "words"].forEach(function (k) { if (Array.isArray(p[k])) all[k] = all[k].concat(p[k]); });
      });
      failed = false;
      setIndex(all);
    }, function () { failed = true; /* the loader noted the fault: the Search section shows its box (F3) */ });
  }

  SCG.nameOf = function (address) {
    if (!addrs || typeof address !== "string") return null;
    var i = addrs.get(address);
    return i == null ? null : idx.name[i];
  };
  SCG.whenNames = function (fn) {
    if (idx) { fn(); return; }
    waiters.push(fn);
  };

  function sectionOf(kind) {
    var m = SCG.manifest;
    return m && m.kinds && m.kinds[kind] ? String(m.kinds[kind]) : null;
  }
  /* a kind's noun from the manifest (display.kind_nouns: "bp" is a Blueprint, T921), else the kind itself */
  function kindWord(kind) {
    var m = SCG.manifest, kn = m && m.display && m.display.kind_nouns, k = String(kind);
    var s = kn && Object.prototype.hasOwnProperty.call(kn, k) && typeof kn[k] === "string" ? kn[k] : k.replace(/_/g, " ");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function rankOf(i, q) {
    var n = lname[i];
    if (n === q) return 0;
    if (n.lastIndexOf(q, 0) === 0) return 1;
    var at = n.indexOf(q);
    if (at > 0) {
      var p = at;
      while (p > 0) {
        if (/[^a-z0-9]/.test(n.charAt(p - 1)) && n.indexOf(q, p) === p) return 2;
        p = n.indexOf(q, p + 1);
        if (p < 0) break;
      }
      return 3;
    }
    if (lwords[i] && lwords[i].indexOf(q) >= 0) return 4;
    return -1;
  }

  /* The ranked hits for a query: [{i, rank, own, address, name, kind, section, text}]. */
  function run(q) {
    var ql = String(q || "").trim().toLowerCase();
    if (!ql || !idx) return [];
    var hits = [];
    for (var i = 0; i < lname.length; i++) {
      var r = rankOf(i, ql);
      if (r < 0) continue;
      var addr = idx.kind[i] + ":" + idx.id[i];
      hits.push({i: i, rank: r, own: SCG.overlay(addr) ? 0 : 1, address: addr, name: idx.name[i], kind: idx.kind[i],
                 text: !!STORE_KINDS[idx.kind[i]]});
    }
    hits.sort(function (a, b) { return a.rank - b.rank || a.own - b.own || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0); });
    return hits;
  }

  /* Group hits in the navigation's order; the store's kinds under "In your own text". */
  function grouped(hits) {
    var m = SCG.manifest, order = (m && m.sections || []).map(function (s) { return String(s.route); });
    var groups = {}, own = [];
    hits.forEach(function (h) {
      if (h.text) { own.push(h); return; }
      var s = sectionOf(h.kind) || "other";
      (groups[s] = groups[s] || []).push(h);
    });
    var out = [];
    order.concat(["other"]).forEach(function (s) {
      if (groups[s]) out.push({route: s, label: s === "other" ? "Other" : SCG.frame.sectionLabel(s), hits: groups[s]});
    });
    if (own.length) out.push({route: null, label: "In your own text", hits: own, text: true});
    return out;
  }

  function marked(name, q) {
    var D = SCG.dom, l = name.toLowerCase(), at = l.indexOf(q);
    if (at < 0 || !q) return D.text(name);
    return [D.text(name.slice(0, at)), D.el("mark", null, name.slice(at, at + q.length)), D.text(name.slice(at + q.length))];
  }

  function snippet(i, q) {
    var D = SCG.dom, w = idx.words[i], l = lwords[i], at = l.indexOf(q);
    if (at < 0) return marked(idx.name[i], q);
    var a = Math.max(0, at - SNIP), b = Math.min(w.length, at + q.length + SNIP);
    return [D.text((a > 0 ? "… " : "") + w.slice(a, at)), D.el("b", null, w.slice(at, at + q.length)),
            D.text(w.slice(at + q.length, b) + (b < w.length ? " …" : ""))];
  }

  function hitEl(h, q) {
    var D = SCG.dom, ql = q.trim().toLowerCase();
    var a;
    if (h.text) {
      a = D.el("a", {"class": "hit hit--text", href: SCG.href(h.address)},
               D.el("span", "t2", STORE_KINDS[h.kind] + " · " + h.name), D.el("span", "snip", snippet(h.i, ql)));
    } else {
      var ov = SCG.overlay(h.address);
      a = D.el("a", {"class": "hit", href: SCG.href(h.address)}, D.el("span", "row__name", marked(h.name, ql)),
               D.el("span", "h-kind", kindWord(h.kind)), D.el("span", "h-val"),
               D.el("span", "enter", ov && ov.owned ? D.chip("Owned") : null));
    }
    a.addEventListener("click", function (ev) {
      if (ev.button !== 0 || ev.ctrlKey || ev.metaKey) return;
      ev.preventDefault();
      openHit(h);
    });
    return a;
  }

  function openHit(h) {
    closePanel();
    SCG.frame.searchInput().blur();
    SCG.go(SCG.href(h.address));
  }

  /* Draw groups into a body; full = the Search section (with in: every hit of one section, windowed). */
  function drawGroups(body, q, hits, opts) {
    var D = SCG.dom;
    var many = hits.length > MANY;
    var list = [];
    grouped(hits).forEach(function (g) {
      var cut = many ? g.hits.slice(0, PER_GROUP) : g.hits;
      var aside = many && g.hits.length > PER_GROUP ? "first " + PER_GROUP + " of " + g.hits.length.toLocaleString("en-US")
                                                     : String(g.hits.length);
      var grp = D.el("div", "grp", D.el("div", "cap", g.label + " ", D.el("span", "aside", aside)));
      cut.forEach(function (h) { var e = hitEl(h, q); list.push({el: e, hit: h}); grp.appendChild(e); });
      if (many && g.hits.length > PER_GROUP) {
        var more = "#/search?q=" + encodeURIComponent(q) + "&in=" + encodeURIComponent(g.route || "own");
        grp.appendChild(D.el("div", "allhits", D.el("a", {"class": "lnk", href: more},
                        "All " + g.hits.length.toLocaleString("en-US") + " in " + g.label)));
      }
      body.appendChild(grp);
    });
    return list;
  }

  function counts(hits) {
    var t = hits.filter(function (h) { return h.text; }).length;
    return (hits.length - t).toLocaleString("en-US") + " names · " + t.toLocaleString("en-US") + " in your text";
  }

  function ensurePanel() {
    if (panel) return;
    var D = SCG.dom;
    panelHead = D.el("div", "sres__h");
    panelBody = D.el("div", "sres__b");
    var keys = D.el("div", "keys",
      D.el("span", null, D.el("kbd", null, "Up"), D.el("kbd", null, "Down"), "walk the results"),
      D.el("span", null, D.el("kbd", null, "Enter"), "open the selected"),
      D.el("span", null, D.el("kbd", null, "Esc"), "close"),
      D.el("span", null, D.el("kbd", null, "Ctrl Enter"), "all results"));
    panel = D.el("div", {"class": "sres", hidden: true, role: "dialog", "aria-label": "Search results"}, panelHead, panelBody, keys);
    document.body.appendChild(panel);
  }

  function showPanel(q) {
    ensurePanel();
    var D = SCG.dom;
    lastQ = q;
    D.clear(panelHead); D.clear(panelBody); hitEls = []; selHit = -1;
    if (!q.trim()) { panel.hidden = true; return; }
    var hits = run(q);
    panelHead.appendChild(D.el("span", "cap", "Results for “" + q + "”"));
    panelHead.appendChild(D.el("span", "aside", idx ? (hits.length > MANY ? hits.length.toLocaleString("en-US") + " results · " : "") + counts(hits) : "the names are loading"));
    if (!hits.length) {
      panelBody.appendChild(D.el("p", "empty1", idx ? "Nothing found. Names are matched from their start and inside; check the spelling, or try a shorter part."
                                                  : failed ? "The names cannot be read: the band says which file." : "The names are still loading."));
    }
    hitEls = drawGroups(panelBody, q, hits);
    if (hitEls.length) select(0);
    panel.hidden = false;
    SCG.frame.searchBox().classList.add("is-focus");
  }

  function select(i) {
    if (selHit >= 0 && hitEls[selHit]) hitEls[selHit].el.classList.remove("is-sel");
    selHit = i;
    if (hitEls[i]) {
      hitEls[i].el.classList.add("is-sel");
      if (hitEls[i].el.scrollIntoView) hitEls[i].el.scrollIntoView({block: "nearest"});
    }
  }

  function closePanel() {
    if (panel) panel.hidden = true;
    SCG.frame.searchBox().classList.remove("is-focus");
  }

  function focusBox() {
    var inp = SCG.frame.searchInput();
    inp.focus();
    inp.select();
  }

  function wire() {
    var inp = SCG.frame.searchInput();
    inp.addEventListener("input", function () { showPanel(inp.value); });
    inp.addEventListener("focus", function () { SCG.frame.searchBox().classList.add("is-focus"); if (inp.value.trim()) showPanel(inp.value); });
    inp.addEventListener("blur", function () { setTimeout(function () { if (document.activeElement !== inp) closePanel(); }, 150); });
    inp.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!hitEls.length) return;
        select(Math.max(0, Math.min(hitEls.length - 1, selHit + (ev.key === "ArrowDown" ? 1 : -1))));
      } else if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        closePanel();
        inp.blur();
        SCG.go("#/search?q=" + encodeURIComponent(inp.value));
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        if (hitEls[selHit]) openHit(hitEls[selHit].hit);
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        closePanel();
        inp.blur();
      }
    });
    document.addEventListener("keydown", function (ev) {
      var t = ev.target, typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable);
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && (ev.key === "k" || ev.key === "K")) { ev.preventDefault(); focusBox(); }
      else if (ev.key === "/" && !typing && !ev.ctrlKey && !ev.altKey && !ev.metaKey) { ev.preventDefault(); focusBox(); }
    });
    window.addEventListener("focus", function () { if (SCG.FOCUS_SEARCH_ON_RETURN) focusBox(); });
  }

  /* The Search section: #/search?q=...[&in=<section>]. */
  SCG.section("search", {
    mount: function (el) {
      var D = SCG.dom;
      el.classList.add("you", "searchsec");
      section = {where: D.el("span", "sh__where"), body: D.el("div", "youbody")};
      el.appendChild(D.el("div", "sh", D.el("h1", "sh__t", "Search"), section.where));
      el.appendChild(section.body);
    },
    show: function (state, route) {
      var D = SCG.dom, q = route.query.q || "", within = route.query["in"] || null;
      section.state = state || {};
      D.clear(section.body); D.clear(section.where);
      var inp = SCG.frame.searchInput();
      if (inp.value !== q && document.activeElement !== inp) inp.value = q;
      if (!q.trim()) {
        section.where.appendChild(D.text("nothing typed"));
        var p = SCG.pane({cap: "Search"});
        p.body.appendChild(D.el("p", "empty1", "Type a name: a ship, an item, an ore, a place, a contract; or a word from your journal and notes. ",
                                D.el("kbd", null, "Ctrl K"), " from anywhere."));
        section.body.appendChild(p.el);
        return;
      }
      var hits = run(q);
      if (within) hits = hits.filter(function (h) { return within === "own" ? h.text : !h.text && sectionOf(h.kind) === within; });
      var label = within ? (within === "own" ? "In your own text" : SCG.frame.sectionLabel(within)) : null;
      section.where.appendChild(D.text("“" + q + "” · " + (hits.length ? hits.length.toLocaleString("en-US") + " results" : "nothing found") + (label ? " in " + label : "")));
      var pane = SCG.pane({cap: "Results", aside: idx ? counts(hits) : "the names are loading", flush: !!within});
      section.body.appendChild(pane.el);
      if (!hits.length) {
        pane.body.appendChild(D.el("p", "empty1", D.el("b", null, idx ? "Nothing found for “" + q + "”." : "The names are still loading."),
                                   idx ? " Names are matched from their start and inside; check the spelling, or try a shorter part." : ""));
        if (!idx) SCG.whenNames(function () { if (SCG.shownSection() === "search") SCG.reshow(); });
        return;
      }
      if (within) {
        var lst = SCG.list({rows: hits, renderRow: function (h) { return hitEl(h, q); }});
        pane.body.appendChild(lst.el);
        lst.state(section.state.list || null);
        section.list = lst;
        return;
      }
      section.list = null;
      drawGroups(pane.body, q, hits);
      if (section.state.scroll) pane.body.scrollTop = section.state.scroll;
      section.pane = pane;
    },
    hide: function () { },
    state: function () {
      if (!section) return null;
      if (section.list) return {list: section.list.state()};
      return {scroll: section.pane ? section.pane.body.scrollTop : 0};
    }
  });

  SCG.search = {load: load, run: run, setIndex: setIndex, wire: wire, focus: focusBox, show: showPanel,
                close: closePanel, loaded: function () { return !!idx; }, failed: function () { return failed && !idx; }};
  /* For the not-here box: names holding a word, up to n. */
  SCG.searchNames = function (word, n) {
    if (!idx) return [];
    var w = String(word).toLowerCase(), out = [];
    for (var i = 0; i < lname.length && out.length < n; i++) {
      if (STORE_KINDS[idx.kind[i]] || lname[i].indexOf(w) < 0) continue;
      var s = sectionOf(idx.kind[i]);
      out.push({address: idx.kind[i] + ":" + idx.id[i], name: idx.name[i],
                where: " " + kindWord(idx.kind[i]) + (s ? " · " + SCG.frame.sectionLabel(s) : "")});
    }
    return out;
  };
})();
